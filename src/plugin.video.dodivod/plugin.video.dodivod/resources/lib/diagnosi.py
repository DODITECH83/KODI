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


def run(progress=None):
    out = ["Diagnosi DoDi VOD (eseguita su questo dispositivo)", ""]

    def step(t):
        if progress:
            progress(t)

    plu = None
    for name, url in URLS:
        step(name)
        line, d = probe_json(name, url)
        out.append("- " + line)
        if name == "Pluto canali v2":
            plu = d
    # Pluto: flusso di prova dal primo canale (campo id o _id)
    step("Pluto flusso di prova")
    try:
        cid = None
        if isinstance(plu, list) and plu and isinstance(plu[0], dict):
            cid = plu[0].get("id") or plu[0].get("_id") or plu[0].get("slug")
        if cid:
            u = ("https://service-stitcher.clusters.pluto.tv/v1/stitch/hls/channel/%s/master.m3u8"
                 "?deviceType=web&deviceId=%s&sid=%s" % (cid, uuid.uuid4().hex, uuid.uuid4().hex))
            out.append("- Pluto flusso canale | " + manifest_info(u))
        else:
            out.append("- Pluto flusso canale | nessun id canale trovato (campi: %s)"
                       % (shape(plu[0]) if isinstance(plu, list) and plu else "lista non disponibile"))
    except Exception as e:
        out.append("- Pluto flusso canale | errore %s" % str(e)[:60])
    # Rai: relinker su 3 canali in diretta
    for label, cont in RAI_TEST:
        step("Rai relinker " + label)
        try:
            out.append("- Rai relinker %s | %s" % (label, manifest_info(RAI_RELINKER + cont)))
        except Exception as e:
            out.append("- Rai relinker %s | errore %s" % (label, str(e)[:60]))
    out.append("")
    out.append("Fine. Nessun contenuto e' stato riprodotto o salvato.")
    return out
