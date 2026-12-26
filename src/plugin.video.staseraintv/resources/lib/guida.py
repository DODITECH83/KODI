# -*- coding: utf-8 -*-
"""Dati e logica della guida TV. Nessuna dipendenza da Kodi (si prova anche da sola)."""
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) StaseraInTV/1.0"

CATEGORIE = ["film", "serie", "notizie", "sport", "documentari", "bambini", "intrattenimento"]
_RE = {
    "film": re.compile(r"\bfilm\b|movie|cinema|lungometraggio", re.I),
    "serie": re.compile(r"serie|fiction|telefilm|sitcom|soap|episod|stagione|\bs\d+e\d+", re.I),
    "notizie": re.compile(r"\btg\b|tg\d|telegiornale|notizie|news|rassegna|\bmeteo\b|approfond", re.I),
    "sport": re.compile(r"sport|calcio|serie a\b|champions|motogp|formula|tennis|basket|ciclismo|giro d", re.I),
    "documentari": re.compile(r"document|natura|storia|scienza|viaggi|reportage|inchiesta|\bdoc\b", re.I),
    "bambini": re.compile(r"bambin|ragazzi|cartoon|animazion|kids|junior|\bgulp\b", re.I),
    "intrattenimento": re.compile(r"show|reality|talent|quiz|game|varieta|cucina|talk|intrattenimento|musica|concerto", re.I),
}


def classify(p):
    """p = [start, stop, titolo, descrizione, categoria]. Dà la prima categoria che combacia (prima la categoria ufficiale)."""
    for text in (p[4] or "", (p[2] or "") + " " + (p[3] or "")[:120]):
        if not text.strip():
            continue
        for k in CATEGORIE:
            if _RE[k].search(text):
                return k
    return ""


def hhmm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def day_start(ts):
    t = time.localtime(ts)
    return int(time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)))


def current(ch, now):
    for p in ch.get("prog", []):
        if p[0] <= now < p[1]:
            return p
    return None


def upcoming(ch, now, n=2):
    return [p for p in ch.get("prog", []) if p[0] > now][:n]


def at(ch, ts):
    return current(ch, ts)


class Guida:
    def __init__(self, bundled, profile, url="", max_age_hours=3, log=None):
        self.bundled, self.profile, self.url = bundled, profile, (url or "").strip()
        self.max_age = max(1, int(max_age_hours or 3)) * 3600
        self.cache = os.path.join(profile, "guida_cache.json")
        self.log = log or (lambda m: None)
        self._data = None

    def _load(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) and d.get("channels") else None
        except (OSError, ValueError):
            return None

    def refresh(self, force=False):
        if not self.url:
            return False
        try:
            age = time.time() - os.path.getmtime(self.cache)
        except OSError:
            age = 1e12
        if not force and age < self.max_age:
            return False
        try:
            req = urllib.request.Request(self.url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=12) as r:
                raw = r.read()
            d = json.loads(raw.decode("utf-8"))
            if d.get("channels"):
                os.makedirs(self.profile, exist_ok=True)
                tmp = self.cache + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(raw)
                os.replace(tmp, self.cache)
                self._data = None
                return True
        except Exception as e:
            self.log("aggiornamento guida non riuscito: %s" % e)
            try:
                os.utime(self.cache, None)  # non ritentare a ogni apertura
            except OSError:
                pass
        return False

    def data(self):
        if self._data is None:
            self._data = self._load(self.cache) or self._load(self.bundled) or {"generated": 0, "channels": []}
        return self._data

    def channels(self):
        return self.data()["channels"]

    def by_id(self, cid):
        for c in self.channels():
            if c["id"] == cid:
                return c
        return None

    def generated(self):
        return self.data().get("generated", 0)

    # --- viste
    def now_list(self, now):
        out = []
        for c in self.channels():
            p = current(c, now)
            if p:
                out.append((c, p))
        return out

    def prime_time(self, now):
        """Il programma principale della prima serata: per ogni canale quello che occupa di piu' la fascia 21:10-22:30.
        Dalle 23:30 in poi mostra la serata di domani. Restituisce (inizio_fascia, [(canale, programma)])."""
        d0 = day_start(now)
        if now >= d0 + 23 * 3600 + 1800:
            d0 += 86400
        w0, w1 = d0 + 21 * 3600 + 600, d0 + 22 * 3600 + 1800
        out = []
        for c in self.channels():
            best, best_ov = None, 0
            for p in c.get("prog", []):
                ov = min(p[1], w1) - max(p[0], w0)
                if ov > best_ov:
                    best, best_ov = p, ov
            if best and best_ov >= 20 * 60:
                out.append((c, best))
        out.sort(key=lambda x: x[0].get("num") or 999)
        return w0, out

    def slot(self, now, h_from, h_to):
        """Programmi che iniziano o sono in corso in una fascia (ore del giorno; h_to puo' superare 24). Se e' passata, quella di domani."""
        d0 = day_start(now)
        a, b = d0 + h_from * 3600, d0 + h_to * 3600
        if b <= now:
            a, b = a + 86400, b + 86400
        a = max(a, now)
        out = []
        for c in self.channels():
            for p in c.get("prog", []):
                if p[1] > a and p[0] < b:
                    out.append((c, p))
        out.sort(key=lambda x: (x[1][0], x[0].get("num") or 999))
        return out

    def by_category(self, cat, now, horizon_h=30):
        out = []
        for c in self.channels():
            for p in c.get("prog", []):
                if p[1] > now and p[0] < now + horizon_h * 3600 and classify(p) == cat:
                    out.append((c, p))
        out.sort(key=lambda x: (x[1][0], x[0].get("num") or 999))
        return out

    def schedule(self, cid, now):
        c = self.by_id(cid)
        return [(c, p) for p in (c or {}).get("prog", []) if p[1] > now - 3600]

    def search(self, q, now):
        q = q.lower().strip()
        out = []
        for c in self.channels():
            for p in c.get("prog", []):
                if p[1] > now and (q in (p[2] or "").lower() or q in (p[3] or "").lower()):
                    out.append((c, p))
        out.sort(key=lambda x: x[1][0])
        return out

    # --- riproduzione
    def resolve(self, ch, timeout=8):
        for s in ch.get("sources", []):
            ua = s.get("ua") or UA
            try:
                req = urllib.request.Request(s["url"], headers={"User-Agent": ua})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    final = r.geturl()
                    head = r.read(8192).decode("utf-8", "ignore")
                if not head.lstrip().startswith("#EXTM3U"):
                    m = re.search(r"https?://[^\s\"'<>]+", head)
                    if not m:
                        continue
                    final = m.group(0).replace("&amp;", "&")
                    req = urllib.request.Request(final, headers={"User-Agent": ua})
                    with urllib.request.urlopen(req, timeout=timeout) as r2:
                        if not r2.read(4096).decode("utf-8", "ignore").lstrip().startswith("#EXTM3U"):
                            continue
                return final + "|User-Agent=" + urllib.parse.quote(ua, safe="")
            except Exception as e:
                self.log("sorgente non risponde (%s): %s" % (s["url"][:60], e))
        return None
