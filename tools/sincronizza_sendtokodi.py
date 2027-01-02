#!/usr/bin/env python3
"""Copia in src/ l'ultima versione di SendToKodi dal repository dell'autore (firsttris).

SendToKodi e' un progetto di terzi (licenza MIT): il codice non viene modificato, si copia cosi' com'e'.
Lo script si ferma senza cambiare nulla se: la licenza non e' piu' MIT, lo zip non contiene l'add-on atteso,
l'addon.xml interno non corrisponde, o lo zip contiene percorsi pericolosi. Si lancia a mano: nessun
aggiornamento automatico di codice altrui.

Uso:  python3 tools/sincronizza_sendtokodi.py [cartella_src]
"""
import hashlib
import io
import os
import shutil
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

UP = "https://raw.githubusercontent.com/firsttris/repository.sendtokodi/master/"
ID = "plugin.video.sendtokodi"
MAX_ZIP = 20 * 1024 * 1024


def get(url, limit=MAX_ZIP):
    req = urllib.request.Request(url, headers={"User-Agent": "DoDi-sync/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise SystemExit("File troppo grande: %s" % url)
    return data


def listing_entry():
    root = ET.fromstring(get(UP + "addon.xml", 2_000_000))
    for a in root.iter("addon"):
        if a.get("id") == ID:
            return a
    raise SystemExit("Add-on %s non trovato nell'elenco dell'autore" % ID)


def license_of(addon):
    for m in addon.iter("license"):
        return (m.text or "").strip()
    return ""


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "src"
    dest = os.path.join(src, ID)
    entry = listing_entry()
    ver = entry.get("version")
    lic = license_of(entry)
    print("Autore: versione %s, licenza: %s" % (ver, lic or "?"))
    if "MIT" not in lic.upper():
        raise SystemExit("STOP: la licenza non e' piu' MIT (%r). Controlla a mano prima di ridistribuire." % lic)
    have = None
    try:
        have = ET.parse(os.path.join(dest, "addon.xml")).getroot().get("version")
    except Exception:
        pass
    print("Nel tuo repository: %s" % (have or "non presente"))
    if have == ver:
        print("Gia' aggiornato: niente da fare.")
        return
    data = get("%s%s/%s-%s.zip" % (UP, ID, ID, ver))
    sha = hashlib.sha256(data).hexdigest()
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    for n in names:
        if n.startswith("/") or ".." in n.split("/") or not n.startswith(ID + "/"):
            raise SystemExit("STOP: percorso inatteso nello zip: %r" % n)
    inner = ET.fromstring(z.read(ID + "/addon.xml"))
    if inner.get("id") != ID or inner.get("version") != ver:
        raise SystemExit("STOP: addon.xml interno diverso dall'elenco (%s %s)" % (inner.get("id"), inner.get("version")))
    if "MIT" not in license_of(inner).upper():
        raise SystemExit("STOP: licenza dell'add-on non MIT")
    tmp = tempfile.mkdtemp()
    z.extractall(tmp)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(os.path.join(tmp, ID), dest)
    print("Copiato %s %s (%d file). SHA-256 dello zip: %s" % (ID, ver, len(names), sha))
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write("SendToKodi %s -> %s\n\nSHA-256 dello zip: `%s`\n" % (have or "nuovo", ver, sha))


if __name__ == "__main__":
    main()
