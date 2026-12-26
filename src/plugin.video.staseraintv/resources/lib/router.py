# -*- coding: utf-8 -*-
import os
import sys
import time
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib import guida as G

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = sys.argv[0] if sys.argv else "plugin://plugin.video.staseraintv/"
PATH = ADDON.getAddonInfo("path")
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ICON, FANART = os.path.join(PATH, "icon.png"), os.path.join(PATH, "fanart.jpg")
GIORNI = None


def L(i):
    return ADDON.getLocalizedString(i)


def log(m):
    xbmc.log("[StaseraInTV] " + str(m), xbmc.LOGINFO)


def url(**kw):
    return BASE + "?" + urllib.parse.urlencode(kw)


def guide():
    return G.Guida(os.path.join(PATH, "resources", "data", "guida.json"), PROFILE,
                   ADDON.getSetting("guida_url"), int(ADDON.getSetting("refresh_hours") or 3), log)


def folder(label, plot="", **kw):
    li = xbmcgui.ListItem(label)
    li.setArt({"icon": ICON, "thumb": ICON, "fanart": FANART})
    if plot:
        li.getVideoInfoTag().setPlot(plot)
    xbmcplugin.addDirectoryItem(HANDLE, url(**kw), li, True)


def day_tag(ts, now):
    d = (G.day_start(ts) - G.day_start(now)) // 86400
    return "" if d == 0 else (L(30401) + " " if d == 1 else L(30402) + " ")


def prog_item(ch, p, now, mode="start"):
    """mode: 'now' (con avanzamento) | 'start' (con ora d'inizio)"""
    title = p[2] or "?"
    logo = ch.get("logo") or ICON
    name = ch["name"]
    if mode == "now":
        pct = int(100 * (now - p[0]) / max(1, p[1] - p[0]))
        label = "[B]%s[/B]   %s   [COLOR gray]%s-%s · %d%%[/COLOR]" % (name, title, G.hhmm(p[0]), G.hhmm(p[1]), pct)
    else:
        label = "[COLOR gray]%s%s[/COLOR]   [B]%s[/B]   %s" % (day_tag(p[0], now), G.hhmm(p[0]), name, title)
    li = xbmcgui.ListItem(label)
    li.setArt({"icon": logo, "thumb": logo, "poster": logo, "fanart": FANART})
    nxt = G.upcoming(ch, max(now, p[0]), 1)
    plot = "[B]%s[/B]\n%s-%s · %s" % (title, G.hhmm(p[0]), G.hhmm(p[1]), name)
    if p[3]:
        plot += "\n\n" + p[3]
    if mode == "now" and nxt:
        plot += "\n\n%s %s %s" % (L(30410), G.hhmm(nxt[0][0]), nxt[0][2])
    tag = li.getVideoInfoTag()
    tag.setTitle(title)
    tag.setPlot(plot)
    li.setProperty("IsPlayable", "true")
    if p[0] > now:
        li.addContextMenuItems([(L(30420), "RunPlugin(%s)" % url(action="remind", id=ch["id"], start=p[0], title=title))])
    xbmcplugin.addDirectoryItem(HANDLE, url(action="play", id=ch["id"]), li, False)


def end(sort=False):
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def need_data(g):
    if g.channels():
        return True
    xbmcgui.Dialog().ok("Stasera in TV", L(30430))
    end()
    return False


# --------------------------------------------------------------------------- pagine
def home():
    g = guide()
    g.refresh()
    gen = g.generated()
    info = (L(30431) % time.strftime("%d/%m %H:%M", time.localtime(gen))) if gen else L(30430)
    folder(L(30001), info, action="now")
    folder(L(30002), info, action="prime")
    folder(L(30003), info, action="slots")
    folder(L(30004), info, action="genres")
    folder(L(30005), info, action="channels")
    folder(L(30006), info, action="search")
    li = xbmcgui.ListItem(L(30007))
    li.setArt({"icon": ICON, "fanart": FANART})
    xbmcplugin.addDirectoryItem(HANDLE, url(action="update"), li, False)
    li = xbmcgui.ListItem(L(30008))
    li.setArt({"icon": ICON, "fanart": FANART})
    xbmcplugin.addDirectoryItem(HANDLE, url(action="settings"), li, False)
    end()


def view_now():
    g, now = guide(), int(time.time())
    if not need_data(g):
        return
    for c, p in g.now_list(now):
        prog_item(c, p, now, "now")
    end()


def view_prime():
    g, now = guide(), int(time.time())
    if not need_data(g):
        return
    ts, rows = g.prime_time(now)
    if not rows:
        xbmcgui.Dialog().notification("Stasera in TV", L(30440), ICON, 3000)
    for c, p in rows:
        prog_item(c, p, now, "start" if p[0] > now else "now")
    end()


SLOTS = [(30011, 6, 12), (30012, 12, 18), (30013, 18, 23), (30014, 23, 30)]


def view_slots():
    for lab, a, b in SLOTS:
        folder("%s  (%02d-%02d)" % (L(lab), a % 24, b % 24), action="slot", a=a, b=b)
    end()


def view_slot(a, b):
    g, now = guide(), int(time.time())
    if not need_data(g):
        return
    for c, p in g.slot(now, int(a), int(b)):
        prog_item(c, p, now, "start" if p[0] > now else "now")
    end()


GENRES = [("film", 30021), ("serie", 30022), ("notizie", 30023), ("sport", 30024), ("documentari", 30025),
          ("bambini", 30026), ("intrattenimento", 30027)]


def view_genres():
    g, now = guide(), int(time.time())
    if not need_data(g):
        return
    for k, lab in GENRES:
        n = len(g.by_category(k, now))
        if n:
            folder("%s  (%d)" % (L(lab), n), action="genre", g=k)
    end()


def view_genre(k):
    g, now = guide(), int(time.time())
    for c, p in g.by_category(k, now):
        prog_item(c, p, now, "start" if p[0] > now else "now")
    end()


def view_channels():
    g = guide()
    if not need_data(g):
        return
    for c in g.channels():
        li = xbmcgui.ListItem("%s  %s" % (c.get("num") or "", c["name"]))
        logo = c.get("logo") or ICON
        li.setArt({"icon": logo, "thumb": logo, "poster": logo, "fanart": FANART})
        xbmcplugin.addDirectoryItem(HANDLE, url(action="schedule", id=c["id"]), li, True)
    end()


def view_schedule(cid):
    g, now = guide(), int(time.time())
    for c, p in g.schedule(cid, now):
        prog_item(c, p, now, "start" if p[0] > now else "now")
    end()


def view_search():
    g, now = guide(), int(time.time())
    if not need_data(g):
        return
    q = xbmcgui.Dialog().input(L(30006))
    if not q:
        end()
        return
    rows = g.search(q, now)
    if not rows:
        xbmcgui.Dialog().notification("Stasera in TV", L(30440), ICON, 3000)
    for c, p in rows:
        prog_item(c, p, now, "start" if p[0] > now else "now")
    end()


# --------------------------------------------------------------------------- azioni
def play(cid):
    g = guide()
    ch = g.by_id(cid)
    if not ch:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    if int(ADDON.getSetting("play_mode") or 0) == 1:  # apri con DoDiStream
        tpl = (ADDON.getSetting("dodistream_url") or "").strip()
        if not tpl:
            xbmcgui.Dialog().ok("Stasera in TV", L(30450))
        else:
            xbmc.executebuiltin("PlayMedia(%s)" % tpl.format(name=urllib.parse.quote(ch["name"]), id=ch["id"], epg=ch.get("epg", "")))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    dlg = xbmcgui.DialogProgressBG()
    dlg.create("Stasera in TV", ch["name"])
    final = g.resolve(ch)
    dlg.close()
    if not final:
        xbmcgui.Dialog().notification("Stasera in TV", L(30451), xbmcgui.NOTIFICATION_WARNING, 6000)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    li = xbmcgui.ListItem(ch["name"], path=final)
    li.setArt({"icon": ch.get("logo") or ICON, "thumb": ch.get("logo") or ICON})
    li.setMimeType("application/vnd.apple.mpegurl")
    li.setContentLookup(False)
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def remind(cid, start, title):
    lead = int(ADDON.getSetting("reminder_lead") or 5)
    start = int(start)
    mins = max(0, int((start - time.time()) / 60) - lead)
    g = guide()
    ch = g.by_id(cid) or {"name": cid}
    msg = "%s: %s" % (ch["name"], title.replace(",", " ").replace(")", " ").replace("(", " "))
    head = L(30421).replace(",", " ")
    xbmc.executebuiltin("AlarmClock(stasera_%s_%d,Notification(%s,%s,8000),%d,silent)" % (cid, start, head, msg, mins))
    xbmcgui.Dialog().notification("Stasera in TV", L(30422) % lead, ICON, 4000)


def update():
    ok = guide().refresh(force=True)
    xbmcgui.Dialog().notification("Stasera in TV", L(30441 if ok else 30442), ICON, 4000)
    xbmc.executebuiltin("Container.Refresh")


def run():
    q = dict(urllib.parse.parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    a = q.get("action", "")
    if a == "now":
        view_now()
    elif a == "prime":
        view_prime()
    elif a == "slots":
        view_slots()
    elif a == "slot":
        view_slot(q.get("a", 18), q.get("b", 23))
    elif a == "genres":
        view_genres()
    elif a == "genre":
        view_genre(q.get("g", ""))
    elif a == "channels":
        view_channels()
    elif a == "schedule":
        view_schedule(q.get("id", ""))
    elif a == "search":
        view_search()
    elif a == "play":
        play(q.get("id", ""))
    elif a == "remind":
        remind(q.get("id", ""), q.get("start", "0"), q.get("title", ""))
    elif a == "update":
        update()
    elif a == "settings":
        ADDON.openSettings()
    else:
        home()
