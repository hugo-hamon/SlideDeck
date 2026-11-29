import { gsap } from "gsap";
import katex from "katex";
import { authorYear, bibliography, escape, fullReference, shortReference, sortKeys, warnMissing } from "./bib.js";

const NS = "http://www.w3.org/2000/svg";
const px = (value) => (value === undefined ? "" : `${value}px`);

export const COLORS = ["var(--blue)", "var(--green)", "var(--red)"];
export const FILLS = ["var(--blue-fill)", "var(--green-fill)", "var(--red-fill)"];

/** Creates an SVG element, with colours set through `style` so that CSS variables are read. */
export function svg(parent, tag, attrs = {}) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  parent.appendChild(node);
  return node;
}

/** HTML block positioned in pixels in the 1920×1080 stage. */
export function div(parent, className, { x, y, w, h, html, style } = {}) {
  const node = document.createElement("div");
  node.className = className;
  Object.assign(node.style, { left: px(x), top: px(y), width: px(w), height: px(h) }, style);
  if (html !== undefined) node.innerHTML = html;
  parent.appendChild(node);
  return node;
}

/** Full-frame SVG layer, with a shared arrow head. */
export function canvas(root) {
  const node = svg(root, "svg", { class: "canvas", viewBox: "0 0 1920 1080" });
  const marker = svg(svg(node, "defs"), "marker", {
    id: "arrow-head",
    viewBox: "0 0 10 10",
    refX: 8,
    refY: 5,
    markerWidth: 6,
    markerHeight: 6,
    orient: "auto-start-reverse",
  });
  svg(marker, "path", { d: "M0,0 L10,5 L0,10 z", style: "fill: var(--ink)" });
  return node;
}

export function title(root, text, top) {
  return div(root, "title", { html: text, style: top === undefined ? {} : { top: px(top) } });
}

/** Renders a LaTeX expression, where `\htmlClass{c-blue}{…}` colours with the theme tokens. */
export function tex(expression, display = false) {
  return katex.renderToString(expression, { displayMode: display, trust: true, strict: "ignore" });
}

/** Text or formula centred on (x, y). */
export function label(parent, html, x, y, size = 30, className = "abs") {
  const node = div(parent, className, { x, y, html, style: { fontSize: px(size) } });
  gsap.set(node, { xPercent: -50, yPercent: -50 });
  return node;
}

export function arrow(parent, x1, y1, x2, y2) {
  return svg(parent, "line", {
    x1, y1, x2, y2,
    "marker-end": "url(#arrow-head)",
    style: "stroke: var(--ink); stroke-width: 3",
  });
}

/** Draws outlines as if with a pencil. */
export function drawIn(tl, nodes, vars = {}, position) {
  const list = [nodes].flat();
  for (const node of list) {
    const length = node.getTotalLength();
    gsap.set(node, { strokeDasharray: length, strokeDashoffset: length });
  }
  return tl.to(list, { strokeDashoffset: 0, duration: 0.8, ease: "power2.inOut", ...vars }, position);
}

/** Grows an arrow from its origin, head included. */
export function growArrow(tl, line, vars = {}, position) {
  const x1 = line.getAttribute("x1");
  const y1 = line.getAttribute("y1");
  return tl.from(line, { attr: { x2: x1, y2: y1 }, opacity: 0, duration: 0.5, ease: "power3.out", ...vars }, position);
}

/** Translucent box in oblique projection, vertically centred on `y`. */
export function block(parent, { x, y, w, h, dx = 60, dy = -48, color = 0 }) {
  const group = svg(parent, "g");
  const top = y - h / 2;
  const bottom = y + h / 2;
  const stroke = `stroke: ${COLORS[color]}; stroke-width: 2; stroke-linejoin: round`;
  svg(group, "polygon", {
    points: `${x + w},${top} ${x + w + dx},${top + dy} ${x + w + dx},${bottom + dy} ${x + w},${bottom}`,
    style: `fill: ${FILLS[color]}; ${stroke}`,
  });
  svg(group, "polygon", {
    points: `${x},${top} ${x + dx},${top + dy} ${x + w + dx},${top + dy} ${x + w},${top}`,
    style: `fill: ${FILLS[color]}; fill-opacity: 0.6; ${stroke}`,
  });
  svg(group, "rect", { x, y: top, width: w, height: h, style: `fill: ${FILLS[color]}; ${stroke}` });
  return group;
}

/** Numbered badge, like the markers of a paper figure. */
export function badge(parent, x, y, text, r = 20) {
  const group = svg(parent, "g");
  svg(group, "circle", { cx: x, cy: y, r, style: "fill: var(--panel); stroke: var(--ink); stroke-width: 2" });
  const value = svg(group, "text", {
    x, y: y + 1,
    "text-anchor": "middle",
    "dominant-baseline": "middle",
    style: `fill: var(--ink); font: ${r * 1.15}px var(--serif)`,
  });
  value.textContent = text;
  return group;
}

/**
 * Title page: the title (and subtitle) block, then author, institute and date.
 * Every part is optional, and the themes (deck/themes/*.css) restyle the whole page.
 */
export function cover(root, { title: heading, subtitle, author, institute, date } = {}) {
  const node = div(root, "cover");
  const block = div(node, "cover-title");
  div(block, "cover-heading", { html: heading ?? "" });
  if (subtitle) div(block, "cover-subtitle", { html: subtitle });
  for (const [name, html] of Object.entries({ author, institute, date })) if (html) div(node, `cover-${name}`, { html });
  return node;
}

/** Bulleted list at (x, y), `w` wide: the theme draws the markers. Returns the <li> items. */
export function bullets(root, items, { x, y, w, size } = {}) {
  const list = document.createElement("ul");
  list.className = "bullets";
  Object.assign(list.style, { left: px(x), top: px(y), width: px(w), fontSize: px(size) });
  for (const html of items) {
    const item = document.createElement("li");
    item.innerHTML = html;
    list.appendChild(item);
  }
  root.appendChild(list);
  return [...list.children];
}

/** Titled block, like a Beamer block: color 0 (definition), 1 (example) or 2 (alert). */
export function box(root, { x, y, w, h, title: heading, html, color = 0 }) {
  const node = div(root, `box box-${["blue", "green", "red"][color]}`, { x, y, w, h });
  if (heading) div(node, "box-title", { html: heading });
  div(node, "box-body", { html });
  return node;
}

// ---------- citations (shared references.bib, see deck/bib.js and the `b` window) ----------

/** Keys and options of cite("a", "b", { page: "p. 3" }), "a, b" being accepted too. */
function citeArgs(args) {
  const options = typeof args.at(-1) === "object" ? args.at(-1) : {};
  const keys = args.filter((a) => typeof a === "string").flatMap((a) => a.split(/[,\s]+/)).filter(Boolean);
  return { keys, page: options.page ? `, ${options.page}` : "" };
}

function citeParts(keys, format) {
  return keys.map((key) => {
    const label = authorYear(key);
    if (label) return format(label);
    warnMissing(key);
    return `<span class="cite-missing">?${escape(key)}</span>`;
  });
}

/**
 * Parenthetical citation, as HTML to put in a label, a list item or a box:
 * cite("kipf2017") → [Kipf & Welling, 2017], cite("a", "b", { page: "p. 3" }) → [A, 2020; B, 2021, p. 3].
 * An unknown key shows in red ([?key]) and is reported by tools/capture.py.
 */
export function cite(...args) {
  const { keys, page } = citeArgs(args);
  const parts = citeParts(keys, ({ names, year }) => `${names}, ${year}`);
  return `<span class="cite" data-cite="${escape(keys.join(" "))}">[${parts.join("; ")}${page}]</span>`;
}

/** Textual citation, part of the sentence: citet("kipf2017") → Kipf & Welling (2017). */
export function citet(...args) {
  const { keys, page } = citeArgs(args);
  const parts = citeParts(keys, ({ names, year }) => `${names} (${year}${keys.length === 1 ? page : ""})`);
  return `<span class="citet" data-cite="${escape(keys.join(" "))}">${parts.join(", ")}</span>`;
}

/**
 * Source line at the bottom of the slide, above the footer: the short reference of the
 * work the slide presents, footcite(root, "ying2018") → Ying et al. (2018). Title. <i>NeurIPS</i>.
 * Several keys are separated by a dot. Returns the node to animate.
 */
export function footcite(root, ...args) {
  const { keys } = citeArgs(args);
  const parts = keys.map((key) => {
    if (!authorYear(key)) warnMissing(key);
    return shortReference(key);
  });
  const node = div(root, "footcite", { html: parts.join(" · ") });
  node.dataset.cite = keys.join(" ");
  return node;
}

/**
 * References slide: a title and the full references, sorted by author then year.
 * By default it lists every key cited in the presentation's sources (pages/*.js).
 * The font shrinks (down to 24 px) so that the list ends above `bottom` (px), and a list
 * still too long is reported in the console: split it over several slides with `start`
 * and `count`. Returns { heading, list, items, total } to animate the items.
 */
export function references(root, { keys, title: heading, start = 0, count, x, y, w, size, fit = true, bottom = 950 } = {}) {
  const all = sortKeys(keys ?? bibliography().cited);
  const shown = all.slice(start, count === undefined ? undefined : start + count);
  const fallback = document.documentElement.lang.startsWith("fr") ? "Références" : "References";
  const headingNode = title(root, heading ?? fallback);
  const list = document.createElement("ul");
  list.className = "references";
  Object.assign(list.style, { left: px(x), top: px(y), width: px(w), fontSize: px(size) });
  for (const key of shown) {
    const item = document.createElement("li");
    item.dataset.cite = key;
    item.innerHTML = fullReference(key);
    if (!authorYear(key)) warnMissing(key);
    list.appendChild(item);
  }
  root.appendChild(list);
  if (fit) fitReferences(list, bottom);
  return { heading: headingNode, list, items: [...list.children], total: all.length };
}

/**
 * Shrinks the list's font (down to 24 px, the minimum text size) until it ends above
 * `bottom`, so that it never runs over the footer. Beyond that, a warning (reported by
 * tools/capture.py) asks to split the list with { start, count }.
 */
function fitReferences(list, bottom) {
  // Not laid out (hidden stage): nothing to measure.
  if (!list.offsetHeight) return;
  let size = parseFloat(getComputedStyle(list).fontSize);
  while (list.offsetTop + list.offsetHeight > bottom && size > 24) {
    size -= 1;
    list.style.fontSize = px(size);
  }
  if (list.offsetTop + list.offsetHeight > bottom) {
    console.warn(`references(): ${list.children.length} entries do not fit above y = ${bottom}, split them over several slides with { start, count }`);
  }
}
