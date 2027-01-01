# -*- coding: utf-8 -*-
"""Sezioni e generi di DoDi VOD: (chiave, italiano, inglese)."""

GENRES = {
    "film": [("commedia", "Commedia", "Comedy"), ("drammatico", "Drammatico", "Drama"), ("azione", "Azione e avventura", "Action and adventure"),
             ("thriller", "Thriller e horror", "Thriller and horror"), ("fantascienza", "Fantascienza e fantasy", "Sci-fi and fantasy"),
             ("romantico", "Romantico", "Romance"), ("classici", "Classici e cinema muto", "Classics and silent films"), ("altro", "Altri film", "Other films")],
    "serie": [("drammatica", "Drammatiche", "Drama"), ("commedia", "Commedie", "Comedy"), ("giallo", "Gialli e polizieschi", "Crime and mystery"),
              ("anime", "Anime", "Anime"), ("classiche", "Serie classiche", "Classic series"), ("altro", "Altre serie", "Other series")],
    "kids": [("cartoni", "Cartoni animati", "Cartoons"), ("prescolare", "Per i più piccoli", "For toddlers"), ("canzoni", "Canzoni e filastrocche", "Songs and rhymes"),
             ("fiabe", "Fiabe e racconti", "Tales and stories"), ("educativi", "Imparare giocando", "Learning by playing")],
    "concerti": [("rock", "Rock e metal", "Rock and metal"), ("pop", "Pop", "Pop"), ("italiana", "Musica italiana", "Italian music"), ("jazz", "Jazz e blues", "Jazz and blues"),
                 ("classica", "Classica", "Classical"), ("opera", "Opera lirica", "Opera"), ("elettronica", "Elettronica", "Electronic"), ("altro", "Altri concerti", "Other concerts")],
    "teatro": [("teatro", "Teatro", "Theatre"), ("opera", "Opera lirica", "Opera"), ("balletto", "Balletto e danza", "Ballet and dance"), ("altro", "Altro", "Other")],
    "imparare": [("scienze", "Scienze", "Sciences"), ("matematica", "Matematica", "Mathematics"), ("informatica", "Informatica", "Computing"),
                 ("lingue", "Lingue", "Languages"), ("umanistiche", "Storia, arte e filosofia", "History, art and philosophy"), ("altro", "Altre lezioni", "Other lessons")],
}


def label(sec, key, lang="it"):
    for k, it, en in GENRES.get(sec, []):
        if k == key:
            return en if lang == "en" else it
    return key.capitalize()


def order(sec):
    return [k for k, _, _ in GENRES.get(sec, [])]
