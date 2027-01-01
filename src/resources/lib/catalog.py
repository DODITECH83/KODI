# -*- coding: utf-8 -*-
"""Catalogo di DoDi VOD. Senza Kodi."""
import json
import os
import random
import re
import time
import unicodedata
import urllib.request

UA = "DoDiVOD/1.0 (github.com/DODITECH83/KODI)"


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def filter_lang(items, mode):
    mode = int(mode or 0)
    if mode == 1:
        return [i for i in items if i.get("l") == "it"]
    if mode == 2:
        return [i for i in items if i.get("l") in ("it", "en")]
    return items


def counts(items):
    out = {}
    for i in items:
        out[i.get("c", "altro")] = out.get(i.get("c", "altro"), 0) + 1
    return out


def in_cat(items, cat):
    return [i for i in items if i.get("c", "altro") == cat]


def in_sec(items, sec):
    return [i for i in items if i.get("sec") == sec]


def search(items, q):
    words = [w for w in re.split(r"\s+", norm(q).strip()) if w]
    if not words:
        return []
    res = []
    for i in items:
        hay = norm("%s %s %s" % (i.get("t", ""), i.get("d", ""), i.get("s", "")))
        if all(w in hay for w in words):
            # i titoli che contengono tutte le parole vengono per primi
            in_title = all(w in norm(i.get("t", "")) for w in words)
            res.append((0 if in_title else 1, i))
    res.sort(key=lambda x: (x[0], -x[1].get("p", 0)))
    return [i for _, i in res]


def sources(items):
    """[(nome fonte, quanti)] dal piu' ricco al piu' piccolo."""
    out = {}
    for i in items:
        out[i.get("s", "")] = out.get(i.get("s", ""), 0) + 1
    return sorted(((k, v) for k, v in out.items() if k), key=lambda kv: (-kv[1], kv[0].lower()))


def by_source(items, name):
    return [i for i in items if i.get("s") == name]


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def find_playable(items, title, year=0):
    """Titoli del catalogo con lo stesso nome (e anno, se noto): per riprodurre un titolo dell'elenco 'gratis'."""
    key = _norm(title)
    if len(key) < 3:
        return []
    res = []
    for i in items:
        if _norm(i.get("t")) == key and (not year or not i.get("y") or abs(int(i["y"]) - int(year)) <= 1):
            res.append(i)
    return res


def newest(items, it_first=False):
    res = sorted(items, key=lambda i: i.get("p", 0), reverse=True)
    if it_first:
        res.sort(key=lambda i: i.get("l") != "it")   # ordinamento stabile: gli italiani in testa
    return res


def pick_random(items, exclude=()):
    pool = [i for i in items if i["id"] not in exclude] or items
    return random.choice(pool) if pool else None


def paginate(items, page, size=60):
    pages = max(1, (len(items) + size - 1) // size)
    page = min(max(1, int(page or 1)), pages)
    return items[(page - 1) * size: page * size], page, pages


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("items"), list) else None
    except (OSError, ValueError):
        return None


class Catalog:
    def __init__(self, profile, url="", max_age_hours=12, bundle="", log=None):
        self.profile, self.url = profile, (url or "").strip()
        self.max_age = max(1, int(max_age_hours or 12)) * 3600
        self.cache = os.path.join(profile, "catalogo_cache.json")
        self.bundle = bundle
        self.log = log or (lambda m: None)
        self.stale = False          # True se non si e' riusciti ad aggiornare
        self._d = None
        self._by = None

    def _fetch(self):
        req = urllib.request.Request(self.url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read()
        d = json.loads(raw.decode("utf-8"))
        if not isinstance(d, dict) or not d.get("items"):
            raise ValueError("catalogo vuoto")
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
        if force or not fresh:
            if self.url:
                try:
                    d, self.stale = self._fetch(), False
                except Exception as e:
                    self.log("aggiornamento catalogo fallito: %s" % e)
                    self.stale = True
        if d is None:
            d = _read(self.bundle) or {"items": []}
        self._d, self._by = d, None
        return d

    def items(self):
        return self.load().get("items", [])

    def get(self, iid):
        if self._by is None:
            self._by = {i["id"]: i for i in self.items()}
        return self._by.get(iid)
