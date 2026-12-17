// Shared pieces: state, API calls, icons, theme, toast, stars and note lists.

import { esc } from "./covers.js";
import { I18N } from "./i18n.js";

export { esc };
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function safeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
export function safeSet(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } }

export const state = { lang: safeGet("aurelia.lang") || "tr", token: safeGet("aurelia.token"), useNotes: true, shelfTab: "all" };
export const t = (key) => I18N[state.lang][key] ?? key;

export const pct = (n) => (state.lang === "tr" ? `%${Math.round(n)}` : `${Math.round(n)}%`);

const PATHS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.8-3.8"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.500v2M12 19.500v2M2.5 12h2M19.5 12h2M5.3 5.300l1.4 1.400M17.3 17.300l1.4 1.400M5.3 18.700l1.4-1.400M17.3 6.700l1.4-1.4"/>',
  moon: '<path d="M20 14.200A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.200z"/>',
  user: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.8 20c.9-3.7 3.7-5.6 7.2-5.600s6.3 1.9 7.2 5.6"/>',
  book: '<path d="M12 6.500C10 5 7 4.5 3.5 4.500V18c3.5 0 6.5.5 8.5 2 2-1.5 5-2 8.5-2V4.500c-3.5 0-6.5.5-8.5 2zM12 6.500V20"/>',
  shelf: '<path d="M5 4v16M9.5 4v16M14 5l4.5 14.500M3 20.500h18"/>',
  spark: '<path d="M12 3.5 14 10l6.5 2-6.5 2-2 6.5-2-6.5-6.5-2 6.5-2z"/>',
  mark: '<path d="M6.5 4h11v16.500L12 16.300l-5.5 4.200z"/>',
  heart: '<path d="M12 20S4 15.2 4 9.300A4.3 4.3 0 0 1 12 7a4.3 4.3 0 0 1 8 2.300C20 15.2 12 20 12 20z"/>',
  lock: '<rect x="5" y="10.5" width="14" height="9.5" rx="2"/><path d="M8.5 10.500V8a3.5 3.5 0 0 1 7 0v2.5"/>',
  left: '<path d="m14.5 5-7 7 7 7"/>',
  right: '<path d="m9.5 5 7 7-7 7"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  list: '<path d="M8.5 6.500H20M8.5 12H20M8.5 17.500H20M4 6.500h.01M4 12h.01M4 17.500h.01"/>',
  note: '<path d="m4.5 19.5 1-4L16.7 4.300a1.8 1.8 0 0 1 2.6 0l.4.4a1.8 1.8 0 0 1 0 2.600L8.5 18.500z"/>',
  type: '<path d="m3.5 18 5-12 5 12M5.2 14h6.600M15 18l3-7.5 3 7.500M16 15.500h4"/>',
  down: '<path d="M12 4v11M7.5 11l4.5 4.5 4.5-4.500M5 19.500h14"/>',
  trash: '<path d="M5 7h14M10 7V4.500h4V7M7 7l.8 12.500h8.400L17 7"/>',
  out: '<path d="M14 4.500H5.500v15H14M10.5 12H20M16.5 8.5 20 12l-3.5 3.5"/>',
};
export const icon = (name) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${PATHS[name]}</svg>`;

// --- API --------------------------------------------------------------------------------------

export const session = { onExpired: () => {} };

export async function api(path, { method = "GET", body, keepalive = false } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  let res;
  try {
    res = await fetch(`/api${path}`, { method, headers, keepalive, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error(t("err.network"));
  }
  if (res.status === 401 && path !== "/auth/login") { session.onExpired(); throw new Error("unauthorized"); }
  if (!res.ok) {
    const problem = await res.json().catch(() => ({}));
    throw new Error(errorMessage(res.status, problem.detail));
  }
  return res.status === 204 ? null : res.json();
}

// Turn API errors into a sentence the reader can act on, in the current language.
const KNOWN_ERRORS = {
  "username taken": "err.taken", "wrong username or password": "err.credentials",
  "book not found": "err.book", "no text for this book": "err.noText", "note not found": "err.note",
};
function errorMessage(status, detail) {
  if (typeof detail === "string") return KNOWN_ERRORS[detail] ? t(KNOWN_ERRORS[detail]) : detail;
  if (status === 422 && Array.isArray(detail)) {
    const fields = detail.map((d) => (d.loc || []).at(-1));
    if (fields.includes("username")) return t("err.username");
    if (fields.includes("password")) return t("err.password");
    return t("err.invalid");
  }
  return `${t("err.server")} (${status})`;
}

export const setShelf = (id, status, rating = null) => api(`/shelf/${id}`, { method: "PUT", body: { status, rating } });

// --- feedback ---------------------------------------------------------------------------------

let toastTimer;
export function toast(message, action) {
  const el = $("#toast");
  el.innerHTML = `<span>${esc(message)}</span>${action ? `<button type="button">${esc(action.label)}</button>` : ""}`;
  if (action) $("button", el).onclick = () => { el.classList.remove("show"); attempt(action.run); };
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), action ? 7000 : 2600);
}

// Run something that may fail and tell the reader if it does.
export async function attempt(fn) {
  try {
    return await fn();
  } catch (err) {
    if (err.message !== "unauthorized") toast(err.message);
    return undefined;
  }
}

// --- theme ------------------------------------------------------------------------------------

export const isDark = () => document.documentElement.dataset.theme === "dark";
export function setTheme(dark, save = true) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $('meta[name="theme-color"]').content = dark ? "#171614" : "#f6f6f3";
  if (save) safeSet("aurelia.theme", dark ? "dark" : "light");
  document.dispatchEvent(new Event("themechange"));
}

// --- stars and notes --------------------------------------------------------------------------

const STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 2.8 2.8 5.9 6.4.9-4.7 4.5 1.2 6.4-5.7-3.1-5.7 3.1 1.2-6.4-4.7-4.5 6.4-.9z"/></svg>';
export function stars(rating = 0) {
  const one = (n) => `<button type="button" data-rate="${n}" class="${rating >= n ? "on" : ""}" aria-label="${n} ${t("book.rate")}" aria-pressed="${rating === n}">${STAR}</button>`;
  return `<span class="stars" role="group" aria-label="${t("book.rating")}">${[1, 2, 3, 4, 5].map(one).join("")}</span>`;
}

// One note, used on the book page and in the reader
export function noteHtml(note, { place = "", jump = false } = {}) {
  const when = new Date(note.updated_at).toLocaleDateString(state.lang, { day: "numeric", month: "long", year: "numeric" });
  return `<article class="note" data-note="${note.id}">
    ${note.quote ? `<blockquote>${esc(note.quote)}</blockquote>` : ""}<div class="text">${esc(note.text)}</div>
    <footer><span class="when">${when}${place ? ` · ${esc(place)}` : ""}</span>
      ${jump ? `<button class="btn text" type="button" data-jump>${t("book.show")}</button>` : ""}
      <button class="btn text" type="button" data-edit>${t("book.edit")}</button>
      <button class="btn text danger" type="button" data-del>${t("book.delete")}</button></footer></article>`;
}

// Edit and delete for any list of notes. A delete is immediate (the vector goes too); undo writes
// the note again.
export function wireNotes(root, getNotes, changed, onJump) {
  root.addEventListener("click", (e) => {
    const box = e.target.closest("[data-note]");
    const note = box && getNotes().find((n) => n.id === Number(box.dataset.note));
    if (!note) return;
    const hit = (name) => e.target.closest(`[data-${name}]`);
    if (hit("jump")) onJump?.(note);
    if (hit("cancel")) attempt(changed);
    if (hit("del")) attempt(() => deleteNote(note, changed));
    if (hit("edit")) {
      $(".text", box).outerHTML = `<textarea aria-label="${t("book.edit")}">${esc(note.text)}</textarea>`;
      $("footer", box).innerHTML = `<button class="btn main" type="button" data-save>${t("book.update")}</button><button class="btn text" type="button" data-cancel>${t("cancel")}</button>`;
      $("textarea", box).focus();
    }
    if (hit("save")) {
      const text = $("textarea", box).value.trim();
      if (text) attempt(async () => { await api(`/notes/${note.id}`, { method: "PATCH", body: { text } }); await changed(); });
    }
  });
}

async function deleteNote(note, changed) {
  await api(`/notes/${note.id}`, { method: "DELETE" });
  await changed();
  const { text, quote, chapter, paragraph } = note;
  const run = async () => {
    await api(`/books/${note.book_id}/notes`, { method: "POST", body: { text, quote, chapter, paragraph } });
    await changed();
  };
  toast(t("note.deleted"), { label: t("undo"), run });
}
