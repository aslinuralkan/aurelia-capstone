# /// script
# requires-python = ">=3.11"
# dependencies = ["beautifulsoup4>=4.12", "lxml>=5", "truststore>=0.10"]
# ///
"""Download public-domain books and write them as reader texts (seed/texts/*.json.gz).

    uv run scripts/fetch_texts.py            # all books that are not there yet
    uv run scripts/fetch_texts.py --force    # download again

Only works whose author died more than 70 years ago (public domain in Turkey) and that are also
public domain in the United States are listed here. Do not add books that are still under
copyright: the reader shows the full text.

Format of one file: {"source", "source_url", "license", "chapters": [{"title", "paragraphs"}]}.
A paragraph is plain text; _underscores_ mark italics and a line break marks verse or letters.
"""

import argparse
import gzip
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import truststore
from bs4 import BeautifulSoup, NavigableString

truststore.inject_into_ssl()  # use the system certificate store (needed behind some proxies)

OUT = Path(__file__).parent.parent / "seed" / "texts"
AGENT = {"User-Agent": "reader-text-prep/1.0"}

# catalog external_id -> Project Gutenberg number
GUTENBERG = {
    "demo-016": 1342,  # Pride and Prejudice
    "demo-018": 84,  # Frankenstein
    "demo-019": 345,  # Dracula
    "demo-020": 2701,  # Moby-Dick
    "demo-021": 1260,  # Jane Eyre
    "demo-022": 64317,  # The Great Gatsby
    "demo-030": 2852,  # The Hound of the Baskervilles
    "demo-032": 514,  # Little Women
    "demo-038": 2680,  # Meditations (Casaubon translation, 1634)
    "demo-040": 1184,  # The Count of Monte Cristo
}
# Ömer Seyfettin (1884-1920), selected stories from Turkish Wikisource
STORIES = [
    "Kaşağı",
    "İlk Cinayet",
    "Falaka",
    "Forsa",
    "Diyet",
    "Pembe İncili Kaftan",
    "Perili Köşk",
    "Yüksek Ökçeler",
    "Topuz",
    "Kütük",
]
WIKISOURCE = {"demo-041": STORIES}

# Headings that are not part of the book (contents lists, publisher pages)
SKIP_TITLE = re.compile(
    r"^(contents|transcriber|illustrations|list of|footnotes|\[|pride\. and|extracts"
    r"|\(supplied by|concerning himself|appendix|notes$|glossary|paragraphs with)",
    re.I,
)
# Printer and publisher lines at the end of an edition; everything after them is advertising
END_OF_BOOK = re.compile(r"CHISWICK PRESS|DETECTIVE STORIES BY|GROSSET & DUNLAP")
MIN_CHARS = 400  # shorter "chapters" are half titles or contents lists


def get(url: str) -> str:
    for _ in range(4):
        try:
            req = urllib.request.Request(url, headers=AGENT)
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            if err.code != 429:
                raise
            time.sleep(int(err.headers.get("Retry-After") or 60))
    raise RuntimeError(f"still rate limited: {url}")


def clean(text: str) -> str:
    text = text.replace(" ", " ").replace("​", "")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.split("\n")]
    return re.sub(r"_(\s*)_", r"\1", "\n".join(ln for ln in lines if ln))


def node_text(el) -> str:
    """Text of an element: <br> becomes a line break, <i>/<em> becomes _italics_."""
    out = []
    for child in el.children:
        if isinstance(child, NavigableString):
            out.append(re.sub(r"\s+", " ", str(child)))
        elif child.name == "br":
            out.append("\n")
        elif child.name == "img":
            # illustrated drop capitals carry the letter in their alt text
            alt = (child.get("alt") or "").strip()
            out.append(alt if len(alt) == 1 else "")
        elif child.name in ("i", "em", "cite"):
            inner = node_text(child)
            plain = inner.strip() and "\n" not in inner and "_" not in inner
            out.append(f"_{inner.strip()}_" if plain else inner)
        elif child.name not in ("script", "style"):
            out.append(node_text(child))
    return "".join(out)


def nice_title(title: str) -> str:
    """CHAPTER XII -> Chapter XII, and a separator between the number and the name."""
    if title.startswith("“AND I ONLY"):  # the epigraph of Moby-Dick's last page
        return "Epilogue"
    title = title.replace("—continued", "").replace("—CONCLUSION", " Conclusion")
    if sum(c.isupper() for c in title) > sum(c.islower() for c in title):
        numeral = re.compile(r"[IVXLC]+[.:]?")
        title = " ".join(
            w if numeral.fullmatch(w) else w[:1] + w[1:].lower() for w in title.split()
        )
    title = re.sub(r"^CHAPTER", "Chapter", title)
    number = r"(Chapter [IVXLC\d]+|Chapter [A-Z][a-z]+(?:-[a-z]+)?)"
    return re.sub(rf"^{number}[.:]? (?=\S)", r"\1 · ", title)


def from_gutenberg(number: int) -> dict:
    url = f"https://www.gutenberg.org/cache/epub/{number}/pg{number}-images.html"
    soup = BeautifulSoup(get(url), "lxml")
    for sel in ("#pg-header", "#pg-footer", ".pagenum", ".caption", "table", ".toc"):
        for el in soup.select(sel):
            el.decompose()
    chapters = []
    for el in soup.body.find_all(["h1", "h2", "h3", "p", "pre"]):
        text = clean(node_text(el))
        if not text:
            continue
        if el.name in ("h1", "h2", "h3"):
            title = re.sub(r"\s+", " ", text.replace("_", "")).strip(" .")
            chapters.append({"title": title, "paragraphs": []})
        elif chapters:
            if END_OF_BOOK.search(text) and len(chapters) > 5:
                break
            chapters[-1]["paragraphs"].append(re.sub(r"\[\d+\]", "", text))
    kept = [
        {"title": nice_title(c["title"]), "paragraphs": c["paragraphs"]}
        for c in chapters
        if not SKIP_TITLE.match(c["title"]) and sum(map(len, c["paragraphs"])) >= MIN_CHARS
    ]
    return {
        "source": "Project Gutenberg",
        "source_url": f"https://www.gutenberg.org/ebooks/{number}",
        "license": "public domain",
        "chapters": kept,
    }


def wikitext(src: str) -> list[str]:
    src = re.sub(r"<!--.*?-->|<ref[^>]*/>|<ref.*?</ref>|__\w+__", "", src, flags=re.S)
    while re.search(r"\{\{[^{}]*\}\}", src):
        src = re.sub(r"\{\{[^{}]*\}\}", "", src)
    src = re.sub(r"\{\|.*?\|\}", "", src, flags=re.S)
    src = re.sub(r"\[\[(?:Kategori|Category|Dosya|File)[^\]]*\]\]", "", src)
    src = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", src)
    src = html.unescape(src).replace("`", "'").replace("´", "'")
    src = re.sub(r"\s*\((?:-[^)]*|\s*)\)", "", src)  # grammar annotations left in by an editor
    src = re.sub(r"[🙝🙟]+", "* * *", src)
    src = re.sub(r"<br\s*/?>", "\n", src)
    src = re.sub(r"</?[a-z][^>]*>", "", src, flags=re.I)
    src = src.replace("'''", "").replace("''", "_")
    lines = [clean(line.strip().lstrip(":*# ")) for line in src.split("\n")]
    return [ln for ln in lines if ln and not ln.startswith("=") and ln not in ("Biçim", "Ekle")]


def from_wikisource(titles: list[str]) -> dict:
    params = {
        "action": "query",
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "format": "json",
        "titles": "|".join(titles),
    }
    raw = get("https://tr.wikisource.org/w/api.php?" + urllib.parse.urlencode(params))
    pages = json.loads(raw)["query"]["pages"].values()
    texts = {p["title"]: p["revisions"][0]["slots"]["main"]["*"] for p in pages}
    return {
        "source": "Vikikaynak",
        "source_url": "https://tr.wikisource.org/wiki/" + urllib.parse.quote(titles[0]),
        "license": "public domain",
        "chapters": [{"title": t, "paragraphs": wikitext(texts[t])} for t in titles],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(k, from_gutenberg, v) for k, v in GUTENBERG.items()]
    jobs += [(k, from_wikisource, v) for k, v in WIKISOURCE.items()]
    for external_id, fetch, arg in jobs:
        path = OUT / f"{external_id}.json.gz"
        if path.exists() and not args.force:
            continue
        book = fetch(arg)
        data = json.dumps(book, ensure_ascii=False, separators=(",", ":")).encode()
        path.write_bytes(gzip.compress(data, 9, mtime=0))
        chars = sum(len(p) for c in book["chapters"] for p in c["paragraphs"])
        size = path.stat().st_size // 1024
        print(f"{external_id}: {len(book['chapters'])} chapters, {chars:,} characters, {size} KB")
        time.sleep(2)


if __name__ == "__main__":
    main()
