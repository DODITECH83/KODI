#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DoDi Karaoke - prepara karaoke/catalogo.json dai canali dichiarati in karaoke/sources.json.

Non copia nessun video: il catalogo contiene solo titolo, canale, durata e l'id per riprodurlo
dalla sua sede originale (YouTube). Elenco letto con yt-dlp; se non riesce si usa il feed RSS del canale.

Uso:  python3 tools/aggiorna_karaoke.py [sources.json] [catalogo.json]
"""
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "karaoke", "sources.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "karaoke", "catalogo.json")
UA = "Mozilla/5.0 (compatible; DoDiKaraoke/1.0; +https://github.com/DODITECH83/KODI)"
VID = re.compile(r"^[\w-]{11}$")
SKIP = re.compile(r"(#shorts?\b|\btrailer\b|\bteaser\b|\blivestream\b|\blive stream\b)", re.I)


def http(url, headers=None):
    req = urllib.request.Request(url, headers=dict({"User-Agent": UA}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def url_of(src):
    if src.get("playlist_id"):
        return "https://www.youtube.com/playlist?list=" + src["playlist_id"]
    if src.get("channel_id"):
        return "https://www.youtube.com/channel/%s/videos" % src["channel_id"]
    h = (src.get("handle") or "").strip()
    if not h:
        raise ValueError("serve handle, channel_id o playlist_id")
    return "https://www.youtube.com/%s/videos" % (h if h.startswith("@") else "@" + h)


def flatten(info):
    out = []
    for e in (info or {}).get("entries") or []:
        if not e:
            continue
        if e.get("entries"):
            out.extend(flatten(e))
        else:
            out.append(e)
    return out


def via_ytdlp(src):
    import yt_dlp  # noqa
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True,
            "playlistend": int(src.get("max", 20000)), "socket_timeout": 30}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url_of(src), download=False)
    out = []
    for e in flatten(info):
        out.append({"i": e.get("id") or "", "t": e.get("title") or "", "d": e.get("duration"), "p": e.get("timestamp")})
    return out


def channel_id(handle):
    h = handle if handle.startswith("@") else "@" + handle
    page = http("https://www.youtube.com/" + h, {"Cookie": "CONSENT=YES+cb; SOCS=CAI"}).decode("utf-8", "replace")
    for rx in (r'"channelId":"(UC[\w-]{22})"', r'"externalId":"(UC[\w-]{22})"', r"channel_id=(UC[\w-]{22})", r"/channel/(UC[\w-]{22})"):
        m = re.search(rx, page)
        if m:
            return m.group(1)
    raise RuntimeError("canale non trovato: " + handle)


def parse_rss(data):
    ns = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015"}
    out = []
    for e in ET.fromstring(data).findall("a:entry", ns):
        pub = e.findtext("a:published", "", ns)
        p = None
        try:
            from datetime import datetime
            p = int(datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp())
        except Exception:
            pass
        out.append({"i": (e.findtext("y:videoId", "", ns) or "").strip(), "t": e.findtext("a:title", "", ns) or "", "d": None, "p": p})
    return out


def via_rss(src):
    if src.get("playlist_id"):
        u = "https://www.youtube.com/feeds/videos.xml?playlist_id=" + src["playlist_id"]
    else:
        cid = src.get("channel_id") or channel_id(src["handle"])
        u = "https://www.youtube.com/feeds/videos.xml?channel_id=" + cid
    return parse_rss(http(u))


def find_channel(src):
    """Trova un canale dal nome; si tiene solo un canale il cui titolo corrisponde a 'expect' (regex)."""
    import yt_dlp  # noqa
    import urllib.parse
    url = "https://www.youtube.com/results?search_query=%s&sp=EgIQAg%%253D%%253D" % urllib.parse.quote_plus(src["find"])
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True, "playlistend": 15}) as y:
        info = y.extract_info(url, download=False)
    best = None
    for e in flatten(info):
        m = re.search(r"/channel/(UC[\w-]{22})", str(e.get("url") or "")) or re.fullmatch(r"(UC[\w-]{22})", str(e.get("id") or e.get("channel_id") or ""))
        title = e.get("channel") or e.get("title") or e.get("uploader") or ""
        if not m or not title or not re.search(src.get("expect") or re.escape(src["find"]), title, re.I):
            continue
        subs = e.get("channel_follower_count") or 0
        if best is None or subs > best[0]:
            best = (subs, m.group(1), title)
    if not best:
        raise RuntimeError("canale non trovato cercando %r" % src["find"])
    return best[1], best[2]


def clean(items, src):
    out, seen = [], set()
    for it in items:
        i, t = it.get("i") or "", (it.get("t") or "").strip()
        if not VID.match(i) or not t or i in seen or SKIP.search(t):
            continue
        d = it.get("d")
        if d is not None and (d < 60 or d > 2400):
            continue
        seen.add(i)
        rec = {"i": i, "t": t[:140], "c": src["id"]}
        if d:
            rec["d"] = int(d)
        if it.get("p"):
            rec["p"] = int(it["p"])
        out.append(rec)
    return out


def build(sources, fetchers=(via_ytdlp, via_rss), log=print):
    canali, video, report = [], [], []
    for src in sources.get("youtube", []):
        src = dict(src)
        if src.get("find") and not (src.get("handle") or src.get("channel_id") or src.get("playlist_id")):
            try:
                src["channel_id"], found = find_channel(src)
                log("%s: trovato il canale '%s' (%s)" % (src.get("id"), found, src["channel_id"]))
            except Exception as e:  # noqa
                log("%s: %s" % (src.get("id"), e))
                report.append((src.get("id", "?"), 0))
                continue
        if not src.get("id") or not (src.get("handle") or src.get("channel_id") or src.get("playlist_id")):
            log("voce non valida ignorata: %r" % (src,))
            continue
        got, err = [], None
        for f in fetchers:
            try:
                got = clean(f(src), src)
            except Exception as e:  # noqa
                err = "%s: %s" % (f.__name__, e)
                got = []
            if got:
                break
        if not got:
            log("NESSUN video per %s (%s)" % (src["id"], err))
            report.append((src["id"], 0))
            continue
        for rank, rec in enumerate(got):
            rec["o"] = rank
        ch = {"id": src["id"], "n": src.get("nome") or src["id"]}
        if src.get("lingua"):
            ch["l"] = src["lingua"]
        canali.append(ch)
        video.extend(got)
        report.append((src["id"], len(got)))
        log("%s: %d video" % (src["id"], len(got)))
    return {"versione": 1, "aggiornato": int(time.time()), "canali": canali, "video": video}, report


def main():
    with open(SRC, "r", encoding="utf-8") as f:
        sources = json.load(f)
    cat, report = build(sources)
    if not cat["video"]:
        # non sovrascrivere un catalogo buono con uno vuoto
        print("Nessun video trovato: catalogo non modificato.")
        sys.exit(1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, separators=(",", ":"))
    print("Catalogo: %d video, %d canali" % (len(cat["video"]), len(cat["canali"])))
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        with open(s, "a", encoding="utf-8") as f:
            f.write("### Karaoke\n" + "\n".join("- %s: %d video" % r for r in report) + "\n")


if __name__ == "__main__":
    main()
