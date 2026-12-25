"""Collect the full-length videos (no Shorts) of both YouTube channels into videos/videos.json,
with a local copy of each thumbnail. Uses YouTube's public feeds: no login, no API key.
Keeps every video it has ever seen, so the list grows beyond the feed's latest 15.

It then writes the cards straight into videos.html and af/videos.html (between the <!--vlist--> markers),
so the Videos page shows its list without any script. `--html-only` skips YouTube and only rewrites the
pages from the saved list (used right after the Monday publish replaces the pages).
The cards must match video_cards() in tools/build_site.py of the private repository."""
import html
import json
import pathlib
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "videos"
CHANNELS = {"rt": "UCcIdDcBKbOEYKIwoygJ35UA", "jn": "UCFKqYDMDdEB9RnDT9EMnRYw"}
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}
UA = {"User-Agent": "Mozilla/5.0 (reachingtowards.github.io video list)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return r.read()


MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                  "October", "November", "December"],
          "af": ["Januarie", "Februarie", "Maart", "April", "Mei", "Junie", "Julie", "Augustus", "September",
                 "Oktober", "November", "Desember"]}
GRID = re.compile(r'(<div class="vgrid" data-ch="(rt|jn)" data-watch="([^"]*)" data-lang="(en|af)">)'
                  r'<!--vlist-->.*?<!--/vlist-->', re.S)


def cards(videos, ch, lang, watch, prefix):
    e = lambda x: html.escape(str(x), quote=True)
    out = []
    for v in [v for v in videos if v.get("channel") == ch][:12]:
        y, m, d = v["published"].split("-")
        out.append(f'<a class="vcard" href="https://www.youtube.com/watch?v={e(v["id"])}" rel="noopener">'
                   f'<img src="{prefix}videos/thumbs/{e(v["id"])}.jpg" alt="" loading="lazy" width="320" height="180">'
                   f'<p class="kicker">{int(d)} {MONTHS[lang][int(m) - 1]} {y}</p><h4 aria-level="3">{e(v["title"])}</h4>'
                   f'<span class="vgo">{watch} →</span></a>')
    return "".join(out)


def write_pages(videos):
    """Put the cards into the published Videos pages. Leaves a page alone if it has no markers yet,
    and keeps the page's own 'no videos' note when a channel has none."""
    for page, prefix in (("videos.html", ""), ("af/videos.html", "../")):
        f = ROOT / page
        if not f.exists():
            continue
        doc = f.read_text(encoding="utf-8")
        def fill(m):
            body = cards(videos, m.group(2), m.group(4), m.group(3), prefix)
            return m.group(0) if not body else f"{m.group(1)}<!--vlist-->{body}<!--/vlist-->"
        new = GRID.sub(fill, doc)
        if new != doc:
            f.write_text(new, encoding="utf-8")
            print("updated", page)


def main():
    path = OUT / "videos.json"
    known = {v["id"]: v for v in json.loads(path.read_text())} if path.exists() else {}
    if "--html-only" in sys.argv:
        write_pages(sorted(known.values(), key=lambda v: v["published"], reverse=True))
        return
    for ch, cid in CHANNELS.items():
        try:
            feed = ET.fromstring(get("https://www.youtube.com/feeds/videos.xml?playlist_id=UULF" + cid[2:]))
        except Exception as exc:  # one channel's feed failing must not blank the page: keep what we have
            print("feed failed for", ch, exc)
            continue
        for e in feed.findall("a:entry", NS):
            vid = e.findtext("yt:videoId", namespaces=NS)
            desc = (e.findtext("media:group/media:description", default="", namespaces=NS) or "").strip()
            first = next((l.strip() for l in desc.splitlines() if l.strip()), "")
            known[vid] = {"id": vid, "channel": ch, "title": e.findtext("a:title", namespaces=NS),
                          "published": e.findtext("a:published", namespaces=NS)[:10],
                          "blurb": first[:220]}
            thumb = OUT / "thumbs" / f"{vid}.jpg"
            if not thumb.exists():
                try:
                    thumb.write_bytes(get(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"))
                except Exception as exc:
                    print("no thumbnail for", vid, exc)
    videos = sorted(known.values(), key=lambda v: v["published"], reverse=True)
    path.write_text(json.dumps(videos, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(videos), "videos")
    write_pages(videos)


if __name__ == "__main__":
    main()
