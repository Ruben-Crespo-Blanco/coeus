"use strict";

// Layout and appearance are independent of provider credentials and learning state.
(() => {
  const defaults = {theme: "light", accent: "sage", size: "comfortable", font: "serif", balance: "balanced", portraits: true};
  const allowed = {theme: ["light", "dark", "system"], accent: ["sage", "indigo", "copper"], size: ["compact", "comfortable", "large"], font: ["serif", "sans"], balance: ["reading", "balanced", "dialogue"]};
  const $ = id => document.getElementById(id);
  const read = key => {try {return JSON.parse(localStorage.getItem(key) || "null");} catch {return null;}};
  const write = (key, value) => {try {localStorage.setItem(key, JSON.stringify(value));} catch { /* Session preferences still work when storage is disabled. */ }};
  function normalize(value = {}) {
    const prefs = {...defaults};
    for (const [key, values] of Object.entries(allowed)) if (values.includes(value?.[key])) prefs[key] = value[key];
    if (typeof value?.portraits === "boolean") prefs.portraits = value.portraits;
    return prefs;
  }
  let preferences = normalize(read("coeus.appearance"));
  const deviceTheme = window.matchMedia("(prefers-color-scheme: dark)");
  function apply(value, persist = true) {
    preferences = normalize(value);
    const root = document.documentElement;
    root.dataset.theme = preferences.theme === "system" ? deviceTheme.matches ? "dark" : "light" : preferences.theme;
    root.dataset.accent = preferences.accent;
    root.style.setProperty("--reading-size", {compact: "15px", comfortable: "17px", large: "20px"}[preferences.size]);
    root.style.setProperty("--reading-font", preferences.font === "serif" ? "Georgia, 'Times New Roman', serif" : "system-ui, sans-serif");
    root.style.setProperty("--chat-width", {reading: "35%", balanced: "41%", dialogue: "50%"}[preferences.balance]);
    $("mentor-art").hidden = !preferences.portraits;
    for (const key of Object.keys(allowed)) $("appearance-" + key).value = preferences[key];
    $("appearance-portraits").checked = preferences.portraits;
    if (persist) write("coeus.appearance", preferences);
    return {...preferences};
  }
  deviceTheme.addEventListener("change", () => {if (preferences.theme === "system") apply(preferences, false);});
  for (const key of [...Object.keys(allowed), "portraits"]) $("appearance-" + key).addEventListener("change", event => {
    apply({...preferences, [key]: key === "portraits" ? event.target.checked : event.target.value});
  });
  $("reset-appearance").addEventListener("click", () => apply(defaults));
  apply(preferences, false);

  let examMode = false;
  let visibility = new Map();
  const dialog = $("settings-dialog");
  $("open-settings").addEventListener("click", () => {if (!examMode) {dialog.showModal(); $("provider").focus();}});
  $("close-settings").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {if (!examMode) $("open-settings").focus();});
  $("library-tools-dialog").addEventListener("close", () => {if (!examMode) $("open-library-tools").focus();});
  $("welcome-create").addEventListener("click", () => {
    $("new-course").open = true;
    scrollTo("new-course");
    $("pdf").focus();
  });
  function updatePanes() {
    for (const [control, pane] of [["toggle-content", "content-window"], ["toggle-chat", "chat-window"]]) $(control).setAttribute("aria-expanded", String($(pane).open));
    if (!examMode) write("coeus.panels", {content: $("content-window").open, chat: $("chat-window").open});
  }
  const panels = read("coeus.panels");
  if (typeof panels?.content === "boolean") $("content-window").open = panels.content;
  if (typeof panels?.chat === "boolean") $("chat-window").open = panels.chat;
  for (const [control, pane] of [["toggle-content", "content-window"], ["toggle-chat", "chat-window"]]) {
    $(control).addEventListener("click", () => {if (!examMode) $(pane).open = !$(pane).open; updatePanes();});
    $(pane).addEventListener("toggle", updatePanes);
  }
  updatePanes();
  function setExamMode(active) {
    if (active === examMode) return;
    const blocked = ["library-sidebar", "course-panel", "study-tools", "study-grid", "source-panel", "history-panel", "generation-panel", "jobs-panel", "learning-dashboard", "empty"];
    if (active) {
      visibility = new Map(blocked.map(id => [id, $(id).hidden]));
      dialog.close();
      $("library-tools-dialog").close();
      $("report-dialog").close();
      for (const id of blocked) {$(id).hidden = true; $(id).inert = true;}
    } else {
      for (const [id, hidden] of visibility) {$(id).hidden = hidden; $(id).inert = false;}
    }
    examMode = active;
    document.body.dataset.exam = active ? "active" : "idle";
    $("open-settings").disabled = active;
  }
  function focus(id) {
    const node = $(id);
    if (!node || node.hidden || node.inert || node.closest?.("[hidden], [inert]")) return;
    node.setAttribute("tabindex", "-1"); node.focus();
  }
  function scrollTo(id) {$(id).scrollIntoView({behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"});}
  window.CoeusWorkspace = {setExamMode, isExamMode: () => examMode, applyAppearance: apply, normalizeAppearance: normalize, focus, scrollTo};
})();
