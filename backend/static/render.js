"use strict";

// Small, app-owned renderers. No HTML parsing, eval, or model-supplied scripts.
window.CoeusRender = (() => {
  const node = (tag, text) => {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const mathNode = (tag, ...children) => {
    const n = document.createElementNS("http://www.w3.org/1998/Math/MathML", tag);
    for (const child of children) n.append(typeof child === "string" ? document.createTextNode(child) :
      child);
    return n;
  };
  const symbols = {
    alpha: "α",
    beta: "β",
    gamma: "γ",
    delta: "δ",
    theta: "θ",
    lambda: "λ",
    mu: "μ",
    pi: "π",
    sigma: "σ",
    omega: "ω",
    Delta: "Δ",
    Sigma: "Σ",
    infty: "∞",
    times: "×",
    cdot: "·",
    le: "≤",
    ge: "≥",
    neq: "≠",
    to: "→",
    pm: "±",
    sum: "∑",
    int: "∫"
  };

  function math(tex, display = false) {
    let tokens = tex.match(/\\[a-zA-Z]+|[{}^_]|\d+(?:\.\d+)?|[^\s]/g) || [],
      i = 0;
    let depth = 0;
    for (const token of tokens) {
      if (token === "{") depth++;
      if (token === "}") depth--;
      if (depth > 40) return node("code", tex);
    }
    if (tokens.length > 600) return node("code", tex);

    function argument() {
      if (tokens[i] === "{") {
        i++;
        return row(true);
      }
      return atom();
    }

    function atom() {
      const t = tokens[i++];
      if (!t) return mathNode("mrow");
      if (t === "\\frac") return mathNode("mfrac", argument(), argument());
      if (t === "\\sqrt") return mathNode("msqrt", argument());
      if (t === "{") return row(true);
      if (t === "\\left" || t === "\\right") return atom();
      if (t === "\\text" || t === "\\mathrm") {
        let text = "";
        if (tokens[i] === "{") {
          i++;
          while (i < tokens.length && tokens[i] !== "}") text += tokens[i++] + " ";
          i++;
        }
        return mathNode("mtext", text.trim());
      }
      if (t.startsWith("\\")) return mathNode(symbols[t.slice(1)] ? "mo" : "mtext", symbols[t.slice(1)] ||
        t);
      return mathNode(/^\d/.test(t) ? "mn" : /^[a-zA-Z]$/.test(t) ? "mi" : "mo", t);
    }

    function row(braced = false) {
      const n = mathNode("mrow");
      while (i < tokens.length) {
        if (tokens[i] === "}" && braced) {
          i++;
          break;
        }
        let base = atom();
        while (tokens[i] === "^" || tokens[i] === "_") {
          const op = tokens[i++];
          base = mathNode(op === "^" ? "msup" : "msub", base, argument());
        }
        n.append(base);
      }
      return n;
    }
    const root = mathNode("math");
    root.setAttribute("display", display ? "block" : "inline");
    const clean = tex.replace(/\\(?:begin|end)\{(?:aligned|align\*?|matrix)\}/g, "");
    if (display && clean.includes("\\\\")) {
      const table = mathNode("mtable");
      for (const line of clean.split("\\\\")) {
        const tr = mathNode("mtr");
        for (const cell of line.split("&")) {
          tokens = cell.match(/\\[a-zA-Z]+|[{}^_]|\d+(?:\.\d+)?|[^\s]/g) || [];
          i = 0;
          tr.append(mathNode("mtd", row()));
        }
        table.append(tr);
      }
      root.append(table);
    } else root.append(row());
    root.setAttribute("aria-label", tex.replace(/\\frac\{([^{}]*)\}\{([^{}]*)\}/g, "($1) divided by ($2)")
      .replace(/\\sqrt\{([^{}]*)\}/g, "square root of $1").replace(/\^/g, " to the power ").replace(
        /_/g, " subscript "));
    return root;
  }

  function inline(parent, text) {
    const pattern = /(`[^`\n]+`|\\\([\s\S]*?\\\)|\$[^$\n]+\$|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\([^\s)]+\))/g;
    let index = 0;
    for (const match of text.matchAll(pattern)) {
      parent.append(document.createTextNode(text.slice(index, match.index)));
      const value = match[0];
      if (value.startsWith("`")) parent.append(node("code", value.slice(1,-1)));
      else if (value.startsWith("**")) parent.append(node("strong", value.slice(2,-2)));
      else if (value.startsWith("[")) {
        const parts = value.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
        if (/^(https?:\/\/|\/courses\/)/i.test(parts[2])) {
          const link = node("a", parts[1]); link.href = parts[2];
          if (/^https?:/i.test(parts[2])) {link.target="_blank";link.rel="noopener noreferrer";}
          parent.append(link);
        } else parent.append(document.createTextNode(value));
      } else parent.append(math(value.startsWith("\\(") ? value.slice(2,-2) : value.slice(1,-1)));
      index = match.index + value.length;
    }
    parent.append(document.createTextNode(text.slice(index)));
  }

  function render(text) {
    const box = node("div");
    box.className = "formatted-content";
    const lines = String(text).split("\n");
    for (let i = 0; i < lines.length;) {
      const line = lines[i];
      if (line.trim().startsWith("```")) {
        const language = line.trim().slice(3);
        const code = [];
        i++;
        while (i < lines.length && !lines[i].trim().startsWith("```")) code.push(lines[i++]);
        i++;
        const pre = node("pre");
        const c = node("code", code.join("\n"));
        pre.append(c);
        pre.setAttribute("aria-label", language ? `${language} code example, not executable` :
          "Code example, not executable");
        box.append(pre);
        continue;
      }
      if (/^\s*(\$\$|\\\[)/.test(line)) {
        let tex = line.trim().replace(/^(\$\$|\\\[)/, "");
        i++;
        while (!/(\$\$|\\\])\s*$/.test(tex) && i < lines.length) tex += "\n" + lines[i++];
        tex = tex.replace(/(\$\$|\\\])\s*$/, "");
        const figure = node("div");
        figure.className = "equation";
        figure.append(math(tex, true));
        const fallback = node("details");
        fallback.append(node("summary", "Equation as plain text"), node("pre", tex));
        figure.append(fallback);
        box.append(figure);
        continue;
      }
      if (i + 1 < lines.length && line.includes("|") && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1])) {
        const table = node("table"),
          head = node("thead"),
          body = node("tbody");
        const cells = s => s.trim().replace(/^\||\|$/g, "").split("|");
        const tr = node("tr");
        for (const value of cells(line)) {
          const th = node("th");
          th.setAttribute("scope", "col");
          inline(th, value.trim());
          tr.append(th);
        }
        head.append(tr);
        i += 2;
        while (i < lines.length && lines[i].includes("|")) {
          const row = node("tr");
          for (const value of cells(lines[i++])) {
            const td = node("td");
            inline(td, value.trim());
            row.append(td);
          }
          body.append(row);
        }
        table.append(head, body);
        const scroll = node("div");
        scroll.className = "table-scroll";
        scroll.append(table);
        box.append(scroll);
        continue;
      }
      if (/^\s*(?:[-*]|\d+\.)\s+/.test(line)) {
        const ordered = /^\s*\d+\./.test(line),
          list = node(ordered ? "ol" : "ul");
        while (i < lines.length && /^\s*(?:[-*]|\d+\.)\s+/.test(lines[i])) {
          const li = node("li");
          inline(li, lines[i++].replace(/^\s*(?:[-*]|\d+\.)\s+/, ""));
          list.append(li);
        }
        box.append(list);
        continue;
      }
      if (line.trim()) {
        const p = node(/^#{1,6}\s/.test(line) ? "h4" : "p");
        inline(p, line.replace(/^#{1,6}\s+/, ""));
        box.append(p);
      }
      i++;
    }
    return box;
  }
  return {
    render,
    math,
    inline
  };
})();
