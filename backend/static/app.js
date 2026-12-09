"use strict";

const $ = id => document.getElementById(id);
const state = {course: null, concept: null, attempt: null, busy: false, sources: new Map(), modelSuggestions: {}, activeProvider: null, savePromise: Promise.resolve(), pendingMessage: null, connectionDirty: false};
const outlineExpansion = new Map();
function outlineGroup(tag, id, defaultOpen, className) {
  const node = element(tag, undefined, className);
  node.open = outlineExpansion.has(id) ? outlineExpansion.get(id) : defaultOpen;
  node.addEventListener("toggle", () => outlineExpansion.set(id, node.open));
  return node;
}
const element = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
};

async function api(path, options = {}) {
  if (window.CoeusWorkspace.isExamMode() && (/\/concepts\/.*\/(lesson|messages|conversation)$/.test(path) || /\/sources\//.test(path) || /\/history$/.test(path))) throw new Error("Study material and your teacher are unavailable during a test.");
  const headers = {...options.headers};
  for (const [id, name] of [["provider", "X-AI-Provider"], ["model", "X-AI-Model"], ["api-key", "X-AI-Key"], ["base-url", "X-AI-Base-URL"]]) {
    const value = id === "model" && $(id).value === "__custom__" ? $("custom-model").value.trim() : $(id).value.trim();
    if (value) headers[name] = value;
  }
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, {...options, headers});
  if (response.status === 204) return null;
  const data = await response.json();
  if (!response.ok) {const error = new Error((typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data)) + (data.request_id ? `\nRequest reference: ${data.request_id}` : ""));error.status=response.status;throw error;}
  return data;
}

async function run(action, message = "Working…") {
  if (state.busy) return;
  state.busy = true;
  $("status").textContent = message;
  $("settings-status").hidden = true;
  document.querySelector("main").inert = true;
  try {
    await action();
    $("status").textContent = "";
  } catch (error) {
    $("status").textContent = error.message || "The request could not be completed.";
    if ($("settings-dialog").open) {$("settings-status").textContent = $("status").textContent; $("settings-status").hidden = false;}
  } finally {
    try {await updateMemory();} catch { /* Preserve the original request's error. */ }
    document.querySelector("main").inert = false;
    state.busy = false;
    if (state.focusAfter) {window.CoeusWorkspace.focus(state.focusAfter); state.focusAfter = null;}
  }
}

function button(text, action, className = "secondary") {
  const node = element("button", text, className);
  node.type = "button";
  node.addEventListener("click", () => {state.actionOpener = node; run(action);});
  return node;
}

const courseURL = id => `/courses/${encodeURIComponent(id)}`;
const lessonURL = (courseId, conceptId) => `${courseURL(courseId)}/lessons/${encodeURIComponent(conceptId)}`;

function link(text, href) {
  const node = element("a", text, "navigation-link");
  node.href = href;
  node.addEventListener("click", event => {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    run(async () => {await window.CoeusRecovery.flush(); if (state.connectionDirty || $("api-key").value.trim()) await saveConnection(); window.location.assign(href);});
  });
  return node;
}

function warnings(parent, items) {
  for (const text of items || []) parent.append(element("p", text, "warning"));
}

function cited(parent, content) {
  parent.append(window.CoeusRender.render(naturalTutorText(content.text)));
  const links = element("div", undefined, "citations");
  for (const reference of content.citations || []) {
    const link = button(`${reference.source_title || "Source"} · p. ${reference.page}`, () => showSource(reference), "citation");
    link.title = reference.quote;
    links.append(link);
  }
  parent.append(links);
}

function naturalTutorText(text) {
  return String(text).replace(/^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:socratic question|socratic prompt)(?:\*\*)?\s*(?::\s*(?:\*\*)?\s*|$)/gim, "").trim();
}

function issues(parent, items) {
  for (const issue of items || []) {
    const box = element("div", undefined, "warning");
    cited(box, issue);
    if (issue.citations?.length > 1) box.append(button("Compare cited evidence", () => window.CoeusStudy.compare(issue)));
    parent.append(box);
  }
}

function hidePanels() {
  for (const id of ["lesson-panel", "exam-panel", "result-panel", "history-panel", "source-panel", "generation-panel"]) $(id).hidden = true;
}

async function listCourses() {
  const courses = await api("/api/courses");
  $("courses").replaceChildren(...courses.map(course => {
    const anchor = link(course.title, courseURL(course.id));
    if (window.location.pathname.startsWith(courseURL(course.id))) {
      anchor.setAttribute("aria-current", "page");
      const current = element("div", undefined, "current-course");
      current.append(anchor, $("outline"));
      return current;
    }
    return anchor;
  }));
  if (!courses.length) $("courses").append(element("p", "No courses yet.", "muted"));
  await updateMemory();
}

async function chooseCourse(id) {
  if (state.connectionDirty || $("api-key").value.trim()) await saveConnection();
  window.location.assign(courseURL(id));
}

async function loadCourse(id = state.course.id) {
  state.course = await api(`/api/courses/${id}`);
  await window.CoeusCourseNotebook.courseChanged();
  const {plan, progress} = state.course;
  $("empty").hidden = true;
  $("course-panel").hidden = false;
  if (!window.CoeusWorkspace.isExamMode()) {$("study-grid").hidden = false; $("study-tools").hidden = false;}
  $("course-title").textContent = plan.title;
  $("course-summary").textContent = plan.summary;
  const lessonPage = window.location.pathname.includes("/lessons/");
  $("plan").hidden = false;
  $("outline").hidden = false;
  if (state.outlineCourse !== id) {$("outline").open = true; state.outlineCourse = id;}
  $("course-summary").hidden = lessonPage;
  $("course-warnings").replaceChildren();
  warnings($("course-warnings"), plan.warnings);
  if (state.course.source_policy === "uploaded_only") $("course-warnings").append(element("p", "Source policy: uploaded sources only.", "fine-print"));
  const values = Object.values(progress);
  const due = values.filter(item => item.next_review_at && new Date(item.next_review_at) <= new Date()).length;
  $("progress").textContent = `${values.filter(item => item.mastered).length} of ${values.length} lessons completed · ${due} ready for recall`;
  $("plan").replaceChildren();
  const currentLesson = state.concept || decodeURIComponent(window.location.pathname.match(/\/lessons\/([^/]+)/)?.[1] || "");
  for (const [chapterIndex, chapter] of plan.chapters.entries()) {
    const containsCurrent = chapter.units.some(unit => unit.concepts.some(concept => concept.id === currentLesson));
    const chapterBox = outlineGroup("details", chapter.id, containsCurrent || (!currentLesson && chapterIndex === 0), "chapter");
    chapterBox.append(element("summary", chapter.title));
    for (const [unitIndex, unit] of chapter.units.entries()) {
      const unitBox = outlineGroup("details", unit.id, unit.concepts.some(concept => concept.id === currentLesson) || (!currentLesson && chapterIndex === 0 && unitIndex === 0), "unit");
      unitBox.append(element("summary", unit.title));
      for (const concept of unit.concepts) {
        const status = progress[concept.id];
        const row = element("div", undefined, "concept");
        const open = status.unlocked ? link(concept.title, lessonURL(state.course.id, concept.id)) : element("span", concept.title, "locked-lesson");
        open.title = concept.objective;
        if (concept.id === currentLesson) open.setAttribute("aria-current", "step");
        row.append(open, element("span", !status.unlocked ? "Locked" : status.needs_remediation ? "Practice needed" : status.mastered ? "Passed" : "Ready", "badge"));
        unitBox.append(row);
      }
      const unitTest = button("Unit test", () => startExam("unit", unit.id));
      unitTest.disabled = !unit.concepts.every(concept => progress[concept.id].mastered);
      unitBox.append(unitTest);
      chapterBox.append(unitBox);
    }
    const chapterTest = button("Chapter test", () => startExam("chapter", chapter.id));
    chapterTest.disabled = !chapter.units.every(unit => unit.concepts.every(concept => progress[concept.id].mastered));
    chapterBox.append(chapterTest);
    $("plan").append(chapterBox);
  }
  $("course-exam").disabled = !values.every(item => item.mastered);
  if (!window.CoeusWorkspace.isExamMode()) await window.CoeusQuality.loadDashboard(state.course.id);
}

async function openLesson(conceptId) {
  state.concept = conceptId;
  const saved = await api(`/api/concepts/${conceptId}/lesson`);
  if (saved.lesson) await displayLesson(saved.lesson);
  if (saved.needs_generation) {
    if (!saved.lesson) {
      hidePanels(); $("lesson-panel").hidden = false;
      $("lesson-title").textContent = "Preparing your lesson";
      $("lesson").textContent = "Generation will continue if you leave this page. See Generation tasks for progress, cancellation, or resumption.";
    }
    await saveConnection();
    await window.CoeusRecovery.queueLesson(conceptId);
  }
}

async function displayLesson(lesson) {
  hidePanels();
  $("lesson-panel").hidden = false;
  $("tutor-form").hidden = false;
  $("lesson-title").textContent = lesson.title;
  $("assessment-load").textContent = `${lesson.assessment.question_count} questions for this lesson · ${lesson.assessment.word_count} words of teaching`;
  $("lesson").replaceChildren();
  warnings($("lesson"), lesson.warnings);
  if (lesson.needs_remediation) warnings($("lesson"), ["Your last test exposed gaps. Ask the tutor to work through your failed answers before retrying."]);
  if (lesson.remediation) {
    const box = element("div", undefined, "lesson-section");
    box.append(element("h3", "Focus on your gaps"));
    cited(box, lesson.remediation);
    issues(box, lesson.remediation.issues);
    $("lesson").append(box);
  }
  state.lessonSections = lesson.sections;
  for (const [index, section] of lesson.sections.entries()) {
    const box = element("div", undefined, "lesson-section");
    box.append(element("h3", section.title));
    cited(box, section);
    box.id=`passage-${index}`;
    const illustrations = element("div"); illustrations.id = `section-visuals-${index}`; box.append(illustrations);
    box.append(window.CoeusLibrary.bookmark("lesson",index));
    box.append(window.CoeusQuality.reportButton("lesson", index, state.concept));
    $("lesson").append(box);
  }
  issues($("lesson"), lesson.issues);
  await window.CoeusQuality.lessonTools($("lesson"));
  window.CoeusStudy.lessonTools($("lesson"));
  window.CoeusLibrary.lessonTools($("lesson"));
  await window.CoeusLibrary.refreshVisuals();
  window.CoeusReference.setLesson(lesson);
  $("conversation").replaceChildren();
  await restoreConversation(lesson);
  await loadCourse();
  const status = state.course.progress[state.concept];
  $("recall-button").disabled = !(status.mastered && status.next_review_at && new Date(status.next_review_at) <= new Date());
  window.CoeusWorkspace.scrollTo("lesson-panel");
  await window.CoeusRecovery.lessonOpened();
  window.CoeusLibrary.beginTime();
  if (state.busy) state.focusAfter = $("reading-scroll").scrollTop > 0 ? "reading-scroll" : "lesson-title";
}

function addMessage(role, content) {
  const box = element("div", undefined, `bubble ${role}`);
  box.append(element("strong", role === "user" ? "You" : "Tutor"));
  if (typeof content === "string") box.append(window.CoeusRender.render(content));
  else {cited(box, content); issues(box, content.issues);}
  $("conversation").append(box);
}

function renderTutorProgress(progress) {
  $("tutor-progress").replaceChildren();
  if (!progress || !Object.keys(progress).length) return;
  if (progress.ready_for_test) {
    const box = element("div", undefined, "lesson-section");
    box.append(element("strong", "You’re ready to check your understanding."), element("p", "Your tutor recommends taking the test. The test determines mastery and unlocks the next step."), button("Take the test", () => startExam("concept", state.concept), ""));
    $("tutor-progress").append(box);
  } else {
    const demonstrated = progress.demonstrated || [];
    $("tutor-progress").append(element("p", `Discussion: ${demonstrated.length} of 3 areas demonstrated — explanation, application, and reasoning.`, "muted"));
  }
}

async function restoreConversation(lesson = null) {
  const saved = await api(`/api/concepts/${state.concept}/conversation`);
  const context = saved.context;
  $("lesson-context").replaceChildren(link(context.course, courseURL(context.course_id)), document.createTextNode(` / ${context.chapter} / ${context.unit}`));
  $("conversation").replaceChildren();
  if (!saved.messages.length && lesson && !lesson.remediation && lesson.socratic_question) addMessage("assistant", lesson.socratic_question);
  for (const message of saved.messages) {
    addMessage(message.role, message.content);
    $("conversation").lastElementChild.id=`message-${message.id}`;
    $("conversation").lastElementChild.append(window.CoeusLibrary.bookmark("message",message.id));
    if (message.role === "assistant") $("conversation").lastElementChild.append(window.CoeusQuality.reportButton("message", message.id, state.concept));
    if (message.role === "user" && ["failed", "pending"].includes(message.status)) {
      const box = $("conversation").lastElementChild;
      box.append(element("p", "Your message is saved. The tutor has not replied yet.", "muted"), button("Retry reply", async () => {
        await window.CoeusRecovery.queueTutor({text: message.content, client_id: message.client_id || crypto.randomUUID(), mode: message.mode || "auto"}, true, false);
      }));
    }
  }
  renderTutorProgress(saved.tutor_state);
}

async function startExam(scope, scopeId, purpose = "practice") {
  await window.CoeusRecovery.flush();
  const attempt = await api(`/api/courses/${state.course.id}/exams`, {method: "POST", body: {scope, scope_id: scopeId, purpose}});
  await renderExam(attempt);
}

async function renderExam(attempt) {
  state.attempt = attempt;
  window.CoeusWorkspace.setExamMode(true);
  $("exam-panel").hidden = false;
  $("result-panel").hidden = true;
  $("exam-instructions").textContent = `${attempt.instructions} Pass threshold: ${Math.round(attempt.threshold * 100)}% per concept.`;
  if(attempt.evaluation)$("exam-instructions").textContent="Evaluation observation only; this does not change mastery or unlocks. "+$("exam-instructions").textContent;
  if (attempt.scope === "concept") $("exam-instructions").textContent += ` ${Math.ceil(attempt.questions.length * attempt.threshold)} of ${attempt.questions.length} questions must be correct.`;
  $("questions").replaceChildren();
  for (const [index, question] of attempt.questions.entries()) {
    const box = element("fieldset", undefined, "question");
    box.append(element("legend", `Question ${index + 1}`), window.CoeusRender.render(question.prompt));
    for (const option of question.options) {
      const label = element("label");
      const input = element("input");
      input.type = "checkbox";
      input.name = question.id;
      input.value = option.id;
      label.append(input); window.CoeusRender.inline(label,option.text);
      box.append(label);
    }
    const label = element("label", "Explain your reasoning (optional)");
    const reasoning = element("textarea");
    reasoning.rows = 2;
    reasoning.maxLength = 6000;
    reasoning.name = `reasoning:${question.id}`;
    label.append(reasoning);
    box.append(label);
    box.append(window.CoeusQuality.reportButton("question", question.id, question.concept_id, attempt.id));
    $("questions").append(box);
  }
  window.CoeusWorkspace.scrollTo("exam-panel");
  await window.CoeusRecovery.restoreTest(attempt);
  state.focusAfter = "exam-title";
  window.CoeusLibrary.beginTime();
}

function renderResult(result, parent) {
  parent.replaceChildren(element("h2", `${result.passed ? "Passed" : "Practice needed"} · ${Math.round(result.score * 100)}%`));
  parent.firstElementChild.id = "result-title";
  parent.firstElementChild.tabIndex = -1;
  parent.append(element("p",result.evaluation?"Evaluation observation only. Mastery, unlocks, remediation and review intervals were not changed.":result.passed ? "Your progress and recall intervals have been updated." : "Work through the feedback with your tutor. Each concept must meet the pass threshold."));
  for (const item of result.feedback) {
    const box = element("details", undefined, "question");
    box.open = !item.correct;
    box.append(element("summary", `${item.correct ? "Correct" : "Review"}: ${item.prompt}`, item.correct ? "correct" : "incorrect"));
    for (const option of item.options) {
      const correct = item.correct_option_ids.includes(option.id);
      const selected = item.selected_option_ids.includes(option.id);
      const outcome = correct ? selected ? "correct" : "missed" : selected ? "wrong" : "unselected";
      const labels = {correct: "Correct — you selected this", missed: "Correct answer — you missed this", wrong: "Incorrect — you selected this", unselected: "Incorrect option — not selected"};
      const row = element("div", undefined, `answer-feedback answer-${outcome}`);
      row.append(element("strong", labels[outcome], "answer-label"), window.CoeusRender.render(`${option.id}. ${option.text}`));
      box.append(row);
    }
    if (item.reasoning) box.append(element("p", `Your reasoning: ${item.reasoning}`));
    cited(box, item.explanation);
    box.append(element("p", `Question version ${item.item_version || 1} · ${item.skill || "apply"} · ${item.objective || "lesson objective"}`, "fine-print"), window.CoeusQuality.reportButton("question", item.question_id, item.concept_id, result.attempt_id));
    parent.append(box);
  }
}

async function showSource(reference) {
  state.sourceOpener = state.actionOpener || document.activeElement;
  let source = state.sources.get(reference.source_id);
  if (!source) {
    source = await api(`/api/sources/${reference.source_id}`);
    state.sources.set(reference.source_id, source);
  }
  window.CoeusReference.open(reference);
  $("source-panel").hidden = false;
  $("source-title").textContent = `${source.title} · page ${reference.page}`;
  $("source-content").replaceChildren();
  if (source.url) {
    const url = new URL(source.url);
    if (url.protocol === "https:") {
      const link = element("a", "Open original external source");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      $("source-content").append(link);
    }
  }
  warnings($("source-content"), source.warning ? [source.warning] : []);
  state.focusAfter = "source-title";
  await window.CoeusStudy.showEvidence(reference);
  window.CoeusWorkspace.scrollTo("source-panel");
}

function updateModelOptions(reset = false) {
  const suggestions = state.modelSuggestions[$("provider").value] || [];
  const previous = reset ? "" : $("model").value;
  const custom = previous === "__custom__" ? $("custom-model").value : previous;
  $("model").replaceChildren(...suggestions.map(id => {
    const option = element("option", id);
    option.value = id;
    return option;
  }));
  const customOption = element("option", "Custom model ID…");
  customOption.value = "__custom__";
  $("model").append(customOption);
  $("model").value = custom && suggestions.includes(custom) ? custom : custom ? "__custom__" : suggestions[0] || "__custom__";
  $("custom-model").value = custom && !suggestions.includes(custom) ? custom : "";
  $("custom-model-label").hidden = $("model").value !== "__custom__";
  $("model-help").textContent = suggestions.length
    ? `API model IDs: ${suggestions.join(", ")}. You can also enter another supported ID.`
    : "Use the API model ID, not the provider name.";
}

$("model").addEventListener("change", () => {$("custom-model-label").hidden = $("model").value !== "__custom__";});
$("load-models").addEventListener("click", () => run(async () => {
  await saveConnection();
  const {models} = await api("/api/providers/models");
  if (!models.length) throw new Error("The provider returned no models. Use a custom model ID.");
  state.modelSuggestions[$("provider").value] = models;
  updateModelOptions();
}, "Loading models available to your API account…"));

async function updateMemory() {
  const memory = await api("/api/memory");
  $("memory-summary").textContent = `Saved locally: ${memory.courses} courses · ${memory.chapters} chapters · ${memory.units} units · ${memory.lessons} lessons · ${memory.questions} test questions.`;
}

$("generation-button").addEventListener("click", () => run(async () => {
  const generations = await api(`/api/courses/${state.course.id}/generations`);
  $("generation-panel").hidden = false;
  $("generations").replaceChildren();
  if (!generations.length) $("generations").append(element("p", "This course predates generation tracking. Its saved content remains available."));
  for (const item of generations) {
    const box = element("details", undefined, "question");
    box.append(element("summary", `${item.stage} · ${item.status} · ${item.provider} / ${item.model}`));
    box.append(element("p", `Generation reference: ${item.id}`));
    box.append(element("pre", JSON.stringify({diagnostics: item.diagnostics, attempts: item.attempts}, null, 2), "prose"));
    $("generations").append(box);
  }
  await updateMemory();
  window.CoeusWorkspace.scrollTo("generation-panel");
}));

async function restoreConnection(provider) {
  const saved = await api(`/api/providers/${provider}/settings`);
  if ($("provider").value !== provider) return;
  state.activeProvider = provider;
  $("base-label").hidden = provider !== "compatible";
  $("base-url").value = saved.base_url;
  updateModelOptions(true);
  if (saved.model) {
    if ([...$("model").options].some(option => option.value === saved.model)) $("model").value = saved.model;
    else {$("model").value = "__custom__"; $("custom-model").value = saved.model;}
  }
  $("custom-model-label").hidden = $("model").value !== "__custom__";
  $("api-key").value = "";
  $("api-key").placeholder = saved.key_saved ? "Saved securely — enter a replacement" : "API key or configure .env";
  $("key-status").textContent = saved.key_saved ? "API key saved in the system credential store." : saved.key_configured ? "API key configured through the environment." : "No API key saved for this provider.";
  $("remove-key").disabled = !saved.key_saved;
  state.connectionDirty = false;
}

function saveConnection(provider = state.activeProvider || $("provider").value) {
  const secret = $("api-key").value.trim();
  const payload = {model: $("model").value === "__custom__" ? $("custom-model").value.trim() : $("model").value,
                   base_url: provider === "compatible" ? $("base-url").value.trim() : ""};
  if (secret) payload.api_key = secret;
  if (provider === "compatible" && !payload.base_url && !secret) return state.savePromise;
  const save = state.savePromise.catch(() => {}).then(async () => {
    const saved = await api(`/api/providers/${provider}/settings`, {method: "PUT", body: payload});
    if ($("provider").value === provider) {
      if ($("api-key").value.trim() === secret) $("api-key").value = "";
      $("api-key").placeholder = saved.key_saved ? "Saved securely — enter a replacement" : "API key or configure .env";
      $("key-status").textContent = saved.key_saved ? "API key saved in the system credential store." : saved.key_configured ? "API key configured through the environment." : "Connection settings saved. No API key saved.";
      $("remove-key").disabled = !saved.key_saved;
      state.connectionDirty = false;
    }
  });
  state.savePromise = save;
  return save;
}

$("save-connection").addEventListener("click", () => run(() => saveConnection()));
for (const id of ["api-key", "model", "custom-model", "base-url"]) $(id).addEventListener("change", () => {
  if (!state.activeProvider) return;
  state.connectionDirty = true;
  saveConnection().catch(error => {$("status").textContent = error.message;});
});
$("remove-key").addEventListener("click", () => run(async () => {
  await state.savePromise;
  await api(`/api/providers/${$("provider").value}/key`, {method: "DELETE"});
  await restoreConnection($("provider").value);
}));
$("provider").addEventListener("change", () => run(async () => {
  const next = $("provider").value;
  if (state.activeProvider && (state.connectionDirty || $("api-key").value.trim())) await saveConnection(state.activeProvider);
  $("api-key").value = "";
  await restoreConnection(next);
  await saveConnection(next);
}));
$("upload-form").addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    await window.CoeusLibrary.startImport();
  }, "Saving your course generation request…");
});
$("tutor-form").addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    const text = $("message").value;
    await saveConnection();
    const mode = $("teaching-mode").value;
    if (!state.pendingMessage || state.pendingMessage.text !== text || state.pendingMessage.mode !== mode) state.pendingMessage = {text, client_id: crypto.randomUUID(), mode};
    await window.CoeusRecovery.queueTutor(state.pendingMessage, true);
  }, "Saving your message…");
});
function draftAnswers() {
  if (!state.attempt) return [];
  const form = new FormData($("exam-form"));
  return state.attempt.questions.map(question => ({question_id: question.id, selected_option_ids: form.getAll(question.id), reasoning: form.get(`reasoning:${question.id}`) || ""}));
}
$("exam-form").addEventListener("submit", event => {
  event.preventDefault();
  run(async () => {
    const answers = draftAnswers();
    if (answers.some(answer => !answer.selected_option_ids.length)) throw new Error("Choose at least one option for every question.");
    await window.CoeusRecovery.saveTest();
    const result = await api(`/api/exams/${state.attempt.id}/submit`, {method: "POST", body: {answers}});
    window.CoeusWorkspace.setExamMode(false);
    state.attempt = null;
    $("exam-panel").hidden = true;
    $("result-panel").hidden = false;
    renderResult(result, $("result-panel"));
      if (result.passed || result.evaluation) $("result-panel").append(button(result.evaluation?"Return to studying":"Continue learning", continueLearning, ""));
    await loadCourse();
    if (state.concept) {
      if ($("lesson-panel").hidden) await openLesson(state.concept);
      else await restoreConversation();
        await window.CoeusLibrary.refreshVisuals();
        await window.CoeusReference.restore();
        if(result.evaluation)await window.CoeusLibrary.refreshEvaluations();
    }
      state.focusAfter = "result-title";
    $("result-panel").hidden = false;
    window.CoeusWorkspace.scrollTo("result-panel");
  });
});
async function continueLearning() {
  await window.CoeusRecovery.flush();
  const next = await api(`/api/courses/${state.course.id}/next`);
  if (next.type === "complete") {
    alert(next.message);
    return;
  }
  if (state.connectionDirty || $("api-key").value.trim()) await saveConnection();
  window.location.assign(lessonURL(state.course.id, next.concept_id) + (next.type === "recall" ? "?activity=recall" : ""));
}
$("next-button").addEventListener("click", () => run(continueLearning));
$("leave-exam").addEventListener("click", () => run(async () => {
  if (!confirm("Leave this test without grading your answers?")) return;
  await api(`/api/exams/${state.attempt.id}/leave`, {method: "POST"});
  window.CoeusWorkspace.setExamMode(false);
  state.attempt = null;
  $("exam-panel").hidden = true;
  await loadCourse();
  if (state.concept && $("lesson-panel").hidden) await openLesson(state.concept);
  await window.CoeusLibrary.refreshVisuals();
  await window.CoeusReference.restore();
}));
$("test-button").addEventListener("click", () => run(() => startExam("concept", state.concept)));
$("recall-button").addEventListener("click", () => run(() => startExam("concept", state.concept, "recall")));
$("course-exam").addEventListener("click", () => run(() => startExam("course", state.course.id)));
$("history-button").addEventListener("click", () => run(async () => {
  const history = await api(`/api/courses/${state.course.id}/history`);
  $("history-panel").hidden = false;
  $("history").replaceChildren();
  if (!history.length) $("history").append(element("p", "No tests submitted yet."));
  for (const item of history) {
    const box = element("details");
    box.append(element("summary", `${new Date(item.result.submitted_at).toLocaleString()} · ${item.scope} / ${item.purpose} · ${Math.round(item.result.score * 100)}%`));
    const result = element("div");
    renderResult(item.result, result);
    box.append(result);
    $("history").append(box);
  }
  window.CoeusWorkspace.scrollTo("history-panel");
}));
$("delete-course").addEventListener("click", () => run(async () => {
  if (!confirm("Move this course to Trash? You can restore its lessons and history from Backups & Trash.")) return;
  await api(`/api/courses/${state.course.id}`, {method: "DELETE"});
  state.course = null;
  state.concept = null;
  state.attempt = null;
  state.sources.clear();
  hidePanels();
  $("course-panel").hidden = true;
  $("empty").hidden = false;
  await listCourses();
  window.location.assign("/");
}));
$("close-source").addEventListener("click", () => {$("source-panel").hidden = true; $("reference-window").open = false; state.sourceOpener?.focus();});

window.CoeusRecovery.init({api, state, element, button, link, listCourses, openLesson, restoreConversation, answers: draftAnswers});
window.CoeusQuality.init({api, state, element, button, cited, run, saveConnection});
window.CoeusStudy.init({api, state, element, button, link, cited, run, saveConnection});
window.CoeusLibrary.init({api,state,element,button,link,cited,run,saveConnection,renderExam,showSource});
window.CoeusReference.init({api,state,element,button,run,showSource});
window.CoeusCourseNotebook.init({api,state,run});
run(async () => {
  const config = await api("/api/config");
  await window.CoeusLibrary.resumeTime();
  $("provider").value = config.provider;
  state.modelSuggestions = config.model_suggestions || {};
  updateModelOptions();
  if (config.model) {
    if ([...$("model").options].some(option => option.value === config.model)) $("model").value = config.model;
    else {$("model").value = "__custom__"; $("custom-model").value = config.model;}
    $("custom-model-label").hidden = $("model").value !== "__custom__";
  }
  $("base-label").hidden = config.provider !== "compatible";
  try {await restoreConnection(config.provider);} catch (error) {$("key-status").textContent = error.message; state.activeProvider = config.provider;}
  await listCourses();
  const active = await api("/api/active-exam");
  if (active) {
    state.course = {id: active.course_id};
    if (active.scope === "concept") state.concept = active.scope_id;
    await renderExam(active);
    return;
  }
  await window.CoeusRecovery.loadResume();
  await window.CoeusRecovery.loadJobs();
  const route = window.location.pathname.match(/^\/courses\/([^/]+)(?:\/lessons\/([^/]+))?\/?$/);
  if (route) {
    await loadCourse(decodeURIComponent(route[1]));
    if (route[2]) {
      await openLesson(decodeURIComponent(route[2]));
      const params=new URLSearchParams(window.location.search);
      if(params.get("source"))await showSource({source_id:params.get("source"),page:Number(params.get("page")),quote:params.get("quote")||""});

      if(window.location.hash){const target=document.getElementById(window.location.hash.slice(1));if(target){target.setAttribute("tabindex","-1");target.scrollIntoView();state.focusAfter=target.id;}}
      if (new URLSearchParams(window.location.search).get("activity") === "recall" && !$("recall-button").disabled) await startExam("concept", state.concept, "recall");
    }
    if(new URLSearchParams(window.location.search).get("notebook"))await window.CoeusLibrary.openNotebook();
  }
});
