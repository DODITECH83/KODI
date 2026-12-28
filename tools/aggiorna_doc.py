#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DoDi Documentari - prepara doc/catalogo.json.

Fonti LEGALI e dichiarate in doc/sources.json:
  - canali YouTube ufficiali (elenco video con yt-dlp, altrimenti feed RSS)
  - Internet Archive (ricerche su materiale libero: licenze Creative Commons, dominio pubblico)
Non copia nessun video: il catalogo contiene solo titolo, descrizione breve, miniatura e il
riferimento per riprodurre il video dalla sua sede originale.

Uso:  python3 tools/aggiorna_doc.py
"""
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = os.path.join(ROOT, "doc", "sources.json")
OUT = os.path.join(ROOT, "doc", "catalogo.json")
IDS = os.path.join(ROOT, "doc", "canali_id.json")

UA = "Mozilla/5.0 (compatible; DoDiDocumentari/1.0; +https://github.com/DODITECH83/KODI)"
MAX_ITEMS = 12000
DESC_MAX = 320
DETAIL_BUDGET = 80          # dettagli (descrizione, tag) richiesti per ogni esecuzione
RUN_SECONDS = 55 * 60       # tempo massimo totale

CATEGORIE = ["natura", "storia", "scienza", "spazio", "viaggi", "societa", "crimine", "arte", "salute", "cibo", "sport", "altro"]

# la prima regola che corrisponde vince; il testo e' senza accenti e minuscolo
REGOLE = [
    ("spazio", r"\b(space|universe|universo|cosmo|cosmos|galax\w*|planet\w*|pianet\w*|nasa|mars|marte|moon|lunare|astronaut\w*|astronom\w*|telescop\w*|black holes?|buc[hi]\w* ner\w*|solar system|sistema solare|big bang|apollo|rocket\w*|razz\w*|satellit\w*)\b"),
    ("natura", r"\b(animal\w*|wildlife|nature|natura\w*|ocean\w*|marin\w*|forest\w*|foresta|jungle|giungla|savann\w*|bird\w*|uccell\w*|whales?|balen\w*|shark\w*|squal\w*|lions?|leon\w*|elephant\w*|elefant\w*|dinosaur\w*|insect\w*|fauna|flora|glacier\w*|ghiacciai\w*|volcan\w*|vulcan\w*|reef|corallin\w*|bears?|orsi?|wolf|wolves|lupi?|climate|clima\w*|biodiversit\w*|rainforest|desert\w*|deserto)\b"),
    ("crimine", r"\b(crime\w*|criminal\w*|murder\w*|killers?|omicid\w*|delitt\w*|mafia|camorra|ndrangheta|cold case|serial|detective|investigat\w*|cartels?|terror\w*|spy|spies|spion\w*|scandal\w*|truffa\w*|fraud\w*|mister\w*|mystery|mysteries|unsolved|irrisolt\w*|prison\w*|carcer\w*|gang\w*)\b"),
    ("cibo", r"\b(food|cibo|cucina|cook\w*|chefs?|recipes?|ricett\w*|wine|vino|pizza|pasta|restaurant\w*|ristorant\w*|agricultur\w*|farm\w*|coltivaz\w*|olio|cheese|formagg\w*)\b"),
    ("sport", r"\b(sports?|football|calcio|olympic\w*|olimpi\w*|tennis|formula 1|racing|ciclism\w*|cycling|marathon|maratona|mountaineer\w*|alpinis\w*|climber\w*|surf\w*|boxing|boxe|basket\w*|rugby|golf)\b"),
    ("salute", r"\b(health\w*|salute|medic\w*|brain|cervell\w*|mente|psycholog\w*|psicolog\w*|cancer|cancro|diseases?|malatt\w*|virus|pandemi\w*|vaccin\w*|sleep|sonno|nutrition|nutrizion\w*|mental\w*|ospedal\w*|hospital\w*)\b"),
    ("scienza", r"\b(scien\w*|technolog\w*|tecnolog\w*|physic\w*|fisica|chemi\w*|chimica|quantum|quantic\w*|artificial intelligence|intelligenza artificiale|ai|robot\w*|energy|energia|invent\w*|engineer\w*|ingegner\w*|math\w*|matematic\w*|genetic\w*|evolution|evoluzione|computer|internet|digital\w*|research\w*|ricerc\w*|lithium|litio|nuclear\w*|nucleare|batter\w*)\b"),
    ("arte", r"\b(art|arte|artist\w*|painter\w*|pittur\w*|museum|museo|music\w*|musica|musicist\w*|band|concert\w*|cinema|director|regista|architect\w*|architettur\w*|design|fashion|moda|theat\w*|teatro|literat\w*|letteratur\w*|poet\w*|opera|photograph\w*|fotograf\w*|renaissance|rinascimento|michelangelo|leonardo|caravaggio|orchestra|jazz|rock)\b"),
    ("storia", r"\b(histor\w*|stori\w*|war|wars|guerra|guerre|ancient|antic\w*|roman\w*|empire|impero|medieval\w*|medioev\w*|nazi\w*|fascis\w*|mussolini|hitler|world war|cold war|king|kings|queen|pharaoh\w*|faraon\w*|egypt\w*|egitto|archeolog\w*|archaeolog\w*|civilization\w*|civilta|dynast\w*|dinasti\w*|revolution\w*|rivoluzion\w*|resistenza|partigian\w*|holocaust|shoah|ww[12]|vikings?|templar\w*|gladiator\w*|colosse\w*|pompei|castle\w*|castell\w*|battle\w*|battagli\w*|1[789]\d\d|19\d\d)\b"),
    ("viaggi", r"\b(travel\w*|viagg\w*|journey|cultur\w*|tradition\w*|tradizion\w*|island\w*|isol\w*|tribes?|tribu|village\w*|villagg\w*|trek\w*|expedition\w*|spedizion\w*|road trip|africa\w*|asia\w*|india\w*|china|cina|japan|giappone|amazon\w*|city|citta|country|paese|tour)\b"),
    ("societa", r"\b(societ\w*|politic\w*|econom\w*|migrant\w*|migrazion\w*|poverty|poverta|work\w*|lavor\w*|school\w*|scuol\w*|educat\w*|famil\w*|women|donne|youth|giovan\w*|religio\w*|human rights|diritti|democra\w*|election\w*|elezion\w*|inequal\w*|disuguagl\w*|refugee\w*|rifugiat\w*|journalis\w*|giornalis\w*|media|social|poor|rich|money|soldi|debt\w*|debit\w*|housing|casa|immigra\w*)\b"),
]
RX = [(c, re.compile(r, re.I)) for c, r in REGOLE]
SKIP_TITLE = re.compile(r"(#shorts?\b|\b(trailer|teaser|promo|sneak peek|behind the scenes|anteprima|highlights?|estratto|extract|livestream|live stream|compilation)\b)", re.I)
IT_WORDS = {"il", "la", "le", "lo", "gli", "di", "del", "della", "dei", "delle", "che", "per", "con", "una", "un", "nel", "nella", "sono", "storia", "come",
            "dalla", "alla", "tra", "fra", "anni", "dello", "degli", "dell", "completo", "italiano", "italia", "puntata", "episodio", "stagione",
            "inchiesta", "mistero", "misteri", "guerra", "vita", "mondo", "uomo", "dei", "sul", "sulla", "nei", "alle", "dal", "più", "è"}
IT_STRONG = {"documentario", "documentari", "docuserie", "docu"}
# titoli tipici delle ricaricazioni di film e serie coperti da diritti: nelle ricerche vengono scartati
SKIP_SEARCH = re.compile(r"(film completo|full movie|serie tv|streaming|gratis|\bita\b.*\bhd\b|cartoni|reaction|reazione|karaoke|official video|videoclip|gameplay|tutorial|diretta|\blive\b|podcast)", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def first(v):
    if isinstance(v, (list, tuple)):
        return first(v[0]) if v else ""
    return v if v is not None else ""


def classify(title, extra="", default="altro", rules=None):
    rules = rules or RX
    t = norm(title)
    for cat, rx in rules:
        if rx.search(t):
            return cat
    e = norm(extra)
    if e:
        for cat, rx in rules:
            if rx.search(e):
                return cat
    return default


def guess_lang(title, default):
    if default and default != "auto":
        return default
    words = set(re.findall(r"[a-zàèéìòù']+", (title or "").lower()))
    return "it" if len(words & IT_WORDS) >= 2 or words & IT_STRONG else "en"


def short(s, n=DESC_MAX):
    s = strip_html(s)
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


# ---------------------------------------------------------------- rete
def http_get(url, headers=None, timeout=40):
    h = {"User-Agent": UA, "Accept-Language": "it,en;q=0.8"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ytdlp_list(url, maxn):
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True,
            "playlistend": maxn, "ignoreerrors": True, "socket_timeout": 30}
    with yt_dlp.YoutubeDL(opts) as y:
        return y.extract_info(url, download=False)


def ytdlp_detail(vid):
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 30, "ignoreerrors": False}
    with yt_dlp.YoutubeDL(opts) as y:
        return y.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)


class Net:
    """Raccoglie le chiamate esterne, cosi' i test le sostituiscono."""
    get = staticmethod(http_get)
    ytlist = staticmethod(ytdlp_list)
    ytdetail = staticmethod(ytdlp_detail)


# ---------------------------------------------------------------- YouTube
def _flatten(info):
    out = []
    for e in (info or {}).get("entries") or []:
        if not e:
            continue
        if e.get("entries"):
            out.extend(_flatten(e))
        else:
            out.append(e)
    return out


def yt_url(src):
    if src.get("playlist_id"):
        return "https://www.youtube.com/playlist?list=" + src["playlist_id"]
    if src.get("channel_id"):
        return "https://www.youtube.com/channel/%s/videos" % src["channel_id"]
    h = (src.get("handle") or "").strip()
    if h and not h.startswith("@"):
        h = "@" + h
    return "https://www.youtube.com/%s/videos" % h


def resolve_channel_id(handle, cache, net):
    h = handle if handle.startswith("@") else "@" + handle
    if cache.get(h):
        return cache[h]
    try:
        page = net.get("https://www.youtube.com/" + h, {"Cookie": "CONSENT=YES+cb; SOCS=CAI"}).decode("utf-8", "replace")
    except Exception:
        return ""
    for rx in (r'"channelId":"(UC[\w-]{22})"', r'"externalId":"(UC[\w-]{22})"', r"channel_id=(UC[\w-]{22})", r"/channel/(UC[\w-]{22})"):
        m = re.search(rx, page)
        if m:
            cache[h] = m.group(1)
            return m.group(1)
    return ""


def search_urls(q, maxn):
    # il filtro sp=EgIYAg e' "oltre 20 minuti"; se YouTube non lo accetta si ripiega sulla ricerca semplice
    return ["https://www.youtube.com/results?search_query=%s&sp=EgIYAg%%253D%%253D" % urllib.parse.quote_plus(q),
            "ytsearch%d:%s" % (maxn, q)]


def find_channel(src, cache, net):
    """Trova un canale YouTube dal nome, tenendo solo quelli il cui titolo corrisponde a 'expect'."""
    key = "find:" + src["find"].lower()
    if isinstance(cache.get(key), dict):
        return cache[key]
    url = "https://www.youtube.com/results?search_query=%s&sp=EgIQAg%%253D%%253D" % urllib.parse.quote_plus(src["find"])
    best = None
    for e in _flatten(net.ytlist(url, 15)):
        m = re.search(r"/channel/(UC[\w-]{22})", str(e.get("url") or "")) or re.fullmatch(r"(UC[\w-]{22})", str(e.get("id") or e.get("channel_id") or ""))
        title = e.get("channel") or e.get("title") or e.get("uploader") or ""
        if not m or not title:
            continue
        if src.get("expect") and not re.search(src["expect"], title, re.I):
            continue
        subs = e.get("channel_follower_count") or 0
        if best is None or subs > best[0]:
            best = (subs, m.group(1), title)
    if not best:
        return None
    cache[key] = {"id": best[1], "title": best[2], "subs": best[0]}
    return cache[key]


def yt_from_ytdlp(src, net):
    maxn = int(src.get("scan", 200))
    info, last = None, None
    for u in (search_urls(src["search"], maxn) if src.get("search") else [yt_url(src)]):
        try:
            info = net.ytlist(u, maxn)
        except Exception as e:
            last, info = e, None
        if _flatten(info):
            break
    if info is None and last:
        raise last
    out = []
    for e in _flatten(info):
        vid = e.get("id") or ""
        if not re.fullmatch(r"[\w-]{11}", vid):
            continue
        out.append({"vid": vid, "title": e.get("title") or "", "dur": e.get("duration"), "views": e.get("view_count") or 0,
                    "desc": e.get("description") or "", "p": None,
                    "chan": e.get("channel") or e.get("uploader") or ""})
    chan = (info or {}).get("channel") or (info or {}).get("uploader") or ""
    return out, chan


def yt_from_rss(src, cache, net):
    cid = src.get("channel_id") or ""
    if not cid and src.get("handle"):
        cid = resolve_channel_id(src["handle"], cache, net)
    if src.get("playlist_id"):
        url = "https://www.youtube.com/feeds/videos.xml?playlist_id=" + src["playlist_id"]
    elif cid:
        url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + cid
    else:
        raise RuntimeError("canale non trovato (controlla l'handle)")
    root = ET.fromstring(net.get(url))
    ns = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
    out = []
    for e in root.findall("a:entry", ns):
        vid = (e.findtext("y:videoId", "", ns) or "").strip()
        if not vid:
            continue
        pub = e.findtext("a:published", "", ns)
        try:
            p = int(datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp())
        except ValueError:
            p = None
        views = 0
        st = e.find("m:group/m:community/m:statistics", ns)
        if st is not None:
            views = int(st.get("views") or 0)
        out.append({"vid": vid, "title": e.findtext("a:title", "", ns) or "", "dur": None, "views": views,
                    "desc": e.findtext("m:group/m:description", "", ns) or "", "p": p})
    chan = root.findtext("a:title", "", ns) or ""
    return out, chan


def keep_yt(v, src, via_ytdlp):
    t = v["title"]
    if not t or SKIP_TITLE.search(t):
        return False
    skip = re.compile(src["skip_search"], re.I) if src.get("skip_search") else SKIP_SEARCH
    if src.get("search") and (skip.search(t) or v["dur"] is None):
        return False
    if src.get("match") and not re.search(src["match"], t, re.I):
        return False
    if src.get("exclude") and re.search(src["exclude"], t, re.I):
        return False
    minmin = float(src.get("min_min", 20))
    if v["dur"] is not None:
        return v["dur"] >= minmin * 60
    # senza durata (feed RSS) ci si affida a 'match', altrimenti si tiene solo se la fonte lo consente
    return bool(src.get("match")) or bool(src.get("accept_unknown_duration"))


# ---------------------------------------------------------------- Internet Archive
def archive_search(src, net):
    fl = ["identifier", "title", "description", "year", "language", "downloads", "publicdate", "licenseurl", "runtime"]
    params = [("q", src["query"]), ("sort[]", "downloads desc"), ("rows", str(int(src.get("max", 100)))), ("page", "1"), ("output", "json")]
    params += [("fl[]", f) for f in fl]
    data = json.loads(net.get("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)))
    return (data.get("response") or {}).get("docs") or []


def ia_lang(v, default):
    s = norm(str(first(v)))
    if s in ("it", "ita", "italian", "italiano"):
        return "it"
    if s in ("en", "eng", "english", "inglese"):
        return "en"
    return default


def ia_runtime_seconds(v):
    s = str(first(v))
    if re.fullmatch(r"\d+", s):
        return int(s) * 60 if int(s) < 600 else int(s)
    m = re.fullmatch(r"(?:(\d+):)?(\d+):(\d+)", s)
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else None


# ---------------------------------------------------------------- costruzione
def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data, compact=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        if compact:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def build(sources, prev_items, cache, net, now=None, deadline=None, cats=None, rules=None, details=True, rules_first=False):
    cats = cats or CATEGORIE
    now = int(now or time.time())
    deadline = deadline or (time.time() + RUN_SECONDS)
    prev = {i["id"]: i for i in prev_items if isinstance(i, dict) and i.get("id")}
    items, report = {}, []

    # ---- YouTube
    search_rep = {"name": "Ricerche tematiche YouTube", "kind": "YouTube", "found": 0, "kept": 0, "via": "yt-dlp", "note": "", "_q": 0, "_bad": 0}
    for src in sources.get("youtube", []):
        src = dict(src)
        name = src.get("name") or src.get("find") or src.get("handle") or src.get("playlist_id") or src.get("search") or "?"
        if src.get("search"):
            rep = search_rep
            if not search_rep.get("_added"):
                report.append(search_rep)
                search_rep["_added"] = True
            search_rep["_q"] += 1
        else:
            rep = {"name": name, "kind": "YouTube", "found": 0, "kept": 0, "via": "-", "note": ""}
            report.append(rep)
        if time.time() > deadline:
            rep["note"] = "tempo esaurito"
            continue
        if src.get("find") and not (src.get("channel_id") or src.get("handle") or src.get("playlist_id") or src.get("search")):
            try:
                ch = find_channel(src, cache, net)
            except Exception as e:
                ch = None
                rep["note"] = "ricerca canale: %s" % str(e).splitlines()[0][:80]
            if not ch:
                rep["via"] = "FALLITO"
                rep["note"] = rep["note"] or "canale non trovato su YouTube"
                continue
            src["channel_id"] = ch["id"]
            rep["note"] = "canale: %s" % ch["title"]
            src.setdefault("name", ch["title"])
        vids, chan, via = [], "", None
        try:
            vids, chan = yt_from_ytdlp(src, net)
            via = "yt-dlp" if vids else None
            if not vids:
                rep["note"] = "yt-dlp: nessun video"
        except Exception as e:  # yt-dlp assente, bloccato, canale inesistente...
            rep["note"] = "yt-dlp: %s" % str(e).splitlines()[0][:90]
        if not vids:
            try:
                vids, chan = yt_from_rss(src, cache, net)
                via = "rss"
            except Exception as e:
                rep["note"] = (rep["note"] + " | " if rep["note"] else "") + "rss: %s" % str(e).splitlines()[0][:90]
        if src.get("search"):
            rep["found"] += len(vids)
            search_rep["_bad"] += 0 if vids else 1
        else:
            rep["via"], rep["found"] = via or "FALLITO", len(vids)
        label = src.get("name") or chan or name
        n = 0
        for idx, v in enumerate(vids):
            if n >= int(src.get("max", 80)):
                break
            if not keep_yt(v, src, via == "yt-dlp"):
                continue
            iid = "yt:" + v["vid"]
            if src.get("search") and iid in items:
                continue                      # gia' trovato da un canale o da un'altra ricerca
            old = prev.get(iid, {})
            p = old.get("p") or v["p"] or now
            it = {"id": iid, "t": re.sub(r"\s+", " ", v["title"]).strip(), "d": old.get("d") or short(v["desc"]),
                  "th": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % v["vid"], "l": guess_lang(v["title"], src.get("lang", "auto")),
                  "p": p, "s": (v.get("chan") or "YouTube") if src.get("search") else label, "k": "yt", "v": v["views"] or old.get("v", 0), "x": old.get("x", 0)}
            if v["dur"]:
                it["r"] = int(v["dur"])
            elif old.get("r"):
                it["r"] = old["r"]
            it["c"] = old.get("c") if (old.get("x") and old.get("c")) else None
            it["_default"] = src.get("category", "auto")
            items[iid] = it
            n += 1
        rep["kept"] += n
        # RSS vede solo gli ultimi video: conserva quelli gia' noti della stessa fonte
        if via == "rss":
            for iid, old in prev.items():
                if old.get("s") == label and iid not in items and old.get("k") == "yt":
                    old = dict(old)
                    old["_default"] = src.get("category", "auto")
                    items[iid] = old

    # ---- Internet Archive
    for src in sources.get("archive", []):
        name = src.get("name") or "Internet Archive"
        rep = {"name": name, "kind": "Archive", "found": 0, "kept": 0, "via": "api", "note": ""}
        report.append(rep)
        if time.time() > deadline:
            rep["note"] = "tempo esaurito"
            continue
        try:
            docs = archive_search(src, net)
        except Exception as e:
            rep["via"], rep["note"] = "FALLITO", str(e).splitlines()[0][:100]
            continue
        rep["found"] = len(docs)
        mind = int(src.get("min_downloads", 30))
        for d in docs:
            ident, title = str(first(d.get("identifier"))), re.sub(r"\s+", " ", strip_html(str(first(d.get("title"))))).strip()
            if not ident or not title or SKIP_TITLE.search(title) or int(first(d.get("downloads")) or 0) < mind:
                continue
            iid = "ia:" + ident
            if iid in items:
                continue
            old = prev.get(iid, {})
            try:
                p = int(datetime.fromisoformat(str(first(d.get("publicdate"))).replace("Z", "+00:00")).timestamp())
            except ValueError:
                p = now
            try:
                year = int(str(first(d.get("year")))[:4])
            except ValueError:
                year = 0
            it = {"id": iid, "t": title, "d": short(str(first(d.get("description")))), "th": "https://archive.org/services/img/" + ident,
                  "l": ia_lang(d.get("language"), src.get("lang", "en")), "p": old.get("p") or p, "s": name, "k": "ia",
                  "v": int(first(d.get("downloads")) or 0), "x": 1, "_default": src.get("category", "auto")}
            if year:
                it["y"] = year
                it["_extra"] = "%d %s" % (year, it["d"])
            r = ia_runtime_seconds(d.get("runtime"))
            if r:
                it["r"] = r
            items[iid] = it
            rep["kept"] += 1

    # ---- dettagli (descrizione, tag) per i video YouTube non ancora arricchiti, con un tetto
    todo = [i for i in items.values() if i["k"] == "yt" and not i.get("x")] if details else []
    todo.sort(key=lambda i: i["p"], reverse=True)
    budget, done, failed = DETAIL_BUDGET, 0, 0
    for it in todo:
        if budget <= 0 or time.time() > deadline:
            break
        if failed >= 6 and done == 0:      # YouTube blocca i dettagli: inutile insistere
            break
        budget -= 1
        try:
            info = net.ytdetail(it["id"][3:]) or {}
        except Exception:
            failed += 1
            continue
        done += 1
        it["x"] = 1
        desc = info.get("description") or ""
        if desc and not it.get("d"):
            it["d"] = short(desc)
        it["_extra"] = " ".join(list(info.get("tags") or [])[:25] + list(info.get("categories") or []) + [desc[:600]])
        if info.get("duration") and not it.get("r"):
            it["r"] = int(info["duration"])
        up = str(info.get("upload_date") or "")
        if re.fullmatch(r"\d{8}", up):
            it["y"] = int(up[:4])
    search_rep["note"] = "%d ricerche, %d senza risultati" % (search_rep["_q"], search_rep["_bad"])
    if details:
        report.append({"name": "dettagli video", "kind": "YouTube", "found": len(todo), "kept": done, "via": "yt-dlp",
                       "note": "falliti %d" % failed if failed else ""})

    # ---- categoria, dedupe, ordine
    final, seen = [], set()
    for it in sorted(items.values(), key=lambda i: (i["p"], i.get("v", 0)), reverse=True):
        default = it.pop("_default", "auto")
        extra = it.pop("_extra", "")
        if not it.get("c") or not it.get("x"):
            if rules_first:      # prima le regole sul titolo; il genere della fonte vale solo come ripiego
                it["c"] = classify(it["t"], extra or it.get("d", ""), default if default in cats else "altro", rules)
            elif default in cats and default != "altro":
                it["c"] = default
            else:
                it["c"] = classify(it["t"], extra or it.get("d", ""), "altro", rules)
        key = (norm(re.sub(r"\|.*$", "", it["t"])).strip(), it["l"])
        key = (re.sub(r"[^a-z0-9]+", "", key[0]), key[1])
        if not key[0] or key in seen:
            continue
        seen.add(key)
        final.append(it)
        if len(final) >= MAX_ITEMS:
            break
    return final, report


def write_summary(report, total, cats):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    lines = ["## DoDi Documentari", "", "Documentari nel catalogo: **%d**" % total, "",
             "| Fonte | Tipo | Metodo | Trovati | Tenuti | Note |", "|---|---|---|---|---|---|"]
    for r in report:
        lines.append("| %s | %s | %s | %d | %d | %s |" % (r["name"], r["kind"], r["via"], r["found"], r["kept"], r["note"].replace("|", "/")))
    lines += ["", "Per categoria: " + ", ".join("%s %d" % (k, v) for k, v in sorted(cats.items(), key=lambda x: -x[1]))]
    text = "\n".join(lines) + "\n"
    print(text)
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)


def main():
    sources = load_json(SOURCES, None)
    if not sources:
        print("Manca doc/sources.json (o non e' valido)")
        return 1
    prev_cat = load_json(OUT, {})
    cache = load_json(IDS, {})
    cache0 = dict(cache)
    items, report = build(sources, prev_cat.get("items", []), cache, Net)
    cats = {}
    for i in items:
        cats[i["c"]] = cats.get(i["c"], 0) + 1
    write_summary(report, len(items), cats)
    if cache != cache0:
        save_json(IDS, cache)
    if not items:
        print("ATTENZIONE: nessun documentario trovato, tengo il catalogo precedente.")
        return 0
    save_json(OUT, {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "count": len(items), "items": items}, compact=True)
    print("Scritto %s (%d documentari)" % (OUT, len(items)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
