"use strict";

// Passage actions prepare private drafts. Only the ordinary Send action contacts a tutor.
window.CoeusPassages = (() => {
  const $ = id => document.getElementById(id);
  const regions = new Map();
  let app, selected;
  const studying = () => !window.CoeusWorkspace.isExamMode();
  function clear(kind) {
    for (const [region, data] of regions) if (data.kind === kind) regions.delete(region);
    selected = null;
    $("selection-tools").hidden = true;
  }
  function capture() {
    if (!studying()) return clear();
    const selection = window.getSelection?.();
    if (!selection || selection.isCollapsed) return;
    for (const [region, data] of regions) {
      if (region.contains?.(selection.anchorNode) && region.contains?.(selection.focusNode)) {
        const text = selection.toString().trim();
        if (!text || text.length > 4000) return;
        selected = {...data, text};
        $("selection-tools").hidden = false;
        $("selection-excerpt").textContent = text;
        return;
      }
    }
  }
  function quotation(data) {
    const citations = (data.citations || []).map(c => `${c.source_title || "Source"}, p. ${c.page}`).join("; ");
    return `> ${data.text.replace(/\n/g, "\n> ")}\n\n[${data.kind === "source" ? "Source quotation" : "Lesson passage"}](${data.href})${citations ? ` — ${citations}` : ""}`;
  }
  async function ask(data) {
    if (!studying() || !app.state.concept) return;
    const draft = [$("message").value.trim(), `About this passage:\n\n${quotation(data)}\n\nMy question: `].filter(Boolean).join("\n\n");
    if (draft.length > 6000) throw new Error("This would exceed the message limit. Shorten your draft or selection first.");
    $("message").value = draft;
    app.state.pendingMessage = null;
    await window.CoeusRecovery.saveChat({text:draft});
    window.CoeusWorkspace.openPane("chat");
    app.state.focusAfter = "message";
    $("passage-status").textContent = "Question draft prepared. Edit it and choose Send when ready.";
  }
  async function quote(data) {
    if (!studying()) return;
    await window.CoeusCourseNotebook.insertQuotation(quotation(data));
    $("passage-status").textContent = "Quotation added to your private course notes with a return link.";
  }
  function controls(region, data) {
    regions.set(region, data);
    region.addEventListener("mouseup", capture);
    region.addEventListener("keyup", capture);
    const actions = app.element("div", undefined, "passage-actions");
    const chosen = () => selected?.href === data.href ? selected : data;
    actions.append(app.button("Ask about this passage", () => ask(chosen()), "quiet"), app.button("Quote in course notebook", () => quote(chosen()), "quiet", {blocking:false}));
    return actions;
  }
  function init(value) {
    app = value;
    $("selection-ask").addEventListener("click", () => app.run(() => selected && ask(selected)));
    $("selection-quote").addEventListener("click", () => app.run(() => selected && quote(selected), "Adding quotation…", {blocking:false}));
    $("selection-dismiss").addEventListener("click", () => {selected = null; $("selection-tools").hidden = true;});
    document.addEventListener?.("selectionchange", capture);
  }
  return {init, controls, clear};
})();
