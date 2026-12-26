# -*- coding: utf-8 -*-
"""Servizio: ricorda il punto di ascolto dei podcast (anche se spegni lo schermo o chiudi l'app)."""
import json
import os

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import store as S


class Tracker(xbmc.Player):
    def __init__(self, st):
        xbmc.Player.__init__(self)
        self.st, self.meta, self.last, self.total = st, None, 0, 0

    def onAVStarted(self):
        win = xbmcgui.Window(10000)
        raw = win.getProperty("dodiradio.now")
        win.clearProperty("dodiradio.now")
        self.meta = None
        if not raw:
            return
        try:
            meta = json.loads(raw)
            playing = self.getPlayingFile()
        except Exception:
            return
        if meta.get("url") and playing and playing[:60] != meta["url"][:60]:
            return  # e' partito altro: non e' il nostro episodio
        self.meta, self.last, self.total = meta, int(meta.get("start", 0)), int(meta.get("total", 0))

    def tick(self):
        if not self.meta:
            return
        try:
            if self.isPlaying():
                self.last = int(self.getTime())
                t = int(self.getTotalTime())
                if t > 0:
                    self.total = t
        except Exception:
            pass

    def flush(self, ended=False):
        m = self.meta
        if not m:
            return
        pos = self.total if ended and self.total else self.last
        self.st.save_pos(m["key"], pos, self.total, {k: m.get(k) for k in ("title", "show", "feed", "art", "url")})
        if ended or not self.isPlaying():
            self.meta = None

    def onPlayBackStopped(self):
        self.flush()
        self.meta = None

    def onPlayBackEnded(self):
        self.flush(ended=True)
        self.meta = None


def run():
    addon = xbmcaddon.Addon()
    profile = xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    p = Tracker(S.Store(profile))
    mon = xbmc.Monitor()
    n = 0
    while not mon.waitForAbort(2):
        p.tick()
        n += 1
        if n % 7 == 0 and p.meta:  # circa ogni 14 secondi
            p.flush()
