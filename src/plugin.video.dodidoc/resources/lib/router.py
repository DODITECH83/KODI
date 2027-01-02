# -*- coding: utf-8 -*-
import json
import os
import sys
import time
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib import catalog as C
from resources.lib import playback as P
from resources.lib import store as S

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = sys.argv[0] if sys.argv else "plugin://plugin.video.dodidoc/"
PATH = ADDON.getAddonInfo("path")
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ICON, FANART = os.path.join(PATH, "icon.png"), os.path.join(PATH, "fanart.jpg")
BUNDLE = os.path.join(PATH, "resources", "data", "catalogo.json")
CAT_LABEL = {"natura": 30101, "storia": 30102, "scienza": 30103, "spazio": 30104, "viaggi": 30105, "societa": 30106,
             "crimine": 30107, "arte": 30108, "salute": 30109, "cibo": 30110, "sport": 30111, "altro": 30112}
PAGE = 60
WINPROP = "dodidoc.now"


def L(i):
    return ADDON.getLocalizedString(i)


def log(m):
    xbmc.log("[DoDiDoc] " + str(m), xbmc.LOGINFO)


def url(**kw):
    return BASE + "?" + urllib.parse.urlencode(kw)


def mm(sec):
    sec = int(sec or 0)
    h, r = divmod(sec, 3600)
    return "%d:%02d:%02d" % (h, r // 60, r % 60) if h else "%d:%02d" % (r // 60, r % 60)


def store():
    return S.Store(PROFILE)


_cat = None


def cat():
    global _cat
    if _cat is None:
        _cat = C.Catalog(PROFILE, ADDON.getSetting("catalog_url"), int(ADDON.getSetting("refresh_hours") or 12), BUNDLE, log)
    return _cat


def no_yt(items):
    """Se richiesto nelle impostazioni, nasconde i contenuti che passano da YouTube."""
    if ADDON.getSetting("no_yt") == "true":
        return [i for i in items if not str(i.get("id", "")).startswith("yt:")]
    return items


def visible():
    """Documentari mostrati, secondo la lingua scelta nelle impostazioni."""
    return no_yt(C.filter_lang(cat().items(), ADDON.getSetting("lang_mode") or 0))


def notify(msg, ms=4000):
    xbmcgui.Dialog().notification("DoDi Documentari", msg, ICON, ms)


def folder(label, plot="", playable=False, **kw):
    li = xbmcgui.ListItem(label)
    li.setArt({"icon": ICON, "thumb": ICON, "poster": ICON, "fanart": FANART})
    if plot:
        li.getVideoInfoTag().setPlot(plot)
    if playable:
        li.setProperty("IsPlayable", "true")
    xbmcplugin.addDirectoryItem(HANDLE, url(**kw), li, not playable)


def end(content="videos", sort=False):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


# ------------------------------------------------------------------ elenchi di documentari
def add_docs(items, st, resume=False):
    watched = st.watched()
    favs = set(st.favs())
    prog = st.progress() if resume else {}
    for it in items:
        iid = it["id"]
        li = xbmcgui.ListItem(it["t"])
        tag = li.getVideoInfoTag()
        tag.setTitle(it["t"])
        tag.setMediaType("video")
        plot = it.get("d") or ""
        plot = (plot + "\n\n" if plot else "") + L(30216) % it.get("s", "")
        tag.setPlot(plot)
        if it.get("y"):
            tag.setYear(int(it["y"]))
        if it.get("r"):
            tag.setDuration(int(it["r"]))
        tag.setStudios([it.get("s", "")])
        tag.setGenres([L(CAT_LABEL.get(it.get("c", "altro"), 30112))])
        if iid in watched:
            tag.setPlaycount(1)
        if resume and iid in prog:
            tag.setResumePoint(float(prog[iid]["pos"]), float(prog[iid].get("total") or it.get("r") or 0))
        th = it.get("th") or ICON
        li.setArt({"thumb": th, "icon": th, "poster": th, "fanart": th})
        li.setProperty("IsPlayable", "true")
        ctx = [(L(30207) if iid in favs else L(30206), "RunPlugin(%s)" % url(action="fav", id=iid)),
               (L(30208), "RunPlugin(%s)" % url(action="watched", id=iid))]
        if iid.startswith("yt:"):
            ctx += [(L(30240), "RunPlugin(%s)" % url(action="yt_app", id=iid)), (L(30241), "RunPlugin(%s)" % url(action="yt_addon", id=iid)), (L(30272), "RunPlugin(%s)" % url(action="yt_stk", id=iid))]
        li.addContextMenuItems(ctx)
        xbmcplugin.addDirectoryItem(HANDLE, url(action="play", id=iid), li, False)


def listing(items, st, page, again, resume=False):
    """Mostra una pagina di documentari con 'pagina successiva'."""
    if not items:
        notify(L(30209))
    chunk, page, pages = C.paginate(items, page, PAGE)
    add_docs(chunk, st, resume)
    if page < pages:
        folder("%s (%d/%d)" % (L(30009), page + 1, pages), page=page + 1, **again)
    end()


# ------------------------------------------------------------------ menu
def home():
    items = cat().items()
    if not items:
        xbmcgui.Dialog().ok("DoDi Documentari", L(30201))
    elif cat().stale:
        notify(L(30217))
    folder(L(30001), action="cats")
    folder(L(30002), action="new")
    folder(L(30003), action="italiani")
    folder(L(30012), action="sources")
    folder(L(30004), action="random", playable=True)
    folder(L(30005), action="cont")
    folder(L(30006), action="favs")
    folder(L(30007), action="search")
    folder(L(30242), action="yt_guide", playable=True)
    folder(L(30010), action="refresh", playable=True)
    folder(L(30008), action="settings", playable=True)
    end()


def cats():
    vis = visible()
    cn = C.counts(vis)
    for c in C.CATS:
        if cn.get(c):
            folder("%s  (%d)" % (L(CAT_LABEL[c]), cn[c]), action="cat", c=c)
    end()


def show_cat(c, page):
    items = C.newest(C.in_cat(visible(), c))
    xbmcplugin.setPluginCategory(HANDLE, L(CAT_LABEL.get(c, 30112)))
    if int(page or 1) == 1 and items:
        folder(L(30011), action="random", c=c, playable=True)
    listing(items, store(), page, {"action": "cat", "c": c})


def show_sources():
    srcs = C.sources(visible())
    for name, n in srcs:
        if n >= 2:
            folder("%s  (%d)" % (name, n), action="src", s=name)
    if not srcs:
        notify(L(30209))
    end()


def show_src(name, page):
    xbmcplugin.setPluginCategory(HANDLE, name)
    listing(C.newest(C.by_source(visible(), name)), store(), page, {"action": "src", "s": name})


def show_new(page):
    listing(C.newest(visible()), store(), page, {"action": "new"})


def show_it(page):
    items = C.newest([i for i in cat().items() if i.get("l") == "it"])
    listing(items, store(), page, {"action": "italiani"})


def show_cont():
    st = store()
    ids = st.continue_ids()
    items = [cat().get(i) for i in ids if cat().get(i)]
    listing(items, st, 1, {"action": "cont"}, resume=True)


def show_favs():
    st = store()
    items = [cat().get(i) for i in st.favs() if cat().get(i)]
    listing(items, st, 1, {"action": "favs"})


def do_search(q, page):
    if not q:
        q = xbmcgui.Dialog().input(L(30210))
        if not q:
            end()
            return
    listing(C.search(visible(), q), store(), page, {"action": "results", "q": q})


# ------------------------------------------------------------------ azioni
def toggle_fav(iid):
    on = store().toggle_fav(iid)
    notify(L(30213) if on else L(30214))
    xbmc.executebuiltin("Container.Refresh")


def mark_watched(iid):
    it = cat().get(iid) or {}
    store().mark_done(iid, it.get("t", ""))
    xbmc.executebuiltin("Container.Refresh")


def refresh():
    d = cat().load(force=True)
    n = len(d.get("items", []))
    notify(L(30211) % n if not cat().stale else L(30217))
    xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())


def pick_random(c=None):
    items = visible()
    if c:
        items = C.in_cat(items, c)
    it = C.pick_random(items, store().watched())
    if not it:
        notify(L(30209))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    play(it["id"])


def ask_resume(iid):
    pos = store().resume_point(iid)
    if not pos:
        return 0
    if ADDON.getSetting("ask_resume") == "false":
        return pos
    ok = xbmcgui.Dialog().yesno("DoDi Documentari", L(30203) % mm(pos), nolabel=L(30205), yeslabel=L(30204))
    return pos if ok else 0


def yt_pkg():
    return P.client_package(ADDON.getSetting("yt_mode"), ADDON.getSetting("yt_client"), ADDON.getSetting("yt_pkg"))


def yt_guide():
    xbmcgui.Dialog().textviewer("%s - YouTube" % "DoDi Documentari", L(30243))


def yt_app(iid):
    xbmc.executebuiltin(P.android_intent(iid, yt_pkg()))


def has_stk():
    return xbmc.getCondVisibility("System.HasAddon(plugin.video.sendtokodi)")


def stk_missing():
    """True se SendToKodi manca: propone l'installazione dal repository DoDi, altrimenti mostra la guida."""
    if has_stk():
        return False
    if xbmcgui.Dialog().yesno("DoDi Documentari - SendToKodi", L(30273)):
        xbmc.executebuiltin("InstallAddon(plugin.video.sendtokodi)")
        notify(L(30274))
    else:
        xbmcgui.Dialog().textviewer("DoDi Documentari - SendToKodi", L(30271))
    return True


def yt_stk(iid):
    if stk_missing():
        return
    xbmc.executebuiltin("PlayMedia(%s)" % P.sendtokodi_url(iid))


def yt_addon(iid):
    if not xbmc.getCondVisibility("System.HasAddon(plugin.video.youtube)"):
        notify(L(30202))
        return
    xbmc.executebuiltin("PlayMedia(%s)" % P.youtube_url(iid))


def play(iid):
    it = cat().get(iid) or {"id": iid, "t": ""}
    fail = lambda: (notify(L(30212)), xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem()))
    subs = []
    if iid.startswith("yt:"):
        if str(ADDON.getSetting("yt_mode")) == "4":
            if stk_missing():
                xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
                return
            path = P.sendtokodi_url(iid)
        elif P.use_official_app(ADDON.getSetting("yt_mode"), xbmc.getCondVisibility("System.Platform.Android")):
            notify(L(30244))
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            xbmc.executebuiltin(P.android_intent(iid, yt_pkg()))
            return
        else:
            if not xbmc.getCondVisibility("System.HasAddon(plugin.video.youtube)"):
                if xbmcgui.Dialog().yesno("DoDi Documentari", L(30202)):
                    xbmc.executebuiltin("InstallAddon(plugin.video.youtube)")
                xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
                return
            path = P.youtube_url(iid)
    elif iid.startswith("ia:"):
        try:
            path, subs = P.archive_stream(iid)
        except Exception as e:
            log("archive: %s" % e)
            path = ""
        if not path:
            return fail()
    else:
        return fail()
    resume = ask_resume(iid)
    xbmcgui.Window(10000).setProperty(WINPROP, json.dumps({"id": iid, "t": it.get("t", ""), "ts": time.time(), "resume": resume}))
    li = xbmcgui.ListItem(it.get("t", ""), path=path)
    if it.get("th"):
        li.setArt({"thumb": it["th"], "icon": it["th"]})
    if subs:
        li.setSubtitles(subs)
    li.getVideoInfoTag().setTitle(it.get("t", ""))
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def run():
    q = dict(urllib.parse.parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    a = q.get("action", "")
    page = q.get("page", 1)
    if a == "cats":
        cats()
    elif a == "cat":
        show_cat(q.get("c", "altro"), page)
    elif a == "sources":
        show_sources()
    elif a == "src":
        show_src(q.get("s", ""), page)
    elif a == "new":
        show_new(page)
    elif a == "italiani":
        show_it(page)
    elif a == "cont":
        show_cont()
    elif a == "favs":
        show_favs()
    elif a == "search":
        do_search("", 1)
    elif a == "results":
        do_search(q.get("q", ""), page)
    elif a == "random":
        pick_random(q.get("c"))
    elif a == "play":
        play(q.get("id", ""))
    elif a == "fav":
        toggle_fav(q.get("id", ""))
    elif a == "watched":
        mark_watched(q.get("id", ""))
    elif a == "refresh":
        refresh()
    elif a == "yt_guide":
        yt_guide()
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    elif a == "yt_app":
        yt_app(q.get("id", ""))
    elif a == "yt_stk":
        yt_stk(q.get("id", ""))
    elif a == "yt_addon":
        yt_addon(q.get("id", ""))
    elif a == "settings":
        ADDON.openSettings()
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    else:
        home()
