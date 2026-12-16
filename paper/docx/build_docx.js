/*
 * Build the Word versions of the manuscript from the LaTeX sources.
 *
 *   cd paper/docx && npm install && npm run build
 *
 * main.tex       -> manuscript.docx   (IEEE journal layout: US Letter, two columns)
 * supplement.tex -> supplement.docx   (one column)
 *
 * Both read the same sections, generated tables, figures and references.bib as the LaTeX build, so the
 * content is identical. The script converts the small LaTeX subset the manuscript uses and numbers
 * sections, figures, tables, equations and citations the way IEEEtran does. Starred floats (figure*,
 * table*) become full-width blocks. Anything it cannot convert is reported and fails the build.
 */
"use strict";
const fs = require("fs");
const path = require("path");
const D = require("docx");

const PAPER = path.resolve(__dirname, "..");
const REPO = path.resolve(PAPER, "..");
const ROOT = process.argv[2] || "main.tex";
const SUPP = ROOT.startsWith("supplement");
const OUT = path.join(PAPER, SUPP ? "supplement.docx" : "manuscript.docx");
const GRAPHICS = [path.join(PAPER, "figures"), path.join(REPO, "reports", "figures"), path.join(REPO, "docs", "images")];

// Page: US Letter. The manuscript has two columns, the supplement one.
const PAGE_W = 12240, PAGE_H = 15840, MARGIN = SUPP ? 1440 : 900, GAP = 240; // DXA
const PAGE_CONTENT_W = PAGE_W - 2 * MARGIN;
const COLUMN_W = SUPP ? PAGE_CONTENT_W : (PAGE_CONTENT_W - GAP) / 2;
let CONTENT_W = COLUMN_W; // width available to the block being rendered; full page inside starred floats
const contentPx = () => (CONTENT_W / 1440) * 96;
const FONT = "Times New Roman", MONO = "Courier New";
const BODY = 20, SMALL = 16, CAPTION = 16; // half-points

const warnings = new Set();
const warn = (msg) => warnings.add(msg);

// ------------------------------------------------------------------------------------------------
// Low-level LaTeX reading helpers
// ------------------------------------------------------------------------------------------------
const stripComments = (t) => t.replace(/(^|[^\\])%.*$/gm, "$1");

/** Read a balanced group starting at src[i] (which must be `open`); returns [content, nextIndex]. */
function readGroup(src, i, open = "{", close = "}") {
  if (src[i] !== open) return [null, i];
  let depth = 0;
  for (let j = i; j < src.length; j++) {
    if (src[j] === "\\") { j++; continue; }
    if (src[j] === open) depth++;
    else if (src[j] === close && --depth === 0) return [src.slice(i + 1, j), j + 1];
  }
  throw new Error(`unbalanced ${open}${close} near: ${src.slice(i, i + 60)}`);
}
const skipSpace = (src, i) => { while (i < src.length && /\s/.test(src[i])) i++; return i; };

/** Replace top-level \begin{X}...\end{X} with \u0000n\u0000 placeholders; envs receive {name, body}. */
function extractEnvs(text, envs) {
  let out = "", i = 0;
  const re = /\\begin\{([^}]+)\}/g;
  while (true) {
    re.lastIndex = i;
    const m = re.exec(text);
    if (!m) break;
    const name = m[1];
    let depth = 0, j = m.index, end = -1;
    const tok = new RegExp(`\\\\(begin|end)\\{${name.replace(/\*/g, "\\*")}\\}`, "g");
    tok.lastIndex = j;
    let t;
    while ((t = tok.exec(text))) {
      depth += t[1] === "begin" ? 1 : -1;
      if (depth === 0) { end = t.index; break; }
    }
    if (end < 0) throw new Error(`unclosed environment ${name}`);
    out += text.slice(i, m.index) + `\u0000${envs.length}\u0000`;
    envs.push({ name, body: text.slice(m.index + m[0].length, end) });
    i = end + `\\end{${name}}`.length;
  }
  return out + text.slice(i);
}

/** Leading optional [..] and mandatory {..} arguments of an environment body. */
function envArgs(body, nOpt = 1, nReq = 0) {
  let i = skipSpace(body, 0), opts = [], reqs = [];
  for (let k = 0; k < nOpt; k++) {
    if (body[i] === "[") { const [o, n] = readGroup(body, i, "[", "]"); opts.push(o); i = n; }
  }
  for (let k = 0; k < nReq; k++) {
    i = skipSpace(body, i);
    const [r, n] = readGroup(body, i); reqs.push(r); i = n;
  }
  return { opts, reqs, rest: body.slice(i) };
}

// ------------------------------------------------------------------------------------------------
// Bibliography
// ------------------------------------------------------------------------------------------------
function cleanBib(s) {
  return s
    .replace(/\\(['"`^~])\{?([A-Za-z])\}?/g, (_, acc, ch) =>
      (ch + { "'": "́", '"': "̈", "`": "̀", "^": "̂", "~": "̃" }[acc]).normalize("NFC"))
    .replace(/\\(texttt|emph|textit)\{([^}]*)\}/g, "$2")
    .replace(/\\url\{([^}]*)\}/g, "$1")
    .replace(/\\&/g, "&").replace(/``/g, "“").replace(/''/g, "”").replace(/--/g, "–")
    .replace(/[{}]/g, "").replace(/\s+/g, " ").trim();
}

function parseBib(text) {
  const entries = {};
  const re = /@(\w+)\s*\{\s*([^,\s]+)\s*,/g;
  let m;
  while ((m = re.exec(text))) {
    const start = text.indexOf("{", m.index);
    const [body] = readGroup(text, start);
    const fields = {};
    const fre = /(\w+)\s*=\s*\{/g;
    let f;
    const inner = body.slice(body.indexOf(",") + 1);
    while ((f = fre.exec(inner))) {
      const [val, next] = readGroup(inner, f.index + f[0].length - 1);
      fields[f[1].toLowerCase()] = val;
      fre.lastIndex = next;
    }
    entries[m[2]] = { type: m[1].toLowerCase(), fields };
  }
  return entries;
}

function authorList(raw) {
  return raw.split(/\s+and\s+/).map((a) => {
    a = a.trim();
    if (/^\{\{.*\}\}$/.test(a) || (!a.includes(",") && a.startsWith("{"))) return { last: cleanBib(a), corp: true };
    const [last, first = ""] = a.split(",").map((x) => x.trim());
    const initials = cleanBib(first).split(/[\s-]+/).filter(Boolean).map((n) => n[0] + ".").join(" ");
    return { last: cleanBib(last), initials };
  });
}

function citeName(entry) {
  const a = authorList(entry.fields.author || entry.fields.editor || "Anonymous");
  if (a.length === 1) return a[0].last;
  if (a.length === 2) return `${a[0].last} and ${a[1].last}`;
  return `${a[0].last} et al.`;
}

function formatReference(entry) {
  const f = entry.fields;
  const people = authorList(f.author || "Anonymous").map((a) => (a.corp ? a.last : `${a.initials} ${a.last}`));
  const who = people.length > 6 ? `${people[0]} et al.`
    : people.length > 2 ? `${people.slice(0, -1).join(", ")}, and ${people[people.length - 1]}` : people.join(" and ");
  const title = cleanBib(f.title || "");
  const runs = [{ text: `${who}, ` }];
  const tail = [];
  if (entry.type === "book") {
    runs.push({ text: title, i: true });
    tail.push(`${f.address ? `. ${cleanBib(f.address)}: ` : ". "}${cleanBib(f.publisher)}`);
  } else {
    runs.push({ text: `“${title}${/[?!.]$/.test(title) ? "" : ","}” ` });
    if (f.booktitle) runs.push({ text: "in " });
    const venue = f.journal || f.booktitle;
    if (venue) runs.push({ text: cleanBib(venue), i: true });
    if (f.howpublished) tail.push(cleanBib(f.howpublished));
    if (f.volume) tail.push(`${venue ? ", " : ""}vol. ${cleanBib(f.volume)}`);
    if (f.number) tail.push(`, no. ${cleanBib(f.number)}`);
    if (f.pages) tail.push(`, ${/\D/.test(cleanBib(f.pages).replace(/^e/, "")) ? "pp." : "p."} ${cleanBib(f.pages)}`);
  }
  if (f.year) tail.push(`${f.journal || f.booktitle || f.howpublished || entry.type === "book" ? ", " : ""}${f.year}`);
  if (f.note) tail.push(`, ${cleanBib(f.note)}`);
  runs.push({ text: tail.join("") + "." });
  return runs;
}

// ------------------------------------------------------------------------------------------------
// State shared by the two passes (pass 1 numbers labels, pass 2 renders)
// ------------------------------------------------------------------------------------------------
const bib = parseBib(fs.readFileSync(path.join(PAPER, "references.bib"), "utf8"));
const labels = {}; // label -> {type, num}
const citeOrder = []; // keys in order of first citation
let ctx; // counters

const NAMES = { section: ["Section", "Sections"], appendix: ["Appendix", "Appendices"], figure: ["Fig.", "Figs."],
  table: ["Table", "Tables"], equation: ["", ""] };
const roman = (n) => [[10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]]
  .reduce((o, [v, t]) => { while (n >= v) { o += t; n -= v; } return o; }, "");
const tableNumber = (n) => (SUPP ? `S-${roman(n)}` : roman(n));
const figureNumber = (n) => (SUPP ? `S${n}` : String(n));

function citeNumber(key) {
  if (!bib[key]) { warn(`unknown citation key ${key}`); return "?"; }
  if (!citeOrder.includes(key)) citeOrder.push(key);
  return citeOrder.indexOf(key) + 1;
}

function citeBrackets(keys) {
  const nums = keys.map(citeNumber).filter((n) => n !== "?").sort((a, b) => a - b);
  const parts = [];
  for (let k = 0; k < nums.length; k++) {
    let j = k;
    while (j + 1 < nums.length && nums[j + 1] === nums[j] + 1) j++;
    parts.push(j - k >= 2 ? `[${nums[k]}]–[${nums[j]}]` : nums.slice(k, j + 1).map((n) => `[${n}]`).join(", "));
    k = j;
  }
  return parts.join(", ");
}

function crefText(keys) {
  const items = keys.map((k) => {
    const l = labels[k];
    if (!l) { warn(`undefined reference ${k}`); return { type: "section", num: "??" }; }
    return l;
  });
  const groups = [];
  for (const it of items) {
    const g = groups.find((x) => x.type === it.type);
    g ? g.nums.push(it.num) : groups.push({ type: it.type, nums: [it.num] });
  }
  const join = (xs) => (xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1]);
  return join(groups.map((g) => {
    const [one, many] = NAMES[g.type];
    const nums = g.type === "equation" ? g.nums.map((n) => `(${n})`) : g.nums;
    return `${g.nums.length > 1 ? many : one} ${join(nums)}`;
  }));
}

// ------------------------------------------------------------------------------------------------
// Inline conversion: LaTeX -> runs [{text, b, i, mono, sup, sub, link}]
// ------------------------------------------------------------------------------------------------
const TEXT_SYMBOLS = { "%": "%", "&": "&", _: "_", "#": "#", $: "$", "{": "{", "}": "}", ",": " ", " ": " ",
  "\\": " ", ";": " ", "!": "", "-": "" };
const fixText = (s) => s.replace(/---/g, "—").replace(/--/g, "–").replace(/``/g, "“")
  .replace(/''/g, "”").replace(/\s+/g, " ");

function inline(src, st = {}) {
  const out = [];
  let buf = "", i = 0;
  const flush = () => { if (buf) out.push({ ...st, text: fixText(buf) }); buf = ""; };
  const arg = () => { i = skipSpace(src, i); const [a, n] = readGroup(src, i); i = n; return a ?? ""; };
  const optArgs = () => { while (src[i] === "[") { const [, n] = readGroup(src, i, "[", "]"); i = n; } };
  while (i < src.length) {
    const c = src[i];
    if (c === "\\") {
      const m = /^\\([A-Za-z]+)\*?/.exec(src.slice(i));
      const acc = /^\\(['"`^~])\{?([A-Za-z])\}?/.exec(src.slice(i));
      if (acc) { buf += cleanBib(acc[0]); i += acc[0].length; continue; }
      if (!m) { buf += TEXT_SYMBOLS[src[i + 1]] ?? src[i + 1]; i += 2; continue; }
      const name = m[1];
      i += m[0].length;
      switch (name) {
        case "textbf": flush(); out.push(...inline(arg(), { ...st, b: true })); break;
        case "emph": case "textit": flush(); out.push(...inline(arg(), { ...st, i: !st.i })); break;
        case "texttt": case "feat": flush(); out.push(...inline(arg(), { ...st, mono: true })); break;
        case "url": { flush(); const u = arg(); out.push({ ...st, text: u, link: u }); break; }
        case "RQ": flush(); out.push({ ...st, b: true, text: "RQ" + arg() }); break;
        case "prauc": buf += "PR-AUC"; break;
        case "hgb": buf += "histogram gradient boosting"; break;
        case "cite": case "citep": optArgs(); buf += citeBrackets(arg().split(",").map((k) => k.trim())); break;
        case "citet": optArgs();
          buf += arg().split(",").map((k) => k.trim())
            .map((k) => `${bib[k] ? citeName(bib[k]) : k} ${citeBrackets([k])}`).join(", ");
          break;
        case "cref": case "Cref": case "autoref": buf += crefText(arg().split(",").map((k) => k.trim())); break;
        case "ref": { const k = arg(); buf += labels[k] ? labels[k].num : (warn(`undefined reference ${k}`), "??"); break; }
        case "eqref": { const k = arg(); buf += labels[k] ? `(${labels[k].num})` : "(??)"; break; }
        case "label": arg(); break;
        case "S": buf += "§"; break;
        case "IEEEPARstart": buf += arg() + arg(); break;
        case "bstctlcite": arg(); break;
        case "ldots": case "dots": buf += "…"; break;
        case "checkmark": buf += "✓"; break;
        case "textasciitilde": buf += "~"; if (src.startsWith("{}", i)) i += 2; break;
        case "textbackslash": buf += "\\"; if (src.startsWith("{}", i)) i += 2; break;
        case "quad": case "qquad": buf += " "; break;
        case "noindent": case "centering": case "small": case "footnotesize": case "normalsize": case "hfill":
        case "par": case "raggedright": break;
        default:
          warn(`unknown inline command \\${name}`);
          if (src[i] === "{") { flush(); out.push(...inline(arg(), st)); }
      }
    } else if (c === "$") {
      let j = i + 1;
      while (j < src.length && !(src[j] === "$" && src[j - 1] !== "\\")) j++;
      flush();
      out.push(...math(src.slice(i + 1, j), st));
      i = j + 1;
    } else if (c === "{") {
      const [inner, n] = readGroup(src, i);
      flush(); out.push(...inline(inner, st)); i = n;
    } else if (c === "}") {
      i++;
    } else if (c === "~") {
      buf += " "; i++;
    } else {
      buf += c; i++;
    }
  }
  flush();
  return out;
}

// ------------------------------------------------------------------------------------------------
// Maths -> runs (Unicode, italic Latin letters, sub/superscripts)
// ------------------------------------------------------------------------------------------------
const MATH_SYMBOLS = { sigma: "σ", delta: "δ", phi: "φ", Delta: "Δ", rho: "ρ", ell: "ℓ", sum: "∑",
  times: "×", pm: "±", le: "≤", leq: "≤", ge: "≥", geq: "≥", to: "→", in: "∈",
  dots: "…", ldots: "…", cdots: "⋯", star: "⋆", approx: "≈", neq: "≠", cdot: "·",
  infty: "∞", alpha: "α", beta: "β", lambda: "λ", mu: "μ", mid: "|", quad: " ",
  qquad: "  ", log: "log", exp: "exp" };
const MATH_DROP = new Set(["bigl", "bigr", "Bigl", "Bigr", "left", "right", "big", "Big", "displaystyle"]);

function math(src, st = {}, flags = {}) {
  const chars = []; // {ch, i(talic), sup, sub}
  const emit = (text, f = {}) => {
    for (const ch of text) {
      if (ch === " " && (!chars.length || chars[chars.length - 1].ch === " ")) continue; // one space at most
      chars.push({ ch, ...flags, ...f, it: !flags.upright && !f.upright && /[A-Za-z]/.test(ch) });
    }
  };
  // runs from nested maths (sub/superscripts, fractions) keep their own italics
  const sub = (runs) => runs.forEach((r) => chars.push(...[...r.text].map((ch) => ({ ...r, ch, it: r.i }))));
  let i = 0;
  const arg = () => {
    i = skipSpace(src, i);
    if (src[i] === "{") { const [a, n] = readGroup(src, i); i = n; return a; }
    if (src[i] === "\\") { const m = /^\\([A-Za-z]+|.)/.exec(src.slice(i)); i += m[0].length; return m[0]; }
    return src[i++] ?? "";
  };
  const toRuns = (s, extra = {}) => math(s, {}, { ...flags, ...extra }).map((r) => ({ ...r }));
  while (i < src.length) {
    const c = src[i];
    if (c === "\\") {
      const m = /^\\([A-Za-z]+|.)/.exec(src.slice(i));
      const name = m[1];
      i += m[0].length;
      if (MATH_SYMBOLS[name] !== undefined) emit(MATH_SYMBOLS[name], { upright: true });
      else if (MATH_DROP.has(name)) { /* delimiter size: keep the delimiter itself */ }
      else if (["mathrm", "text", "textrm", "operatorname", "mathit"].includes(name)) emit(arg(), { upright: name !== "mathit" });
      else if (name === "frac") {
        const a = arg(), b = arg();
        const wrap = (s) => (/[\s+\-]|\\sum/.test(s.trim()) ? `(${s})` : s);
        sub(toRuns(wrap(a))); emit(" / ", { upright: true }); sub(toRuns(wrap(b)));
      } else if (name === "hat") {
        const a = arg(); sub(toRuns(a)); if (chars.length) chars[chars.length - 1].ch += "̂";
      } else if (name === ",") emit(" ", { upright: true });
      else if (name === ";" || name === " ") emit(" ", { upright: true });
      else if (name === "!") { /* negative space */ }
      else if (name === "{" || name === "}" || name === "%" || name === "_" || name === "&") emit(name, { upright: true });
      else { warn(`unknown math command \\${name}`); }
    } else if (c === "^" || c === "_") {
      i++;
      sub(toRuns(arg(), c === "^" ? { sup: true } : { sub: true }));
    } else if (c === "{" ) {
      const [inner, n] = readGroup(src, i); i = n; sub(toRuns(inner));
    } else if (c === "-") { emit("−", { upright: true }); i++; }
    else if (/\s/.test(c)) { if (chars.length && chars[chars.length - 1].ch !== " ") emit(" ", { upright: true }); i++; }
    else { emit(c); i++; }
  }
  // merge characters with identical formatting into runs
  const runs = [];
  for (const ch of chars) {
    const last = runs[runs.length - 1];
    // maths letters are italic; inside italic text they flip to upright, as LaTeX's \emph does
    const fmt = { i: st.i ? !ch.it : !!ch.it, sup: !!ch.sup, sub: !!ch.sub };
    if (last && last.i === fmt.i && last.sup === fmt.sup && last.sub === fmt.sub) last.text += ch.ch;
    else runs.push({ ...st, ...fmt, text: ch.ch });
  }
  return runs;
}

// ------------------------------------------------------------------------------------------------
// Runs -> docx objects
// ------------------------------------------------------------------------------------------------
function textRuns(runs, size = BODY) {
  return runs.filter((r) => r.text !== "").map((r) => {
    const run = new D.TextRun({ text: r.text, bold: r.b, italics: r.i, superScript: r.sup, subScript: r.sub,
      font: r.mono ? MONO : undefined, size: r.mono ? size - 2 : size,
      color: r.link ? "1F4E79" : undefined, underline: r.link ? {} : undefined });
    return r.link ? new D.ExternalHyperlink({ link: r.link, children: [run] }) : run;
  });
}

const trimRuns = (runs) => {
  if (runs.length) runs[0] = { ...runs[0], text: runs[0].text.replace(/^\s+/, "") };
  if (runs.length) { const k = runs.length - 1; runs[k] = { ...runs[k], text: runs[k].text.replace(/\s+$/, "") }; }
  return runs.filter((r) => r.text !== "");
};

const para = (runs, opts = {}) => new D.Paragraph({ alignment: D.AlignmentType.JUSTIFIED, ...opts,
  children: textRuns(trimRuns(runs), opts.size || BODY) });

// ------------------------------------------------------------------------------------------------
// Tables
// ------------------------------------------------------------------------------------------------
function parseColSpec(spec) {
  const cols = [];
  const s = spec.replace(/@\{[^}]*\}/g, "").replace(/>\{[^}]*\}/g, "").replace(/\|/g, "");
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if ("lrcX".includes(c)) cols.push({ align: c, fixed: null });
    else if (c === "p") { const [w, n] = readGroup(s, i + 1); i = n - 1; const cm = parseFloat(w); cols.push({ align: "l", fixed: cm }); }
  }
  return cols;
}

/** Turn tabular rows into [{cells:[{src, span}], header, ruleAbove}] */
function parseRows(body) {
  const rows = [];
  let pendingRule = false, seenRule = false;
  const parts = body.replace(/\\toprule|\\bottomrule/g, "").replace(/\\midrule|\\hline/g, "\u0001")
    .split(/\\\\(?:\s*\[[^\]]*\])?/);
  for (let p of parts) {
    while (/^\s*\u0001/.test(p)) { p = p.replace(/^\s*\u0001/, ""); pendingRule = true; }
    const hasRuleAfter = p.includes("\u0001");
    p = p.replace(/\u0001/g, "").trim();
    if (!p) { if (hasRuleAfter) pendingRule = true; continue; }
    const cells = p.split(/(?<!\\)&/).map((c) => {
      c = c.trim();
      if (!c.startsWith("\\multicolumn")) return { src: c, span: 1 };
      let i = skipSpace(c, 12);
      const [span, a] = readGroup(c, i);
      const [, b] = readGroup(c, skipSpace(c, a)); // column spec, may itself contain braces
      const [content] = readGroup(c, skipSpace(c, b));
      return { src: content, span: parseInt(span, 10) };
    });
    rows.push({ cells, ruleAbove: pendingRule && seenRule });
    if (pendingRule) seenRule = true;
    pendingRule = hasRuleAfter;
  }
  return rows;
}

function buildTable(spec, rows, headerRows) {
  const cols = parseColSpec(spec);
  const n = cols.length;
  const runsOf = rows.map((r) => r.cells.map((c) => trimRuns(inline(c.src))));
  const len = (runs) => runs.map((r) => r.text).join("").length;
  // natural width: longest cell; minimum width: longest single word, so no word is ever broken
  const longestWord = (runs) => Math.max(0, ...runs.map((r) => r.text).join("").split(/\s+/).map((w) => w.length));
  const natural = [], minimum = [];
  cols.forEach((col, k) => {
    // header words are bold, so they need more room per character than body text
    let m = 3, wmin = 0;
    rows.forEach((r, ri) => {
      if (r.cells[k] && r.cells[k].span === 1) {
        m = Math.max(m, len(runsOf[ri][k]));
        wmin = Math.max(wmin, longestWord(runsOf[ri][k]) * (ri < headerRows ? 100 : 86));
      }
    });
    minimum.push(col.fixed ? col.fixed * 567 : Math.max(SUPP ? 480 : 300, wmin + (SUPP ? 220 : 90)));
    natural.push(col.fixed ? col.fixed * 567 : Math.max(minimum[k], Math.min(m, 42) * 84 + 120, wmin + (SUPP ? 240 : 110)));
  });
  const sum = (xs) => xs.reduce((a, b) => a + b, 0);
  const total = Math.min(CONTENT_W, sum(natural));
  // shrink only the slack above each column's minimum
  const slack = natural.map((w, k) => w - minimum[k]);
  const shrink = sum(natural) > total ? Math.max(0, (sum(natural) - total) / Math.max(1, sum(slack))) : 0;
  let widths = natural.map((w, k) => Math.round(w - slack[k] * Math.min(1, shrink)));
  if (sum(minimum) > total) {
    warn(`table columns cannot fit without breaking words (${spec})`);
    widths = minimum.map((w) => Math.floor(w * total / sum(minimum)));
  }
  widths[n - 1] += total - sum(widths);

  const NONE = { style: D.BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const rule = (sz) => ({ style: D.BorderStyle.SINGLE, size: sz, color: "000000" });
  const align = { l: D.AlignmentType.LEFT, X: D.AlignmentType.LEFT, r: D.AlignmentType.RIGHT, c: D.AlignmentType.CENTER };
  const trows = rows.map((r, ri) => {
    const isHeader = ri < headerRows;
    let col = 0;
    const cells = r.cells.map((c, ci) => {
      const w = widths.slice(col, col + c.span).reduce((a, b) => a + b, 0);
      const a = c.span > 1 ? D.AlignmentType.LEFT : (isHeader && cols[col]?.align === "l" ? D.AlignmentType.LEFT : align[cols[col]?.align] ?? D.AlignmentType.LEFT);
      col += c.span;
      const runs = isHeader ? runsOf[ri][ci].map((x) => ({ ...x, b: true })) : runsOf[ri][ci];
      return new D.TableCell({
        width: { size: w, type: D.WidthType.DXA }, columnSpan: c.span > 1 ? c.span : undefined,
        margins: { top: 30, bottom: 30, left: SUPP ? 70 : 40, right: SUPP ? 70 : 40 }, verticalAlign: D.VerticalAlign.CENTER,
        borders: { left: NONE, right: NONE,
          top: ri === 0 ? rule(10) : r.ruleAbove ? rule(4) : NONE,
          bottom: ri === headerRows - 1 ? rule(6) : ri === rows.length - 1 ? rule(10) : NONE },
        children: [new D.Paragraph({ alignment: a, spacing: { before: 0, after: 0, line: 240 },
          children: textRuns(runs, SMALL) })],
      });
    });
    return new D.TableRow({ children: cells, tableHeader: isHeader, cantSplit: true });
  });
  return new D.Table({ rows: trows, width: { size: total, type: D.WidthType.DXA }, columnWidths: widths,
    alignment: D.AlignmentType.CENTER, layout: D.TableLayoutType.FIXED,
    borders: { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE } });
}

/** Render a tabular/longtable source; returns {caption, labels, table} (caption/labels only for longtable). */
function tableFromSource(src) {
  const envs = [];
  extractEnvs(src, envs);
  const env = envs.find((e) => e.name === "tabular" || e.name === "longtable" || e.name === "tabularx");
  if (!env) throw new Error("no tabular in table source");
  let { reqs, rest } = envArgs(env.body, 0, env.name === "tabularx" ? 2 : 1);
  const spec = reqs[reqs.length - 1];
  let caption = null; const labs = [];
  if (env.name === "longtable") {
    const ci = rest.indexOf("\\caption");
    if (ci >= 0) { const [cap, n] = readGroup(rest, skipSpace(rest, ci + 8)); caption = cap; rest = rest.slice(0, ci) + rest.slice(n); }
    rest = rest.replace(/\\label\{([^}]+)\}/g, (_, l) => { labs.push(l); return ""; });
    const firstHead = rest.indexOf("\\endfirsthead");
    const foot = rest.indexOf("\\endfoot");
    const head = rest.slice(0, firstHead);
    const bodyRows = rest.slice(foot + "\\endfoot".length);
    const headerRows = parseRows(head).filter((r) => r.cells.some((c) => c.src));
    const rows = [...headerRows, ...parseRows(bodyRows)];
    return { caption, labels: labs, rows, spec, headerRows: headerRows.length };
  }
  const rows = parseRows(rest);
  return { caption, labels: labs, rows, spec, headerRows: 1 };
}

const captionPara = (kind, num, capSrc, keepNext) => (kind === "Table"
  ? [new D.Paragraph({ alignment: D.AlignmentType.CENTER, keepNext: true, keepLines: true, spacing: { before: 200, after: 0 },
      children: [new D.TextRun({ text: `TABLE ${num}`, size: CAPTION })] }),
    new D.Paragraph({ alignment: D.AlignmentType.CENTER, keepNext: true, keepLines: true, spacing: { before: 0, after: 80 },
      children: textRuns(trimRuns(inline(capSrc)), CAPTION) })]
  : [new D.Paragraph({ alignment: D.AlignmentType.JUSTIFIED, keepNext, keepLines: true, spacing: { before: 60, after: 200 },
      children: [new D.TextRun({ text: `Fig. ${num}. `, size: CAPTION }), ...textRuns(trimRuns(inline(capSrc)), CAPTION)] })]);

// ------------------------------------------------------------------------------------------------
// Figures
// ------------------------------------------------------------------------------------------------
function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), data: b };
}
function findGraphic(name) {
  for (const d of GRAPHICS) for (const f of [name, `${name}.png`]) {
    const p = path.join(d, f);
    if (fs.existsSync(p) && p.endsWith(".png")) return p;
  }
  throw new Error(`figure not found: ${name}`);
}
function imageRun(name, px) {
  const { w, h, data } = pngSize(findGraphic(name));
  return new D.ImageRun({ type: "png", data, transformation: { width: Math.round(px), height: Math.round((px * h) / w) },
    altText: { title: name, description: name, name } });
}
const graphicsIn = (src) => [...src.matchAll(/\\includegraphics(?:\[([^\]]*)\])?\{([^}]+)\}/g)]
  .map((m) => ({ frac: parseFloat((/width=([\d.]+)\\linewidth/.exec(m[1] || "") || [0, 1])[1]), name: m[2] }));

// ------------------------------------------------------------------------------------------------
// Block walker
// ------------------------------------------------------------------------------------------------
const numbering = []; // list numbering configs created while rendering

function headingNumber(level) {
  if (level === 1) {
    ctx.sec++; ctx.sub = 0;
    return (SUPP ? "S-" : "") + roman(ctx.sec);
  }
  ctx.sub++;
  return `${SUPP ? "S-" : ""}${roman(ctx.sec)}-${String.fromCharCode(64 + ctx.sub)}`;
}

function walk(text, out) {
  text = stripComments(text);
  const envs = [];
  text = extractEnvs(text, envs);
  for (let block of text.split(/\n\s*\n/)) {
    let b = block.trim();
    const small = /^\{\\(?:small|footnotesize)\s*([\s\S]*)\}$/.exec(b);
    if (small) b = small[1].trim();
    while (b) {
      const h = /^\\(section|subsection)(\*?)\s*\{/.exec(b);
      if (h) {
        const [title, n] = readGroup(b, h[0].length - 1);
        let rest = b.slice(n);
        const labs = [];
        rest = rest.replace(/^(\s*\\label\{([^}]+)\})+/, (all) => { all.replace(/\\label\{([^}]+)\}/g, (_, l) => labs.push(l)); return ""; });
        const level = h[1] === "section" ? 1 : 2;
        const num = h[2] ? null : headingNumber(level);
        labs.forEach((l) => (labels[l] = { type: ctx.appendix && level === 1 ? "appendix" : "section", num }));
        if (out) out.push(new D.Paragraph({ heading: level === 1 ? D.HeadingLevel.HEADING_1 : D.HeadingLevel.HEADING_2,
          alignment: level === 1 ? D.AlignmentType.CENTER : D.AlignmentType.LEFT,
          children: textRuns(trimRuns([...(num ? [{ text: level === 1 ? `${num}. ` : `${num.split("-").pop()}. ` }] : []), ...inline(title)]), BODY) }));
        b = rest.trim();
        continue;
      }
      if (b.startsWith("\\appendix")) { ctx.appendix = true; ctx.sec = 0; b = b.slice(9).trim(); continue; }
      const acl = /^\\addcontentsline\{[^}]*\}\{[^}]*\}\{[^}]*\}/.exec(b);
      if (acl) { b = b.slice(acl[0].length).trim(); continue; }
      break;
    }
    if (!b) continue;
    const parts = b.split(/\u0000(\d+)\u0000/);
    parts.forEach((p, k) => (k % 2 ? renderEnv(envs[+p], out) : renderParagraph(p, out)));
  }
}

function renderParagraph(src, out) {
  let t = src.trim();
  if (!t) return;
  const inp = /^\\input\{(tables\/[^}]+)\}$/.exec(t);
  if (inp) return renderTableFile(inp[1], out);
  t = t.replace(/^\\noindent\s*/, "");
  let runIn = null;
  if (t.startsWith("\\paragraph")) {
    const [title, n] = readGroup(t, skipSpace(t, 10));
    runIn = title; t = t.slice(n).trimStart();
  }
  if (!out) return;
  const runs = [...(runIn ? [...inline(runIn, { i: true }), { text: " " }] : []), ...inline(t)];
  out.push(para(runs, { indent: { firstLine: 200 }, spacing: { after: 0 } }));
}

function renderTableFile(rel, out) {
  const src = fs.readFileSync(path.join(PAPER, rel.endsWith(".tex") ? rel : `${rel}.tex`), "utf8");
  const t = tableFromSource(src);
  if (t.caption !== null) { // longtable carries its own caption
    const num = tableNumber(++ctx.tab);
    t.labels.forEach((l) => (labels[l] = { type: "table", num }));
    if (out) { out.push(...captionPara("Table", num, t.caption, true)); out.push(buildTable(t.spec, t.rows, t.headerRows)); }
    return;
  }
  if (out) out.push(buildTable(t.spec, t.rows, t.headerRows));
}

function renderEnv(env, out) {
  const { name } = env;
  if (name === "abstract") {
    if (out) out.push(para([{ text: "Abstract", i: true, b: true }, { text: "—", b: true }, ...trimRuns(inline(stripComments(env.body).trim(), { b: true }))],
      { size: 18, indent: { firstLine: 200 }, spacing: { after: 100 } }));
    return;
  }
  if (name === "IEEEkeywords") {
    if (out) out.push(para([{ text: "Index Terms", i: true, b: true }, { text: "—", b: true }, ...trimRuns(inline(stripComments(env.body).trim(), { b: true }))],
      { size: 18, indent: { firstLine: 200 }, spacing: { after: 160 } }));
    return;
  }
  if (name === "IEEEbiographynophoto") {
    const { reqs, rest } = envArgs(env.body, 0, 1);
    if (out) out.push(para([...inline(reqs[0], { b: true }), { text: " " }, ...inline(stripComments(rest).trim())], { size: SMALL, spacing: { before: 160, after: 0 } }));
    return;
  }
  if (name === "figure*" || name === "table*") {
    if (!out || SUPP) return renderFloat({ ...env, name: name.slice(0, -1) }, out);
    const wide = [];
    CONTENT_W = PAGE_CONTENT_W;
    renderFloat({ ...env, name: name.slice(0, -1) }, wide);
    CONTENT_W = COLUMN_W;
    out.push({ wide });
    return;
  }
  if (name === "itemize" || name === "enumerate" || name === "description") return renderList(env, out);
  if (name === "equation") {
    const labs = [];
    const body = env.body.replace(/\\label\{([^}]+)\}/g, (_, l) => { labs.push(l); return ""; });
    const num = ++ctx.eq;
    labs.forEach((l) => (labels[l] = { type: "equation", num: String(num) }));
    if (out) out.push(new D.Paragraph({
      tabStops: [{ type: D.TabStopType.CENTER, position: CONTENT_W / 2 }, { type: D.TabStopType.RIGHT, position: CONTENT_W }],
      spacing: { before: 120, after: 120 },
      children: [new D.TextRun({ children: [new D.Tab()] }), ...textRuns(math(body.trim())),
        new D.TextRun({ children: [new D.Tab(), `(${num})`] })] }));
    return;
  }
  if (name === "figure" || name === "table") return renderFloat(env, out);
  warn(`unhandled environment ${name}`);
}

function renderList(env, out) {
  const { opts, rest } = envArgs(env.body, 1, 0);
  const items = rest.split(/\\item\b/).slice(1);
  let ref = null;
  if (env.name === "itemize") ref = "bullets";
  if (env.name === "enumerate" && out) {
    const roman = (opts[0] || "").includes("roman");
    ref = `enum${numbering.length}`;
    numbering.push({ reference: ref, levels: [{ level: 0, format: roman ? D.LevelFormat.LOWER_ROMAN : D.LevelFormat.DECIMAL,
      text: roman ? "(%1)" : "%1.", alignment: D.AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 567, hanging: 397 } } } }] });
  }
  for (let item of items) {
    item = item.trim();
    let label = null;
    if (item.startsWith("[")) { const [l, n] = readGroup(item, 0, "[", "]"); label = l; item = item.slice(n).trim(); }
    if (!out) continue;
    if (env.name === "description") {
      out.push(para([...inline(label, { b: true }), { text: " " }, ...inline(item)],
        { indent: { left: 567, hanging: 567 }, spacing: { after: 60 } }));
    } else {
      out.push(para(inline(item), { numbering: { reference: ref, level: 0 }, spacing: { after: 60 } }));
    }
  }
}

function renderFloat(env, out) {
  const isFig = env.name === "figure";
  let body = env.body.replace(/^\s*\[[^\]]*\]/, "");
  const ci = body.indexOf("\\caption");
  const [caption] = readGroup(body, skipSpace(body, ci + 8));
  const labs = [...body.matchAll(/\\label\{([^}]+)\}/g)].map((m) => m[1]);
  const num = isFig ? figureNumber(++ctx.fig) : tableNumber(++ctx.tab);
  labs.forEach((l) => (labels[l] = { type: isFig ? "figure" : "table", num }));
  if (!out) return;

  if (!isFig) {
    out.push(...captionPara("Table", num, caption, true));
    const inp = /\\input\{(tables\/[^}]+)\}/.exec(body);
    const t = tableFromSource(inp ? fs.readFileSync(path.join(PAPER, `${inp[1]}.tex`), "utf8") : body);
    out.push(buildTable(t.spec, t.rows, t.headerRows));
    const after = /\\par\\smallskip\s*([\s\S]*)$/.exec(stripComments(body).trim()); // table note
    out.push(para(after ? inline(after[1]) : [], { size: SMALL, spacing: { before: 40, after: 160 } }));
    return;
  }

  const envs = [];
  extractEnvs(body, envs);
  const minipages = envs.filter((e) => e.name === "minipage");
  const extraTables = [];
  if (!minipages.length) {
    for (const g of graphicsIn(body)) {
      out.push(new D.Paragraph({ alignment: D.AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
        children: [imageRun(g.name, g.frac * contentPx())] }));
    }
  } else {
    const cells = [], widths = [];
    for (const mp of minipages) {
      const { reqs, rest } = envArgs(mp.body, 1, 1);
      const frac = parseFloat(reqs[0]) || 0.5;
      const gs = graphicsIn(rest);
      const inp = /\\input\{(tables\/[^}]+)\}/.exec(rest);
      if (!gs.length && inp) { extraTables.push(inp[1]); continue; }
      const sub = /\\\\\s*\\small\s*([\s\S]*)$/.exec(rest.replace(/\\includegraphics(\[[^\]]*\])?\{[^}]+\}/g, ""));
      const w = Math.round(frac * CONTENT_W);
      widths.push(w);
      cells.push({ w, children: [
        ...gs.map((g) => new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { before: 0, after: 40 },
          children: [imageRun(g.name, g.frac * frac * contentPx() - 8)] })),
        ...(sub ? [new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { after: 0 },
          children: textRuns(trimRuns(inline(sub[1])), SMALL) })] : []),
      ] });
    }
    const NONE = { style: D.BorderStyle.NONE, size: 0, color: "FFFFFF" };
    const total = widths.reduce((a, b) => a + b, 0);
    out.push(new D.Paragraph({ spacing: { before: 0, after: 0 }, keepNext: true, children: [] })); // gap above image row
    if (cells.length === 1) {
      out.push(...cells[0].children.map((p) => p));
    } else {
      out.push(new D.Table({ alignment: D.AlignmentType.CENTER, width: { size: total, type: D.WidthType.DXA },
        columnWidths: widths, layout: D.TableLayoutType.FIXED,
        borders: { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE },
        rows: [new D.TableRow({ cantSplit: true, children: cells.map((c) => new D.TableCell({
          width: { size: c.w, type: D.WidthType.DXA }, verticalAlign: D.VerticalAlign.CENTER,
          margins: { left: 40, right: 40 }, borders: { top: NONE, bottom: NONE, left: NONE, right: NONE },
          children: c.children })) })] }));
    }
    for (const rel of extraTables) {
      const t = tableFromSource(fs.readFileSync(path.join(PAPER, `${rel}.tex`), "utf8"));
      out.push(new D.Paragraph({ spacing: { before: 60, after: 0 }, keepNext: true, children: [] }));
      out.push(buildTable(t.spec, t.rows, t.headerRows));
    }
  }
  out.push(...captionPara("Figure", num, caption, false));
}

// ------------------------------------------------------------------------------------------------
// Document assembly
// ------------------------------------------------------------------------------------------------
const mainTex = stripComments(fs.readFileSync(path.join(PAPER, ROOT), "utf8"));
const docStart = mainTex.indexOf("\\begin{document}");
const sequence = [...mainTex.slice(docStart).matchAll(/\\input\{(sections\/[^}]+)\}|\\bibliography\{|\\appendix/g)]
  .map((m) => (m[1] ? { file: m[1] } : m[0].startsWith("\\bib") ? { bib: true } : { appendix: true }));
const readSection = (f) => fs.readFileSync(path.join(PAPER, `${f}.tex`), "utf8");

function run(out) {
  ctx = { sec: 0, sub: 0, fig: 0, tab: 0, eq: 0, appendix: false };
  let bibIndex = -1;
  for (const s of sequence) {
    if (s.file) walk(readSection(s.file), out);
    else if (s.appendix) { ctx.appendix = true; ctx.sec = 0; }
    else if (s.bib && out) bibIndex = out.length;
  }
  return bibIndex;
}

run(null); // pass 1: numbers for sections, figures, tables, equations
const body = [];
const bibIndex = run(body); // pass 2: render; citations are numbered in order of first appearance

const references = [new D.Paragraph({ heading: D.HeadingLevel.HEADING_1, children: [new D.TextRun({ text: "References", size: BODY })], alignment: D.AlignmentType.CENTER }),
  ...citeOrder.map((k, n) => new D.Paragraph({ indent: { left: 360, hanging: 360 }, spacing: { after: 20 }, alignment: D.AlignmentType.JUSTIFIED,
    children: [new D.TextRun({ text: `[${n + 1}]\t`, size: SMALL }), ...textRuns(formatReference(bib[k]), SMALL)],
    tabStops: [{ type: D.TabStopType.LEFT, position: 360 }] }))];
if (bibIndex >= 0 && citeOrder.length) body.splice(bibIndex, 0, ...references);
for (const k of Object.keys(bib)) if (!SUPP && bib[k].type !== "ieeetranbstctl" && !citeOrder.includes(k)) warn(`bibliography entry never cited: ${k}`);

// Title block from main.tex
const titleSrc = readGroup(mainTex, mainTex.indexOf("{", mainTex.indexOf("\\title")))[0];
const authorSrc = readGroup(mainTex, mainTex.indexOf("{", mainTex.indexOf("\\author")))[0];
const grab = (cmd, src) => { const out = []; let i = 0;
  while ((i = src.indexOf(cmd, i)) >= 0) { const [a, n] = readGroup(src, i + cmd.length); out.push(a.trim()); i = n; } return out; };
const thanks = grab("\\thanks", authorSrc);
const names = authorSrc.replace(/%?\s*\\thanks[\s\S]*$/, "");
const centred = (src, size, after) => new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { after },
  children: textRuns(trimRuns(inline(src)), size) });
const titleBlock = [
  new D.Paragraph({ heading: D.HeadingLevel.TITLE, alignment: D.AlignmentType.CENTER,
    children: textRuns(trimRuns(inline(titleSrc.replace(/\\\\/g, " "))), SUPP ? 32 : 44) }),
  centred(names, 22, 120),
  ...thanks.map((t, k) => new D.Paragraph({ alignment: D.AlignmentType.JUSTIFIED, spacing: { after: k === thanks.length - 1 ? 240 : 20 },
    indent: { firstLine: 200 }, children: textRuns(trimRuns(inline(t)), SMALL) })),
];

// Split the body at full-width floats: Word needs a continuous section for each change of column count.
const sectionOf = (children, columns, first) => ({
  properties: { type: first ? D.SectionType.NEXT_PAGE : D.SectionType.CONTINUOUS,
    page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: SUPP ? 1440 : 1080, bottom: SUPP ? 1440 : 1080, left: MARGIN, right: MARGIN } },
    column: { count: columns, space: GAP } },
  footers: { default: new D.Footer({ children: [new D.Paragraph({ alignment: D.AlignmentType.CENTER,
    children: [new D.TextRun({ children: [D.PageNumber.CURRENT], size: SMALL })] })] }) },
  children,
});
const blocks = [sectionOf(titleBlock, 1, true)];
let run2 = [];
const flushCols = () => { if (run2.length) blocks.push(sectionOf(run2, SUPP ? 1 : 2)); run2 = []; };
for (const b of body) {
  if (b.wide) { flushCols(); blocks.push(sectionOf(b.wide, 1)); } else run2.push(b);
}
flushCols();

const doc = new D.Document({
  creator: "Phishing-url-detection-ML",
  title: inline(titleSrc.replace(/\\\\/g, " ")).map((r) => r.text).join("").replace(/\s+/g, " ").trim(),
  description: "Manuscript generated from paper/ by paper/docx/build_docx.js",
  styles: {
    default: {
      document: { run: { font: FONT, size: BODY }, paragraph: { spacing: { after: 0, line: SUPP ? 264 : 240 } } },
      title: { run: { font: FONT, size: 44, bold: false }, paragraph: { spacing: { before: 0, after: 200 }, keepNext: true } },
      heading1: { run: { font: FONT, size: BODY, smallCaps: true, color: "000000" },
        paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, keepLines: true } },
      heading2: { run: { font: FONT, size: BODY, italics: true, color: "000000" },
        paragraph: { spacing: { before: 140, after: 60 }, keepNext: true, keepLines: true } },
    },
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: D.LevelFormat.BULLET, text: "•", alignment: D.AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 567, hanging: 283 } } } }] },
    ...numbering,
  ] },
  sections: blocks,
});

D.Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(OUT, buf);
  console.log(`wrote ${path.relative(REPO, OUT)}: ${ctx.sec} appendix/sections, ${ctx.fig} figures, ${ctx.tab} tables, ` +
    `${ctx.eq} equations, ${citeOrder.length} references`);
  if (warnings.size) { console.error([...warnings].map((w) => "WARNING " + w).join("\n")); process.exitCode = 1; }
});
