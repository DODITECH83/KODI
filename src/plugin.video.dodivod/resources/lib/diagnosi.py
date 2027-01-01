# -*- coding: utf-8 -*-
"""DoDi VOD - diagnosi dei servizi di streaming eseguita SUL DISPOSITIVO (con l'IP di casa dell'utente).

Non riproduce nulla e non salva contenuti: per ogni servizio scrive solo se risponde (codice HTTP),
com'e' fatta la risposta (nomi dei campi) e, per un flusso di prova, il tipo (HLS/MPD) e se e' protetto da DRM.
Nessuna dipendenza da Kodi.
"""
import json
import re
import urllib.error
import urllib.request
import uuid

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
RAI_RELINKER = "https://mediapolis.rai.it/relinker/relinkerServlet.htm?cont="
# Canali Rai in diretta (id del relinker usati pubblicamente): servono solo come flusso di prova
RAI_TEST = [("Rai 1", "2606803"), ("Rai 2", "308718"), ("Rai 3", "308709")]

URLS = [
    ("Pluto canali v2", "https://api.pluto.tv/v2/channels?deviceType=web"),
    ("Pluto VOD (api v3)", "https://api.pluto.tv/v3/vod/categories?deviceType=web&includeItems=true"),
    ("Pluto VOD (service v4)", "https://service-vod.clusters.pluto.tv/v4/vod/categories?includeItems=true&deviceType=web&offset=1000&page=1&itemsPerPage=1000"),
    ("Samsung canali", "https://api.samsungtvplus.com/v2.4/channels?country_code=IT&device_id=%s" % str(uuid.uuid4()).upper()),
    ("RaiPlay indice", "https://www.raiplay.it/index.json"),
    ("RaiPlay film", "https://www.raiplay.it/film.json"),
    ("RaiPlay programmi", "https://www.raiplay.it/programmi.json"),
    ("VVVVID configurazione", "https://www.vvvvid.it/vvvvid/0/get_initial_configuration"),
]


def _open(url, timeout=20, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def shape(obj):
    if isinstance(obj, dict):
        return "dict%s" % list(obj.keys())[:14]
    if isinstance(obj, list):
        return "lista(%d) di %s" % (len(obj), shape(obj[0]) if obj else "vuota")
    return type(obj).__name__


def probe_json(name, url):
    try:
        with _open(url) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        return "%s | HTTP %s" % (name, e.code), None
    except Exception as e:
        return "%s | errore %s" % (name, str(e)[:70]), None
    try:
        d = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return "%s | HTTP %s | non e' JSON (%d byte)" % (name, code, len(raw)), None
    extra = ""
    if isinstance(d, dict):
        for k, v in list(d.items())[:6]:
            if isinstance(v, (list, dict)):
                extra += " | %s=%s" % (k, shape(v))
    return "%s | HTTP %s | %s%s" % (name, code, shape(d), extra), d


def manifest_info(url):
    """Scarica un manifest e dice: tipo, DRM si/no, sistemi DRM. Non stampa indirizzi."""
    try:
        with _open(url, 25) as r:
            final = r.geturl()
            head = r.read(200000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return "manifest HTTP %s" % e.code
    except Exception as e:
        return "manifest errore %s" % str(e)[:60]
    low = final.lower()
    if "<mpd" in head[:2000].lower() or ".mpd" in low:
        kind = "MPD"
        systems = sorted(set(re.findall(r'schemeIdUri="urn:(?:uuid|mpeg)[^"]*"', head, re.I)))
        drm = "ContentProtection" in head
        wv = "edef8ba9-79d6-4ace-a3c8-27dcd51d21ed" in head.lower()
        return "tipo=MPD | DRM=%s | Widevine=%s | sistemi=%d" % ("SI" if drm else "no", "si" if wv else "no", len(systems))
    if head.lstrip().startswith("#EXTM3U"):
        drm = "#EXT-X-KEY" in head and "METHOD=NONE" not in head
        sub = "master" if "#EXT-X-STREAM-INF" in head else "media"
        return "tipo=HLS(%s) | cifratura=%s" % (sub, "SI" if drm else "no")
    return "tipo=sconosciuto (%d byte)" % len(head)


def nq(u):
    """Indirizzo senza parametri (niente token nel report)."""
    return str(u).split("?")[0]


def walk_urls(obj, found=None, depth=0):
    found = [] if found is None else found
    if depth > 6:
        return found
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk_urls(v, found, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:6]:
            walk_urls(v, found, depth + 1)
    elif isinstance(obj, str) and obj.startswith("http") and any(x in obj for x in ("stitch", "relinker", "m3u8", "mpd")):
        found.append(obj)
    return found


def get_json(url, timeout=20):
    with _open(url, timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def small_body(url):
    """Risposta breve (es. errore del relinker): la mostra, senza parametri."""
    try:
        with _open(url, 20) as r:
            final = r.geturl()
            b = r.read(600)
        txt = b.decode("utf-8", "replace").replace("\n", " ")
        return "finale=%s | %d byte | %s" % (nq(final), len(b), re.sub(r"\?[^\s\"'<]*", "", txt)[:90])
    except urllib.error.HTTPError as e:
        return "HTTP %s" % e.code
    except Exception as e:
        return "errore %s" % str(e)[:50]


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
        for v in obj[:30]:
            r = find_first(v, key, depth + 1)
            if r:
                return r
    return None


def stream_info(url, headers=None):
    """Tipo di flusso dopo i reindirizzamenti: mp4 / HLS / MPD, e DRM si/no."""
    try:
        with _open(url, 25, headers) as r:
            final = r.geturl()
            low = final.lower().split("?")[0]
            if low.endswith(".mp4"):
                return "mp4 diretto (senza DRM)"
            head = r.read(200000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return "HTTP %s" % e.code
    except Exception as e:
        return "errore %s" % str(e)[:50]
    if "<mpd" in head[:2000].lower():
        return "MPD | DRM=%s" % ("SI" if "ContentProtection" in head else "no")
    if head.lstrip().startswith("#EXTM3U"):
        return "HLS | cifratura=%s" % ("SI" if "#EXT-X-KEY" in head and "METHOD=NONE" not in head else "no")
    return "sconosciuto (%d byte)" % len(head)


def pluto_boot():
    cid = str(uuid.uuid4())
    url = ("https://boot.pluto.tv/v4/start?appName=web&appVersion=9.16.0&deviceVersion=126.0.0&deviceModel=web"
           "&deviceMake=chrome&deviceType=web&clientID=%s&clientModelNumber=1.0.0&serverSideAds=false"
           "&drmCapabilities=widevine%%3AL3&architecture=" % cid)
    return get_json(url, 25)


def pluto_part(out, step):
    step("Pluto accesso")
    try:
        b = pluto_boot()
    except urllib.error.HTTPError as e:
        out.append("- Pluto boot: HTTP %s" % e.code)
        return
    except Exception as e:
        out.append("- Pluto boot: errore %s" % str(e)[:60])
        return
    tok = b.get("sessionToken")
    srv = b.get("servers") or {}
    prm = b.get("stitcherParams") or ""
    out.append("- Pluto boot OK | token=%s | server=%s | parametri=%s" % (
        "si" if tok else "NO", {k: nq(v)[:48] for k, v in srv.items()} if isinstance(srv, dict) else shape(srv),
        [x.split("=")[0] for x in prm.split("&")][:10]))
    if not tok:
        out.append("  campi boot: %s" % list(b.keys())[:12])
        return
    stitcher = (srv.get("stitcher") if isinstance(srv, dict) else None) or "https://cfd-v4-service-stitcher-dplus-use1-1.prd.pluto.tv"
    step("Pluto canale")
    try:
        chs = get_json("https://api.pluto.tv/v2/channels?deviceType=web")
        cid = chs[0].get("_id")
        for label, path in (("v2", "/v2/stitch/hls/channel/%s/master.m3u8"), ("base", "/stitch/hls/channel/%s/master.m3u8")):
            u = "%s%s?%s&jwt=%s&masterJWTPassthrough=true" % (stitcher, path % cid, prm, tok)
            out.append("  canale %s col token: %s" % (label, stream_info(u)))
        out.append("  canale con Authorization: %s" % stream_info(
            "%s/v2/stitch/hls/channel/%s/master.m3u8?%s" % (stitcher, cid, prm), {"Authorization": "Bearer " + tok}))
    except Exception as e:
        out.append("  canale: errore %s" % str(e)[:50])
    step("Pluto VOD")
    try:
        d = get_json("https://api.pluto.tv/v3/vod/categories?deviceType=web&includeItems=true")
        movie = series = None
        for c in d.get("categories") or []:
            for it in c.get("items") or []:
                if it.get("type") == "movie" and not movie:
                    movie = it
                if it.get("type") == "series" and not series:
                    series = it
        if movie:
            st = movie.get("stitched")
            out.append("- Pluto film: stitched=%s | percorsi=%s" % (shape(st), [nq(x) for x in walk_urls(movie)[:2]]))
            paths = []
            stack = [st]
            while stack:
                o = stack.pop()
                if isinstance(o, dict):
                    if isinstance(o.get("path"), str):
                        paths.append(o["path"])
                    stack.extend(o.values())
                elif isinstance(o, list):
                    stack.extend(o[:5])
            out.append("  percorso del film: %s" % [nq(x)[:70] for x in paths[:2]])
            if paths:
                u = "%s%s%s%s&jwt=%s&masterJWTPassthrough=true" % (
                    stitcher, paths[0], "&" if "?" in paths[0] else "?", prm, tok)
                out.append("  film col token: %s" % stream_info(u))
        if series:
            sd = get_json("https://service-vod.clusters.pluto.tv/v3/vod/series/%s/seasons?deviceType=web" % series["_id"])
            ep = None
            for se in sd.get("seasons") or []:
                for e in se.get("episodes") or []:
                    ep = e
                    break
                if ep:
                    break
            if ep:
                paths = []
                stack = [ep.get("stitched")]
                while stack:
                    o = stack.pop()
                    if isinstance(o, dict):
                        if isinstance(o.get("path"), str):
                            paths.append(o["path"])
                        stack.extend(o.values())
                    elif isinstance(o, list):
                        stack.extend(o[:5])
                out.append("- Pluto episodio: campi=%s | percorso=%s" % (list(ep.keys())[:10], [nq(x)[:60] for x in paths[:1]]))
                if paths:
                    u = "%s%s%s%s&jwt=%s&masterJWTPassthrough=true" % (
                        stitcher, paths[0], "&" if "?" in paths[0] else "?", prm, tok)
                    out.append("  episodio col token: %s" % stream_info(u))
    except Exception as e:
        out.append("- Pluto VOD: errore %s" % str(e)[:60])


def relinker_probe(out, label, cu):
    u = cu if cu.startswith("http") else "https://www.raiplay.it" + cu
    out.append("  %s relinker: %s" % (label, stream_info(u)))
    try:
        j = get_json(u + ("&" if "?" in u else "?") + "output=62", 20)
        vids = j.get("video") if isinstance(j, dict) else None
        out.append("  %s output=62: campi=%s | video=%s" % (
            label, list(j.keys())[:6] if isinstance(j, dict) else shape(j),
            [nq(v).rsplit(".", 1)[-1][:5] for v in vids[:3]] if isinstance(vids, list) else shape(vids)))
    except Exception as e:
        out.append("  %s output=62: %s" % (label, str(e)[:50]))


def rai_part(out, step):
    step("RaiPlay")
    base = "https://www.raiplay.it"
    try:
        idx = get_json(base + "/index.json")
    except Exception as e:
        out.append("- RaiPlay indice: errore %s" % str(e)[:50])
        return
    prog = live = None
    for blk in idx.get("contents") or []:
        for it in blk.get("contents") or []:
            if not isinstance(it, dict):
                continue
            if "Dirett" in str(blk.get("type")) and not live:
                live = it
            if it.get("path_id") and not prog and "Dirett" not in str(blk.get("type")):
                prog = it
    if prog:
        try:
            pth = prog["path_id"] if prog["path_id"].startswith("/") else "/" + prog["path_id"]
            pg = get_json(base + pth)
            fip = pg.get("first_item_path")
            out.append("- RaiPlay programma %s | primo episodio=%s" % (nq(pth), nq(fip) if fip else "no"))
            if fip:
                ep = get_json(base + (fip if fip.startswith("/") else "/" + fip))
                cu = (ep.get("video") or {}).get("content_url") if isinstance(ep.get("video"), dict) else find_first(ep, "content_url")
                out.append("  episodio: campi=%s | content_url=%s" % (list(ep.keys())[:10], nq(cu) if cu else "NO"))
                if cu:
                    relinker_probe(out, "episodio", cu)
        except Exception as e:
            out.append("  programma: errore %s" % str(e)[:50])
    step("Rai dirette")
    if live:
        cu = find_first(live, "content_url")
        out.append("- RaiPlay diretta: campi=%s | content_url=%s" % (list(live.keys())[:10], nq(cu) if cu else "NO"))
        if cu:
            relinker_probe(out, "diretta", cu)
    else:
        out.append("- RaiPlay: blocco dirette non trovato")


def run(progress=None):
    out = ["Diagnosi 3 DoDi VOD (questo dispositivo)", ""]

    def step(t):
        if progress:
            progress(t)

    pluto_part(out, step)
    rai_part(out, step)
    out.append("")
    out.append("Fine. Nessun contenuto e' stato riprodotto o salvato.")
    out += ["", "", "", ""]
    return out
