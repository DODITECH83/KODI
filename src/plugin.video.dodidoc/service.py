# DoDi Documentari - servizio: ricorda il punto raggiunto in ogni documentario
import os

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import store as S
from resources.lib import tracking as T

ADDON = xbmcaddon.Addon()
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
WIN = xbmcgui.Window(10000)
PROP = "dodidoc.now"


class Player(xbmc.Player):
    def __init__(self):
        super().__init__()
        self.t = T.Tracker(S.Store(PROFILE), lambda: WIN.getProperty(PROP), lambda: WIN.clearProperty(PROP))

    def onAVStarted(self):
        seek = self.t.started()
        if seek > 0:
            try:
                xbmc.sleep(1500)
                self.seekTime(seek)
            except RuntimeError:
                pass

    def onPlayBackStopped(self):
        self.t.stopped(False)

    def onPlayBackEnded(self):
        self.t.stopped(True)

    def tick(self):
        if self.t.cur and self.isPlayingVideo():
            try:
                self.t.tick(self.getTime(), self.getTotalTime())
            except RuntimeError:
                pass


if __name__ == "__main__":
    mon = xbmc.Monitor()
    pl = Player()
    while not mon.waitForAbort(10):
        pl.tick()
