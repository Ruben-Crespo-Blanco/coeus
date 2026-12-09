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

  function init(options) {
    app = options;
    $("course-notebook-window").addEventListener("toggle", () => {
      if ($("course-notebook-window").open && app.state.course) {
        courseChanged().catch(error => notice(error.message));
      }
    });
    $("course-notebook-bookmarks").addEventListener("toggle", () => refreshEntries().catch(error =>
      notice(error.message)));
    $("course-notebook-body").addEventListener("input", () => {
      if (!loaded || window.CoeusWorkspace.isExamMode()) return;
      remember();
      notice(conflict ?
        "Unsaved notes retained. Copy your changes before reloading the saved version." :
        "Saving course notes...");
      clearTimeout(timer);
      if (!conflict) timer = setTimeout(() => save().catch(() => {}), 600);
    });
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
    flush: save,
    refreshEntries
  };
})();
