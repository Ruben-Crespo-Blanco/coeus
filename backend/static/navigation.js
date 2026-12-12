"use strict";

window.CoeusNavigation = (() => {
  const $ = id => document.getElementById(id);
  const read = key => {
    try {
      return JSON.parse(localStorage.getItem(key) || "null");
    } catch {
      return null;
    }
  };
  const write = (key, value) => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* Session navigation still works. */
    }
  };
  let app, courses = [],
    courseId, navigation = {
      expanded: {},
      scroll: 0
    },
    branches = [],
    lessons = [],
    current, visited;
  let library = read("coeus.library") || {};
  library = {
    sort: ["recent", "title", "created"].includes(library.sort) ? library.sort : "recent",
    pins: Array.isArray(library.pins) ? library.pins.filter(id => typeof id === "string").slice(-500) :
      [],
    opened: Object.fromEntries(Object.entries(library.opened || {}).filter(([id, value]) => id.length <
      200 && Number.isFinite(value) && value >= 0).slice(-500))
  };
  const el = (tag, text, cls) => app.element(tag, text, cls);
  const studying = () => !window.CoeusWorkspace.isExamMode();

  function control(text, action) {
    const node = el("button", text, "quiet");
    node.type = "button";
    node.addEventListener("click", () => {
      if (studying()) action();
    });
    return node;
  }

  function activeId() {
    return app.state.course?.id || decodeURIComponent(window.location.pathname.match(
      /^\/courses\/([^/]+)/)?.[1] || "");
  }

  function libraryView(data = courses) {
    courses = data;
    if (!studying()) return;
    const query = $("library-query").value.trim().toLocaleLowerCase(),
      active = activeId();
    const matched = courses.filter(c => c.title.toLocaleLowerCase().includes(query));
    const visible = courses.filter(c => matched.includes(c) || c.id === active);
    visible.sort((a, b) => {
      const pins = Number(library.pins.includes(b.id)) - Number(library.pins.includes(a.id));
      if (pins) return pins;
      if (library.sort === "title") return a.title.localeCompare(b.title) || a.id.localeCompare(b.id);
      const score = c => library.sort === "recent" ? library.opened[c.id] || 0 : Date.parse(c
        .created_at) || 0;
      return score(b) - score(a) || (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) ||
        0) || a.title.localeCompare(b.title);
    });
    const scroll = $("courses").scrollTop || 0;
    // Keep the live outline connected before removing its old course wrapper.
    // getElementById cannot find a node once replaceChildren detaches that wrapper.
    const outline = $("outline");
    $("outline-home").append(outline);
    $("courses").replaceChildren();
    for (const course of visible) {
      const box = el("div", undefined, course.id === active ? "current-course library-course" :
        "library-course");
      box.dataset.courseId = course.id;
      const anchor = app.link(course.title, `/courses/${encodeURIComponent(course.id)}`);
      if (course.id === active) anchor.setAttribute("aria-current", "page");
      const pinned = library.pins.includes(course.id);
      const pin = control(pinned ? "Pinned" : "Pin", () => {
        library.pins = pinned ? library.pins.filter(id => id !== course.id) : [...library.pins, course
          .id
        ].slice(-500);
        write("coeus.library", library);
        libraryView();
        document.getElementById(`library-pin-${course.id}`)?.focus();
      });
      pin.id = `library-pin-${course.id}`;
      pin.setAttribute("aria-label", `${pinned ? "Unpin" : "Pin"} ${course.title}`);
      pin.setAttribute("aria-pressed", String(pinned));
      box.append(anchor, pin, el("span", library.opened[course.id] ?
        `Last opened: ${new Date(library.opened[course.id]).toLocaleString()}` :
        "Not opened on this device", "course-recency"));
      if (course.id === active) {
        if (!matched.includes(course)) box.append(el("p", "Current course (outside filter)",
          "fine-print"));
        box.append(outline);
      }
      $("courses").append(box);
    }
    if (!courses.length) $("courses").append(el("p", "No courses yet.", "muted"));
    else if (!matched.length) $("courses").append(el("p",
      "No courses match this filter. Clear it to see the library.", "muted"));
    $("library-results").textContent = query ?
      `${matched.length} matching course(s).${active && !matched.some(c => c.id === active) ? " Current course kept visible." : ""}` :
      `${courses.length} saved course(s).`;
    $("courses").scrollTop = scroll;
  }

  function saveOutline() {
    if (courseId && studying()) write(`coeus.navigation.${courseId}`, navigation);
  }

  function bindCourse(course) {
    const id = course.id;
    if (courseId !== id) {
      courseId = id;
      const stored = read(`coeus.navigation.${id}`);
      navigation = {
        expanded: Object.fromEntries(Object.entries(stored?.expanded || {}).filter(([key, value]) => key
          .length < 200 && typeof value === "boolean")),
        scroll: Number.isFinite(stored?.scroll) ? Math.max(0, stored.scroll) : 0,
        outlineOpen: typeof stored?.outlineOpen === "boolean" ? stored.outlineOpen : true
      };
      $("outline-query").value = "";
    }
    if (visited !== id) {
      visited = id;
      library.opened[id] = Date.now();
      library.opened = Object.fromEntries(Object.entries(library.opened).sort((a, b) => b[1] - a[1])
        .slice(0, 500));
      write("coeus.library", library);
      libraryView();
    }
  }

  function branch(id, title, type, defaultOpen) {
    const node = el("details", undefined, type),
      heading = el("summary", title);
    node.id = `outline-${id}`;
    node.open = Object.hasOwn(navigation.expanded, id) ? navigation.expanded[id] : defaultOpen;
    node.append(heading);
    const record = {
      id,
      title,
      node,
      heading,
      children: [],
      forced: false
    };
    node.addEventListener("toggle", () => {
      if (!studying() || record.forced || node.open === navigation.expanded[id]) return;
      navigation.expanded[id] = node.open;
      saveOutline();
    });
    return record;
  }

  function filterOutline() {
    if (!studying()) return;
    const query = $("outline-query").value.trim().toLocaleLowerCase();
    let matches = 0;
    for (const chapter of branches) {
      const chapterMatch = chapter.title.toLocaleLowerCase().includes(query);
      for (const unit of chapter.children) {
        const unitMatch = chapterMatch || unit.title.toLocaleLowerCase().includes(query);
        for (const lesson of unit.children) {
          lesson.row.hidden = !!query && !unitMatch && !lesson.title.toLocaleLowerCase().includes(query);
          if (!lesson.row.hidden) matches++;
        }
        unit.node.hidden = !unit.children.some(c => !c.row.hidden);
        unit.forced = !!query;
        unit.node.open = query ? !unit.node.hidden : Object.hasOwn(navigation.expanded, unit.id) ?
          navigation.expanded[unit.id] : unit.defaultOpen;
      }
      chapter.node.hidden = !chapter.children.some(u => !u.node.hidden);
      chapter.forced = !!query;
      chapter.node.open = query ? !chapter.node.hidden : Object.hasOwn(navigation.expanded, chapter.id) ?
        navigation.expanded[chapter.id] : chapter.defaultOpen;
    }
    $("outline-results").textContent = query ?
      `${matches} matching lesson(s). Only titles and access status are searched.` : "";
  }

  function jump(id = current) {
    if (!studying()) return;
    const lesson = lessons.find(c => c.id === id);
    if (!lesson) return;
    $("outline-query").value = "";
    filterOutline();
    $("outline").open = true;
    for (const record of [lesson.chapter, lesson.unit]) {
      navigation.expanded[record.id] = true;
      record.node.open = true;
    }
    saveOutline();
    lesson.anchor.focus();
    lesson.row.scrollIntoView({
      block: "nearest",
      behavior: "auto"
    });
  }

  function neighbors() {
    const index = lessons.findIndex(c => c.id === current);
    $("lesson-navigation").hidden = !studying() || index < 0;
    if (index < 0) return;
    const lesson = lessons[index];
    $("lesson-breadcrumb").replaceChildren(app.link(app.state.course.plan.title,
        `/courses/${encodeURIComponent(courseId)}`),
      el("span", "/", "breadcrumb-separator"), control(lesson.chapter.title, () => jump(lesson.id)),
      el("span", "/", "breadcrumb-separator"), control(lesson.unit.title, () => jump(lesson.id)));
    $("lesson-neighbors").replaceChildren();
    const actions = [
      ["Previous lesson", lessons[index - 1]],
      ["Next lesson", lessons[index + 1]]
    ];
    for (const [label, target] of actions) {
      const node = target?.status.unlocked ? app.link(label,
        `/courses/${encodeURIComponent(courseId)}/lessons/${encodeURIComponent(target.id)}`) : control(
        label, () => {});
      node.disabled = !target?.status.unlocked;
      node.title = target ?
        `${target.title}${target.status.unlocked ? "" : " - pass the preceding lesson tests first"}` :
        `No ${label.toLocaleLowerCase()}`;
      $("lesson-neighbors").append(node);
    }
    const next = lessons[index + 1];
    $("lesson-navigation-status").textContent = next && !next.status.unlocked ?
      `Next: ${next.title}. Pass the preceding lesson tests to unlock it.` : next ?
      `Next: ${next.title}` : "This is the final lesson in this course.";
  }

  function outline(course, selected) {
    bindCourse(course);
    current = selected;
    branches = [];
    lessons = [];
    $("outline").open = navigation.outlineOpen;
    $("plan").replaceChildren();
    for (const [ci, chapter] of course.plan.chapters.entries()) {
      const hasCurrent = chapter.units.some(u => u.concepts.some(c => c.id === current));
      const chapterRecord = branch(chapter.id, chapter.title, "chapter", hasCurrent || (!current && ci ===
        0));
      chapterRecord.defaultOpen = hasCurrent || (!current && ci === 0);
      for (const [ui, unit] of chapter.units.entries()) {
        const defaultOpen = unit.concepts.some(c => c.id === current) || (!current && ci === 0 && ui ===
          0);
        const unitRecord = branch(unit.id, unit.title, "unit", defaultOpen);
        unitRecord.defaultOpen = defaultOpen;
        for (const concept of unit.concepts) {
          const status = course.progress[concept.id];
          const row = el("div", undefined, "concept");
          const anchor = status.unlocked ? app.link(concept.title,
            `/courses/${encodeURIComponent(course.id)}/lessons/${encodeURIComponent(concept.id)}`) : el(
            "span", concept.title, "locked-lesson");
          anchor.tabIndex = status.unlocked ? 0 : -1;
          if (concept.id === current) anchor.setAttribute("aria-current", "step");
          row.append(anchor, el("span", !status.unlocked ? "Locked" : status.needs_remediation ?
            "Practice needed" : status.mastered ? "Passed" : "Ready", "badge"));
          const entry = {
            ...concept,
            row,
            anchor,
            status,
            chapter: chapterRecord,
            unit: unitRecord
          };
          unitRecord.children.push(entry);
          lessons.push(entry);
          unitRecord.node.append(row);
        }
        const test = app.button("Unit test", () => app.startExam("unit", unit.id));
        test.disabled = !unit.concepts.every(c => course.progress[c.id].mastered);
        unitRecord.node.append(test);
        chapterRecord.children.push(unitRecord);
        chapterRecord.node.append(unitRecord.node);
      }
      const test = app.button("Chapter test", () => app.startExam("chapter", chapter.id));
      test.disabled = !chapter.units.every(u => u.concepts.every(c => course.progress[c.id].mastered));
      chapterRecord.node.append(test);
      branches.push(chapterRecord);
      $("plan").append(chapterRecord.node);
    }
    $("outline-current").disabled = !lessons.some(c => c.id === current);
    filterOutline();
    neighbors();
    $("courses").scrollTop = navigation.scroll;
  }

  function setExpanded(value) {
    $("outline-query").value = "";
    for (const ch of branches)
      for (const item of [ch, ...ch.children]) {
        item.forced = false;
        navigation.expanded[item.id] = value;
        item.node.open = value;
      }
    saveOutline();
    filterOutline();
  }

  function init(options) {
    app = options;
    $("library-sort").value = library.sort;
    $("library-query").addEventListener("input", () => libraryView());
    $("library-clear").addEventListener("click", () => {
      $("library-query").value = "";
      libraryView();
      $("library-query").focus();
    });
    $("library-sort").addEventListener("change", () => {
      if (!studying()) return;
      library.sort = $("library-sort").value;
      write("coeus.library", library);
      libraryView();
    });
    $("outline-query").addEventListener("input", filterOutline);
    $("outline-clear").addEventListener("click", () => {
      $("outline-query").value = "";
      filterOutline();
    });
    $("outline-current").addEventListener("click", () => jump());
    $("outline-expand").addEventListener("click", () => {
      if (studying()) setExpanded(true);
    });
    $("outline-collapse").addEventListener("click", () => {
      if (studying()) setExpanded(false);
    });
    $("outline").addEventListener("toggle", () => {
      if (!courseId || !studying()) return;
      navigation.outlineOpen = $("outline").open;
      saveOutline();
    });
    $("courses").addEventListener("scroll", () => {
      if (!courseId || !studying()) return;
      navigation.scroll = Math.max(0, Math.round($("courses").scrollTop || 0));
      saveOutline();
    });
  }
  return {
    init,
    libraryView,
    outline,
    jump
  };
})();
