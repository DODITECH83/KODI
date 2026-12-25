# -*- coding: utf-8 -*-
"""Funzioni di DoDi Boost che NON dipendono da Kodi (cosi' si possono provare da sole)."""
import os
import shutil
import sqlite3
import time
import zipfile

# file/cartelle di impostazioni che finiscono nel backup (relativi alla cartella "userdata")
BACKUP_FILES = ["guisettings.xml", "sources.xml", "favourites.xml", "advancedsettings.xml", "mediasources.xml",
                "passwords.xml", "playercorefactory.xml", "RssFeeds.xml", "profiles.xml"]
BACKUP_DIRS = ["keymaps", "addon_data"]
# dentro addon_data si salvano solo le impostazioni, non le cache (che possono pesare molto)
BACKUP_ADDON_DATA_FILES = {"settings.xml", "favourites.xml", "sources.xml", "profiles.xml"}


def human(n):
    n = float(n)
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0


def dir_size(path):
    total = 0
    for root, _d, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def clean_dir(path, keep_suffix=(".log",), min_age_s=0):
    """Svuota una cartella. Restituisce (byte_liberati, file_eliminati). Non tocca i .log e non esce dalla cartella."""
    freed = removed = 0
    if not os.path.isdir(path):
        return 0, 0
    now = time.time()
    for root, dirs, files in os.walk(path, topdown=False):
        for f in files:
            if f.lower().endswith(tuple(keep_suffix)):
                continue
            fp = os.path.join(root, f)
            try:
                if os.path.islink(fp):
                    continue
                if min_age_s and now - os.path.getmtime(fp) < min_age_s:
                    continue
                sz = os.path.getsize(fp)
                os.remove(fp)
                freed += sz
                removed += 1
            except OSError:
                pass
        for d in dirs:
            dp = os.path.join(root, d)
            try:
                if not os.path.islink(dp):
                    os.rmdir(dp)  # solo se e' vuota
            except OSError:
                pass
    return freed, removed


def clear_textures_db(db_dir):
    """Svuota l'indice delle miniature (Textures*.db). Va fatto insieme alla cancellazione dei file."""
    n = 0
    if not os.path.isdir(db_dir):
        return 0
    for f in os.listdir(db_dir):
        if f.lower().startswith("textures") and f.lower().endswith(".db"):
            try:
                con = sqlite3.connect(os.path.join(db_dir, f), timeout=5)
                for t in ("texture", "sizes"):
                    try:
                        con.execute("DELETE FROM %s" % t)
                    except sqlite3.Error:
                        pass
                con.commit()
                con.close()
                n += 1
            except sqlite3.Error:
                pass
    return n


def make_backup(userdata, dest_dir, stamp=None):
    stamp = stamp or time.strftime("%Y-%m-%d_%H-%M")
    os.makedirs(dest_dir, exist_ok=True)
    out = os.path.join(dest_dir, "DMC-backup-%s.zip" % stamp)
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in BACKUP_FILES:
            p = os.path.join(userdata, f)
            if os.path.isfile(p):
                z.write(p, f)
                count += 1
        for d in BACKUP_DIRS:
            base = os.path.join(userdata, d)
            for root, _dirs, files in os.walk(base):
                for f in files:
                    if d == "addon_data" and f not in BACKUP_ADDON_DATA_FILES:
                        continue
                    p = os.path.join(root, f)
                    z.write(p, os.path.relpath(p, userdata).replace(os.sep, "/"))
                    count += 1
    return out, count


def restore_backup(zip_path, userdata):
    """Ripristina in userdata. Rifiuta i percorsi sospetti. Restituisce il numero di file."""
    n = 0
    root = os.path.realpath(userdata)
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            name = info.filename
            top = name.split("/")[0]
            if top not in BACKUP_FILES and top not in BACKUP_DIRS:
                continue
            target = os.path.realpath(os.path.join(userdata, name))
            if not target.startswith(root + os.sep):
                continue  # zip-slip
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            n += 1
    return n


# impostazioni della "modalita' leggera": (id Kodi, valore leggero)
LIGHT_SETTINGS = [
    ("services.zeroconf", False),
    ("services.upnprenderer", False),
    ("services.esenabled", False),
    ("lookandfeel.soundskin", ""),
    ("screensaver.mode", ""),
    ("musicplayer.visualisation", ""),
    ("lookandfeel.enablerssfeeds", False),
    ("videolibrary.updateonstartup", False),
    ("musiclibrary.updateonstartup", False),
    ("debug.showloginfo", False),
]
