"use strict";

// Diagnostic work is explicit, bounded and separate from scored assessment.
window.CoeusDiagnostics = (() => {
  let app, concept, panel, container, saved, signature, requestId;
  const studying = () => !window.CoeusWorkspace.isExamMode();
  const path = () => `/api/concepts/${encodeURIComponent(concept)}/diagnostic`;
  const draftKey = turn => `coeus.diagnosticDraft.${turn}`;

  async function refresh() {
    if (!studying() || !panel?.open || concept !== app.state.concept) return;
    const owner = concept, destination = container;
    const value = await app.api(path());
    if (owner !== concept || destination !== container || !studying()) return;
    const next = JSON.stringify([value?.id,value?.revision,value?.job?.status,value?.historical]);
    if (signature === next) return;
    saved = value; signature = next; render();
  }

  async function mutate(url, body) {
    try {await app.api(url, {method:"POST",body});}
    catch(error) {signature=null;await refresh().catch(()=>{});throw error;}
    signature = null; await refresh();
    app.state.focusAfter="diagnostic-heading";
  }

  function action(name, label) {
    return app.button(label, () => mutate(`${path()}s/${saved.id}/${name}`, {revision:saved.revision}));
  }

  function render() {
    container.replaceChildren(app.element("p", "Optional teaching preparation. This uses model access and awards no mastery, credit or unlocks.", "fine-print"));
    if (!saved || ["complete","stopped"].includes(saved.state)) {
      container.append(app.button(saved ? "Start a new diagnostic" : "Check my starting point", () => {
        requestId ||= crypto.randomUUID();
        return mutate(path(), {client_id:requestId}).then(()=>{requestId=null;});
      }));
    }
    if (!saved) return;
    const statuses = {preparing:"Preparing the next diagnostic step. Your responses are saved.",awaiting_answer:"Share your thinking, choose an option, or say you don't know.",complete:"Diagnostic complete. Findings are advisory; objective tests still determine progress.",stopped:"Diagnostic stopped. Your earlier responses are retained.",failed:"Preparation needs attention. Your earlier responses are retained."};
    container.append(app.element("p",statuses[saved.state],"muted"));
    if (saved.historical) container.append(app.element("p","This result belongs to older lesson evidence. Stop it and start a new diagnostic to use a current teaching focus.","warning"));
    for (const turn of saved.turns) {
      const card = app.element("section",undefined,"evidence-card");
      card.id=`diagnostic-turn-${turn.id}`;
      card.tabIndex=-1;
      card.append(app.element("h4",`${turn.prompt.clarification ? "Clarifying follow-up" : "Starting-point question"} ${turn.ordinal+1}`));
      app.cited(card,turn.prompt);
      if (turn.response) {
        const answer=JSON.parse(turn.response);
        const choice=turn.prompt.options.find(o=>o.id===answer.option_id)?.text;
        card.append(app.element("p",`Your response: ${answer.skip ? "I don't know / skipped" : [choice,answer.text].filter(Boolean).join(" — ")}`));
      } else if (saved.state === "awaiting_answer" && !saved.historical) {
        const select=app.element("select"), text=app.element("textarea"), form=app.element("form");
        select.setAttribute("aria-label","Diagnostic choice");text.setAttribute("aria-label","Diagnostic reasoning");
        text.maxLength=6000;text.rows=3;
        select.append(app.element("option","Choose an option (optional)")); select.firstElementChild.value="";
        for (const option of turn.prompt.options) {const item=app.element("option",option.text);item.value=option.id;select.append(item);}
        select.hidden=!turn.prompt.options.length;
        let client=crypto.randomUUID();
        try {const draft=JSON.parse(localStorage.getItem(draftKey(turn.id))||"null");if(draft){text.value=draft.text;select.value=draft.option_id;client=draft.client_id;}}catch{/* Session editing remains available. */}
        const remember=()=>{try{localStorage.setItem(draftKey(turn.id),JSON.stringify({text:text.value,option_id:select.value,client_id:client}));}catch{/* Optional draft recovery. */}};
        text.addEventListener("input",remember);select.addEventListener("change",remember);
        const send = async skip => {
          await mutate(`${path()}s/${saved.id}/answers`,{revision:saved.revision,client_id:client,text:text.value,option_id:select.value||null,skip});
          try{localStorage.removeItem(draftKey(turn.id));}catch{/* Saved answer remains on the backend. */}
        };
        const submit=app.element("button","Save response and continue");submit.type="submit";
        form.append(select,text,submit,app.button("I don't know / skip this prompt",()=>send(true),"quiet"));
        form.addEventListener("submit",event=>{event.preventDefault();app.run(()=>send(false));});
        card.append(form);
      }
      container.append(card);
    }
    if (saved.summary) {
      const summary=app.element("section",undefined,"lesson-section");summary.append(app.element("h4","Your teaching focus"));app.cited(summary,saved.summary);
      for (const finding of saved.summary.findings) {
        const item=app.element("div");item.append(app.element("strong",finding.status === "demonstrated" ? "Evidence of understanding" : "Still uncertain"));app.cited(item,finding);
        for (const id of finding.response_turn_ids) item.append(app.button("Read supporting response",()=>{document.getElementById(`diagnostic-turn-${id}`)?.scrollIntoView({block:"nearest"});app.state.focusAfter=`diagnostic-turn-${id}`;},"quiet"));
        summary.append(item);
      }
      summary.append(app.element("p",`${saved.summary.focus} Suggested explanation style: ${saved.summary.style}.`));
      if (!saved.historical && saved.state === "complete") summary.append(action(saved.applied ? "dismiss" : "apply", saved.applied ? "Dismiss teaching focus" : "Use this teaching focus"));
      if(saved.applied)summary.append(app.element("p","This focus guides your teacher. Scored mistakes take precedence.","fine-print"));
      container.append(summary);
    }
    if (saved.can_resume && !saved.historical) container.append(action("resume","Resume saved diagnostic"));
    if (saved.state !== "complete" && saved.state !== "stopped") container.append(action("stop","Stop diagnostic"));
    if (saved.state === "preparing" && !saved.can_resume) container.append(app.element("p",saved.job?.stage||"Preparing saved work…","fine-print"));
  }

  function lessonTools(parent) {
    concept=app.state.concept;signature=null;saved=null;
    panel=app.element("details",undefined,"lesson-quality");container=app.element("div");
    panel.append(app.element("summary","Check my starting point — optional"),container);parent.append(panel);
    panel.firstElementChild.id="diagnostic-heading";
    panel.firstElementChild.tabIndex=-1;
    panel.addEventListener("toggle",()=>{if(panel.open)app.run(refresh);});
  }
  function init(value) {
    app=value;
    setInterval(()=>{if(!app.state.busy && saved?.state === "preparing")refresh().catch(()=>{});},2500);
  }
  return {init,lessonTools,refresh};
})();
