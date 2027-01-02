#!/usr/bin/env python3
"""Prepara radio/radio.json per l'add-on "DoDi Radio e Podcast".

Fonte: radio-browser.info (directory aperta e gratuita delle radio, con gli stream pubblici delle emittenti
e un controllo continuo di quali rispondono). Si aggiungono le voci di radio/extra.json.
Uso: python3 tools/aggiorna_radio.py [--raw-file stazioni.json]
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "radio" / "radio.json"
EXTRA = ROOT / "radio" / "extra.json"
SERVERS = ["https://all.api.radio-browser.info", "https://de1.api.radio-browser.info", "https://fi1.api.radio-browser.info"]
UA = "DoDiRadio/1.0 (github.com/DODITECH83/KODI)"
KEEP = 250
RAW = "https://raw.githubusercontent.com/DODITECH83/KODI/main/radio/"
AUDIO_RX = re.compile(r"https?://[^\s\"'<>\\]+?\.(?:mp3|m4a|aac|ogg)(?:\?[^\s\"'<>\\]*)?", re.I)

GROUPS = [
    ("notizie", r"news|notizie|talk|informazion|giornale|radio ?24|gr\b"),
    ("sport", r"sport|calcio|football"),
    ("religiosa", r"relig|cattol|christian|cristian|maria|gospel|vangelo|papa"),
    ("classica_jazz", r"classic|jazz|lounge|opera|chill"),
    ("anni", r"oldies|80s|70s|60s|90s|anni ?\d|retro|revival"),
    ("dance", r"dance|house|electro|edm|techno|trance|club|deejay|m2o"),
    ("rock", r"rock|metal|punk|indie|alternativ"),
    ("italiana", r"ital|cantaut|napolet|sanremo"),
    ("pop", r"pop|hits|top ?40|chart|hit "),
]


def group_of(tags, name):
    text = ("%s %s" % (tags or "", name or "")).lower()
    for g, rx in GROUPS:
        if re.search(rx, text):
            return g
    return "altre"


def norm(name):
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower().replace("radio", ""))


def fetch_live():
    q = "/json/stations/search?countrycode=IT&hidebroken=true&order=votes&reverse=true&limit=600"
    last = None
    for s in SERVERS:
        try:
            req = urllib.request.Request(s + q, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            last = e
            print("server %s non risponde: %s" % (s, e))
    raise RuntimeError("nessun server di radio-browser ha risposto: %s" % last)


def http_get(url, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "it,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def lookup(name, get=http_get):
    """Cerca una radio per nome su radio-browser e ne ritorna lo stream pubblicato dall'emittente."""
    want = norm(name)
    q = "/json/stations/search?%s" % urllib.parse.urlencode(
        {"name": name, "countrycode": "IT", "hidebroken": "true", "order": "votes", "reverse": "true", "limit": "25"})
    last = None
    for sv in SERVERS:
        try:
            cands = json.loads(get(sv + q))
            break
        except Exception as e:
            last, cands = e, None
    if cands is None:
        raise RuntimeError("radio-browser non risponde: %s" % last)
    best = None
    for c in cands:
        url = (c.get("url_resolved") or c.get("url") or "").strip()
        cn = norm(c.get("name"))
        if not url or not re.match(r"https?://", url, re.I) or not want or want not in cn or c.get("lastcheckok") in (0, "0", False):
            continue
        score = (cn == want, int(c.get("votes") or 0))
        if best is None or score > best[0]:
            best = (score, c, url)
    return (best[1], best[2]) if best else (None, "")


# ---- podcast di una radio che usa WordPress: si leggono i dati pubblici del suo sito
def wp_podcast(site, ptype="podcast", get=http_get, page_fetch=40):
    """-> (titolo, [ {title,date,link,audio,desc,img} ], nota)"""
    site = site.rstrip("/")
    base = None
    for t in (ptype,):
        try:
            json.loads(get("%s/wp-json/wp/v2/%s?per_page=1" % (site, t)))
            base = t
            break
        except Exception:
            pass
    if base is None:
        try:
            types = json.loads(get(site + "/wp-json/wp/v2/types"))
            for k, v in types.items():
                if "podcast" in (k + str(v.get("rest_base", ""))).lower():
                    base = v.get("rest_base") or k
                    break
        except Exception:
            pass
    if base is None:
        return "", [], "il sito non espone i podcast tramite WordPress (nessun elenco trovato)"
    posts = json.loads(get("%s/wp-json/wp/v2/%s?per_page=100&orderby=date&order=desc" % (site, base)))
    out, fetched, noaudio = [], 0, 0
    for p in posts:
        body = ((p.get("content") or {}).get("rendered") or "") + " " + json.dumps(p.get("acf") or p.get("meta") or {})
        m = AUDIO_RX.search(body.replace("\\/", "/"))
        if not m and p.get("link") and fetched < page_fetch:
            fetched += 1
            try:
                page = get(p["link"])
                m = AUDIO_RX.search(page.replace("\\/", "/")) or re.search(r'og:audio"\s+content="([^"]+)"', page)
            except Exception:
                m = None
        if not m:
            noaudio += 1
            continue
        url = m.group(1) if m.re.groups else m.group(0)
        img = ""
        im = re.search(r'<img[^>]+src="([^"]+)"', (p.get("content") or {}).get("rendered") or "")
        if im:
            img = im.group(1)
        out.append({"title": html.unescape(re.sub(r"<[^>]+>", "", (p.get("title") or {}).get("rendered") or "?")).strip(),
                    "date": p.get("date_gmt") or p.get("date") or "", "link": p.get("link") or "", "audio": html.unescape(url),
                    "desc": html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (p.get("excerpt") or {}).get("rendered") or ""))).strip()[:500],
                    "img": img})
    note = "" if out else "nessun file audio trovato negli episodi (probabile lettore incorporato)"
    if out and noaudio:
        note = "%d episodi senza file audio visibile" % noaudio
    return base, out, note


def make_rss(title, site, logo, author, eps):
    ns = {"itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd"}
    ET.register_namespace("itunes", ns["itunes"])
    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = title
    ET.SubElement(ch, "link").text = site
    ET.SubElement(ch, "description").text = title
    ET.SubElement(ch, "language").text = "it"
    ET.SubElement(ch, "{%s}author" % ns["itunes"]).text = author
    if logo:
        ET.SubElement(ch, "{%s}image" % ns["itunes"], {"href": logo})
    for e in eps:
        it = ET.SubElement(ch, "item")
        ET.SubElement(it, "title").text = e["title"]
        ET.SubElement(it, "guid").text = e["link"] or e["audio"]
        ET.SubElement(it, "description").text = e["desc"]
        try:
            d = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            ET.SubElement(it, "pubDate").text = format_datetime(d)
        except ValueError:
            pass
        typ = "audio/mp4" if e["audio"].lower().split("?")[0].endswith((".m4a", ".aac")) else "audio/mpeg"
        ET.SubElement(it, "enclosure", {"url": e["audio"], "type": typ, "length": "0"})
        if e.get("img"):
            ET.SubElement(it, "{%s}image" % ns["itunes"], {"href": e["img"]})
    return ET.tostring(rss, encoding="unicode", xml_declaration=False)


def build(raw):
    out, seen = [], set()
    for s in raw:
        url = (s.get("url_resolved") or s.get("url") or "").strip()
        name = re.sub(r"\s+", " ", (s.get("name") or "")).strip()
        if not url or not name or s.get("lastcheckok") in (0, "0", False):
            continue
        if not re.match(r"https?://", url, re.I) or (s.get("hls") in (1, "1") and False):
            continue
        codec = (s.get("codec") or "").upper()
        if codec and codec not in ("MP3", "AAC", "AAC+", "OGG", "UNKNOWN", "HLS"):
            continue
        br = int(s.get("bitrate") or 0)
        if 0 < br < 32:
            continue
        key = norm(name)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({"id": (s.get("stationuuid") or key)[:36], "name": name, "url": url, "logo": s.get("favicon") or "",
                    "group": group_of(s.get("tags"), name), "codec": codec, "bitrate": br,
                    "place": (s.get("state") or "").strip(), "votes": int(s.get("votes") or 0)})
        if len(out) >= KEEP:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-file")
    a = ap.parse_args()
    try:
        raw = json.loads(Path(a.raw_file).read_text("utf-8")) if a.raw_file else fetch_live()
        stations = build(raw)
        print("Radio da radio-browser: %d" % len(stations))
    except Exception as e:
        print("ATTENZIONE: %s" % e)
        if OUT.exists():
            print("Tengo il file precedente.")
            return 0
        stations = []
    extra, podcasts, report = [], [], []
    try:
        extra_cfg = json.loads(EXTRA.read_text("utf-8"))
    except Exception as e:
        print("extra.json non leggibile: %s" % e)
        extra_cfg = {}
    for s in extra_cfg.get("stations", []):
        if not (s.get("url") or "").strip() and s.get("cerca"):
            try:
                c, u = lookup(s["cerca"])
            except Exception as e:
                report.append((s["name"], "radio", "errore: %s" % str(e)[:80]))
                continue
            if c:
                s["url"] = u
                s["logo"] = s.get("logo") or c.get("favicon") or ""
                report.append((s["name"], "radio", "trovata: %s (%s %s kbps)" % (u, c.get("codec", ""), c.get("bitrate", ""))))
            else:
                report.append((s["name"], "radio", "NON trovata su radio-browser"))
    for pc in extra_cfg.get("podcasts", []):
        slug = norm(pc["name"]) or "podcast"
        try:
            kind, eps, note = wp_podcast(pc["site"], pc.get("type", "podcast"))
        except Exception as e:
            report.append((pc["name"], "podcast", "errore: %s" % str(e)[:80]))
            continue
        report.append((pc["name"], "podcast", "%d episodi%s" % (len(eps), (" - " + note) if note else "")))
        if eps:
            (ROOT / "radio").mkdir(exist_ok=True)
            (ROOT / "radio" / ("podcast-%s.xml" % slug)).write_text(
                make_rss(pc["name"], pc["site"], pc.get("logo", ""), pc.get("author", ""), eps), "utf-8")
            podcasts.append({"id": slug, "name": pc["name"], "feed": RAW + "podcast-%s.xml" % slug, "logo": pc.get("logo", ""),
                             "author": pc.get("author", "")})
    try:
        for s in extra_cfg.get("stations", []):
            if (s.get("url") or "").strip():
                extra.append({"id": "x-" + norm(s["name"]), "name": s["name"], "url": s["url"].strip(), "logo": s.get("logo", ""),
                              "group": s.get("group", "altre"), "codec": "", "bitrate": 0, "place": "", "votes": 10 ** 6,
                              "video": bool(s.get("video")), "mine": True})
        print("Radio tue (extra.json): %d" % len(extra))
    except Exception as e:
        print("extra.json non valido: %s" % e)
    if report:
        lines = ["## DoDi Radio e Podcast", "", "| Voce | Tipo | Esito |", "|---|---|---|"] + ["| %s | %s | %s |" % r for r in report]
        print("\n".join(lines))
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
    names = {norm(s["name"]) for s in extra}
    stations = extra + [s for s in stations if norm(s["name"]) not in names]
    if not stations:
        print("Nessuna radio: non scrivo il file.")
        return 0
    data = {"generated": int(time.time()), "stations": stations, "podcasts": podcasts}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("radio.json: %d radio, %.0f KB" % (len(stations), OUT.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
