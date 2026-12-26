#!/usr/bin/env python3
"""Prepara radio/radio.json per l'add-on "DoDi Radio e Podcast".

Fonte: radio-browser.info (directory aperta e gratuita delle radio, con gli stream pubblici delle emittenti
e un controllo continuo di quali rispondono). Si aggiungono le voci di radio/extra.json.
Uso: python3 tools/aggiorna_radio.py [--raw-file stazioni.json]
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "radio" / "radio.json"
EXTRA = ROOT / "radio" / "extra.json"
SERVERS = ["https://all.api.radio-browser.info", "https://de1.api.radio-browser.info", "https://fi1.api.radio-browser.info"]
UA = "DoDiRadio/1.0 (github.com/DODITECH83/KODI)"
KEEP = 250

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
    extra = []
    try:
        for s in json.loads(EXTRA.read_text("utf-8")).get("stations", []):
            if (s.get("url") or "").strip():
                extra.append({"id": "x-" + norm(s["name"]), "name": s["name"], "url": s["url"].strip(), "logo": s.get("logo", ""),
                              "group": s.get("group", "altre"), "codec": "", "bitrate": 0, "place": "", "votes": 10 ** 6,
                              "video": bool(s.get("video")), "mine": True})
        print("Radio tue (extra.json): %d" % len(extra))
    except Exception as e:
        print("extra.json non leggibile: %s" % e)
    names = {norm(s["name"]) for s in extra}
    stations = extra + [s for s in stations if norm(s["name"]) not in names]
    if not stations:
        print("Nessuna radio: non scrivo il file.")
        return 0
    data = {"generated": int(time.time()), "stations": stations}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("radio.json: %d radio, %.0f KB" % (len(stations), OUT.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
