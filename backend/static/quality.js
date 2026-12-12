"use strict";

// Rendering uses text nodes only. Reporting never alters a learner's graded state.
window.CoeusQuality = (() => {
  const $ = id => document.getElementById(id);
  let app, target, reportOpener;
  function reportButton(kind, id, conceptId, attemptId = null) {
    const node = document.createElement("button");
    node.type = "button"; node.className = "quiet"; node.textContent = "Report an issue";
    node.setAttribute("aria-label", `Report an issue with this ${kind === "connection" ? "concept connection" : kind === "message" ? "teacher reply" : kind === "lesson" ? "lesson passage" : "question"}`);
    node.addEventListener("click", () => {
      if (window.CoeusWorkspace.isExamMode() && kind !== "question") return;
      target = {target_kind: kind, target_id: String(id), concept_id: conceptId, attempt_id: attemptId};
      reportOpener = node; $("report-description").value = ""; $("report-status").textContent = "";
      $("report-dialog").showModal(); $("report-category").focus();
    });
    return node;
  }
  function closeReport() {$("report-dialog").close(); reportOpener?.focus();}
  async function loadDashboard(courseId) {
    if (window.CoeusWorkspace.isExamMode()) return;
    const data = await app.api(`/api/courses/${courseId}/dashboard`);
    app.state.nextActivity = data.next;
    const complete = data.next.type === "complete";
    const recall = data.next.next_review_at ? ` Next recall: ${new Date(data.next.next_review_at).toLocaleString()}.` : "";
    $("course-completion").hidden = !complete;
    $("course-completion").textContent = complete ? `All lessons passed for now.${recall} Revisit lessons or practice whenever you like.` : "";
    $("next-button").textContent = complete ? "Revisit lessons" : "Continue learning →";
    $("learning-dashboard").hidden = false;
    $("next-explanation").textContent = `${data.next.title || "All lessons passed"}. ${data.next.reason}${recall}`;
    $("passing-policy").textContent = `Passing requirement: ${Math.round(data.assessment_policy.threshold * 100)}% in every included concept. ${data.assessment_policy.scoring} ${data.assessment_policy.short_checks}`;
    $("dashboard-items").replaceChildren();
    for (const item of data.items) {
      const box = app.element("details", undefined, "evidence-card");
      box.append(app.element("summary", `${item.title} · ${item.state}${item.passed && item.state === "Needs review" ? " (previously passed)" : ""}`), app.element("p", item.objective), app.element("p", item.evidence, "muted"));
      if (item.blocked_by.length) box.append(app.element("p", `First pass: ${item.blocked_by.join(", ")}.`));
      if (item.pending_mistakes) box.append(app.element("p", `${item.pending_mistakes} unresolved assessed mistake(s).`));
      if (item.recent_result) box.append(app.element("p", `Last check: ${Math.round(item.recent_result.score * 100)}% · ${new Date(item.recent_result.at).toLocaleString()}`));
      $("dashboard-items").append(box);
    }
  }
  async function loadReports(parent) {
    const reports = await app.api(`/api/concepts/${app.state.concept}/reports`);
    for (const report of reports) {
      const box = app.element("details", undefined, "evidence-card");
      box.append(app.element("summary", `${report.target_kind} report · ${report.status}`), app.element("p", report.description));
      if (report.outcome) box.append(app.element("p", report.outcome.summary));
      if (report.status === "pending") box.append(app.button("Run independent evidence checks", async () => {
        await app.saveConnection(); await app.api(`/api/jobs/reviews/${report.id}`, {method: "POST"});
        /* Generation stays in the background until the learner opens its panel. */ await window.CoeusRecovery.loadJobs();
      }));
      box.append(app.button("View revision history", async () => {
        const revisions = await app.api(`/api/reports/${report.id}/revisions`);
        const history = app.element("div");
        if (!revisions.length) history.append(app.element("p", "No completed review yet."));
        for (const revision of revisions) {
          history.append(app.element("p", `Reviewed ${new Date(revision.created_at).toLocaleString()}`));
          if (revision.original?.content) {history.append(app.element("h4", "Original passage")); app.cited(history, revision.original.content);}
          if (revision.replacement?.text) {history.append(app.element("h4", "Checked replacement")); app.cited(history, revision.replacement);}
          if (revision.question_version) history.append(app.element("p", `Question version ${revision.question_version}: ${revision.status}. Historical scores are unchanged.`));
        }
        box.append(history);
      }));
      parent.append(box);
    }
    if (!reports.length) parent.append(app.element("p", "No reported issues for this lesson.", "muted"));
  }
  async function lessonTools(parent) {
    const box = app.element("details", undefined, "lesson-quality");
    box.append(app.element("summary", "Assessment coverage & reported issues"));
    const content = app.element("div"); box.append(content); parent.append(box);
    let loaded = false;
    box.addEventListener("toggle", () => {
      if (!box.open || loaded || window.CoeusWorkspace.isExamMode()) return;
      loaded = true;
      app.run(async () => {
        content.replaceChildren();
        const data = await app.api(`/api/concepts/${app.state.concept}/assessment`);
        content.append(app.element("p", "Scored tests generate new questions every time, with fixed coverage and independent checks. Previously seen questions are available in the practice bank."));
        for (const slot of data.slots) content.append(app.element("p", `${slot.objective} - ${slot.skill} - ${slot.difficulty} - ${slot.eligible_versions} checked version(s), ${slot.retired_versions} retired.`));
        content.append(app.element("p", data.warning, "fine-print"));
        await loadReports(content);
      }).finally(() => {loaded = false;});
    });
  }
  function init(options) {
    app = options;
    $("close-report").addEventListener("click", closeReport);
    $("report-dialog").addEventListener("close", () => reportOpener?.focus());
    $("report-form").addEventListener("submit", async event => {
      event.preventDefault(); if (!target || $("send-report").disabled) return;
      $("send-report").disabled = true;
      try {
        const {concept_id, ...payload} = target;
        const report = await app.api(`/api/concepts/${concept_id}/reports`, {method: "POST", body: {...payload, category: $("report-category").value, description: $("report-description").value}});
        $("report-status").textContent = "Report saved. Your assessment and learning requirements are unchanged.";
        if (!window.CoeusWorkspace.isExamMode() && report.status === "pending") {
          try {
            await app.saveConnection(); await app.api(`/api/jobs/reviews/${report.id}`, {method: "POST"});
            $("report-status").textContent += " Independent evidence checks are queued.";
            await window.CoeusRecovery.loadJobs();
          } catch {$("report-status").textContent += " Review has not started. Use the lesson's reported issues controls to retry.";}
        }
      } catch (error) {$("report-status").textContent = error.message;}
      finally {$("send-report").disabled = false;}
    });
  }
  return {init, reportButton, loadDashboard, lessonTools};
})();
