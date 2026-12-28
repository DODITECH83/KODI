# -*- coding: utf-8 -*-
"""Memoria dell'add-on: preferiti e punto raggiunto. Senza Kodi."""
import json
import os
import time

MAX_PROGRESS = 400
MIN_SAVE = 60        # sotto il minuto non si salva
DONE_TAIL = 180      # a meno di 3 minuti dalla fine = visto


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
        self.f_fav = os.path.join(profile, "doc_preferiti.json")
        self.f_prog = os.path.join(profile, "doc_progressi.json")

    def favs(self):
        return _load(self.f_fav, [])

    def toggle_fav(self, iid):
        f = self.favs()
        on = iid not in f
        if on:
            f.insert(0, iid)
        else:
            f.remove(iid)
        _save(self.f_fav, f)
        return on

    def progress(self, iid=None):
        p = _load(self.f_prog, {})
        return p if iid is None else p.get(iid)

    def set_progress(self, iid, pos, total, title="", done=False):
        p = _load(self.f_prog, {})
        old = p.get(iid, {})
        p[iid] = {"pos": int(pos), "total": int(total or old.get("total", 0)), "ts": int(time.time()),
                  "t": title or old.get("t", ""), "done": bool(done)}
        if len(p) > MAX_PROGRESS:
            for k in sorted(p, key=lambda k: p[k]["ts"])[: len(p) - MAX_PROGRESS]:
                del p[k]
        _save(self.f_prog, p)

    def mark_done(self, iid, title=""):
        old = self.progress(iid) or {}
        self.set_progress(iid, old.get("total", 0), old.get("total", 0), title, True)

    def resume_point(self, iid):
        p = self.progress(iid)
        if p and not p.get("done") and p.get("pos", 0) >= MIN_SAVE:
            return p["pos"]
        return 0

    def watched(self):
        return {k for k, v in self.progress().items() if v.get("done")}

    def continue_ids(self, limit=60):
        p = self.progress()
        ids = [k for k, v in p.items() if not v.get("done") and v.get("pos", 0) >= MIN_SAVE]
        ids.sort(key=lambda k: p[k]["ts"], reverse=True)
        return ids[:limit]
