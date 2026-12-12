"use strict";

window.CoeusConversation = (() => {
  const $ = id => document.getElementById(id);
  let app, concept, messages = [], opening, limit = 40, following = true, match = -1;
  function render(rows, initialQuestion) {
    const log = $("conversation"), viewport = $("teacher-scroll"), changed = concept !== app.state.concept;
    const oldTop = viewport.scrollTop || 0, oldCount = messages.length;
    if (changed) {concept = app.state.concept; limit = 40; following = true; $("conversation-query").value = "";}
    else if (!following && rows.length > oldCount) limit += rows.length - oldCount;
    messages = rows;
    opening = initialQuestion;
    const linked = window.location.hash?.match(/^#message-(\d+)$/)?.[1];
    if (linked) {
      const index = messages.findIndex(m => String(m.id) === linked);
      if (index >= 0) limit = Math.max(limit, messages.length - index);
    }
    log.replaceChildren();
    if (!messages.length && opening) app.addMessage("assistant", opening);
    for (const message of messages.slice(-limit)) {
      const box = app.addMessage(message.role, message.content);
      box.id = `message-${message.id}`;box.tabIndex=-1;
      window.CoeusAssistance.tools(box,message);
      box.append(window.CoeusLibrary.bookmark("message", message.id));
      if (message.role === "assistant") {
        box.append(app.button("Copy response", async () => {
          await navigator.clipboard.writeText(typeof message.content === "string" ? message.content : message.content.text);
          $("conversation-status").textContent = "Response copied.";
        }, "quiet"), window.CoeusQuality.reportButton("message", message.id, app.state.concept));
      }
      if (message.role === "user" && ["failed", "pending"].includes(message.status)) {
        box.append(app.element("p", "Your message is saved. The tutor has not replied yet.", "muted"), app.button("Retry reply", () => window.CoeusRecovery.queueTutor({text:message.content, client_id:message.client_id || crypto.randomUUID(), mode:message.mode || "auto", ...(message.research?.requested ? {web_search:true,search_query:message.research.query} : {})}, true, false)));
      }
    }
    $("conversation-older").disabled = limit >= messages.length;
    $("conversation-older").textContent = limit >= messages.length ? "All messages shown" : `Show older messages (${messages.length - limit})`;
    if (following) {viewport.scrollTop = viewport.scrollHeight; $("conversation-new").hidden = true;}
    else {viewport.scrollTop = oldTop; if (messages.length > oldCount) $("conversation-new").hidden = false;}
  }
  function latest() {
    following = true;
    $("teacher-scroll").scrollTop = $("teacher-scroll").scrollHeight;
    $("conversation-new").hidden = true;
  }
  function showMessage(id) {
    const index=messages.findIndex(message=>String(message.id)===String(id));
    if(index<0)return;
    limit=Math.max(limit,messages.length-index);following=false;render(messages,opening);
    document.getElementById(`message-${id}`)?.scrollIntoView({block:"nearest"});
    app.state.focusAfter=`message-${id}`;
  }
  function find(direction) {
    const query = $("conversation-query").value.trim().toLocaleLowerCase();
    if (!query) return;
    const matches = messages.filter(m => String(typeof m.content === "string" ? m.content : m.content.text).toLocaleLowerCase().includes(query));
    if (!matches.length) {$("conversation-status").textContent = "No messages match."; return;}
    match = match < 0 ? (direction > 0 ? 0 : matches.length - 1) : (match + direction + matches.length) % matches.length;
    const row = matches[match], index = messages.indexOf(row);
    limit = Math.max(limit, messages.length - index);
    following = false;
    render(messages, opening);
    const target = document.getElementById(`message-${row.id}`);
    for (const node of $("conversation").children) node.classList?.remove("conversation-match");
    target.classList?.add("conversation-match");
    target.scrollIntoView({block:"nearest", behavior:"auto"});
    $("conversation-status").textContent = `Match ${match + 1} of ${matches.length}.`;
  }
  function init(value) {
    app = value;
    $("teacher-scroll").addEventListener("scroll", () => {
      const log = $("teacher-scroll");
      following = log.scrollHeight - log.clientHeight - log.scrollTop < 30;
    });
    $("conversation-query").addEventListener("input", () => {match = -1;});
    $("conversation-find-next").addEventListener("click", () => find(1));
    $("conversation-find-previous").addEventListener("click", () => find(-1));
    $("conversation-latest").addEventListener("click", latest);
    $("conversation-new").addEventListener("click", latest);
    $("conversation-older").addEventListener("click", () => {
      const log = $("teacher-scroll"), oldHeight = log.scrollHeight || 0, oldTop = log.scrollTop || 0;
      limit += 40; following = false; render(messages, opening);
      log.scrollTop = oldTop + (log.scrollHeight || 0) - oldHeight;
    });
  }
  return {init, render, showMessage};
})();
