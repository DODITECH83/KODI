# -*- coding: utf-8 -*-
import json
import os
import sys
import time
import urllib.parse
import urllib.request

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE = sys.argv[0] if sys.argv else "plugin://plugin.video.dodikaraoke/"
PATH = ADDON.getAddonInfo("path")
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ICON, FANART = os.path.join(PATH, "resources", "media", "dodikaraoke.png"), os.path.join(PATH, "resources", "media", "dodikaraoke-fanart.jpg")
BUNDLE = os.path.join(PATH, "resources", "data", "catalogo.json")
PAGE = 50
AUDIO = (".mp3", ".flac", ".ogg", ".m4a", ".wav", ".wma", ".aac", ".opus")
VIDEO = (".mp4", ".mkv", ".avi", ".mov", ".webm", ".mpg", ".mpeg", ".m4v", ".ts")
STK = "plugin.video.sendtokodi"


def L(i):
    return ADDON.getLocalizedString(i)


def url(**kw):
    return BASE + "?" + urllib.parse.urlencode(kw)


def notify(m):
    xbmcgui.Dialog().notification("DoDi Karaoke", m, ICON, 4000)


def has_stk():
    return xbmc.getCondVisibility("System.HasAddon(%s)" % STK)


def stk_url(u):
    return "plugin://%s/?url=%s" % (STK, urllib.parse.quote(u, safe=""))


def safe_url(u):
    u = (u or "").strip()
    return u if u.startswith(("https://", "http://")) else ""


# ---------- preferiti ----------
def fav_file():
    return os.path.join(PROFILE, "preferiti.json")


def fav_load():
    try:
        with open(fav_file(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def fav_save(lst):
    try:
        if not os.path.isdir(PROFILE):
            os.makedirs(PROFILE)
        with open(fav_file(), "w", encoding="utf-8") as f:
            json.dump(lst, f, ensure_ascii=False)
    except Exception as e:
        xbmc.log("[DoDiKaraoke] preferiti: %s" % e, xbmc.LOGINFO)


def fav_toggle(kind, name, target):
    done()
    lst = fav_load()
    same = [x for x in lst if x.get("t") == target]
    if same:
        lst = [x for x in lst if x.get("t") != target]
        notify(L(30040))
    else:
        lst.append({"k": kind, "n": name, "t": target})
        notify(L(30041))
    fav_save(lst)
    xbmc.executebuiltin("Container.Refresh")


def jload(name):
    try:
        with open(os.path.join(PROFILE, name), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def jsave(name, lst):
    try:
        if not os.path.isdir(PROFILE):
            os.makedirs(PROFILE)
        with open(os.path.join(PROFILE, name), "w", encoding="utf-8") as f:
            json.dump(lst, f, ensure_ascii=False)
    except Exception as e:
        xbmc.log("[DoDiKaraoke] %s: %s" % (name, e), xbmc.LOGINFO)


def remember(name, entry, key, limit):
    lst = [x for x in jload(name) if x.get(key) != entry.get(key)]
    lst.insert(0, entry)
    jsave(name, lst[:limit])


# ---------- catalogo online ----------
def load_cat():
    cache = os.path.join(PROFILE, "catalogo.json")
    hours = int(ADDON.getSetting("refresh_hours") or 12)
    try:
        fresh = os.path.isfile(cache) and time.time() - os.path.getmtime(cache) < hours * 3600
    except Exception:
        fresh = False
    if not fresh:
        try:
            req = urllib.request.Request(ADDON.getSetting("catalog_url"), headers={"User-Agent": "DoDiKaraoke/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read(20 * 1024 * 1024)
            json.loads(data.decode("utf-8"))
            if not os.path.isdir(PROFILE):
                os.makedirs(PROFILE)
            with open(cache, "wb") as f:
                f.write(data)
        except Exception as e:
            xbmc.log("[DoDiKaraoke] catalogo: %s" % e, xbmc.LOGINFO)
    for path in (cache, BUNDLE):
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and d.get("video"):
                return d
        except Exception:
            pass
    return {"canali": [], "video": []}


def mm(sec):
    sec = int(sec or 0)
    return "%d:%02d" % (sec // 60, sec % 60)


def video_item(v, names):
    label = v.get("t", "?")
    li = xbmcgui.ListItem(label)
    tag = li.getVideoInfoTag()
    tag.setTitle(label)
    tag.setPlot(names.get(v.get("c"), ""))
    if v.get("d"):
        tag.setDuration(int(v["d"]))
    thumb = "https://i.ytimg.com/vi/%s/hqdefault.jpg" % v["i"]
    li.setArt({"icon": thumb, "thumb": thumb, "fanart": FANART})
    li.setProperty("IsPlayable", "true")
    li.addContextMenuItems([(L(30042), "RunPlugin(%s)" % url(action="fav", k="yt", n=label, t=v["i"]))])
    xbmcplugin.addDirectoryItem(HANDLE, url(action="play", id=v["i"], n=label), li, False)


def ordered(vids):
    if str(ADDON.getSetting("sort_mode") or "0") == "1":
        return sorted(vids, key=lambda v: v.get("t", "").lower())
    return sorted(vids, key=lambda v: (v.get("o", 0), -(v.get("p") or 0)))


def paged(items, page, act, extra, names):
    page = max(0, page)
    chunk = items[page * PAGE:(page + 1) * PAGE]
    for v in chunk:
        video_item(v, names)
    if (page + 1) * PAGE < len(items):
        menu_item(L(30053) % (page + 2), url(action=act, p=page + 1, **extra))
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE)


def online_menu():
    cat = load_cat()
    if not cat.get("video"):
        xbmcgui.Dialog().ok("DoDi Karaoke", L(30054))
        xbmcplugin.endOfDirectory(HANDLE, False)
        return
    menu_item(L(30055), url(action="new"))
    if any(c.get("l") == "it" for c in cat.get("canali", [])):
        menu_item(L(30060), url(action="ita"))
    menu_item(L(30056), url(action="bychan"))
    menu_item(L(30061), url(action="az"))
    menu_item(L(30057), url(action="search"))
    menu_item(L(30062), url(action="random"))
    menu_item(L(30063), url(action="recent"))
    menu_item(L(30067) % len(cat["video"]), url(action="refresh"), False)
    xbmcplugin.endOfDirectory(HANDLE)


def names_of(cat):
    return {c["id"]: c.get("n", c["id"]) for c in cat.get("canali", [])}


def list_new(page):
    cat = load_cat()
    vids = sorted(cat["video"], key=lambda v: (v.get("o", 0), -(v.get("p") or 0)))
    paged(vids, page, "new", {}, names_of(cat))


def list_ita(page):
    cat = load_cat()
    it = {c["id"] for c in cat.get("canali", []) if c.get("l") == "it"}
    paged(ordered([v for v in cat["video"] if v.get("c") in it]), page, "ita", {}, names_of(cat))


def first_letter(t):
    for ch in (t or "").strip().upper():
        if ch.isalpha():
            return ch
        if ch.isdigit():
            return "#"
    return "#"


def list_az(letter, page):
    cat = load_cat()
    if not letter:
        have = sorted({first_letter(v.get("t")) for v in cat["video"]})
        for ch in have:
            n = sum(1 for v in cat["video"] if first_letter(v.get("t")) == ch)
            menu_item("%s (%d)" % (ch, n), url(action="az", l=ch))
        xbmcplugin.endOfDirectory(HANDLE)
        return
    vids = sorted([v for v in cat["video"] if first_letter(v.get("t")) == letter], key=lambda v: v.get("t", "").lower())
    paged(vids, page, "az", {"l": letter}, names_of(cat))


def list_bychan():
    cat = load_cat()
    for c in cat.get("canali", []):
        n = sum(1 for v in cat["video"] if v.get("c") == c["id"])
        menu_item("%s (%d)" % (c.get("n", c["id"]), n), url(action="chan", c=c["id"]))
    xbmcplugin.endOfDirectory(HANDLE)


def list_chan(cid, page):
    cat = load_cat()
    paged(ordered([v for v in cat["video"] if v.get("c") == cid]), page, "chan", {"c": cid}, names_of(cat))


def search_menu():
    menu_item(L(30064), url(action="searchnew"))
    for x in jload("ricerche.json"):
        menu_item(x.get("q", ""), url(action="search", q=x.get("q", "")))
    if jload("ricerche.json"):
        menu_item(L(30065), url(action="searchclear"), False)
    xbmcplugin.endOfDirectory(HANDLE)


def search(q, page):
    cat = load_cat()
    names = names_of(cat)
    words = [w for w in q.lower().split() if w]
    vids = [v for v in cat["video"] if all(w in (v.get("t", "") + " " + names.get(v.get("c"), "")).lower() for w in words)]
    if not vids and page == 0:
        notify(L(30058))
    paged(ordered(vids), page, "search", {"q": q}, names)


def search_new():
    q = (xbmcgui.Dialog().input(L(30057)) or "").strip()
    if not q:
        xbmcplugin.endOfDirectory(HANDLE, False)
        return
    remember("ricerche.json", {"q": q}, "q", 10)
    search(q, 0)


def list_random():
    import random
    cat = load_cat()
    vids = list(cat["video"])
    random.shuffle(vids)
    for v in vids[:30]:
        video_item(v, names_of(cat))
    menu_item(L(30062) + " >>", url(action="random"))
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE)


def list_recent():
    cat = load_cat()
    names = names_of(cat)
    byid = {v["i"]: v for v in cat["video"]}
    lst = jload("recenti.json")
    if not lst:
        notify(L(30066))
    for x in lst:
        v = byid.get(x.get("i")) or {"i": x.get("i", ""), "t": x.get("t", "?")}
        video_item(v, names)
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE)


# ---------- come aprire un video ----------
def watch_url(vid):
    return "https://www.youtube.com/watch?v=" + vid


def has_yt_addon():
    return xbmc.getCondVisibility("System.HasAddon(plugin.video.youtube)")


def play_video(vid, name):
    """Prima l'elenco, poi la scelta di come aprire (se nelle impostazioni non e' fissata)."""
    done()
    if not (len(vid) == 11 and all(c.isalnum() or c in "-_" for c in vid)):
        return
    remember("recenti.json", {"i": vid, "t": name or vid}, "i", 50)
    mode = ADDON.getSetting("play_mode") or "0"
    opts = []
    if has_stk():
        opts.append(("stk", L(30051)))
    if has_yt_addon():
        opts.append(("yta", L(30059)))
    if xbmc.getCondVisibility("System.Platform.Android"):
        opts.append(("app", L(30052)))
    if not has_stk():
        opts.append(("help", L(30015)))
    chosen = None
    fixed = {"1": "stk", "2": "yta", "3": "app"}.get(mode)
    if fixed and any(k == fixed for k, _ in opts):
        chosen = fixed
    else:
        i = xbmcgui.Dialog().select(name or "DoDi Karaoke", [o[1] for o in opts])
        if i < 0:
            return
        chosen = opts[i][0]
    if chosen == "stk":
        xbmc.executebuiltin("PlayMedia(%s)" % stk_url(watch_url(vid)))
    elif chosen == "yta":
        xbmc.executebuiltin("PlayMedia(plugin://plugin.video.youtube/play/?video_id=%s)" % vid)
    elif chosen == "app":
        notify(L(30043))
        xbmc.executebuiltin('StartAndroidActivity("","android.intent.action.VIEW","","%s")' % watch_url(vid))
    else:
        stkhelp()


def stkhelp():
    if xbmcgui.Dialog().yesno("DoDi Karaoke", L(30045)):
        xbmc.executebuiltin("InstallAddon(%s)" % STK)


def add(li, target, folder=False, ctx=None):
    li.setArt({"icon": ICON, "thumb": ICON, "fanart": FANART})
    if ctx:
        li.addContextMenuItems(ctx)
    xbmcplugin.addDirectoryItem(HANDLE, target, li, folder)


def menu_item(label, target, folder=True):
    li = xbmcgui.ListItem(label)
    if not folder:
        li.setProperty("IsPlayable", "true")
    add(li, target, folder)


def done():
    """Le voci-azione sono 'riproducibili' per Kodi: vanno chiuse cosi', altrimenti non rispondono."""
    if HANDLE >= 0:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())


def home():
    menu_item(L(30010), url(action="online"))
    menu_item(L(30011), url(action="local", path=""))
    menu_item(L(30012), url(action="favs"))
    menu_item(L(30013), url(action="guide"), False)
    menu_item(L(30014), url(action="settings"), False)
    xbmcplugin.endOfDirectory(HANDLE)


def list_channels():
    chs = channels()
    stk = has_stk()
    for n, u, d in chs:
        li = xbmcgui.ListItem(n)
        li.getVideoInfoTag().setPlot(d or u)
        ctx = [(L(30042), "RunPlugin(%s)" % url(action="fav", k="chan", n=n, t=u))]
        li.setProperty("IsPlayable", "true")
        add(li, url(action="open", u=u), False, ctx)
    xbmcplugin.endOfDirectory(HANDLE)


def open_channel(u):
    """Scelta: dentro Kodi (SendToKodi) oppure app/browser YouTube."""
    u = safe_url(u)
    if not u:
        return done()
    opts, acts = [], []
    if has_stk():
        opts.append(L(30051))
        acts.append("stk")
    opts.append(L(30052))
    acts.append("ext")
    if not has_stk():
        opts.append(L(30015))
        acts.append("help")
    done()
    i = xbmcgui.Dialog().select("DoDi Karaoke", opts)
    if i < 0:
        return
    if acts[i] == "stk":
        xbmc.executebuiltin("ActivateWindow(Videos,%s,return)" % stk_url(u))
    elif acts[i] == "ext":
        ext(u)
    else:
        stkhelp()


def ext(u):
    u = safe_url(u)
    if not u:
        return
    if xbmc.getCondVisibility("System.Platform.Android"):
        notify(L(30043))
        xbmc.executebuiltin('StartAndroidActivity("","android.intent.action.VIEW","","%s")' % u)
    else:
        xbmcgui.Dialog().textviewer("DoDi Karaoke", L(30044) + "\n\n" + u)


def stkhelp():
    if xbmcgui.Dialog().yesno("DoDi Karaoke", L(30045)):
        xbmc.executebuiltin("InstallAddon(%s)" % STK)


# ---------- file locali ----------
def base_dir():
    return (ADDON.getSetting("songs_dir") or "").strip()


def list_local(sub):
    root = base_dir()
    if not root:
        if xbmcgui.Dialog().yesno("DoDi Karaoke", L(30046)):
            ADDON.openSettings()
        xbmcplugin.endOfDirectory(HANDLE, False)
        return
    here = sub or root
    try:
        dirs, files = xbmcvfs.listdir(here)
    except Exception:
        dirs, files = [], []
    names = set(files)
    for d in sorted(dirs, key=lambda s: s.lower()):
        menu_item("[" + d + "]", url(action="local", path=here.rstrip("/\\") + "/" + d))
    for fn in sorted(files, key=lambda s: s.lower()):
        stem, ext_ = os.path.splitext(fn)
        e = ext_.lower()
        if e not in AUDIO and e not in VIDEO:
            continue
        tags = []
        if e in AUDIO and ((stem + ".cdg") in names or (stem + ".CDG") in names):
            tags.append("CDG")
        if (stem + ".lrc") in names or (stem + ".LRC") in names:
            tags.append(L(30047))
        label = stem + ("  (" + ", ".join(tags) + ")" if tags else "")
        full = here.rstrip("/\\") + "/" + fn
        li = xbmcgui.ListItem(label)
        li.setProperty("IsPlayable", "true")
        ctx = [(L(30042), "RunPlugin(%s)" % url(action="fav", k="song", n=stem, t=full))]
        add(li, full, False, ctx)
    xbmcplugin.setContent(HANDLE, "files")
    xbmcplugin.endOfDirectory(HANDLE)


def list_favs():
    lst = fav_load()
    if not lst:
        notify(L(30048))
    for x in lst:
        ctx = [(L(30049), "RunPlugin(%s)" % url(action="fav", k=x.get("k", ""), n=x.get("n", ""), t=x.get("t", "")))]
        li = xbmcgui.ListItem(x.get("n", "?"))
        li.setProperty("IsPlayable", "true")
        if x.get("k") == "yt":
            thumb = "https://i.ytimg.com/vi/%s/hqdefault.jpg" % x.get("t", "")
            li.setArt({"icon": thumb, "thumb": thumb, "fanart": FANART})
            li.addContextMenuItems(ctx)
            xbmcplugin.addDirectoryItem(HANDLE, url(action="play", id=x.get("t", ""), n=x.get("n", "")), li, False)
        else:
            add(li, x.get("t", ""), False, ctx)
    xbmcplugin.endOfDirectory(HANDLE)


def run():
    q = dict(urllib.parse.parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    a = q.get("action", "")
    pg = int(q.get("p", "0") or 0) if str(q.get("p", "0")).isdigit() else 0
    if a == "online":
        online_menu()
    elif a == "new":
        list_new(pg)
    elif a == "bychan":
        list_bychan()
    elif a == "chan":
        list_chan(q.get("c", ""), pg)
    elif a == "refresh":
        done()
        cache = os.path.join(PROFILE, "catalogo.json")
        backup = None
        try:
            with open(cache, "rb") as f:
                backup = f.read()
            os.remove(cache)
        except Exception:
            pass
        n = len(load_cat().get("video", []))
        if not os.path.isfile(cache) and backup:
            # download non riuscito: si tiene l'elenco che c'era
            try:
                with open(cache, "wb") as f:
                    f.write(backup)
            except Exception:
                pass
            notify(L(30069))
        else:
            notify(L(30068) % n)
        xbmc.executebuiltin("Container.Refresh")
    elif a == "ita":
        list_ita(pg)
    elif a == "az":
        list_az(q.get("l", ""), pg)
    elif a == "random":
        list_random()
    elif a == "recent":
        list_recent()
    elif a == "searchnew":
        search_new()
    elif a == "searchclear":
        done()
        jsave("ricerche.json", [])
        xbmc.executebuiltin("Container.Refresh")
    elif a == "search":
        if q.get("q"):
            search(q["q"], pg)
        else:
            search_menu()
    elif a == "play":
        play_video(q.get("id", ""), q.get("n", ""))
    elif a == "local":
        list_local(q.get("path", ""))
    elif a == "favs":
        list_favs()
    elif a == "fav":
        fav_toggle(q.get("k", ""), q.get("n", ""), q.get("t", ""))
    elif a == "guide":
        done()
        xbmcgui.Dialog().textviewer("DoDi Karaoke", L(30050))
    elif a == "settings":
        done()
        ADDON.openSettings()
    else:
        home()
