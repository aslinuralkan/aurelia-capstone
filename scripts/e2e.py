# ruff: noqa: E501
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright>=1.48", "axe-playwright-python>=0.1.4", "truststore>=0.10"]
# ///
"""End-to-end check of the running app in a real browser.

    docker compose up -d
    uv run scripts/e2e.py                       # installed Chrome
    uv run scripts/e2e.py --browser webkit      # Safari's engine (playwright install webkit)
    uv run scripts/e2e.py --all-pages           # also turn every page of every book

Makes its own account and deletes it at the end. Exits with 1 if a check fails.
"""

import argparse
import contextlib
import json
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, sync_playwright

BASE = "http://localhost:8000"
USER = "e2e_" + secrets.token_hex(4)
PASSWORD = secrets.token_urlsafe(12)
failures: list[str] = []
problems: list[str] = []  # console errors and requests to other servers


def check(name: str, ok, detail="") -> None:
    print(
        ("  ok    " if ok else "  FAIL  ") + name + (f"  ({detail})" if detail and not ok else "")
    )
    if not ok:
        failures.append(name)


def api(method: str, path: str, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}/api{path}", method=method, data=data, headers=headers)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or "null")


def book_id(title: str) -> int:
    found = api("GET", "/books?limit=5&q=" + urllib.parse.quote(title))
    return next(b["id"] for b in found if b["title"] == title)


def watch(page: Page, expect_errors=False) -> Page:
    page.on("pageerror", lambda e: problems.append(f"page error: {e}"))
    if not expect_errors:
        page.on(
            "console",
            lambda m: problems.append(f"console: {m.text}") if m.type == "error" else None,
        )
    page.on(
        "request",
        lambda r: (
            None
            if r.url.startswith((BASE, "data:", "blob:"))
            else problems.append(f"request to another server: {r.url}")
        ),
    )
    return page


def go(page: Page, hash_: str, ready: str) -> None:
    page.goto(f"{BASE}/{hash_}")
    page.wait_for_selector(ready)
    page.wait_for_timeout(450)


def axe(page: Page, name: str) -> None:
    page.wait_for_timeout(400)
    found = Axe().run(page, options={"runOnly": ["wcag2a", "wcag2aa"]}).response["violations"]
    detail = "; ".join(f"{v['id']}: {v['nodes'][0]['target']} x{len(v['nodes'])}" for v in found)
    check(f"accessibility: {name}", not found, detail)


# --- flows ------------------------------------------------------------------------------------


def sign_up(page: Page) -> None:
    print("sign up and sign in")
    page.goto(BASE)
    page.wait_for_selector("#login-form")
    axe(page, "sign in")
    user, pw = page.locator("input[name=username]"), page.locator("input[name=password]")
    user.fill("someone@example.org")
    pw.fill(PASSWORD)
    page.locator("[data-action=register]").click()
    check("a username with @ is refused", page.locator("#login-form").is_visible())
    msg = user.evaluate("e => e.validationMessage")
    check("and the reason is in our words", "@" in msg, msg)
    user.fill(USER)
    pw.fill(PASSWORD)
    page.locator("[data-action=login]").click()
    page.wait_for_function("document.querySelector('#login-error').textContent")
    check("unknown account: clear message", "yanlış" in page.locator("#login-error").inner_text())
    page.locator("[data-action=register]").click()
    page.wait_for_selector("#recs .book")
    check("registering signs in", page.locator("#account").is_visible())
    page.reload()
    page.wait_for_selector("#recs .book")
    check("still signed in after a reload", True)


def recommendations(page: Page) -> None:
    print("recommendations")
    check("a new reader gets the cold-start hint", page.locator(".note-box").is_visible())
    first = page.locator("#recs .book h3").first.inner_text()
    page.locator("#recs [data-like]").first.click()
    page.wait_for_function("t => document.querySelector('#recs h3')?.innerText !== t", arg=first)
    page.wait_for_timeout(500)
    check("liking a book makes the list personal", page.locator("#recs .why").count() > 0)
    check("the hint goes away", page.locator(".note-box").count() == 0)
    page.locator("#toast button").click()
    page.wait_for_selector(".note-box")
    check("undo takes the like back", True)
    page.locator("#recs [data-like]").first.click()
    page.wait_for_selector("#recs .why")
    page.wait_for_timeout(500)
    second = page.locator("#recs .book h3").first.inner_text()
    page.locator("#recs [data-add]").first.click()
    page.wait_for_function("t => document.querySelector('#recs h3')?.innerText !== t", arg=second)
    check("adding a book moves it off the list", True)
    page.locator("#use-notes").click()
    page.wait_for_timeout(700)
    check("the notes switch stays off", not page.locator("#use-notes").is_checked())
    page.locator("#use-notes").click()
    page.wait_for_timeout(700)
    axe(page, "recommendations, light")
    page.locator("#theme").click()
    axe(page, "recommendations, dark")
    page.locator("#theme").click()


def search(page: Page) -> None:
    print("search")
    box = page.locator("#search input")
    wanted = {
        "kürk mantolu": "Kürk Mantolu Madonna",
        "KÜRK MANTOLU": "Kürk Mantolu Madonna",
        "kurk mantolu": "Kürk Mantolu Madonna",
        "ince memed": "İnce Memed",
        "İNCE MEMED": "İnce Memed",
        "INCE MEMED": "İnce Memed",
        "calikusu": "Çalıkuşu",
        "ÇALIKUŞU": "Çalıkuşu",
        "omer seyfettin": "Seçme Hikâyeler",
        "secme hikayeler": "Seçme Hikâyeler",
        "bronte jane": "Jane Eyre",
        "dracula": "Dracula",
        "stoker dracula": "Dracula",
    }
    for text, title in wanted.items():
        box.fill("")
        box.fill(text)
        try:
            page.wait_for_selector(".results:not([hidden])", timeout=3000)
            page.wait_for_timeout(350)
            got = page.locator(".results b").first.inner_text(timeout=800)
        except Exception:
            got = "nothing"
        check(f"“{text}” finds {title}", got == title, got)
    box.fill("zzzzqqq")
    page.wait_for_timeout(600)
    check("no result says so", "bulunamadı" in page.locator(".results").inner_text())
    box.fill("100%_")
    page.wait_for_timeout(600)
    check("% and _ are plain characters", page.locator(".results a").count() < 8)
    box.fill("dracula")
    page.wait_for_timeout(600)
    box.press("ArrowDown")
    box.press("Enter")
    page.wait_for_selector(".detail")
    check("arrow keys and Enter open a result", page.locator("h1").inner_text() == "Dracula")


def book_page(page: Page) -> None:
    print("book page and notes")
    book = book_id("Dune")
    go(page, f"#/book/{book}", ".detail")
    axe(page, "book page")
    page.locator("[data-status=reading]").click()
    page.wait_for_selector("[data-status=reading][aria-pressed=true]")
    page.locator(".detail [data-rate='4']").click()
    page.wait_for_selector("[data-status=read][aria-pressed=true]")
    check("rating marks the book as read", page.locator(".detail .stars .on").count() == 4)
    page.locator("[data-status=want]").click()
    page.wait_for_selector("[data-status=want][aria-pressed=true]")
    check("changing the status keeps the rating", page.locator(".detail .stars .on").count() == 4)
    text = '<img src=x onerror=alert(1)> çöl\nikinci satır & "tırnak"'
    page.locator("#note-form textarea").fill(text)
    page.locator("#note-form button").click()
    page.wait_for_selector("#notes .note")
    shown = page.locator("#notes .text").first.inner_text()
    check("a note is shown exactly as written", shown == text, shown)
    check("markup in a note is not run", page.locator("#notes img").count() == 0)
    page.locator("#notes [data-edit]").click()
    page.locator("#notes textarea").fill("düzeltilmiş not")
    page.locator("#notes [data-save]").click()
    page.wait_for_function(
        "document.querySelector('#notes .text')?.innerText === 'düzeltilmiş not'"
    )
    check("a note can be edited", True)
    page.locator("#notes [data-del]").click()
    page.wait_for_function("!document.querySelector('#notes .note')")
    page.locator("#toast button").click()
    page.wait_for_selector("#notes .note")
    check("a deleted note can be brought back", True)
    page.locator("#remove").click()
    page.wait_for_function("!document.querySelector('#remove')")
    check("a book can leave the shelf", True)


def shelf(page: Page) -> None:
    print("shelf")
    go(page, "#/shelf", "#shelf .book")
    axe(page, "shelf")
    total = page.locator("#shelf .book").count()
    parts = 0
    for tab in ("reading", "want", "read"):
        page.locator(f"[data-tab={tab}]").click()
        parts += page.locator("#shelf .book").count()
    check("the tabs add up to the whole shelf", parts == total, f"{parts} of {total}")
    page.locator("[data-tab=read]").click()
    page.locator("#shelf [data-rate='3']").first.click()
    page.wait_for_function("document.querySelectorAll('#shelf .book .stars .on').length === 3")
    check("rating from the shelf", True)
    page.locator("[data-tab=all]").click()


VISIBLE = """() => {
  const out = [];
  for (const page of document.querySelectorAll('.sheet .page')) {
    const clip = page.querySelector('.clip'); if (!clip) continue;
    const c = clip.getBoundingClientRect();
    for (const p of page.querySelectorAll('[data-p], h2')) {
      const inside = [...p.getClientRects()].some((r) => r.width > 1 && r.left >= c.left - 2 && r.left < c.right - 4);
      if (inside) out.push(p.dataset.p === undefined ? 'h' : Number(p.dataset.p));
    }
  }
  return out;
}"""
SELECT = """([from, to]) => {
  const clip = document.querySelector('.sheet .clip').getBoundingClientRect();
  const on = [...document.querySelectorAll('.sheet .page')].flatMap((pg) => {
    const c = pg.querySelector('.clip')?.getBoundingClientRect(); if (!c) return [];
    return [...pg.querySelectorAll('[data-p]')].filter((p) => { const r = p.getClientRects()[0]; return r && r.left >= c.left - 2 && r.left < c.right - 4 && r.top >= c.top - 2; }).map((p) => ({ p, pg }));
  });
  const a = on[from], b = on[Math.min(to, on.length - 1)];
  const last = (n) => { while (n.lastChild) n = n.lastChild; return n; };
  const firstText = (n) => { while (n.firstChild) n = n.firstChild; return n; };
  const r = document.createRange();
  r.setStart(firstText(a.p), 0);
  if (a.pg === b.pg && to !== from) r.setEnd(last(b.p), last(b.p).length); else r.setEnd(last(a.p), last(a.p).length);
  const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  return r.toString();
}"""


def open_reader(page: Page, book: int, place="") -> None:
    page.goto(f"{BASE}/#/read/{book}{place}")
    page.wait_for_function("document.querySelector('#r-page')?.textContent")
    page.wait_for_timeout(300)


def reader(page: Page) -> None:
    print("reader")
    book = book_id("The Hound of the Baskervilles")
    go(page, "#/recommendations", "#recs .book")
    page.locator(f'.strip [data-id="{book}"] .cover').click()
    page.wait_for_selector(".detail")
    page.locator(".detail a.btn.main").click()
    page.wait_for_function("document.querySelector('#r-page')?.textContent")
    page.wait_for_timeout(400)
    axe(page, "reader")
    start = page.locator("#r-page").inner_text()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(1000)
    check("the arrow key turns the page", page.locator("#r-page").inner_text() != start)
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(1000)
    check("and back", page.locator("#r-page").inner_text() == start)
    for _ in range(8):
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(1300)
    check("eight fast presses leave no page hanging", page.locator(".leaf").count() == 0)

    page.mouse.move(640, 400)
    before = page.locator("#r-page").inner_text()
    page.mouse.wheel(0, 120)
    page.wait_for_timeout(1100)
    check("the wheel turns one page", page.locator("#r-page").inner_text() != before)

    open_reader(page, book, "/1/0")
    page.wait_for_timeout(1500)
    quote = page.evaluate(SELECT, [1, 1])
    page.wait_for_selector(".sel:not([hidden])")
    page.locator(".sel").click()
    page.keyboard.type("bir paragrafa not")
    page.locator(".pop button[type=submit]").click()
    page.wait_for_selector(".pop", state="hidden")
    marked = page.evaluate(
        "() => [...new Set([...document.querySelectorAll('.sheet mark')].map(m => m.dataset.n))].length"
    )
    check("a note marks its sentence", marked == 1, f"{marked} for {quote[:30]!r}")
    page.evaluate(SELECT, [2, 4])
    page.wait_for_selector(".sel:not([hidden])")
    page.locator(".sel").click()
    page.keyboard.type("birkaç paragrafa not")
    page.keyboard.press("ControlOrMeta+Enter")
    page.wait_for_selector(".pop", state="hidden")
    marked = page.evaluate(
        "() => [...new Set([...document.querySelectorAll('.sheet mark')].map(m => m.dataset.n))].length"
    )
    check("a note over several paragraphs, saved with the keyboard", marked == 2, str(marked))
    page.locator('[data-do="notes"]').click()
    axe(page, "reader notes")
    check("both notes are in the list", page.locator(".panel .note").count() == 2)
    page.locator(".panel [data-do=page-note]").click()
    page.keyboard.type("sayfa notu")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    kept = page.locator(".pop textarea").count() and page.locator(".pop textarea").input_value()
    check("Escape does not throw a half-written note away", kept == "sayfa notu", str(kept))
    if page.locator(".pop button[type=submit]").count():
        page.locator(".pop button[type=submit]").click()
        page.wait_for_timeout(700)

    page.locator('[data-do="contents"]').click()
    page.locator(".toc button").nth(6).click()
    page.wait_for_timeout(700)
    check(
        "the contents list jumps", page.locator("#r-chapter").inner_text().startswith("Chapter 7")
    )
    anchor = page.evaluate(VISIBLE)
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(1000)
    anchor = [x for x in page.evaluate(VISIBLE) if x != "h"]
    page.locator('[data-do="settings"]').click()
    for _ in range(3):
        page.locator('[data-size="1"]').click()
        page.wait_for_timeout(350)
    page.locator("[data-spacing=wide]").click()
    page.wait_for_timeout(500)
    now = [x for x in page.evaluate(VISIBLE) if x != "h"]
    check("a larger text size keeps the place", set(now) & set(anchor), f"{anchor} -> {now}")
    for _ in range(3):
        page.locator('[data-size="-1"]').click()
        page.wait_for_timeout(250)
    page.locator("[data-spacing=normal]").click()
    page.keyboard.press("Escape")
    page.wait_for_timeout(1000)
    percent = page.locator("#r-percent").inner_text()
    page.keyboard.press("Escape")
    page.wait_for_selector(".detail")
    page.wait_for_timeout(500)
    label = page.locator(".detail a.btn.main").inner_text()
    check(
        "Escape leaves and the book remembers the place",
        percent.strip("%") in label,
        f"{percent} / {label}",
    )
    check("notes written in the book are on its page", page.locator("#notes .note").count() == 3)
    page.locator("#back").click()
    page.wait_for_timeout(900)
    check("“back” does not fall into the reader again", page.locator("#reader").is_hidden())
    go(page, f"#/book/{book}", "[data-jump]")
    page.locator(".note:has-text('bir paragrafa not') [data-jump]").click()
    page.wait_for_selector("#r-page:not(:empty)")
    page.wait_for_timeout(1800)
    check(
        "“show in book” opens the right chapter",
        page.locator("#r-chapter").inner_text().startswith("Chapter 2"),
    )

    page.evaluate(
        "() => { const r = document.querySelector('#r-scrub'); r.value = 1000; r.dispatchEvent(new Event('input')); r.dispatchEvent(new Event('change')); }"
    )
    page.wait_for_timeout(1300)
    while page.locator("#dialog[open]").count() == 0:
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(900)
    check("the end of the book asks for a rating", True)
    page.locator("#dialog [data-rate='5']").click()
    page.wait_for_selector("#recs .book")
    item = next(s for s in api("GET", "/shelf", token=token(page)) if s["book"]["id"] == book)
    check(
        "the rating is saved",
        (item["status"], item["rating"], item["progress"]) == ("read", 5, 1.0),
        str(item),
    )
    open_reader(page, book, "/999/0")
    check(
        "a chapter that does not exist is not an error", page.locator("#r-page").inner_text() != ""
    )


def every_page(page: Page) -> None:
    """Turns every page of every book: no chapter fails, no paragraph is skipped."""
    print("every page of every book")
    page.emulate_media(reduced_motion="reduce")  # no animation, so this takes minutes, not hours
    for book in api("GET", "/books?readable=true&limit=100"):
        chapters = api("GET", f"/books/{book['id']}/contents", token=token(page))["chapters"]
        open_reader(page, book["id"], "/0/0")
        problem = page.evaluate(
            """async (chapters) => {
              const visible = VISIBLE;
              const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
              const title = () => document.querySelector('#r-chapter').textContent;
              const state = () => title() + document.querySelector('#r-page').textContent;
              let ch = 0, seen = new Set(), pages = 0;
              const finish = async () => {
                const res = await fetch(`/api/books/${location.hash.split('/')[2]}/chapters/${ch}`, { headers: { Authorization: 'Bearer ' + localStorage.getItem('aurelia.token') } });
                const n = (await res.json()).paragraphs.length;
                const missing = [...Array(n).keys()].filter((i) => !seen.has(i));
                return missing.length ? `chapter ${ch + 1}: paragraphs never shown ${missing.slice(0, 5)}` : '';
              };
              for (;;) {
                visible().forEach((p) => seen.add(p));
                pages += 1;
                if (!seen.size) return `chapter ${ch + 1}: empty page`;
                const [now, count] = document.querySelector('#r-page').textContent.split(' / ').map(Number);
                const before = state();
                const last = now + (document.querySelector('.tome.single') ? 1 : 2) > count;
                if (last) {
                  const bad = await finish();
                  if (bad) return bad;
                  if (ch === chapters - 1) return pages;
                }
                document.querySelector('[data-do="next"]').click();
                for (let i = 0; i < 400 && state() === before; i += 1) await sleep(5);
                if (state() === before) return `chapter ${ch + 1}: stuck on ${before}`;
                if (last) { ch += 1; seen = new Set(); }
              }
            }""".replace("VISIBLE", VISIBLE),
            len(chapters),
        )
        check(f"{book['title']}: {len(chapters)} chapters", isinstance(problem, int), str(problem))
    page.emulate_media(reduced_motion="no-preference")


def phone(browser, device: dict, tok: str) -> None:
    print("phone")
    ctx = browser.new_context(**device)
    page = watch(ctx.new_page())
    page.goto(BASE)
    page.evaluate("t => localStorage.setItem('aurelia.token', t)", tok)
    page.goto(f"{BASE}/#/recommendations")
    page.reload()
    page.wait_for_selector("#recs .book")
    page.wait_for_timeout(500)
    nav = page.locator("#nav").bounding_box()
    height = page.viewport_size["height"]
    check("the tab bar is at the bottom", nav["y"] + nav["height"] >= height - 1, str(nav))
    for name, hash_, ready in (
        ("recommendations", "#/recommendations", "#recs .book"),
        ("shelf", "#/shelf", "#shelf .book"),
        ("book page", f"#/book/{book_id('Dracula')}", ".detail"),
    ):
        go(page, hash_, ready)
        wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(f"{name}: nothing is wider than the screen", wide <= 0, f"{wide}px")
    open_reader(page, book_id("Seçme Hikâyeler"), "/0/6")
    page.wait_for_timeout(1500)
    before = page.locator("#r-page").inner_text()
    page.touchscreen.tap(page.viewport_size["width"] - 30, 400)
    page.wait_for_timeout(1000)
    check("a tap at the edge turns the page", page.locator("#r-page").inner_text() != before)
    page.evaluate(SELECT, [0, 0])
    page.wait_for_selector(".sel:not([hidden])")
    page.locator(".sel").tap()
    page.wait_for_timeout(300)
    box = page.locator(".pop").bounding_box()
    check(
        "the note card is a sheet at the bottom", box["y"] + box["height"] >= height - 2, str(box)
    )
    ctx.close()


def privacy(page: Page) -> None:
    print("privacy and account")
    go(page, "#/recommendations", "#recs .book")
    page.locator("#account").click()
    axe(page, "account")
    with page.expect_download() as info:
        page.locator("#export").click()
    data = json.loads(Path(info.value.path()).read_text(encoding="utf-8"))
    check("the export holds notes with their quotes", any(n["quote"] for n in data["notes"]))
    check("and the shelf with reading progress", any(s["reading_progress"] for s in data["shelf"]))
    page.locator("#del-notes").click()
    page.locator("#dialog button[value=no]").click()
    page.wait_for_timeout(300)
    check("deleting notes can be cancelled", len(api("GET", "/notes", token=token(page))) > 0)
    page.locator("#account").click()
    page.locator("#del-notes").click()
    page.locator("#dialog button[value=yes]").click()
    page.wait_for_timeout(700)
    check("all notes are gone", api("GET", "/notes", token=token(page)) == [])
    page.locator("#lang").click()
    page.wait_for_timeout(600)
    check("English", page.locator("h1").inner_text() == "Recommended for you")
    body = page.locator("body").inner_text()
    check(
        "no text key is left untranslated",
        not any(k in body for k in ("recs.", "nav.", "status.", "book.")),
    )
    page.locator("#lang").click()
    page.locator("#account").click()
    page.locator("#logout").click()
    page.wait_for_selector("#login-form")
    page.goto(f"{BASE}/#/shelf")
    page.wait_for_timeout(400)
    check("signed out readers see only the sign-in page", page.locator("#login-form").is_visible())
    page.locator("input[name=username]").fill(USER)
    page.locator("input[name=password]").fill(PASSWORD)
    page.keyboard.press("Enter")
    page.wait_for_selector("#recs .book")
    check("signing in again", True)
    tok = token(page)
    page.locator("#account").click()
    page.locator("#del-account").click()
    page.locator("#dialog button[value=yes]").click()
    page.wait_for_selector("#login-form")
    try:
        api("GET", "/me", token=tok)
        gone = False
    except urllib.error.HTTPError as err:
        gone = err.code == 401
    check("deleting the account ends it", gone)


def trouble(browser, tok: str) -> None:
    print("when things go wrong")
    ctx = browser.new_context()
    page = watch(ctx.new_page(), expect_errors=True)
    page.goto(BASE)
    page.evaluate("t => localStorage.setItem('aurelia.token', t)", tok)
    page.reload()
    go(page, "#/shelf", "#shelf .book")
    page.route("**/api/shelf", lambda r: (page.wait_for_timeout(900), r.continue_()))
    page.evaluate(
        """(id) => {
          location.hash = '#/recommendations';
          setTimeout(() => { location.hash = `#/book/${id}`; }, 60);
        }""",
        book_id("Dune"),
    )
    page.wait_for_timeout(3500)
    check("a slow screen does not cover the next one", page.locator(".detail").count() == 1)
    page.unroute("**/api/shelf")
    page.route("**/api/**", lambda r: r.abort())
    page.locator("#nav a").first.click()
    page.wait_for_selector(".retry")
    check(
        "no connection: a message and a retry button",
        "ulaşılamadı" in page.locator("main").inner_text(),
    )
    page.unroute("**/api/**")
    page.locator(".retry").click()
    page.wait_for_selector("#recs .book")
    check("retry works", True)
    page.goto(f"{BASE}/#/book/99999999")
    page.wait_for_selector(".retry")
    text = page.locator("main .error").inner_text()
    check("a book that does not exist: a message in Turkish", "not found" not in text.lower(), text)
    page.goto(f"{BASE}/#/read/{book_id('Dune')}")
    page.wait_for_timeout(1200)
    check(
        "a book without text falls back to its page", page.locator(".detail").count() == 1, page.url
    )
    page.evaluate("localStorage.setItem('aurelia.token', 'broken')")
    page.reload()
    page.wait_for_selector("#login-form")
    check("an expired session goes to sign in", True)
    ctx.close()


def token(page: Page) -> str:
    return page.evaluate("localStorage.getItem('aurelia.token')")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--browser", choices=["chrome", "webkit", "firefox"], default="chrome")
    ap.add_argument("--all-pages", action="store_true")
    args = ap.parse_args()
    with sync_playwright() as p:
        if args.browser == "chrome":
            browser = p.chromium.launch(channel="chrome")
        else:
            browser = getattr(p, args.browser).launch()
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, color_scheme="light")
        page = watch(ctx.new_page(), expect_errors=True)
        try:
            sign_up(page)
            recommendations(page)
            search(page)
            book_page(page)
            shelf(page)
            reader(page)
            if args.all_pages:
                every_page(page)
            if args.browser != "firefox":  # Playwright has no phone emulation for Firefox
                device = {
                    k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"
                }
                phone(browser, device, token(page))
            trouble(browser, token(page))
            privacy(page)
        finally:
            tok = token(page)
            if tok:  # a check stopped early: do not leave the account behind
                with contextlib.suppress(urllib.error.HTTPError):
                    api("DELETE", "/me", token=tok)
            browser.close()
    for text in dict.fromkeys(problems):
        check(text, False)
    print(f"\n{len(failures)} failed" if failures else "\nall checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
