"use strict";
// Test the model-picker DOM contract with native-select value semantics.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

function picker() {
  const fields = {
    provider: {value: "deepseek"},
    "custom-model": {value: ""},
    "custom-model-label": {hidden: true},
    "model-help": {textContent: ""}
  };
  fields.model = {
    options: [], selected: "",
    get value() {return this.selected;},
    set value(value) {this.selected = this.options.some(option => option.value === value) ? value : "";},
    replaceChildren(...options) {this.options = options; this.selected = options[0]?.value || "";},
    append(option) {this.options.push(option); if (!this.selected) this.selected = option.value;}
  };
  const state = {modelSuggestions: {deepseek: ["deepseek-flash", "deepseek-v4-pro"]}};
  const source = fs.readFileSync("backend/static/app.js", "utf8");
  const start = source.indexOf("function updateModelOptions(");
  const end = source.indexOf('\n$("model").addEventListener', start);
  assert.ok(start >= 0 && end > start);
  const context = vm.createContext({$: id => fields[id], state, element: (tag, text) => ({value: text, textContent: text})});
  vm.runInContext(source.slice(start, end), context);
  return {fields, state, update: reset => context.updateModelOptions(reset)};
}

test("the second DeepSeek option stays selected", () => {
  const {fields, update} = picker();
  update();
  assert.equal(fields.model.value, "deepseek-flash");
  fields.model.value = "deepseek-v4-pro";
  update();
  assert.equal(fields.model.value, "deepseek-v4-pro");
  assert.equal(fields["custom-model-label"].hidden, true);
});

test("custom model IDs survive model-list refresh", () => {
  const {fields, state, update} = picker();
  update();
  fields.model.value = "__custom__";
  fields["custom-model"].value = "my-new-model";
  update();
  assert.equal(fields["custom-model"].value, "my-new-model");
  assert.equal(fields["custom-model-label"].hidden, false);
  state.modelSuggestions.deepseek.push("my-new-model");
  update();
  assert.equal(fields.model.value, "my-new-model");
});

test("switching provider resets to its own model selection", () => {
  const {fields, state, update} = picker();
  update();
  fields.model.value = "deepseek-v4-pro";
  fields.provider.value = "compatible";
  state.modelSuggestions.compatible = ["local-model"];
  update(true);
  assert.equal(fields.model.value, "local-model");
  assert.equal(fields["custom-model"].value, "");
});
