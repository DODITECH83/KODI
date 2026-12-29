# -*- coding: utf-8 -*-
"""Elenco dei film e delle serie gratuiti in Italia (da dove/gratis.json). Senza Kodi."""
import json
import os
import time
import urllib.request

from . import catalog as C

UA = "DoDiVOD/1.0 (github.com/DODITECH83/KODI)"
POSTER = "https://image.tmdb.org/t/p/w342"


def watch_url(it):
    """Pagina TMDB 'dove guardarlo' per l'Italia (dati JustWatch): da li' si apre il servizio."""
    return "https://www.themoviedb.org/%s/%s/watch?locale=IT" % ("movie" if it.get("k") == "m" else "tv", str(it.get("id", ""))[1:])


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("items"), list) and d["items"] else None
    except (OSError, ValueError):
        return None


class Dove:
    def __init__(self, profile, url="", max_age_hours=12, log=None):
        self.profile, self.url = profile, (url or "").strip()
        self.max_age = max(1, int(max_age_hours or 12)) * 3600
        self.cache = os.path.join(profile, "dove_cache.json")
        self.log = log or (lambda m: None)
        self.stale = False
        self._d = None
        self._by = None

    def _fetch(self):
        req = urllib.request.Request(self.url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read()
        d = json.loads(raw.decode("utf-8"))
        if not isinstance(d, dict) or not d.get("items"):
            raise ValueError("elenco vuoto")
        os.makedirs(self.profile, exist_ok=True)
        tmp = self.cache + ".tmp"
        with open(tmp, "wb") as f:
            f.write(raw)
        os.replace(tmp, self.cache)
        return d

    def load(self, force=False):
        if self._d is not None and not force:
            return self._d
        d = _read(self.cache)
        fresh = d is not None and (time.time() - os.path.getmtime(self.cache)) < self.max_age
        if (force or not fresh) and self.url:
            try:
                d, self.stale = self._fetch(), False
            except Exception as e:
                self.log("elenco gratuiti non aggiornato: %s" % e)
                self.stale = True
        self._d = d or {"items": [], "providers": []}
        self._by = None
        return self._d

    def items(self):
        return self.load().get("items", [])

    def providers(self):
        return self.load().get("providers", [])

    def get(self, iid):
        if self._by is None:
            self._by = {i["id"]: i for i in self.items()}
        return self._by.get(iid)

    def names(self, ids):
        m = {p["id"]: p["name"] for p in self.providers()}
        return [m[i] for i in ids if i in m]

    def by_kind(self, kind):
        return [i for i in self.items() if i.get("k") == kind]

    def by_provider(self, pid):
        return [i for i in self.items() if pid in i.get("pv", [])]

    def genres(self):
        out = {}
        for i in self.items():
            for g in i.get("g", []):
                out[g] = out.get(g, 0) + 1
        return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))

    def by_genre(self, g):
        return [i for i in self.items() if g in i.get("g", [])]

    def search(self, q):
        return [i for i in self.items() if C.norm(q).strip() and all(w in C.norm(i.get("t", "")) for w in C.norm(q).split())]
