// The in-app reader: a book that opens, pages that turn, and notes written next to a sentence.
//
// Text is laid out with CSS columns: one column is one page, and a page face is a window that
// shows one column of a copy of the chapter. Turning a page rotates a leaf with two faces.
// Positions are stored as chapter + paragraph, so they survive a new text size or screen.

import { cover } from "./covers.js";
import { $, $$, api, attempt, esc, icon, isDark, noteHtml, pct, safeGet, safeSet, setShelf, setTheme, stars, t, toast, wireNotes } from "./ui.js";

const GAP = 60; // between columns, never visible
const SIZES = [16, 17, 18, 19, 20, 22, 24, 27];
const SPACINGS = { tight: 1.45, normal: 1.65, wide: 1.9 };
const TURN = 720;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const touch = () => matchMedia("(pointer: coarse)").matches;

let R = null; // the open book, or null

// --- opening and closing ----------------------------------------------------------------------

export async function openReader(id, place = null, from = "") {
  if (R?.id === id) { R.entries += 1; if (place) await goTo(place.chapter, place.paragraph, place.note); return; }
  closeReader();
  const [book, contents, notes, shelf] = await Promise.all([
    api(`/books/${id}`), api(`/books/${id}/contents`), api(`/books/${id}/notes`), api("/shelf"),
  ]);
  const mine = shelf.find((s) => s.book.id === id);
  const chars = contents.chapters.map((c) => c.chars);
  R = {
    id, from, entries: 1, book, notes, chapters: contents.chapters, chars,
    total: chars.reduce((a, b) => a + b, 0) || 1,
    before: chars.map((_, i) => chars.slice(0, i).reduce((a, b) => a + b, 0)),
    rating: mine?.rating ?? null,
    size: Number(safeGet("aurelia.size")) || (innerWidth < 640 ? 18 : 19),
    spacing: safeGet("aurelia.spacing") || "normal",
    text: new Map(), laid: new Map(), at: { ch: 0, page: 0 }, anim: null, saveTimer: 0, abort: new AbortController(),
  };
  const me = R;
  document.title = `${book.title} · Aurelia`;
  build();
  await Promise.all(["400 18px Literata", "italic 400 18px Literata", "600 18px Literata"].map((f) => document.fonts.load(f, "aığş").catch(() => {})));
  if (R !== me) return;
  measure();
  // Finished books open at the beginning again.
  const resume = mine?.chapter != null && mine.progress < 1 ? { chapter: mine.chapter, paragraph: mine.paragraph || 0 } : { chapter: 0, paragraph: 0 };
  const start = place || resume;
  const ch = Math.min(start.chapter, R.chapters.length - 1);
  await lay(ch);
  if (R !== me) return;
  R.at = { ch, page: pageOf(ch, start.paragraph, start.note) };
  await openingAnimation();
  if (R !== me) return;
  show();
  save();
  if (!safeGet("aurelia.readerHint")) {
    toast(t(touch() ? "reader.hintTouch" : "reader.hint"));
    safeSet("aurelia.readerHint", "1");
  }
}

// Returns false when no book was open, else a promise that the reader's place is stored.
export function closeReader() {
  if (!R) return false;
  save(true);
  const stored = R.sending || Promise.resolve();
  R.abort.abort();
  R.watch?.disconnect();
  R = null;
  const root = $("#reader");
  root.hidden = true;
  root.innerHTML = "";
  document.documentElement.classList.remove("reading");
  return stored;
}

// Back to the book page without leaving the reader in the history, so "back" never reopens it
function leave() {
  const page = `#/book/${R.id}`;
  if (R.from === page) history.go(-R.entries); else location.replace(page);
}

// A note with text in it is never dropped by a key or a click elsewhere, only by "cancel".
function writing() {
  const area = R && $("form textarea", R.pop);
  if (!area?.value.trim()) return false;
  area.focus();
  R.pop.animate([0, -6, 6, -3, 0].map((x) => ({ transform: `translateX(${x}px)` })), 240);
  return true;
}

function build() {
  const root = $("#reader");
  const btn = (name, glyph, label) => `<button class="icon" type="button" data-do="${name}" title="${t(label)}" aria-label="${t(label)}">${icon(glyph)}</button>`;
  root.innerHTML = `
    <div class="r-top"><button class="btn text" type="button" data-do="leave">${icon("left")}<span>${t("back")}</span></button>
      <p class="r-title"><b>${esc(R.book.title)}</b><span id="r-chapter"></span></p>
      <div class="r-tools">${btn("contents", "list", "reader.contents")}${btn("notes", "note", "reader.notes")}${btn("settings", "type", "reader.settings")}<button class="icon" type="button" data-do="theme"></button></div></div>
    <div class="stage"><button class="side-btn" type="button" data-do="prev" aria-label="${t("reader.prev")}">${icon("left")}</button>
      <div class="tome" lang="${esc(R.book.language)}"><div class="sheet left"></div><div class="sheet right"></div></div>
      <button class="side-btn" type="button" data-do="next" aria-label="${t("reader.next")}">${icon("right")}</button></div>
    <div class="r-foot"><span id="r-page"></span><input type="range" id="r-scrub" min="0" max="1000" value="0" aria-label="${t("reader.place")}"><span id="r-percent"></span></div>
    <div class="measure" lang="${esc(R.book.language)}" aria-hidden="true"></div>
    <button class="btn main sel" type="button" hidden>${icon("note")}${t("note.write")}</button>
    <div class="pop" hidden></div>
    <div class="veil" hidden></div><aside class="panel" hidden></aside>`;
  root.hidden = false;
  document.documentElement.classList.add("reading");
  Object.assign(R, { stage: $(".stage", root), tome: $(".tome", root), left: $(".sheet.left", root), right: $(".sheet.right", root), bench: $(".measure", root), pop: $(".pop", root), sel: $(".sel", root), panel: $(".panel", root), veil: $(".veil", root) });
  themeButton();
  wire(root);
}

function themeButton() {
  const b = $('[data-do="theme"]');
  if (!b) return;
  const label = t(isDark() ? "theme.toLight" : "theme.toDark");
  b.innerHTML = icon(isDark() ? "sun" : "moon");
  b.title = label;
  b.setAttribute("aria-label", label);
}

// --- layout -----------------------------------------------------------------------------------

function measure() {
  const W = R.stage.clientWidth;
  const H = R.stage.clientHeight;
  const small = W < 640;
  R.spread = W >= 900 && W > H * 1.05;
  R.step = R.spread ? 2 : 1;
  let pw;
  let ph = small ? H - 8 : Math.min(H - 16, 920);
  if (R.spread) {
    pw = Math.min((W - 160) / 2, ph * 0.76, 640);
    ph = Math.min(ph, pw * 1.5);
  } else {
    pw = small ? W - 16 : Math.min(W - 150, 660);
  }
  const padX = small ? 22 : Math.max(36, pw * 0.11);
  const head = small ? 44 : 62;
  const foot = small ? 40 : 56;
  const line = Math.round(R.size * SPACINGS[R.spacing]);
  const cw = Math.floor(pw - padX * 2);
  const ch = Math.floor((ph - head - foot) / line) * line;
  Object.assign(R, { pw: Math.floor(pw), ph: Math.floor(ph), cw, ch });
  const set = (k, v) => $("#reader").style.setProperty(k, v);
  set("--pw", `${R.pw}px`); set("--ph", `${R.ph}px`); set("--cw", `${cw}px`); set("--ch", `${ch}px`);
  set("--px", `${(R.pw - cw) / 2}px`); set("--head", `${head}px`); set("--fs", `${R.size}px`); set("--lh", `${line}px`); set("--gap", `${GAP}px`);
  R.tome.classList.toggle("single", !R.spread);
  const ragged = cw < 400 || R.book.language === "tr";
  R.tome.classList.toggle("ragged", ragged);
  R.bench.classList.toggle("ragged", ragged);
  R.laid.clear();
  R.bench.innerHTML = "";
}

function inline(text) {
  return esc(text).replace(/_([^_]+)_/g, "<em>$1</em>").replaceAll("_", "");
}

// "Chapter I · The Arrival" becomes a small number line above the name
function heading(title) {
  const [number, ...name] = title.split(" · ");
  return name.length ? `<small>${esc(number)}</small>${esc(name.join(" · "))}` : esc(title);
}

async function lay(ch) {
  if (R.laid.has(ch)) return R.laid.get(ch);
  const me = R;
  if (!R.text.has(ch)) R.text.set(ch, api(`/books/${R.id}/chapters/${ch}`));
  let data;
  try {
    data = await R.text.get(ch);
  } catch (err) {
    me.text.delete(ch);
    throw err;
  }
  if (R !== me) throw new Error("unauthorized"); // closed meanwhile; nothing to report
  if (R.laid.has(ch)) return R.laid.get(ch);
  const flow = document.createElement("div");
  flow.className = "flow";
  const para = (p, i) => `<p data-p="${i}"${p.includes("\n") ? ' class="verse"' : p === "* * *" ? ' class="break"' : ""}>${inline(p)}</p>`;
  flow.innerHTML = `<h2>${heading(data.title)}</h2>${data.paragraphs.map(para).join("")}`;
  R.notes.filter((n) => n.chapter === ch && n.quote).forEach((n) => markQuote(flow, n));
  R.bench.append(flow);
  const unit = R.cw + GAP;
  const origin = flow.getBoundingClientRect().left;
  const column = (el) => Math.max(0, Math.floor((el.getClientRects()[0].left - origin + 2) / unit));
  let sum = 0;
  const upTo = data.paragraphs.map((p) => { const here = sum; sum += p.length; return here; });
  const laid = { flow, upTo, count: Math.max(1, Math.round((flow.scrollWidth + GAP) / unit)), paraPage: $$("p", flow).map(column), column };
  R.laid.set(ch, laid);
  return laid;
}

function pageOf(ch, paragraph, noteId) {
  const laid = R.laid.get(ch);
  const mark = noteId && $(`mark[data-n="${noteId}"]`, laid.flow);
  const page = mark ? laid.column(mark) : laid.paraPage[Math.min(paragraph, laid.paraPage.length - 1)] || 0;
  return page - (page % R.step);
}

// The first paragraph that starts on the visible pages (or the one running through them)
function firstParagraph() {
  const pages = R.laid.get(R.at.ch).paraPage;
  const starts = pages.findIndex((p) => p >= R.at.page && p < R.at.page + R.step);
  if (starts >= 0) return starts;
  return Math.max(0, pages.findLastIndex((p) => p < R.at.page));
}

async function relayout() {
  if (!R || R.pop.contains(document.activeElement)) return;
  await settle();
  const keep = firstParagraph();
  measure();
  await lay(R.at.ch);
  R.at.page = pageOf(R.at.ch, keep);
  show();
  save();
}

// --- pages ------------------------------------------------------------------------------------

function face(ch, page, side) {
  const el = document.createElement("div");
  el.className = `page ${side}`;
  const laid = R.laid.get(ch);
  if (!laid || page >= laid.count) return el; // an empty last page
  el.dataset.ch = ch;
  const running = side === "left" && R.spread ? R.book.title : R.chapters[ch].title;
  el.innerHTML = `<div class="running">${page === 0 ? "" : esc(running)}</div><div class="clip"></div><div class="folio">${page + 1}</div>`;
  const flow = laid.flow.cloneNode(true);
  flow.style.transform = `translateX(${-page * (R.cw + GAP)}px)`;
  $(".clip", el).append(flow);
  return el;
}

function faces(at) {
  return R.spread ? [face(at.ch, at.page, "left"), face(at.ch, at.page + 1, "right")] : [null, face(at.ch, at.page, "right")];
}

function show() {
  const [l, r] = faces(R.at);
  R.left.replaceChildren(...(l ? [l] : []));
  R.right.replaceChildren(r);
  const { ch, page } = R.at;
  const { count } = R.laid.get(ch);
  const share = (R.before[ch] + R.laid.get(ch).upTo[firstParagraph()]) / R.total; // same as the server
  R.atEnd = ch === R.chapters.length - 1 && page + R.step >= count;
  $("#r-chapter").textContent = R.chapters[ch].title;
  $("#r-page").textContent = `${page + 1} / ${count}`;
  $("#r-percent").textContent = pct((R.atEnd ? 1 : share) * 100);
  const scrub = $("#r-scrub");
  scrub.value = Math.round((R.atEnd ? 1 : share) * 1000);
  scrub.style.setProperty("--done", `${scrub.value / 10}%`);
  $('[data-do="prev"]').disabled = ch === 0 && page === 0;
  // Have the neighbours ready, so a turn never waits for the network.
  if (ch + 1 < R.chapters.length) lay(ch + 1).catch(() => {});
}

async function neighbour(dir) {
  const { ch, page } = R.at;
  if (dir > 0) {
    if (page + R.step < R.laid.get(ch).count) return { ch, page: page + R.step };
    if (ch + 1 >= R.chapters.length) return null;
    await lay(ch + 1);
    return { ch: ch + 1, page: 0 };
  }
  if (page > 0) return { ch, page: Math.max(0, page - R.step) };
  if (ch === 0) return null;
  const { count } = await lay(ch - 1);
  return { ch: ch - 1, page: Math.floor((count - 1) / R.step) * R.step };
}

async function settle() {
  if (!R?.anim) return;
  R.anim.forEach((a) => a.finish());
  await R.turning;
}

async function turn(dir) {
  if (!R) return;
  closePop();
  await settle();
  const me = R;
  const to = await neighbour(dir);
  if (R !== me) return;
  if (!to) { if (dir > 0) finished(); return; }
  if (!calm()) { R.turning = leafTurn(R.at, to, dir); await R.turning; }
  if (R !== me) return;
  R.at = to;
  show();
  save();
}

function leaf(front, back) {
  const el = document.createElement("div");
  el.className = "leaf";
  const side = (cls, child) => {
    const d = document.createElement("div");
    d.className = `half ${cls}`;
    d.append(child, Object.assign(document.createElement("div"), { className: "shade" }));
    return d;
  };
  el.append(side("front", front), side("back", back || face(null, 0, "left")));
  return el;
}

async function play(el, degrees, duration, easing) {
  const opt = { duration, easing, fill: "both" };
  const shade = [{ opacity: 0 }, { opacity: 1 }, { opacity: 0 }];
  R.anim = [
    el.animate(degrees.map((d) => ({ transform: `rotateY(${d}deg)` })), opt),
    ...$$(".shade", el).map((s) => s.animate(shade, opt)),
  ];
  await Promise.all(R.anim.map((a) => a.finished.catch(() => {})));
}

async function leafTurn(from, to, dir) {
  const [fromL, fromR] = faces(from);
  const [toL, toR] = faces(to);
  const me = R;
  let el;
  if (R.spread) {
    el = dir > 0 ? leaf(fromR, toL) : leaf(toR, fromL);
    R.tome.append(el);
    if (dir > 0) R.right.replaceChildren(toR); else R.left.replaceChildren(toL);
    await play(el, dir > 0 ? [0, -180] : [-180, 0], TURN, "cubic-bezier(.35, .05, .25, 1)");
  } else {
    el = leaf(dir > 0 ? fromR : toR);
    if (dir > 0) R.right.replaceChildren(toR);
    R.tome.append(el);
    await play(el, dir > 0 ? [0, -115] : [-115, 0], TURN * 0.75, "cubic-bezier(.35, .05, .25, 1)");
  }
  me.anim = null;
  if (R === me) requestAnimationFrame(() => el.remove()); // after show() has drawn the new pages
}

// The cover opens to the page where the reader left off.
async function openingAnimation() {
  const [l, r] = faces(R.at);
  if (calm()) return;
  const me = R;
  const front = document.createElement("div");
  front.className = "page board";
  front.innerHTML = cover(R.book);
  const el = leaf(front, l);
  el.classList.add("opening");
  R.right.replaceChildren(r);
  R.left.style.visibility = "hidden";
  R.tome.append(el);
  const shift = R.spread ? "translateX(-25%)" : "translateX(0)"; // a closed book sits in the middle
  R.tome.style.transform = shift;
  R.tome.animate([{ opacity: 0, transform: `${shift} translateY(26px) scale(.95)` }, { opacity: 1, transform: shift }], { duration: 380, easing: "cubic-bezier(.2,.7,.2,1)" });
  await new Promise((done) => { setTimeout(done, 520); });
  if (R !== me) return;
  R.tome.style.transform = "";
  if (R.spread) R.tome.animate([{ transform: shift }, { transform: "translateX(0)" }], { duration: 1050, easing: "cubic-bezier(.4,0,.2,1)" });
  R.turning = play(el, [0, R.spread ? -180 : -115], 1050, "cubic-bezier(.4, 0, .2, 1)");
  await R.turning;
  me.anim = null;
  if (R !== me) return;
  R.left.style.visibility = "";
  requestAnimationFrame(() => el.remove());
}

async function goTo(ch, paragraph, noteId) {
  closePanel();
  closePop();
  await settle();
  const me = R;
  await lay(ch);
  if (R !== me) return;
  jump({ ch, page: pageOf(ch, paragraph || 0, noteId) });
  if (noteId) $$(`.tome mark[data-n="${noteId}"]`).forEach((m) => m.animate([{ outline: "3px solid var(--accent)" }, { outline: "3px solid transparent" }], 1400));
}

function jump(to) {
  R.at = to;
  show();
  if (!calm()) R.tome.animate([{ opacity: 0.2 }, { opacity: 1 }], 260);
  save();
}

async function scrubTo(value) {
  const target = (value / 1000) * R.total;
  let ch = R.before.findLastIndex((b) => b <= target);
  ch = Math.max(0, ch);
  await settle();
  const { count } = await lay(ch);
  const page = Math.min(count - 1, Math.floor(((target - R.before[ch]) / (R.chars[ch] || 1)) * count));
  jump({ ch, page: page - (page % R.step) });
}

function save(now = false) {
  if (!R?.laid.has(R.at.ch)) return;
  const { id } = R;
  const body = { chapter: R.at.ch, paragraph: firstParagraph(), finished: Boolean(R.atEnd) };
  const key = JSON.stringify(body);
  clearTimeout(R.saveTimer);
  if (key === R.saved) return;
  const me = R;
  const send = () => { me.saved = key; me.sending = api(`/books/${id}/position`, { method: "PUT", body, keepalive: now }).catch(() => { me.saved = null; }); };
  if (now) send(); else R.saveTimer = setTimeout(send, 700);
}

function finished() {
  const d = $("#dialog");
  d.innerHTML = `<h2>${t("reader.done")}</h2><p class="soft">${t("reader.doneText")}</p>
    <div class="finish">${stars(R.rating || 0)}</div><form method="dialog" class="row ends"><button class="btn line">${t("close")}</button></form>`;
  d.showModal();
  $(".stars", d).onclick = (e) => {
    const b = e.target.closest("[data-rate]");
    if (!b) return;
    attempt(async () => { await setShelf(R.id, "read", Number(b.dataset.rate)); d.close(); location.hash = "#/recommendations"; });
  };
}

// --- notes ------------------------------------------------------------------------------------

// A quote over several paragraphs is stored with an empty line between them.
function markQuote(root, note) {
  note.quote.split("\n\n").forEach((part, i) => {
    $$(`[data-p="${note.paragraph + i}"]`, root).forEach((p) => {
      const start = p.textContent.indexOf(part);
      if (start < 0) return;
      const end = start + part.length;
      const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
      const nodes = [];
      let offset = 0;
      while (walker.nextNode()) { nodes.push([walker.currentNode, offset]); offset += walker.currentNode.length; }
      nodes.forEach(([node, from]) => {
        const a = Math.max(0, start - from);
        const b = Math.min(node.length, end - from);
        if (a >= b) return;
        const range = document.createRange();
        range.setStart(node, a);
        range.setEnd(node, b);
        const mark = document.createElement("mark");
        mark.dataset.n = note.id;
        range.surroundContents(mark);
      });
    });
  });
}

async function notesChanged() {
  const me = R;
  if (!me) return;
  const notes = await api(`/books/${me.id}/notes`);
  if (R !== me) return;
  R.notes = notes;
  R.laid.forEach(({ flow }, ch) => {
    $$("mark", flow).forEach((m) => m.replaceWith(...m.childNodes));
    flow.normalize();
    R.notes.filter((n) => n.chapter === ch && n.quote).forEach((n) => markQuote(flow, n));
  });
  closePop();
  if (!R.panel.hidden && R.panel.dataset.kind === "notes") notesPanel();
}

function selection() {
  const s = getSelection();
  if (!s.rangeCount || s.isCollapsed) return null;
  const range = s.getRangeAt(0);
  const from = range.startContainer.nodeType === 1 ? range.startContainer : range.startContainer.parentElement;
  const page = from?.closest(".sheet .page");
  if (!page) return null;
  const parts = [];
  let paragraph = null;
  $$("[data-p]", page).forEach((p) => {
    if (!range.intersectsNode(p)) return;
    const r = document.createRange();
    r.selectNodeContents(p);
    if (p.contains(range.startContainer)) r.setStart(range.startContainer, range.startOffset);
    if (p.contains(range.endContainer)) r.setEnd(range.endContainer, range.endOffset);
    const text = r.toString();
    if (!text.trim()) return;
    paragraph ??= Number(p.dataset.p);
    parts.push(text);
  });
  const quote = parts.join("\n\n").trim();
  if (!quote || quote.length > 4000) return null;
  return { quote, paragraph, chapter: Number(page.dataset.ch), rect: range.getBoundingClientRect() };
}

function offerNote() {
  if (!R || !R.pop.hidden) return;
  const s = selection();
  R.picked = s;
  R.sel.hidden = !s;
  if (!s) return;
  const below = touch() || s.rect.top < 120;
  const x = Math.min(Math.max(s.rect.left + s.rect.width / 2, 80), innerWidth - 80);
  R.sel.style.left = `${x}px`;
  R.sel.style.top = `${below ? Math.min(s.rect.bottom + 14, innerHeight - 64) : s.rect.top - 56}px`;
}

function place(rect) {
  // Next to the sentence on a large screen; a sheet at the bottom on a phone (reader.css)
  const { pop } = R;
  pop.hidden = false;
  if (innerWidth < 640) { pop.style.cssText = ""; return; }
  const h = pop.offsetHeight;
  const w = pop.offsetWidth;
  const x = rect ? rect.left + rect.width / 2 - w / 2 : innerWidth / 2 - w / 2;
  let y = rect ? rect.bottom + 14 : innerHeight / 2 - h / 2;
  if (y + h > innerHeight - 12) y = rect && rect.top - h - 14 > 12 ? rect.top - h - 14 : innerHeight - h - 12;
  pop.style.left = `${Math.min(Math.max(12, x), innerWidth - w - 12)}px`;
  pop.style.top = `${Math.max(12, y)}px`;
}

function compose(picked) {
  closePanel();
  R.sel.hidden = true;
  const spot = picked || { quote: null, chapter: R.at.ch, paragraph: firstParagraph(), rect: null };
  if (spot.quote) $$(".sheet .page", R.tome).forEach((page) => markQuote(page, { ...spot, id: "draft" })); // stays visible while typing
  getSelection().removeAllRanges();
  R.pop.innerHTML = `${spot.quote ? `<blockquote>${esc(spot.quote)}</blockquote>` : `<p class="soft small">${esc(R.chapters[spot.chapter].title)}</p>`}
    <form><textarea required maxlength="10000" aria-label="${t("note.write")}" placeholder="${t("book.placeholder")}"></textarea>
      <div class="row between"><span class="lock">${icon("lock")}${t("book.private")}</span>
        <span class="row tight"><button class="btn text" type="button" data-cancel-note>${t("cancel")}</button><button class="btn main" type="submit">${t("book.save")}</button></span></div></form>`;
  place(spot.rect);
  const area = $("textarea", R.pop);
  area.focus({ preventScroll: true });
  area.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); $("form", R.pop).requestSubmit(); } });
  $("[data-cancel-note]", R.pop).onclick = () => closePop();
  $("form", R.pop).onsubmit = (e) => {
    e.preventDefault();
    const text = area.value.trim();
    if (!text) return;
    const { quote, chapter, paragraph } = spot;
    attempt(async () => {
      await api(`/books/${R.id}/notes`, { method: "POST", body: { text, quote, chapter, paragraph } });
      await notesChanged();
      toast(t("note.saved"));
    });
  };
}

function openNote(id, rect) {
  const notes = R.notes.filter((n) => n.id === id);
  if (!notes.length) return;
  R.pop.innerHTML = `<div class="one">${notes.map((n) => noteHtml({ ...n, quote: null })).join("")}</div>`;
  wireNotes($(".one", R.pop), () => R.notes, notesChanged);
  place(rect);
}

function closePop() {
  if (!R) return;
  R.sel.hidden = true;
  if (R.pop.hidden) return;
  R.pop.hidden = true;
  R.pop.innerHTML = "";
  show(); // drops the draft highlight
}

// --- panels -----------------------------------------------------------------------------------

function openPanel(kind, title, html) {
  closePop();
  const { panel, veil } = R;
  panel.dataset.kind = kind;
  panel.innerHTML = `<div class="row between"><h2>${t(title)}</h2><button class="icon" type="button" data-do="close-panel" aria-label="${t("close")}">${icon("close")}</button></div>${html}`;
  panel.hidden = false;
  veil.hidden = false;
}
function closePanel() {
  if (!R) return;
  R.panel.hidden = true;
  R.veil.hidden = true;
}

function contentsPanel() {
  const item = (c, i) => `<button type="button" data-ch="${i}" ${i === R.at.ch ? 'aria-current="true"' : ""}>${esc(c.title)}</button>`;
  openPanel("contents", "reader.contents", `<div class="toc">${R.chapters.map(item).join("")}</div>`);
  $('[aria-current="true"]', R.panel)?.scrollIntoView({ block: "center" });
}

function notesPanel() {
  const placeOf = (n) => (n.chapter ?? 1e6) * 1e6 + (n.paragraph ?? 0);
  const list = [...R.notes].sort((a, b) => placeOf(a) - placeOf(b));
  const one = (n) => noteHtml(n, { place: R.chapters[n.chapter]?.title, jump: n.chapter != null });
  openPanel("notes", "reader.notes", `<button class="btn main" type="button" data-do="page-note">${icon("note")}${t("reader.pageNote")}</button>
    <div class="list">${list.map(one).join("") || `<p class="soft">${t("book.noNotes")}</p>`}</div>`);
  wireNotes($(".list", R.panel), () => R.notes, notesChanged, (n) => attempt(() => goTo(n.chapter, n.paragraph, n.id)));
}

function settingsPop(anchor) {
  if (!R.pop.hidden && $(".settings", R.pop)) { closePop(); return; }
  closePop();
  const choice = (group, value, label, on) => `<button type="button" data-${group}="${value}" aria-pressed="${on}">${label}</button>`;
  const draw = () => {
    R.pop.innerHTML = `<div class="settings">
      <p>${t("reader.size")}</p><div class="sizes"><button class="btn line" type="button" data-size="-1" aria-label="${t("reader.smaller")}" ${R.size === SIZES[0] ? "disabled" : ""}><small>A</small></button><span>${R.size}</span>
        <button class="btn line" type="button" data-size="1" aria-label="${t("reader.larger")}" ${R.size === SIZES.at(-1) ? "disabled" : ""}><big>A</big></button></div>
      <p>${t("reader.spacing")}</p><div class="segment">${Object.keys(SPACINGS).map((s) => choice("spacing", s, t(`reader.${s}`), R.spacing === s)).join("")}</div>
      <p>${t("reader.theme")}</p><div class="segment">${choice("dark", "0", t("reader.light"), !isDark())}${choice("dark", "1", t("reader.dark"), isDark())}</div></div>`;
  };
  draw();
  place(anchor.getBoundingClientRect());
  $(".settings", R.pop).parentElement.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b || !$(".settings", R.pop)) return;
    if (b.dataset.dark) setTheme(b.dataset.dark === "1");
    if (b.dataset.spacing) { R.spacing = b.dataset.spacing; safeSet("aurelia.spacing", R.spacing); }
    if (b.dataset.size) {
      const i = SIZES.indexOf(R.size) + Number(b.dataset.size);
      R.size = SIZES[Math.min(Math.max(i, 0), SIZES.length - 1)];
      safeSet("aurelia.size", R.size);
    }
    draw();
    if (!b.dataset.dark) { document.activeElement?.blur(); attempt(relayout); }
  };
}

// --- input ------------------------------------------------------------------------------------

function wire(root) {
  const { signal } = R.abort;
  const on = (el, type, fn, opt = {}) => el.addEventListener(type, fn, { signal, ...opt });
  const actions = {
    leave,
    prev: () => turn(-1),
    next: () => turn(1),
    contents: contentsPanel,
    notes: notesPanel,
    settings: (b) => settingsPop(b),
    theme: () => setTheme(!isDark()),
    "page-note": () => compose(null),
    "close-panel": closePanel,
  };
  on(root, "click", (e) => {
    const b = e.target.closest("[data-do]");
    if (b) { if (b.dataset.do === "theme" || !writing()) attempt(async () => actions[b.dataset.do](b)); return; }
    const chapter = e.target.closest(".toc [data-ch]");
    if (chapter) { attempt(() => goTo(Number(chapter.dataset.ch), 0)); return; }
    const mark = e.target.closest(".tome mark");
    if (mark && mark.dataset.n !== "draft" && getSelection().isCollapsed) { openNote(Number(mark.dataset.n), mark.getBoundingClientRect()); return; }
    if (e.target.closest(".veil")) closePanel();
  });
  // A click on the page puts a settings or note card away, but never a note being written.
  on(root, "pointerdown", (e) => {
    if (R.pop.hidden || e.target.closest(".pop, [data-do]")) return;
    if (!$("form textarea", R.pop)?.value.trim()) closePop();
  });
  R.sel.onpointerdown = (e) => e.preventDefault(); // keep the selection
  R.sel.onclick = () => compose(R.picked);
  let wait;
  on(document, "selectionchange", () => { clearTimeout(wait); wait = setTimeout(offerNote, 180); });
  on(document, "themechange", themeButton);

  on(document, "keydown", (e) => {
    if ($("#dialog").open) return;
    if (e.key === "Escape") {
      if (writing()) return;
      if (!R.pop.hidden) closePop(); else if (!R.panel.hidden) closePanel(); else leave();
      return;
    }
    if (e.target.closest("input, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
    const dir = { ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 }[e.key] || (e.key === " " && !e.target.closest("button") ? (e.shiftKey ? -1 : 1) : 0);
    if (dir) { e.preventDefault(); attempt(() => turn(dir)); }
    if (e.key.toLowerCase() === "n") { e.preventDefault(); compose(selection()); }
  });

  // Touch: swipe, or tap near an edge
  let down = null;
  on(R.stage, "pointerdown", (e) => { down = e.pointerType === "mouse" ? null : { x: e.clientX, y: e.clientY, at: Date.now() }; });
  on(R.stage, "pointercancel", () => { down = null; });
  on(R.stage, "touchend", (e) => {
    if (!down || !getSelection().isCollapsed || !R.pop.hidden) return;
    const p = e.changedTouches[0];
    const dx = p.clientX - down.x;
    const dy = Math.abs(p.clientY - down.y);
    const quick = Date.now() - down.at < 280;
    down = null;
    if (Math.abs(dx) > 45 && dy < 60) { attempt(() => turn(dx < 0 ? 1 : -1)); return; }
    if (!quick || Math.abs(dx) > 8 || dy > 8 || e.target.closest("mark, button")) return;
    if (p.clientX > innerWidth * 0.72) attempt(() => turn(1));
    if (p.clientX < innerWidth * 0.28) attempt(() => turn(-1));
  });

  // Wheel or trackpad: one page per gesture
  let quiet = 0;
  on(R.stage, "wheel", (e) => {
    const move = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    const fresh = e.timeStamp - quiet > 180 && R.pop.hidden;
    quiet = e.timeStamp;
    if (fresh && Math.abs(move) > 3) attempt(() => turn(move > 0 ? 1 : -1));
  }, { passive: true });

  const scrub = $("#r-scrub");
  on(scrub, "input", () => {
    const target = (scrub.value / 1000) * R.total;
    scrub.style.setProperty("--done", `${scrub.value / 10}%`);
    $("#r-chapter").textContent = R.chapters[Math.max(0, R.before.findLastIndex((b) => b <= target))].title;
    $("#r-percent").textContent = pct(scrub.value / 10);
  });
  on(scrub, "change", () => attempt(() => scrubTo(Number(scrub.value))));
  on(window, "pagehide", () => save(true));

  let resize;
  let first = true;
  R.watch = new ResizeObserver(() => {
    if (first) { first = false; return; }
    clearTimeout(resize);
    resize = setTimeout(() => { if (R?.laid.size) attempt(relayout); }, 160);
  });
  R.watch.observe(R.stage);
}

