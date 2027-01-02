# -*- coding: utf-8 -*-
import json
import os
import sys
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib import podcasts as P
from resources.lib import radio as R
from resources.lib import store as S

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = sys.argv[0] if sys.argv else "plugin://plugin.audio.dodiradio/"
PATH = ADDON.getAddonInfo("path")
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ICON, FANART = os.path.join(PATH, "icon.png"), os.path.join(PATH, "fanart.jpg")
GROUP_LABEL = {"pop": 30211, "rock": 30212, "dance": 30213, "italiana": 30214, "notizie": 30215, "sport": 30216,
               "classica_jazz": 30217, "anni": 30218, "religiosa": 30219, "altre": 30220}


def L(i):
    return ADDON.getLocalizedString(i)


def log(m):
    xbmc.log("[DoDiRadio] " + str(m), xbmc.LOGINFO)


def url(**kw):
    return BASE + "?" + urllib.parse.urlencode(kw)


def mm(sec):
    sec = int(sec or 0)
    h, r = divmod(sec, 3600)
    return "%d:%02d:%02d" % (h, r // 60, r % 60) if h else "%d:%02d" % (r // 60, r % 60)


def store():
    return S.Store(PROFILE)


def radios():
    return R.Radios(PROFILE, ADDON.getSetting("radio_url"), int(ADDON.getSetting("refresh_hours") or 12), log)


def folder(label, art=None, plot="", ctx=None, **kw):
    li = xbmcgui.ListItem(label)
    li.setArt({"icon": art or ICON, "thumb": art or ICON, "poster": art or ICON, "fanart": FANART})
    if plot:
        li.getMusicInfoTag().setComment(plot)
    if ctx:
        li.addContextMenuItems(ctx)
    xbmcplugin.addDirectoryItem(HANDLE, url(**kw), li, True)


def end(content="songs"):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def notify(msg, ms=4000):
    xbmcgui.Dialog().notification("DoDi Radio e Podcast", msg, ICON, ms)


# ------------------------------------------------------------------ menu
def home():
    folder(L(30001), action="radio")
    folder(L(30002), action="podcast")
    folder(L(30003), action="cont")
    folder(L(30004), action="favs")
    li = xbmcgui.ListItem(L(30008))
    li.setArt({"icon": ICON, "fanart": FANART})
    xbmcplugin.addDirectoryItem(HANDLE, url(action="settings"), li, False)
    end()


def radio_menu():
    r = radios()
    r.refresh()
    folder(L(30101), action="r_all")
    folder(L(30102), action="r_groups")
    folder(L(30004), action="favs")
    folder(L(30103), action="r_recent")
    folder(L(30104), action="r_search")
    li = xbmcgui.ListItem(L(30105))
    li.setArt({"icon": ICON, "fanart": FANART})
    xbmcplugin.addDirectoryItem(HANDLE, url(action="r_update"), li, False)
    end()


def station_item(s, favs):
    li = xbmcgui.ListItem(s["name"])
    logo = s.get("logo") or ICON
    li.setArt({"icon": logo, "thumb": logo, "poster": logo, "fanart": FANART})
    info = " · ".join(x for x in (L(GROUP_LABEL.get(s["group"], 30220)), ("%d kbps" % s["bitrate"]) if s.get("bitrate") else "",
                                  s.get("place", "")) if x)
    if s.get("video"):
        li.getVideoInfoTag().setPlot(info)
    else:
        tag = li.getMusicInfoTag()
        tag.setTitle(s["name"])
        tag.setComment(info)
    li.setProperty("IsPlayable", "true")
    fav = s["id"] in favs
    li.addContextMenuItems([(L(30310 if fav else 30311), "RunPlugin(%s)" % url(action="r_fav", id=s["id"]))])
    xbmcplugin.addDirectoryItem(HANDLE, url(action="r_play", id=s["id"]), li, False)


def list_stations(sts):
    favs = store().favs()
    for s in sts:
        station_item(s, favs)
    end()


def radio_groups():
    for g, n in radios().groups():
        folder("%s  (%d)" % (L(GROUP_LABEL.get(g, 30220)), n), action="r_group", g=g)
    end()


def radio_favs():
    r = radios()
    byid = {s["id"]: s for s in r.all()}
    sts = [byid[i] for i in store().favs() if i in byid]
    if not sts:
        notify(L(30320))
    list_stations(sts)


def radio_recent():
    r = radios()
    byid = {s["id"]: s for s in r.all()}
    list_stations([byid[i] for i in store().recent() if i in byid])


def radio_search():
    q = xbmcgui.Dialog().input(L(30104))
    if not q:
        end()
        return
    sts = radios().search(q)
    if not sts:
        notify(L(30330))
    list_stations(sts)


def radio_play(sid):
    r = radios()
    s = r.by_id(sid)
    if not s:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    store().add_recent(sid)
    li = xbmcgui.ListItem(s["name"], path=s["url"])
    li.setArt({"icon": s.get("logo") or ICON, "thumb": s.get("logo") or ICON})
    if not s.get("video"):
        li.getMusicInfoTag().setTitle(s["name"])
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


# ------------------------------------------------------------------ podcast
def podcast_menu():
    folder(L(30003), action="cont")
    folder(L(30121), action="p_subs")
    if radios().podcasts():
        folder(L(30124), action="p_rec")
    folder(L(30122), action="p_top")
    folder(L(30123), action="p_search")
    end()


def show_item(name, art, author, feed=None, itunes_id=None):
    st = store()
    subscribed = bool(feed) and feed in st.subs()
    ctx = []
    if feed:
        ctx.append((L(30340 if subscribed else 30341),
                    "RunPlugin(%s)" % url(action="p_sub", feed=feed, name=name, art=art or "", author=author or "")))
    kw = {"action": "p_show", "feed": feed} if feed else {"action": "p_itunes", "id": itunes_id}
    folder(name, art, author, ctx, **kw)


def podcast_subs():
    subs = store().subs()
    if not subs:
        notify(L(30350))
    for feed, m in sorted(subs.items(), key=lambda kv: kv[1].get("name", "").lower()):
        show_item(m.get("name", feed), m.get("art"), m.get("author"), feed=feed)
    end()


def podcast_rec():
    for p in radios().podcasts():
        show_item(p["name"], p.get("logo"), p.get("author"), feed=p["feed"])
    end()


def podcast_top():
    try:
        for p in P.top_italy():
            show_item(p["name"], p["art"], p["author"], itunes_id=p["itunes_id"])
    except Exception as e:
        log("classifica: %s" % e)
        notify(L(30351))
    end()


def podcast_search():
    q = xbmcgui.Dialog().input(L(30123))
    if not q:
        end()
        return
    try:
        res = P.search(q)
    except Exception as e:
        log("ricerca podcast: %s" % e)
        notify(L(30351))
        res = []
    if not res:
        notify(L(30330))
    for p in res:
        show_item(p["name"], p["art"], p["author"], feed=p["feed"])
    end()


def podcast_itunes(iid):
    try:
        feed = P.feed_of_itunes(iid)
    except Exception as e:
        log("lookup: %s" % e)
        feed = ""
    if not feed:
        notify(L(30351))
        end()
        return
    podcast_show(feed)


def episode_item(ep, show, feed, st):
    key = ep["key"]
    pos = st.get_pos(key)
    done = st.is_done(key)
    mark = "[COLOR gray]✓ [/COLOR]" if done else ("[COLOR orange]▶ %s  [/COLOR]" % mm(pos) if pos else "")
    li = xbmcgui.ListItem(mark + ep["title"])
    art = ep.get("art") or show.get("art") or ICON
    li.setArt({"icon": art, "thumb": art, "poster": art, "fanart": FANART})
    tag = li.getMusicInfoTag()
    tag.setTitle(ep["title"])
    tag.setArtist(show.get("title", ""))
    tag.setAlbum(show.get("title", ""))
    if ep["dur"]:
        tag.setDuration(ep["dur"])
    tag.setComment("%s\n%s" % (ep["date"], ep["desc"]))
    li.setProperty("IsPlayable", "true")
    li.addContextMenuItems([(L(30360 if not done else 30361), "RunPlugin(%s)" % url(action="p_done", key=key, v="0" if done else "1"))])
    xbmcplugin.addDirectoryItem(HANDLE, url(action="p_play", feed=feed, key=key), li, False)


def podcast_show(feed):
    try:
        show = P.Feeds(PROFILE).load(feed)
    except Exception as e:
        log("feed %s: %s" % (feed, e))
        notify(L(30351))
        end()
        return
    st = store()
    for ep in show["episodes"]:
        episode_item(ep, show, feed, st)
    end()


def _resolve_episode(key, url_, title, show, feed, art, total=0):
    st = store()
    pos = st.get_pos(key)
    back = int(ADDON.getSetting("resume_back") or 10)
    start = max(0, pos - back) if pos else 0
    li = xbmcgui.ListItem(title, path=url_)
    li.setArt({"icon": art or ICON, "thumb": art or ICON})
    tag = li.getMusicInfoTag()
    tag.setTitle(title)
    tag.setArtist(show)
    if start:
        li.setProperty("StartOffset", str(start))
    xbmcgui.Window(10000).setProperty("dodiradio.now", json.dumps(
        {"key": key, "url": url_, "title": title, "show": show, "feed": feed, "art": art or "", "start": start, "total": total}))
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def podcast_play(feed, key):
    try:
        show = P.Feeds(PROFILE).load(feed)
    except Exception as e:
        log("feed: %s" % e)
        notify(L(30351))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    ep = next((e for e in show["episodes"] if e["key"] == key), None)
    if not ep:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    _resolve_episode(key, ep["url"], ep["title"], show["title"], feed, ep.get("art") or show.get("art"), ep["dur"])


def continue_list():
    items = store().continue_list()
    if not items:
        notify(L(30352))
    for key, m in items:
        label = "[B]%s[/B]  %s  [COLOR gray]%s / %s[/COLOR]" % (m.get("show", ""), m.get("title", ""), mm(m.get("pos")), mm(m.get("total")))
        li = xbmcgui.ListItem(label)
        art = m.get("art") or ICON
        li.setArt({"icon": art, "thumb": art, "poster": art, "fanart": FANART})
        tag = li.getMusicInfoTag()
        tag.setTitle(m.get("title", ""))
        tag.setArtist(m.get("show", ""))
        li.setProperty("IsPlayable", "true")
        li.addContextMenuItems([(L(30361 if False else 30360), "RunPlugin(%s)" % url(action="p_done", key=key, v="1"))])
        xbmcplugin.addDirectoryItem(HANDLE, url(action="p_cont_play", key=key), li, False)
    end()


def continue_play(key):
    m = store().progress().get(key)
    if not m or not m.get("url"):
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    _resolve_episode(key, m["url"], m.get("title", ""), m.get("show", ""), m.get("feed", ""), m.get("art"), m.get("total", 0))


# ------------------------------------------------------------------ azioni
def run():
    q = dict(urllib.parse.parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    a = q.get("action", "")
    if a == "radio":
        radio_menu()
    elif a == "r_all":
        list_stations(radios().all())
    elif a == "r_groups":
        radio_groups()
    elif a == "r_group":
        list_stations([s for s in radios().all() if s["group"] == q.get("g")])
    elif a == "favs":
        radio_favs()
    elif a == "r_recent":
        radio_recent()
    elif a == "r_search":
        radio_search()
    elif a == "r_play":
        radio_play(q.get("id", ""))
    elif a == "r_fav":
        notify(L(30312 if store().toggle_fav(q.get("id", "")) else 30313), 2500)
        xbmc.executebuiltin("Container.Refresh")
    elif a == "r_update":
        notify(L(30106 if radios().refresh(force=True) else 30107))
        xbmc.executebuiltin("Container.Refresh")
    elif a == "podcast":
        podcast_menu()
    elif a == "p_subs":
        podcast_subs()
    elif a == "p_rec":
        podcast_rec()
    elif a == "p_top":
        podcast_top()
    elif a == "p_search":
        podcast_search()
    elif a == "p_itunes":
        podcast_itunes(q.get("id", ""))
    elif a == "p_show":
        podcast_show(q.get("feed", ""))
    elif a == "p_play":
        podcast_play(q.get("feed", ""), q.get("key", ""))
    elif a == "p_sub":
        on = store().toggle_sub(q.get("feed", ""), q.get("name", ""), q.get("art", ""), q.get("author", ""))
        notify(L(30342 if on else 30343), 2500)
        xbmc.executebuiltin("Container.Refresh")
    elif a == "p_done":
        store().mark_done(q.get("key", ""), q.get("v") == "1")
        xbmc.executebuiltin("Container.Refresh")
    elif a == "cont":
        continue_list()
    elif a == "p_cont_play":
        continue_play(q.get("key", ""))
    elif a == "settings":
        ADDON.openSettings()
    else:
        home()
