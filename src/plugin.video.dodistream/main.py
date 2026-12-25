# DodiStream per Kodi - (c) Adry Doditech - GPL-3.0-or-later
import json, os, sys
from urllib.parse import parse_qsl, urlencode
from urllib.request import urlopen
import xbmc, xbmcaddon, xbmcgui, xbmcplugin, xbmcvfs

ADDON = xbmcaddon.Addon()
BASE, HANDLE = sys.argv[0], int(sys.argv[1])
ROOT = ADDON.getAddonInfo('path')
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
RECENT = os.path.join(PROFILE, 'recenti.json')
CATS = [('Nazionali', 'Nazionali'), ('Notizie', 'Notizie'), ('Bambini', 'Bambini'),
        ('Musicali', 'Musica'), ('Sportivi', 'Sport')]


def read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def channels():
    """Elenco aggiornato da GitHub, con copia locale di riserva."""
    remote = read_json(os.path.join(ROOT, 'resources', 'remote.json'), {}).get('url')
    if remote and ADDON.getSetting('remote') != 'false':
        try:
            with urlopen(remote, timeout=6) as r:
                data = json.loads(r.read().decode('utf-8'))
            if data and all(c['url'].startswith('http') and c['name'] and 'cat' in c and 'n' in c for c in data):
                return data
        except Exception as e:
            xbmc.log('DodiStream: elenco remoto non disponibile: %s' % e, xbmc.LOGWARNING)
    return read_json(os.path.join(ROOT, 'resources', 'channels.json'), [])


def folder(label, **params):
    item = xbmcgui.ListItem(label)
    item.setArt({'icon': os.path.join(ROOT, 'icon.png'), 'fanart': os.path.join(ROOT, 'fanart.jpg')})
    xbmcplugin.addDirectoryItem(HANDLE, BASE + '?' + urlencode(params), item, True)


def show(chs):
    for c in chs:
        label = '%03d  %s' % (c['n'], c['name'])
        item = xbmcgui.ListItem(label)
        item.setArt({'icon': c.get('logo', ''), 'thumb': c.get('logo', ''),
                     'fanart': os.path.join(ROOT, 'fanart.jpg')})
        item.setInfo('video', {'title': label, 'genre': c['cat']})
        item.setProperty('IsPlayable', 'true')
        xbmcplugin.addDirectoryItem(HANDLE, BASE + '?' + urlencode({'play': c['name']}), item, False)


def play(name):
    c = next((c for c in channels() if c['name'] == name), None)
    if not c:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    url = c['url']
    ua = ''
    if 'mediapolis.rai.it' in url:
        ua = 'User-Agent=HbbTV%2F1.6.1'
    adaptive = (ADDON.getSetting('adaptive') == 'true'
                and xbmc.getCondVisibility('System.HasAddon(inputstream.adaptive)'))
    item = xbmcgui.ListItem(c['name'])
    if adaptive:
        item.setPath(url)
        item.setProperty('inputstream', 'inputstream.adaptive')
        item.setProperty('inputstream.adaptive.manifest_type', 'hls')
        if ua:
            item.setProperty('inputstream.adaptive.manifest_headers', ua)
            item.setProperty('inputstream.adaptive.stream_headers', ua)
    else:
        item.setPath(url + ('|' + ua if ua else ''))
    item.setMimeType('application/vnd.apple.mpegurl')
    item.setContentLookup(False)
    xbmcplugin.setResolvedUrl(HANDLE, True, item)
    os.makedirs(PROFILE, exist_ok=True)
    recent = [name] + [n for n in read_json(RECENT, []) if n != name]
    with open(RECENT, 'w', encoding='utf-8') as f:
        json.dump(recent[:10], f)


def main():
    p = dict(parse_qsl(sys.argv[2][1:]))
    if 'play' in p:
        return play(p['play'])
    if 'cat' in p:
        show([c for c in channels() if p['cat'] in ('*', c['cat'])])
    elif 'recent' in p:
        by_name = {c['name']: c for c in channels()}
        show([by_name[n] for n in read_json(RECENT, []) if n in by_name])
    elif 'search' in p:
        q = p.get('q') or xbmcgui.Dialog().input('Cerca canale')
        if not q:
            return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        show([c for c in channels() if q.lower() in c['name'].lower() or q == str(c['n'])])
    else:
        folder('Tutti i canali', cat='*')
        for key, label in CATS:
            folder(label, cat=key)
        folder('Recenti', recent=1)
        folder('Cerca (nome o numero)', search=1)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


main()
