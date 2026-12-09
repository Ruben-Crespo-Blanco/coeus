"use strict";

// Original source browsing is independent of the reading and discussion panes.
window.CoeusReference = (() => {
  const $ = id => document.getElementById(id);
  let app, references = [],
    lastReference, lessonId;

  function setLesson(lesson) {
    if (lessonId !== lesson.concept_id) {
      lastReference = null;
      $("source-content").replaceChildren();
      $("source-panel").hidden = true;
    }
    lessonId = lesson.concept_id;
    const sources = new Map();
    for (const section of lesson.sections) {
      for (const reference of section.citations || []) {
        if (!sources.has(reference.source_id)) sources.set(reference.source_id, reference);
      }
    }
    references = [...sources.values()];
    $("reference-source").replaceChildren();
    for (const reference of references) {
      const option = app.element("option", reference.source_title || reference.source_id);
      option.value = reference.source_id;
      $("reference-source").append(option);
    }
    $("reference-go").disabled = !references.length;
    $("reference-notice").textContent = references.length ?
      "Choose a cited document and page. Retained PDFs open here beside your lesson and teacher; older sources can have their matching PDF attached." :
      "Open a lesson with source citations to browse its reference material.";
    $("reference-page").value = lastReference?.page || references[0]?.page || 1;
    if (lastReference) $("reference-source").value = lastReference.source_id;
  }

  function open(reference) {
    lastReference = reference;
    window.CoeusWorkspace.openPane("reference");
    $("reference-source").value = reference.source_id;
    $("reference-page").value = reference.page;
  }

  async function restore() {
    if (lastReference && $("reference-window").open && !window.CoeusWorkspace.isExamMode()) {
      await app.showSource(lastReference);
    }
  }

  function init(options) {
    app = options;
    $("reference-source").addEventListener("change", () => {
      const reference = references.find(r => r.source_id === $("reference-source").value);
      $("reference-page").value = reference?.page || 1;
    });
    $("reference-form").addEventListener("submit", event => {
      event.preventDefault();
      app.run(async () => {
        const page = Number($("reference-page").value);
        if (!Number.isSafeInteger(page) || page < 1) throw new Error(
          "Choose a positive whole page number.");
        await app.showSource({
          source_id: $("reference-source").value,
          page,
          quote: ""
        });
      });
    });
  }
  return {
    init,
    setLesson,
    open,
    restore
  };
})();
