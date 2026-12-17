// Aurelia web front end: recommendations, shelf, and the book page with notes and its reader.
// No framework and no third-party requests: only our own files and our own API.

import { cover } from "./covers.js";
import { GENRES_TR } from "./i18n.js";
import { closeReader, openReader } from "./reader.js";
import {
  $, $$, api, attempt, esc, icon, isDark, noteHtml, pct, safeGet, safeSet, session, setShelf, setTheme, stars, state, t, toast, wireNotes,
} from "./ui.js";

function logout() {
  state.token = null;
  safeSet("aurelia.token", null);
  if (location.hash === "#/login") route(); else location.hash = "#/login";
}
session.onExpired = logout;

// A question with a clear way out, used before anything that cannot be undone
function ask(title, text, action) {
  const d = $("#dialog");
  d.innerHTML = `<h2>${esc(title)}</h2><p class="soft">${esc(text)}</p>
    <form method="dialog" class="row ends"><button class="btn line" value="no">${t("cancel")}</button>
      <button class="btn line danger" value="yes">${esc(action)}</button></form>`;
  d.showModal();
  // Listen to this question's own answer, not to "close": the dialog that was open before this
  // one sends its close event late, and it would be taken for a "no".
  return new Promise((done) => {
    $("form", d).addEventListener("submit", (e) => done(e.submitter?.value === "yes"));
    d.addEventListener("cancel", () => done(false), { once: true });
  });
}

// --- pieces of a screen -----------------------------------------------------------------------

const meta = (b) => [b.author, b.year, b.language.toUpperCase()].filter(Boolean).map(esc).join(" · ");
const genreName = (g) => (state.lang === "tr" ? GENRES_TR[g] || g : g);
const tags = (book) => [...new Set(book.genres.flatMap((g) => g.split(", ")))].slice(0, 6).map((g) => `<span>${esc(genreName(g))}</span>`).join("");
const percent = (item) => Math.round((item.progress || 0) * 100);
const bar = (item) => `<div class="bar" role="progressbar" aria-label="${t("reader.place")}" aria-valuenow="${percent(item)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${Math.max(2, percent(item))}%"></i></div>`;

const coverLink = (book) => cover(book, {
  tag: "a",
  attrs: `href="#/book/${book.id}" data-cover aria-label="${esc(book.title)}, ${esc(book.author)}"`,
  badge: book.readable ? `<span class="free" title="${t("readable")}">${icon("book")}</span>` : "",
});

const card = (book, below = "") => `<article class="book" data-id="${book.id}">${coverLink(book)}
  <div><h3><a href="#/book/${book.id}" tabindex="-1">${esc(book.title)}</a></h3><p class="soft small">${esc(book.author)}</p></div>${below}</article>`;

// --- header -----------------------------------------------------------------------------------

function renderNav(hash) {
  const items = [["#/recommendations", "spark", "nav.recs"], ["#/shelf", "shelf", "nav.shelf"]];
  const nav = $("#nav");
  nav.hidden = !state.token;
  nav.innerHTML = items.map(([href, name, label]) => `<a href="${href}" ${hash.startsWith(href) ? 'aria-current="page"' : ""}>${icon(name)}${t(label)}</a>`).join("");
}

function renderTools() {
  const label = t(isDark() ? "theme.toLight" : "theme.toDark");
  $("#tools").innerHTML = `
    <button class="icon" id="theme" type="button" title="${label}" aria-label="${label}">${icon(isDark() ? "sun" : "moon")}</button>
    <button class="icon lang" id="lang" type="button" aria-label="${state.lang === "tr" ? "English" : "Türkçe"}">${state.lang === "tr" ? "EN" : "TR"}</button>
    ${state.token ? `<button class="icon" id="account" type="button" title="${t("nav.account")}" aria-label="${t("nav.account")}">${icon("user")}</button>` : ""}`;
  $("#theme").onclick = () => setTheme(!isDark());
  $("#lang").onclick = () => {
    state.lang = state.lang === "tr" ? "en" : "tr";
    safeSet("aurelia.lang", state.lang);
    route();
  };
  if (state.token) $("#account").onclick = accountDialog;
}

function renderSearch() {
  const box = $("#search");
  box.hidden = !state.token;
  box.innerHTML = `${icon("search")}<input type="search" placeholder="${t("nav.search")}" aria-label="${t("nav.search")}" autocomplete="off"><div class="results" hidden></div>`;
  const input = $("input", box);
  const list = $(".results", box);
  let timer;
  let hot = -1;
  const close = () => { list.hidden = true; hot = -1; };
  const result = (b) => `<a href="#/book/${b.id}">${cover(b)}<span><b>${esc(b.title)}</b><span class="soft small">${meta(b)}</span></span></a>`;

  async function search() {
    const q = input.value.trim();
    if (q.length < 2) { close(); return; }
    const found = await api(`/books?q=${encodeURIComponent(q)}&limit=8`);
    if (q !== input.value.trim()) return; // a newer search is on its way
    list.innerHTML = found.map(result).join("") || `<p class="soft">${t("search.empty")}</p>`;
    hot = -1;
    list.hidden = false;
  }
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => attempt(search), 220); });
  input.addEventListener("keydown", (e) => {
    const links = $$("a", list);
    if (e.key === "Escape") { close(); input.value = ""; return; }
    if (e.key === "Enter" && links.length) { e.preventDefault(); links[Math.max(0, hot)].click(); return; }
    if (!links.length || !["ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    hot = (hot + (e.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
    links.forEach((a, i) => a.classList.toggle("hot", i === hot));
  });
  list.addEventListener("click", (e) => { if (e.target.closest("a")) { close(); input.value = ""; input.blur(); } });
  box.addEventListener("focusout", (e) => { if (!box.contains(e.relatedTarget)) setTimeout(close, 150); });
}

function accountDialog() {
  const d = $("#dialog");
  d.innerHTML = `<h2>${t("privacy.title")}</h2><p class="soft">${t("privacy.text")}</p>
    <div class="stack">
      <button class="btn line" id="export">${icon("down")}${t("privacy.export")}</button>
      <button class="btn line" id="logout">${icon("out")}${t("logout")}</button>
      <button class="btn line danger" id="del-notes">${icon("trash")}${t("privacy.deleteNotes")}</button>
      <button class="btn line danger" id="del-account">${icon("trash")}${t("privacy.deleteAccount")}</button>
      <form method="dialog"><button class="btn text">${t("close")}</button></form>
    </div>`;
  d.showModal();
  const confirmed = async (title, text, run) => { d.close(); if (await ask(t(title), t(text), t(title))) await attempt(run); };
  $("#export").onclick = () => attempt(async () => {
    const data = JSON.stringify(await api("/me/export"), null, 2);
    const url = URL.createObjectURL(new Blob([data], { type: "application/json" }));
    Object.assign(document.createElement("a"), { href: url, download: "aurelia-export.json" }).click();
    URL.revokeObjectURL(url);
  });
  $("#logout").onclick = () => { d.close(); logout(); };
  $("#del-notes").onclick = () => confirmed("privacy.deleteNotes", "privacy.confirmNotes", async () => {
    await api("/notes", { method: "DELETE" });
    toast(t("privacy.notesDeleted"));
    route({ quiet: true });
  });
  $("#del-account").onclick = () => confirmed("privacy.deleteAccount", "privacy.confirmAccount", async () => {
    await api("/me", { method: "DELETE" });
    logout();
  });
}

// --- sign in ----------------------------------------------------------------------------------

const FAN = [["Dracula", "Bram Stoker"], ["Seçme Hikâyeler", "Ömer Seyfettin"], ["Jane Eyre", "Charlotte Brontë"], ["Frankenstein", "Mary Shelley"], ["Moby-Dick", "Herman Melville"]];

function renderLogin(view) {
  view.innerHTML = `<div class="login"><div>
      <h1>${t("login.title")}</h1><p class="lead">${t("login.lead")}</p>
      <form id="login-form">
        <label>${t("login.username")}<input name="username" autocomplete="username" autocapitalize="none" spellcheck="false" required minlength="3" maxlength="64" pattern="[A-Za-z0-9_.\\-]+" aria-describedby="username-hint"><small id="username-hint">${t("login.usernameHint")}</small></label>
        <label>${t("login.password")}<input name="password" type="password" autocomplete="current-password" required minlength="8"></label>
        <p class="error" id="login-error" role="alert"></p>
        <div class="row"><button class="btn main" type="submit" data-action="login">${t("login.signin")}</button>
          <button class="btn line" type="submit" data-action="register">${t("login.register")}</button></div>
        <p class="lock top-align">${icon("lock")}<span>${t("login.privacy")}</span></p>
      </form></div>
    <div class="fan" aria-hidden="true">${FAN.map(([title, author], i) => cover({ title, author }, { style: `--n:${i}` })).join("")}</div></div>`;
  const form = $("#login-form");
  // Show our own sentence instead of the browser's generic "match the requested format".
  const user = form.elements.username;
  user.addEventListener("input", () => user.setCustomValidity(""));
  user.addEventListener("invalid", () => {
    if (user.validity.patternMismatch || user.validity.tooShort) user.setCustomValidity(t("err.username"));
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const action = e.submitter?.dataset.action || "login";
    try {
      const body = Object.fromEntries(new FormData(form));
      const { access_token: token } = await api(`/auth/${action}`, { method: "POST", body });
      state.token = token;
      safeSet("aurelia.token", token);
      if (location.hash === "#/recommendations") route(); else location.hash = "#/recommendations";
    } catch (err) {
      $("#login-error").textContent = err.message;
    }
  });
}

// --- recommendations --------------------------------------------------------------------------

function continueCard(shelf) {
  const open = shelf.filter((s) => s.last_read_at && s.progress < 1 && s.book.readable);
  const item = open.sort((a, b) => b.last_read_at.localeCompare(a.last_read_at))[0];
  if (!item) return "";
  return `<section class="continue">${coverLink(item.book)}
    <div><p class="soft small">${t("cont.title")}</p><h2>${esc(item.book.title)}</h2><p class="soft">${esc(item.book.author)}</p>
      ${bar(item)}<p class="soft small">${pct(percent(item))}</p></div>
    <a class="btn main" href="#/read/${item.book.id}">${icon("book")}${t("cont.button")}</a></section>`;
}

// Every screen gets live(): false when the reader has already moved on, so a slow answer for an
// earlier screen never replaces the current one.

async function renderRecommendations(view, live) {
  const [data, shelf, free] = await Promise.all([
    api(`/recommendations?system=H2&use_notes=${state.useNotes}&k=12`), api("/shelf"), api("/books?readable=true&limit=40"),
  ]);
  if (!live()) return;
  const action = (name, label, glyph) => `<button class="icon" type="button" data-${name} title="${t(label)}" aria-label="${t(label)}">${icon(glyph)}</button>`;
  const acts = `<div class="acts">${action("like", "recs.like", "heart")}${action("add", "shelf.add", "mark")}</div>`;
  const why = (r) => (r.because ? `<p class="why">${t("recs.because")} ${esc(r.because)}</p>` : "");
  view.innerHTML = `${continueCard(shelf)}
    <section><div class="head row between"><h1>${t("recs.title")}</h1>
        <label class="switch"><input type="checkbox" role="switch" id="use-notes" ${state.useNotes ? "checked" : ""}>${t("recs.notes")}</label></div>
      ${data.cold_start ? `<p class="note-box">${t("recs.cold")}</p>` : ""}
      <div class="grid" id="recs">${data.items.map((r) => card(r.book, why(r) + acts)).join("") || `<p class="soft">${t("recs.empty")}</p>`}</div></section>
    ${free.length ? `<section><div class="head"><h2>${t("free.title")}</h2><p>${t("free.text")}</p></div>
      <div class="strip" tabindex="0" role="group" aria-label="${t("free.title")}">${free.map((b) => card(b)).join("")}</div></section>` : ""}`;
  $("#use-notes").addEventListener("change", (e) => { state.useNotes = e.target.checked; route({ quiet: true }); });
  $("#recs").addEventListener("click", (e) => {
    const like = e.target.closest("[data-like]");
    if (!like && !e.target.closest("[data-add]")) return;
    const box = e.target.closest(".book");
    const id = box.dataset.id;
    attempt(async () => {
      await setShelf(id, like ? "read" : "want", like ? 5 : null);
      box.classList.add("gone");
      const undo = async () => { await api(`/shelf/${id}`, { method: "DELETE" }); route({ quiet: true }); };
      toast(t(like ? "recs.liked" : "recs.added"), { label: t("undo"), run: undo });
      setTimeout(() => { if (box.isConnected) route({ quiet: true }); }, 280);
    });
  });
}

// --- shelf ------------------------------------------------------------------------------------

async function renderShelf(view, live) {
  const shelf = await api("/shelf");
  if (!live()) return;
  const tabs = ["all", "reading", "want", "read"];
  const inTab = (tab) => shelf.filter((s) => tab === "all" || s.status === tab);
  const below = (s) => {
    if (s.status === "want") return `<p class="soft small">${t("status.want")}</p>`;
    if (s.status === "reading") return s.progress == null ? `<p class="soft small">${t("status.reading")}</p>` : `<div>${bar(s)}<p class="soft small gap">${pct(percent(s))}</p></div>`;
    return stars(s.rating || 0);
  };
  view.innerHTML = `<section><div class="head row between"><h1>${t("shelf.title")}</h1><div class="segment" id="tabs"></div></div>
    <div class="grid" id="shelf"></div><p class="soft" id="none"></p></section>`;
  const draw = () => {
    const items = inTab(state.shelfTab);
    $("#tabs").innerHTML = tabs.map((tab) => `<button type="button" data-tab="${tab}" aria-pressed="${tab === state.shelfTab}">${t(`status.${tab}`)} <span class="count">${inTab(tab).length}</span></button>`).join("");
    $("#shelf").innerHTML = items.map((s) => card(s.book, below(s))).join("");
    $("#none").textContent = items.length ? "" : t(shelf.length ? "shelf.emptyTab" : "shelf.empty");
  };
  draw();
  $("#tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) { state.shelfTab = b.dataset.tab; draw(); }
  });
  $("#shelf").addEventListener("click", (e) => {
    const star = e.target.closest("[data-rate]");
    if (!star) return;
    const item = shelf.find((s) => s.book.id === Number(star.closest(".book").dataset.id));
    attempt(async () => { Object.assign(item, await setShelf(item.book.id, "read", Number(star.dataset.rate))); draw(); });
  });
}

// --- book page --------------------------------------------------------------------------------

async function renderBook(view, live, id) {
  const [book, firstNotes, shelf] = await Promise.all([api(`/books/${id}`), api(`/books/${id}/notes`), api("/shelf")]);
  const contents = book.readable ? await api(`/books/${id}/contents`) : null;
  if (!live()) return;
  let notes = firstNotes;
  const mine = shelf.find((s) => s.book.id === book.id);
  let readLabel = t("book.read");
  if (mine?.last_read_at) readLabel = mine.progress >= 1 ? t("book.again") : `${t("book.continue")} (${pct(percent(mine))})`;
  document.title = `${book.title} · Aurelia`;
  const status = (s) => `<button type="button" data-status="${s}" aria-pressed="${mine?.status === s}">${t(`status.${s}`)}</button>`;
  view.innerHTML = `
    <button class="btn text crumb" type="button" id="back">${icon("left")}${t("back")}</button>
    <section class="detail">
      ${cover(book, { style: "view-transition-name:cover" })}
      <div class="info">
        <div><h1>${esc(book.title)}</h1><p class="soft gap">${meta(book)}</p></div>
        <div class="tags">${tags(book)}</div>
      </div>
      <div class="info rest">
        ${book.description ? `<p class="desc">${esc(book.description)}</p>` : ""}
        ${book.readable ? `<a class="btn main" href="#/read/${book.id}">${icon("book")}${readLabel}</a>` : `<p class="soft small">${t("book.noText")}</p>`}
        <div class="row"><div class="segment" id="status">${["want", "reading", "read"].map(status).join("")}</div>
          ${mine ? `<button class="btn text" type="button" id="remove">${t("book.remove")}</button>` : ""}</div>
        <div class="row"><span class="soft">${t("book.rating")}</span>${stars(mine?.rating || 0)}</div>
        ${contents ? `<p class="soft small">${t("book.source")} <a href="${esc(contents.source_url)}" target="_blank" rel="noopener noreferrer">${esc(contents.source)}</a></p>` : ""}
      </div>
    </section>
    <section class="notes"><div class="row between"><h2>${t("book.notes")}</h2><span class="lock">${icon("lock")}${t("book.private")}</span></div>
      <form id="note-form" class="composer"><textarea name="text" required maxlength="10000" aria-label="${t("book.notes")}" placeholder="${t("book.placeholder")}"></textarea>
        <button class="btn main" type="submit">${t("book.save")}</button></form>
      <div id="notes"></div></section>`;

  const draw = () => {
    const one = (n) => noteHtml(n, { place: contents?.chapters[n.chapter]?.title, jump: book.readable && n.chapter != null });
    $("#notes").innerHTML = notes.map(one).join("") || `<p class="soft">${t("book.noNotes")}</p>`;
  };
  const reload = async () => { notes = await api(`/books/${id}/notes`); if ($("#notes")) draw(); };
  const again = () => route({ quiet: true });
  draw();
  wireNotes($("#notes"), () => notes, reload, (n) => { location.hash = `#/read/${book.id}/${n.chapter}/${n.paragraph ?? 0}/${n.id}`; });
  $("#back").onclick = () => { if (steps > 0) history.back(); else location.hash = "#/recommendations"; };
  $("#status").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) attempt(async () => { await setShelf(book.id, b.dataset.status, mine?.rating ?? null); again(); });
  });
  $(".detail .stars").addEventListener("click", (e) => {
    const b = e.target.closest("[data-rate]");
    if (b) attempt(async () => { await setShelf(book.id, "read", Number(b.dataset.rate)); again(); });
  });
  if (mine) $("#remove").onclick = () => attempt(async () => { await api(`/shelf/${book.id}`, { method: "DELETE" }); again(); });
  $("#note-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.target;
    const text = form.elements.text.value.trim();
    if (!text) return;
    attempt(async () => {
      await api(`/books/${book.id}/notes`, { method: "POST", body: { text } });
      form.reset();
      await reload();
      toast(t("note.saved"));
    });
  });
}

// --- router -----------------------------------------------------------------------------------

const SKELETON = `<div class="skel h"></div><div class="grid">${'<div class="skel c"></div>'.repeat(10)}</div>`;
let steps = 0; // moves made inside the app, so "back" never leaves it
let shown = ""; // the screen that is on the page now
let latest = 0;

async function route({ quiet = false } = {}) {
  latest += 1;
  const me = latest;
  const live = () => me === latest;
  const view = $("#view");
  const hash = location.hash || "#/recommendations";
  document.documentElement.lang = state.lang;
  document.title = "Aurelia";
  renderTools();
  renderNav(hash);

  // #/read/<book>[/<chapter>/<paragraph>[/<note>]]
  const read = state.token && hash.match(/^#\/read\/(\d+)(?:\/(\d+)\/(\d+)(?:\/(\d+))?)?/);
  if (read) {
    const [id, chapter, paragraph, note] = read.slice(1).map((x) => (x == null ? null : Number(x)));
    const ok = await attempt(async () => { await openReader(id, chapter == null ? null : { chapter, paragraph, note }, steps > 0 ? shown : ""); return true; });
    if (!ok && live() && state.token) location.replace(`#/book/${id}`);
    return;
  }
  const fromReader = closeReader();
  if (!quiet) renderSearch();
  if (!state.token) { shown = ""; renderLogin(view); return; }

  const same = shown === hash && !fromReader;
  const loading = same ? null : setTimeout(() => { if (live()) view.innerHTML = SKELETON; }, 250);
  const paint = async () => {
    try {
      // Show the place just stored, but never wait long for it
      if (fromReader) await Promise.race([fromReader, new Promise((r) => { setTimeout(r, 1500); })]);
      const book = hash.match(/^#\/book\/(\d+)/);
      if (book) await renderBook(view, live, book[1]);
      else if (hash.startsWith("#/shelf")) await renderShelf(view, live);
      else await renderRecommendations(view, live);
    } catch (err) {
      if (err.message === "unauthorized" || !live()) return;
      view.innerHTML = `<p class="error">${esc(err.message)}</p><button class="btn line retry" type="button">${t("err.retry")}</button>`;
      $(".retry", view).onclick = () => route();
    } finally {
      clearTimeout(loading);
    }
    if (!live()) return;
    if (!same) window.scrollTo(0, 0);
    shown = hash;
  };
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (document.startViewTransition && !same && !still && !document.hidden) {
    const change = document.startViewTransition(paint);
    change.ready.catch(() => {}); // skipped when the reader moves on quickly
    change.finished.catch(() => {});
    await change.updateCallbackDone.catch(() => {});
  } else {
    await paint();
  }
}

// The clicked cover grows into the cover of the book page.
document.addEventListener("click", (e) => {
  const box = e.target.closest(".book, .continue");
  if (!box || !e.target.closest('a[href^="#/book/"]')) return;
  $$("[data-cover]").forEach((c) => { c.style.viewTransitionName = ""; });
  $("[data-cover]", box).style.viewTransitionName = "cover";
});
document.addEventListener("themechange", renderTools);
window.addEventListener("hashchange", () => { steps += 1; route(); });
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => { if (!safeGet("aurelia.theme")) setTheme(e.matches, false); });
setTheme(isDark(), false);
route();
