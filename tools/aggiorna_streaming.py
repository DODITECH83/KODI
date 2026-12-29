#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DoDi VOD - alimenta vod/catalogo.json con i contenuti dei servizi di streaming gratuiti:
Pluto TV (canali live + on demand), Samsung TV Plus (live), RaiPlay (film + episodi),
VVVVID (anime/serie/film). Mediaset e Rakuten sono dietro il flag VOD_MEDIASET=1 /
VOD_RAKUTEN=1 perche' vanno verificati (cambiamenti frequenti).

Richiede resources/lib/streaming.py del repo (lo stesso usato dall'add-on per riprodurre).
"""
import json
import os
import re
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
for _lib in (os.path.join(HERE, "..", "src", "plugin.video.dodivod", "resources", "lib"),
             os.path.join(HERE, "..", "plugin.video.dodivod", "resources", "lib"),
             os.path.join(HERE, "..", "resources", "lib")):
    if os.path.isfile(os.path.join(_lib, "streaming.py")):
        sys.path.insert(0, os.path.abspath(_lib))
        break
import streaming as ST  # noqa: E402

SLEEP = float(os.environ.get("VOD_SLEEP", "0.3"))
CAP_MOVIES = int(os.environ.get("VOD_CAP_MOVIES", "300"))
CAP_SERIES = int(os.environ.get("VOD_CAP_SERIES", "40"))
CAP_EPISODES = int(os.environ.get("VOD_CAP_EPISODES", "500"))
CAP_RAI_FILM = int(os.environ.get("VOD_CAP_RAI_FILM", "150"))
CAP_RAI_PROG = int(os.environ.get("VOD_CAP_RAI_PROG", "60"))
P_LIVE, P_VOD = 50, 60   # priorita' nel catalogo (Novita' ecc.)


def find_root(start):
    d = os.path.abspath(start)
    for _ in range(8):
        if os.path.exists(os.path.join(d, ".git")) or os.path.isdir(os.path.join(d, "vod")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return os.path.abspath(start)


ROOT = os.environ.get("GITHUB_WORKSPACE") or find_root(HERE)
CAT = os.path.join(ROOT, "vod", "catalogo.json")


def item(iid, t, sec, cat, s, d="", y=0, r=0, p=P_VOD, th="", l="it"):
    return {"id": iid, "t": t[:200], "d": (d or "")[:300], "s": s, "sec": sec, "c": cat,
            "l": l, "y": y, "p": p, "th": th or ""}


def kidsish(*text):
    return bool(re.search(r"kid|bambin|cartoon|junior|family|teen", " ".join(text), re.I))


# ----------------------------------------------------------------- PLUTO TV
def gen_pluto(out, report):
    n0 = len(out)
    try:
        chans = ST.get_json("https://api.pluto.tv/v2/channels?deviceType=web")
        for ch in chans:
            name = ch.get("name")
            if not name:
                continue
            sec = "kids" if kidsish(name, json.dumps(ch.get("genre") or "")) else "film"
            out["pluto:ch:" + str(ch["id"])] = item("pluto:ch:" + str(ch["id"]), name, sec,
                                                    "cartoni" if sec == "kids" else "altro",
                                                    "Pluto TV (live)", p=P_LIVE)
    except Exception as e:
        report.append(("Pluto TV", "canali", "errore: %s" % str(e)[:60]))
    time.sleep(SLEEP)
    try:
        d = ST.get_json("https://api.pluto.tv/v3/vod/categories?deviceType=web&includeItems=true")
        movies, series = 0, 0
        for catg in d.get("categories") or d.get("items") or []:
            for it in catg.get("items") or []:
                kind = str(it.get("type") or it.get("itemType") or "").lower()
                iid, name = it.get("id"), it.get("name")
                if not iid or not name:
                    continue
                if "movie" in kind and movies < CAP_MOVIES:
                    out["pluto:ep:" + str(iid)] = item("pluto:ep:" + str(iid), name, "film", "altro",
                                                       "Pluto TV", d=it.get("description") or "", p=P_VOD)
                    movies += 1
                elif ("series" in kind or "tv" in kind) and series < CAP_SERIES:
                    series += 1
                    _pluto_series(out, iid, name)
        report.append(("Pluto TV", "on demand", movies))
    except Exception as e:
        report.append(("Pluto TV", "on demand", "errore: %s" % str(e)[:60]))
    report.append(("Pluto TV", "canali", sum(1 for k in out if k.startswith("pluto:ch:")) ))


def _pluto_series(out, sid, name, eps=[0]):
    if eps[0] >= CAP_EPISODES:
        return
    try:
        d = ST.get_json("https://api.pluto.tv/v3/vod/series/%s/seasons?deviceType=web" % sid)
        seasons = d.get("seasons") or d.get("items") or []
        for s in seasons:
            s_id = s.get("id")
            if not s_id:
                continue
            time.sleep(SLEEP)
            dd = ST.get_json("https://api.pluto.tv/v3/vod/series/%s/seasons/%s/episodes?deviceType=web" % (sid, s_id))
            for ep in dd.get("episodes") or dd.get("items") or []:
                if eps[0] >= CAP_EPISODES:
                    return
                e_id, e_name = ep.get("id"), ep.get("name") or ep.get("title")
                if not e_id or not e_name:
                    continue
                dur = 0
                try:
                    dur = int(ep.get("duration") or 0)
                except (TypeError, ValueError):
                    pass
                out["pluto:ep:" + str(e_id)] = item("pluto:ep:" + str(e_id), "%s - %s" % (name, e_name),
                                                    "serie", "altro", "Pluto TV", r=dur, p=P_VOD)
                eps[0] += 1
    except Exception:
        pass


# ----------------------------------------------------------------- SAMSUNG
def gen_samsung(out, report):
    try:
        import uuid
        did = str(uuid.uuid4()).upper()
        d = ST.get_json("https://api.samsungtvplus.com/v2.4/channels?country_code=IT&device_id=%s" % did)
        n = 0
        for s in d.get("services") or []:
            name = s.get("title") or s.get("name")
            if not name:
                continue
            sec = "kids" if kidsish(name, json.dumps(s)) else "film"
            out["samsung:" + str(s["id"])] = item("samsung:" + str(s["id"]), name, sec,
                                                  "cartoni" if sec == "kids" else "altro",
                                                  "Samsung TV Plus (live)", p=P_LIVE)
            n += 1
        report.append(("Samsung TV Plus", "canali", n))
    except Exception as e:
        report.append(("Samsung TV Plus", "canali", "errore: %s" % str(e)[:60]))


# ----------------------------------------------------------------- RAI
def _rai_collect(obj, key_path="path_url", key_name="name", limit=[0]):
    """Raccoglie ricorsivamente coppie (nome, path_url) dai JSON RaiPlay."""
    res = []
    if isinstance(obj, dict):
        p, n = obj.get(key_path), obj.get(key_name)
        if p and n and isinstance(p, str):
            res.append((n, p))
        for v in obj.values():
            res += _rai_collect(v, key_path, key_name, limit)
    elif isinstance(obj, list):
        for v in obj:
            res += _rai_collect(v, key_path, key_name, limit)
    return res


def gen_rai(out, report):
    try:
        d = ST.get_json("https://www.raiplay.it/api/film.json")
        n = 0
        for name, path in _rai_collect(d):
            if n >= CAP_RAI_FILM:
                break
            iid = "rai:" + path
            out[iid] = item(iid, name, "film", "classici", "RaiPlay")
            n += 1
        report.append(("RaiPlay", "film", n))
    except Exception as e:
        report.append(("RaiPlay", "film", "errore: %s" % str(e)[:60]))
    time.sleep(SLEEP)
    try:
        d = ST.get_json("https://www.raiplay.it/api/programmi.json")
        n = 0
        for name, path in _rai_collect(d):
            if n >= CAP_RAI_PROG:
                break
            n += 1
            _rai_program(out, name, path)
        eps = sum(1 for k in out if k.startswith("rai:/video/"))
        report.append(("RaiPlay", "episodi", eps))
    except Exception as e:
        report.append(("RaiPlay", "programmi", "errore: %s" % str(e)[:60]))


def _rai_program(out, name, path):
    try:
        d = ST.get_json("https://www.raiplay.it" + path)
        for ep_name, ep_path in _rai_collect(d):
            if not ep_path.startswith("/video/"):
                continue
            iid = "rai:" + ep_path
            if iid in out:
                continue
            out[iid] = item(iid, "%s - %s" % (name, ep_name), "serie", "classiche", "RaiPlay")
    except Exception:
        pass
    time.sleep(SLEEP)


# ----------------------------------------------------------------- VVVVID
def gen_vvvvid(out, report):
    try:
        conn = ST._vvvvid_conn()
        chans = ST.get_json("https://www.vvvvid.it/vvvvid/0/channels?conn_id=%s" % conn)
        eps = [0]
        for ch in (chans.get("data") or []):
            cid, cname = ch.get("channel_id"), ch.get("name") or ""
            if cid is None:
                continue
            if re.search(r"anime", cname, re.I):
                sec, cat = "serie", "anime"
            elif re.search(r"film", cname, re.I):
                sec, cat = "film", "altro"
            elif kidsish(cname):
                sec, cat = "kids", "cartoni"
            else:
                sec, cat = "serie", "altro"
            time.sleep(SLEEP)
            _vvvvid_channel(out, conn, cid, cname, sec, cat, eps)
        report.append(("VVVVID", "episodi", eps[0]))
    except Exception as e:
        report.append(("VVVVID", "episodi", "errore: %s" % str(e)[:60]))


def _vvvvid_channel(out, conn, cid, cname, sec, cat, eps):
    try:
        d = ST.get_json("https://www.vvvvid.it/vvvvid/0/series?channel_id=%s&conn_id=%s" % (cid, conn))
        for s in (d.get("data") or [])[:CAP_SERIES]:
            sid, title = s.get("series_id"), s.get("title")
            if sid is None or not title:
                continue
            time.sleep(SLEEP)
            dd = ST.get_json("https://www.vvvvid.it/vvvvid/0/seasons?series_id=%s&conn_id=%s" % (sid, conn))
            for season in (dd.get("data") or []):
                if eps[0] >= CAP_EPISODES:
                    return
                se_id, s_num = season.get("season_id"), season.get("number") or "?"
                if se_id is None:
                    continue
                time.sleep(SLEEP)
                ddd = ST.get_json("https://www.vvvvid.it/vvvvid/0/episodes?season_id=%s&conn_id=%s" % (se_id, conn))
                for ep in (ddd.get("data") or []):
                    e_id = ep.get("episode_id") or ep.get("video_id")
                    e_name = ep.get("title") or ("Episodio %s" % ep.get("number", ""))
                    if e_id is None or not ep.get("embed_info"):
                        continue
                    iid = "vvvvid:%s:%s" % (se_id, e_id)
                    out[iid] = item(iid, "%s - %s" % (title, e_name), sec, cat, "VVVVID",
                                    th=s.get("thumbnail") or "", p=P_VOD)
                    eps[0] += 1
    except Exception:
        pass


# ----------------------------------------------------------------- MEDIASET / RAKUTEN (VERIFICA)
def gen_mediast(out, report):
    try:
        d = ST.get_json("%s/mediaset-prod-all-listings?byProgramType=Movie&range=1-%d"
                        % (ST.FEED, CAP_MOVIES))
        n = 0
        for e in d.get("entries") or []:
            guid, title = e.get("guid"), e.get("title")
            if not guid or not title:
                continue
            iid = "mediast:" + urllib.parse.quote(str(guid), safe="")
            out[iid] = item(iid, title, "film", "altro", "Mediaset (Infinity free)")
            n += 1
        report.append(("Mediaset", "film free", n))
    except Exception as e:
        report.append(("Mediaset", "film free", "errore: %s" % str(e)[:60]))


def gen_rakuten(out, report):
    try:
        d = ST.get_json("%s/v3/lists/free_movies?classification_id=5&device_identifier=web" % ST.GIZMO)
        n = 0
        for it in ST.find_key(d, "items") or []:
            cid, title = it.get("id"), it.get("title")
            if not cid or not title or n >= CAP_MOVIES:
                continue
            iid = "rakuten:" + str(cid)
            out[iid] = item(iid, title, "film", "altro", "Rakuten TV (free)")
            n += 1
        report.append(("Rakuten TV", "film free", n))
    except Exception as e:
        report.append(("Rakuten TV", "film free", "errore: %s" % str(e)[:60]))


# ----------------------------------------------------------------- merge e scrittura
def main():
    try:
        with open(CAT, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = [i for i in data.get("items", []) if ST.service_of(i.get("id", "")) not in ST.SERVICES]
    except (OSError, ValueError):
        items = []
    stream, report = {}, []
    gen_pluto(stream, report)
    gen_samsung(stream, report)
    gen_rai(stream, report)
    gen_vvvvid(stream, report)
    if os.environ.get("VOD_MEDIASET") == "1":
        gen_mediast(stream, report)
    if os.environ.get("VOD_RAKUTEN") == "1":
        gen_rakuten(stream, report)
    all_items = items + sorted(stream.values(), key=lambda i: (i["s"], i["t"]))
    out = {"generated": data.get("generated") if 'data' in dir() else None, "count": len(all_items), "items": all_items}
    from datetime import datetime, timezone
    out["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    os.makedirs(os.path.dirname(CAT), exist_ok=True)
    tmp = CAT + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    os.replace(tmp, CAT)
    print("Streaming: %d voci (totale catalogo: %d)" % (len(stream), len(all_items)))
    for r in report:
        print("| %s | %s | %s |" % r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
