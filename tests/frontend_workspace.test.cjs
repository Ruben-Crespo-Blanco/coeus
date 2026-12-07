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
  get value() {return this._value;}
  set value(value) {this._value = this.tag === "select" && !this.children.some(child => child.value === value) ? "" : value;}
  append(...children) {this.children.push(...children); if (this.tag === "select" && !this._value) this._value = this.children[0]?.value || "";}
  replaceChildren(...children) {this.children = []; this._value = this.tag === "select" ? "" : this._value; this.append(...children);}
  setAttribute(name, value) {this[name] = value;}
  addEventListener(name, callback) {(this.listeners[name] ||= []).push(callback);}
  emit(name, overrides = {}) {for (const callback of this.listeners[name] || []) callback({target: this, preventDefault() {}, ...overrides});}
  get lastElementChild() {return this.children.at(-1);}
  showModal() {this.open = true;}
  close() {this.open = false;}
  focus() {}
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
  const document = {getElementById: id => {assert.ok(fields.has(id), `Missing UI element: ${id}`); return fields.get(id);},
    createElement: tag => new Element(tag), createTextNode: text => ({textContent: text}), querySelector: selector => {assert.equal(selector, "main"); return main;}, documentElement: new Element("html"), body: new Element("body")};
  const requests = [];
  const plan = {title: "Mechanics", summary: "A course", warnings: [], chapters: [{id: "chapter", title: "Foundations", units: [{id: "unit", title: "Motion", concepts: [{id: "lesson", title: "Forces", objective: "Explain forces"}]}]}]};
  const responses = {
    "/api/config": {provider: "deepseek", model: "deepseek-flash", model_suggestions: {deepseek: ["deepseek-flash", "deepseek-v4-pro"]}},
    "/api/providers/deepseek/settings": {provider: "deepseek", model: "deepseek-flash", base_url: "", key_saved: true, key_configured: true},
    "/api/courses": [], "/api/memory": {courses: 1, chapters: 1, units: 1, lessons: 1, questions: 2},
    "/api/active-exam": active,
    "/api/courses/course": {id: "course", plan, progress: {lesson: {unlocked: true, mastered: false}}},
    "/api/exams/exam/submit": {passed: true, score: 1, feedback: []},
    "/api/concepts/lesson/lesson": {title: "Forces", sections: [], issues: [], warnings: [], assessment: {word_count: 100, question_count: 2}},
    "/api/concepts/lesson/conversation": {context: {course: "Mechanics", course_id: "course", chapter: "Foundations", unit: "Motion"}, tutor_state: {}, messages: []}
  };
  const window = {matchMedia: () => ({matches: false, addEventListener() {}}), location: {pathname: "/", search: "", assign() {}}};
  const context = vm.createContext({document, window, localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)}, console, URLSearchParams, URL, FormData: TestFormData, crypto: {randomUUID}, confirm: () => false,
    fetch: async path => {requests.push(path); assert.ok(path in responses, `Unexpected request: ${path}`); return {status: 200, ok: true, json: async () => responses[path]};}});
  vm.runInContext(fs.readFileSync("backend/static/workspace.js", "utf8"), context);
  return {context, fields, storage, document, requests, ui: window.CoeusWorkspace};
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
  for (const id of ["study-grid", "library-sidebar", "source-panel"]) {assert.equal(fields.get(id).hidden, true); assert.equal(fields.get(id).inert, true);}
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
});

test("submitting a resumed test restores study and keeps the result visible", async () => {
  const active = {id: "exam", course_id: "course", scope: "concept", scope_id: "lesson", threshold: .8, instructions: "Select correct choices.", questions: [{id: "q1", prompt: "A question", options: [{id: "A", text: "A choice"}]}]};
  const harness = workspace(new Map(), active);
  await boot(harness);
  const form = harness.fields.get("exam-form");
  form.append(harness.fields.get("questions"));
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
});
