#!/usr/bin/env python3
"""Uso: python build.py UTENTE_GITHUB [NOME_REPOSITORY]   - (c) Adry Doditech"""
import hashlib, json, re, shutil, sys, zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

if len(sys.argv) < 2:
    sys.exit(__doc__)
user = sys.argv[1]
repo = sys.argv[2] if len(sys.argv) > 2 else 'kodi'
raw = 'https://raw.githubusercontent.com/%s/%s/main' % (user, repo)
top = Path(__file__).resolve().parent
zips = top / 'zips'
shutil.rmtree(zips, ignore_errors=True)
for old in top.glob('repository.adrydoditech-*.zip'):
    old.unlink()
(top / 'src/plugin.video.dodistream/resources/remote.json').write_text(
    json.dumps({'url': raw + '/src/plugin.video.dodistream/resources/channels.json'}), encoding='utf-8')
entries = []
for src in sorted((top / 'src').iterdir()):
    xml = (src / 'addon.xml').read_text(encoding='utf-8').replace('@RAW@', raw)
    meta = ET.fromstring(xml.encode('utf-8'))
    aid, ver = meta.get('id'), meta.get('version')
    out = zips / aid
    out.mkdir(parents=True)
    name = '%s-%s.zip' % (aid, ver)
    with zipfile.ZipFile(out / name, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob('*')):
            if f.is_file() and '__pycache__' not in f.parts:
                arc = aid + '/' + f.relative_to(src).as_posix()
                if f.name == 'addon.xml':
                    z.writestr(arc, xml)
                else:
                    z.write(f, arc)
    for art in ('icon.png', 'fanart.jpg'):
        if (src / art).exists():
            shutil.copy(src / art, out / art)
    entries.append(re.sub(r'<\?xml.*?\?>\s*', '', xml))
    if aid.startswith('repository.'):
        shutil.copy(out / name, top / name)
        (top / 'index.html').write_text('<a href="%s">%s</a>\n' % (name, name), encoding='utf-8')
data = ('<?xml version="1.0" encoding="UTF-8"?>\n<addons>\n%s</addons>\n' % ''.join(entries)).encode('utf-8')
(zips / 'addons.xml').write_bytes(data)
(zips / 'addons.xml.md5').write_text(hashlib.md5(data).hexdigest())
(top / '.nojekyll').touch()
print('Fatto. Sorgente per Kodi: https://%s.github.io/%s/' % (user, repo))
