# -*- coding: utf-8 -*-
"""Elenco delle radio. Senza Kodi."""
import json
import os
import re
import time
import urllib.request

UA = "DoDiRadio/1.0 (github.com/DODITECH83/KODI)"
GRUPPI = ["pop", "rock", "dance", "italiana", "notizie", "sport", "classica_jazz", "anni", "religiosa", "altre"]
SERVERS = ["https://all.api.radio-browser.info", "https://de1.api.radio-browser.info", "https://fi1.api.radio-browser.info"]
_G = [("notizie", r"news|notizie|talk|informazion|giornale|radio ?24"), ("sport", r"sport|calcio|football"),
      ("religiosa", r"relig|cattol|christian|cristian|maria|gospel|vangelo"), ("classica_jazz", r"classic|jazz|lounge|opera|chill"),
      ("anni", r"oldies|80s|70s|60s|90s|anni ?\d|retro|revival"), ("dance", r"dance|house|electro|edm|techno|trance|club|deejay|m2o"),
      ("rock", r"rock|metal|punk|indie|alternativ"), ("italiana", r"ital|cantaut|napolet|sanremo"), ("pop", r"pop|hits|top ?40|chart")]


def _norm(n):
    return re.sub(r"[^a-z0-9]+", "", (n or "").lower().replace("radio", ""))


def build_list(raw, keep=250):
    out, seen = [], set()
    for s in raw:
        url = (s.get("url_resolved") or s.get("url") or "").strip()
        name = re.sub(r"\s+", " ", s.get("name") or "").strip()
        if not url or not name or s.get("lastcheckok") in (0, "0", False) or not re.match(r"https?://", url, re.I):
            continue
        br = int(s.get("bitrate") or 0)
        if 0 < br < 32 or _norm(name) in seen or not _norm(name):
            continue
        seen.add(_norm(name))
        text = ("%s %s" % (s.get("tags") or "", name)).lower()
        g = next((k for k, rx in _G if re.search(rx, text)), "altre")
        out.append({"id": (s.get("stationuuid") or _norm(name))[:36], "name": name, "url": url, "logo": s.get("favicon") or "",
                    "group": g, "codec": (s.get("codec") or "").upper(), "bitrate": br, "place": (s.get("state") or "").strip()})
        if len(out) >= keep:
            break
    return out


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("stations") else None
    except (OSError, ValueError):
        return None


class Radios:
    def __init__(self, profile, url="", max_age_hours=12, log=None):
        self.profile, self.url = profile, (url or "").strip()
        self.max_age = max(1, int(max_age_hours or 12)) * 3600
        self.cache = os.path.join(profile, "radio_cache.json")
        self.log = log or (lambda m: None)
        self._d = None

    def _save(self, raw):
        os.makedirs(self.profile, exist_ok=True)
        with open(self.cache + ".tmp", "wb") as f:
            f.write(raw)
        os.replace(self.cache + ".tmp", self.cache)
        self._d = None

    def refresh(self, force=False):
        try:
            age = time.time() - os.path.getmtime(self.cache)
        except OSError:
            age = 1e12
        if not force and age < self.max_age:
            return False
        if self.url:  # 1) il file preparato su GitHub
            try:
                with urllib.request.urlopen(urllib.request.Request(self.url, headers={"User-Agent": UA}), timeout=12) as r:
                    raw = r.read()
                if json.loads(raw.decode("utf-8")).get("stations"):
                    self._save(raw)
                    return True
            except Exception as e:
                self.log("elenco radio da GitHub non disponibile: %s" % e)
        if not self._read_cache():  # 2) se non c'e' nulla: direttamente dalla directory pubblica
            for s in SERVERS:
                try:
                    q = s + "/json/stations/search?countrycode=IT&hidebroken=true&order=votes&reverse=true&limit=400"
                    with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": UA}), timeout=20) as r:
                        st = build_list(json.loads(r.read().decode("utf-8")))
                    if st:
                        self._save(json.dumps({"generated": int(time.time()), "stations": st}).encode("utf-8"))
                        return True
                except Exception as e:
                    self.log("radio-browser %s: %s" % (s, e))
        try:
            os.utime(self.cache, None)
        except OSError:
            pass
        return False

    def _read_cache(self):
        return _read(self.cache)

    def all(self):
        if self._d is None:
            self._d = _read(self.cache) or {"stations": []}
        return self._d["stations"]

    def podcasts(self):
        """Podcast consigliati da DoDi (voci 'podcasts' di radio.json, se presenti)."""
        self.all()
        d = self._d if isinstance(self._d, dict) else {}
        return [p for p in (d.get("podcasts") or []) if p.get("feed") and p.get("name")]

    def by_id(self, sid):
        return next((s for s in self.all() if s["id"] == sid), None)

    def groups(self):
        cnt = {}
        for s in self.all():
            cnt[s["group"]] = cnt.get(s["group"], 0) + 1
        return [(g, cnt[g]) for g in GRUPPI if g in cnt]

    def search(self, q):
        q = q.lower().strip()
        return [s for s in self.all() if q in s["name"].lower() or q in s.get("place", "").lower()]
