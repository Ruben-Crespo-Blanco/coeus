"use strict";

window.CoeusAssessments = (() => {
  let app, refreshing = null;
  const sessionIntents = new Map();
  const $ = id => document.getElementById(id);
  const key = () => `coeus.test-start.${app.state.course?.id}`;
  function intent() {
    if (sessionIntents.has(key())) return sessionIntents.get(key());
    try {
      const value = JSON.parse(localStorage.getItem(key()) || "null");
      return value && typeof value.lesson === "string" && typeof value.request?.scope_id === "string" ? value : null;
    } catch {return null;}
  }
  function remember(value) {
    sessionIntents.set(key(), value);
    try {if (value) localStorage.setItem(key(), JSON.stringify(value)); else localStorage.removeItem(key());} catch { /* Session intent still works. */ }
  }
  async function accept(response) {
    if (!response.attempt) return false;
    remember(null);
    await app.renderExam(response.attempt);
    return true;
  }
  async function start(scope, scopeId, purpose = "practice", preparationId = null) {
    await window.CoeusRecovery.flush();
    const request = {scope, scope_id: scopeId, purpose, ...(preparationId ? {preparation_id: preparationId} : {})};
    const response = await app.api(`/api/courses/${app.state.course.id}/tests/start`, {method:"POST", body:request});
    if (await accept(response)) return;
    remember({request, lesson:app.state.concept, job:response.job.id});
    $("test-button").disabled = true;
    $("test-button").textContent = "Preparing test…";
    $("cancel-test-start").hidden = false;
    $("test-preparation-status").textContent = "Your test will open automatically when ready. You can keep studying.";
    await window.CoeusRecovery.loadJobs();
  }
  function matches(test, request) {return test.scope === request.scope && test.scope_id === request.scope_id && (test.purpose || "practice") === request.purpose;}
  async function refreshNow() {
    if (!app.state.course?.id || !app.state.concept || app.state.lessonReady === false || window.CoeusWorkspace.isExamMode()) return;
    const course = app.state.course.id, lesson = app.state.concept;
    const data = await app.api(`/api/courses/${course}/assessments`);
    if (app.state.course?.id !== course || app.state.concept !== lesson || window.CoeusWorkspace.isExamMode()) return;
    const pending = intent();
    const waiting = pending?.lesson === lesson;
    const ready = data.tests.filter(test => test.state === "ready");
    const currentJob = data.preparing.find(job => job.scope === "concept" && job.scope_id === lesson);
    const current = ready.find(test => test.scope === "concept" && test.scope_id === lesson && test.purpose === "practice");
    $("test-button").disabled = waiting;
    $("test-button").textContent = waiting ? "Preparing test…" : "Begin test";
    $("cancel-test-start").hidden = !waiting;
    $("test-preparation-status").textContent = waiting ? "Your test will open automatically when ready. You can keep studying." : current ? "Test ready. Begin whenever you want." : "Begin test when you are ready; it will open as soon as preparation finishes.";
    if (!waiting && !current && currentJob) $("test-preparation-status").textContent = ["blocked","retrying"].includes(currentJob.status) ? currentJob.stage : "Preparing a test ahead of you. Begin test whenever you are ready; it will open automatically.";
    const requestedJob = waiting ? data.preparing.find(job => job.id === pending.job) : null;
    if (requestedJob && ["blocked","retrying"].includes(requestedJob.status)) {
      $("test-preparation-status").textContent = requestedJob.stage + (requestedJob.retry_at ? ` Next attempt: ${new Date(requestedJob.retry_at).toLocaleString()}.` : "");
    }
    const list = $("prepared-tests-list"); list.replaceChildren();
    $("prepared-tests-summary").textContent = `Prepared tests & material · ${ready.length} unattempted test${ready.length === 1 ? "" : "s"}`;
    for (const test of data.tests) {
      const row = app.element("div", undefined, "prepared-test-row");
      row.append(app.element("span", `${test.title} · ${test.scope} · ${test.state.replaceAll("_", " ")}`));
      if (test.state === "ready") {
        const begin = app.button("Begin test", () => start(test.scope, test.scope_id, test.purpose, test.preparation_id));
        begin.disabled = !test.start_allowed;
        if (!test.start_allowed) row.append(app.element("small", "Complete the required lessons and checks first."));
        row.append(begin);
      }
      list.append(row);
    }
    if (!data.tests.length) list.append(app.element("p", "No prepared tests yet. Preparation runs ahead while you study."));
    for (const item of data.lessons) {
      const label = ({prepared:"generated",not_generated:"not generated",queued:"preparing",running:"preparing",retrying:"preparing",blocked:"waiting for access"})[item.state] || item.state;
      list.append(app.element("p", `${item.chapter ? item.chapter + " / " : ""}${item.title}: ${label}${item.unlocked ? "" : " · locked"}`, "fine-print"));
    }
    if (!waiting) return;
    const prepared = ready.find(test => matches(test, pending.request));
    if (prepared && !app.state.busy) {
      await app.run(async () => {
        await window.CoeusRecovery.flush();
        await accept(await app.api(`/api/courses/${course}/tests/start`, {method:"POST", body:{...pending.request, preparation_id:prepared.preparation_id}}));
      });
    } else if (!prepared && !data.preparing.some(job => job.id === pending.job)) {
      remember(null);
      $("test-button").disabled = false; $("test-button").textContent = "Begin test";
      $("cancel-test-start").hidden = true;
      $("test-preparation-status").textContent = "Preparation is saved. Begin test to continue.";
    }
  }
  async function refresh() {
    if (!app) return;
    if (refreshing) return refreshing;
    refreshing = refreshNow();
    try {await refreshing;} finally {refreshing = null;}
  }
  async function lessonOpened() {
    await refresh();
    try {await app.api(`/api/concepts/${app.state.concept}/preload`, {method:"POST"});}
    catch {$("test-preparation-status").textContent += " Background preparation is waiting for a connection; you can keep studying.";}
  }
  function init(value) {
    app = value;
    $("cancel-test-start").addEventListener("click", () => {remember(null); refresh().catch(error => {$("test-preparation-status").textContent = error.message;});});
  }
  return {init, start, refresh, lessonOpened};
})();
