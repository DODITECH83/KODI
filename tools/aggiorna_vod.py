#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DoDi VOD - prepara vod/catalogo.json (Film, Serie, Kids, Concerti, Teatro, Imparare).

Solo fonti legali dichiarate in vod/sources.json: canali ufficiali YouTube e archivi con
materiale libero (Internet Archive). Non copia nessun video. Riusa il motore di aggiorna_doc.py.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aggiorna_doc as D  # noqa: E402

ROOT = D.ROOT
SOURCES = os.path.join(ROOT, "vod", "sources.json")
OUT = os.path.join(ROOT, "vod", "catalogo.json")
IDS = os.path.join(ROOT, "vod", "canali_id.json")

# generi per sezione: (chiave, regola sul titolo senza accenti). La prima che corrisponde vince.
GENERI = {
    "film": [("thriller", r"\b(thriller|horror|paura|giallo|noir|mystery|killer|ghosts?|fantasm\w*|zombie\w*|vampir\w*|murder\w*|omicid\w*|crime)\b"),
             ("fantascienza", r"\b(sci-?fi|fantascienza|alien\w*|space|robot\w*|futur\w*|fantasy|fantasia)\b"),
             ("azione", r"\b(action|azione|guerra|war|western|avventur\w*|adventure|kung ?fu|martial|battle\w*)\b"),
             ("commedia", r"\b(comic\w*|commedia|comedy|ridere|ridi|funny|farsa)\b"),
             ("romantico", r"\b(love|amore|romantic\w*|romance|innamor\w*|wedding|matrimonio)\b"),
             ("drammatico", r"\b(drama\w*|drammatic\w*|storia vera|true story|biograf\w*)\b"),
             ("classici", r"\b(silent|muto|classic\w*|classico|1[89][0-5]\d|19[0-5]\d)\b")],
    "serie": [("giallo", r"\b(giallo|crime|detective|poliz\w*|investigat\w*|commissario|mystery)\b"),
              ("commedia", r"\b(comic\w*|commedia|sitcom|comedy)\b"),
              ("anime", r"\b(anime|manga)\b"),
              ("drammatica", r"\b(drama\w*|fiction|famiglia|medico|ospedale|amore)\b")],
    "kids": [("canzoni", r"\b(canzon\w*|filastrocc\w*|zecchino|cantiamo|songs?|musica|karaoke)\b"),
             ("educativi", r"\b(impar\w*|educativ\w*|numeri|alfabeto|colori|scuola|lettere|giochiamo|abc)\b"),
             ("fiabe", r"\b(fiab\w*|favol\w*|racconto|buonanotte|cappuccetto)\b")],
    "concerti": [("opera", r"\b(opera|aida|traviata|tosca|rigoletto|puccini|verdi|boheme)\b"),
                 ("classica", r"\b(orchestr\w*|sinfoni\w*|symphon\w*|philharmon\w*|filarmonic\w*|beethoven|mozart|bach|chopin|classic\w*|quartet\w*|recital)\b"),
                 ("jazz", r"\b(jazz|blues|swing|montreux|bossa)\b"),
                 ("elettronica", r"\b(techno|house|edm|electro\w*|dj set|boiler room)\b"),
                 ("rock", r"\b(rock|metal|punk|grunge|hard ?rock)\b"),
                 ("italiana", r"\b(sanremo|primo maggio|cantautor\w*|vasco|ligabue|pausini|zucchero|battisti|de andre|baglioni|jovanotti|italian\w*|napoletan\w*)\b"),
                 ("pop", r"\b(pop|hits|tour|unplugged|acoustic)\b")],
    "teatro": [("opera", r"\b(opera|aida|traviata|tosca|rigoletto|puccini|verdi|boheme|lirica)\b"),
               ("balletto", r"\b(ballet\w*|balletto|danza|schiaccianoci|lago dei cigni)\b")],
    "imparare": [("lingue", r"\b(ingles\w*|english|francese|spagnolo|tedesco|lingua|grammatic\w*|language)\b"),
                 ("informatica", r"\b(informatic\w*|programm\w*|python|coding|computer|linux|excel|web)\b"),
                 ("matematica", r"\b(matematic\w*|algebra|geometri\w*|analisi|statistic\w*|math)\b"),
                 ("scienze", r"\b(fisic\w*|chimic\w*|biolog\w*|scienz\w*|astronom\w*|medicin\w*)\b"),
                 ("umanistiche", r"\b(storia|filosof\w*|letteratur\w*|dante|arte|diritto|econom\w*|psicolog\w*|latino|greco)\b")],
}
DEFAULT_GENERE = {"film": "altro", "serie": "altro", "kids": "cartoni", "concerti": "altro", "teatro": "teatro", "imparare": "altro"}


def profile(sec, srcs=None):
    rules = [(c, re.compile(r, re.I)) for c, r in GENERI[sec]]
    cats = [c for c, _ in GENERI[sec]] + [DEFAULT_GENERE[sec], "altro"]
    for k in ("youtube", "archive"):          # anche i generi dichiarati dalle fonti (es. 'prescolare', 'anime')
        for src in (srcs or {}).get(k, []):
            if src.get("category") and src["category"] != "auto" and src["category"] not in cats:
                cats.append(src["category"])
    return cats, rules


def run_section(sec, srcs, prev_items, cache, net, deadline):
    cats, rules = profile(sec, srcs)
    # il genere di default della sezione: se la regola non corrisponde si usa questo
    d = DEFAULT_GENERE[sec]
    items, report = D.build(srcs, prev_items, cache, net, deadline=deadline, cats=cats, rules=rules, details=False, rules_first=True)
    for it in items:
        it["sec"] = sec
        if it.get("c") == "altro":
            it["c"] = d
    for r in report:
        r["name"] = "[%s] %s" % (sec, r["name"])
    return items, report


def main():
    sources = D.load_json(SOURCES, None)
    if not sources or not sources.get("sections"):
        print("Manca vod/sources.json (o non e' valido)")
        return 1
    prev = D.load_json(OUT, {})
    cache = D.load_json(IDS, {})
    cache0 = json.loads(json.dumps(cache))
    deadline = time.time() + D.RUN_SECONDS
    allitems, report, seen = [], [], set()
    for sec, srcs in sources["sections"].items():
        if sec not in GENERI:
            print("sezione sconosciuta:", sec)
            continue
        its, rep = run_section(sec, srcs, [i for i in prev.get("items", []) if i.get("sec") == sec], cache, D.Net, deadline)
        report += rep
        for it in its:
            if it["id"] not in seen:
                seen.add(it["id"])
                allitems.append(it)
    cats = {}
    for i in allitems:
        k = "%s/%s" % (i["sec"], i["c"])
        cats[k] = cats.get(k, 0) + 1
    D.write_summary(report, len(allitems), cats)
    if cache != cache0:
        D.save_json(IDS, cache)
    if not allitems:
        print("ATTENZIONE: nessun contenuto trovato, tengo il catalogo precedente.")
        return 0
    D.save_json(OUT, {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "count": len(allitems), "items": allitems}, compact=True)
    print("Scritto %s (%d contenuti)" % (OUT, len(allitems)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
