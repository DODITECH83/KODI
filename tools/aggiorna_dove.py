#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DoDi VOD / Dove - prepara dove/gratis.json: film e serie disponibili GRATIS (con o senza pubblicita')
sui servizi legali in Italia, da TMDB (dati di disponibilita' forniti da JustWatch).

Serve una chiave gratuita di TMDB nel segreto TMDB_KEY del repository.
Questo prodotto usa l'API di TMDB ma non e' approvato ne' certificato da TMDB.
Dati di disponibilita': JustWatch.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "dove", "gratis.json")
API = "https://api.themoviedb.org/3"
UA = "DoDiVOD/1.0 (github.com/DODITECH83/KODI)"
REGION = "IT"
# servizi che offrono contenuti gratuiti in Italia (si controlla comunque il filtro 'free|ads' di TMDB)
FREE = re.compile(r"rai ?play|mediaset|infinity|pluto|rakuten|plex|youtube|arte|la ?7|tubi|freevee|real ?time|nove|discovery|dplay|cine ?mur|mubi|rete ?4|canale ?5|italia ?1", re.I)
PAGES = 5


def fetch(path, **params):
    key = os.environ.get("TMDB_KEY", "").strip()
    params["api_key"] = key
    url = "%s%s?%s" % (API, path, urllib.parse.urlencode(params))
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))


def build(get=fetch, pages=PAGES):
    prov, names = {}, {}
    for kind in ("movie", "tv"):
        for p in get("/watch/providers/%s" % kind, watch_region=REGION, language="it-IT").get("results", []):
            if FREE.search(p.get("provider_name", "")):
                prov[p["provider_id"]] = p["provider_name"]
    genres = {}
    for kind in ("movie", "tv"):
        for g in get("/genre/%s/list" % kind, language="it-IT").get("genres", []):
            genres[(kind, g["id"])] = g["name"]
    items, counts, report = {}, {}, []
    for pid, pname in sorted(prov.items(), key=lambda kv: kv[1].lower()):
        for kind, k in (("movie", "m"), ("tv", "t")):
            found = 0
            for page in range(1, pages + 1):
                try:
                    d = get("/discover/%s" % kind, watch_region=REGION, with_watch_providers=pid,
                            with_watch_monetization_types="free|ads", language="it-IT", sort_by="popularity.desc", page=page)
                except Exception as e:
                    report.append((pname, kind, "errore: %s" % str(e)[:60]))
                    break
                res = d.get("results", [])
                for rank, r in enumerate(res):
                    iid = "%s%d" % (k, r["id"])
                    title = r.get("title") or r.get("name") or ""
                    if not title:
                        continue
                    date = r.get("release_date") or r.get("first_air_date") or ""
                    it = items.setdefault(iid, {"id": iid, "k": k, "t": title, "o": (r.get("overview") or "")[:300],
                                                "y": int(date[:4]) if date[:4].isdigit() else 0, "p": r.get("poster_path") or "",
                                                "v": round(r.get("vote_average") or 0, 1), "pv": [], "n": (page - 1) * 20 + rank,
                                                "g": [genres[(kind, g)] for g in r.get("genre_ids", []) if (kind, g) in genres][:3]})
                    if pid not in it["pv"]:
                        it["pv"].append(pid)
                        found += 1
                    it["n"] = min(it["n"], (page - 1) * 20 + rank)
                if page >= d.get("total_pages", 1):
                    break
            counts[pid] = counts.get(pid, 0) + found
            report.append((pname, kind, found))
    providers = [{"id": pid, "name": prov[pid], "n": counts.get(pid, 0)} for pid in prov if counts.get(pid, 0)]
    keep = {p["id"] for p in providers}
    out = [i for i in items.values() if any(x in keep for x in i["pv"])]
    out.sort(key=lambda i: i["n"])
    return {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "region": REGION,
            "attr": "Dati: TMDB (non approvato ne' certificato da TMDB) e JustWatch",
            "providers": sorted(providers, key=lambda p: -p["n"]), "items": out}, report


def summary(data, report):
    lines = ["## DoDi Dove", "", "Titoli gratuiti in Italia: **%d**" % len(data["items"]), "", "| Servizio | Tipo | Titoli |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % r for r in report]
    text = "\n".join(lines) + "\n"
    print(text)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(text)


def main():
    if not os.environ.get("TMDB_KEY", "").strip():
        print("TMDB_KEY non impostata: DoDi Dove resta spento. Crea il segreto TMDB_KEY nel repository (vedi la guida).")
        return 0
    data, report = build()
    summary(data, report)
    if not data["items"]:
        print("ATTENZIONE: nessun titolo trovato, tengo il file precedente.")
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print("Scritto %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
