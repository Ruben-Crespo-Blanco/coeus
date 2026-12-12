"use strict";

// Review flags describe learner interaction only. Grading remains on the backend.
window.CoeusTestInterface = (() => {
  const $ = id => document.getElementById(id);
  let app, flags = new Set(), reviewing = false;
  function jump(id) {
    const node = document.getElementById(`test-question-${id}`);
    node.scrollIntoView({block:"start",behavior:"auto"}); node.focus();
  }
  function update() {
    if (!app.state.attempt) return;
    const answers = app.answers();
    $("test-navigator").replaceChildren();
    answers.forEach((answer,index) => {
      const state = `${answer.selected_option_ids.length ? "Answered" : "Unanswered"}${flags.has(answer.question_id) ? " · Flagged" : ""}`;
      const control = app.element("button",`${index+1} · ${state}`, "secondary");
      control.type="button";
      control.addEventListener("click",()=>jump(answer.question_id));
      control.setAttribute("aria-label",`Question ${index+1}: ${state}`);
      $("test-navigator").append(control);
      const flag = document.getElementById(`flag-${answer.question_id}`);
      flag.setAttribute("aria-pressed", String(flags.has(answer.question_id)));
      flag.textContent = flags.has(answer.question_id) ? "Flagged for review" : "Flag for review";
    });
    if (reviewing) summary();
  }
  function summary() {
    const answers = app.answers(), missing = answers.filter(a=>!a.selected_option_ids.length);
    $("test-review-summary").textContent = `${answers.length-missing.length} of ${answers.length} answered. ${missing.length} unanswered. ${flags.size} flagged for review. Flags do not affect your score.`;
    $("test-confirm-submit").disabled = missing.length > 0;
  }
  function review() {
    reviewing = true; $("test-review").hidden = false; summary();
    $("test-review-title").focus(); $("test-review").scrollIntoView({block:"nearest"});
  }
  function begin() {flags = new Set(); reviewing=false; $("test-review").hidden=true;}
  function restore(value) {
    const allowed = new Set(app.state.attempt.questions.map(q=>q.id));
    flags = new Set((value || []).filter(id=>allowed.has(id))); update();
  }
  function flagButton(id) {
    const node = app.element("button","Flag for review","quiet"); node.type="button"; node.id=`flag-${id}`;
    node.addEventListener("click", () => {
      if(flags.has(id))flags.delete(id);else flags.add(id);
      update(); window.CoeusRecovery.saveTest().catch(error=>{$("status").textContent=error.message;});
    });
    return node;
  }
  function init(value) {
    app=value;
    $("exam-form").addEventListener("input",update);
    $("test-next-unanswered").addEventListener("click",()=>{
      const next = app.answers().find(a=>!a.selected_option_ids.length);
      if(next)jump(next.question_id);else $("test-navigation-status").textContent="Every question has an answer. You can still review or change your choices.";
    });
    $("test-return").addEventListener("click",()=>{reviewing=false;$("test-review").hidden=true;$("test-next-unanswered").focus();});
    $("test-confirm-submit").addEventListener("click",()=>app.run(app.submit));
  }
  return {init,begin,restore,flagButton,review,flags:()=>[...flags]};
})();
