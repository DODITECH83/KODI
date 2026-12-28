# -*- coding: utf-8 -*-
"""Come si riproduce ogni documentario. Senza Kodi."""
import json
import urllib.parse
import urllib.request

UA = "DoDiDocumentari/1.0 (github.com/DODITECH83/KODI)"
VIDEO_EXT = (".mp4", ".m4v", ".mkv", ".ogv", ".webm", ".avi", ".mov", ".mpg", ".mpeg")
BIG = 1500 * 1024 * 1024   # oltre 1,5 GB si preferisce una copia piu' leggera, se esiste


def youtube_url(iid):
    return "plugin://plugin.video.youtube/play/?video_id=" + iid.split(":", 1)[1]


def pick_archive(ident, meta):
    """Sceglie il file video migliore e i sottotitoli da 'metadata' di Internet Archive."""
    files = [f for f in (meta or {}).get("files", []) if isinstance(f, dict) and f.get("name")]
    vids = []
    for f in files:
        n = f["name"].lower()
        if not n.endswith(VIDEO_EXT) or "_thumb" in n or n.endswith("_sample.mp4") or "/" in f["name"]:
            continue
        try:
            size = int(f.get("size") or 0)
        except ValueError:
            size = 0
        vids.append((f["name"], size, n.endswith((".mp4", ".m4v"))))
    if not vids:
        return "", []
    mp4 = [v for v in vids if v[2]] or vids
    ok = [v for v in mp4 if v[1] <= BIG] or mp4
    ok.sort(key=lambda v: v[1], reverse=True)
    best = ok[0] if ok[0][1] <= BIG else min(ok, key=lambda v: v[1])
    base = "https://archive.org/download/%s/" % urllib.parse.quote(ident)
    subs = [base + urllib.parse.quote(f["name"]) for f in files if f["name"].lower().endswith((".srt", ".vtt")) and "/" not in f["name"]]
    return base + urllib.parse.quote(best[0]), subs[:6]


def archive_stream(iid, fetch=None):
    ident = iid.split(":", 1)[1]
    url = "https://archive.org/metadata/" + urllib.parse.quote(ident)
    if fetch:
        meta = fetch(url)
    else:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            meta = json.loads(r.read().decode("utf-8"))
    return pick_archive(ident, meta)


def youtube_web(iid):
    return "https://www.youtube.com/watch?v=" + iid.split(":", 1)[1]


def use_official_app(mode, is_android):
    """mode: 0 automatico (app ufficiale su Android), 1 add-on YouTube di Kodi, 2 app ufficiale."""
    try:
        mode = int(mode or 0)
    except (TypeError, ValueError):
        mode = 0
    return bool(is_android) if mode == 0 else mode == 2


def android_intent(iid):
    return 'StartAndroidActivity("","android.intent.action.VIEW","","%s")' % youtube_web(iid)
