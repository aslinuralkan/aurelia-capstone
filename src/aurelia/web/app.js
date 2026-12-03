// Aurelia web front end: three screens (recommendations, shelf, book page with notes).
// No framework and no third-party scripts, so nothing leaves the page except calls to our API.

const I18N = {
  tr: {
    "nav.recs": "Öneriler", "nav.shelf": "Rafım",
    "login.title": "Aurelia'ya hoş geldin",
    "login.privacy": "Notların yalnızca sana aittir: kimseyle paylaşılmaz, istediğin an dışa aktarabilir veya silebilirsin.",
    "login.username": "Kullanıcı adı", "login.password": "Şifre (en az 8 karakter)",
    "login.signin": "Giriş yap", "login.register": "Hesap oluştur",
    "login.usernameHint": "3–64 karakter: harf, rakam, nokta, alt çizgi veya tire. E-posta adresi kullanma; e-postanı istemiyoruz.",
    "err.username": "Kullanıcı adı 3–64 karakter olmalı ve yalnızca harf, rakam, nokta (.), alt çizgi (_) veya tire (-) içermeli. @ işareti kullanılamaz.",
    "err.password": "Şifre en az 8 karakter olmalı.",
    "err.invalid": "Girdiğin bilgilerden biri geçersiz.",
    "err.taken": "Bu kullanıcı adı alınmış. Başka bir ad dene ya da giriş yap.",
    "err.credentials": "Kullanıcı adı veya şifre yanlış.",
    "err.network": "Sunucuya ulaşılamadı. Bağlantını kontrol edip tekrar dene.",
    "recs.title": "Sana önerilenler", "recs.cold": "Henüz beğendiğin bir kitap yok. Rafına birkaç kitap ekleyip puan ver ya da not yaz; öneriler hemen kişiselleşir.",
    "recs.because": "Şuna benzediği için:", "recs.notes": "Notlarımı kullan", "recs.empty": "Gösterilecek öneri yok.",
    "shelf.title": "Rafım", "shelf.search": "Kitap ara (başlık veya yazar)", "shelf.add": "Rafa ekle",
    "shelf.empty": "Rafın boş. Yukarıdan bir kitap ara.", "shelf.rating": "Puan",
    "privacy.title": "Gizlilik", "privacy.text": "Notların ve onlardan üretilen vektörler kişisel veri sayılır. Bir notu silmek vektörünü de siler.",
    "privacy.export": "Verilerimi indir (JSON)", "privacy.deleteNotes": "Tüm notlarımı sil", "privacy.deleteAccount": "Hesabımı sil",
    "privacy.confirmNotes": "Tüm notların ve vektörleri kalıcı olarak silinecek. Emin misin?",
    "privacy.confirmAccount": "Hesabın, rafın ve tüm notların kalıcı olarak silinecek. Emin misin?",
    "book.notes": "Notlarım", "book.private": "🔒 Yalnızca sen görebilirsin",
    "book.placeholder": "Okurken aklından geçenler: beğendiğin bir cümle, bir soru, katılmadığın bir şey…",
    "book.save": "Notu kaydet", "book.delete": "Sil", "book.edit": "Düzenle", "book.update": "Güncelle",
    "book.addShelf": "Rafa ekle", "book.remove": "Raftan çıkar", "book.noNotes": "Bu kitap için henüz not yok.",
    "logout": "Çıkış",
  },
  en: {
    "nav.recs": "For you", "nav.shelf": "My shelf",
    "login.title": "Welcome to Aurelia",
    "login.privacy": "Your notes are yours: never shared, and you can export or delete them at any time.",
    "login.username": "Username", "login.password": "Password (at least 8 characters)",
    "login.signin": "Sign in", "login.register": "Create account",
    "login.usernameHint": "3–64 characters: letters, digits, dot, underscore or hyphen. Not an e-mail address; we do not ask for your e-mail.",
    "err.username": "The username must be 3–64 characters of letters, digits, dot (.), underscore (_) or hyphen (-). The @ sign is not allowed.",
    "err.password": "The password must be at least 8 characters.",
    "err.invalid": "Something you entered is not valid.",
    "err.taken": "This username is taken. Try another one, or sign in.",
    "err.credentials": "Wrong username or password.",
    "err.network": "Could not reach the server. Check your connection and try again.",
    "recs.title": "Recommended for you", "recs.cold": "You have not liked any books yet. Add a few to your shelf, rate them or write a note, and your picks get personal right away.",
    "recs.because": "Because you liked", "recs.notes": "Use my notes", "recs.empty": "No recommendations to show.",
    "shelf.title": "My shelf", "shelf.search": "Search books (title or author)", "shelf.add": "Add to shelf",
    "shelf.empty": "Your shelf is empty. Search for a book above.", "shelf.rating": "Rating",
    "privacy.title": "Privacy", "privacy.text": "Your notes and the vectors made from them are personal data. Deleting a note deletes its vector too.",
    "privacy.export": "Download my data (JSON)", "privacy.deleteNotes": "Delete all my notes", "privacy.deleteAccount": "Delete my account",
    "privacy.confirmNotes": "All your notes and their vectors will be deleted permanently. Are you sure?",
    "privacy.confirmAccount": "Your account, shelf and all notes will be deleted permanently. Are you sure?",
    "book.notes": "My notes", "book.private": "🔒 Only you can see these",
    "book.placeholder": "What crossed your mind while reading: a line you liked, a question, something you disagree with…",
    "book.save": "Save note", "book.delete": "Delete", "book.edit": "Edit", "book.update": "Update",
    "book.addShelf": "Add to shelf", "book.remove": "Remove from shelf", "book.noNotes": "No notes for this book yet.",
    "logout": "Sign out",
  },
};

const state = {
  lang: safeGet("aurelia.lang") || "tr",
  token: safeGet("aurelia.token"),
  useNotes: true,
};

function safeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
function safeSet(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } }
const t = (key) => I18N[state.lang][key] ?? key;
const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const res = await fetch(`/api${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
  if (res.status === 401 && path !== "/auth/login") { logout(); throw new Error("unauthorized"); }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(errorMessage(res.status, body.detail));
  }
  return res.status === 204 ? null : res.json();
}

// Turn API errors into a sentence the reader can act on, in the current language.
const KNOWN_ERRORS = { "username taken": "err.taken", "wrong username or password": "err.credentials" };
function errorMessage(status, detail) {
  if (typeof detail === "string") return KNOWN_ERRORS[detail] ? t(KNOWN_ERRORS[detail]) : detail;
  if (status === 422 && Array.isArray(detail)) {
    const fields = detail.map((d) => (d.loc || []).at(-1));
    if (fields.includes("username")) return t("err.username");
    if (fields.includes("password")) return t("err.password");
    return t("err.invalid");
  }
  return `HTTP ${status}`;
}

function applyI18n(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.documentElement.lang = state.lang;
  $("#lang").textContent = state.lang === "tr" ? "EN" : "TR";
}

function logout() {
  state.token = null;
  safeSet("aurelia.token", null);
  location.hash = "#/login";
}

function bookCard(book, extra = "") {
  return `<article class="card book">
    <div>
      <a class="title" href="#/book/${book.id}">${esc(book.title)}</a>
      <div class="meta">${esc(book.author)}${book.year ? ` · ${book.year}` : ""} · ${book.language.toUpperCase()}</div>
      <div class="tags">${(book.genres || []).map((g) => `<span class="tag">${esc(g)}</span>`).join("")}</div>
    </div>
    <div>${extra}</div>
  </article>`;
}

function stars(bookId, rating) {
  return `<span class="stars" data-book="${bookId}">${[1, 2, 3, 4, 5]
    .map((n) => `<button type="button" data-rate="${n}" class="${rating >= n ? "on" : ""}" aria-label="${n}">★</button>`)
    .join("")}</span>`;
}

async function rate(bookId, rating) {
  await api(`/shelf/${bookId}`, { method: "PUT", body: { status: "read", rating } });
}

// --- screens --------------------------------------------------------------------------------

function renderLogin(view) {
  view.innerHTML = "";
  view.append($("#tpl-login").content.cloneNode(true));
  applyI18n(view);
  const form = $("#login-form");
  // Show our own sentence instead of the browser's generic "match the requested format".
  const user = form.elements.username;
  user.addEventListener("input", () => user.setCustomValidity(""));
  user.addEventListener("invalid", () => {
    if (user.validity.patternMismatch || user.validity.tooShort) user.setCustomValidity(t("err.username"));
  });
  let action = "login";
  form.querySelectorAll("button[type=submit]").forEach((b) => b.addEventListener("click", () => { action = b.dataset.action; }));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    try {
      const { access_token } = await api(`/auth/${action}`, { method: "POST", body: data });
      state.token = access_token;
      safeSet("aurelia.token", access_token);
      location.hash = "#/recommendations";
    } catch (err) {
      $("#login-error").textContent = err instanceof TypeError ? t("err.network") : err.message;
    }
  });
}

async function renderRecommendations(view) {
  const data = await api(`/recommendations?system=H2&use_notes=${state.useNotes}&k=10`);
  view.innerHTML = `
    <div class="row" style="justify-content:space-between">
      <h1>${t("recs.title")}</h1>
      <label class="row muted" style="margin:0"><input type="checkbox" id="use-notes" style="width:auto" ${state.useNotes ? "checked" : ""}> ${t("recs.notes")}</label>
    </div>
    ${data.cold_start ? `<p class="banner">${t("recs.cold")}</p>` : ""}
    <div class="list">${data.items.map((r) => bookCard(r.book,
      `${stars(r.book.id, 0)}${r.because ? `<div class="why">${t("recs.because")} ${esc(r.because)}</div>` : ""}`)).join("") || `<p class="muted">${t("recs.empty")}</p>`}
    </div>`;
  $("#use-notes").addEventListener("change", (e) => { state.useNotes = e.target.checked; route(); });
  view.querySelectorAll(".stars").forEach((s) => s.addEventListener("click", async (e) => {
    const n = e.target.dataset.rate;
    if (n) { await rate(s.dataset.book, Number(n)); route(); }
  }));
}

async function renderShelf(view) {
  const shelf = await api("/shelf");
  view.innerHTML = `
    <h1>${t("shelf.title")}</h1>
    <input id="search" type="search" placeholder="${t("shelf.search")}" autocomplete="off">
    <div id="results" class="list" style="margin:.75rem 0"></div>
    <div class="list">${shelf.map((s) => bookCard(s.book, stars(s.book.id, s.rating || 0))).join("") || `<p class="muted">${t("shelf.empty")}</p>`}</div>
    <h2>${t("privacy.title")}</h2>
    <section class="card">
      <p class="muted">${t("privacy.text")}</p>
      <div class="row">
        <button class="ghost" id="export">${t("privacy.export")}</button>
        <button class="danger" id="del-notes">${t("privacy.deleteNotes")}</button>
        <button class="danger" id="del-account">${t("privacy.deleteAccount")}</button>
        <button class="ghost" id="logout">${t("logout")}</button>
      </div>
    </section>`;

  let timer;
  $("#search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = e.target.value.trim();
      const results = q ? await api(`/books?q=${encodeURIComponent(q)}&limit=8`) : [];
      $("#results").innerHTML = results.map((b) => bookCard(b, `<button data-add="${b.id}">${t("shelf.add")}</button>`)).join("");
    }, 250);
  });
  $("#results").addEventListener("click", async (e) => {
    const id = e.target.dataset.add;
    if (id) { await api(`/shelf/${id}`, { method: "PUT", body: { status: "want" } }); location.hash = `#/book/${id}`; }
  });
  view.querySelectorAll(".stars").forEach((s) => s.addEventListener("click", async (e) => {
    const n = e.target.dataset.rate;
    if (n) { await rate(s.dataset.book, Number(n)); route(); }
  }));
  $("#export").addEventListener("click", async () => {
    const data = await api("/me/export");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "aurelia-export.json" });
    a.click();
    URL.revokeObjectURL(url);
  });
  $("#del-notes").addEventListener("click", async () => { if (confirm(t("privacy.confirmNotes"))) { await api("/notes", { method: "DELETE" }); route(); } });
  $("#del-account").addEventListener("click", async () => { if (confirm(t("privacy.confirmAccount"))) { await api("/me", { method: "DELETE" }); logout(); } });
  $("#logout").addEventListener("click", logout);
}

async function renderBook(view, id) {
  const [book, notes, shelf] = await Promise.all([api(`/books/${id}`), api(`/books/${id}/notes`), api("/shelf")]);
  const mine = shelf.find((s) => s.book.id === book.id);
  view.innerHTML = `
    <article class="card">
      <h1>${esc(book.title)}</h1>
      <div class="muted">${esc(book.author)}${book.year ? ` · ${book.year}` : ""} · ${book.language.toUpperCase()}</div>
      <p>${esc(book.description)}</p>
      <div class="row">
        ${stars(book.id, mine?.rating || 0)}
        ${mine ? `<button class="ghost" id="remove">${t("book.remove")}</button>` : `<button id="add">${t("book.addShelf")}</button>`}
      </div>
    </article>
    <h2>${t("book.notes")} <span class="lock">${t("book.private")}</span></h2>
    <form id="note-form" class="card">
      <textarea name="text" required maxlength="10000" placeholder="${t("book.placeholder")}"></textarea>
      <div class="row" style="margin-top:.5rem"><button type="submit">${t("book.save")}</button></div>
    </form>
    <div id="notes">${notes.map((n) => `
      <div class="note" data-id="${n.id}">
        <div class="text">${esc(n.text)}</div>
        <div class="row"><time>${new Date(n.updated_at).toLocaleString(state.lang)}</time>
          <button class="ghost" data-edit="${n.id}">${t("book.edit")}</button>
          <button class="danger" data-del="${n.id}">${t("book.delete")}</button></div>
      </div>`).join("") || `<p class="muted">${t("book.noNotes")}</p>`}</div>`;

  view.querySelector(".stars").addEventListener("click", async (e) => {
    const n = e.target.dataset.rate;
    if (n) { await rate(book.id, Number(n)); route(); }
  });
  $("#add")?.addEventListener("click", async () => { await api(`/shelf/${book.id}`, { method: "PUT", body: { status: "want" } }); route(); });
  $("#remove")?.addEventListener("click", async () => { await api(`/shelf/${book.id}`, { method: "DELETE" }); route(); });
  $("#note-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = new FormData(e.target).get("text").trim();
    if (!text) return;
    await api(`/books/${book.id}/notes`, { method: "POST", body: { text } });
    route();
  });
  $("#notes").addEventListener("click", async (e) => {
    const del = e.target.dataset.del;
    const edit = e.target.dataset.edit;
    if (del) { await api(`/notes/${del}`, { method: "DELETE" }); route(); }
    if (edit) {
      const box = e.target.closest(".note");
      const current = box.querySelector(".text").textContent;
      box.innerHTML = `<textarea>${esc(current)}</textarea><div class="row"><button data-save="${edit}">${t("book.update")}</button></div>`;
    }
    const save = e.target.dataset.save;
    if (save) {
      const text = e.target.closest(".note").querySelector("textarea").value.trim();
      if (text) { await api(`/notes/${save}`, { method: "PATCH", body: { text } }); route(); }
    }
  });
}

// --- router ---------------------------------------------------------------------------------

async function route() {
  const view = $("#view");
  const hash = location.hash || "#/recommendations";
  $("#nav").hidden = !state.token;
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", hash.startsWith(a.getAttribute("href"))));
  if (!state.token) return renderLogin(view);
  try {
    const book = hash.match(/^#\/book\/(\d+)/);
    if (book) await renderBook(view, book[1]);
    else if (hash.startsWith("#/shelf")) await renderShelf(view);
    else await renderRecommendations(view);
  } catch (err) {
    if (err.message !== "unauthorized") view.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

$("#lang").addEventListener("click", () => {
  state.lang = state.lang === "tr" ? "en" : "tr";
  safeSet("aurelia.lang", state.lang);
  applyI18n();
  route();
});
window.addEventListener("hashchange", route);
applyI18n();
route();
