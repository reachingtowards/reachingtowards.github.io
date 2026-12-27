"""Safety check for the website, run before every publish (and by the website repository after every change).

Usage:
    python tools/check_site.py site            # the freshly built site/ (before publishing)
    python tools/check_site.py . --phone       # inside the website repository, also on a phone-sized screen

It stops with a list of plain-language problems (exit code 1) if anything is wrong:
  - a main page is missing, in English or in Afrikaans (af/)
  - a page is nearly empty, has no title, or doesn't have exactly one main heading
  - a link or picture inside the site points to a file that isn't there
  - English text leaked onto an Afrikaans page, or the other way round
  - the home page doesn't show the newest prayer week
  - leftover template markers like {{TITLE}}
  - with --phone (needs Playwright and Chrome): a page slides sideways on a phone, or a script error

No outside services, nothing sent anywhere. Free.
"""
import pathlib
import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

MAIN = ["index.html", "archive.html", "countries.html", "news.html", "news-missions.html", "news-persecuted-church.html", "news-church-life.html", "news-other-religions.html", "news-culture-and-state.html",
        "study.html", "videos.html",
        "articles.html", "questions.html", "submit.html", "for-churches.html", "for-websites.html", "contact.html", "what-we-believe.html", "corrections.html", "about.html", "how-we-work.html",
        "10-40-window.html", "pray-for-the-nations.html", "prayer.html", "bible-study-for-beginners.html", "bible-in-seven-days.html", "pray-for-nigeria.html",
        "trends.html", "quiz.html", "bible-quiz-questions.html", "globe.html"]
SKIP = {"article-template.html"}  # the layout the articles are poured into, not a page
SCRIPT = re.compile(r"<script\b.*?</script>", re.S)
LINK = re.compile(r"""\s(?:href|src)=["']([^"']+)["']""")


def html_pages(root):
    for p in sorted(root.rglob("*.html")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith((".git/", "node_modules/")) or p.name in SKIP or p.stat().st_size < 200:
            continue  # tiny files are ownership checks (Google), not pages
        yield rel, p


def check(root, problems):
    for name in MAIN:
        for pre in ("", "af/"):
            if not (root / pre / name).exists():
                problems.append(f"Missing page: {pre}{name}")
    for f in ("404.html", "robots.txt", "sitemap.xml", "style.css"):
        if not (root / f).exists():
            problems.append(f"Missing file: {f}")

    has_articles = (root / "articles").is_dir()
    has_videos = (root / "videos").is_dir()  # the video list and thumbnails live only in the website repository
    for rel, p in html_pages(root):
        doc = p.read_text(encoding="utf-8")
        bare = SCRIPT.sub("", doc)
        if len(bare) < (1200 if p.name == "prayer-box.html" else 3000):  # the box for other websites is small on purpose
            problems.append(f"{rel}: the page is nearly empty ({len(bare)} characters)")
        if not re.search(r"<title>[^<]{3,}</title>", doc):
            problems.append(f"{rel}: no title")
        if "{{" in bare:
            problems.append(f"{rel}: a template marker was left in ({bare[bare.find('{{'):][:20]}…)")
        h1 = len(re.findall(r"<h1\b", bare))
        want = 2 if rel == "404.html" else 1  # the 404 page holds both languages
        if h1 != want:
            problems.append(f"{rel}: {h1} main headings (h1), expected {want}")
        page_lang = re.search(r'<html lang="(en|af)" data-page-lang', doc)
        if page_lang:
            other = "af" if page_lang.group(1) == "en" else "en"
            if re.search(rf'\slang="{other}"', bare.split("<body", 1)[-1]):
                problems.append(f"{rel}: has {other.upper()} text on the {page_lang.group(1).upper()} page")
        base = re.search(r'<base href="([^"]+)"', doc)
        here = (root / rel).parent
        if base:
            here = root if base.group(1).startswith("/") else (root / rel).parent / base.group(1)
        for link in set(LINK.findall(re.sub(r"<base\b[^>]*>", "", bare))):
            if link.startswith(("http:", "https:", "mailto:", "#", "javascript:", "data:", "tel:")) or "{{" in link:
                continue
            path = unquote(urlsplit(link).path)
            if not path:
                continue
            target = (root / path.lstrip("/")) if path.startswith("/") else (here / path)
            if path.endswith("/") or target.is_dir():
                target = target / "index.html"
            rel_target = target.resolve().relative_to(root.resolve()).as_posix() if target.resolve().is_relative_to(root.resolve()) else None
            if rel_target is None:
                problems.append(f"{rel}: link leaves the site: {link}")
            elif rel_target.startswith("articles/") and not has_articles:
                continue  # articles live only in the website repository
            elif rel_target.startswith("videos/") and not has_videos:
                continue
            elif not target.exists():
                problems.append(f"{rel}: broken link or picture: {link}")

    weeks = sorted(re.findall(r"week-(\d{4}-\d{2}-\d{2})\.html", " ".join(x.name for x in root.glob("week-*.html"))))
    if not weeks:
        problems.append("No prayer weeks (week-YYYY-MM-DD.html) found")
    else:
        newest = weeks[-1]
        for pre in ("", "af/"):  # this week's prayer has its own page since 16 Dec 2026; the home page shows its card
            pr, idx = root / pre / "prayer.html", root / pre / "index.html"
            if pr.exists() and f"stamp-{newest}-" not in pr.read_text(encoding="utf-8"):
                problems.append(f"{pre}prayer.html doesn't show the newest week ({newest})")
            if idx.exists() and f"cards/{newest}-" not in idx.read_text(encoding="utf-8"):
                problems.append(f"{pre}index.html doesn't show the newest week's card ({newest})")


def phone(root, problems):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        problems.append("--phone needs Playwright (pip install playwright; python -m playwright install chromium)")
        return
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    pages = [pre + n for pre in ("", "af/") for n in MAIN] + ["study.html#s1", "af/study.html#s1"]
    pages += [rel for rel, _ in html_pages(root) if rel.startswith("articles/")][:3]
    with sync_playwright() as pw:
        exe = next((c for c in ("/usr/bin/google-chrome", "/usr/bin/chromium") if pathlib.Path(c).exists()), None)
        browser = pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch()
        pg = browser.new_page(viewport={"width": 360, "height": 800})
        errors = []
        pg.on("pageerror", lambda err: errors.append(str(err)))
        for rel in pages:
            errors.clear()
            pg.goto(base + rel)
            pg.wait_for_timeout(600)
            width = pg.evaluate("document.documentElement.scrollWidth")
            if width > 362:
                wide = pg.evaluate("""() => [...document.querySelectorAll('main *')].filter(e => e.offsetParent &&
                    e.getBoundingClientRect().right > innerWidth + 1).slice(-1).map(e => e.tagName + '.' + e.className)[0] || ''""")
                problems.append(f"{rel}: slides sideways on a phone ({width}px wide, {wide})")
            for err in errors:
                problems.append(f"{rel}: script error: {err[:120]}")
        browser.close()
    server.shutdown()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = pathlib.Path(args[0] if args else "site").resolve()
    problems = []
    check(root, problems)
    if "--phone" in sys.argv:
        phone(root, problems)
    if problems:
        print(f"SITE CHECK FAILED: {len(problems)} problem(s). Do not publish until these are fixed:")
        print("\n".join("  - " + p for p in problems))
        sys.exit(1)
    print(f"Site check passed: {root.name or root}")
