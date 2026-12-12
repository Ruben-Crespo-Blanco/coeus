"use strict";

window.CoeusCourseNotebook = (() => {
  const $ = id => document.getElementById(id);
  let app, courseId, revision = 0,
    loaded = false,
    conflict = false;
  let savedBody = "",
    timer, saving, loading, draftRevision = 0,
    recovered = false;
  const key = () => `coeus.courseNotebook.${courseId}`;
  const dirty = () => loaded && $("course-notebook-body").value !== savedBody;
  const notice = text => {
    if ($("course-notebook-status").textContent !== text) $("course-notebook-status").textContent =
    text;
  };

  function remember() {
    try {
      if (dirty()) localStorage.setItem(key(), JSON.stringify({
        body: $("course-notebook-body").value,
        revision: conflict ? draftRevision : revision
      }));
      else localStorage.removeItem(key());
    } catch {
      /* Saving still works; surface failures without losing the editor text. */ }
  }

  async function load() {
    if (loading) {
      await loading;
      if (!loaded) return load();
      return;
    }
    loading = loadDocument();
    try {
      await loading;
    } finally {
      loading = null;
    }
  }

  async function loadDocument() {
    if (!courseId || loaded || window.CoeusWorkspace.isExamMode()) return;
    const id = courseId;
    notice("Loading course notes...");
    const value = await app.api(`/api/courses/${encodeURIComponent(id)}/notebook`);
    if (id !== courseId || window.CoeusWorkspace.isExamMode()) return;
    revision = value.revision;
    draftRevision = revision;
    savedBody = value.body;
    $("course-notebook-body").value = value.body;
    loaded = true;
    $("course-notebook-body").disabled = false;
    let draft;
    try {
      draft = JSON.parse(localStorage.getItem(key()) || "null");
    } catch {
      /* Ignore corrupt recovery data. */ }
    if (draft && Number.isSafeInteger(draft.revision) && draft.revision >= 0 && typeof draft.body ===
      "string" && draft.body.length <= 100000 && draft.body !== savedBody) {
      $("course-notebook-body").value = draft.body;
      conflict = draft.revision !== revision;
      draftRevision = draft.revision;
      recovered = true;
    }
    restoreEditorPosition(); refreshTools();
    notice(conflict ?
      "Recovered unsaved notes, but the saved version changed. Copy your text before reloading the saved version." :
      recovered ? "Unsaved notes recovered on this device. Save when ready." :
      "Course notes saved. Shared across all lessons in this course.");
    $("reload-course-notebook").hidden = !conflict;
    $("save-course-notebook").disabled = conflict;
  }

  async function refreshEntries() {
    if (courseId && $("course-notebook-bookmarks").open && !window.CoeusWorkspace.isExamMode()) {
      await window.CoeusLibrary.courseEntries();
    }
  }

  async function courseChanged() {
    const id = app.state.course?.id;
    if (courseId !== id) {
      editorPosition();
      clearTimeout(timer);
      courseId = id;
      loaded = false;
      conflict = false;
      recovered = false;
      savedBody = "";
      $("course-notebook-body").value = "";
      $("course-notebook-body").disabled = true;
      $("course-notebook-entries").replaceChildren();
      $("reload-course-notebook").hidden = true;
    }
    $("course-notebook-label").textContent = app.state.course?.plan?.title || "Course notebook";
    $("course-notebook-export").href =
      `/api/notebook/export?course_id=${encodeURIComponent(courseId || "")}`;
    if ($("course-notebook-window").open) {
      await load();
      await refreshEntries();
    }
  }

  async function save() {
    clearTimeout(timer);
    if (saving) {
      await saving;
      if (dirty()) return save();
      return;
    }
    if (!dirty()) return;
    if (conflict) throw new Error(
      "Course notes changed in another tab. Copy your unsaved text before reloading the saved version."
      );
    if (window.CoeusWorkspace.isExamMode()) return;
    const body = $("course-notebook-body").value;
    const id = courseId;
    notice("Saving course notes...");
    saving = (async () => {
      try {
        const value = await app.api(`/api/courses/${encodeURIComponent(id)}/notebook`, {
          method: "PUT",
          body: {
            body,
            revision
          }
        });
        if (id !== courseId) return;
        revision = value.revision;
        savedBody = body;
        recovered = false;
        remember();
        notice(dirty() ? "Saving your latest changes..." :
          "Course notes saved. Shared across all lessons in this course.");
      } catch (error) {
        if (id === courseId) {
          conflict = error.status === 409;
          if (conflict) draftRevision = revision;
          $("reload-course-notebook").hidden = !conflict;
          $("save-course-notebook").disabled = conflict;
          remember();
          notice(
            `${error.message} Your unsaved text remains in this editor and is kept for recovery on this device when browser storage is available.`
            );
        }
        throw error;
      }
    })();
    try {
      await saving;
    } finally {
      saving = null;
    }
    if (dirty()) return save();
  }

  async function open() {
    if (!app.state.course) throw new Error("Choose a course to open its notebook.");
    window.CoeusWorkspace.openPane("notebook");
    await courseChanged();
    app.state.focusAfter = "course-notebook-body";
  }


  function editorPosition() {
    if (!loaded || !courseId) return;
    const editor = $("course-notebook-body");
    try {localStorage.setItem(`${key()}.position`, JSON.stringify({start:editor.selectionStart,end:editor.selectionEnd,scroll:editor.scrollTop}));} catch { /* Optional device-local position. */ }
  }
  function restoreEditorPosition() {
    const editor = $("course-notebook-body");
    try {
      const position = JSON.parse(localStorage.getItem(`${key()}.position`) || "null");
      if (position && Number.isSafeInteger(position.start) && Number.isSafeInteger(position.end)) {
        editor.setSelectionRange?.(Math.max(0,position.start), Math.min(editor.value.length,position.end));
        editor.scrollTop = Number.isFinite(position.scroll) ? Math.max(0,position.scroll) : 0;
      }
    } catch { /* Ignore damaged preferences. */ }
  }
  function refreshTools() {
    const value = $("course-notebook-body").value;
    $("notebook-headings").replaceChildren(newOption("", "Jump to a heading"));
    const headings = /^#{1,6}\s+(.+)$/gm;
    for (const match of value.matchAll(headings)) $("notebook-headings").append(newOption(String(match.index), match[1]));
    if (!$("notebook-preview").hidden) $("notebook-preview").replaceChildren(window.CoeusRender.render(value));
  }
  function newOption(value, label) {
    const option = document.createElement("option"); option.value = value; option.textContent = label; return option;
  }
  function changed() {
    if (!loaded || window.CoeusWorkspace.isExamMode()) return;
    remember(); editorPosition(); refreshTools();
    notice(conflict ? "Unsaved notes retained. Copy your changes before reloading the saved version." : "Saving course notes...");
    clearTimeout(timer);
    if (!conflict) timer = setTimeout(() => save().catch(() => {}), 600);
  }
  function insertText(text, start, end) {
    const editor = $("course-notebook-body");
    if (editor.value.length - (end-start) + text.length > 100000) throw new Error("This would exceed the notebook limit. Shorten the insertion first.");
    editor.focus({preventScroll:true});
    editor.setSelectionRange(start,end);
    // Native insertion joins the browser's undo history; no HTML is inserted.
    if (!document.execCommand?.("insertText", false, text)) editor.setRangeText(text,start,end,"end");
    changed();
  }
  function format(kind) {
    if (!loaded || window.CoeusWorkspace.isExamMode()) return;
    const editor = $("course-notebook-body"), start = editor.selectionStart, end = editor.selectionEnd;
    const selected = editor.value.slice(start,end);
    const value = ({heading:`## ${selected || "Heading"}`,list:(selected || "List item").split("\n").map(line=>`- ${line}`).join("\n"),emphasis:`**${selected || "emphasis"}**`,link:`[${selected || "link text"}](https://)`,code:`\n\x60\x60\x60\n${selected || "code"}\n\x60\x60\x60\n`})[kind];
    insertText(["heading","list"].includes(kind) && start > 0 && editor.value[start-1] !== "\n" ? `\n${value}` : value,start,end);
  }
  async function insertQuotation(text) {
    await open();
    const editor = $("course-notebook-body");
    const at = Number.isSafeInteger(editor.selectionEnd) ? editor.selectionEnd : editor.value.length;
    insertText(`\n\n${text}\n\n`,at,at);
    await save();
  }
  function findNote(direction) {
    if (!loaded || window.CoeusWorkspace.isExamMode()) return;
    const editor = $("course-notebook-body"), query = $("notebook-find").value.toLocaleLowerCase();
    if (!query) return;
    const text = editor.value.toLocaleLowerCase();
    let at = direction > 0 ? text.indexOf(query,editor.selectionEnd) : editor.selectionStart === 0 ? -1 : text.lastIndexOf(query,editor.selectionStart-1);
    if (at < 0) at = direction > 0 ? text.indexOf(query) : text.lastIndexOf(query);
    if (at < 0) {$("notebook-find-status").textContent="No matches in your notes.";return;}
    editor.focus(); editor.setSelectionRange(at,at+query.length); editorPosition();
    $("notebook-find-status").textContent = `${text.split(query).length - 1} match(es). Current match selected.`;
  }
  function init(options) {
    app = options;
    $("course-notebook-window").addEventListener("toggle", () => {
      if ($("course-notebook-window").open && app.state.course) {
        courseChanged().catch(error => notice(error.message));
      }
    });
    $("course-notebook-bookmarks").addEventListener("toggle", () => refreshEntries().catch(error =>
      notice(error.message)));
    $("course-notebook-body").addEventListener("input", changed);
    for (const name of ["select","keyup","click","scroll"]) $("course-notebook-body").addEventListener(name, editorPosition);
    for (const kind of ["heading","list","emphasis","link","code"]) $("notebook-"+kind).addEventListener("click", () => {
      try {format(kind);} catch (error) {notice(error.message);}
    });
    $("notebook-preview-toggle").addEventListener("click", () => {
      const preview = $("notebook-preview"); preview.hidden = !preview.hidden;
      $("notebook-preview-toggle").setAttribute("aria-pressed",String(!preview.hidden)); refreshTools();
    });
    $("notebook-headings").addEventListener("change", () => {
      if (!loaded || $("notebook-headings").value === "") return;
      const at = Number($("notebook-headings").value), editor = $("course-notebook-body");
      editor.focus(); editor.setSelectionRange(at,at); editorPosition();
    });
    $("notebook-find-next").addEventListener("click", () => findNote(1));
    $("notebook-find-previous").addEventListener("click", () => findNote(-1));
    window.addEventListener("pagehide", editorPosition);
    $("course-notebook-export").addEventListener("click", event => {
      event.preventDefault();
      app.run(async () => {
        await save();
        window.location.assign($("course-notebook-export").href);
      });
    });
    $("save-course-notebook").addEventListener("click", () => app.run(save));
    $("reload-course-notebook").addEventListener("click", () => app.run(async () => {
      if (!confirm(
          "Reload the saved notebook and discard your unsaved editor text? Copy any changes you want to keep first."
          )) return;
      loaded = false;
      conflict = false;
      recovered = false;
      try {
        localStorage.removeItem(key());
      } catch {
        /* Recovery storage may be unavailable. */ }
      await load();
    }));
    $("course-notebook-search").addEventListener("click", () => app.run(window.CoeusLibrary.openSearch));
  }
  return {
    init,
    courseChanged,
    open,
    insertQuotation,
    flush: async () => {editorPosition();await save();},
    refreshEntries
  };
})();
