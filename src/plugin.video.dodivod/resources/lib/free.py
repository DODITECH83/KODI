# -*- coding: utf-8 -*-
"""DoDi VOD - contenuti gratuiti di RaiPlay e Pluto TV, letti dal dispositivo (con l'IP dell'utente).

Tutti i flussi sono quelli che i siti ufficiali danno a chiunque, senza accesso e senza DRM
(verificato con la diagnosi sul dispositivo: Pluto = HLS, RaiPlay = HLS/mp4). Nessuna dipendenza da Kodi.
I servizi non sono affiliati a DoDi VOD: gli indirizzi possono cambiare senza preavviso.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
RAI = "https://www.raiplay.it"
PLUTO_CH = "https://api.pluto.tv/v2/channels?deviceType=web"
PLUTO_VOD = "https://api.pluto.tv/v3/vod/categories?deviceType=web&includeItems=true"
PLUTO_SEASONS = "https://service-vod.clusters.pluto.tv/v3/vod/series/%s/seasons?deviceType=web"
CACHE_TTL = 3600


class FreeError(Exception):
    pass


def _open(url, headers=None, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def get_json(url, headers=None, timeout=25):
    with _open(url, headers, timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def nq(u):
    return str(u).split("?")[0]


class Cache:
    """Piccola cache su disco: evita di riscaricare gli elenchi a ogni apertura di cartella."""

    def __init__(self, folder, ttl=CACHE_TTL):
        self.folder, self.ttl = folder, ttl

    def _path(self, key):
        return os.path.join(self.folder, re.sub(r"[^A-Za-z0-9_.-]", "_", key) + ".json")

    def get(self, key, fetch):
        p = self._path(key)
        try:
            if os.path.exists(p) and time.time() - os.path.getmtime(p) < self.ttl:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        data = fetch()
        try:
            os.makedirs(self.folder, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
        return data


def find_first(obj, key, depth=0):
    if depth > 8:
        return None
    if isinstance(obj, dict):
        if obj.get(key):
            return obj[key]
        for v in obj.values():
            r = find_first(v, key, depth + 1)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj[:40]:
            r = find_first(v, key, depth + 1)
            if r:
                return r
    return None


def _img(o):
    """Percorso di un'immagine da campi di forme diverse."""
    if isinstance(o, str):
        return o
    if isinstance(o, dict):
        for k in ("path", "landscape", "portrait", "square", "url"):
            if o.get(k):
                return _img(o[k])
        for v in o.values():
            r = _img(v)
            if r:
                return r
    if isinstance(o, list):
        for v in o:
            r = _img(v)
            if r:
                return r
    return ""


def _abs(base, p):
    if not p:
        return ""
    if p.startswith("//"):
        return "https:" + p
    if p.startswith("/"):
        return base + p
    return p


# ============================================================ PLUTO TV
def pluto_channels(cache):
    raw = cache.get("pluto_channels", lambda: get_json(PLUTO_CH))
    out = []
    for c in raw:
        if not isinstance(c, dict) or not c.get("_id"):
            continue
        out.append({"id": c["_id"], "name": c.get("name", ""), "num": c.get("number") or 0,
                    "cat": c.get("category") or "Altro", "plot": c.get("summary") or "",
                    "thumb": _img(c.get("colorLogoPNG")) or _img(c.get("logo")) or _img(c.get("featuredImage"))})
    out.sort(key=lambda x: (x["num"] or 9999, x["name"]))
    return out


def pluto_categories(cache):
    raw = cache.get("pluto_vod", lambda: get_json(PLUTO_VOD, timeout=40))
    out = []
    for c in raw.get("categories") or []:
        items = []
        for it in c.get("items") or []:
            if not it.get("_id") or it.get("type") not in ("movie", "series"):
                continue
            dur = it.get("originalContentDuration") or it.get("duration") or 0
            m = re.search(r"/episode/([0-9a-f]{24})/", json.dumps(it.get("stitched") or {}))
            items.append({"id": it["_id"], "play": m.group(1) if m else it["_id"], "name": it.get("name", ""), "type": it["type"],
                          "plot": it.get("description") or it.get("summary") or "",
                          "thumb": _img(it.get("featuredImage")) or _img(it.get("poster16_9")) or _img(it.get("covers")),
                          "dur": int(dur / 1000) if dur and dur > 100000 else int(dur or 0),
                          "genre": it.get("genre") or ""})
        if items:
            out.append({"id": c.get("_id") or c.get("name"), "name": c.get("name", ""), "items": items})
    return out


def pluto_seasons(series_id, cache):
    raw = cache.get("pluto_series_" + series_id, lambda: get_json(PLUTO_SEASONS % series_id))
    out = []
    for s in raw.get("seasons") or []:
        eps = []
        for e in s.get("episodes") or []:
            if not e.get("_id"):
                continue
            dur = e.get("duration") or e.get("originalContentDuration") or 0
            eps.append({"id": e["_id"], "name": e.get("name", ""), "plot": e.get("description") or "",
                        "num": e.get("number") or 0, "dur": int(dur / 1000) if dur > 100000 else int(dur),
                        "thumb": _img(e.get("featuredImage")) or _img(e.get("poster16_9")) or _img(e.get("covers"))})
        eps.sort(key=lambda x: x["num"])
        out.append({"n": s.get("number") or len(out) + 1, "episodes": eps})
    out.sort(key=lambda x: x["n"])
    return out


def pluto_boot():
    cid = str(uuid.uuid4())
    url = ("https://boot.pluto.tv/v4/start?appName=web&appVersion=9.16.0&deviceVersion=126.0.0&deviceModel=web"
           "&deviceMake=chrome&deviceType=web&clientID=%s&clientModelNumber=1.0.0&serverSideAds=false"
           "&drmCapabilities=widevine%%3AL3&architecture=" % cid)
    b = get_json(url, timeout=25)
    tok = b.get("sessionToken")
    if not tok:
        raise FreeError("Pluto: token non ricevuto")
    srv = b.get("servers") or {}
    return {"token": tok, "params": b.get("stitcherParams") or "", "stitcher": srv.get("stitcher") or ""}


def _is_hls(url):
    try:
        with _open(url, timeout=25) as r:
            return r.read(16).lstrip().startswith(b"#EXTM3U")
    except Exception:
        return False


def pluto_stream(kind, pid):
    """kind: 'channel' | 'episode'. Restituisce l'URL HLS col token anonimo (lo stesso del sito web)."""
    boot = pluto_boot()
    hosts = [h for h in (boot["stitcher"], "https://service-stitcher-ipv4.clusters.pluto.tv") if h]
    tail = "%s&jwt=%s&masterJWTPassthrough=true" % (boot["params"], boot["token"])
    for host in hosts:
        for pre in ("/v2/stitch/hls/", "/stitch/hls/"):
            u = "%s%s%s/%s/master.m3u8?%s" % (host, pre, kind, pid, tail)
            if _is_hls(u):
                return {"url": u, "manifest": "hls", "live": kind == "channel"}
    raise FreeError("Pluto: flusso non disponibile (%s)" % kind)


# ============================================================ RAIPLAY
def rai_json(path, cache=None):
    p = path if path.startswith("/") else "/" + path
    if cache is None:
        return get_json(RAI + p)
    return cache.get("rai_" + p, lambda: get_json(RAI + p))


def _rai_norm(it):
    """Trasforma un elemento RaiPlay in {title, path, cu, thumb, plot, kind}."""
    if not isinstance(it, dict):
        return None
    title = it.get("name") or it.get("title") or it.get("toptitle") or it.get("channel") or ""
    if it.get("subtitle") and it.get("subtitle") != title:
        title = "%s - %s" % (title, it["subtitle"]) if title else it["subtitle"]
    typ = str(it.get("type") or "")
    cu = None
    v = it.get("video")
    if isinstance(v, dict):
        cu = v.get("content_url")
    cu = cu or it.get("content_url")
    path = it.get("path_id") or it.get("program_path_id") or ""
    thumb = _abs(RAI, _img(it.get("images")) or _img(it.get("image")) or "")
    plot = it.get("description") or it.get("program_description") or ""
    if "Dirett" in typ or it.get("unicast_url") or it.get("multicast_url"):
        kind = "video" if (cu or path) else None
    elif cu or "Video" in typ:
        kind = "video"
    elif path:
        kind = "folder"
    else:
        kind = None
    if not kind or not title:
        return None
    return {"title": title, "path": path, "cu": cu, "thumb": thumb, "plot": plot, "kind": kind}


def rai_index_blocks(cache):
    idx = rai_json("/index.json", cache)
    out = []
    for bi, b in enumerate(idx.get("contents") or []):
        t = str(b.get("type") or "")
        if any(x in t for x in ("Hero", "Marketing", "Servizi Utente")):
            continue
        items = [x for x in (_rai_norm(i) for i in (b.get("contents") or [])) if x]
        if items:
            out.append({"i": bi, "name": (b.get("name") or t).strip(), "live": "Dirett" in t, "items": items})
    return out


def rai_live(cache):
    for b in rai_index_blocks(cache):
        if b["live"]:
            return b["items"]
    return []


def rai_children(path, cache):
    """Elenco di un programma/gruppo: cartelle (stagioni, raccolte) ed episodi."""
    data = rai_json(path, cache)
    out, seen = [], set()

    def add(it):
        n = _rai_norm(it)
        if not n:
            return
        k = n["path"] or n["cu"] or n["title"]
        if k in seen or n["path"] == path:
            return
        seen.add(k)
        out.append(n)

    def walk(o, depth=0):
        if depth > 4 or not isinstance(o, dict):
            return
        for key in ("blocks", "sets", "items", "contents"):
            for x in o.get(key) or []:
                if not isinstance(x, dict):
                    continue
                if key in ("blocks", "sets") and (x.get("sets") or x.get("items") or x.get("contents") or x.get("blocks")) \
                        and not x.get("path_id"):
                    walk(x, depth + 1)
                else:
                    add(x)

    multi = [b for b in (data.get("blocks") or []) if "Multimedia" in str(b.get("type") or "")]
    if multi:
        for b in multi:
            walk({"sets": b.get("sets") or [], "items": b.get("items") or [], "contents": b.get("contents") or []})
    else:
        walk(data)
    if not out and data.get("first_item_path"):
        add({"name": data.get("name", ""), "path_id": data["first_item_path"], "type": "RaiPlay Video Item"})
    return out


def rai_content_url(cu, path):
    if cu:
        return cu
    if not path:
        raise FreeError("RaiPlay: indirizzo del video mancante")
    cu = find_first(rai_json(path), "content_url")
    if not cu:
        raise FreeError("RaiPlay: video non trovato in %s" % nq(path))
    return cu


def rai_stream(cu, path=""):
    u = rai_content_url(cu, path)
    u = u if u.startswith("http") else RAI + u
    url, live = "", False
    try:
        j = get_json(u + ("&" if "?" in u else "?") + "output=62")
        v = j.get("video") if isinstance(j, dict) else None
        url = v[0] if isinstance(v, list) and v else (v if isinstance(v, str) else "")
        live = bool(j.get("is_live")) if isinstance(j, dict) else False
    except Exception:
        url = ""
    if not url:
        with _open(u) as r:
            url = r.geturl()
    ext = nq(url).rsplit(".", 1)[-1].lower()
    man = "mpd" if ext == "mpd" else ("mp4" if ext == "mp4" else "hls")
    return {"url": url, "manifest": man, "live": live}
