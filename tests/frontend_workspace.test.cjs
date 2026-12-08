"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const {randomUUID} = require("node:crypto");

class Element {
  constructor(tag = "div", attributes = "") {
    this.tag = tag; this.children = []; this.listeners = {}; this.dataset = {};
    this.hidden = /\bhidden\b/.test(attributes); this.open = /\bopen\b/.test(attributes);
    this.inert = false; this.disabled = false; this._value = ""; this.textContent = "";
    this.style = {setProperty: (key, value) => {this.style[key] = value;}};
  }
  get options() {return this.children;}
  get elements() {return this.children.flatMap(child => [child, ...(child.elements || [])]);}
  get value() {return this._value;}
  set value(value) {this._value = this.tag === "select" && !this.children.some(child => child.value === value) ? "" : value;}
  append(...children) {this.children.push(...children); if (this.tag === "select" && !this._value) this._value = this.children[0]?.value || "";}
  replaceChildren(...children) {this.children = []; this._value = this.tag === "select" ? "" : this._value; this.append(...children);}
  setAttribute(name, value) {this[name] = value;}
  addEventListener(name, callback) {(this.listeners[name] ||= []).push(callback);}
  emit(name, overrides = {}) {for (const callback of this.listeners[name] || []) callback({target: this, preventDefault() {}, ...overrides});}
  get lastElementChild() {return this.children.at(-1);}
  get firstElementChild() {return this.children[0];}
  showModal() {this.open = true;}
  close() {const wasOpen = this.open; this.open = false; if (wasOpen) this.emit("close");}
  focus() {this.focusCount = (this.focusCount || 0) + 1; if (this.ownerDocument) this.ownerDocument.activeElement = this;}
  scrollIntoView() {}
}

class TestFormData {
  constructor(form) {
    this.items = [];
    const visit = node => {
      if (node?.name && (node.type !== "checkbox" || node.checked)) this.append(node.name, node.value);
      for (const child of node?.children || []) visit(child);
    };
    if (form) visit(form);
  }
  append(key, value) {this.items.push([key, value]);}
  getAll(key) {return this.items.filter(item => item[0] === key).map(item => item[1]);}
  get(key) {return this.getAll(key)[0] || null;}
}

function workspace(storage = new Map(), active = null) {
  const html = fs.readFileSync("backend/static/index.html", "utf8");
  const fields = new Map([...html.matchAll(/<([a-z][\w-]*)([^>]*\sid="([^"]+)"[^>]*)>/g)].map(match => [match[3], new Element(match[1], match[2])]));
  for (const match of html.matchAll(/<select[^>]*id="([^"]+)"[^>]*>([\s\S]*?)<\/select>/g)) {
    for (const option of match[2].matchAll(/<option value="([^"]+)"[^>]*>([^<]*)<\/option>/g)) {const node = new Element("option"); node.value = option[1]; node.textContent = option[2]; fields.get(match[1]).append(node);}
  }
  const main = new Element("main");
  fields.get("exam-form").append(fields.get("questions"));
  const document = {getElementById: id => {const find = node => node.id === id ? node : (node.children || []).map(find).find(Boolean); const found = fields.get(id) || [...fields.values()].map(find).find(Boolean); assert.ok(found, `Missing UI element: ${id}`); return found;},
    createElement: tag => {const node = new Element(tag); node.ownerDocument = document; return node;}, createTextNode: text => ({textContent: text}), querySelector: selector => {assert.equal(selector, "main"); return main;}, documentElement: new Element("html"), body: new Element("body")};
  for (const field of fields.values()) field.ownerDocument = document;
  document.activeElement = document.body;
  const requests = [];
  const plan = {title: "Mechanics", summary: "A course", warnings: [], chapters: [{id: "chapter", title: "Foundations", units: [{id: "unit", title: "Motion", concepts: [{id: "lesson", title: "Forces", objective: "Explain forces"}]}]}]};
  const responses = {
    "/api/config": {provider: "deepseek", model: "deepseek-flash", model_suggestions: {deepseek: ["deepseek-flash", "deepseek-v4-pro"]}},
    "/api/providers/deepseek/settings": {provider: "deepseek", model: "deepseek-flash", base_url: "", key_saved: true, key_configured: true},
    "/api/courses": [], "/api/memory": {courses: 1, chapters: 1, units: 1, lessons: 1, questions: 2},
    "/api/active-exam": active,
    "/api/courses/course": {id: "course", plan, progress: {lesson: {unlocked: true, mastered: false}}},
    "/api/courses/course/dashboard": {next: {title: "Forces", reason: "The first unpassed objective."}, assessment_policy: {threshold: .8, scoring: "Exact-set scoring.", short_checks: "Short tests may require every answer."}, items: []},
    "/api/exams/exam/submit": {passed: true, score: 1, feedback: []},
    "/api/session": null, "/api/jobs": [],
    "/api/concepts/lesson/draft": {text: "", client_id: null},
    "/api/concepts/lesson/position": null,
    "/api/session/position": {},
    "/api/exams/exam/draft": {answers: []},
    "/api/concepts/lesson/lesson": {lesson: {concept_id: "lesson", title: "Forces", sections: [], issues: [], warnings: [], assessment: {word_count: 100, question_count: 2}}, needs_generation: false},
    "/api/concepts/lesson/conversation": {context: {course: "Mechanics", course_id: "course", chapter: "Foundations", unit: "Motion"}, tutor_state: {}, messages: []}
  };
  const window = {addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}}), location: {pathname: "/", search: "", assign() {}}};
  const context = vm.createContext({document, window, localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)}, console, URLSearchParams, URL, FormData: TestFormData, crypto: {randomUUID}, confirm: () => false,
    setTimeout, clearTimeout, setInterval: () => 0,
    fetch: async (path, options = {}) => {requests.push(path); assert.ok(path in responses, `Unexpected request: ${path}`); if (options.method === "POST" && path.endsWith("/draft")) responses[path] = JSON.parse(options.body); return {status: 200, ok: true, json: async () => responses[path]};}});
  vm.runInContext(fs.readFileSync("backend/static/workspace.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/recovery.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/quality.js", "utf8"), context);
  return {context, fields, storage, document, requests, responses, window, ui: window.CoeusWorkspace};
}

test("appearance preferences survive a page reload and are validated", () => {
  const first = workspace();
  first.ui.applyAppearance({theme: "dark", accent: "indigo", size: "large", font: "sans", balance: "dialogue", portraits: false});
  const second = workspace(first.storage);
  assert.equal(second.document.documentElement.dataset.theme, "dark");
  assert.equal(second.document.documentElement.style["--reading-size"], "20px");
  assert.equal(second.fields.get("mentor-art").hidden, true);
  assert.equal(second.ui.normalizeAppearance({accent: "invalid-css"}).accent, "sage");
  assert.deepEqual([...first.storage.keys()].sort(), ["coeus.appearance", "coeus.panels"]);
});

test("content and chat collapse independently", () => {
  const {fields} = workspace();
  fields.get("toggle-chat").emit("click");
  assert.equal(fields.get("chat-window").open, false);
  assert.equal(fields.get("content-window").open, true);
  fields.get("toggle-content").emit("click");
  assert.equal(fields.get("content-window").open, false);
  assert.equal(fields.get("toggle-content")["aria-expanded"], "false");
});

test("exam mode hides and disables study panels and settings, then restores them", () => {
  const {ui, fields} = workspace();
  fields.get("study-grid").hidden = false;
  fields.get("open-settings").emit("click");
  assert.equal(fields.get("settings-dialog").open, true);
  ui.setExamMode(true);
  for (const id of ["study-grid", "library-sidebar", "source-panel", "learning-dashboard"]) {assert.equal(fields.get(id).hidden, true); assert.equal(fields.get(id).inert, true);}
  assert.equal(fields.get("settings-dialog").open, false);
  assert.equal(fields.get("open-settings").disabled, true);
  fields.get("toggle-chat").emit("click");
  assert.equal(fields.get("chat-window").open, true);
  ui.setExamMode(false);
  assert.equal(fields.get("study-grid").hidden, false);
  assert.equal(fields.get("study-grid").inert, false);
  assert.equal(fields.get("source-panel").hidden, true);
});

async function boot(harness) {
  vm.runInContext(fs.readFileSync("backend/static/app.js", "utf8"), harness.context);
  for (let count = 0; count < 30 && vm.runInContext("state.busy", harness.context); count++) await new Promise(resolve => setImmediate(resolve));
  assert.equal(vm.runInContext("state.busy", harness.context), false);
  assert.equal(harness.fields.get("status").textContent, "");
}

test("complete frontend initializes with settings in the top bar", async () => {
  const harness = workspace();
  await boot(harness);
  assert.equal(harness.fields.get("model").value, "deepseek-flash");
  assert.match(harness.fields.get("key-status").textContent, /saved/i);
  assert.equal(harness.fields.get("empty").hidden, false);
});

test("refresh with an active test restores questions without loading teacher or lesson", async () => {
  const active = {id: "exam", course_id: "course", scope: "concept", scope_id: "lesson", threshold: .8, instructions: "Select correct choices.", questions: [{id: "q1", prompt: "A question", options: [{id: "A", text: "A choice"}]}]};
  const harness = workspace(new Map(), active);
  await boot(harness);
  assert.equal(harness.ui.isExamMode(), true);
  assert.equal(harness.fields.get("exam-panel").hidden, false);
  assert.equal(harness.fields.get("study-grid").inert, true);
  assert.equal(harness.requests.some(path => path.includes("/concepts/")), false);
  assert.equal(harness.document.activeElement, harness.fields.get("exam-title"));
});

test("submitting a resumed test restores study and keeps the result visible", async () => {
  const active = {id: "exam", course_id: "course", scope: "concept", scope_id: "lesson", threshold: .8, instructions: "Select correct choices.", questions: [{id: "q1", prompt: "A question", options: [{id: "A", text: "A choice"}]}]};
  const harness = workspace(new Map(), active);
  await boot(harness);
  const form = harness.fields.get("exam-form");
  function choose(node) {if (node.type === "checkbox") node.checked = true; for (const child of node.children || []) choose(child);}
  choose(form);
  form.emit("submit");
  for (let count = 0; count < 30 && vm.runInContext("state.busy", harness.context); count++) await new Promise(resolve => setImmediate(resolve));
  assert.equal(harness.fields.get("status").textContent, "");
  assert.equal(harness.ui.isExamMode(), false);
  assert.equal(harness.fields.get("study-grid").hidden, false);
  assert.equal(harness.fields.get("exam-panel").hidden, true);
  assert.equal(harness.fields.get("result-panel").hidden, false);
  assert.equal(harness.fields.get("lesson-panel").hidden, false);
  assert.equal(harness.document.activeElement.id, "result-title");
});

test("lesson refresh restores its unsent message and reading position", async () => {
  const harness = workspace();
  harness.window.location.pathname = "/courses/course/lessons/lesson";
  harness.responses["/api/concepts/lesson/draft"] = {text: "An unfinished thought", client_id: "draft-1"};
  harness.responses["/api/concepts/lesson/position"] = {scroll: 320};
  harness.responses["/api/session"] = {course_title: "Mechanics", url: harness.window.location.pathname};
  await boot(harness);
  assert.equal(harness.fields.get("message").value, "An unfinished thought");
  assert.equal(harness.fields.get("reading-scroll").scrollTop, 320);
  assert.equal(harness.document.activeElement, harness.fields.get("reading-scroll"));
  assert.equal(harness.fields.get("resume-session").hidden, false);
  harness.fields.get("message").value = "A revised thought";
  await vm.runInContext("window.CoeusRecovery.flush()", harness.context);
  assert.equal(harness.responses["/api/concepts/lesson/draft"].text, "A revised thought");
  assert.equal(harness.requests.some(path => path.includes("/jobs/lessons/")), false);
});

test("test recovery restores choices and reasoning without submitting", async () => {
  const active = {id: "exam", course_id: "course", scope: "concept", scope_id: "lesson", threshold: .8, instructions: "Select correct choices.", questions: [{id: "q1", prompt: "A question", options: [{id: "A", text: "A choice"}, {id: "B", text: "Another choice"}]}]};
  const harness = workspace(new Map(), active);
  harness.responses["/api/exams/exam/draft"] = {answers: [{question_id: "q1", selected_option_ids: ["B"], reasoning: "My explanation"}]};
  await boot(harness);
  const inputs = harness.fields.get("exam-form").elements;
  assert.equal(inputs.find(input => input.type === "checkbox" && input.value === "A").checked, false);
  assert.equal(inputs.find(input => input.type === "checkbox" && input.value === "B").checked, true);
  assert.equal(inputs.find(input => input.name === "reasoning:q1").value, "My explanation");
  assert.equal(harness.requests.some(path => path.endsWith("/submit")), false);
  assert.equal(harness.fields.get("jobs-panel").inert, true);
});

test("retrying a saved tutor message preserves a separate unsent draft", async () => {
  const harness = workspace();
  harness.window.location.pathname = "/courses/course/lessons/lesson";
  harness.responses["/api/jobs/tutor/lesson"] = {id: "job", status: "queued"};
  await boot(harness);
  harness.fields.get("message").value = "A different unfinished message";
  await vm.runInContext('window.CoeusRecovery.queueTutor({text:"Retry an earlier message", client_id:"old-message"}, true, false)', harness.context);
  assert.equal(harness.fields.get("message").value, "A different unfinished message");
  assert.equal(harness.requests.filter(path => path === "/api/concepts/lesson/draft").length, 1);
});

test("settings focus moves to its controls and returns to its opener", () => {
  const harness = workspace();
  harness.fields.get("open-settings").emit("click");
  assert.equal(harness.document.activeElement, harness.fields.get("provider"));
  harness.fields.get("close-settings").emit("click");
  assert.equal(harness.document.activeElement, harness.fields.get("open-settings"));
});

test("answer feedback distinguishes correct selections, wrong selections, and missed answers", async () => {
  const harness = workspace();
  await boot(harness);
  vm.runInContext(`renderResult({passed:false,score:0,attempt_id:"exam",feedback:[{question_id:"q",concept_id:"lesson",correct:false,prompt:"Choose",options:[{id:"A",text:"Right selected"},{id:"B",text:"Right missed"},{id:"C",text:"Wrong selected"},{id:"D",text:"Wrong unselected"}],correct_option_ids:["A","B"],selected_option_ids:["A","C"],explanation:{text:"Explanation",citations:[]}}]}, document.getElementById("result-panel"))`, harness.context);
  const rows = harness.fields.get("result-panel").lastElementChild.children.filter(node => node.className?.startsWith("answer-feedback"));
  assert.deepEqual(rows.map(node => node.className), ["answer-feedback answer-correct", "answer-feedback answer-missed", "answer-feedback answer-wrong", "answer-feedback answer-unselected"]);
  assert.match(rows[1].firstElementChild.textContent, /missed/);
  assert.match(rows[2].firstElementChild.textContent, /Incorrect.*selected/);
});

test("the open course owns a collapsible sidebar outline with the current lesson highlighted", async () => {
  const harness = workspace();
  harness.window.location.pathname = "/courses/course/lessons/lesson";
  harness.responses["/api/courses"] = [{id:"course",title:"Mechanics"}];
  await boot(harness);
  const group = harness.fields.get("courses").firstElementChild;
  assert.equal(group.className, "current-course");
  assert.equal(group.lastElementChild, harness.fields.get("outline"));
  assert.equal(harness.fields.get("outline").open, true);
  const chapter = harness.fields.get("plan").firstElementChild;
  const unit = chapter.children.find(child => child.className === "unit");
  assert.equal(chapter.tag, "details");
  assert.equal(unit.tag, "details");
  assert.equal(chapter.open, true);
  assert.equal(unit.open, true);
  const current = unit.children.find(child => child.className === "concept").firstElementChild;
  assert.equal(current["aria-current"], "step");
  unit.open = false; unit.emit("toggle");
  await vm.runInContext("loadCourse()", harness.context);
  const rebuiltUnit = harness.fields.get("plan").firstElementChild.children.find(child => child.className === "unit");
  assert.equal(rebuiltUnit.open, false);
});

test("task minimization and dismissal survive polling and reload without cancelling work", async () => {
  const harness = workspace();
  harness.responses["/api/jobs"] = [{id:"running-job",kind:"course",status:"running",stage:"Planning"}, {id:"done-job",kind:"course",status:"succeeded",stage:"Complete"}];
  await boot(harness);
  const list = harness.fields.get("jobs-list");
  list.children[0].children[1].children.find(node => node.textContent === "Minimize").emit("click");
  assert.equal(list.children[0].lastElementChild.hidden, true);
  await vm.runInContext("window.CoeusRecovery.loadJobs()", harness.context);
  assert.equal(list.children[0].lastElementChild.hidden, true);
  list.children[0].children[1].children.find(node => node.textContent === "Dismiss").emit("click");
  assert.equal(list.children.length, 1);
  assert.equal(harness.requests.some(path => path.endsWith("/cancel")), false);
  const reload = workspace(harness.storage);
  reload.responses["/api/jobs"] = harness.responses["/api/jobs"];
  await boot(reload);
  assert.equal(reload.fields.get("jobs-list").children.length, 1);
  reload.fields.get("restore-dismissed-jobs").emit("click");
  assert.equal(reload.fields.get("jobs-list").children.length, 2);
  assert.equal(reload.fields.get("jobs-list").children[0].lastElementChild.hidden, true);
  reload.fields.get("dismiss-finished-jobs").emit("click");
  assert.equal(reload.fields.get("jobs-list").children.length, 1);
  reload.fields.get("minimize-jobs").emit("click");
  await vm.runInContext("window.CoeusRecovery.loadJobs()", reload.context);
  assert.equal(reload.fields.get("jobs-panel").hidden, true);
});

test("a live-test report saves a case without contacting a verifier or exposing study", async () => {
  const active = {id: "exam", course_id: "course", scope: "concept", scope_id: "lesson", threshold: .8, instructions: "Select correct choices.", questions: [{id: "q1", concept_id: "lesson", prompt: "A question", options: [{id: "A", text: "A choice"}]}]};
  const harness = workspace(new Map(), active);
  harness.responses["/api/concepts/lesson/reports"] = {id: "report", status: "pending"};
  await boot(harness);
  const reportButton = harness.fields.get("exam-form").elements.find(node => node.textContent === "Report an issue");
  assert.ok(reportButton);
  reportButton.emit("click");
  assert.equal(harness.fields.get("report-dialog").open, true);
  assert.equal(harness.document.activeElement, harness.fields.get("report-category"));
  harness.fields.get("report-description").value = "The wording is unclear";
  harness.fields.get("report-form").emit("submit");
  for (let count = 0; count < 10; count++) await new Promise(resolve => setImmediate(resolve));
  assert.match(harness.fields.get("report-status").textContent, /Report saved/);
  assert.equal(harness.requests.some(path => path.includes("/jobs/reviews/")), false);
  assert.equal(harness.fields.get("study-grid").inert, true);
  harness.fields.get("close-report").emit("click");
  assert.equal(harness.document.activeElement, reportButton);
});
