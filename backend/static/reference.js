"use strict";

// Original source browsing is independent of the reading and discussion panes.
window.CoeusReference = (() => {
  const $ = id => document.getElementById(id);
  let app, references = [],
    lastReference, lessonId;
  let courseId, history = [], cursor = -1, pages = [];

  function setLesson(lesson) {
    if (courseId !== app.state.course.id) {
      courseId = app.state.course.id;
      pages = [];
      try {history = JSON.parse(localStorage.getItem(`coeus.references.${courseId}`) || "[]").filter(r => typeof r.source_id === "string" && Number.isSafeInteger(r.page) && r.page > 0).slice(-30);} catch {history = [];}
      cursor = history.length - 1; lastReference = history[cursor];
    }
    if (lessonId !== lesson.concept_id) {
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
    for (const reference of history) if (!sources.has(reference.source_id)) sources.set(reference.source_id,reference);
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
    updateHistory();
  }

  function open(reference) {
    if (lastReference?.source_id !== reference.source_id) pages = [];
    lastReference = reference;
    window.CoeusWorkspace.openPane("reference");
    $("reference-source").value = reference.source_id;
    $("reference-page").value = reference.page;
    updateHistory();
  }

  function updateHistory() {
    $("reference-back").disabled = cursor <= 0;
    $("reference-previous").disabled = !lastReference || !pages.some(page => page < lastReference.page);
    $("reference-next").disabled = !lastReference || !pages.some(page => page > lastReference.page);
    $("reference-recent").replaceChildren(app.element("option", "Choose a recent page"));
    $("reference-recent").firstElementChild.value = "";
    history.forEach((reference,index) => {
      const option = app.element("option", `${reference.source_title || "Source"} · p. ${reference.page}`);
      option.value = String(index); $("reference-recent").append(option);
    });
  }
  function visited(reference, source, record = true) {
    lastReference = {...reference, source_title:source.title || reference.source_title};
    pages = Object.keys(source.pages || {}).map(Number).filter(Number.isSafeInteger).sort((a,b)=>a-b);
    if (record && (history[cursor]?.source_id !== reference.source_id || history[cursor]?.page !== reference.page)) {
      history = history.slice(0,cursor+1);
      history.push({source_id:reference.source_id,page:reference.page,source_title:lastReference.source_title});
      history = history.slice(-30); cursor = history.length-1;
    }
    try {localStorage.setItem(`coeus.references.${courseId}`,JSON.stringify(history));} catch { /* Session navigation still works. */ }
    $("reference-status").textContent = `${lastReference.source_title || "Source"} · original page ${reference.page}`;
    updateHistory();
  }
  async function turn(direction) {
    if (window.CoeusWorkspace.isExamMode() || !lastReference) return;
    const candidates = pages.filter(page => direction > 0 ? page > lastReference.page : page < lastReference.page);
    const page = direction > 0 ? candidates[0] : candidates.at(-1);
    if (page) await app.showSource({...lastReference,page,quote:""});
  }
  async function restore() {
    if (lastReference && $("reference-window").open && !window.CoeusWorkspace.isExamMode()) {
      await app.showSource(lastReference);
    }
  }

  function init(options) {
    app = options;
    $("reference-back").addEventListener("click", () => app.run(async () => {
      if (cursor <= 0 || window.CoeusWorkspace.isExamMode()) return;
      const before = cursor; cursor--;
      try {await app.showSource(history[cursor],{record:false});} catch(error) {cursor=before; updateHistory(); throw error;}
    }));
    $("reference-previous").addEventListener("click", () => app.run(() => turn(-1)));
    $("reference-next").addEventListener("click", () => app.run(() => turn(1)));
    $("reference-recent").addEventListener("change", () => app.run(async () => {
      const index = $("reference-recent").value;
      if (index !== "" && history[Number(index)]) await app.showSource(history[Number(index)]);
    }));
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
    restore,
    visited
  };
})();
