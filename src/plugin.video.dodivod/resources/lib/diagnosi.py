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


def _open(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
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


def pluto_part(out, step):
    step("Pluto")
    try:
        chs = get_json("https://api.pluto.tv/v2/channels?deviceType=web")
        ch = chs[0]
        out.append("- Pluto canale: campi=%s" % list(ch.keys()))
        for k in ("stitched", "featuredImage"):
            if k in ch:
                out.append("  %s=%s" % (k, shape(ch[k])))
        urls = walk_urls(ch)
        out.append("  url di flusso nel canale: %s" % ([nq(u) for u in urls[:3]] or "nessuno"))
        cid = ch.get("_id")
        did, sid = uuid.uuid4().hex, uuid.uuid4().hex
        tests = []
        for u in urls[:1]:
            t = u
            for var, val in (("{deviceId}", did), ("{sid}", sid), ("{device.id}", did), ("{device.sid}", sid)):
                t = t.replace(var, val)
            tests.append(("modello del canale", t))
        for path in ("stitch/hls/channel", "v1/stitch/hls/channel", "v2/stitch/hls/channel"):
            tests.append((path, "https://service-stitcher.clusters.pluto.tv/%s/%s/master.m3u8?deviceType=web&deviceMake=Chrome&deviceModel=web&deviceVersion=1&appVersion=1&clientID=%s&clientModelNumber=1&deviceId=%s&sid=%s&serverSideAds=false" % (path, cid, did, did, sid)))
        for label, u in tests:
            out.append("  prova %s: %s" % (label, manifest_info(u)))
    except Exception as e:
        out.append("- Pluto canali: errore %s" % str(e)[:60])
    step("Pluto VOD")
    try:
        d = get_json("https://api.pluto.tv/v3/vod/categories?deviceType=web&includeItems=true")
        cats = d.get("categories") or []
        item = None
        for c in cats:
            for it in c.get("items") or []:
                item = it
                break
            if item:
                break
        if not item:
            out.append("- Pluto VOD: nessun titolo")
            return
        out.append("- Pluto VOD titolo: campi=%s" % list(item.keys()))
        out.append("  tipo=%s | stitched=%s" % (item.get("type"), shape(item.get("stitched")) if "stitched" in item else "no"))
        urls = walk_urls(item)
        out.append("  url nel titolo: %s" % ([nq(u) for u in urls[:3]] or "nessuno"))
        iid = item.get("_id")
        if item.get("type") == "series":
            try:
                sd = get_json("https://service-vod.clusters.pluto.tv/v3/vod/series/%s/seasons?deviceType=web" % iid)
                out.append("  stagioni: %s" % shape(sd))
            except Exception as e:
                out.append("  stagioni: errore %s" % str(e)[:40])
        did, sid = uuid.uuid4().hex, uuid.uuid4().hex
        for path in ("stitch/hls/episode", "v1/stitch/hls/episode"):
            u = "https://service-stitcher.clusters.pluto.tv/%s/%s/master.m3u8?deviceType=web&deviceMake=Chrome&deviceModel=web&deviceVersion=1&appVersion=1&clientID=%s&clientModelNumber=1&deviceId=%s&sid=%s&serverSideAds=false" % (path, iid, did, did, sid)
            out.append("  prova %s: %s" % (path, manifest_info(u)))
    except Exception as e:
        out.append("- Pluto VOD: errore %s" % str(e)[:60])


def rai_part(out, step):
    step("RaiPlay")
    base = "https://www.raiplay.it"
    try:
        idx = get_json(base + "/index.json")
        names = []
        first_path = None
        for blk in idx.get("contents") or []:
            names.append("%s:%s" % (blk.get("type"), blk.get("name")))
            for it in blk.get("contents") or []:
                if not first_path:
                    first_path = it.get("path_id") or it.get("pathID") or it.get("program_path_id")
        out.append("- RaiPlay indice blocchi: %s" % names[:10])
        blk = (idx.get("contents") or [{}])[0]
        its = blk.get("contents") or []
        out.append("  primo titolo: campi=%s" % (list(its[0].keys())[:16] if its and isinstance(its[0], dict) else "vuoto"))
        if first_path:
            pth = first_path if first_path.startswith("/") else "/" + first_path
            try:
                pg = get_json(base + pth)
                out.append("  pagina titolo %s: campi=%s" % (nq(pth), list(pg.keys())[:12]))
                cu = None
                stack = [pg]
                while stack and not cu:
                    o = stack.pop()
                    if isinstance(o, dict):
                        cu = o.get("content_url") or cu
                        stack.extend(o.values())
                    elif isinstance(o, list):
                        stack.extend(o[:20])
                out.append("  content_url: %s" % (nq(cu) if cu else "non trovato"))
                if cu and isinstance(cu, str):
                    u = cu if cu.startswith("http") else base + cu
                    out.append("  relinker: %s" % small_body(u))
                    out.append("  relinker output=62: %s" % small_body(u + ("&" if "?" in u else "?") + "output=62"))
            except Exception as e:
                out.append("  pagina titolo: errore %s" % str(e)[:50])
        else:
            out.append("  nessun percorso di titolo trovato nell'indice")
    except Exception as e:
        out.append("- RaiPlay indice: errore %s" % str(e)[:60])
    step("Rai dirette")
    for name in ("dirette.json", "palinsesto.json"):
        try:
            d = get_json("%s/%s" % (base, name))
            out.append("- RaiPlay %s: %s" % (name, shape(d)))
            cu = None
            stack = [d]
            while stack and not cu:
                o = stack.pop()
                if isinstance(o, dict):
                    cu = o.get("content_url") or cu
                    stack.extend(o.values())
                elif isinstance(o, list):
                    stack.extend(o[:10])
            if cu:
                u = cu if cu.startswith("http") else base + cu
                out.append("  diretta content_url: %s" % nq(u))
                out.append("  diretta: %s" % small_body(u))
                out.append("  diretta output=62: %s" % small_body(u + ("&" if "?" in u else "?") + "output=62"))
        except urllib.error.HTTPError as e:
            out.append("- RaiPlay %s: HTTP %s" % (name, e.code))
        except Exception as e:
            out.append("- RaiPlay %s: errore %s" % (name, str(e)[:50]))


def run(progress=None):
    out = ["Diagnosi 2 DoDi VOD (questo dispositivo)", ""]

    def step(t):
        if progress:
            progress(t)

    pluto_part(out, step)
    rai_part(out, step)
    out.append("")
    out.append("Fine. Nessun contenuto e' stato riprodotto o salvato.")
    return out
