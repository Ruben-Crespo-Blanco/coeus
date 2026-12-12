"use strict";

// Recovery keeps learning drafts on the local backend, separate from credentials.
window.CoeusRecovery = (() => {
  const $ = id => document.getElementById(id);
  let app, chatTimer, testTimer, positionTimer, lastConcept, restorePreview;
  const streams = new Map(), completed = new Set(), settled = new Set(), refreshing = new Map();
  const settledAt = new Map();
  let resumeLocation;
  let latestJobs = [];
  const latestStates = new Map();
  let taskPreferences;
  try {taskPreferences = JSON.parse(localStorage.getItem("coeus.tasks") || "null");} catch { /* Use session preferences if storage is unavailable. */ }
  const taskIds = value => Array.isArray(value) ? value.filter(id => typeof id === "string").slice(-500) : [];
  const dismissed = new Set(taskIds(taskPreferences?.dismissed));
  const expanded = new Set(taskIds(taskPreferences?.expanded));
  function rememberTasks() {
    try {localStorage.setItem("coeus.tasks", JSON.stringify({dismissed: [...dismissed].slice(-500), expanded: [...expanded].slice(-500)}));} catch { /* Controls still work for this session. */ }
  }
  function taskButton(text, action) {
    const node = app.element("button", text, "secondary");
    node.type = "button"; node.addEventListener("click", action);
    return node;
  }
  const study = () => !window.CoeusWorkspace.isExamMode();
  const draftNotice = text => {$("draft-status").textContent = text;};
  const status = error => {
    $("status").textContent = error.message || String(error);
    $("library-status").textContent = $("status").textContent;
  };

  async function saveChat(payload = null) {
    if (!app.state.concept || !study()) return;
    const data = payload ? {text:payload.text, client_id:payload.client_id || null} : {text: $("message").value, client_id: app.state.pendingMessage?.client_id || null};
    await app.api(`/api/concepts/${app.state.concept}/draft`, {method: "POST", body: data});
    draftNotice("Draft saved locally.");
  }
  async function saveTest() {
    clearTimeout(testTimer);
    if (app.state.attempt) await app.api(`/api/exams/${app.state.attempt.id}/draft`, {method: "POST", body: {answers: app.answers(),flags:window.CoeusTestInterface.flags()}});
  }
  function readingPosition() {
    return {course_id: app.state.course.id, concept_id: app.state.concept, scroll: Math.round($("reading-scroll").scrollTop || 0)};
  }
  async function savePosition() {
    if (app.state.course && app.state.concept && study() && !app.state.lessonWaiting) await app.api("/api/session/position", {method: "POST", body: readingPosition()});
  }
  async function flush() {
    clearTimeout(chatTimer); clearTimeout(positionTimer);
    if (study()) {await window.CoeusCourseNotebook.flush();await window.CoeusPractice.flush();}
    if (study() && !$("tutor-form").hidden) {await saveChat(); await savePosition();}
    await saveTest();
  }
  async function lessonOpened() {
    const id = app.state.concept;
    if (lastConcept !== id) {
      const [draft, position] = await Promise.all([app.api(`/api/concepts/${id}/draft`), app.api(`/api/concepts/${id}/position`)]);
      $("message").value = draft.text;
      app.state.pendingMessage = draft.client_id ? {text: draft.text, client_id: draft.client_id} : null;
      $("reading-scroll").scrollTop = position?.scroll || 0;
      lastConcept = id;
    }
    await savePosition();
  }
  async function restoreTest(attempt) {
    const draft = await app.api(`/api/exams/${attempt.id}/draft`);
    const answers = new Map(draft.answers.map(answer => [answer.question_id, answer]));
    for (const input of Array.from($("exam-form").elements || [])) {
      if (input.type === "checkbox") input.checked = answers.get(input.name)?.selected_option_ids.includes(input.value) || false;
      else if (input.name?.startsWith("reasoning:")) input.value = answers.get(input.name.slice(10))?.reasoning || "";
    }
    window.CoeusTestInterface.restore(draft.flags);
  }
  async function loadResume() {
    if (!study()) return;
    resumeLocation = await app.api("/api/session");
    $("resume-session").hidden = !resumeLocation;
    if (resumeLocation) $("resume-session").textContent = `Resume ${resumeLocation.course_title}`;
  }

  function freshState(job) {
    const previous = latestStates.get(job.id);
    if (previous?.updated_at && job.updated_at && Date.parse(job.updated_at) < Date.parse(previous.updated_at)) return previous;
    latestStates.set(job.id, job);
    return job;
  }
  function learnerStage(job) {
    if (["failed", "interrupted"].includes(job.status)) return "Preparation was interrupted. Completed work is saved.";
    if (job.status !== "running") return job.stage;
    const stage = job.stage?.split(":")[0];
    return ({CoursePlan:"Organizing your course",Teaching:"Preparing your lesson",QuestionBank:"Writing new questions",QuestionReplacements:"Refining individual questions",FreshTestAudit:"Checking the new test",AssessmentAudit:"Checking lesson questions",VariantAudit:"Checking questions",TutorTurn:"Preparing your teacher's reply"})[stage] || "Preparing your material";
  }
  function renderJobs(jobs) {
    jobs = jobs.map(freshState);
    latestJobs = jobs;
    $("jobs-list").replaceChildren();
    const active = jobs.filter(job => ["queued", "running", "cancelling", "retrying"].includes(job.status)).length;
    const attention = jobs.filter(job => job.status === "blocked").length;
    $("show-jobs").textContent = `Generation tasks${active ? ` (${active} active)` : ""}${attention ? ` (${attention} need attention)` : ""}`;
    const hidden = jobs.filter(job => dismissed.has(job.id)).length;
    $("jobs-summary").textContent = `${active} active · ${jobs.length - active} stopped or finished · ${hidden} dismissed`;
    $("restore-dismissed-jobs").hidden = !dismissed.size;
    $("dismiss-finished-jobs").disabled = !jobs.some(job => ["succeeded", "cancelled"].includes(job.status) && !dismissed.has(job.id));
    for (const job of jobs) {
      // Visibility is independent of subscriptions and completion handling.
      if (["queued", "running", "cancelling", "retrying"].includes(job.status)) subscribe(job.id);
      received(job).catch(status);
      if (dismissed.has(job.id)) continue;
      const box = app.element("div", undefined, "job-card");
      const label = ({retrying:"preparing automatically",blocked:"waiting for access",failed:"saved; preparation paused",interrupted:"saved; preparation paused"})[job.status] || job.status;
      const title = `${({practice_problem:"Practice problem",practice_feedback:"Practice feedback",practice_hint:"Practice help",hint:"Requested help",connections:"Concept connections",diagnostic:"Starting-point diagnostic",tutor: "Teacher reply", lesson: "Lesson", lesson_prefetch:"Preparing ahead", course: "Course", quality: "Checked alternatives", review: "Evidence review",visuals:"Visual explanations",evaluation:"Learning evaluation",exam:"Fresh test"})[job.kind]} · ${label}`;
      const controls = app.element("div", undefined, "job-controls");
      const body = app.element("div"); body.id = `job-details-${job.id}`;
      body.hidden = !expanded.has(job.id);
      const toggle = taskButton(body.hidden ? "Expand" : "Minimize", () => {
        if (expanded.has(job.id)) expanded.delete(job.id); else expanded.add(job.id);
        rememberTasks(); body.hidden = !expanded.has(job.id);
        toggle.textContent = body.hidden ? "Expand" : "Minimize";
        toggle.setAttribute("aria-expanded", String(!body.hidden));
      });
      toggle.setAttribute("aria-controls", body.id); toggle.setAttribute("aria-expanded", String(!body.hidden));
      toggle.setAttribute("aria-label", `Show or hide details: ${title}`);
      const dismiss = taskButton("Dismiss", () => {
        dismissed.add(job.id); rememberTasks(); renderJobs(latestJobs); $("restore-dismissed-jobs").focus();
      });
      dismiss.title = "Hide this task from the list. Running work continues; use Cancel to stop it.";
      controls.append(toggle, dismiss);
      box.append(app.element("strong", title), controls, body);
      body.append(app.element("p", learnerStage(job), "muted"));
      if(job.routes?.length)body.append(app.element("p",`Admitted routes: ${job.routes.map(route=>`${route.role}: ${route.provider||"injected"} / ${route.model||"injected"}`).join("; ")}. Route revision ${job.route_revision||0}.`,"fine-print"));
      body.append(window.CoeusModelRoles.taskInspector(job));
      if (job.error || ["retrying", "failed", "interrupted", "blocked"].includes(job.status)) {
        const next = job.status === "retrying" ? "Scheduled recovery continues unless you cancel. Try now is optional." : "Use the explicit resume action below when ready.";
        body.append(app.element("p", `${job.error || "Preparation has not finished."} Completed stages are saved. ${next}`, "warning"),app.element("p",`Diagnostic reference: ${job.id}`,"fine-print"),app.button("Copy diagnostic reference",async()=>{await navigator.clipboard.writeText(job.id);$("jobs-summary").textContent="Diagnostic reference copied.";},"quiet"));
      }
      if (job.status === "retrying" && job.recovery?.retry_at) body.append(app.element("p", `Next automatic attempt: ${new Date(job.recovery.retry_at).toLocaleString()}. Additional attempts use provider access and respect your usage limits.`, "fine-print"));
      if (job.recovery?.attempts || job.error) {
        const diagnostics = app.element("details");
        diagnostics.append(app.element("summary", "Development diagnostics"));
        let loaded = false;
        diagnostics.addEventListener("toggle", () => {
          if (!diagnostics.open || loaded) return;
          loaded = true;
          app.api(`/api/jobs/${job.id}/diagnostics`).then(value => diagnostics.append(app.element("pre", JSON.stringify(value, null, 2)))).catch(status);
        });
        body.append(diagnostics);
      }
      if (["queued", "running", "cancelling", "retrying"].includes(job.status)) {
        body.append(app.button("Cancel", async () => {await app.api(`/api/jobs/${job.id}/cancel`, {method: "POST"}); await loadJobs();}));
        if (job.status === "retrying") body.append(app.button("Try now", async () => {
          const value = await app.api(`/api/jobs/${job.id}/resume`, {method:"POST"});
          completed.delete(job.id); settled.delete(job.id); subscribe(value.id); await loadJobs();
        }));
      } else if (["failed", "interrupted", "cancelled", "blocked"].includes(job.status)) {
        body.append(app.button(job.status === "blocked" ? "Continue saved preparation" : "Resume unfinished stage", async () => {
          const value = await app.api(`/api/jobs/${job.id}/resume`, {method: "POST"});
          completed.delete(job.id); settled.delete(job.id); subscribe(value.id); await loadJobs();
        }));
        body.append(app.button("Resume with current model settings",async()=>{await app.saveConnection();const value=await app.api(`/api/jobs/${job.id}/resume?use_current=true`,{method:"POST"});completed.delete(job.id);settled.delete(job.id);subscribe(value.id);await loadJobs();},"secondary"),app.element("p","Ordinary resume keeps saved routes. Resume with current model settings creates an explicit route revision; only compatible checked stages can be reused.","fine-print"));
      } else if (job.result?.course_id) {
        body.append(app.link("Open course", `/courses/${encodeURIComponent(job.result.course_id)}`));
      }
      $("jobs-list").append(box);
    }
  }
  async function received(job) {
    if (freshState(job) !== job) return;
    window.CoeusActivity.observe(job);
    const terminal = ["succeeded", "failed", "cancelled", "interrupted", "blocked"].includes(job.status);
    if (!terminal && settled.has(job.id)) {
      if (job.updated_at && Date.parse(job.updated_at) > (settledAt.get(job.id) || 0)) {
        settled.delete(job.id); completed.delete(job.id);
      } else return;
    }
    if (terminal) {settled.add(job.id); if (job.updated_at) settledAt.set(job.id, Date.parse(job.updated_at));}
    if (refreshing.has(job.id)) return refreshing.get(job.id);
    const update = updateJobView(job);
    refreshing.set(job.id, update);
    try { await update; } finally { refreshing.delete(job.id); }
  }
  async function updateJobView(job) {
    if (job.kind === "tutor" && job.owner_id === app.state.concept && study() && job.status === "retrying") {
      $("tutor-live").hidden = false;
      $("tutor-live").textContent = job.stage;
      $("tutor-announcement").textContent = "Your teacher is still preparing a checked reply. Your message is saved.";
    }
    if (job.kind === "tutor" && job.owner_id === app.state.concept && study() && ["running", "queued"].includes(job.status)) {
      $("tutor-live").hidden = false;
      $("tutor-live").textContent = job.provisional_text ? `Draft reply — checking sources before saving:\n${job.provisional_text}` : "Your message is queued or the teacher is preparing a reply. It is saved locally.";
    }
    if (["succeeded", "failed", "cancelled", "interrupted", "blocked"].includes(job.status)) {
      streams.get(job.id)?.close(); streams.delete(job.id);
      if (!completed.has(job.id)) {
        if (["tutor","hint"].includes(job.kind) && job.owner_id === app.state.concept && study()) {
          await app.restoreConversation();
          $("tutor-live").hidden = true;
          $("tutor-live").textContent = "";
          $("tutor-announcement").textContent = job.status === "succeeded" ? "Your teacher's checked reply is saved in the discussion." : `Teacher reply ${job.status}. See Generation tasks to resume.`;
        }
        if (job.kind === "lesson" && job.owner_id === app.state.concept && job.status === "succeeded" && app.state.lessonWaiting) {
          app.state.lessonWaiting = false;
          await app.openLesson(job.owner_id, {background: app.state.lessonReady === true});
        }
        if (job.status === "succeeded" && !["exam","lesson_prefetch"].includes(job.kind)) await app.listCourses();
        if (job.kind === "course" && job.status === "succeeded") window.CoeusLibrary.courseReady(job.id, job.result?.course_id);
        if(job.status==="succeeded"&&job.owner_id===app.state.concept&&study()){
          if(job.kind==="visuals")await window.CoeusLibrary.refreshVisuals();
          if(job.kind==="evaluation")await window.CoeusLibrary.refreshEvaluations();
        }
        if (study()) completed.add(job.id);
      }
    }
  }
  function subscribe(id) {
    if (streams.has(id) || typeof EventSource === "undefined") return;
    const source = new EventSource(`/api/jobs/${id}/events`);
    streams.set(id, source);
    source.onmessage = event => {
      const job = JSON.parse(event.data);
      received(job).catch(status);
      if (["succeeded", "failed", "cancelled", "interrupted", "blocked"].includes(job.status)) loadJobs().catch(status);
    };
    source.onerror = () => {source.close(); streams.delete(id);};
  }
  async function loadJobs() {
    if (!study()) return;
    renderJobs(await app.api("/api/jobs"));
    await window.CoeusAssessments.refresh();
  }
  async function queueLesson(id) {
    app.state.lessonWaiting = true;
    const job = await app.api(`/api/jobs/lessons/${id}`, {method: "POST"});
    /* Generation stays in the background until the learner opens its panel. */
    await loadJobs(); subscribe(job.id);
  }
  async function queueTutor(payload, retry = false, clearInput = true) {
    if (clearInput) await saveChat(payload);
    let job = await app.api(`/api/jobs/tutor/${app.state.concept}`, {method: "POST", body: payload});
    if (retry && ["failed", "interrupted", "cancelled", "blocked"].includes(job.status)) { completed.delete(job.id); settled.delete(job.id); job = await app.api(`/api/jobs/${job.id}/resume`, {method: "POST"}); }
    if (clearInput) {
      clearTimeout(chatTimer);
      $("message").value = ""; app.state.pendingMessage = null;
      await saveChat({text: "", client_id: null});
      $("tutor-web-search").checked = false;
      $("tutor-web-query").value = "";
      $("tutor-web-query").required = false;
      $("tutor-web-query-label").hidden = true;
    }
    /* Generation stays in the background until the learner opens its panel. */
    await loadJobs(); subscribe(job.id);
  }

  async function loadTrash() {
    $("trash-list").replaceChildren();
    const entries = await app.api("/api/trash");
    if (!entries.length) $("trash-list").append(app.element("p", "Trash is empty.", "muted"));
    for (const entry of entries) {
      const box = app.element("div", undefined, "job-card");
      box.append(app.element("strong", entry.title), app.button("Restore course", async () => {
        await app.api(`/api/trash/${entry.id}/restore`, {method: "POST"}); await loadTrash(); await app.listCourses();
      }), app.button("Delete permanently", async () => {
        if (!confirm(`Permanently remove ${entry.title} and its learning history? This cannot be undone inside the app.`)) return;
        await app.api(`/api/trash/${entry.id}`, {method: "DELETE"}); await loadTrash(); await app.listCourses();
      }, "danger"));
      $("trash-list").append(box);
    }
  }
  function init(options) {
    app = options;
    $("message").addEventListener("input", () => {
      draftNotice("Saving draft…"); clearTimeout(chatTimer);
      chatTimer = setTimeout(() => saveChat().catch(() => draftNotice("Draft could not be saved. Keep this page open and retry.")), 350);
    });
    $("exam-form").addEventListener("input", () => {clearTimeout(testTimer); testTimer = setTimeout(() => saveTest().catch(status), 350);});
    $("reading-scroll").addEventListener("scroll", () => {clearTimeout(positionTimer); positionTimer = setTimeout(() => savePosition().catch(() => {}), 400);});
    $("resume-session").addEventListener("click", () => {if (resumeLocation) window.location.assign(resumeLocation.url);});
    $("show-jobs").addEventListener("click", () => {$("jobs-panel").hidden = !$("jobs-panel").hidden; loadJobs().catch(status);});
    $("minimize-jobs").addEventListener("click", () => {$("jobs-panel").hidden = true; $("show-jobs").focus();});
    $("restore-dismissed-jobs").addEventListener("click", () => {dismissed.clear(); rememberTasks(); renderJobs(latestJobs); $("jobs-summary").focus();});
    $("dismiss-finished-jobs").addEventListener("click", () => {
      for (const job of latestJobs) if (["succeeded", "cancelled"].includes(job.status)) dismissed.add(job.id);
      rememberTasks(); renderJobs(latestJobs); $("restore-dismissed-jobs").focus();
    });
    $("open-library-tools").addEventListener("click", () => {if (study()) {$("library-tools-dialog").showModal(); loadTrash().catch(status);}});
    $("close-library-tools").addEventListener("click", () => $("library-tools-dialog").close());
    $("preview-restore").addEventListener("click", () => {
      restorePreview = null; $("confirm-restore").hidden = true;
      const file = $("restore-file").files[0];
      if (!file) return status(new Error("Select a learning archive first."));
      const form = new FormData(); form.append("file", file);
      app.api("/api/backups/preview", {method: "POST", body: form}).then(preview => {
        restorePreview = preview.preview_id;
        $("restore-summary").textContent = `${preview.courses} courses, ${preview.lessons} generated lessons, ${preview.messages} messages, ${preview.attempts} test attempts, ${preview.assessment_versions} question versions, ${preview.reports} reports, ${preview.revisions} review records. This replaces your learning library. Provider keys are excluded.`;
        $("confirm-restore").hidden = false;
      }).catch(status);
    });
    $("restore-file").addEventListener("change", () => {restorePreview = null; $("confirm-restore").hidden = true; $("restore-summary").textContent = "";});
    $("confirm-restore").addEventListener("click", () => {
      if (!restorePreview || !confirm("Replace the current learning library with this preview? A safety archive will be saved first.")) return;
      app.api("/api/backups/restore", {method: "POST", body: {preview_id: restorePreview}}).then(() => window.location.assign("/")).catch(status);
    });
    window.addEventListener("pagehide", () => {
      const send = (url, data) => navigator.sendBeacon?.(url, new Blob([JSON.stringify(data)], {type: "application/json"}));
      if (app.state.attempt) send(`/api/exams/${app.state.attempt.id}/draft`, {answers: app.answers(),flags:window.CoeusTestInterface.flags()});
      else if (app.state.concept && study() && !$("tutor-form").hidden) {
        send(`/api/concepts/${app.state.concept}/draft`, {text: $("message").value, client_id: app.state.pendingMessage?.client_id || null});
        send("/api/session/position", readingPosition());
      }
    });
    setInterval(() => {if (!app.state.busy && study()) loadJobs().catch(() => {});}, 2500);
  }
  async function reveal(id) {
    if (!study()) return;
    if (!latestJobs.some(job => job.id === id)) {
      try {latestJobs.push(await app.api(`/api/jobs/${encodeURIComponent(id)}`));}
      catch {throw new Error("This task is no longer available. Its notice can be dismissed; saved learning remains in your library.");}
    }
    dismissed.delete(id);expanded.add(id);rememberTasks();renderJobs(latestJobs);
    $("jobs-panel").hidden=false;$("activity-panel").hidden=true;
    document.getElementById(`job-details-${id}`)?.scrollIntoView({block:"nearest"});
  }
  return {reveal, init, flush, saveChat, saveTest, lessonOpened, restoreTest, loadResume, loadJobs, queueLesson, queueTutor};
})();
