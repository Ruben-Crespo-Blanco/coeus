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
  append(...children) {for(const child of children){if(child.parentElement){const index=child.parentElement.children.indexOf(child);if(index>=0)child.parentElement.children.splice(index,1);}this.children.push(child);child.parentElement=this;} if (this.tag === "select" && !this._value) this._value = this.children[0]?.value || "";}
  insertBefore(child, reference) {
    if(child.parentElement){const index=child.parentElement.children.indexOf(child);if(index>=0)child.parentElement.children.splice(index,1);}
    const index=this.children.indexOf(reference);this.children.splice(index<0?this.children.length:index,0,child);child.parentElement=this;return child;
  }
  replaceChildren(...children) {for(const child of this.children)child.parentElement=null;this.children = []; this._value = this.tag === "select" ? "" : this._value; this.append(...children);}
  setAttribute(name, value) {this[name] = value;}
  addEventListener(name, callback) {(this.listeners[name] ||= []).push(callback);}
  emit(name, overrides = {}) {for (const callback of this.listeners[name] || []) callback({target: this, preventDefault() {}, ...overrides});}
  get lastElementChild() {return this.children.at(-1);}
  get firstElementChild() {return this.children[0];}
  showModal() {this.open = true;}
  close() {const wasOpen = this.open; this.open = false; if (wasOpen) this.emit("close");}
  focus() {this.focusCount = (this.focusCount || 0) + 1; if (this.ownerDocument) this.ownerDocument.activeElement = this;}
  scrollIntoView() {}
  getBoundingClientRect() {return {width:this.layoutWidth||900,left:0,top:0,height:500};}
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
  for (const [id,field] of fields) {field.id=id;field.ownerDocument = document;}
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
    "/api/courses/course/assessments": {tests:[],preparing:[],lessons:[]},
    "/api/concepts/lesson/preload": {scheduled:[]},
    "/api/courses/course/tests/start": {job:{id:"fresh",kind:"exam",owner_id:"course",status:"queued",result:null}},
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
  window.history = {replaceState: (_state, _unused, url) => {window.location.pathname = url;}};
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
  vm.runInContext(fs.readFileSync("backend/static/layout.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/navigation.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/assessments.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/passages.js", "utf8"), context);
  vm.runInContext(fs.readFileSync("backend/static/conversation.js", "utf8"), context);
  for(const name of ["test-interface","activity","settings","reading","diagnostics","connections","assistance","practice","model-roles"]) vm.runInContext(fs.readFileSync(`backend/static/${name}.js`,"utf8"),context);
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

test("connections read is explicit and its study controls disappear during a test", async () => {
  const harness=workspace();await boot(harness);
  vm.runInContext('state.course={id:"course"};state.concept="lesson";',harness.context);
  const path="/api/courses/course/connections?across=false&center=&node_offset=0&edge_offset=0&hidden=false";
  harness.responses[path]={nodes:[{id:"lesson",title:"Forces",course_id:"course",course_title:"Mechanics",mastered:false,url:"/courses/course/lessons/lesson"}],edges:[],node_count:1,edge_count:0,next_node_offset:null,next_edge_offset:null};
  assert.equal(harness.requests.some(p=>p.includes("/connections")),false);
  await harness.window.CoeusConnections.open();
  assert.equal(harness.fields.get("connections-panel").hidden,false);
  assert.equal(harness.document.getElementById("build-connections").disabled,true);
  assert.equal(harness.requests.filter(p=>p.includes("/connections")).length,1);
  harness.ui.setExamMode(true);
  assert.equal(harness.fields.get("connections-panel").hidden,true);
  assert.equal(harness.fields.get("connections-panel").inert,true);
  assert.equal(harness.fields.get("connections-button").hidden,true);
  await harness.window.CoeusConnections.open();
  assert.equal(harness.requests.filter(p=>p.includes("/connections")).length,1);
});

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
  harness.fields.get("test-confirm-submit").emit("click");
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
  assert.ok(group.className.includes("current-course"));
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
  harness.responses["/api/courses/course/tests/start"]={attempt:{id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",threshold:.8,instructions:"Test",questions:[]}};
  await boot(harness);await openCourseNotebook(harness);
  harness.fields.get("course-notebook-body").value="Save before testing";
  harness.fields.get("course-notebook-body").emit("input");
  await vm.runInContext('startExam("concept","lesson","bank_practice")',harness.context);
  assert.equal(harness.requestBodies.get("/api/courses/course/notebook").body,"Save before testing");
  assert.ok(harness.requests.lastIndexOf("/api/courses/course/notebook")<harness.requests.indexOf("/api/courses/course/tests/start"));
  assert.equal(harness.fields.get("course-notebook-window").hidden,true);
  assert.equal(harness.fields.get("toggle-notebook").disabled,true);
});


test("pane sizing and DOM order persist with a personal layout per course", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";h.fields.get("study-grid").layoutWidth=1400;
  await boot(h);
  h.ui.openPane("reference");h.ui.openPane("notebook");
  await vm.runInContext('window.CoeusLayout.resize("content","chat",500); window.CoeusLayout.move("notebook","content")',h.context);
  const paneIds=["content-window","chat-window","reference-window","course-notebook-window"];
  const ordered=h.fields.get("study-grid").children.filter(n=>paneIds.includes(n.id)).map(n=>n.id);
  assert.deepEqual(ordered,["course-notebook-window","content-window","chat-window","reference-window"]);
  for(const id of paneIds)assert.ok(parseFloat(h.fields.get(id).style.flexBasis)>=300);
  assert.ok(Math.abs(paneIds.reduce((sum,id)=>sum+parseFloat(h.fields.get(id).style.flexBasis),0)+48-1400)<.01);
  h.fields.get("layout-save").emit("click");
  const saved=JSON.parse(h.storage.get("coeus.layout.course"));
  h.fields.get("layout-reset").emit("click");
  assert.equal(h.fields.get("reference-window").hidden,true);
  h.fields.get("layout-personal").emit("click");
  assert.equal(h.fields.get("reference-window").hidden,false);
  const reload=workspace(h.storage);reload.window.location.pathname="/courses/course";
  await boot(reload);
  const restored=vm.runInContext('JSON.stringify(window.CoeusLayout.current)',reload.context);
  assert.equal(restored,JSON.stringify(saved.personal));
});

test("focus view restores panes without moving content and yields to test isolation", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.ui.openPane("reference");
  h.fields.get("source-content").append(new Element("iframe"));
  const source=h.fields.get("source-content").firstElementChild;
  const before=vm.runInContext('JSON.stringify(window.CoeusLayout.current)',h.context);
  await vm.runInContext('window.CoeusLayout.focusPane("reference")',h.context);
  assert.equal(h.fields.get("content-window").hidden,true);
  assert.equal(h.fields.get("toggle-content")["aria-expanded"],"false");
  assert.equal(h.fields.get("reference-window").hidden,false);
  assert.equal(h.fields.get("restore-workspace").hidden,false);
  assert.equal(h.document.body.dataset.focusPane,"reference");
  h.fields.get("layout-save").emit("click");
  assert.deepEqual(JSON.parse(h.storage.get("coeus.layout.course")).personal,JSON.parse(before));
  h.fields.get("restore-workspace").emit("click");
  assert.equal(h.fields.get("source-content").firstElementChild,source);
  assert.equal(vm.runInContext('JSON.stringify(window.CoeusLayout.current)',h.context),before);
  await vm.runInContext('window.CoeusLayout.focusPane("content")',h.context);
  h.ui.setExamMode(true);
  await vm.runInContext('window.CoeusLayout.showPreset("sources");window.CoeusLayout.focusPane("reference");window.CoeusLayout.move("reference","content")',h.context);
  assert.equal(h.fields.get("workspace-layout-tools").hidden,true);
  for(const id of ["content-window","chat-window","reference-window","course-notebook-window"])assert.equal(h.fields.get(id).hidden,true);
  assert.equal(h.fields.get("source-content").children.length,0);
  h.ui.setExamMode(false);
  assert.equal(vm.runInContext('JSON.stringify(window.CoeusLayout.current)',h.context),before);
});

test("divider pointer and keyboard resizing stay bounded and stack on narrow screens", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";await boot(h);
  const separator=h.fields.get("study-grid").children.find(n=>n.className==="pane-divider"&&!n.hidden);
  assert.ok(separator);
  const original=parseFloat(h.fields.get("content-window").style.flexBasis);
  separator.emit("pointerdown",{clientX:400,pointerId:1});
  separator.emit("pointermove",{clientX:450,pointerId:1});
  separator.emit("pointerup",{pointerId:1});
  assert.ok(parseFloat(h.fields.get("content-window").style.flexBasis)>original);
  separator.emit("keydown",{key:"End"});
  assert.ok(parseFloat(h.fields.get("chat-window").style.flexBasis)>=300);
  separator.emit("keydown",{key:"Home"});
  assert.ok(parseFloat(h.fields.get("content-window").style.flexBasis)>=300);
  h.fields.get("study-grid").layoutWidth=260;h.ui.refreshPanes(false);
  assert.equal(parseFloat(h.fields.get("content-window").style.flexBasis),260);
  assert.equal(separator.hidden,true);
});

test("workspace presets do not request generation and course layouts stay independent", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";await boot(h);
  await vm.runInContext('window.CoeusLayout.showPreset("sources")',h.context);
  const first=vm.runInContext('JSON.stringify(window.CoeusLayout.current)',h.context);
  h.responses["/api/courses/other"]={...h.responses["/api/courses/course"],id:"other"};
  h.responses["/api/courses/other/dashboard"]=h.responses["/api/courses/course/dashboard"];
  await vm.runInContext('loadCourse("other");',h.context);
  h.fields.get("layout-reset").emit("click");
  assert.equal(h.fields.get("reference-window").hidden,true);
  await vm.runInContext('loadCourse("course");',h.context);
  assert.equal(vm.runInContext('JSON.stringify(window.CoeusLayout.current)',h.context),first);
  assert.equal(h.requests.some(path=>path.startsWith("/api/jobs/")),false);
});

function addLockedLesson(h) {
  const course=h.responses["/api/courses/course"];
  course.plan=JSON.parse(JSON.stringify(course.plan));
  course.plan.chapters[0].units[0].concepts.push({id:"future",title:"Future topic",objective:"PRIVATE OBJECTIVE"});
  course.progress={lesson:{unlocked:true,mastered:false},future:{unlocked:false,mastered:false}};
}

test("outline filtering and next navigation disclose titles without opening locked lessons", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";addLockedLesson(h);await boot(h);
  const next=descendants(h.fields.get("lesson-neighbors")).find(n=>n.textContent==="Next lesson");
  assert.equal(next.disabled,true);
  assert.match(h.fields.get("lesson-navigation-status").textContent,/Pass the preceding/);
  h.fields.get("outline-query").value="Future";h.fields.get("outline-query").emit("input");
  const rows=descendants(h.fields.get("plan")).filter(n=>n.className==="concept");
  assert.equal(rows[0].hidden,true);assert.equal(rows[1].hidden,false);
  assert.equal(rows[1].firstElementChild.href,undefined);
  assert.equal(rows[1].firstElementChild.title,undefined);
  h.fields.get("outline-current").emit("click");
  assert.equal(h.fields.get("outline-query").value,"");
  assert.equal(rows[0].hidden,false);
  assert.equal(h.requests.some(path=>path.includes("/concepts/future")||path.includes("/lessons/future")),false);
});

test("outline collapse and sidebar position persist independently of filtering", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.fields.get("outline-collapse").emit("click");
  h.fields.get("courses").scrollTop=175;h.fields.get("courses").emit("scroll");
  h.fields.get("outline-query").value="Forces";h.fields.get("outline-query").emit("input");
  assert.equal(h.fields.get("plan").firstElementChild.open,true);
  h.fields.get("outline-clear").emit("click");
  assert.equal(h.fields.get("plan").firstElementChild.open,false);
  const reload=workspace(h.storage);reload.window.location.pathname="/courses/course/lessons/lesson";await boot(reload);
  assert.equal(reload.fields.get("plan").firstElementChild.open,false);
  assert.equal(reload.fields.get("courses").scrollTop,175);
  reload.fields.get("outline-current").emit("click");
  assert.equal(reload.fields.get("plan").firstElementChild.open,true);
});

test("library search keeps the active outline, while pins and sorting survive reload", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";
  h.responses["/api/courses"]=[{id:"course",title:"Mechanics",created_at:"2026-01-01"},...Array.from({length:20},(_,i)=>({id:`c${i}`,title:`Course ${String(i).padStart(2,"0")}`,created_at:`2026-02-${String(i+1).padStart(2,"0")}`}))];
  await boot(h);
  h.fields.get("library-query").value="No such course";h.fields.get("library-query").emit("input");
  assert.equal(h.fields.get("courses").firstElementChild.dataset.courseId,"course");
  assert.equal(h.fields.get("courses").firstElementChild.lastElementChild,h.fields.get("outline"));
  assert.match(h.fields.get("library-results").textContent,/0 matching.*kept visible/);
  h.fields.get("library-clear").emit("click");
  const target=h.fields.get("courses").children.find(n=>n.dataset.courseId==="c19");
  target.children.find(n=>n.textContent==="Pin").emit("click");
  h.fields.get("library-sort").value="title";h.fields.get("library-sort").emit("change");
  assert.equal(h.fields.get("courses").firstElementChild.dataset.courseId,"c19");
  const reload=workspace(h.storage);reload.window.location.pathname="/courses/course";reload.responses["/api/courses"]=h.responses["/api/courses"];await boot(reload);
  assert.equal(reload.fields.get("library-sort").value,"title");
  assert.equal(reload.fields.get("courses").firstElementChild.dataset.courseId,"c19");
  assert.match(descendants(reload.fields.get("courses")).find(n=>n.className==="course-recency"&&n.textContent.startsWith("Last opened" )).textContent,/Last opened/);
});


test("pane order buttons move between open neighbours rather than hidden panes", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";await boot(h);
  await vm.runInContext('window.CoeusLayout.showPreset("sources")',h.context);
  const earlier=descendants(h.fields.get("pane-actions-reference")).find(n=>n.textContent==="Move earlier");
  assert.equal(earlier.disabled,false);earlier.emit("click");
  const current=JSON.parse(vm.runInContext('JSON.stringify(window.CoeusLayout.current)',h.context));
  assert.ok(current.order.indexOf("reference")<current.order.indexOf("content"));
  assert.equal(h.fields.get("chat-window").hidden,true);
});


// Model the connected DOM for the movable outline. The generic harness keeps ID
// references independently, which previously masked detached-element lookups.
function trackConnectedOutline(h) {
  const ids=["outline","plan","outline-query","outline-current","outline-expand","outline-collapse","outline-clear","outline-results"];
  const outline=h.fields.get("outline");
  h.fields.get("outline-home").append(outline);
  for(const id of ids.filter(id=>id!=="outline"))outline.append(h.fields.get(id));
  const lookup=h.document.getElementById;
  h.document.getElementById=id=>{
    if(!ids.includes(id))return lookup(id);
    const node=h.fields.get(id);
    let ancestor=node;
    while(ancestor){
      if(ancestor===h.fields.get("courses")||ancestor===h.fields.get("outline-home"))return node;
      ancestor=ancestor.parentElement;
    }
    return null;
  };
}

test("existing course navigation survives repeated library rebuilds with a connected outline", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";
  h.responses["/api/courses"]=[{id:"course",title:"Mechanics"}];
  h.responses["/api/courses/course/next"]={type:"lesson",concept_id:"lesson",title:"Forces"};
  trackConnectedOutline(h);
  let destination;h.window.location.assign=url=>{destination=url;};
  await boot(h);
  assert.equal(h.fields.get("status").textContent,"");
  for(let i=0;i<3;i++)await vm.runInContext("listCourses();",h.context);
  await vm.runInContext("loadCourse();",h.context);
  assert.equal(h.document.getElementById("outline"),h.fields.get("outline"));
  assert.equal(h.document.getElementById("plan"),h.fields.get("plan"));
  assert.equal(h.fields.get("courses").firstElementChild.lastElementChild,h.fields.get("outline"));
  h.fields.get("next-button").emit("click");await settle();
  assert.equal(h.fields.get("status").textContent,"");
  assert.equal(destination,"/courses/course/lessons/lesson");
  h.responses["/api/courses/course/next"]={type:"recall",concept_id:"lesson",title:"Forces"};
  h.ui.openPane("notebook");
  h.fields.get("toggle-content").emit("click");
  assert.equal(h.fields.get("content-window").hidden,true);
  h.fields.get("next-button").emit("click");await settle();
  assert.equal(destination,"/courses/course/lessons/lesson?activity=recall");
  assert.equal(h.fields.get("content-window").hidden,false);
  assert.equal(JSON.parse(h.storage.get("coeus.layout.course")).current.open.content,true);
});

test("the live outline remains connected through empty and filtered library renders", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/courses"]=[{id:"course",title:"Mechanics"}];
  trackConnectedOutline(h);await boot(h);
  h.responses["/api/courses"]=[];await vm.runInContext("listCourses()",h.context);
  assert.equal(h.document.getElementById("outline").parentElement,h.fields.get("outline-home"));
  h.responses["/api/courses"]=[{id:"course",title:"Mechanics"}];
  await vm.runInContext("listCourses()",h.context);
  h.fields.get("library-query").value="Other material";h.fields.get("library-query").emit("input");
  assert.equal(h.document.getElementById("outline"),h.fields.get("outline"));
  assert.equal(h.fields.get("status").textContent,"");
  assert.ok(h.fields.get("plan").children.length);
});


test("saved tutor replies retry a failed refresh and ignore late draft events", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  const running={id:"draft-job",kind:"tutor",owner_id:"lesson",status:"running",stage:"Writing",provisional_text:"Draft only"};
  h.responses["/api/jobs"]=[running];
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);await settle();
  assert.equal(h.fields.get("tutor-live").hidden,false);
  const original=h.responses["/api/concepts/lesson/conversation"];
  h.responses["/api/concepts/lesson/conversation"]=()=>jsonResponse({detail:"Temporary refresh failure"},503);
  h.responses["/api/jobs"]=[{...running,status:"succeeded",stage:"Complete"}];
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);await settle();
  h.responses["/api/concepts/lesson/conversation"]={...original,messages:[{id:2,role:"assistant",status:"saved",content:{text:"Final saved answer",citations:[],issues:[]}}]};
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);await settle();
  assert.ok(descendants(h.fields.get("conversation")).some(n=>n.textContent==="Final saved answer"));
  assert.equal(h.fields.get("tutor-live").hidden,true);
  h.responses["/api/jobs"]=[running];
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);await settle();
  assert.equal(h.fields.get("tutor-live").hidden,true);
});

test("relationship illustrations keep long labels and named links legible as wrapping cards", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/concepts/lesson/lesson"].lesson.sections=[{title:"Explanation",text:"Read",citations:[]}];
  const long="A long scientific concept label that must not be clipped inside a tiny SVG rectangle";
  h.responses["/api/concepts/lesson/visuals"]=[{id:"diagram",spec:{kind:"diagram",section_index:0,title:"Relationships",alternative:"A named relationship",purpose:"Show the connection",reading_guide:"Follow the named link",nodes:[{id:"a",label:long},{id:"b",label:"Second concept"}],edges:[{source:"a",target:"b",label:"produces"}],caption:{text:"Supported explanation",citations:[]}}}];
  await boot(h);
  const nodes=descendants(h.document.getElementById("section-visuals-0"));
  assert.ok(nodes.some(n=>n.tag==="h4"&&n.textContent===long));
  assert.ok(nodes.some(n=>n.className==="relationship-label"&&n.textContent==="produces"));
  assert.ok(nodes.some(n=>n.textContent.includes("How to read this:")));
});

test("external tutor lookup is explicit and outside evidence is labelled", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.responses["/api/jobs/tutor/lesson"]={id:"online-job",kind:"tutor",owner_id:"lesson",status:"queued"};
  h.fields.get("tutor-web-search").checked=true;h.fields.get("tutor-web-search").emit("change");
  h.fields.get("tutor-web-query").value="presolar grain origins";
  h.fields.get("message").value="Find outside evidence";
  h.fields.get("tutor-form").emit("submit");await settle();
  assert.equal(h.requestBodies.get("/api/jobs/tutor/lesson").web_search,true);
  assert.equal(h.requestBodies.get("/api/jobs/tutor/lesson").search_query,"presolar grain origins");
  const original=h.responses["/api/concepts/lesson/conversation"];
  h.responses["/api/concepts/lesson/conversation"]={...original,messages:[{id:3,role:"assistant",status:"saved",content:{text:"A supported answer",citations:[],issues:[],research:{requested:true,status:"found",sources:[{title:"Outside source",url:"https://example.org/study"}]}}}]};
  await vm.runInContext("restoreConversation()",h.context);
  assert.ok(descendants(h.fields.get("conversation")).some(n=>n.className==="external-reference-notice"&&n.textContent.includes("not uploaded course content")));
});


test("begin test queues preparation and opens automatically without a second click", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.responses["/api/courses/course/tests/start"]={job:{id:"fresh",status:"queued"}};
  h.responses["/api/courses/course/assessments"]={tests:[],preparing:[{id:"fresh",scope:"concept",scope_id:"lesson",status:"queued"}],lessons:[]};
  await vm.runInContext('startExam("concept","lesson")',h.context);await settle();
  assert.equal(h.window.CoeusWorkspace.isExamMode(),false);
  assert.equal(h.fields.get("jobs-panel").hidden,true);
  assert.equal(h.fields.get("test-button").disabled,true);
  assert.ok(h.fields.get("test-preparation-status").textContent.includes("automatically"));
  h.responses["/api/courses/course/assessments"]={tests:[{preparation_id:"fresh",scope:"concept",scope_id:"lesson",purpose:"practice",state:"ready",start_allowed:true,title:"Forces"}],preparing:[],lessons:[]};
  h.responses["/api/courses/course/tests/start"]={attempt:{id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",threshold:.8,instructions:"Test",questions:[]}};
  await h.window.CoeusAssessments.refresh();await settle();
  assert.equal(h.window.CoeusWorkspace.isExamMode(),true);
  assert.equal(h.requestBodies.get("/api/courses/course/tests/start").preparation_id,"fresh");
});

test("a previously ready test is visible and begins with one action", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/courses/course/assessments"]={tests:[{preparation_id:"old-ready",scope:"concept",scope_id:"lesson",purpose:"practice",state:"ready",start_allowed:true,title:"Forces"}],preparing:[],lessons:[{title:"Acceleration",state:"prepared",unlocked:false}]};
  h.responses["/api/courses/course/tests/start"]={attempt:{id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",threshold:.8,instructions:"Test",questions:[]}};
  await boot(h);
  assert.ok(h.fields.get("test-preparation-status").textContent.includes("Test ready"));
  assert.ok(descendants(h.fields.get("prepared-tests-list")).some(n=>n.textContent.includes("generated")));
  h.fields.get("test-button").emit("click");await settle();
  assert.equal(h.window.CoeusWorkspace.isExamMode(),true);
  assert.equal(h.requests.filter(path=>path==="/api/courses/course/tests/start").length,1);
  assert.equal(h.fields.get("assessment-toolbar").hidden,true);
});

test("question bank opens historical practice with explicit neutral feedback", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/courses/course/question-bank"]={count:4,concepts:[{concept_id:"lesson",title:"Forces",count:4}]};
  h.responses["/api/courses/course/tests/start"]={attempt:{id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",purpose:"bank_practice",bank_practice:true,threshold:.8,instructions:"Exact-set scoring",questions:[]}};
  await boot(h);await vm.runInContext('openQuestionBank()',h.context);
  const practice=descendants(h.fields.get("result-panel")).find(n=>n.tag==="button"&&n.textContent==="Practice this lesson");
  assert.ok(practice);practice.emit("click");await settle();
  assert.equal(h.requestBodies.get("/api/courses/course/tests/start").purpose,"bank_practice");
  assert.ok(h.fields.get("exam-instructions").textContent.includes("previously seen"));
  await vm.runInContext('renderResult({bank_practice:true,passed:true,score:1,feedback:[]},document.getElementById("result-panel"))',h.context);
  const text=descendants(h.fields.get("result-panel")).map(n=>n.textContent).join(" ");
  assert.ok(text.includes("Practice complete"));assert.ok(text.includes("were not changed"));
  assert.equal(text.includes("have been updated"),false);
});


test("recovering generation stays active and minimized without exposing model errors", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.responses["/api/jobs"]=[{id:"recover",kind:"exam",owner_id:"course",status:"retrying",stage:"Preparing and checking your material again automatically. You can keep studying.",error:null,recovery:{attempts:2,reason:"content",retry_at:"2026-12-11T12:00:00Z"}}];
  h.responses["/api/courses/course/assessments"]={tests:[],preparing:[{...h.responses["/api/jobs"][0],scope:"concept",scope_id:"lesson"}],lessons:[]};
  await h.window.CoeusRecovery.loadJobs();await settle();
  assert.ok(h.fields.get("show-jobs").textContent.includes("1 active"));
  assert.equal(h.fields.get("show-jobs").textContent.includes("need attention"),false);
  assert.equal(h.fields.get("jobs-panel").hidden,true);
  const nodes=descendants(h.fields.get("jobs-list"));
  assert.ok(nodes.some(n=>n.tag==="button"&&n.textContent==="Cancel"));
  assert.equal(nodes.some(n=>n.textContent==="Resume unfinished stage"),false);
  assert.equal(h.window.CoeusWorkspace.isExamMode(),false);
  assert.ok(h.fields.get("test-preparation-status").textContent.includes("automatically"));
});

test("access blocks give an actionable message with developer diagnostics only on request", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.responses["/api/jobs"]=[{id:"blocked",kind:"exam",owner_id:"course",status:"blocked",stage:"Waiting for your usage allowance",error:"Review Usage and limits, then continue the saved task.",recovery:{attempts:1,reason:"usage",retry_at:null}}];
  h.responses["/api/jobs/blocked/diagnostics"]={last_error:"Private q1: novel_scenario"};
  await h.window.CoeusRecovery.loadJobs();await settle();
  const nodes=descendants(h.fields.get("jobs-list"));
  assert.ok(nodes.some(n=>n.tag==="button"&&n.textContent==="Continue saved preparation"));
  assert.equal(h.requests.includes("/api/jobs/blocked/diagnostics"),false);
  assert.equal(nodes.some(n=>n.textContent.includes("novel_scenario")),false);
  const details=nodes.find(n=>n.tag==="details"&&n.children.some(child=>child.textContent==="Development diagnostics"));
  details.open=true;details.emit("toggle");await settle();
  assert.ok(h.requests.includes("/api/jobs/blocked/diagnostics"));
});

test("a recovered job advances after a blocked state and ignores stale failure snapshots", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  const job={id:"recover",kind:"exam",owner_id:"course",status:"blocked",stage:"Waiting for usage",error:"Review usage",updated_at:"2026-12-11T10:00:00Z",recovery:{attempts:1,reason:"usage"}};
  h.responses["/api/jobs"]=[job];await h.window.CoeusRecovery.loadJobs();await settle();
  const running={...job,status:"retrying",stage:"Continuing automatically",error:null,updated_at:"2026-12-11T10:01:00Z"};
  h.responses["/api/courses/course/assessments"]={tests:[],preparing:[{...running,scope:"concept",scope_id:"lesson"}],lessons:[]};
  h.responses["/api/jobs"]=[running];await h.window.CoeusRecovery.loadJobs();await settle();
  h.responses["/api/jobs"]=[job];await h.window.CoeusRecovery.loadJobs();await settle();
  assert.ok(h.fields.get("test-preparation-status").textContent.includes("Continuing automatically"));
  h.responses["/api/jobs"]=[{...job,status:"succeeded",stage:"Complete",error:null,updated_at:"2026-12-11T10:02:00Z",result:{preparation_id:"recover",course_id:"course",scope:"concept",scope_id:"lesson",purpose:"practice",consumed:false}}];
  await h.window.CoeusRecovery.loadJobs();await settle();
  h.responses["/api/courses/course/assessments"]={tests:[{preparation_id:"recover",title:"Forces",scope:"concept",scope_id:"lesson",purpose:"practice",state:"ready",start_allowed:true}],preparing:[],lessons:[]};
  await h.window.CoeusAssessments.refresh();
  assert.ok(h.fields.get("test-preparation-status").textContent.includes("Test ready"));
});


test("pending begin-test intent survives reload and opens the ready test automatically", async () => {
  const storage=new Map([["coeus.test-start.course",JSON.stringify({request:{scope:"concept",scope_id:"lesson",purpose:"practice"},lesson:"lesson",job:"fresh"})]]);
  const h=workspace(storage);h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/courses/course/assessments"]={tests:[{preparation_id:"fresh",scope:"concept",scope_id:"lesson",purpose:"practice",state:"ready",start_allowed:true,title:"Forces"}],preparing:[],lessons:[]};
  h.responses["/api/courses/course/tests/start"]={attempt:{id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",threshold:.8,instructions:"Test",questions:[]}};
  await boot(h);await h.window.CoeusAssessments.refresh();await settle();
  assert.equal(h.window.CoeusWorkspace.isExamMode(),true);
  assert.equal(storage.has("coeus.test-start.course"),false);
});

test("background preloading runs on lesson open but never begins an unrequested test", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/courses/course/assessments"]={tests:[{preparation_id:"ready",scope:"concept",scope_id:"lesson",purpose:"practice",state:"ready",start_allowed:true,title:"Forces"}],preparing:[],lessons:[]};
  await boot(h);await h.window.CoeusAssessments.refresh();await settle();
  assert.equal(h.requests.filter(path=>path==="/api/concepts/lesson/preload").length,1);
  assert.equal(h.requests.includes("/api/courses/course/tests/start"),false);
  assert.equal(h.window.CoeusWorkspace.isExamMode(),false);
});

test("keep studying withdraws auto-start while retaining the prepared test", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";await boot(h);
  h.responses["/api/courses/course/tests/start"]={job:{id:"fresh",status:"queued"}};
  h.responses["/api/courses/course/assessments"]={tests:[],preparing:[{id:"fresh",scope:"concept",scope_id:"lesson",status:"queued"}],lessons:[]};
  await vm.runInContext('startExam("concept","lesson")',h.context);
  h.fields.get("cancel-test-start").emit("click");await settle();
  h.responses["/api/courses/course/assessments"]={tests:[{preparation_id:"fresh",scope:"concept",scope_id:"lesson",purpose:"practice",state:"ready",start_allowed:true,title:"Forces"}],preparing:[],lessons:[]};
  await h.window.CoeusAssessments.refresh();await settle();
  assert.equal(h.window.CoeusWorkspace.isExamMode(),false);
  assert.equal(h.fields.get("test-button").disabled,false);
  assert.ok(h.fields.get("test-preparation-status").textContent.includes("Test ready"));
});

test("begin-test controls are outside the collapsible editable panes beneath the current title", () => {
  const html=fs.readFileSync("backend/static/index.html","utf8");
  const toolbar=html.indexOf('id="assessment-toolbar"'), title=html.indexOf('id="lesson-title"'), begin=html.indexOf('id="test-button"'), grid=html.indexOf('id="study-grid"');
  assert.ok(toolbar<title&&title<begin&&begin<grid);
  const h=workspace();h.ui.openPane("notebook");
  h.fields.get("assessment-toolbar").hidden=false;
  h.fields.get("content-window").open=false;h.ui.refreshPanes();
  assert.equal(h.fields.get("assessment-toolbar").hidden,false);
});


test("an older running server gives an update instruction instead of a raw missing-route error", async () => {
  const h=workspace();await boot(h);
  h.responses["/api/courses/course/assessments"]=()=>({status:404,ok:false,json:async()=>({detail:"Not Found"})});
  await assert.rejects(vm.runInContext('api("/api/courses/course/assessments")',h.context),/Restart Coeus/);
});


test("delayed remediation preserves submitted feedback and the reader's place", async () => {
  for (const resumed of [false, true]) {
  const active = {id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",purpose:"practice",threshold:.8,instructions:"Choose",questions:[{id:"q1",prompt:"Question",options:[{id:"A",text:"Choice"}]}]};
  const h=workspace(new Map(),resumed ? active : null);
  if (!resumed) h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/exams/exam/submit"]={passed:false,score:.5,feedback:[]};
  h.responses["/api/jobs/lessons/lesson"]={id:"remediation",kind:"lesson",owner_id:"lesson",status:"queued"};
  await boot(h);
  h.responses["/api/concepts/lesson/lesson"].needs_generation=true;
  if (!resumed) {h.context.pendingAttempt=active;await vm.runInContext("renderExam(pendingAttempt)",h.context);}
  descendants(h.fields.get("questions")).find(node=>node.type==="checkbox").checked=true;
  h.fields.get("exam-form").emit("submit");h.fields.get("test-confirm-submit").emit("click");await settle();
  assert.equal(h.fields.get("result-panel").hidden,false);
  h.fields.get("reading-scroll").scrollTop=260;
  h.responses["/api/concepts/lesson/lesson"].needs_generation=false;
  h.responses["/api/concepts/lesson/lesson"].lesson.remediation={text:"Targeted help",citations:[],issues:[]};
  h.responses["/api/jobs"]=[{id:"remediation",kind:"lesson",owner_id:"lesson",status:"succeeded",result:{course_id:"course"}}];
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);await settle();
  assert.equal(h.fields.get("result-panel").hidden,false);
  assert.equal(h.fields.get("reading-scroll").scrollTop,260);
  assert.equal(h.document.activeElement.id,"result-title");
  assert.ok(descendants(h.fields.get("lesson")).some(node=>node.textContent==="Targeted help"));
  }
});

test("resumed cross-lesson practice aligns its address and identifies the tested material", async () => {
  const active={id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",purpose:"bank_practice",bank_practice:true,threshold:.8,instructions:"Choose",context:{course:"Mechanics",path:["Foundations","Motion","Forces"]},questions:[]};
  const h=workspace(new Map(),active);h.window.location.pathname="/courses/course/lessons/acceleration";
  await boot(h);
  assert.equal(h.window.location.pathname,"/courses/course/lessons/lesson");
  assert.equal(vm.runInContext("state.concept",h.context),"lesson");
  assert.match(h.fields.get("exam-context").textContent,/Mechanics \/ Foundations \/ Motion \/ Forces \/ Practice only/);
  assert.equal(h.requests.some(path=>path.includes("/concepts/")),false);
});

async function previewAuditPdf(h) {
  h.fields.get("goal").value="Learn this material";
  h.fields.get("pdf").files=[{name:"a.pdf",size:100}];h.fields.get("pdf").emit("change");
  h.responses["/api/imports/preview"]={valid:true,import_id:"prepared",files:[{path:"a.pdf",pages:1,duplicate_of:null,error:null,sha256:"abc"}],pages:1,characters:100,bytes:100,errors:[],notice:"Local preview"};
  h.fields.get("preview-import").emit("click");await settle();
}

test("missing model setup is explained beside import and preserves the preview", async () => {
  const h=workspace();await boot(h);await previewAuditPdf(h);
  h.fields.get("model").value="__custom__";h.fields.get("custom-model").value="";
  h.fields.get("upload-form").emit("submit");await settle();
  assert.equal(h.fields.get("import-error").hidden,false);
  assert.match(h.fields.get("import-error").textContent,/Choose a model in Settings/);
  assert.equal(h.requests.includes("/api/provider-check"),false);
  assert.equal(h.document.activeElement.id,"configure-import");
  h.fields.get("configure-import").emit("click");
  assert.equal(h.fields.get("settings-dialog").open,true);
  h.fields.get("custom-model").value="configured-model";h.fields.get("custom-model").emit("input");
  h.fields.get("close-settings").emit("click");
  assert.equal(h.fields.get("goal").value,"Learn this material");
  assert.equal(h.fields.get("pdf").files.length,1);
  assert.equal(h.fields.get("import-error").hidden,true);
  assert.equal(h.document.activeElement.id,"configure-import");
});

test("a finished import offers learning directly while generation tasks stay minimized", async () => {
  const h=workspace();await boot(h);await previewAuditPdf(h);
  h.responses["/api/provider-check"]={capabilities:["JSON"],notice:"Synthetic check"};
  h.responses["/api/imports/prepared/start"]={id:"import-job",kind:"course",status:"queued"};
  h.fields.get("upload-form").emit("submit");await settle();
  assert.match(h.fields.get("import-status").textContent,/Preparing your course/);
  h.responses["/api/courses"]=[{id:"course",title:"Mechanics"}];
  h.responses["/api/jobs"]=[{id:"import-job",kind:"course",status:"succeeded",result:{course_id:"course"}}];
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);await settle();
  assert.equal(h.fields.get("import-ready").hidden,false);
  assert.match(h.fields.get("import-ready-status").textContent,/Mechanics is ready/);
  assert.equal(h.fields.get("welcome-create").textContent,"Create another course");
  assert.match(h.fields.get("welcome-open").textContent,/Start learning Mechanics/);
  assert.equal(h.fields.get("jobs-panel").hidden,true);
  h.responses["/api/courses/course/next"]={type:"lesson",concept_id:"lesson"};
  let destination;h.window.location.assign=value=>{destination=value;};
  h.fields.get("import-ready-link").emit("click");await settle();
  assert.equal(destination,"/courses/course/lessons/lesson");
});

test("completed courses show recall timing and offer revisiting rather than an alert", async () => {
  const h=workspace();h.window.location.pathname="/courses/course";
  h.responses["/api/courses/course"].progress.lesson.mastered=true;
  h.responses["/api/courses/course/dashboard"].next={type:"complete",reason:"Every lesson has passed.",next_review_at:"2030-01-03T10:00:00+00:00"};
  h.responses["/api/courses/course/next"]={type:"complete",message:"All lessons passed for now.",next_review_at:"2030-01-03T10:00:00+00:00"};
  h.responses["/api/courses/course/review-queue"]={total:0,remaining:0,batch:[],deferred:[],next_review_at:"2030-01-03T10:00:00+00:00"};
  await boot(h);
  assert.equal(h.fields.get("next-button").textContent,"Revisit lessons");
  assert.equal(h.fields.get("course-completion").hidden,false);
  assert.match(h.fields.get("course-completion").textContent,/Next recall:/);
  h.fields.get("next-button").emit("click");await settle();
  assert.equal(h.fields.get("status").textContent,"");
  assert.equal(h.document.activeElement.id,"outline-query");
  h.fields.get("show-review-queue").emit("click");await settle();
  assert.ok(descendants(h.fields.get("review-list")).some(node=>node.textContent.includes("Next recall:")));
});

test("an open history refreshes after submission and uses learner-facing test labels", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  const old={id:"old",scope:"concept",purpose:"bank_practice",context:{course:"Mechanics",path:["Foundations","Motion","Forces"]},result:{passed:false,score:.5,feedback:[],submitted_at:"2026-01-01T10:00:00Z"}};
  h.responses["/api/courses/course/history"]=[old];await boot(h);
  h.fields.get("history-button").emit("click");await settle();
  assert.match(h.fields.get("history").children[0].children[0].textContent,/Practice only/);
  const active={id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",purpose:"practice",threshold:.8,instructions:"Choose",questions:[{id:"q1",prompt:"Question",options:[{id:"A",text:"Choice"}]}]};
  h.context.activeForHistory=active;await vm.runInContext("renderExam(activeForHistory)",h.context);
  h.responses["/api/courses/course/history"]=[{...old,id:"exam",purpose:"practice",result:{...old.result,score:1,passed:true}},old];
  descendants(h.fields.get("questions")).find(node=>node.type==="checkbox").checked=true;
  h.fields.get("exam-form").emit("submit");h.fields.get("test-confirm-submit").emit("click");await settle();
  assert.equal(h.fields.get("history-panel").hidden,false);
  assert.equal(h.fields.get("history").children.length,2);
  assert.match(h.fields.get("history").children[0].children[0].textContent,/Lesson mastery check.*100%/);
});

test("passage actions retain drafts and quote with provenance without sending", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/concepts/lesson/lesson"].lesson.sections=[{heading:"Forces",text:"Force changes motion.",citations:[{source_id:"source",source_title:"Physics",page:1}]}];
  await boot(h);
  h.fields.get("message").value="My existing thought";
  const actions=h.fields.get("lesson").children.find(n=>n.id==="passage-0").children.find(n=>n.className==="passage-actions");
  actions.firstElementChild.emit("click");
  for(let i=0;i<30&&vm.runInContext("state.busy",h.context);i++)await new Promise(r=>setImmediate(r));
  assert.match(h.fields.get("message").value,/My existing thought/);
  assert.match(h.fields.get("message").value,/Physics, p\. 1/);
  assert.match(h.fields.get("message").value,/#passage-0/);
  assert.equal(h.requests.some(p=>p.includes("/jobs/tutor")),false);
  h.ui.setExamMode(true);assert.equal(h.fields.get("selection-tools").hidden,true);
});

test("discussion search includes older saved messages and retains reading place on arrival", async () => {
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  const rows=Array.from({length:90},(_,i)=>({id:i+1,role:"assistant",content:{text:`Reply ${i}`,citations:[]}}));
  h.responses["/api/concepts/lesson/conversation"].messages=rows;
  await boot(h);
  assert.equal(h.fields.get("conversation").children.length,40);
  h.fields.get("conversation-query").value="Reply 1";
  h.fields.get("conversation-find-previous").emit("click");
  assert.equal(h.fields.get("conversation-status").textContent,"Match 11 of 11.");
  h.fields.get("teacher-scroll").scrollHeight=8000;
  h.fields.get("teacher-scroll").clientHeight=500;
  h.fields.get("teacher-scroll").scrollTop=123;
  h.fields.get("teacher-scroll").emit("scroll");
  vm.runInContext('window.CoeusConversation.render([...'+JSON.stringify(rows)+',{id:91,role:"assistant",content:{text:"New reply",citations:[]}}],null)',h.context);
  assert.equal(h.fields.get("teacher-scroll").scrollTop,123);
  assert.equal(h.fields.get("conversation-new").hidden,false);
  h.fields.get("conversation-latest").emit("click");
  assert.equal(h.fields.get("teacher-scroll").scrollTop,8000);
  assert.equal(h.fields.get("conversation-new").hidden,true);
});

test("test review requires complete answers, restores flags and submits only after confirmation", async () => {
  const active={id:"exam",course_id:"course",scope:"concept",scope_id:"lesson",threshold:.8,instructions:"Choose",questions:[{id:"q1",prompt:"Question",options:[{id:"A",text:"Choice"}]}]};
  const h=workspace(new Map(),active);
  h.responses["/api/exams/exam/draft"]={answers:[],flags:["q1"]};await boot(h);
  assert.match(h.fields.get("test-navigator").firstElementChild.textContent,/Unanswered.*Flagged/);
  h.fields.get("exam-form").emit("submit");
  assert.equal(h.fields.get("test-confirm-submit").disabled,true);
  assert.equal(h.requests.some(p=>p.endsWith("/submit")),false);
  const option=descendants(h.fields.get("questions")).find(n=>n.type==="checkbox");option.checked=true;
  h.fields.get("exam-form").emit("input");h.fields.get("exam-form").emit("submit");
  assert.equal(h.fields.get("test-confirm-submit").disabled,false);
  assert.match(h.fields.get("test-review-summary").textContent,/1 of 1 answered.*1 flagged/);
  h.fields.get("test-confirm-submit").emit("click");await settle();
  assert.equal(h.requestBodies.get("/api/exams/exam/draft").flags[0],"q1");
  assert.equal(h.requests.filter(p=>p.endsWith("/submit")).length,1);
});

test("activity is quiet, dismissible and opens the matching minimized task",async()=>{
  const h=workspace();await boot(h);
  h.responses["/api/jobs"]=[{id:"failed-task",kind:"exam",owner_id:"lesson",status:"failed",error:"A checked stage needs replacement",updated_at:"2026-12-12T10:00:00Z"}];
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);
  assert.equal(h.fields.get("activity-panel").hidden,true);
  assert.match(h.fields.get("activity-button").textContent,/1/);
  const notice=h.fields.get("activity-list").firstElementChild;
  notice.children[1].emit("click");await settle();
  assert.equal(h.fields.get("jobs-panel").hidden,false);
  assert.equal(h.document.getElementById("job-details-failed-task").hidden,false);
  notice.children[2].emit("click");await settle();
  await vm.runInContext("window.CoeusRecovery.loadJobs()",h.context);
  assert.equal(h.fields.get("activity-button").textContent,"Activity");
  assert.equal(h.requests.some(p=>p.endsWith("/resume")),false);
});

test("settings distinguish unsaved values and dated checks; reading preferences reset separately",async()=>{
  const h=workspace();await boot(h);
  h.fields.get("settings-show-appearance").emit("click");
  assert.equal(h.fields.get("settings-appearance").hidden,false);
  h.fields.get("custom-model").value="new-model";h.fields.get("custom-model").emit("input");
  assert.match(h.fields.get("connection-save-state").textContent,/Unsaved/);
  assert.match(h.fields.get("connection-check-state").textContent,/Not checked/);
  vm.runInContext("window.CoeusSettings.checked(true)",h.context);
  assert.match(h.fields.get("connection-check-state").textContent,/Last checked.*succeeded/);
  h.ui.applyAppearance({theme:"dark",spacing:"relaxed",measure:"narrow"});
  assert.equal(h.document.documentElement.style["--reading-spacing"],"2");
  h.fields.get("reset-reading").emit("click");
  assert.equal(h.document.documentElement.style["--reading-spacing"],"1.75");
  assert.equal(h.document.documentElement.dataset.theme,"dark");
  assert.equal(h.requests.some(p=>p.includes("provider-check")),false);
});

test("reference page history returns to the original page and keeps PDF identity",async()=>{
  const h=workspace();h.window.location.pathname="/courses/course/lessons/lesson";
  h.responses["/api/sources/source"]={title:"Physics",kind:"pdf",pages:{1:"First",2:"Second"}};
  for(const page of [1,2])h.responses[`/api/sources/source/evidence?page=${page}&quote=`]={source_id:"source",title:"Physics",kind:"pdf",page,text:`Page ${page}`,pdf_available:true};
  await boot(h);
  await vm.runInContext('showSource({source_id:"source",page:1,quote:""})',h.context);
  h.fields.get("reference-next").emit("click");await settle();
  assert.match(h.fields.get("reference-status").textContent,/original page 2/);
  h.fields.get("reference-back").emit("click");await settle();
  assert.match(h.fields.get("reference-status").textContent,/original page 1/);
  assert.ok(descendants(h.fields.get("source-content")).some(n=>n.tag==="iframe"&&n.src.endsWith("/pdf#page=1")));
  assert.equal(JSON.parse(h.storage.get("coeus.references.course")).length,2);
});

test("notebook preview renders emphasis and return links without executable markup",()=>{
  const h=workspace();
  const rendered=vm.runInContext('window.CoeusRender.render("**Reasoning** [Return](/courses/course/lessons/lesson#passage-0) [Unsafe](javascript:alert) <img src=x onerror=alert()>")',h.context);
  const all=descendants(rendered);
  assert.ok(all.some(n=>n.tag==="strong"&&n.textContent==="Reasoning"));
  assert.equal(all.filter(n=>n.tag==="a").length,1);
  assert.equal(all.some(n=>n.tag==="img"||n.tag==="script"),false);
});

test("voluntary hints save the teacher draft and request only the next explicit rung", async()=>{
  const h=workspace();await boot(h);
  vm.runInContext('state.course={id:"course",plan:{title:"Mechanics"}};state.concept="lesson";',h.context);
  h.fields.get("message").value="An unfinished follow-up, kept while asking for help.";
  const path="/api/concepts/lesson/messages/1/assistance";
  h.responses[path]={revision:1,level:0,pending:"help",events:[{id:"help",state:"preparing",job_id:"hint-job"}]};
  h.responses["/api/concepts/lesson/conversation"].messages=[{id:1,role:"user",status:"answered",content:"I tried balancing the forces.",assistance:h.responses[path]}];
  h.window.CoeusConversation.render([{id:1,role:"user",status:"answered",content:"I tried balancing the forces.",assistance:{revision:0,level:0,events:[]}}],null);
  const controls=descendants(h.fields.get("conversation"));
  assert.equal(h.requests.includes(path),false);
  controls.find(n=>n.tag==="button"&&n.textContent==="Give me a hint").emit("click");await settle();
  assert.equal(h.requestBodies.get(path).level,1);
  assert.equal(h.requestBodies.get(path).revision,0);
  assert.equal(h.requestBodies.get("/api/concepts/lesson/draft").text,h.fields.get("message").value);
  assert.equal(h.fields.get("message").value,"An unfinished follow-up, kept while asking for help.");
});

test("returning from help makes an older saved attempt reachable",async()=>{
  const h=workspace();await boot(h);
  vm.runInContext('state.course={id:"course"};state.concept="lesson";',h.context);
  const rows=Array.from({length:60},(_,index)=>({id:index+1,role:"user",status:"answered",content:`Saved attempt ${index+1}`}));
  h.window.CoeusConversation.render(rows,null);
  assert.equal(descendants(h.fields.get("conversation")).some(n=>n.id==="message-1"),false);
  h.window.CoeusConversation.showMessage(1);
  assert.equal(descendants(h.fields.get("conversation")).some(n=>n.id==="message-1"),true);
  assert.equal(vm.runInContext('state.focusAfter',h.context),"message-1");
});

test("opening practice reads saved state without generating and is blocked during tests",async()=>{
  const h=workspace();await boot(h);
  vm.runInContext('state.course={id:"course"};state.concept="lesson";',h.context);
  const path="/api/concepts/lesson/practice?offset=0";
  h.responses[path]={sessions:[],next_offset:null};
  await h.window.CoeusPractice.open();
  assert.equal(h.fields.get("practice-panel").hidden,false);
  assert.match(h.fields.get("practice-status").textContent,/does not generate/);
  assert.equal(h.requests.filter(request=>request.includes("/practice")).length,1);
  h.ui.setExamMode(true);
  assert.equal(h.fields.get("practice-panel").hidden,true);
  assert.equal(h.fields.get("practice-panel").inert,true);
  await h.window.CoeusPractice.open();
  assert.equal(h.requests.filter(request=>request.includes("/practice")).length,1);
});

test("practice working flushes to its own draft without submitting or grading",async()=>{
  const h=workspace();await boot(h);
  vm.runInContext('state.course={id:"course"};state.concept="lesson";',h.context);
  const saved={id:"practice",concept_id:"lesson",kind:"proof",state:"active",revision:1,authority:"Advisory only",draft:{reasoning:"First argument",code:"",language:"python",drawing:null,description:""},problem:{text:"Explain a force diagram.",citations:[]},submissions:[]};
  h.responses["/api/concepts/lesson/practice?offset=0"]={sessions:[{id:"practice",kind:"proof",state:"active",created_at:"2026-12-13"}],next_offset:null};
  h.responses["/api/practice/practice"]=saved;
  h.responses["/api/practice/practice/draft"]=options=>({status:200,ok:true,json:async()=>({...saved,revision:2,draft:JSON.parse(options.body).work})});
  await h.window.CoeusPractice.open();
  h.fields.get("practice-reasoning").value="A revised argument with a counterexample.";
  h.fields.get("practice-reasoning").emit("input");
  await h.window.CoeusPractice.flush();
  assert.equal(h.requestBodies.get("/api/practice/practice/draft").work.reasoning,"A revised argument with a counterexample.");
  assert.equal(h.requestBodies.get("/api/practice/practice/draft").revision,1);
  assert.equal(h.requests.some(request=>request.endsWith("/submissions")),false);
  assert.match(h.fields.get("practice-save-status").textContent,/saved/);
});

test("a drawing stroke waits for the raster restored by Undo",async()=>{
  const h=workspace();await boot(h);
  vm.runInContext('state.course={id:"course"};state.concept="lesson";',h.context);
  const saved={id:"drawing",concept_id:"lesson",kind:"drawing",state:"active",revision:1,authority:"Advisory only",draft:{reasoning:"",code:"",language:"python",drawing:null,description:"Force arrows"},problem:{text:"Describe opposing forces.",citations:[]},submissions:[]};
  h.responses["/api/concepts/lesson/practice?offset=0"]={sessions:[{id:"drawing",kind:"drawing",state:"active",created_at:"2026-12-13"}],next_offset:null};
  h.responses["/api/practice/drawing"]=saved;
  h.responses["/api/practice/drawing/draft"]=options=>({status:200,ok:true,json:async()=>({...saved,revision:2,draft:JSON.parse(options.body).work})});
  const canvas=h.fields.get("practice-canvas"),snapshots=new Map(),images=[];
  let pixels=[],stroke=0,serial=0;
  canvas.getContext=()=>({fillRect(){pixels=[];},beginPath(){},moveTo(){},lineTo(){},stroke(){pixels.push(++stroke);},drawImage(image){pixels=[...snapshots.get(image.src.split(",")[1])];}});
  canvas.toDataURL=()=>{const id=`snapshot-${++serial}`;snapshots.set(id,[...pixels]);return `data:image/png;base64,${id}`;};
  h.context.Image=class {width=640;height=400;set src(value){this.value=value;images.push(this);}get src(){return this.value;}};
  await h.window.CoeusPractice.open();
  h.fields.get("practice-add-line").emit("click");await settle();
  h.fields.get("practice-add-line").emit("click");await settle();
  assert.deepEqual(pixels,[1,2]);
  h.fields.get("practice-drawing-undo").emit("click");
  h.fields.get("practice-add-line").emit("click");await settle();
  assert.deepEqual(pixels,[],"the restored raster has not finished decoding yet");
  images.at(-1).onload();await settle();
  assert.deepEqual(pixels,[1,3],"the restored line and the new line must both survive");
  await h.window.CoeusPractice.flush();
});

test("task model settings load without inference and explicit saves omit inherited keys",async()=>{
  const h=workspace();await boot(h);
  h.responses["/api/model-roles"]={notice:"Saved jobs retain their routes",roles:[{role:"tutoring",title:"Teaching",inherit:true,revision:0,connection:null,effective:{provider:"deepseek",model:"deepseek-flash",base_url:""}}]};
  assert.equal(h.requests.includes("/api/model-roles"),false);
  await h.window.CoeusModelRoles.load();
  const all=descendants(h.fields.get("model-roles-list")),form=all.find(node=>node.tag==="form");
  const checkbox=all.find(node=>node.type==="checkbox"),password=all.find(node=>node.type==="password");
  assert.equal(checkbox.checked,true);assert.equal(password.disabled,true);
  password.value="must-not-be-saved-for-inheritance";
  h.responses["/api/model-roles/tutoring"]={inherit:true,connection:null,revision:1};
  form.emit("submit");await settle();
  assert.equal(h.requestBodies.get("/api/model-roles/tutoring").api_key,"");
  assert.equal(h.requests.some(path=>path.endsWith("/check")),false);
});

test("context inspection renders private metadata and closes when a scored test starts",async()=>{
  const h=workspace();await boot(h);
  h.responses["/api/jobs/job/context"]=[{role:"checking",provider:"openai",model:"judge",stage:"FreshTestAudit",created_at:"2026-12-13",cached:false,private:true,source_count:1,role_revision:2,route_revision:1,inherited:false,estimated_input_tokens:100,estimated_output_reserve:12000,estimation:"Estimate only",scope:"Private generation metadata only"}];
  await h.window.CoeusModelRoles.inspect("/api/jobs/job/context");
  assert.equal(h.fields.get("context-dialog").open,true);
  assert.equal(descendants(h.fields.get("context-content")).some(node=>node.tag==="button"),false);
  assert.ok(descendants(h.fields.get("context-content")).some(node=>node.textContent.includes("Private generation metadata only")));
  h.ui.setExamMode(true);
  assert.equal(h.fields.get("context-dialog").open,false);
  assert.equal(h.fields.get("context-content").children.length,0);
});

test("explicit model rerouting saves the selected connection and uses the revision action",async()=>{
  const h=workspace();await boot(h);
  h.responses["/api/jobs"]=[{id:"route-task",kind:"tutor",owner_id:"lesson",status:"failed",error:"Route unavailable",updated_at:"2026-12-13T00:00:00Z"}];
  h.responses["/api/jobs/route-task/resume?use_current=true"]={id:"route-task",status:"queued"};
  await h.window.CoeusRecovery.loadJobs();
  const button=descendants(h.fields.get("jobs-list")).find(node=>node.tag==="button"&&node.textContent==="Resume with current model settings");
  button.emit("click");await settle();
  assert.ok(h.requests.includes("/api/jobs/route-task/resume?use_current=true"));
  assert.equal(h.fields.get("status").textContent,"");
});
