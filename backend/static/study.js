"use strict";

window.CoeusStudy = (() => {
  const $ = id => document.getElementById(id);
  let app;
  let loadedConnection;
  const connectionIdentity = () => [$("provider").value,$("model").value,$("custom-model").value,$("base-url").value].join("\n");
  const known = value => value === null || value === undefined ? "unknown" : String(value);
  async function reviewQueue() {
    if (!app.state.course) throw new Error("Open a course to see its review queue.");
    const data = await app.api(`/api/courses/${app.state.course.id}/review-queue`);
    $("review-panel").hidden = false;
    $("review-list").replaceChildren(app.element("p", `${data.total} topics need attention; ${data.remaining} more after this batch. Deferring never changes due dates, scores, or prerequisites.`));
    for (const item of [...data.batch, ...data.deferred]) {
      const card = app.element("div", undefined, "evidence-card");
      card.append(app.element("h3", `${item.title}${item.deferred ? " · deferred" : ""}`), app.element("p", item.reason), app.element("p", `Current interval: ${item.interval_days} day(s). Next successful due recall: ${item.next_success_interval_days} day(s). ${item.interval_rule}`, "fine-print"));
      if (item.last_check) card.append(app.element("p", `Last check: ${new Date(item.last_check.submitted_at).toLocaleString()}`));
      card.append(app.link("Review this lesson", `/courses/${app.state.course.id}/lessons/${item.concept_id}${item.type === "recall" ? "?activity=recall" : ""}`), app.button(item.deferred ? "Return to review queue" : "Defer until I return it", async () => {
        await app.api(`/api/concepts/${item.concept_id}/review-deferral`, {method:"PUT", body:{deferred:!item.deferred}});
        await reviewQueue(); await window.CoeusQuality.loadDashboard(app.state.course.id);
      }));
      $("review-list").append(card);
    }
    if (data.batch.length) $("review-list").append(app.button("Defer remaining review until I return it",async()=>{await app.api(`/api/courses/${app.state.course.id}/review-deferrals`,{method:"PUT",body:{deferred:true}});await reviewQueue();await window.CoeusQuality.loadDashboard(app.state.course.id);}));
    if (data.deferred.length) $("review-list").append(app.button("Return all deferred topics",async()=>{await app.api(`/api/courses/${app.state.course.id}/review-deferrals`,{method:"PUT",body:{deferred:false}});await reviewQueue();await window.CoeusQuality.loadDashboard(app.state.course.id);}));
    if (!data.total) $("review-list").append(app.element("p", `No review is due.${data.next_review_at ? ` Next recall: ${new Date(data.next_review_at).toLocaleString()}.` : ""} You can revisit any unlocked lesson.`));
    app.state.focusAfter = "review-title";
  }
  function lessonTools(parent) {
    const box = app.element("details", undefined, "lesson-quality");
    box.append(app.element("summary", "Learning gaps & teaching hypotheses"));
    const content = app.element("div"); box.append(content); parent.append(box);
    box.addEventListener("toggle", () => {if (box.open) app.run(async () => {
      const gaps = await app.api(`/api/concepts/${app.state.concept}/gaps`);
      content.replaceChildren(app.element("p", "These are evidence-linked teaching notes, not labels about ability. Disputing a note never erases assessed mistakes or changes mastery.", "fine-print"));
      if (!gaps.length) content.append(app.element("p", "No recorded gaps. Understanding and retention still need objective checks."));
      for (const gap of gaps) {
        const card = app.element("details", undefined, "evidence-card");
        card.append(app.element("summary", `${gap.label} · ${gap.status}${gap.disputed ? " · disputed" : ""}`), app.element("p", gap.explanation));
        for (const e of gap.evidence) {
          card.append(app.element("p", `${e.kind} · ${new Date(e.at).toLocaleString()}${e.details.prompt ? ` · ${e.details.prompt}` : ""}${e.details.reasoning ? ` · Your reasoning: ${e.details.reasoning}` : ""}`));
          if (e.concept_id !== app.state.concept) card.append(app.link("Related lesson", `/courses/${app.state.course.id}/lessons/${e.concept_id}`));
        }
        const label = app.element("label", "Your annotation");
        const note = app.element("textarea"); note.maxLength = 2000; note.value = gap.annotation; label.append(note);
        const disputeLabel = app.element("label", " I believe this inference is incorrect");
        const dispute = app.element("input"); dispute.type = "checkbox"; dispute.checked = Boolean(gap.disputed); disputeLabel.append(dispute);
        const notice=app.element("p"); notice.setAttribute("role","status");
        card.append(label, disputeLabel, app.button("Save annotation", async () => {
          await app.api(`/api/gaps/${gap.id}`, {method:"PUT", body:{annotation:note.value, disputed:dispute.checked}});
          notice.textContent = "Annotation saved. Assessment evidence and requirements are unchanged.";
        }), app.button("Work through an example", async () => {
          $("teaching-mode").value = "example";
          $("message").value = `Please work through an example addressing this gap: ${gap.label}`;
          await window.CoeusRecovery.saveChat(); app.state.focusAfter = "message";
        }),notice);
        content.append(card);
      }
    });});
  }
  async function evidenceCard(reference, openPdf = false) {
    const data = await app.api(`/api/sources/${encodeURIComponent(reference.source_id)}/evidence?page=${reference.page}&quote=${encodeURIComponent(reference.quote || "")}`);
    const card = app.element("section", undefined, "evidence-card");
    card.append(app.element("h3", `${data.title} · page ${data.page}`), app.element("p", data.kind === "pdf" ? "Uploaded source" : "Supplementary source", "evidence-kind"));
    const text = app.element("pre", undefined, "source-excerpt");
    const characters=Array.from(data.text);
    if (data.highlight) text.append(document.createTextNode(characters.slice(0,data.highlight.start).join("")), app.element("mark", characters.slice(data.highlight.start,data.highlight.end).join("")), document.createTextNode(characters.slice(data.highlight.end).join("")));
    else text.textContent = data.text;
    card.append(text, app.element("p", data.notice, "fine-print"));
    if (app.state.concept) {
      const href = `/courses/${encodeURIComponent(app.state.course.id)}/lessons/${encodeURIComponent(app.state.concept)}?source=${encodeURIComponent(data.source_id)}&page=${data.page}`;
      card.append(window.CoeusPassages.controls(text, {kind:"source",text:data.text,citations:[{source_id:data.source_id,source_title:data.title,page:data.page}],href}));
    }
    if(reference.quote && app.state.concept)card.append(window.CoeusLibrary.bookmark("source","",reference));
    if (data.url) {
      const url = new URL(data.url);
      if (url.protocol === "https:") {const link = app.element("a", "Open supplementary source revision"); link.href=data.url; link.target="_blank"; link.rel="noopener noreferrer"; card.append(link);}
    }
    if (data.pdf_available) {
      let frame;
      const togglePdf = () => {
        if (frame) {frame.hidden=!frame.hidden; return;}
        frame = app.element("iframe"); frame.title=`Original PDF: ${data.title}, page ${data.page}`;
        frame.src=`/api/sources/${encodeURIComponent(data.source_id)}/pdf#page=${data.page}`; frame.className="pdf-frame";
        card.append(frame);
      };
      card.append(app.button("Show / hide original PDF page", togglePdf));
      if (openPdf) togglePdf();
      const link=app.element("a","Open original PDF in a separate viewer"); link.href=`/api/sources/${encodeURIComponent(data.source_id)}/pdf#page=${data.page}`; link.target="_blank"; link.rel="noopener noreferrer"; card.append(link);
    }
    else if (data.kind === "pdf") {
      const label = app.element("label", "Original PDF was not retained. Select its matching file to save a private local copy.");
      const file = app.element("input"); file.type="file"; file.accept=".pdf,application/pdf"; label.append(file);
      card.append(label, app.button("Attach matching original PDF", async () => {
        if (!file.files[0]) throw new Error("Select the original PDF first.");
        const form = new FormData(); form.append("file",file.files[0]);
        await app.api(`/api/sources/${encodeURIComponent(data.source_id)}/pdf`, {method:"PUT",body:form});
        card.replaceChildren(...(await evidenceCard(reference, openPdf)).children);
      }));
    }
    return card;
  }
  async function showEvidence(reference) {
    window.CoeusPassages.clear("source");
    $("source-content").replaceChildren(await evidenceCard(reference, true));
  }
  async function compare(issue) {
    app.state.sourceOpener=app.state.actionOpener || document.activeElement;
    const cards = await Promise.all(issue.citations.map(reference => evidenceCard(reference)));
    window.CoeusReference.open(issue.citations[0]);
    $("source-panel").hidden=false; $("source-title").textContent="Compare the evidence";
    const grid=app.element("div",undefined,"evidence-comparison"); grid.append(...cards);
    $("source-content").replaceChildren(app.element("p",issue.text),app.element("p","These sources may differ in scope or conflict. Neither a quotation match nor the tutor's opinion establishes which claim is true.","warning"),grid);
    app.state.focusAfter="source-title"; window.CoeusWorkspace.scrollTo("source-panel");
  }
  function usagePayload() {
    const number = id => $(id).value.trim() === "" ? null : Number($(id).value);
    return {token_limit:number("usage-token-limit"),spend_limit:number("usage-spend-limit"),input_price:number("usage-input-price"),output_price:number("usage-output-price"),currency:$("usage-currency").value.trim().toUpperCase(),price_note:$("usage-price-note").value};
  }
  async function loadUsage() {
    const identity=connectionIdentity();
    const data=await app.api(`/api/usage${app.state.course ? `?course_id=${encodeURIComponent(app.state.course.id)}` : ""}`);
    if (identity !== connectionIdentity()) throw new Error("The selected connection changed. Load usage again.");
    loadedConnection=identity; $("save-usage").disabled=false; $("reset-usage").disabled=false;
    const prefs=data.settings;
    for (const [id,key] of [["usage-token-limit","token_limit"],["usage-spend-limit","spend_limit"],["usage-input-price","input_price"],["usage-output-price","output_price"],["usage-currency","currency"],["usage-price-note","price_note"]]) $(id).value=prefs[key] == null ? "" : String(prefs[key]);
    const total=data.period;
    $("usage-summary").textContent=`${data.provider} / ${data.model}: ${total.requests} requests; ${total.input_tokens} reported input tokens, ${total.output_tokens} output tokens; ${total.unknown_usage_requests} request(s) with unknown/in-flight usage. Estimated period cost: ${known(total.estimated_cost)} ${prefs.currency}.${data.course ? ` This course: ${data.course.requests} requests, estimated ${known(data.course.estimated_cost)} ${prefs.currency}.` : ""} ${data.notice}`;
    $("usage-records").replaceChildren();
    for (const row of data.records) $("usage-records").append(app.element("p",`${row.operation} · ${row.role||"legacy"} · role revision ${row.role_revision||0}, route revision ${row.route_revision||0} · ${row.status} · ${known(row.input_tokens)} input / ${known(row.output_tokens)} output · estimated ${known(row.cost)} ${row.currency || prefs.currency} · ${new Date(row.created_at).toLocaleString()}`));
  }
  async function checkConnection() {
    await app.saveConnection();
    let result;
    try {result=await app.api("/api/provider-check",{method:"POST"});window.CoeusSettings.checked(true);}
    catch(error){window.CoeusSettings.checked(false);throw error;}
    $("usage-summary").textContent=`Connection check passed: ${result.capabilities.join(", ")}. ${result.notice}`;
  }
  function init(options) {
    app=options;
    $("save-usage").disabled=true; $("reset-usage").disabled=true;
    for (const id of ["provider","model","custom-model","base-url"]) $(id).addEventListener("change",()=>{loadedConnection=null;$("save-usage").disabled=true;$("reset-usage").disabled=true;});
    $("show-review-queue").addEventListener("click",()=>app.run(reviewQueue));
    $("close-review-queue").addEventListener("click",()=>{$("review-panel").hidden=true;$("show-review-queue").focus();});
    $("load-usage").addEventListener("click",()=>app.run(loadUsage));
    $("check-connection").addEventListener("click",()=>app.run(checkConnection));
    $("save-usage").addEventListener("click",()=>app.run(async()=>{if (loadedConnection!==connectionIdentity()) throw new Error("Load usage for this connection before changing limits."); await app.api("/api/usage/settings",{method:"PUT",body:usagePayload()});await loadUsage();}));
    $("reset-usage").addEventListener("click",()=>app.run(async()=>{
      if (loadedConnection!==connectionIdentity()) throw new Error("Load usage for this connection first.");
      if (!confirm("Start a new local accounting period? Prior usage and charges remain in history. This does not reset the provider's bill.")) return;
      await app.api("/api/usage/reset-period",{method:"POST",body:usagePayload()});await loadUsage();
    }));
  }
  return {init,lessonTools,showEvidence,compare,checkConnection};
})();
