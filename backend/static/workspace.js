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
  const paneDefinitions = [
    {name: "content", control: "toggle-content", id: "content-window"},
    {name: "chat", control: "toggle-chat", id: "chat-window"},
    {name: "reference", control: "toggle-reference", id: "reference-window"},
    {name: "notebook", control: "toggle-notebook", id: "course-notebook-window"}
  ];
  function updatePanes() {
    const visible = paneDefinitions.filter(pane => $(pane.id).open);
    $("study-grid").dataset.openPanes = String(visible.length);
    $("study-grid").dataset.paneSet = visible.map(pane => pane.name).join(" ");
    $("panes-empty").hidden = examMode || visible.length > 0;
    for (const pane of paneDefinitions) {
      $(pane.id).dataset.lastOpen = String(pane === visible[visible.length - 1]);
      $(pane.control).setAttribute("aria-expanded", String($(pane.id).open));
      $(pane.id).hidden = examMode || !$(pane.id).open;
      $(pane.control).disabled = examMode;
    }
    if (!examMode) write("coeus.panels", Object.fromEntries(paneDefinitions.map(pane => [pane.name, $(pane.id).open])));
  }
  const panels = read("coeus.panels");
  for (const pane of paneDefinitions) {
    if (typeof panels?.[pane.name] === "boolean") $(pane.id).open = panels[pane.name];
    $(pane.control).addEventListener("click", () => {
      if (examMode) return;
      $(pane.id).open = !$(pane.id).open;
      updatePanes();
    });
    $(pane.id).addEventListener("toggle", () => {
      const hadFocus = $(pane.id).contains?.(document.activeElement);
      updatePanes();
      if (hadFocus && !$(pane.id).open && !examMode) $(pane.control).focus();
    });
  }
  function openPane(name) {
    if (examMode) return;
    const pane = paneDefinitions.find(pane => pane.name === name);
    if (!pane) return;
    $(pane.id).open = true;
    updatePanes();
  }
  updatePanes();
  function setExamMode(active) {
    if (active === examMode) return;
    const blocked = ["library-sidebar", "course-panel", "study-tools", "study-grid", "source-panel", "history-panel", "generation-panel", "jobs-panel", "learning-dashboard", "review-panel", "notebook-panel", "reference-window", "course-notebook-window", "panes-empty", "empty"];
    if (active) {
      $("source-content").replaceChildren();
      $("lesson").querySelectorAll?.("iframe, img.source-page-image").forEach(frame=>frame.remove());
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
    updatePanes();
  }
  function focus(id) {
    const node = $(id);
    if (!node || node.hidden || node.inert || node.closest?.("[hidden], [inert]")) return;
    node.setAttribute("tabindex", "-1"); node.focus();
  }
  function scrollTo(id) {$(id).scrollIntoView({behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"});}
  window.CoeusWorkspace = {openPane, setExamMode, isExamMode: () => examMode, applyAppearance: apply, normalizeAppearance: normalize, focus, scrollTo};
})();
