# -*- coding: utf-8 -*-
"""DoDi VOD - risolve gli id dei servizi di streaming gratuiti in URL riproducibili.

Ogni id ha prefisso "servizio:...":  pluto:ch:<id> pluto:ep:<id> samsung:<id>
rai:<cont o path> vvvvid:<season>:<ep> mediast:<guid> rakuten:<id>

Restituisce un dict: {"url", "manifest": "hls"|"mpd"|"mp4", "headers": str|None, "drm": licenza|None}
Nessuna dipendenza da Kodi: testabile e riusabile dai generatori su GitHub.
"""
import json
import re
import urllib.parse
import urllib.request
import uuid

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
REF_VVVVID = "https://www.vvvvid.it/"


class StreamError(Exception):
    pass


def _req(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def get_json(url, headers=None, timeout=30):
    with _req(url, headers, timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def get_final_url(url, headers=None, timeout=30):
    with _req(url, headers, timeout) as r:
        return r.geturl()


def find_key(obj, *keys):
    if isinstance(obj, dict):
        for k in keys:
            if obj.get(k):
                return obj[k]
        for v in obj.values():
            found = find_key(v, *keys)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_key(v, *keys)
            if found:
                return found
    return None


def headers_str(**kw):
    return "&".join("%s=%s" % (k, urllib.parse.quote(str(v), safe="")) for k, v in kw.items() if v)


PLUTO_STITCH = "https://service-stitcher.clusters.pluto.tv/v1/stitch/hls"


def _pluto_device_url(kind, pid):
    return ("%s/%s/%s/master.m3u8?deviceType=web&deviceId=%s&sid=%s"
            % (PLUTO_STITCH, kind, pid, uuid.uuid4().hex, uuid.uuid4().hex))


def pluto_resolve_live(ch_id):
    try:
        d = get_json("https://api.pluto.tv/v2/channels?deviceType=web")
        for ch in d:
            if str(ch.get("id")) != str(ch_id):
                continue
            tpl = find_key(ch, "url")
            if tpl:
                url = str(tpl)
                for var, val in (("{device.id}", uuid.uuid4().hex), ("{device.sid}", uuid.uuid4().hex),
                                 ("{device.type}", "web"), ("{device.make}", "Chrome"),
                                 ("{device.model}", "Chrome"), ("{device.dnt}", "false"),
                                 ("{app.version}", "5.15.0")):
                    url = url.replace(var, val)
                return url
    except Exception:
        pass
    return _pluto_device_url("channel", ch_id)


def pluto_resolve_ep(ep_id):
    return _pluto_device_url("episode", ep_id)


def samsung_resolve(ch_id, country="IT"):
    did = str(uuid.uuid4()).upper()
    d = get_json("https://api.samsungtvplus.com/v2.4/channels?country_code=%s&device_id=%s"
                 % (country, did))
    for s in d.get("services") or d.get("channels") or []:
        if str(s.get("id")) == str(ch_id):
            hls = (s.get("live_url") or find_key(s, "hls", "stream_url", "playback_url"))
            if hls:
                return hls
    raise StreamError("canale Samsung %s non trovato" % ch_id)


RAI_RELINKER = "https://mediapolis.rai.it/relinker/relinkerServlet.htm?cont="


def rai_resolve(cont_id):
    return get_final_url(RAI_RELINKER + str(cont_id))


def rai_resolve_path(path):
    url = path if path.startswith("http") else "https://www.raiplay.it" + path
    d = get_json(url)
    content = find_key(d, "content_url")
    if not content:
        raise StreamError("content_url non trovato in %s" % path)
    if "relinker" in str(content):
        cont = re.search(r"cont=(\d+)", str(content))
        if not cont:
            raise StreamError("cont non trovato nel relinker")
        return get_final_url(RAI_RELINKER + cont.group(1))
    return content


def _vvvvid_conn():
    d = get_json("https://www.vvvvid.it/vvvvid/0/get_initial_configuration")
    conn = find_key(d, "conn_id")
    if not conn:
        raise StreamError("conn_id VVVVID mancante")
    return conn


def vvvvid_resolve(season_id, ep_id):
    conn = _vvvvid_conn()
    d = get_json("https://www.vvvvid.it/vvvvid/0/episodes?season_id=%s&conn_id=%s" % (season_id, conn))
    for ep in (d.get("data") or []):
        if str(ep.get("episode_id") or ep.get("video_id")) != str(ep_id):
            continue
        info = ep.get("embed_info")
        if not info:
            break
        return info if str(info).startswith("http") else "https://www.vvvvid.it" + str(info)
    raise StreamError("episodio VVVVID %s non trovato" % ep_id)


FEED = "https://feed.entertainment.tv.theplatform.eu/f/PR1GhC"


def mediast_resolve(guid):
    d = get_json("%s/mediaset-prod-all-media?byGuid=%s" % (FEED, urllib.parse.quote(str(guid))))
    m = re.search(r"https?://[^\"']+?\.m3u8[^\"']*", json.dumps(d))
    if not m:
        raise StreamError("stream Mediaset non trovato per %s (forse DRM o non disponibile)" % guid)
    return m.group(0)


GIZMO = "https://gizmo.rakuten.tv"


def rakuten_resolve(content_id):
    d = get_json("%s/v3/me/streamings?content_id=%s&device_identifier=web"
                 % (GIZMO, urllib.parse.quote(str(content_id))))
    text = json.dumps(d)
    m = re.search(r"https?://[^\"']+?\.m3u8[^\"']*", text) or re.search(r"https?://[^\"']+?\.mpd[^\"']*", text)
    if not m:
        raise StreamError("stream Rakuten non trovato per %s" % content_id)
    return m.group(0)


SERVICES = ("pluto", "samsung", "rai", "vvvvid", "mediast", "rakuten")


def service_of(iid):
    return iid.split(":", 1)[0] if ":" in iid else ""


def resolve(iid):
    parts = iid.split(":")
    svc = parts[0]
    if svc == "pluto" and len(parts) >= 3:
        url = pluto_resolve_live(parts[2]) if parts[1] == "ch" else pluto_resolve_ep(parts[2])
        return {"url": url, "manifest": "hls", "headers": None, "drm": None}
    if svc == "samsung" and len(parts) >= 2:
        return {"url": samsung_resolve(parts[1]), "manifest": "hls", "headers": None, "drm": None}
    if svc == "rai" and len(parts) >= 2:
        key = ":".join(parts[1:])
        url = rai_resolve(key) if key.isdigit() else rai_resolve_path(key)
        manifest = "hls" if ".m3u8" in url else ("mpd" if ".mpd" in url else "mp4")
        return {"url": url, "manifest": manifest,
                "headers": headers_str(Referer="https://www.raiplay.it/", **{"User-Agent": UA}), "drm": None}
    if svc == "vvvvid" and len(parts) >= 3:
        url = vvvvid_resolve(parts[1], parts[2])
        manifest = "hls" if ".m3u8" in url else "mp4"
        return {"url": url, "manifest": manifest,
                "headers": headers_str(Referer=REF_VVVVID, **{"User-Agent": UA}), "drm": None}
    if svc == "mediast" and len(parts) >= 2:
        return {"url": mediast_resolve(":".join(parts[1:])), "manifest": "hls",
                "headers": headers_str(**{"User-Agent": UA}), "drm": None}
    if svc == "rakuten" and len(parts) >= 2:
        url = rakuten_resolve(":".join(parts[1:]))
        return {"url": url, "manifest": "mpd" if ".mpd" in url else "hls",
                "headers": headers_str(**{"User-Agent": UA}), "drm": None}
    raise StreamError("id non riconosciuto: %s" % iid)
