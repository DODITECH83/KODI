#!/usr/bin/env python3
"""Prepara guida/guida.json per l'add-on "Stasera in TV".

- elenco canali in chiaro: Free-TV/IPTV (lists/italy.md, sezioni DVB-T nazionale e Satellite)
- programmi: file XMLTV (guida) -> si tengono SOLO i canali dell'elenco e SOLO le ore utili
- risultato piccolo e veloce da leggere anche su una Fire TV Stick

Uso:  python3 tools/guida_tv.py [--epg-file f.xml(.gz)] [--freetv-file italy.md]
"""
import argparse
import gzip
import io
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from calendar import timegm
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "guida" / "guida.json"
FREETV = "https://raw.githubusercontent.com/Free-TV/IPTV/master/lists/italy.md"
EPG_URLS = [
    "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
    "http://www.epgitalia.tv/gzip",
]
UA = "Mozilla/5.0 (X11; Linux x86_64) DoDi-guida/1.0"
GEO = "\u24bc"  # Ⓖ
PAST_H, FUTURE_H = 3, 34  # ore tenute prima e dopo "adesso"


def fetch(url, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout).read()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "", s.replace(GEO, "").lower())


def parse_freetv(md):
    out, section = [], "national"
    for line in md.splitlines():
        low = line.strip().lower()
        if low.startswith("## "):
            section = "regional" if "regional" in low else ("satellite" if "satellite" in low else "national")
            continue
        if section == "regional" or line.count("|") < 3:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or cells[0] == "#" or set("".join(cells)) <= set("-: "):
            continue
        name = re.sub(r"<[^>]+>", "", cells[1]).strip()
        urls = re.findall(r"https?://[^\s)\"'<>|]+", cells[2])
        if not name or not urls:
            continue
        logo = ""
        if len(cells) > 3:
            m = re.search(r"https?://[^\s)\"'<>|]+", cells[3])
            logo = m.group(0) if m else ""
        epg = cells[4].strip() if len(cells) > 4 and not cells[4].startswith("http") else ""
        geo = GEO in name or "relinker" in urls[0] or ".mediaset.net" in urls[0]
        src = {"url": urls[0]}
        if "relinker" in urls[0]:
            src["ua"] = "rainet/4.0.5"
        if geo:
            src["geo"] = True
        out.append({"name": name.replace(GEO, "").strip(), "num": int(cells[0]) if cells[0].isdigit() else None,
                    "logo": logo, "epg": epg, "section": section, "source": src})
    return out


def group_channels(items):
    chans = {}
    for it in items:
        cid = slug(it["name"])
        if not cid:
            continue
        c = chans.setdefault(cid, {"id": cid, "num": it["num"], "name": it["name"], "logo": it["logo"], "epg": it["epg"],
                                   "sat": it["section"] == "satellite", "sources": []})
        if it["logo"] and not c["logo"]:
            c["logo"] = it["logo"]
        if it["epg"] and not c["epg"]:
            c["epg"] = it["epg"]
        if all(s["url"] != it["source"]["url"] for s in c["sources"]):
            c["sources"].append(it["source"])
    return list(chans.values())


def xmltv_time(s):
    s = s.strip()
    m = re.match(r"(\d{14})\s*([+-]\d{4})?", s)
    if not m:
        return None
    t = timegm(time.strptime(m.group(1), "%Y%m%d%H%M%S"))
    if m.group(2):
        sign = 1 if m.group(2)[0] == "+" else -1
        t -= sign * (int(m.group(2)[1:3]) * 3600 + int(m.group(2)[3:5]) * 60)
    return t


def read_epg(raw, wanted, now):
    """wanted: {epg_id_minuscolo: channel_id}. Restituisce {channel_id: [[start,stop,titolo,descr,categoria],...]}"""
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    lo, hi = now - PAST_H * 3600, now + FUTURE_H * 3600
    progs = {}
    for _ev, el in ET.iterparse(io.BytesIO(raw), events=("end",)):
        if el.tag != "programme":
            if el.tag in ("channel", "tv"):
                el.clear()
            continue
        cid = wanted.get((el.get("channel") or "").strip().lower())
        if cid:
            a, b = xmltv_time(el.get("start", "")), xmltv_time(el.get("stop", ""))
            if a and b and b > lo and a < hi:
                def tx(tag):
                    e = el.find(tag)
                    return (e.text or "").strip() if e is not None and e.text else ""
                progs.setdefault(cid, []).append([a, b, tx("title"), tx("desc")[:320], tx("category")])
        el.clear()
    for v in progs.values():
        v.sort()
    return progs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epg-file")
    ap.add_argument("--freetv-file")
    ap.add_argument("--now", type=int, help="solo per le prove")
    a = ap.parse_args()
    now = a.now or int(time.time())

    md = Path(a.freetv_file).read_text("utf-8") if a.freetv_file else fetch(FREETV, 30).decode("utf-8", "ignore")
    chans = group_channels(parse_freetv(md))
    print("Canali in chiaro: %d" % len(chans))
    wanted = {c["epg"].lower(): c["id"] for c in chans if c["epg"]}

    progs = {}
    sources = [a.epg_file] if a.epg_file else EPG_URLS
    for s in sources:
        try:
            raw = Path(s).read_bytes() if a.epg_file else fetch(s, 120)
            progs = read_epg(raw, wanted, now)
            print("Guida letta da %s: %d canali con programmi" % (s, len(progs)))
            if progs:
                break
        except Exception as e:
            print("ATTENZIONE: guida %s non utilizzabile: %s" % (s, e))

    if not progs and OUT.exists():
        print("Nessun programma trovato: tengo il file precedente (non lo sovrascrivo).")
        return 0
    chans = [c for c in chans if progs.get(c["id"])]  # solo canali che hanno una guida
    for c in chans:
        c["prog"] = progs[c["id"]]
    chans.sort(key=lambda c: (c["num"] is None, c["num"] or 9999, c["name"].lower()))
    data = {"generated": now, "channels": chans}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("guida.json: %d canali, %d programmi, %.0f KB" % (len(chans), sum(len(c["prog"]) for c in chans), OUT.stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
