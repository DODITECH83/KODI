# -*- coding: utf-8 -*-
"""Segue il documentario in riproduzione e ne salva il punto. Senza Kodi."""
import json
import time

from . import store as S

WINDOW_SECONDS = 120     # il 'now' scritto dal plugin vale per due minuti


class Tracker:
    def __init__(self, store, getprop, clearprop, clock=time.time):
        self.store, self.getprop, self.clearprop, self.clock = store, getprop, clearprop, clock
        self.cur = None
        self.last = (0, 0)

    def started(self):
        """Da chiamare quando parte un video. Ritorna i secondi a cui saltare (0 = niente)."""
        raw = self.getprop()
        self.cur = None
        if not raw:
            return 0
        try:
            now = json.loads(raw)
        except ValueError:
            return 0
        self.clearprop()
        if self.clock() - float(now.get("ts", 0)) > WINDOW_SECONDS or not now.get("id"):
            return 0
        self.cur, self.last = now, (0, 0)
        return int(now.get("resume") or 0)

    def tick(self, pos, total):
        if not self.cur:
            return
        self.last = (int(pos), int(total or 0))
        if pos >= S.MIN_SAVE:
            self.store.set_progress(self.cur["id"], pos, total, self.cur.get("t", ""))

    def stopped(self, ended):
        cur, (pos, total) = self.cur, self.last
        self.cur = None
        if not cur:
            return
        if ended or (total and total - pos <= S.DONE_TAIL and pos >= S.MIN_SAVE):
            self.store.mark_done(cur["id"], cur.get("t", ""))
        elif pos >= S.MIN_SAVE:
            self.store.set_progress(cur["id"], pos, total, cur.get("t", ""))
