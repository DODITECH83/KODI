# DodiStream per Kodi (Adry Doditech)

Richiede Kodi 19 o successivo.

1. Su GitHub crea un repository **pubblico** chiamato `kodi` (ramo `main`).
2. Sul PC, in questa cartella: `python build.py TUO_UTENTE`
3. Carica su GitHub **tutto** il contenuto della cartella (incluso `.nojekyll`).
4. Repository → Settings → Pages → Deploy from a branch → `main` / root.
5. In Kodi: attiva "Origini sconosciute", poi Gestore file → Aggiungi sorgente → `https://TUO_UTENTE.github.io/kodi/`
6. Add-on → Installa da file zip → `repository.adrydoditech-1.0.0.zip`
7. Installa da repository → Adry Doditech Repository → Add-on video → DodiStream.

## Aggiornamenti
- Canali: modifica `src/plugin.video.dodistream/resources/channels.json` su GitHub.
- Codice: aumenta `version` in `addon.xml`, riesegui `build.py` e ricarica.
