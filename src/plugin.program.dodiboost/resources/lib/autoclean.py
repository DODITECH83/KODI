# -*- coding: utf-8 -*-
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import tools


def run():
    mon = xbmc.Monitor()
    addon = xbmcaddon.Addon()
    icon = os.path.join(addon.getAddonInfo("path"), "icon.png")
    if mon.waitForAbort(90):  # non rallentare l'avvio
        return
    while not mon.abortRequested():
        addon = xbmcaddon.Addon()
        try:
            enabled = addon.getSettingBool("auto_enable")
            days = max(1, addon.getSettingInt("auto_days"))
            last = float(addon.getSetting("auto_last") or 0)
        except Exception:
            enabled, days, last = False, 7, 0
        if enabled and time.time() - last > days * 86400:
            freed = 0
            for p in ("special://temp", "special://home/addons/packages"):
                f, _n = tools.clean_dir(xbmcvfs.translatePath(p), min_age_s=86400)
                freed += f
            addon.setSetting("auto_last", str(time.time()))
            if freed > 5 * 1024 * 1024:
                xbmcgui.Dialog().notification("DoDi Boost", addon.getLocalizedString(30270) % tools.human(freed), icon, 4000)
        if mon.waitForAbort(6 * 3600):
            break
