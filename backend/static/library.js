"use strict";

window.CoeusLibrary = (() => {
  const $ = id => document.getElementById(id);
  let app, selected = [],
    preview, visualBox, visualContent, evalBox, evalContent, timing = false,
    lastActivity = Date.now(),
    lastSample = Date.now();
  let pendingImport;
  try {pendingImport = localStorage.getItem("coeus.importJob");} catch { /* The current session still tracks its import. */ }
  const sessions = new Map();
  const el = (tag, text, cls) => app.element(tag, text, cls);

  function invalidate() {
    preview = null;
    $("import-status").textContent = "Preview the selected files before generation.";
  }

  function pick(input) {
    selected = Array.from(input.files || []).map(file => ({
      file,
      path: file.webkitRelativePath || file.name,
      include: /\.pdf$/i.test(file.name)
    }));
    invalidate();
    selectionList();
  }

  function selectionList(rows = []) {
    $("import-files").replaceChildren();
    let includedIndex = 0;
    selected.forEach((item, index) => {
      const row = item.include ? rows[includedIndex++] : null;
      const label = el("label"),
        check = el("input");
      check.type = "checkbox";
      check.checked = item.include;
      check.addEventListener("change", () => {
        item.include = check.checked;
        invalidate();
      });
      label.append(check, document.createTextNode(
        `${index+1}. ${item.path} - ${Math.ceil(item.file.size/1024)} KB${/\.pdf$/i.test(item.file.name)?"":" (unsupported file, excluded)"}`
      ));
      if (row) label.append(el("span", row.error || (row.duplicate_of !== null ?
          ` Duplicate of selected file ${row.duplicate_of+1}` :
          ` - ${row.pages} pages - ${row.sha256?.slice(0,8)||""}`), row.error || row
        .duplicate_of !== null ? "warning" : "fine-print"));
      $("import-files").append(label);
    });
  }
  async function previewImport() {
    const included = selected.filter(f => f.include);
    if (!included.length) throw new Error("Select one or more PDFs or a PDF folder.");
    const form = new FormData();
    for (const item of included) form.append("files", item.file, item.path);
    const data = await app.api("/api/imports/preview", {
      method: "POST",
      body: form
    });
    preview = data.valid ? data.import_id : null;
    selectionList(data.files);
    $("import-status").textContent =
      `${data.pages} pages · ${data.characters} extracted characters · ${(data.bytes/1024/1024).toFixed(2)} MB. ${data.errors.join(" ")} ${data.valid?"Ready to generate.":"Remove invalid/duplicate files and preview again."} ${data.notice}`;
  }
  async function startImport() {
    $("import-error").hidden = true;
    try {
      if (!preview) throw new Error("Preview the selected PDFs and resolve any errors first.");
      const setup = app.connectionReadiness();
      $("import-error").dataset.kind = setup ? "setup" : "request";
      if (setup) {app.state.focusAfter = "configure-import"; throw new Error(setup);}
      await window.CoeusStudy.checkConnection();
      const job = await app.api(`/api/imports/${preview}/start`, {
        method: "POST",
        body: {goal: $("goal").value, retain_pdf: $("retain-pdf").checked, source_policy: $("source-policy").value}
      });
      pendingImport = job.id;
      try {localStorage.setItem("coeus.importJob", job.id);} catch { /* Session progress remains visible. */ }
      $("import-ready").hidden = true;
      $("import-status").textContent = "Preparing your course. You can leave this page; your work is saved.";
      /* Generation tasks stay minimized; course completion has its own handoff. */
      await window.CoeusRecovery.loadJobs();
      if (job.status === "succeeded") courseReady(job.id, job.result?.course_id);
    } catch (error) {
      $("import-error").textContent = error.message;
      $("import-error").hidden = false;
      throw error;
    }
  }
  function courseReady(jobId, courseId) {
    if (!courseId || pendingImport !== jobId) return;
    const title = app.state.courses?.find(course => course.id === courseId)?.title || "Your course";
    $("import-status").textContent = "Course ready.";
    $("import-ready").hidden = false;
    $("import-ready-status").textContent = `${title} is ready. Start your first lesson whenever you like.`;
    $("import-ready-link").href = `/courses/${encodeURIComponent(courseId)}`;
    $("import-ready-link").dataset.courseId = courseId;
    // The first-course welcome area also leads straight into the new material.
    if (!app.state.course) {
      $("welcome-open").hidden = false;
      $("welcome-open").textContent = `Start learning ${title}`;
      $("welcome-open").href = `/courses/${encodeURIComponent(courseId)}`;
      $("welcome-open").dataset.courseId = courseId;
    }
  }
  function startReadyCourse(event) {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const id = event.currentTarget?.dataset.courseId || event.target.dataset.courseId;
    if (!id) return;
    event.preventDefault();
    app.run(async () => {
      await window.CoeusRecovery.flush();
      const next = await app.api(`/api/courses/${id}/next`);
      window.location.assign(`/courses/${encodeURIComponent(id)}${next.concept_id ? `/lessons/${encodeURIComponent(next.concept_id)}${next.type === "recall" ? "?activity=recall" : ""}` : ""}`);
    });
  }
  async function notes(target = $("notebook-entries")) {
    const rows = await app.api(
      `/api/notebook${app.state.course?`?course_id=${encodeURIComponent(app.state.course.id)}`:""}`);
    target.replaceChildren();
    for (const row of rows) {
      const card = el("details", undefined, "evidence-card");
      card.append(el("summary",
        `Personal ${row.kind} - ${row.concept_title || "Lesson"} - ${new Date(row.updated_at).toLocaleString()}`
      ));
      if (row.quote) card.append(el("blockquote", row.quote));
      const label = el("label", "Your note"),
        body = el("textarea");
      body.maxLength = 10000;
      body.value = row.body;
      label.append(body);
      if (row.url) card.append(app.link(`Return to ${row.concept_title||"bookmarked context"}`, row
        .url));
      if (row.citations && JSON.parse(row.citations).length) app.cited(card, {
        text: "Source references for this entry",
        citations: JSON.parse(row.citations)
      });
      card.append(label, app.button("Save note", async () => {
        await app.api(`/api/notebook/${row.id}`, {
          method: "PUT",
          body: {
            body: body.value
          }
        });
        await notes(target);
      }), app.button("Delete entry", async () => {
        if (!confirm("Delete this personal notebook entry?")) return;
        await app.api(`/api/notebook/${row.id}`, {
          method: "DELETE"
        });
        await notes(target);
      }));
      target.append(card);
    }
    if (!rows.length) target.append(el("p", "No personal entries in this view."));
  }
  async function openNotebook(forceSearch = false) {
    if (app.state.course && !forceSearch) return window.CoeusCourseNotebook.open();
    $("notebook-panel").hidden = false;
    $("note-form").hidden = !app.state.concept;
    await notes();
    app.state.focusAfter = "notebook-title";
  }

  function bookmark(kind, id, source = null) {
    const concept = app.state.concept;
    const button = app.button("Bookmark", async () => {
      await app.api(`/api/concepts/${concept}/notebook`, {
        method: "POST",
        body: {
          kind: "bookmark",
          anchor_kind: kind,
          anchor_id: String(id),
          ...(source ? {
            source_id: source.source_id,
            page: source.page,
            quote: source.quote
          } : {})
        }
      });
      await window.CoeusCourseNotebook.refreshEntries();
      button.textContent = "Bookmarked";
      button.disabled = true;
    });
    button.setAttribute("aria-label",
      `Bookmark this ${kind === "message" ? "discussion message" : kind === "source" ? "source quotation" : "lesson passage"}`
    );
    return button;
  }

  function svgNode(tag, attrs = {}, text) {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function numberLabel(value) {
    if (value !== 0 && (Math.abs(value) < .001 || Math.abs(value) >= 10000)) return value.toExponential(
    2);
    return value.toLocaleString(undefined, {
      maximumSignificantDigits: 4
    });
  }

  function plot(points, spec) {
    const wrapper = el("div", undefined, "visual-plot");
    const svg = svgNode("svg", {
      viewBox: "0 0 780 390",
      role: "img",
      "aria-label": spec.alternative
    });
    const xs = points.map(p => p.x),
      ys = points.map(p => p.y);
    const xmin = Math.min(...xs),
      xmax = Math.max(...xs),
      ymin = Math.min(0, ...ys),
      ymax = Math.max(...ys);
    const xrange = xmax - xmin || 1,
      yrange = ymax - ymin || 1;
    svg.append(svgNode("path", {
      d: "M100 35V305H740",
      class: "plot-axis",
      fill: "none"
    }));
    for (let i = 0; i <= 5; i++) {
      const x = 100 + i * 128,
        y = 305 - i * 54;
      svg.append(svgNode("line", {
          x1: 100,
          y1: y,
          x2: 740,
          y2: y,
          class: "plot-grid"
        }),
        svgNode("text", {
          x,
          y: 332,
          "text-anchor": "middle"
        }, numberLabel(xmin + xrange * i / 5)),
        svgNode("text", {
          x: 88,
          y: y + 5,
          "text-anchor": "end"
        }, numberLabel(ymin + yrange * i / 5)));
    }
    const positions = points.map(p => ({
      x: 100 + (p.x - xmin) / xrange * 640,
      y: 305 - (p.y - ymin) / yrange * 270
    }));
    svg.append(svgNode("path", {
      d: positions.map((p, i) => `${i?"L":"M"}${p.x},${p.y}`).join(" "),
      class: "plot-line",
      fill: "none"
    }));
    for (const [i, p] of positions.entries()) {
      const description =
        `${points[i].label?points[i].label+": ":""}${spec.x_label} ${numberLabel(points[i].x)}, ${spec.y_label} ${numberLabel(points[i].y)}`;
      const point = svgNode("circle", {
        cx: p.x,
        cy: p.y,
        r: 5,
        class: "plot-point",
        tabindex: 0,
        "aria-label": description
      });
      point.append(svgNode("title", {}, description));
      svg.append(point);
    }
    svg.append(svgNode("text", {
      x: 420,
      y: 375,
      "text-anchor": "middle"
    }, "X"), svgNode("text", {
      x: 100,
      y: 22
    }, "Y"));
    wrapper.append(el("p", `Y: ${spec.y_label}`, "visual-axis-label"), svg, el("p", `X: ${spec.x_label}`,
      "visual-axis-label"));
    return wrapper;
  }

  function relationshipMap(spec) {
    const map = el("div", undefined, "relationship-map"),
      nodes = new Map(spec.nodes.map(n => [n.id, n]));
    const connected = new Set();
    for (const node of spec.nodes) {
      const outgoing = spec.edges.filter(e => e.source === node.id);
      if (!outgoing.length) continue;
      connected.add(node.id);
      const group = el("section", undefined, "relationship-group");
      group.append(el("h4", node.label));
      const links = el("ul");
      for (const edge of outgoing) {
        connected.add(edge.target);
        const row = el("li");
        row.append(el("span", edge.label || "Connected to", "relationship-label"), el("span", "\u2192",
          "relationship-arrow"), el("strong", nodes.get(edge.target)?.label || edge.target));
        links.append(row);
      }
      group.append(links);
      map.append(group);
    }
    for (const node of spec.nodes)
      if (!connected.has(node.id)) map.append(el("p", node.label, "standalone-concept"));
    return map;
  }

  function compute(tree, x) {
    if ("number" in tree) return tree.number;
    if (tree.variable) return x;
    const a = tree.left ? compute(tree.left, x) : compute(tree.value, x),
      b = tree.right ? compute(tree.right, x) : 0;
    const ops = {
      add: () => a + b,
      sub: () => a - b,
      mul: () => a * b,
      div: () => a / b,
      pow: () => a ** b,
      neg: () => -a,
      pos: () => a
    };
    const value = ops[tree.op]?.();
    if (!Number.isFinite(value) || Math.abs(value) > 1e12) throw new Error(
      "This value is outside the checked numerical range.");
    return value;
  }

  function dataTable(points, spec) {
    const table = el("table"),
      head = el("tr");
    head.append(el("th", "Source value / item"), el("th", spec.x_label), el("th", spec.y_label));
    table.append(head);
    for (const p of points) {
      const row = el("tr");
      row.append(el("td", p.label || ""), el("td", String(p.x)), el("td", String(p.y)));
      table.append(row);
    }
    return table;
  }

  function renderVisual(row) {
    const spec = row.spec,
      box = el("figure", undefined, "course-visual");
    box.append(el("h3", spec.title), el("p", spec.kind === "source_page" ? "Original source page" :
      "Generated illustration · independently checked", "fine-print"));
    if (spec.purpose) box.append(el("p", spec.purpose, "visual-purpose"));
    if (spec.reading_guide) box.append(el("p", `How to read this: ${spec.reading_guide}`,
      "visual-reading-guide"));
    if (spec.kind === "diagram") {
      box.append(el("p",
        "Each concept below leads to its connected ideas through the named relationship.",
        "fine-print"), relationshipMap(spec));
    }
    const legacyStatic = spec.kind === "simulation" && (spec.points || []).length > 0;
    if (spec.kind === "chart" || legacyStatic) box.append(plot(spec.points, spec), dataTable(spec.points,
      spec));
    if (legacyStatic) box.append(el("p",
      "Saved source values are shown directly; these are not an interactive prediction.", "fine-print"
      ));
    if (spec.kind === "simulation" && !legacyStatic) {
      const label = el("label", spec.x_label),
        slider = el("input"),
        output = el("output"),
        drawing = el("div");
      slider.type = "range";
      slider.min = spec.minimum;
      slider.max = spec.maximum;
      slider.step = (spec.maximum - spec.minimum) / 100;
      slider.value = spec.minimum;
      label.append(slider);
      output.setAttribute("aria-live", "polite");
      const update = () => {
        try {
          const x = Number(slider.value),
            y = compute(row.formula, x);
          output.textContent =
            `${spec.x_label} = ${x.toPrecision(4)}; ${spec.y_label} = ${y.toPrecision(4)}`;
          const points = Array.from({
            length: 11
          }, (_, i) => {
            const t = spec.minimum + (spec.maximum - spec.minimum) * i / 10;
            return {
              x: t,
              y: compute(row.formula, t)
            };
          });
          drawing.replaceChildren(plot(points, spec), dataTable(points, spec));
        } catch (error) {
          output.textContent = error.message;
        }
      };
      slider.addEventListener("input", update);
      update();
      box.append(el("p", `Relationship: ${spec.expression}`), label, output, drawing);
    }
    if (spec.kind === "source_page") {
      const r = spec.caption.citations[0],
        image = el("img");
      image.alt = spec.alternative;
      image.loading = "lazy";
      image.className = "source-page-image";
      image.src = `/api/sources/${encodeURIComponent(r.source_id)}/pages/${r.page}/image`;
      image.addEventListener("error", () => {
        image.hidden = true;
        box.append(el("p",
          "The source-page snapshot is unavailable. Use Open source page to view or attach the original PDF.",
          "warning"));
      });
      box.append(image, app.button("Open source page in reference pane", () => app.showSource(r)));
    }

    box.append(el("p", spec.alternative));
    const caption = el("figcaption");
    app.cited(caption, spec.caption);
    box.append(caption, el("p",
      "A model check is a quality screen, not proof of factual correctness. Check the linked evidence.",
      "fine-print"));
    box.append(window.CoeusReading.control(box,app.button));
    return box;
  }
  async function refreshVisuals() {
    if (!app.state.concept || window.CoeusWorkspace.isExamMode()) return;
    const rows = await app.api(`/api/concepts/${app.state.concept}/visuals`);
    for (let i = 0; i < (app.state.lessonSections || []).length; i++) {
      $("section-visuals-" + i).replaceChildren();
    }
    if (visualContent) visualContent.replaceChildren(el("p", rows.length ?
      `${rows.length} checked illustration(s) embedded beside the relevant lesson passages.` :
      "No illustrations yet. Generate visuals when a graphical explanation would help."));
    for (const row of rows) {
      const sections = app.state.lessonSections || [];
      if (!sections.length) continue;
      // Older saved visuals have no placement: use shared citation evidence.
      let index = row.spec.section_index;
      if (!Number.isInteger(index) || index >= sections.length) {
        index = sections.findIndex(section => section.citations.some(c => row.spec.caption.citations
          .some(r => r.source_id === c.source_id && r.page === c.page)));
      }
      $("section-visuals-" + Math.max(0, index)).append(renderVisual(row));
    }
  }

  async function refreshEvaluations() {
    if (!evalBox?.open || !app.state.concept) return;
    const rows = await app.api(`/api/concepts/${app.state.concept}/evaluations`);
    evalContent.replaceChildren();
    for (const protocol of rows) {
      const card = el("div", undefined, "evidence-card");
      card.append(el("p",
        `Delayed observation after ${protocol.delay_days} day(s). Due: ${protocol.due_at?new Date(protocol.due_at).toLocaleString():"after immediate phase"}. Active-view time: ${protocol.active_seconds===null?"not observed":`${protocol.active_seconds} seconds`}.`
      ));
      for (const phase of ["immediate", "delayed", "transfer"]) {
        const result = protocol.phases[phase];
        if (result) card.append(el("p",
          `${phase}: ${result.score===null?(result.left?"left without an observation":"in progress"):`${Math.round(result.score*100)}%`}`
        ));
        else {
          const button = app.button(`Start ${phase} observation`, async () => {
            await window.CoeusRecovery.flush();
            const attempt = await app.api(`/api/evaluations/${protocol.id}/${phase}/start`, {
              method: "POST"
            });
            await app.renderExam(attempt);
          });
          button.disabled = phase === "delayed" ? (!protocol.due_at || new Date(protocol.due_at) >
            new Date()) : phase === "transfer" ? !protocol.phases.delayed?.submitted_at : false;
          card.append(button);
        }
      }
      card.append(el("p", protocol.notice, "fine-print"));
      evalContent.append(card);
    }
    if (!rows.length) evalContent.append(el("p",
      "No evaluation protocol. Generate one only if you want to measure later recall and transfer."
    ));
  }

  function lessonTools(parent) {
    visualBox = el("details", undefined, "lesson-quality");
    visualBox.append(el("summary", "Visual explanations"));
    const controls = el("div");
    controls.append(app.button("Generate checked visuals (uses API)", async () => {
      await app.saveConnection();
      await app.api(`/api/jobs/visuals/${app.state.concept}`, {
        method: "POST"
      });
      /* Generation stays in the background until the learner opens its panel. */
      await window.CoeusRecovery.loadJobs();
    }), app.button("Load saved visuals", refreshVisuals), app.button(
      "Replace illustrations (uses API)", async () => {
        if (!confirm(
            "Generate replacement illustrations using the selected model? Existing illustrations remain until the replacements pass their checks. API usage may be billed."
            )) return;
        await app.saveConnection();
        await app.api(`/api/jobs/visuals/${app.state.concept}?replace=true`, {
          method: "POST"
        });
        await window.CoeusRecovery.loadJobs();
      }));
    visualContent = el("div");
    visualBox.append(controls, visualContent);
    visualBox.addEventListener("toggle", () => {
      if (visualBox.open) app.run(refreshVisuals);
    });
    parent.append(visualBox);
    evalBox = el("details", undefined, "lesson-quality");
    evalBox.append(el("summary", "Optional learning evaluation"), el("p",
      "Separate, single-use immediate, delayed and transfer checks. They do not unlock lessons or prove that this tool caused improvement. Generation uses several API calls.",
      "fine-print"));
    const label = el("label", "Days before delayed recall"),
      days = el("input");
    days.type = "number";
    days.min = 1;
    days.max = 60;
    days.value = 3;
    label.append(days);
    evalContent = el("div");
    evalBox.append(label, app.button("Prepare opt-in evaluation (uses API)", async () => {
      await app.saveConnection();
      await app.api(`/api/jobs/evaluations/${app.state.concept}`, {
        method: "POST",
        body: {
          delay_days: Number(days.value)
        }
      });
      /* Generation stays in the background until the learner opens its panel. */
      await window.CoeusRecovery.loadJobs();
    }), app.button("Refresh evaluation", refreshEvaluations), evalContent);
    evalBox.addEventListener("toggle", () => {
      if (evalBox.open) app.run(refreshEvaluations);
    });
    parent.append(evalBox);
  }
  async function heartbeat() {
    const current = Date.now(),
      seconds = Math.min(30, Math.floor((current - lastSample) / 1000));
    lastSample = current;
    if (!timing || !app.state.concept || document.visibilityState === "hidden" || document.hasFocus?.
      () === false || current - lastActivity > 60000 || $("settings-dialog").open) return;
    let session = sessions.get(app.state.concept);
    if (!session) {
      session = {
        id: crypto.randomUUID(),
        sequence: 0
      };
      sessions.set(app.state.concept, session);
    }
    await app.api(`/api/concepts/${app.state.concept}/study-time`, {
      method: "POST",
      body: {
        session_id: session.id,
        sequence: ++session.sequence,
        seconds
      }
    });
  }
  async function resumeTime() {
    const value = await app.api("/api/study-time/settings");
    timing = value.enabled;
    $("measure-study-time").checked = timing;
  }

  function beginTime() {
    lastSample = Date.now();
    if (timing) heartbeat().catch(() => {});
  }

  function init(options) {
    app = options;
    $("configure-import").addEventListener("click", () => window.CoeusWorkspace.openSettings("configure-import"));
    for (const id of ["welcome-open", "import-ready-link"]) $(id).addEventListener("click", startReadyCourse);
    $("pdf").addEventListener("change", () => pick($("pdf")));
    $("pdf-folder").addEventListener("change", () => pick($("pdf-folder")));
    $("preview-import").addEventListener("click", () => app.run(previewImport));
    $("open-notebook").addEventListener("click", () => app.run(openNotebook));
    $("close-notebook").addEventListener("click", () => {
      $("notebook-panel").hidden = true;
      $("open-notebook").focus();
    });
    $("search-form").addEventListener("submit", event => {
      event.preventDefault();
      app.run(async () => {
        const rows = await app.api(
          `/api/search?q=${encodeURIComponent($("search-query").value)}${app.state.course?`&course_id=${encodeURIComponent(app.state.course.id)}`:""}`
        );
        $("search-results").replaceChildren();
        for (const row of rows) {
          const card = el("div", undefined, "evidence-card");
          card.append(app.link(`${row.title} · ${row.kind}`, row.url), el("p", row.snippet));
          $("search-results").append(card);
        }
        if (!rows.length) $("search-results").append(el("p", "No matching unlocked material."));
      });
    });
    $("note-form").addEventListener("submit", event => {
      event.preventDefault();
      app.run(async () => {
        if (!app.state.concept) throw new Error("Open a lesson first.");
        await app.api(`/api/concepts/${app.state.concept}/notebook`, {
          method: "POST",
          body: {
            kind: "note",
            body: $("note-body").value
          }
        });
        $("note-body").value = "";
        await notes();
      });
    });
    $("measure-study-time").addEventListener("change", () => app.run(async () => {
      const value = await app.api("/api/study-time/settings", {
        method: "PUT",
        body: {
          enabled: $("measure-study-time").checked
        }
      });
      timing = value.enabled;
      lastActivity = Date.now();
      beginTime();
    }));
    for (const name of ["keydown", "pointerdown", "scroll"]) document.addEventListener?.(name, () => {
      lastActivity = Date.now();
    }, true);
    document.addEventListener?.("visibilitychange", () => {
      lastSample = Date.now();
    });
    setInterval(() => heartbeat().catch(() => {}), 15000);
  }
  return {
    init,
    startImport,
    courseReady,
    bookmark,
    openNotebook,
    openSearch: () => openNotebook(true),
    courseEntries: () => notes($("course-notebook-entries")),
    lessonTools,
    refreshVisuals,
    refreshEvaluations,
    resumeTime,
    beginTime
  };
})();
