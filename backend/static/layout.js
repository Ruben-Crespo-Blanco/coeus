"use strict";

// Device-local presentation preferences only. No learning or provider state lives here.
window.CoeusLayout = (() => {
  const $ = id => document.getElementById(id);
  const names = ["content", "chat", "reference", "notebook"];
  const ids = {
    content: "content-window",
    chat: "chat-window",
    reference: "reference-window",
    notebook: "course-notebook-window"
  };
  const labels = {
    content: "Course material",
    chat: "Your teacher",
    reference: "Source reference",
    notebook: "Course notebook"
  };
  const read = key => {
    try {
      return JSON.parse(localStorage.getItem(key) || "null");
    } catch {
      return null;
    }
  };
  let courseId, layout = normalize(null),
    personal, applying = false,
    focused = null,
    beforeFocus, focusOrigin, dragging;
  let rows = [],
    sizes = {},
    width = 0;
  const dividers = new Map(),
    controls = new Map();
  const minimum = 300,
    gap = 16;

  function normalize(value) {
    const order = Array.isArray(value?.order) ? [...new Set(value.order.filter(n => names.includes(n)))] :
      [];
    return {
      order: [...order, ...names.filter(n => !order.includes(n))],
      weights: Object.fromEntries(names.map(n => [n, Number.isFinite(value?.weights?.[n]) ? Math.min(10,
        Math.max(.1, value.weights[n])) : 1])),
      open: Object.fromEntries(names.map(n => [n, typeof value?.open?.[n] === "boolean" ? value.open[n] :
        n === "content" || n === "chat"
      ]))
    };
  }

  function snapshot() {
    return normalize({
      ...layout,
      open: Object.fromEntries(names.map(n => [n, $(ids[n]).open]))
    });
  }

  function writeRecord(current) {
    if (!courseId || window.CoeusWorkspace.isExamMode()) return;
    try {
      localStorage.setItem(`coeus.layout.${courseId}`, JSON.stringify({
        version: 1,
        current: normalize(current),
        personal
      }));
    } catch {
      /* Session layout still works. */ }
  }

  function persist() {
    if (!courseId || applying || focused || window.CoeusWorkspace.isExamMode()) return;
    layout = snapshot();
    writeRecord(layout);
  }

  function apply(value, save = true) {
    if (window.CoeusWorkspace.isExamMode()) return;
    applying = true;
    layout = normalize(value);
    // Reorder the actual DOM as well as the visual layout, preserving reading/tab order.
    const grid = $("study-grid");
    const actual = Array.from(grid.children).filter(node => Object.values(ids).includes(node.id));
    for (const [index, n] of layout.order.entries()) {
      const node = $(ids[n]);
      if (actual[index] === node) continue;
      if (grid.moveBefore && node.parentElement === grid) grid.moveBefore(node, actual[index] || null);
      else grid.insertBefore(node, actual[index] || null);
      const old = actual.indexOf(node);
      if (old >= 0) actual.splice(old, 1);
      actual.splice(index, 0, node);
    }
    for (const n of names) $(ids[n]).open = layout.open[n];
    window.CoeusWorkspace.refreshPanes();
    applying = false;
    if (save) persist();
  }

  function bindCourse(id) {
    if (courseId === id) return;
    restoreFocus();
    courseId = id;
    const stored = read(`coeus.layout.${id}`);
    personal = stored?.personal ? normalize(stored.personal) : null;
    apply(stored?.current || snapshot(), false);
    $("layout-personal").disabled = !personal;
  }

  function restoreFocus() {
    if (!focused) return;
    const previous = beforeFocus;
    focused = null;
    beforeFocus = null;
    document.body.dataset.focusPane = "";
    $("restore-workspace").hidden = true;
    apply(previous);
    focusOrigin?.focus();
    focusOrigin = null;
  }

  function focusPane(name) {
    if (!names.includes(name) || !$(ids[name]).open || window.CoeusWorkspace.isExamMode()) return;
    if (!focused) {
      beforeFocus = snapshot();
      focusOrigin = document.activeElement;
    }
    focused = name;
    document.body.dataset.focusPane = name;
    $("restore-workspace").hidden = false;
    window.CoeusWorkspace.refreshPanes();
    $("restore-workspace").focus();
  }

  function showPreset(name) {
    if (window.CoeusWorkspace.isExamMode()) return;
    restoreFocus();
    const presets = {
      reading: ["content"],
      discussion: ["content", "chat"],
      writing: ["content", "notebook"],
      sources: ["content", "reference"]
    };
    if (!presets[name]) return;
    apply({
      ...snapshot(),
      open: Object.fromEntries(names.map(n => [n, presets[name].includes(n)]))
    });
  }

  function move(name, target) {
    if (focused || window.CoeusWorkspace.isExamMode() || !names.includes(name) || !names.includes(target))
      return;
    const order = layout.order.filter(n => n !== name);
    order.splice(layout.order.indexOf(target), 0, name);
    apply({
      ...snapshot(),
      order
    });
  }

  function allocate(available, row) {
    if (row.length === 1) return {
      [row[0]]: available
    };
    const result = {},
      pending = new Set(row);
    let remaining = available;
    while (pending.size) {
      const total = [...pending].reduce((sum, n) => sum + layout.weights[n], 0);
      const small = [...pending].filter(n => remaining * layout.weights[n] / total < minimum);
      if (!small.length) {
        for (const n of pending) result[n] = remaining * layout.weights[n] / total;
        break;
      }
      for (const n of small) {
        result[n] = minimum;
        remaining -= minimum;
        pending.delete(n);
      }
    }
    return result;
  }

  function resize(left, right, delta, save = true) {
    if (focused || window.CoeusWorkspace.isExamMode()) return;
    const row = rows.find(r => r.includes(left) && r.includes(right));
    if (!row || row.indexOf(right) !== row.indexOf(left) + 1) return;
    const total = sizes[left] + sizes[right];
    const next = Math.max(minimum, Math.min(total - minimum, sizes[left] + delta));
    const changed = {
      ...sizes,
      [left]: next,
      [right]: total - next
    };
    const mean = row.reduce((sum, n) => sum + changed[n], 0) / row.length;
    for (const n of row) layout.weights[n] = changed[n] / mean;
    window.CoeusWorkspace.refreshPanes(false);
    if (save) persist();
  }

  function widen(name, delta) {
    const row = rows.find(r => r.includes(name));
    if (!row || row.length < 2) return;
    const i = row.indexOf(name);
    if (i < row.length - 1) resize(name, row[i + 1], delta);
    else resize(row[i - 1], name, -delta);
  }

  function divider(left, right) {
    const key = `${left}:${right}`;
    if (dividers.has(key)) return dividers.get(key);
    const node = document.createElement("div");
    node.className = "pane-divider";
    node.tabIndex = 0;
    node.setAttribute("role", "separator");
    node.setAttribute("aria-orientation", "vertical");
    node.setAttribute("aria-label", `Resize ${labels[left]} and ${labels[right]}`);
    node.title = "Drag to resize. Use Left/Right arrows, Home or End with keyboard focus.";
    node.setAttribute("aria-controls", `${ids[left]} ${ids[right]}`);
    let lastX;
    node.addEventListener("pointerdown", event => {
      if (window.CoeusWorkspace.isExamMode()) return;
      event.preventDefault();
      lastX = event.clientX;
      node.setPointerCapture?.(event.pointerId);
    });
    node.addEventListener("pointermove", event => {
      if (lastX === undefined) return;
      const delta = event.clientX - lastX;
      lastX = event.clientX;
      resize(left, right, delta, false);
    });
    for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) node.addEventListener(event,
      () => {
        lastX = undefined;
        persist();
      });
    node.addEventListener("keydown", event => {
      const changes = {
        ArrowLeft: -20,
        ArrowRight: 20,
        Home: -width,
        End: width
      };
      if (event.key in changes) {
        event.preventDefault();
        resize(left, right, changes[event.key]);
      }
    });
    $("study-grid").append(node);
    dividers.set(key, node);
    return node;
  }

  function render(visible) {
    const grid = $("study-grid");
    width = grid.getBoundingClientRect?.().width || 900;
    const ordered = layout.order.filter(n => visible.some(p => p.name === n));
    const columns = Math.max(1, Math.min(ordered.length, Math.floor((width + gap) / (minimum + gap))));
    rows = [];
    sizes = {};
    for (const node of dividers.values()) node.hidden = true;
    for (let i = 0; i < ordered.length; i += columns) rows.push(ordered.slice(i, i + columns));
    for (const row of rows) {
      Object.assign(sizes, allocate(width - gap * (row.length - 1), row));
      for (const n of row) {
        $(ids[n]).style.flexBasis = `${Math.max(0, sizes[n])}px`;
        $(ids[n]).style.order = layout.order.indexOf(n);
      }
      for (let i = 0; i < row.length - 1; i++) {
        const left = row[i],
          right = row[i + 1],
          node = divider(left, right);
        node.hidden = window.CoeusWorkspace.isExamMode();
        node.style.left =
        `${row.slice(0, i + 1).reduce((sum, n) => sum + sizes[n] + gap, 0) - gap + 2}px`;
        node.style.top = `${$(ids[left]).offsetTop || 0}px`;
        node.style.height =
          `${Math.max(60, Math.min($(ids[left]).offsetHeight || 300, $(ids[right]).offsetHeight || 300))}px`;
        node.setAttribute("aria-valuemin", String(Math.round(minimum / (sizes[left] + sizes[right]) *
          100)));
        node.setAttribute("aria-valuemax", String(Math.round((1 - minimum / (sizes[left] + sizes[
          right])) * 100)));
        node.setAttribute("aria-valuenow", String(Math.round(sizes[left] / (sizes[left] + sizes[right]) *
          100)));
      }
    }
    for (const [n, set] of controls) {
      const index = ordered.indexOf(n),
        row = rows.find(r => r.includes(n));
      set.earlier.disabled = !!focused || index <= 0;
      set.later.disabled = !!focused || index < 0 || index === ordered.length - 1;
      set.narrower.disabled = set.wider.disabled = !!focused || !row || row.length < 2;
    }
  }

  function appearanceBalance(balance) {
    const share = {
      reading: .35,
      balanced: .41,
      dialogue: .5
    } [balance];
    if (!share || !courseId || focused || window.CoeusWorkspace.isExamMode()) return;
    const total = layout.weights.content + layout.weights.chat;
    layout.weights.content = total * (1 - share);
    layout.weights.chat = total * share;
    window.CoeusWorkspace.refreshPanes(false);
    persist();
  }

  function moveStep(name, direction) {
    const shown = layout.order.filter(n => $(ids[n]).open);
    move(name, shown[shown.indexOf(name) + direction]);
  }

  function makeButton(text, callback) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = "quiet";
    node.textContent = text;
    node.addEventListener("click", callback);
    return node;
  }

  function init() {
    for (const n of names) {
      const target = $(`pane-actions-${n}`),
        menu = document.createElement("details"),
        summary = document.createElement("summary");
      summary.textContent = "Arrange pane";
      menu.append(summary);
      const earlier = makeButton("Move earlier", () => moveStep(n, -1));
      const later = makeButton("Move later", () => moveStep(n, 1));
      const narrower = makeButton("Narrower", () => widen(n, -60)),
        wider = makeButton("Wider", () => widen(n, 60));
      menu.append(earlier, later, narrower, wider);
      target.append(makeButton("Focus pane", () => focusPane(n)), menu);
      controls.set(n, {
        earlier,
        later,
        narrower,
        wider
      });
      const pane = $(ids[n]);
      const handle = pane.querySelector?.(":scope > summary");
      if (handle) {
        handle.draggable = true;
        handle.title = "Drag to reorder this pane, or use Arrange pane controls.";
      }
      pane.addEventListener("dragstart", event => {
        if (focused || window.CoeusWorkspace.isExamMode() || event.target.closest?.(
            "input,textarea,button,iframe,img") || event.target !== pane && !event.target.closest?.(
            ".workspace-window > summary")) {
          event.preventDefault();
          return;
        }
        dragging = n;
        event.dataTransfer?.setData("text/plain", n);
      });
      pane.addEventListener("dragover", event => {
        if (dragging) event.preventDefault();
      });
      pane.addEventListener("drop", event => {
        if (!dragging) return;
        event.preventDefault();
        move(dragging, n);
        dragging = null;
      });
      pane.addEventListener("dragend", () => {
        dragging = null;
      });
    }
    $("layout-preset").addEventListener("change", () => {
      showPreset($("layout-preset").value);
      $("layout-preset").value = "";
    });
    $("restore-workspace").addEventListener("click", restoreFocus);
    $("layout-reset").addEventListener("click", () => {
      restoreFocus();
      apply(null);
    });
    $("layout-save").addEventListener("click", () => {
      if (!courseId || window.CoeusWorkspace.isExamMode()) return;
      personal = focused ? normalize(beforeFocus) : snapshot();
      writeRecord(focused ? beforeFocus : snapshot());
      $("layout-personal").disabled = false;
      $("layout-status").textContent = "Personal layout saved for this course on this device.";
    });
    $("layout-personal").addEventListener("click", () => {
      if (!personal) return;
      restoreFocus();
      apply(personal);
    });
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => window.CoeusWorkspace
      .refreshPanes(false)).observe($("study-grid"));
    window.addEventListener("resize", () => window.CoeusWorkspace.refreshPanes(false));
    window.CoeusWorkspace.refreshPanes(false);
  }
  return {
    init,
    bindCourse,
    persist,
    render,
    focusPane,
    restoreFocus,
    showPreset,
    move,
    resize,
    normalize,
    appearanceBalance,
    get focused() {
      return focused;
    },
    get current() {
      return snapshot();
    }
  };
})();
