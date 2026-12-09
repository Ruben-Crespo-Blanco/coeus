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
    createElementNS: (namespace,tag) => {const node=new Element(tag);node.ownerDocument=document;return node;},
    createElement: tag => {const node = new Element(tag); node.ownerDocument = document; return node;}, createTextNode: text => ({textContent: text}), querySelector: selector => {assert.equal(selector, "main"); return main;}, documentElement: new Element("html"), body: new Element("body")};
  for (const field of fields.values()) field.ownerDocument = document;
  document.activeElement = document.body;
  const requests = [];
  const requestBodies = new Map();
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
    "/api/study-time/settings": {enabled:false},
    "/api/concepts/lesson/visuals": [],
    "/api/courses/course/notebook": {course_id:"course",title:"Mechanics",body:"",revision:0,updated_at:null},
    "/api/notebook?course_id=course": [],
    "/api/concepts/lesson/draft": {text: "", client_id: null},
    "/api/concepts/lesson/position": null,
    "/api/session/position": {},
    "/api/exams/exam/draft": {answers: []},
    "/api/concepts/lesson/lesson": {lesson: {concept_id: "lesson", title: "Forces", sections: [], issues: [], warnings: [], assessment: {word_count: 100, question_count: 2}}, needs_generation: false},
    "/api/concepts/lesson/conversation": {context: {course: "Mechanics", course_id: "course", chapter: "Foundations", unit: "Motion"}, tutor_state: {}, messages: []}
  };
  const window = {addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}}), location: {pathname: "/", search: "", assign() {}}};
  const context = vm.createContext({document, window, localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key)}, console, URLSearchParams, URL, FormData: TestFormData, crypto: {randomUUID}, confirm: () => false,
    setTimeout, clearTimeout, setInterval: () => 0,
    fetch: async (path, options = {}) => {requests.push(path); if (typeof options.body === "string") requestBodies.set(path,JSON.parse(options.body)); assert.ok(path in responses, `Unexpected request: ${path}`); if (options.method === "POST" && path.endsWith("/draft")) responses[path] = JSON.parse(options.body); if(typeof responses[path] === "function")return responses[path](options); return {status: 200, ok: true, json: async () => responses[path]};}});
  vm.runInContext(fs.readFileSync("backend/static/workspace.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/recovery.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/quality.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/study.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/render.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/library.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/reference.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/course-notebook.js", "utf8"), context);
  return {context, fields, storage, document, requests, requestBodies, responses, window, ui: window.CoeusWorkspace};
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
  fields.get("source-content").append(new Element("iframe"));
  fields.get("open-settings").emit("click");
  assert.equal(fields.get("settings-dialog").open, true);
  ui.setExamMode(true);
  for (const id of ["study-grid", "library-sidebar", "source-panel", "learning-dashboard", "review-panel"]) {assert.equal(fields.get(id).hidden, true); assert.equal(fields.get(id).inert, true);}
  assert.equal(fields.get("source-content").children.length, 0);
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

test("teaching style is sent to the tutor job while chat drafts keep their strict schema", async () => {
  const harness=workspace();
  harness.window.location.pathname="/courses/course/lessons/lesson";
  harness.responses["/api/jobs/tutor/lesson"]={id:"style-job",status:"queued"};
  await boot(harness);
  harness.fields.get("teaching-mode").value="example";
  harness.fields.get("message").value="Show me a worked example";
  harness.fields.get("tutor-form").emit("submit");
  for (let i=0;i<20;i++) await new Promise(resolve=>setImmediate(resolve));
  assert.equal(harness.fields.get("status").textContent,"");
  assert.equal(harness.requestBodies.get("/api/jobs/tutor/lesson").mode,"example");
  assert.deepEqual(Object.keys(harness.requestBodies.get("/api/concepts/lesson/draft")).sort(),["client_id","text"]);
});

test("source highlighting uses Unicode character offsets without automatically loading a PDF", async () => {
  const harness=workspace();
  harness.responses["/api/sources/source/evidence?page=1&quote=Forces"]={source_id:"source",title:"Uploaded PDF",kind:"pdf",page:1,text:"😀 Forces change motion.",highlight:{start:2,end:8},pdf_available:true};
  await boot(harness);
  await vm.runInContext('window.CoeusStudy.showEvidence({source_id:"source",page:1,quote:"Forces"})',harness.context);
  const card=harness.fields.get("source-content").firstElementChild;
  const excerpt=card.children.find(node=>node.className==="source-excerpt");
  assert.equal(excerpt.children[1].tag,"mark");
  assert.equal(excerpt.children[1].textContent,"Forces");
  assert.equal(harness.requests.some(path=>path.endsWith("/pdf")),false);
});

test("usage settings load before editing and unknown costs stay explicitly unknown", async () => {
  const harness=workspace();
  harness.responses["/api/usage"]={provider:"deepseek",model:"deepseek-flash",settings:{token_limit:50,spend_limit:null,input_price:null,output_price:null,currency:"USD",price_note:""},period:{requests:1,input_tokens:0,output_tokens:0,unknown_usage_requests:1,estimated_cost:null},records:[],notice:"Provider usage missing."};
  await boot(harness);
  assert.equal(harness.fields.get("save-usage").disabled,true);
  harness.fields.get("load-usage").emit("click");
  for (let i=0;i<20;i++) await new Promise(resolve=>setImmediate(resolve));
  assert.equal(harness.fields.get("save-usage").disabled,false);
  assert.equal(harness.fields.get("usage-token-limit").value,"50");
  assert.match(harness.fields.get("usage-summary").textContent,/unknown USD/);
  harness.fields.get("model").value="__custom__";
  harness.fields.get("model").emit("change");
  assert.equal(harness.fields.get("save-usage").disabled,true);
  assert.equal(harness.requests.some(path=>path==="/api/provider-check"),false);
});

function descendants(root) {return [root,...(root.children||[]).flatMap(descendants)];}

test("technical rendering uses safe MathML, code, tables, and lists without parsing HTML", () => {
  const harness=workspace();
  const text="Inline $\\frac{a}{b}$\n$$\\begin{aligned}x&=1\\\\y&=2\\end{aligned}$$\n```javascript\n<script>window.executed=true</script>\n```\n| A | B |\n| --- | --- |\n| 1 | 2 |\n- first\n- second\n<img src=x onerror=alert(1)>";
  harness.context.sampleText=text;
  const rendered=vm.runInContext("window.CoeusRender.render(sampleText)",harness.context);
  const all=descendants(rendered);
  assert.ok(all.some(n=>n.tag==="mfrac"));
  assert.equal(all.filter(n=>n.tag==="mtr").length,2);
  assert.ok(all.some(n=>n.tag==="table"));
  assert.ok(all.some(n=>n.tag==="ul"));
  assert.ok(all.some(n=>n.tag==="code"&&n.textContent.includes("<script>")));
  assert.equal(all.some(n=>n.tag==="script"||n.tag==="img"),false);
  assert.equal(harness.window.executed,undefined);
});

test("imports require a valid visible preview before a billed connection check", async () => {
  const harness=workspace();await boot(harness);
  harness.fields.get("goal").value="Learn this material";
  harness.fields.get("upload-form").emit("submit");
  for(let i=0;i<15;i++)await new Promise(resolve=>setImmediate(resolve));
  assert.match(harness.fields.get("status").textContent,/Preview/);
  assert.equal(harness.requests.includes("/api/provider-check"),false);
  harness.fields.get("pdf").files=[{name:"a.pdf",size:100}];
  harness.fields.get("pdf").emit("change");
  harness.responses["/api/imports/preview"]={valid:true,import_id:"prepared",files:[{path:"a.pdf",pages:1,duplicate_of:null,error:null,sha256:"abc"}],pages:1,characters:100,bytes:100,errors:[],notice:"Local preview"};
  harness.fields.get("preview-import").emit("click");
  for(let i=0;i<15;i++)await new Promise(resolve=>setImmediate(resolve));
  assert.match(harness.fields.get("import-status").textContent,/Ready to generate/);
  assert.equal(harness.requests.includes("/api/provider-check"),false);
});

test("a simulation updates through the owned arithmetic renderer", async () => {
  const harness=workspace();harness.window.location.pathname="/courses/course/lessons/lesson";
  harness.responses["/api/concepts/lesson/visuals"]=[{id:"visual",spec:{kind:"simulation",title:"Double",alternative:"A proportional line",expression:"2*x",minimum:0,maximum:10,x_label:"x",y_label:"y",caption:{text:"Illustration",citations:[]}},formula:{op:"mul",left:{number:2},right:{variable:"x"}}}];
  harness.responses["/api/concepts/lesson/lesson"].lesson.sections=[{title:"Relationship",text:"Read the relationship.",citations:[]}];
  await boot(harness);
  const box=harness.fields.get("lesson");
  box.open=true;box.emit("toggle");
  for(let i=0;i<15;i++)await new Promise(resolve=>setImmediate(resolve));
  const slider=descendants(box).find(n=>n.type==="range");
  assert.ok(slider);slider.value="4";slider.emit("input");
  assert.match(descendants(box).find(n=>n.tag==="output").textContent,/8\.000/);
  assert.ok(descendants(box).some(n=>n.tag==="svg"));
  assert.ok(descendants(box).some(n=>n.tag==="table"));
});

test("evaluation results do not announce mastery changes", async () => {
  const harness=workspace();await boot(harness);
  vm.runInContext('renderResult({evaluation:true,passed:true,score:1,feedback:[]},document.getElementById("result-panel"))',harness.context);
  const text=harness.fields.get("result-panel").children.map(n=>n.textContent).join(" ");
  assert.match(text,/Mastery.*were not changed/);
  assert.equal(text.includes("progress and recall intervals have been updated"),false);
});

test("task minimization and dismissal survive polling and reload without cancelling work", async () => {
  const harness = workspace();
  harness.responses["/api/jobs"] = [{id:"running-job",kind:"course",status:"running",stage:"Planning"}, {id:"done-job",kind:"course",status:"succeeded",stage:"Complete"}];
  await boot(harness);
  const list = harness.fields.get("jobs-list");
  assert.equal(harness.fields.get("jobs-panel").hidden, true);
  assert.equal(list.children[0].lastElementChild.hidden, true);
  list.children[0].children[1].children.find(node => node.textContent === "Expand").emit("click");
  assert.equal(list.children[0].lastElementChild.hidden, false);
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


test("reference pane opens a PDF beside teaching and is emptied during tests", async () => {
  const harness = workspace();
  harness.window.location.pathname = "/courses/course/lessons/lesson";
  const reference = {source_id: "source", source_title: "Original document", page: 2, quote: ""};
  harness.responses["/api/concepts/lesson/lesson"].lesson.sections = [{title: "A passage", text: "Explanation", citations: [reference]}];
  harness.responses["/api/sources/source"] = {title: "Original document", kind: "pdf"};
  harness.responses["/api/sources/source/evidence?page=2&quote="] = {source_id: "source", title: "Original document", page: 2, text: "Evidence", kind: "pdf", pdf_available: true};
  await boot(harness);
  harness.fields.get("reference-page").value = "2";
  harness.fields.get("reference-form").emit("submit");
  for (let i=0;i<15;i++) await new Promise(resolve=>setImmediate(resolve));
  assert.equal(harness.fields.get("reference-window").open, true);
  assert.equal(harness.fields.get("content-window").open, true);
  assert.equal(harness.fields.get("chat-window").open, true);
  assert.ok(descendants(harness.fields.get("source-content")).some(n=>n.tag==="iframe"&&n.src.endsWith("/pdf#page=2")));
  harness.ui.setExamMode(true);
  assert.equal(harness.fields.get("reference-window").inert, true);
  assert.equal(harness.fields.get("source-content").children.length, 0);
});

test("source images and generated visuals are embedded in their chosen passage", async () => {
  const harness = workspace();
  harness.window.location.pathname = "/courses/course/lessons/lesson";
  const reference = {source_id: "source", source_title: "Document", page: 1, quote: "Evidence quote"};
  harness.responses["/api/concepts/lesson/lesson"].lesson.sections = [
    {title: "First", text: "First idea", citations: [reference]},
    {title: "Second", text: "Second idea", citations: [reference]}
  ];
  harness.responses["/api/concepts/lesson/visuals"] = [{id: "image", spec: {kind: "source_page", section_index: 1, title: "Original illustration", alternative: "A source page in context", caption: {text: "Its explanation", citations: [reference]}}}];
  await boot(harness);
  const sections = harness.fields.get("lesson").children.filter(n=>n.id?.startsWith("passage-"));
  assert.equal(descendants(sections[0]).some(n=>n.tag==="img"), false);
  const image = descendants(sections[1]).find(n=>n.tag==="img");
  assert.ok(image);
  assert.equal(image.src, "/api/sources/source/pages/1/image");
  assert.equal(image.alt, "A source page in context");
});

test("queuing generation keeps its panel closed and each new task collapsed", async () => {
  const harness = workspace(); await boot(harness);
  harness.responses["/api/jobs/lessons/lesson"] = {id:"new-job"};
  harness.responses["/api/jobs"] = [{id:"new-job",kind:"lesson",owner_id:"lesson",status:"queued",stage:"Queued"}];
  await vm.runInContext('window.CoeusRecovery.queueLesson("lesson")',harness.context);
  assert.equal(harness.fields.get("jobs-panel").hidden,true);
  assert.equal(harness.fields.get("jobs-list").children[0].lastElementChild.hidden,true);
  assert.match(harness.fields.get("show-jobs").textContent,/1 active/);
});

test("folder selection excludes unsupported files while keeping them visible", async () => {
  const harness = workspace(); await boot(harness);
  harness.fields.get("pdf-folder").files = [{name:"chapter.pdf",size:100,webkitRelativePath:"Course/chapter.pdf"},{name:"Examen.docx",size:50,webkitRelativePath:"Course/Examen.docx"}];
  harness.fields.get("pdf-folder").emit("change");
  const choices = harness.fields.get("import-files").children;
  assert.equal(choices[0].firstElementChild.checked,true);
  assert.equal(choices[1].firstElementChild.checked,false);
  assert.ok(descendants(choices[1]).some(n=>n.textContent?.includes("unsupported file, excluded")));
});


test("all pane combinations remove closed panes and identify the remaining space", () => {
  const {fields,ui}=workspace();
  const panes=["content-window","chat-window","reference-window","course-notebook-window"];
  for(let mask=0;mask<16;mask++) {
    panes.forEach((id,index)=>{fields.get(id).open=!!(mask&(1<<index));});
    fields.get(panes[0]).emit("toggle");
    const count=panes.filter(id=>fields.get(id).open).length;
    assert.equal(fields.get("study-grid").dataset.openPanes,String(count));
    panes.forEach(id=>assert.equal(fields.get(id).hidden,!fields.get(id).open));
    assert.equal(fields.get("panes-empty").hidden,count>0);
  }
  ui.openPane("notebook");
  assert.equal(fields.get("course-notebook-window").hidden,false);
  assert.equal(fields.get("toggle-notebook")["aria-expanded"],"true");
  ui.setExamMode(true);
  assert.equal(fields.get("course-notebook-window").hidden,true);
  assert.equal(fields.get("course-notebook-window").inert,true);
  ui.openPane("chat");
  assert.equal(fields.get("chat-window").hidden,true);
  ui.setExamMode(false);
  assert.equal(fields.get("course-notebook-window").hidden,false);
});

const settle=async()=>{for(let i=0;i<15;i++)await new Promise(resolve=>setImmediate(resolve));};
const jsonResponse=(value,status=200)=>({status,ok:status<400,json:async()=>value});

async function openCourseNotebook(harness) {
  await vm.runInContext("window.CoeusCourseNotebook.open()",harness.context);
}

test("course notebook autosaves, survives refresh and stays shared across lesson changes", async () => {
  const harness=workspace();harness.window.location.pathname="/courses/course/lessons/lesson";
  let saved={course_id:"course",title:"Mechanics",body:"Existing course notes",revision:1};
  const response=options=>{
    if(options.method==="PUT")saved={...saved,...JSON.parse(options.body),revision:saved.revision+1};
    return jsonResponse(saved);
  };
  harness.responses["/api/courses/course/notebook"]=response;
  await boot(harness);await openCourseNotebook(harness);
  assert.equal(harness.fields.get("course-notebook-body").value,"Existing course notes");
  harness.fields.get("course-notebook-body").value="Notes connecting several lessons";
  harness.fields.get("course-notebook-body").emit("input");
  await new Promise(resolve=>setTimeout(resolve,650));await settle();
  assert.equal(saved.body,"Notes connecting several lessons");
  assert.equal(harness.storage.has("coeus.courseNotebook.course"),false);
  await vm.runInContext('state.concept="another-lesson"; loadCourse()',harness.context);
  assert.equal(harness.fields.get("course-notebook-body").value,saved.body);
  const reload=workspace(harness.storage);reload.window.location.pathname="/courses/course";
  reload.responses["/api/courses/course/notebook"]=response;
  await boot(reload);
  assert.equal(reload.fields.get("course-notebook-window").hidden,false);
  assert.equal(reload.fields.get("course-notebook-body").value,saved.body);
});

test("a concurrent notebook edit retains unsaved text and remains conflicted after refresh", async () => {
  const harness=workspace();harness.window.location.pathname="/courses/course";
  harness.responses["/api/courses/course/notebook"]=options=>options.method==="PUT"
    ?jsonResponse({detail:"Changed in another tab"},409)
    :jsonResponse({body:"Saved text",revision:1});
  await boot(harness);await openCourseNotebook(harness);
  harness.fields.get("course-notebook-body").value="My unsaved changes";
  harness.fields.get("course-notebook-body").emit("input");
  await assert.rejects(vm.runInContext("window.CoeusCourseNotebook.flush()",harness.context),/Changed/);
  assert.equal(harness.fields.get("course-notebook-body").value,"My unsaved changes");
  assert.equal(harness.fields.get("reload-course-notebook").hidden,false);
  const reload=workspace(harness.storage);reload.window.location.pathname="/courses/course";
  reload.responses["/api/courses/course/notebook"]={body:"Other tab's saved version",revision:2};
  await boot(reload);
  assert.equal(reload.fields.get("course-notebook-body").value,"My unsaved changes");
  assert.equal(reload.fields.get("save-course-notebook").disabled,true);
  reload.fields.get("course-notebook-body").value="More unsaved changes";
  reload.fields.get("course-notebook-body").emit("input");
  assert.equal(JSON.parse(reload.storage.get("coeus.courseNotebook.course")).revision,1);
});

test("starting a test flushes course writing before locking the notebook", async () => {
  const harness=workspace();harness.window.location.pathname="/courses/course/lessons/lesson";
  harness.responses["/api/courses/course/notebook"]=options=>jsonResponse(options.method==="PUT"
    ?{...JSON.parse(options.body),revision:1}:{body:"",revision:0});
  harness.responses["/api/courses/course/exams"]={id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",threshold:.8,instructions:"Test",questions:[]};
  await boot(harness);await openCourseNotebook(harness);
  harness.fields.get("course-notebook-body").value="Save before testing";
  harness.fields.get("course-notebook-body").emit("input");
  await vm.runInContext('startExam("concept","lesson")',harness.context);
  assert.equal(harness.requestBodies.get("/api/courses/course/notebook").body,"Save before testing");
  assert.ok(harness.requests.lastIndexOf("/api/courses/course/notebook")<harness.requests.indexOf("/api/courses/course/exams"));
  assert.equal(harness.fields.get("course-notebook-window").hidden,true);
  assert.equal(harness.fields.get("toggle-notebook").disabled,true);
});
