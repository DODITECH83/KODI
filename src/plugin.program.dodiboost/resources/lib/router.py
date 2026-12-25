# -*- coding: utf-8 -*-
import json
import os
import shutil
import sys
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib import tools

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = sys.argv[0] if sys.argv else "plugin://plugin.program.dodiboost/"
PATH = ADDON.getAddonInfo("path")
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ICON, FANART = os.path.join(PATH, "icon.png"), os.path.join(PATH, "fanart.jpg")
LIGHT_BACKUP = os.path.join(PROFILE, "impostazioni_prima_della_modalita_leggera.json")


def L(i):
    return ADDON.getLocalizedString(i)


def tp(p):
    return xbmcvfs.translatePath(p)


def paths():
    return {"temp": tp("special://temp"), "packages": tp("special://home/addons/packages"),
            "thumbs": tp("special://thumbnails"), "db": tp("special://database"), "userdata": tp("special://masterprofile")}


def jsonrpc(method, params):
    return json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))


def item(label, plot, **kw):
    li = xbmcgui.ListItem(label)
    li.setArt({"icon": ICON, "thumb": ICON, "fanart": FANART})
    li.getVideoInfoTag().setPlot(plot)
    xbmcplugin.addDirectoryItem(HANDLE, BASE + "?" + urllib.parse.urlencode(kw), li, False)


def home():
    item(L(30001), L(30101), action="boost")
    item(L(30002), L(30102), action="info")
    item(L(30003), L(30103), action="clean_cache")
    item(L(30004), L(30104), action="clean_thumbs")
    item(L(30005), L(30105), action="light_on")
    item(L(30006), L(30106), action="light_off")
    item(L(30007), L(30107), action="backup")
    item(L(30008), L(30108), action="restore")
    item(L(30009), "", action="settings")
    xbmcplugin.setContent(HANDLE, "files")
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def clean_cache(silent=False):
    p = paths()
    f1, n1 = tools.clean_dir(p["temp"])
    f2, n2 = tools.clean_dir(p["packages"])
    return f1 + f2, n1 + n2


def do_boost():
    freed, n = clean_cache()
    xbmcgui.Dialog().ok("DoDi Boost", L(30201) % (tools.human(freed), n))


def do_info():
    p = paths()
    try:
        free = shutil.disk_usage(p["userdata"]).free
    except OSError:
        free = 0
    rows = [(L(30210), tools.human(free)), (L(30211), tools.human(tools.dir_size(p["temp"]))),
            (L(30212), tools.human(tools.dir_size(p["packages"]))), (L(30213), tools.human(tools.dir_size(p["thumbs"]))),
            (L(30214), tools.human(tools.dir_size(os.path.join(p["userdata"], "addon_data"))))]
    xbmcgui.Dialog().textviewer("DoDi Boost", "\n".join("%-34s %s" % r for r in rows) + "\n\n" + L(30215))


def do_thumbs():
    if not xbmcgui.Dialog().yesno("DoDi Boost", L(30220)):
        return
    p = paths()
    freed, n = tools.clean_dir(p["thumbs"])
    tools.clear_textures_db(p["db"])
    if xbmcgui.Dialog().yesno("DoDi Boost", L(30221) % (tools.human(freed)) + "\n" + L(30222)):
        xbmc.executebuiltin("Quit")


def light_on():
    if not xbmcgui.Dialog().yesno("DoDi Boost", L(30230)):
        return
    saved, applied = {}, 0
    for sid, val in tools.LIGHT_SETTINGS:
        r = jsonrpc("Settings.GetSettingValue", {"setting": sid})
        if "result" not in r:
            continue
        saved[sid] = r["result"].get("value")
        w = jsonrpc("Settings.SetSettingValue", {"setting": sid, "value": val})
        if w.get("result") is True:
            applied += 1
    os.makedirs(PROFILE, exist_ok=True)
    if saved and not os.path.exists(LIGHT_BACKUP):  # non sovrascrivere i valori originali
        with open(LIGHT_BACKUP, "w", encoding="utf-8") as f:
            json.dump(saved, f)
    xbmcgui.Dialog().ok("DoDi Boost", L(30231) % applied)


def light_off():
    try:
        with open(LIGHT_BACKUP, "r", encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        xbmcgui.Dialog().ok("DoDi Boost", L(30240))
        return
    n = 0
    for sid, val in saved.items():
        if jsonrpc("Settings.SetSettingValue", {"setting": sid, "value": val}).get("result") is True:
            n += 1
    try:
        os.remove(LIGHT_BACKUP)
    except OSError:
        pass
    xbmcgui.Dialog().ok("DoDi Boost", L(30241) % n)


def do_backup():
    dest = xbmcgui.Dialog().browse(3, L(30250), "files")
    if not dest:
        return
    local = tp(dest)
    if "://" in local:
        xbmcgui.Dialog().ok("DoDi Boost", L(30252))
        return
    out, n = tools.make_backup(paths()["userdata"], local)
    xbmcgui.Dialog().ok("DoDi Boost", L(30251) % (n, out))


def do_restore():
    z = xbmcgui.Dialog().browse(1, L(30260), "files", ".zip")
    if not z:
        return
    if not xbmcgui.Dialog().yesno("DoDi Boost", L(30261)):
        return
    if "://" in tp(z):
        xbmcgui.Dialog().ok("DoDi Boost", L(30252))
        return
    try:
        n = tools.restore_backup(tp(z), paths()["userdata"])
    except Exception as e:
        xbmcgui.Dialog().ok("DoDi Boost", L(30262) % e)
        return
    if xbmcgui.Dialog().yesno("DoDi Boost", L(30263) % n):
        xbmc.executebuiltin("Quit")


def run():
    q = dict(urllib.parse.parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    a = q.get("action", "")
    {"boost": do_boost, "info": do_info, "clean_cache": do_boost, "clean_thumbs": do_thumbs, "light_on": light_on,
     "light_off": light_off, "backup": do_backup, "restore": do_restore,
     "settings": ADDON.openSettings}.get(a, home)()
