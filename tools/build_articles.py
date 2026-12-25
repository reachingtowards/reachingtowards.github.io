"""Turn the articles written in the editor (articles/*.md) into web pages.

For each article that is not a draft, fills article-template.html (made by the weekly site
build) and writes articles/<name>.html. Also writes articles/index.json for the Articles page and
articles/sitemap.xml for search engines (robots.txt points to it), and puts the list of articles into
articles.html and af/articles.html themselves (between the <!--alist--> markers).
Runs automatically whenever an article or the template changes."""
import html
import json
import pathlib
import re

import markdown
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://reachingtowards.org/"
ART = ROOT / "articles"
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                 "October", "November", "December"],
          "af": ["Januarie", "Februarie", "Maart", "April", "Mei", "Junie", "Julie", "Augustus", "September",
                 "Oktober", "November", "Desember"]}


def nice(d, l):
    y, m, day = str(d)[:10].split("-")
    return f"{int(day)} {MONTHS[l][int(m) - 1]} {y}"


def read(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    meta = (yaml.safe_load(m.group(1)) if m else {}) or {}
    body = m.group(2) if m else text
    return meta, body


def absolute(path):
    """Link previews (WhatsApp, Facebook) need the picture's full address."""
    path = str(path)
    return path if path.startswith("http") else "https://reachingtowards.org/" + path.lstrip("/")


def video_thumb(body):
    """The picture of the first YouTube video an article links to, if the Videos page has it (videos/thumbs/)."""
    m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})", body)
    return f"videos/thumbs/{m.group(1)}.jpg" if m and (ROOT / f"videos/thumbs/{m.group(1)}.jpg").exists() else ""


def card(a, lang, part, up):
    e = lambda s: html.escape(str(s or ""), quote=True)
    pic = a["image"] or a["thumb"]
    if pic and not pic.startswith("http"):
        pic = "/" + pic.lstrip("/")
    kicker = " · ".join(x for x in (part, a["author"], nice(a["date"], lang) if a["date"] else "") if x)
    return (f'<a class="acard" href="{up}articles/{e(a["slug"])}.html">'
            + (f'<img src="{e(pic)}" alt="" loading="lazy" width="320" height="180">' if pic else "")
            + f'<div class="acard-w"><p class="kicker">{e(kicker)}</p><h4 aria-level="3">{e(a["title"])}</h4>'
            + (f'<p class="acard-x">{e(a["summary"])}</p>' if a["summary"] else "") + "</div></a>")


def groups(items, lang, words, up):
    """Newest first in; out: each series together (part 1 first), then the single articles."""
    e = lambda s: html.escape(str(s or ""), quote=True)
    series, single, out = {}, [], []
    for a in items:
        if a["project"]:
            series.setdefault(a["project"], []).insert(0, a)
        else:
            single.append(a)

    def section(title, arts, numbered):
        cards = "".join(card(a, lang, words["part"].replace("{n}", str(i)) if numbered else "", up) for i, a in enumerate(arts, 1))
        out.append(f'<section class="aseries"><h3 class="section" aria-level="2">{e(title)}</h3><div class="agrid">{cards}</div></section>')
    for name, arts in series.items():
        if len(arts) > 1:
            section(name, arts, True)
        else:
            single += arts
    if single:
        section(words["more"], sorted(single, key=lambda a: a["date"], reverse=True), False)
    return "".join(out)


def fill_lists(index):
    """Write the list into the Articles pages, so it is there without a script (search engines, AI tools, slow phones)."""
    for name, up in (("articles.html", ""), ("af/articles.html", "../")):
        f = ROOT / name
        if not f.exists() or not index:
            continue

        def fill(m):
            lang = m.group(2)
            words = {k: html.unescape(re.search(rf'data-{k}="([^"]*)"', m.group(1)).group(1)) for k in ("more", "part", "other")}
            mine, rest = [a for a in index if a["language"] == lang], [a for a in index if a["language"] != lang]
            other = (f'<details class="aother"{"" if mine else " open"}><summary>{html.escape(words["other"].replace("{n}", str(len(rest))))}</summary>'
                     f'{groups(rest, lang, words, up)}</details>' if rest else "")
            return f"{m.group(1)}<!--alist-->{groups(mine, lang, words, up)}{other}<!--/alist-->"
        doc = f.read_text(encoding="utf-8")
        new = re.sub(r'(<div class="alist" data-lang="(en|af)"[^>]*>)<!--alist-->.*?<!--/alist-->', fill, doc, flags=re.S)
        if new != doc:
            f.write_text(new, encoding="utf-8")


def main():
    template = (ROOT / "article-template.html").read_text(encoding="utf-8")
    index, keep = [], set()
    for md in sorted(ART.glob("*.md")):
        meta, body = read(md)
        if meta.get("draft") or not meta.get("title"):
            continue
        lang = meta.get("language") if meta.get("language") in ("en", "af") else "en"
        date = str(meta.get("date") or "")[:10]
        e = lambda s: html.escape(str(s or ""), quote=True)
        head = f'<p class="kicker">{e(meta.get("project") or "")}{" · " if meta.get("project") and date else ""}{e(nice(date, lang) if date else "")}</p>'
        head += f'<h1 class="art-title">{e(meta["title"])}</h1>'
        if meta.get("summary"):
            head += f'<p class="art-summary">{e(meta["summary"])}</p>'
        if meta.get("author"):
            head += f'<p class="art-by">{"Deur" if lang == "af" else "By"} {e(meta["author"])}</p>'
        if meta.get("image"):
            head += f'<img class="art-image" src="{e(meta["image"])}" alt="">'
        content = markdown.markdown(body, extensions=["extra", "sane_lists", "smarty"])
        image = absolute(meta.get("image") or video_thumb(body) or ("cards/jaag-na.jpg" if lang == "af" else "cards/reaching-towards.jpg"))
        # Tells search engines this page is an article: headline, date, language, picture and who wrote it.
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": str(meta["title"])[:110],
              "inLanguage": lang, "image": image, "url": SITE + f"articles/{md.stem}.html",
              "mainEntityOfPage": SITE + f"articles/{md.stem}.html",
              "author": ({"@type": "Person", "name": str(meta["author"])} if meta.get("author")
                         else {"@type": "Organization", "name": "Reaching Towards", "url": SITE}),
              "publisher": {"@type": "Organization", "name": "Reaching Towards", "url": SITE,
                            "logo": {"@type": "ImageObject", "url": SITE + "assets/img/logo-sepia.png"}}}
        if date:
            ld["datePublished"] = date
        if meta.get("summary"):
            ld["description"] = str(meta["summary"])
        if meta.get("project"):
            ld["isPartOf"] = {"@type": "CreativeWorkSeries", "name": str(meta["project"])}
        jsonld = ('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>\n")
        page = (template.replace("{{TITLE}} · Reaching Towards · Jaag Na", e(meta["title"]) + (" · Jaag Na" if lang == "af" else " · Reaching Towards"))
                .replace("{{TITLE}}", e(meta["title"]))
                .replace("{{DESCRIPTION}}", e(meta.get("summary") or meta["title"]))
                .replace("{{SLUG}}", e(md.stem))
                .replace("{{JSONLD}}", jsonld)
                .replace("{{IMAGE}}", e(image))
                .replace("{{LANG}}", lang)
                .replace("{{ARTICLE}}", f'<header class="art-head">{head}</header><div class="art-body">{content}</div>'))
        out = ART / f"{md.stem}.html"
        out.write_text(page, encoding="utf-8")
        keep.add(out.name)
        index.append({"slug": md.stem, "title": meta["title"], "date": date, "language": lang,
                      "summary": meta.get("summary") or "", "image": meta.get("image") or "",
                      "project": meta.get("project") or "", "thumb": video_thumb(body), "author": meta.get("author") or ""})
    for old in ART.glob("*.html"):
        if old.name not in keep:
            old.unlink()
    index.sort(key=lambda a: a["date"], reverse=True)
    (ART / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    (ART / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join("<url><loc>" + SITE + "articles/" + a["slug"] + ".html</loc>"
                  + ("<lastmod>" + a["date"] + "</lastmod>" if a["date"] else "") + "</url>\n" for a in index)
        + "</urlset>\n", encoding="utf-8")
    fill_lists(index)
    print(len(index), "articles published")


if __name__ == "__main__":
    main()
