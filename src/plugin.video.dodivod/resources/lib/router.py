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
from resources.lib import diagnosi as DG
from resources.lib import dove as DV
from resources.lib import free as F
from resources.lib import genres as G
from resources.lib import playback as P
from resources.lib import store as S
from resources.lib import streaming as ST

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = sys.argv[0] if sys.argv else "plugin://plugin.video.dodivod/"
PATH = ADDON.getAddonInfo("path")
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ICON, FANART = os.path.join(PATH, "icon.png"), os.path.join(PATH, "fanart.jpg")
BUNDLE = os.path.join(PATH, "resources", "data", "catalogo.json")
SECTIONS = [("film", 30001), ("serie", 30002), ("kids", 30003), ("concerti", 30004), ("teatro", 30005), ("imparare", 30006)]
PAGE = 60
WINPROP = "dodivod.now"
UNLOCK = "dodivod.unlock"
UNLOCK_SECONDS = 15 * 60
PLAYABLE_ACTIONS = ("play", "random", "dove_info", "refresh", "settings", "missing", "rai_play", "pluto_play")


def L(i):
    return ADDON.getLocalizedString(i)


def lang():
    try:
        return "en" if xbmc.getLanguage(xbmc.ISO_639_1) == "en" else "it"
    except Exception:
        return "it"


def log(m):
    xbmc.log("[DoDiVOD] " + str(m), xbmc.LOGINFO)


def url(**kw):
    return BASE + "?" + urllib.parse.urlencode(kw)


def mm(sec):
    sec = int(sec or 0)
    h, r = divmod(sec, 3600)
    return "%d:%02d:%02d" % (h, r // 60, r % 60) if h else "%d:%02d" % (r // 60, r % 60)


def store():
    return S.Store(PROFILE)


_cat = None
_dove = None


def cat():
    global _cat
    if _cat is None:
        _cat = C.Catalog(PROFILE, ADDON.getSetting("catalog_url"), int(ADDON.getSetting("refresh_hours") or 12), BUNDLE, log)
    return _cat


def dove():
    global _dove
    if _dove is None:
        _dove = DV.Dove(PROFILE, ADDON.getSetting("dove_url"), int(ADDON.getSetting("refresh_hours") or 12), log)
    return _dove


def no_yt(items):
    """Se richiesto nelle impostazioni, nasconde i contenuti che passano da YouTube."""
    if ADDON.getSetting("no_yt") == "true":
        return [i for i in items if not str(i.get("id", "")).startswith("yt:")]
    return items


def visible(sec=None):
    """Contenuti mostrati. Le viste globali escludono i Kids; i Kids non si filtrano per lingua."""
    items = C.in_sec(cat().items(), sec) if sec else [i for i in cat().items() if i.get("sec") != "kids"]
    return no_yt(items if sec == "kids" else C.filter_lang(items, ADDON.getSetting("lang_mode") or 2))


def notify(msg, ms=4000):
    xbmcgui.Dialog().notification("DoDi VOD", msg, ICON, ms)


def folder(label, plot="", playable=False, ext=False, art=None, **kw):
    li = xbmcgui.ListItem(label)
    li.setArt({"icon": art or ICON, "thumb": art or ICON, "poster": art or ICON, "fanart": FANART})
    if plot:
        li.getVideoInfoTag().setPlot(plot)
    if playable:
        li.setProperty("IsPlayable", "true")
    xbmcplugin.addDirectoryItem(HANDLE, kw.pop("_url", None) or url(**kw), li, not playable)


def end(content="videos"):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


# ------------------------------------------------------------------ PIN dei genitori
def pin_set():
    return (ADDON.getSetting("parental_pin") or "").strip()


def unlocked():
    p = xbmcgui.Window(10000).getProperty(UNLOCK)
    try:
        return bool(p) and time.time() - float(p) < UNLOCK_SECONDS
    except ValueError:
        return False


def ask_pin():
    got = xbmcgui.Dialog().input(L(30217), type=xbmcgui.INPUT_NUMERIC, option=xbmcgui.ALPHANUM_HIDE_INPUT)
    if got == pin_set():
        xbmcgui.Window(10000).setProperty(UNLOCK, str(time.time()))
        return True
    if got:
        notify(L(30218))
    return False


def needs_pin(a, q):
    if not pin_set() or unlocked():
        return False
    if a in ("", "fav", "watched", "refresh", "missing"):
        return False
    if q.get("sec") == "kids":
        return False
    if a == "play":
        it = cat().get(q.get("id", ""))
        return not (it and it.get("sec") == "kids")
    return True


# ------------------------------------------------------------------ elenchi
def add_items(items, st, resume=False):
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
        tag.setPlot((plot + "\n\n" if plot else "") + L(30215) % it.get("s", ""))
        if it.get("y"):
            tag.setYear(int(it["y"]))
        if it.get("r"):
            tag.setDuration(int(it["r"]))
        tag.setStudios([it.get("s", "")])
        tag.setGenres([G.label(it.get("sec", ""), it.get("c", "altro"), lang())])
        if iid in watched:
            tag.setPlaycount(1)
        if resume and iid in prog:
            tag.setResumePoint(float(prog[iid]["pos"]), float(prog[iid].get("total") or it.get("r") or 0))
        th = it.get("th") or ICON
        li.setArt({"thumb": th, "icon": th, "poster": th, "fanart": th})
        li.setProperty("IsPlayable", "true")
        ctx = list([(L(30207) if iid in favs else L(30206), "RunPlugin(%s)" % url(action="fav", id=iid)),
                                (L(30208), "RunPlugin(%s)" % url(action="watched", id=iid))])
        if iid.startswith("yt:"):
            ctx += [(L(30240), "RunPlugin(%s)" % url(action="yt_app", id=iid)), (L(30241), "RunPlugin(%s)" % url(action="yt_addon", id=iid))]
        li.addContextMenuItems(ctx)
        xbmcplugin.addDirectoryItem(HANDLE, url(action="play", id=iid), li, False)


def listing(items, st, page, again, resume=False):
    if not items:
        notify(L(30209))
    chunk, page, pages = C.paginate(items, page, PAGE)
    add_items(chunk, st, resume)
    if page < pages:
        folder("%s (%d/%d)" % (L(30016), page + 1, pages), page=page + 1, **again)
    end()


# ------------------------------------------------------------------ home e sezioni
def installed(addon_id):
    return xbmc.getCondVisibility("System.HasAddon(%s)" % addon_id)


def newest(items):
    """Piu' recenti per primi; con 'Italiano e inglese' i contenuti in italiano vengono prima."""
    return C.newest(items, it_first=str(ADDON.getSetting("lang_mode") or "2") == "2")


def home():
    items = cat().items()
    if not items and not dove().items():
        xbmcgui.Dialog().ok("DoDi VOD", L(30201))
    elif cat().stale:
        notify(L(30216))
    cn = {}
    for i in visible():
        cn[i.get("sec")] = cn.get(i.get("sec"), 0) + 1
    kids = len(C.in_sec(items, "kids"))
    folder(L(30008), action="free")
    for sec, sid in SECTIONS:
        n = kids if sec == "kids" else cn.get(sec, 0)
        folder("%s  (%d)" % (L(sid), n) if n else L(sid), action="sec", sec=sec)
    folder(L(30009), action="search")
    folder(L(30014), action="new")
    folder(L(30010), action="cont")
    folder(L(30011), action="favs")
    folder(L(30242), playable=True, action="yt_guide")
    folder(L(30248), playable=True, action="diagnosi")
    folder(L(30012), playable=True, action="refresh")
    folder(L(30013), playable=True, action="settings")
    end()


def show_sec(sec):
    items = visible(sec)
    cn = C.counts(items)
    lg = lang()
    xbmcplugin.setPluginCategory(HANDLE, L(dict(SECTIONS)[sec]))
    if not items:
        notify(L(30209))
    else:
        folder(L(30014), action="new", sec=sec)
        folder(L(30015), playable=True, action="random", sec=sec)
    known = G.order(sec)
    for g in known + sorted(k for k in cn if k not in known):
        if cn.get(g):
            folder("%s  (%d)" % (G.label(sec, g, lg), cn[g]), action="gen", sec=sec, g=g)
    end()


def show_gen(sec, g, page):
    xbmcplugin.setPluginCategory(HANDLE, G.label(sec, g, lang()))
    listing(newest(C.in_cat(visible(sec), g)), store(), page, {"action": "gen", "sec": sec, "g": g})


def show_new(sec, page):
    items = visible(sec) if sec else visible()
    listing(newest(items), store(), page, {"action": "new", "sec": sec} if sec else {"action": "new"})


def show_cont():
    st = store()
    items = [cat().get(i) for i in st.continue_ids() if cat().get(i)]
    listing(items, st, 1, {"action": "cont"}, resume=True)


def show_favs():
    st = store()
    listing([cat().get(i) for i in st.favs() if cat().get(i)], st, 1, {"action": "favs"})


def do_search(q, page):
    if not q:
        q = xbmcgui.Dialog().input(L(30210))
        if not q:
            end()
            return
    listing(C.search(visible(), q), store(), page, {"action": "results", "q": q})


# ------------------------------------------------------------------ Dove vederlo gratis
def dove_menu():
    d = dove()
    xbmcplugin.setPluginCategory(HANDLE, L(30008))
    if not d.items():
        xbmcgui.Dialog().ok("DoDi VOD", L(30220))
        end()
        return
    att = d.load().get("attr", L(30227))
    folder(L(30221), plot=att, action="dove_prov")
    folder("%s  (%d)" % (L(30222), len(d.by_kind("m"))), plot=att, action="dove_list", k="m")
    folder("%s  (%d)" % (L(30223), len(d.by_kind("t"))), plot=att, action="dove_list", k="t")
    folder(L(30009), plot=att, action="dove_search")
    folder(L(30231), plot=att, action="dove_gen")
    end()


def dove_prov():
    for p in dove().providers():
        folder("%s  (%d)" % (p["name"], p["n"]), action="dove_list", pv=p["id"])
    end()


def dove_gen():
    for g, n in dove().genres():
        folder("%s  (%d)" % (g, n), action="dove_list", g=g)
    end()


def dove_list(q, page):
    d = dove()
    items = d.items()
    if q.get("k"):
        items = d.by_kind(q["k"])
    if q.get("pv"):
        items = d.by_provider(int(q["pv"]))
    if q.get("g"):
        items = d.by_genre(q["g"])
    if q.get("q"):
        items = d.search(q["q"])
    if not items:
        notify(L(30209))
    chunk, page, pages = C.paginate(items, page, PAGE)
    for it in chunk:
        names = ", ".join(d.names(it.get("pv", [])))
        label = "%s (%d)" % (it["t"], it["y"]) if it.get("y") else it["t"]
        li = xbmcgui.ListItem(label)
        tag = li.getVideoInfoTag()
        tag.setTitle(it["t"])
        tag.setMediaType("movie" if it.get("k") == "m" else "tvshow")
        tag.setPlot("%s\n\n%s" % (it.get("o", ""), L(30226) % names))
        if it.get("y"):
            tag.setYear(int(it["y"]))
        if it.get("g"):
            tag.setGenres(it["g"])
        if it.get("v"):
            tag.setRating(float(it["v"]))
        art = (DV.POSTER + it["p"]) if it.get("p") else ICON
        li.setArt({"thumb": art, "poster": art, "icon": art, "fanart": art})
        li.setProperty("IsPlayable", "true")
        xbmcplugin.addDirectoryItem(HANDLE, url(action="dove_info", id=it["id"]), li, False)
    if page < pages:
        nq = {k: v for k, v in q.items() if k not in ("action", "page")}
        folder("%s (%d/%d)" % (L(30016), page + 1, pages), action="dove_list", page=page + 1, **nq)
    end()


def dove_search():
    q = xbmcgui.Dialog().input(L(30210))
    if not q:
        end()
        return
    dove_list({"q": q}, 1)


def dove_info(iid):
    d = dove()
    it = d.get(iid)
    xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    if not it:
        return
    names = ", ".join(d.names(it.get("pv", [])))
    text = "%s\n\n%s\n\n%s\n\n%s" % (it["t"], it.get("o", ""), L(30226) % names, d.load().get("attr", L(30227)))
    opts = [(L(30225), "info"), (L(30245), "open")]
    found = C.find_playable(visible(), it["t"], it.get("y") or 0)
    if found:
        opts.insert(0, (L(30247), "play"))
    if installed("plugin.video.youtube"):
        opts.append((L(30224), "yt"))
    pick = xbmcgui.Dialog().select(it["t"], [o[0] for o in opts])
    what = opts[pick][1] if pick >= 0 else ""
    if what == "play":
        xbmc.executebuiltin("PlayMedia(%s)" % url(action="play", id=found[0]["id"]))
    elif what == "info":
        xbmcgui.Dialog().textviewer(it["t"], text)
    elif what == "open":
        link = DV.watch_url(it)
        if xbmc.getCondVisibility("System.Platform.Android"):
            xbmc.executebuiltin('StartAndroidActivity("","android.intent.action.VIEW","","%s")' % link)
        else:
            try:
                import webbrowser
                opened = webbrowser.open(link)
            except Exception:
                opened = False
            if not opened:
                xbmcgui.Dialog().textviewer(it["t"], "%s\n\n%s" % (L(30246), link))
    elif what == "yt":
        xbmc.executebuiltin("ActivateWindow(Videos,plugin://plugin.video.youtube/kodion/search/query/?q=%s,return)" % urllib.parse.quote(it["t"]))


# ------------------------------------------------------------------ azioni
def toggle_fav(iid):
    on = store().toggle_fav(iid)
    notify(L(30213) if on else L(30214))
    xbmc.executebuiltin("Container.Refresh")


def mark_watched(iid):
    store().mark_done(iid, (cat().get(iid) or {}).get("t", ""))
    xbmc.executebuiltin("Container.Refresh")


def refresh():
    n = len(cat().load(force=True).get("items", []))
    dove().load(force=True)
    notify(L(30211) % n if not cat().stale else L(30216))
    xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())


def pick_random(sec=None):
    it = C.pick_random(visible(sec) if sec else visible(), store().watched())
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
    ok = xbmcgui.Dialog().yesno("DoDi VOD", L(30203) % mm(pos), nolabel=L(30205), yeslabel=L(30204))
    return pos if ok else 0


# ------------------------------------------------------------------ RaiPlay e Pluto TV (gratis)
def fcache():
    return F.Cache(os.path.join(PROFILE, "free"))


def safe(fn, *a):
    """Esegue una cartella; se il servizio non risponde avvisa invece di mostrare un errore."""
    try:
        fn(*a)
    except Exception as e:
        log("free %s: %s" % (getattr(fn, "__name__", "?"), e))
        notify(L(30258))
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def free_menu():
    xbmcplugin.setPluginCategory(HANDLE, L(30008))
    folder(L(30250), plot=L(30257), action="rai")
    folder(L(30251), plot=L(30257), action="pluto")
    folder(L(30252), action="dove")
    end()


def rai_menu():
    folder(L(30253), action="rai_live")
    folder(L(30254), action="rai_blocks")
    end()


def rai_list(items):
    if not items:
        notify(L(30259))
    for n in items:
        if n["kind"] == "folder":
            folder(n["title"], plot=n["plot"], art=n["thumb"], action="rai_node", p=n["path"])
        else:
            folder(n["title"], plot=n["plot"], art=n["thumb"], playable=True, action="rai_play",
                   cu=n["cu"] or "", p=n["path"], t=n["title"])
    end()


def rai_blocks():
    for b in F.rai_index_blocks(fcache()):
        if not b["live"]:
            folder("%s  (%d)" % (b["name"], len(b["items"])), action="rai_block", i=b["i"])
    end()


def rai_block(i):
    for b in F.rai_index_blocks(fcache()):
        if str(b["i"]) == str(i):
            return rai_list(b["items"])
    rai_list([])


def rai_node(path):
    rai_list(F.rai_children(path, fcache()))


def pluto_menu():
    folder(L(30255), action="pluto_live")
    folder(L(30256), action="pluto_vod")
    end()


def pluto_live(cat_name):
    chs = F.pluto_channels(fcache())
    if not cat_name:
        names = {}
        for c in chs:
            names[c["cat"]] = names.get(c["cat"], 0) + 1
        folder("%s  (%d)" % (L(30262), len(chs)), action="pluto_live", c="*")
        for n in sorted(names):
            folder("%s  (%d)" % (n, names[n]), action="pluto_live", c=n)
        return end()
    for c in chs:
        if cat_name == "*" or c["cat"] == cat_name:
            label = ("%s  %s" % (int(c["num"]), c["name"])) if c["num"] else c["name"]
            folder(label, plot=c["plot"], art=c["thumb"], playable=True, action="pluto_play", k="channel", id=c["id"], t=c["name"])
    end()


def pluto_vod():
    for i, c in enumerate(F.pluto_categories(fcache())):
        folder("%s  (%d)" % (c["name"], len(c["items"])), action="pluto_cat", i=i)
    end()


def pluto_cat(i):
    cats = F.pluto_categories(fcache())
    for it in cats[int(i)]["items"] if int(i) < len(cats) else []:
        if it["type"] == "series":
            folder(it["name"], plot=it["plot"], art=it["thumb"], action="pluto_series", id=it["id"])
        else:
            folder(it["name"], plot=it["plot"], art=it["thumb"], playable=True, action="pluto_play",
                   k="episode", id=it["play"], t=it["name"])
    end()


def pluto_series(sid, season=None):
    seasons = F.pluto_seasons(sid, fcache())
    if season is None and len(seasons) > 1:
        for s in seasons:
            folder(L(30261) % s["n"], action="pluto_series", id=sid, s=s["n"])
        return end()
    for s in seasons:
        if season is not None and str(s["n"]) != str(season):
            continue
        for e in s["episodes"]:
            folder("S%dE%d  %s" % (s["n"], e["num"], e["name"]), plot=e["plot"], art=e["thumb"], playable=True,
                   action="pluto_play", k="episode", id=e["id"], t=e["name"])
    end()


def free_resolve(info, title):
    li = xbmcgui.ListItem(title, path=info["url"])
    li.getVideoInfoTag().setTitle(title)
    use_ia = (ADDON.getSetting("free_ia") != "false" and info["manifest"] != "mp4"
              and xbmc.getCondVisibility("System.HasAddon(inputstream.adaptive)"))
    if use_ia:
        hdr = "User-Agent=" + urllib.parse.quote(F.UA, safe="")
        li.setProperty("inputstream", "inputstream.adaptive")
        li.setProperty("inputstream.adaptive.manifest_type", info["manifest"])
        li.setProperty("inputstream.adaptive.stream_headers", hdr)
        li.setProperty("inputstream.adaptive.manifest_headers", hdr)
        li.setMimeType("application/dash+xml" if info["manifest"] == "mpd" else "application/vnd.apple.mpegurl")
        li.setContentLookup(False)
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def free_play(resolver, title):
    try:
        info = resolver()
    except Exception as e:
        log("free play: %s" % e)
        notify(L(30212))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    log("free play: %s %s" % (info.get("manifest"), F.nq(info.get("url", ""))))
    free_resolve(info, title)


def yt_pkg():
    return P.client_package(ADDON.getSetting("yt_mode"), ADDON.getSetting("yt_client"), ADDON.getSetting("yt_pkg"))


def yt_guide():
    xbmcgui.Dialog().textviewer("%s - YouTube" % "DoDi VOD", L(30243))


def diagnosi():
    dlg = xbmcgui.DialogProgress()
    dlg.create("DoDi VOD", L(30249))
    lines = []
    try:
        lines = DG.run(lambda t: dlg.update(50, t))
    except Exception as e:
        lines = ["Errore: %s" % e]
    finally:
        dlg.close()
    text = "\n".join(lines)
    try:
        d = xbmcvfs.translatePath("special://profile/addon_data/%s/" % ADDON.getAddonInfo("id"))
        if not os.path.isdir(d):
            os.makedirs(d)
        with open(os.path.join(d, "diagnosi.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        log("diagnosi: %s" % e)
    xbmcgui.Dialog().textviewer("DoDi VOD - " + L(30248), text)


def yt_app(iid):
    xbmc.executebuiltin(P.android_intent(iid, yt_pkg()))


def yt_addon(iid):
    if not xbmc.getCondVisibility("System.HasAddon(plugin.video.youtube)"):
        notify(L(30202))
        return
    xbmc.executebuiltin("PlayMedia(%s)" % P.youtube_url(iid))


def play_stream(iid):
    """Contenuti dei servizi di streaming (pluto:, samsung:, rai:, vvvvid:, mediast:, rakuten:)."""
    it = cat().get(iid) or {"id": iid, "t": ""}
    try:
        info = ST.resolve(iid)
    except Exception as e:
        log("streaming: %s" % e)
        notify(L(30212))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    resume = ask_resume(iid)
    xbmcgui.Window(10000).setProperty(WINPROP, json.dumps({"id": iid, "t": it.get("t", ""), "ts": time.time(), "resume": resume}))
    li = xbmcgui.ListItem(it.get("t", ""), path=info["url"])
    if it.get("th"):
        li.setArt({"thumb": it["th"], "icon": it["th"]})
    li.getVideoInfoTag().setTitle(it.get("t", ""))
    if info.get("manifest") == "mp4":
        xbmcplugin.setResolvedUrl(HANDLE, True, li)
        return
    li.setProperty("inputstream", "inputstream.adaptive")
    li.setProperty("inputstream.adaptive.manifest_type", info["manifest"])
    if info.get("headers"):
        li.setProperty("inputstream.adaptive.stream_headers", info["headers"])
        li.setProperty("inputstream.adaptive.manifest_headers", info["headers"])
    if info.get("drm"):
        try:
            import inputstreamhelper
            ish = inputstreamhelper.Helper(info["manifest"], drm="com.widevine.alpha")
            if not ish.check_inputstream():
                raise RuntimeError("Widevine non disponibile")
            li.setProperty("inputstream.adaptive.license_type", "com.widevine.alpha")
            li.setProperty("inputstream.adaptive.license_key", info["drm"])
        except Exception as e:
            log("streaming drm: %s" % e)
            notify(L(30212))
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def play(iid):
    it = cat().get(iid) or {"id": iid, "t": ""}
    subs = []

    def fail():
        notify(L(30212))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())

    if iid.startswith("yt:"):
        if P.use_official_app(ADDON.getSetting("yt_mode"), xbmc.getCondVisibility("System.Platform.Android")):
            notify(L(30244))
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            xbmc.executebuiltin(P.android_intent(iid, yt_pkg()))
            return
        if not installed("plugin.video.youtube"):
            if xbmcgui.Dialog().yesno("DoDi VOD", L(30202)):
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
    elif ST.service_of(iid) in ST.SERVICES:
        return play_stream(iid)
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
    if needs_pin(a, q) and not ask_pin():
        if a in PLAYABLE_ACTIONS:
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        else:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    if a == "sec":
        show_sec(q.get("sec", "film"))
    elif a == "gen":
        show_gen(q.get("sec", "film"), q.get("g", "altro"), page)
    elif a == "new":
        show_new(q.get("sec"), page)
    elif a == "cont":
        show_cont()
    elif a == "favs":
        show_favs()
    elif a == "search":
        do_search("", 1)
    elif a == "results":
        do_search(q.get("q", ""), page)
    elif a == "random":
        pick_random(q.get("sec"))
    elif a == "yt_guide":
        yt_guide()
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    elif a == "diagnosi":
        diagnosi()
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    elif a == "yt_app":
        yt_app(q.get("id", ""))
    elif a == "yt_addon":
        yt_addon(q.get("id", ""))
    elif a == "play":
        play(q.get("id", ""))
    elif a == "fav":
        toggle_fav(q.get("id", ""))
    elif a == "watched":
        mark_watched(q.get("id", ""))
    elif a == "refresh":
        refresh()
    elif a == "free":
        free_menu()
    elif a == "rai":
        rai_menu()
    elif a == "rai_live":
        safe(lambda: rai_list(F.rai_live(fcache())))
    elif a == "rai_blocks":
        safe(rai_blocks)
    elif a == "rai_block":
        safe(rai_block, q.get("i", "0"))
    elif a == "rai_node":
        safe(rai_node, q.get("p", ""))
    elif a == "rai_play":
        free_play(lambda: F.rai_stream(q.get("cu", ""), q.get("p", "")), q.get("t", ""))
    elif a == "pluto":
        pluto_menu()
    elif a == "pluto_live":
        safe(pluto_live, q.get("c", ""))
    elif a == "pluto_vod":
        safe(pluto_vod)
    elif a == "pluto_cat":
        safe(pluto_cat, q.get("i", "0"))
    elif a == "pluto_series":
        safe(pluto_series, q.get("id", ""), q.get("s"))
    elif a == "pluto_play":
        free_play(lambda: F.pluto_stream(q.get("k", "episode"), q.get("id", "")), q.get("t", ""))
    elif a == "dove":
        dove_menu()
    elif a == "dove_prov":
        dove_prov()
    elif a == "dove_gen":
        dove_gen()
    elif a == "dove_search":
        dove_search()
    elif a == "dove_list":
        dove_list(q, page)
    elif a == "dove_info":
        dove_info(q.get("id", ""))
    elif a == "missing":
        notify(L(30219) % q.get("n", ""))
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    elif a == "settings":
        ADDON.openSettings()
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
    else:
        home()
