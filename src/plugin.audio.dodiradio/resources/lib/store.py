# -*- coding: utf-8 -*-
"""Memoria dell'add-on: preferiti, ultime radio, iscrizioni, punto di ascolto. Senza Kodi."""
import json
import os
import time

MAX_PROGRESS = 300
MIN_SAVE = 20      # sotto i 20 secondi non si salva
DONE_TAIL = 30     # a meno di 30 secondi dalla fine = ascoltato


def _load(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


class Store:
    def __init__(self, profile):
        self.p = profile
        self.f_fav = os.path.join(profile, "radio_preferite.json")
        self.f_recent = os.path.join(profile, "radio_recenti.json")
        self.f_subs = os.path.join(profile, "podcast_iscritti.json")
        self.f_prog = os.path.join(profile, "podcast_progressi.json")

    # radio
    def favs(self):
        return _load(self.f_fav, [])

    def toggle_fav(self, sid):
        f = self.favs()
        if sid in f:
            f.remove(sid)
            on = False
        else:
            f.append(sid)
            on = True
        _save(self.f_fav, f)
        return on

    def recent(self):
        return _load(self.f_recent, [])

    def add_recent(self, sid):
        r = [x for x in self.recent() if x != sid]
        r.insert(0, sid)
        _save(self.f_recent, r[:20])

    # podcast iscritti: {feed: {"name","art","author"}}
    def subs(self):
        return _load(self.f_subs, {})

    def toggle_sub(self, feed, name="", art="", author=""):
        s = self.subs()
        if feed in s:
            del s[feed]
            on = False
        else:
            s[feed] = {"name": name, "art": art, "author": author}
            on = True
        _save(self.f_subs, s)
        return on

    # progressi: {key: {"pos","total","ts","done","title","show","feed","art"}}
    def progress(self):
        return _load(self.f_prog, {})

    def get_pos(self, key):
        p = self.progress().get(key)
        if p and not p.get("done"):
            return int(p.get("pos", 0))
        return 0

    def save_pos(self, key, pos, total, meta=None):
        pos, total = int(pos), int(total or 0)
        prog = self.progress()
        old = prog.get(key, {})
        if pos < MIN_SAVE and not old:
            return
        done = total > 0 and pos >= total - DONE_TAIL
        e = dict(old)
        e.update({"pos": 0 if done else pos, "total": total, "ts": int(time.time()), "done": done})
        if meta:
            e.update({k: v for k, v in meta.items() if v})
        prog[key] = e
        if len(prog) > MAX_PROGRESS:  # tieni i piu' recenti
            for k, _ in sorted(prog.items(), key=lambda kv: kv[1].get("ts", 0))[: len(prog) - MAX_PROGRESS]:
                del prog[k]
        _save(self.f_prog, prog)

    def mark_done(self, key, done=True):
        prog = self.progress()
        e = prog.setdefault(key, {"pos": 0, "total": 0, "ts": int(time.time())})
        e["done"] = done
        if done:
            e["pos"] = 0
        _save(self.f_prog, prog)

    def is_done(self, key):
        return bool(self.progress().get(key, {}).get("done"))

    def continue_list(self):
        items = [(k, v) for k, v in self.progress().items() if not v.get("done") and v.get("pos", 0) >= MIN_SAVE]
        items.sort(key=lambda kv: kv[1].get("ts", 0), reverse=True)
        return items
