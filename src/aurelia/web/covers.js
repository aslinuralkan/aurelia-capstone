// Draws a cover for every book from its title, so the app needs no cover images.
// The same book always gets the same colours and pattern.

const PALETTES = [
  ["#23453d", "#f1ead9", "#d9a15c"], ["#6a2c2b", "#f6e8d8", "#e2a173"], ["#23344e", "#eceadf", "#d8b070"],
  ["#c48b3c", "#231b10", "#f6e3bb"], ["#47304b", "#f2e6e8", "#d48f86"], ["#1f5a5e", "#eef0e4", "#e3ac68"],
  ["#a5563a", "#fdf1e2", "#f2c891"], ["#d9d3c3", "#2a2721", "#8a4b0f"], ["#39424a", "#eceae2", "#c9b27c"],
  ["#7b7f4d", "#fbf7e6", "#e8cf8f"],
];

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function hash(text) {
  let h = 2166136261;
  for (const ch of text) h = Math.imul(h ^ ch.codePointAt(0), 16777619);
  return h >>> 0;
}

// Each pattern draws in the upper part of a 200 x 300 cover, with r() giving steady "random" numbers.
const PATTERNS = [
  (c, r) => `<circle cx="${70 + r() * 60}" cy="92" r="${44 + r() * 14}" fill="${c}"/><path d="M0 150h200" stroke="${c}" stroke-width="2"/><path d="M0 162h200M0 172h200" stroke="${c}" opacity=".5"/>`,
  (c) => [0, 1, 2, 3, 4].map((i) => `<path d="M${100 - 78 + i * 16} 160a${78 - i * 16} ${78 - i * 16} 0 0 1 ${156 - i * 32} 0" fill="none" stroke="${c}" stroke-width="5" opacity="${1 - i * 0.15}"/>`).join(""),
  (c, r) => [0, 1, 2, 3, 4, 5].map((i) => { const y = 52 + i * 20; const a = 8 + r() * 10; return `<path d="M0 ${y}q25 ${-a} 50 0t50 0 50 0 50 0" fill="none" stroke="${c}" stroke-width="3" opacity="${0.45 + i * 0.1}"/>`; }).join(""),
  (c, r) => Array.from({ length: 35 }, (_, i) => `<circle cx="${32 + (i % 7) * 23}" cy="${44 + Math.floor(i / 7) * 25}" r="${2.5 + r() * 6.5}" fill="${c}"/>`).join(""),
  (c, r) => [0, 1, 2, 3, 4, 5, 6].map((i) => { const h = 46 + r() * 76; return `<rect x="${24 + i * 22}" y="${160 - h}" width="16" height="${h}" rx="2" fill="${c}" opacity="${0.55 + r() * 0.45}"/>`; }).join("") + `<path d="M16 161h168" stroke="${c}" stroke-width="3"/>`,
  (c, r) => `<path d="M0 165 ${40 + r() * 20} 85l34 46L120 ${52 + r() * 20} 200 165z" fill="${c}"/><circle cx="${150 + r() * 16}" cy="52" r="13" fill="none" stroke="${c}" stroke-width="3"/>`,
  (c) => `<g fill="none" stroke="${c}" stroke-width="3"><path d="M100 34v126M100 60c-26-22-50-14-62 2 18 16 44 16 62-2zM100 60c26-22 50-14 62 2-18 16-44 16-62-2zM100 104c-22-18-42-12-52 2 15 13 37 13 52-2zM100 104c22-18 42-12 52 2-15 13-37 13-52-2z"/></g>`,
];

export function cover(book, { tag = "div", attrs = "", badge = "", style = "" } = {}) {
  let seed = hash(`${book.title}|${book.author}`);
  const [bg, ink, art] = PALETTES[seed % PALETTES.length];
  const pattern = PATTERNS[Math.floor(seed / 97) % PATTERNS.length];
  const random = () => { seed = Math.imul(seed ^ (seed >>> 15), 2246822519) + 1 >>> 0; return seed / 4294967296; };
  const title = book.title.replace(/\s*\([^)]*\)\s*$/, "");
  const longest = Math.max(...title.split(/\s+/).map((w) => w.length));
  const size = title.length > 46 || longest > 13 ? "l" : title.length > 20 || longest > 9 ? "m" : "";
  const shown = title.length > 88 ? `${title.slice(0, 86).trimEnd()}…` : title;
  return `<${tag} class="cover" style="--c-bg:${bg};--c-ink:${ink};${style}" ${attrs}>
    <svg class="art" viewBox="0 0 200 300" aria-hidden="true">${pattern(art, random)}</svg>
    <span class="t ${size}" aria-hidden="true">${esc(shown)}</span><span class="a" aria-hidden="true">${esc(book.author)}</span>${badge}
  </${tag}>`;
}
