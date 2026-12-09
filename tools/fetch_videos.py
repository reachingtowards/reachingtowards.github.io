"""Collect the full-length videos (no Shorts) of both YouTube channels into videos/videos.json,
with a local copy of each thumbnail. Uses YouTube's public feeds: no login, no API key.
Keeps every video it has ever seen, so the list grows beyond the feed's latest 15."""
import json
import pathlib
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


def main():
    path = OUT / "videos.json"
    known = {v["id"]: v for v in json.loads(path.read_text())} if path.exists() else {}
    for ch, cid in CHANNELS.items():
        feed = ET.fromstring(get("https://www.youtube.com/feeds/videos.xml?playlist_id=UULF" + cid[2:]))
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


if __name__ == "__main__":
    main()
