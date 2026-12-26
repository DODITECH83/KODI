# -*- coding: utf-8 -*-
"""Podcast: ricerca (iTunes Search API), classifica italiana e lettura dei feed RSS. Senza Kodi."""
import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = "DoDiRadio/1.0 (github.com/DODITECH83/KODI)"
ITUNES_NS = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
MAX_FEED_BYTES = 8 * 1024 * 1024
MAX_EPISODES = 80


def http_get(url, timeout=15, limit=MAX_FEED_BYTES):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(limit)


def http_json(url, timeout=15):
    return json.loads(http_get(url, timeout, 2 * 1024 * 1024).decode("utf-8", "ignore"))


def search(term, limit=25):
    q = urllib.parse.urlencode({"media": "podcast", "country": "IT", "limit": limit, "term": term})
    out = []
    for r in http_json("https://itunes.apple.com/search?" + q).get("results", []):
        if r.get("feedUrl"):
            out.append({"feed": r["feedUrl"], "name": r.get("collectionName", ""), "author": r.get("artistName", ""),
                        "art": r.get("artworkUrl600") or r.get("artworkUrl100", "")})
    return out


def top_italy(limit=50):
    d = http_json("https://rss.applemarketingtools.com/api/v2/it/podcasts/top/%d/podcasts.json" % limit)
    return [{"itunes_id": r.get("id"), "name": r.get("name", ""), "author": r.get("artistName", ""),
             "art": (r.get("artworkUrl100") or "").replace("100x100", "600x600")} for r in d.get("feed", {}).get("results", [])]


def feed_of_itunes(itunes_id):
    for r in http_json("https://itunes.apple.com/lookup?id=%s&country=IT" % itunes_id).get("results", []):
        if r.get("feedUrl"):
            return r["feedUrl"]
    return ""


def _dur(txt):
    if not txt:
        return 0
    txt = txt.strip()
    try:
        if ":" in txt:
            p = [int(float(x)) for x in txt.split(":")]
            s = 0
            for x in p:
                s = s * 60 + x
            return s
        return int(float(txt))
    except ValueError:
        return 0


def _plain(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def ep_key(feed, guid):
    return hashlib.md5(("%s|%s" % (feed, guid)).encode("utf-8")).hexdigest()[:20]


def parse_feed(raw, feed_url):
    """-> {"title","author","art","episodes":[{"key","title","url","dur","date","desc","art"}]}"""
    show = {"title": "", "author": "", "art": "", "episodes": []}
    root = ET.fromstring(raw)
    ch = root.find("channel")
    if ch is None:
        return show
    show["title"] = _plain((ch.findtext("title") or ""))
    show["author"] = _plain(ch.findtext(ITUNES_NS + "author") or "")
    img = ch.find(ITUNES_NS + "image")
    show["art"] = (img.get("href") if img is not None else "") or (ch.findtext("image/url") or "")
    for it in ch.findall("item")[:MAX_EPISODES]:
        enc = it.find("enclosure")
        if enc is None or not enc.get("url"):
            continue
        guid = (it.findtext("guid") or enc.get("url")).strip()
        im = it.find(ITUNES_NS + "image")
        show["episodes"].append({
            "key": ep_key(feed_url, guid), "title": _plain(it.findtext("title") or "?"), "url": enc.get("url").strip(),
            "dur": _dur(it.findtext(ITUNES_NS + "duration")), "date": (it.findtext("pubDate") or "")[:16],
            "desc": _plain(it.findtext("description") or it.findtext(ITUNES_NS + "summary") or "")[:600],
            "art": (im.get("href") if im is not None else "") or show["art"]})
    return show


class Feeds:
    def __init__(self, profile, ttl=1800):
        self.dir = os.path.join(profile, "feeds")
        self.ttl = ttl

    def load(self, feed_url):
        path = os.path.join(self.dir, hashlib.md5(feed_url.encode("utf-8")).hexdigest() + ".xml")
        fresh = os.path.exists(path) and time.time() - os.path.getmtime(path) < self.ttl
        raw = None
        if not fresh:
            try:
                raw = http_get(feed_url)
                os.makedirs(self.dir, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(raw)
            except Exception:
                raw = None
        if raw is None and os.path.exists(path):
            with open(path, "rb") as f:
                raw = f.read()
        if raw is None:
            raise IOError("feed non raggiungibile")
        return parse_feed(raw, feed_url)
