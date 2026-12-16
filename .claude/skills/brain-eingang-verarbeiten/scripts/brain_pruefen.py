"""Prüfungen und Pflegefakten für Teamwissen und Begleitdateien."""

import json
import os
import posixpath
import re
from collections import defaultdict
from datetime import datetime, timedelta
from urllib.parse import unquote

from brain_grundlagen import (
    ANHANG_STATUS_TEXT, BILD_FORMATE, DOKUMENT_FORMATE, DOPPELT_MINDESTWOERTER, EINGANG_ORDNER,
    ERKENNTNISINTERESSEN, GETEILT_ORDNER, IMPORTE_ORDNER, INLINE_CODE, INSIGHTS_ORDNER, INSIGHT_STATUS,
    Linkziele, MARKDOWN_LINK, MINDEST_ORIGINALE, OUTPUTS_ORDNER, RUHEZEIT_SEKUNDEN, SCHEMA, SPERRE,
    TEAMWISSEN_BEREICHE, VORSCHLAG_STATUS, WIKILINK, WIKI_ORDNER, ablehnen, annehmen,
    anzahl_vorschlaege, auf_platte, datei_sha256, im_filter, ist_archivpfad, ist_frisch_geaendert,
    ist_geheime_datei, ist_seite, lies, links, links_mit_anker, nfc, ohne_code, versteckt, zone,
)
from brain_konfig import ist_geschuetzter_ordner, ist_geschuetzter_typ, wiki_als_vorschlag
from brain_seiten import (
    Bestand, dateien_in_bereichen, fehlende_pflichtmetadaten, feld, feld_roh, ist_externe_quelle,
    koerper, seitenstatus, seitenverzeichnis_abfragen, typ,
)
from brain_schreibregeln import (
    BEGLEITNOTIZ_ENDUNG, INSIGHT_EXTERNE_ABSCHNITTE, WEGWEISER, abschnitte_ohne,
    analysiere_seite, externe_belege_im_haupttext, unmarkierte_belege,
)
from brain_lauf import hinzugefuegte_zeilen, lauf_ablage, letzter_lauf_info, lies_vorher_stand
from brain_auswertung import ZITAT, normiert


def _merke_offenen_anhang(offen, frische_anhaenge, bestand, rel, ruhezeit_sekunden, eintrag):
    """Nimmt einen offenen Anhang auf oder stellt ihn zurück, wenn die Datei noch frisch geändert ist."""
    if ruhezeit_sekunden and ist_frisch_geaendert(bestand.dateien[rel], ruhezeit_sekunden):
        if frische_anhaenge is not None:
            frische_anhaenge.append(rel)
        return
    offen.append(eintrag)


def offene_dateianhaenge(bestand, ziele, ordner=None, von=None, bis=None,
                         ruhezeit_sekunden=RUHEZEIT_SEKUNDEN, frische_anhaenge=None):
    """Nicht verarbeitete Eingangsdateien unabhängig vom Markdown-Register ermitteln."""
    dateien = [
        rel for rel in bestand.dateien
        if rel.startswith(EINGANG_ORDNER) and not rel.lower().endswith(".md")
        and not versteckt(rel) and not ist_geheime_datei(rel)
        and im_filter(rel, ordner, von, bis)
    ]
    nach_stamm, nach_pfad = defaultdict(list), defaultdict(list)
    for rel in bestand.dateien:
        if rel.startswith(EINGANG_ORDNER) and not versteckt(rel):
            nach_pfad[rel.lower()].append(rel)
    for rel in dateien:
        if posixpath.splitext(rel)[1].lower() != ".vtt":
            nach_stamm[posixpath.splitext(rel)[0].lower()].append(rel)

    def vorhanden(rel):
        return nach_pfad.get(rel.lower(), [])

    def original(begleitnotiz):
        verweise = links_mit_anker(feld_roh(lies(bestand.dateien[begleitnotiz]), "original"))
        if len(verweise) != 1:
            return None
        ziel, kandidaten = ziele.aufloesen(verweise[0][0], begleitnotiz)
        return ziel if len(kandidaten) == 1 else None

    offen = []
    for rel in sorted(dateien):
        endung = posixpath.splitext(rel)[1].lower()
        if endung == ".vtt":
            _merke_offenen_anhang(offen, frische_anhaenge, bestand, rel, ruhezeit_sekunden,
                                  {"pfad": rel, "status": "transkript", "art": "transkript",
                                   "begleitnotiz": None, "sha256": None})
            continue
        art = "dokument" if endung in DOKUMENT_FORMATE else "bild" if endung in BILD_FORMATE else "unbekannt"
        stamm = posixpath.splitext(rel)[0]
        standard, mit_endung = stamm + BEGLEITNOTIZ_ENDUNG, rel + BEGLEITNOTIZ_ENDUNG
        kandidaten = list(dict.fromkeys(vorhanden(standard) + vorhanden(mit_endung)))
        originale = {k: original(k) for k in kandidaten}
        passend = [k for k in kandidaten if originale[k] == rel]

        if len(vorhanden(rel)) > 1 or len(passend) > 1:
            status, ziel = "konflikt", passend[0] if passend else standard
        elif passend:
            ziel, hash_ = passend[0], datei_sha256(bestand.dateien[rel])
            gespeichert = feld_roh(lies(bestand.dateien[ziel]), "source_hash").lower()
            if gespeichert and re.fullmatch(r"[0-9a-f]{64}", gespeichert) and gespeichert == hash_:
                continue
            status = "ohne_hash" if not gespeichert else (
                "ungueltiger_hash" if not re.fullmatch(r"[0-9a-f]{64}", gespeichert) else "geaendert"
            )
            _merke_offenen_anhang(offen, frische_anhaenge, bestand, rel, ruhezeit_sekunden,
                                  {"pfad": rel, "status": status, "art": art, "begleitnotiz": ziel, "sha256": hash_})
            continue
        else:
            standards = vorhanden(standard)
            anderes_original = (len(standards) == 1
                                and originale[standards[0]] in nach_stamm[stamm.lower()]
                                and originale[standards[0]] != rel)
            if standards and not anderes_original:
                status, ziel = "konflikt", standards[0]
            else:
                ziel = mit_endung if anderes_original or len(nach_stamm[stamm.lower()]) > 1 else standard
                status = "konflikt" if vorhanden(ziel) else ("nicht_unterstuetzt" if art == "unbekannt" else "fehlt")
        if status == "fehlt" and ruhezeit_sekunden and ist_frisch_geaendert(bestand.dateien[rel], ruhezeit_sekunden):
            if frische_anhaenge is not None:
                frische_anhaenge.append(rel)
            continue
        hash_ = datei_sha256(bestand.dateien[rel]) if status == "fehlt" else None
        _merke_offenen_anhang(offen, frische_anhaenge, bestand, rel, ruhezeit_sekunden,
                              {"pfad": rel, "status": status, "art": art, "begleitnotiz": ziel, "sha256": hash_})
    anhaenge_einbettungen_ergaenzen(bestand, ziele, offen)
    return offen


ANHANG_UNTERORDNER = frozenset({"anhänge", "anhaenge", "_anhaenge", "assets", "attachments", "bilder", "images"})
REINE_EINBETTUNG = re.compile(r"^\s*(?:[-*+]\s*)?(?:!\[\[[^\[\]\n]+\]\]|!\[[^\n]*\]\([^\n]+\))\s*$")


def _zeilen_quelllinks(zeile):
    gefundene = [m.group(1).replace("\\|", "|").split("|", 1)[0].partition("#")[0].strip()
                 for m in WIKILINK.finditer(zeile)]
    for m in MARKDOWN_LINK.finditer(zeile):
        roh = m.group(1).strip().strip("<>").strip()
        if roh and not SCHEMA.match(roh):
            dekodiert = unquote(roh.partition("#")[0]).strip()
            if dekodiert:
                gefundene.append(dekodiert)
    return [nfc(z) for z in gefundene if z]


def _einbettungs_kontext(zeilen, idx, ueberschrift):
    teile = [ueberschrift] if ueberschrift else []
    for pos in range(max(0, idx - 2), min(len(zeilen), idx + 3)):
        bereinigt = zeilen[pos].strip()
        if not bereinigt or bereinigt.startswith("#") or REINE_EINBETTUNG.match(bereinigt):
            continue
        ohne_embed = re.sub(r"!\[\[[^\[\]\n]+\]\]|!\[[^\n]*\]\([^\n]+\)", "", bereinigt).strip(" -*+\t")
        if ohne_embed and ohne_embed not in teile:
            teile.append(ohne_embed)
        if len(teile) >= 3:
            break
    text = " | ".join(teile)
    return text if len(text) <= 220 else text[:219].rstrip() + "…"


def anhaenge_einbettungen_ergaenzen(bestand, ziele, offene_anhaenge):
    """Ergänzt an jedem offenen Anhang `eingebunden_in` (Elternnotiz + Absatzkontext aus echten Links)."""
    if not offene_anhaenge:
        return
    ziel_map = {}
    for eintrag in offene_anhaenge:
        eintrag["eingebunden_in"] = []
        ziel_map[eintrag["pfad"]] = eintrag
        if eintrag.get("begleitnotiz"):
            ziel_map[eintrag["begleitnotiz"]] = eintrag
    for rel in sorted(bestand.erfasst):
        if rel.endswith(BEGLEITNOTIZ_ENDUNG):
            continue
        zeilen = ohne_code(koerper(lies(bestand.dateien[rel]))).splitlines()
        ueberschrift = ""
        for idx, zeile in enumerate(zeilen):
            if zeile.lstrip().startswith("#"):
                ueberschrift = zeile.lstrip("#").strip()
                continue
            for linkziel in _zeilen_quelllinks(zeile):
                aufgeloest, _ = ziele.aufloesen(linkziel, rel)
                treffer = ziel_map.get(aufgeloest)
                if treffer is not None:
                    fund = {"quelle": rel, "kontext": _einbettungs_kontext(zeilen, idx, ueberschrift)}
                    if fund not in treffer["eingebunden_in"]:
                        treffer["eingebunden_in"].append(fund)


def nachbarn_im_ordner_finden(bestand, ergebnis):
    """Listet bereits verarbeitete Notizen/Decks in denselben Eingangs-Ordnern wie die offenen Dateien auf."""
    def basis_ordner(rel):
        ordner = posixpath.dirname(rel)
        if posixpath.basename(ordner).casefold() in ANHANG_UNTERORDNER:
            ordner = posixpath.dirname(ordner)
        return ordner

    offene_pfade = (
        [e["pfad"] for s in ("neu", "geaendert") for e in ergebnis["quellen"][s]]
        + [e["pfad"] for e in ergebnis["dateianhaenge"]]
    )
    aktive_ordner = {basis_ordner(p) for p in offene_pfade if p.startswith(EINGANG_ORDNER)}
    if not aktive_ordner:
        return []
    nachbarn = []
    for rel in sorted(bestand.erfasst):
        if not rel.startswith(EINGANG_ORDNER) or bestand.status(rel) != "aktuell":
            continue
        if basis_ordner(rel) not in aktive_ordner:
            continue
        if rel.endswith(BEGLEITNOTIZ_ENDUNG) and not feld(lies(bestand.dateien[rel]), "dateiart"):
            continue
        nachbarn.append(rel)
    return nachbarn


def dateianhang_quellen(text, seite, bestand, ziele, offene):
    """Status direkt verlinkter Originaldateien und ihrer verlinkten Begleitnotizen."""
    nach_original = {e["pfad"]: e for e in offene}
    nach_begleitnotiz = defaultdict(list)
    for eintrag in offene:
        if eintrag["begleitnotiz"]:
            nach_begleitnotiz[eintrag["begleitnotiz"]].append(eintrag)
    quellen = {}

    def status(eintrag):
        return "geaendert" if eintrag["status"] == "geaendert" else "ungeprueft"

    for ziel in links(ablehnen(koerper(text))):
        pfad, _ = ziele.aufloesen(ziel, seite)
        if not pfad or not pfad.startswith(EINGANG_ORDNER) or versteckt(pfad):
            continue
        if not pfad.lower().endswith(".md") and not ist_geheime_datei(pfad):
            eintrag = nach_original.get(pfad)
            quellen[pfad] = status(eintrag) if eintrag else "aktuell"
        for eintrag in nach_begleitnotiz.get(pfad, []):
            quellen[eintrag["pfad"]] = status(eintrag)
        if pfad.endswith(BEGLEITNOTIZ_ENDUNG) and pfad in bestand.dateien:
            original = links_mit_anker(feld_roh(lies(bestand.dateien[pfad]), "original"))
            quelle, kandidaten = ziele.aufloesen(original[0][0], pfad) if len(original) == 1 else (None, [])
            erwartet = pfad[: -len(BEGLEITNOTIZ_ENDUNG)]
            if (not quelle or len(kandidaten) != 1 or ist_geheime_datei(quelle)
                    or (posixpath.splitext(quelle)[0] != erwartet and quelle != erwartet)):
                quellen[pfad] = "ungeprueft"
    return [{"pfad": pfad, "status": status_} for pfad, status_ in sorted(quellen.items())]


def lauf_zeilen(vault):
    """Zeilen, die der laufende Lauf (Arbeitsbaum gegen lokale Vorher-Kopien) oder der letzte Lauf
    (`letzter_lauf.json`) hinzugefügt hat: (Zeilen je Pfad, neue Pfade).
    Ohne aktiven oder früheren Lauf leer – so meldet `pruefen` nur Neues der KI, nie den Bestand."""
    leer = ({}, set())
    sperre = auf_platte(vault, SPERRE)
    if sperre.is_file():
        try:
            inhalt = json.loads(sperre.read_text(encoding="utf-8"))
        except ValueError:
            return leer
        lauf_id = inhalt.get("lauf")
        pfade = inhalt.get("geschrieben") or []
        neu_angelegt = set(inhalt.get("neu_angelegt") or [])
        if not lauf_id or not pfade:
            return leer
        ablage = lauf_ablage(lauf_id)
        zeilen, neu = {}, set()
        for rel in pfade:
            aktuell = auf_platte(vault, rel)
            if not aktuell.is_file() or not rel.endswith(".md"):
                continue
            alt = lies_vorher_stand(ablage, rel, neu_angelegt)
            if alt is None:
                continue
            if rel in neu_angelegt:
                neu.add(nfc(rel))
            if ist_seite(rel) and not rel.endswith(BEGLEITNOTIZ_ENDUNG):
                zeilen[nfc(rel)] = hinzugefuegte_zeilen(annehmen(alt), annehmen(lies(aktuell)))
        return zeilen, neu
    lauf = letzter_lauf_info(vault)
    zeilen = {
        nfc(k): list(v) for k, v in (lauf.get("neue_zeilen") or {}).items()
        if ist_seite(nfc(k)) and not nfc(k).endswith(BEGLEITNOTIZ_ENDUNG)
    }
    neu = {nfc(p) for p in (lauf.get("neue_pfade") or [])}
    return (zeilen, neu) if zeilen or neu else leer


KONFLIKTKOPIE_ENDUNGEN = (".md", ".base", ".canvas")
KONFLIKTKOPIE_ZAHL = re.compile(r"^(.+) \(1\)$")


def _sieht_wie_rechnername_aus(suffix):
    """Wahr für typische Sync-Gerätenamen (`MACBOOK-ALEX`, `Org-NB123`, `Robins-MacBook-Pro`),
    nicht für gewöhnliche Dokument-Untertitel wie `-2026---KW10-11`."""
    if not suffix or suffix.startswith("-") or "--" in suffix or suffix.isdigit():
        return False
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,62}", suffix):
        return False
    gross = re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{3,62}", suffix) and sum(c.isalpha() for c in suffix) >= 3
    geraet = bool(re.search(r"(?:macbook|imac|mac-mini|macstudio|desktop|laptop|surface|pc|nb\d|wks)", suffix, re.IGNORECASE))
    return bool(gross or geraet)


def konfliktkopien_finden(dateien):
    """Erkennt wahrscheinliche Sync-Konfliktkopien (`<Stamm>-<Rechnername>.md/.base/.canvas` oder
    `<Stamm> (1).base/.canvas`), wenn die zugehörige Originaldatei im selben Ordner existiert."""
    vorhanden = {nfc(rel) for rel in dateien if not ist_archivpfad(rel)}
    funde = []
    for rel in sorted(vorhanden):
        ordner, name = posixpath.split(rel)
        stamm, endung = posixpath.splitext(name)
        if endung.lower() not in KONFLIKTKOPIE_ENDUNGEN:
            continue
        kandidaten_staemme = []
        for idx in range(len(stamm)):
            if stamm[idx] == "-":
                basis, suffix = stamm[:idx], stamm[idx + 1:]
                if basis and not basis.endswith("-") and _sieht_wie_rechnername_aus(suffix):
                    kandidaten_staemme.append(basis)
        if endung.lower() in (".base", ".canvas"):
            zahl = KONFLIKTKOPIE_ZAHL.match(stamm)
            if zahl:
                kandidaten_staemme.append(zahl.group(1))
        for original_stamm in kandidaten_staemme:
            original = f"{ordner}/{original_stamm}{endung}" if ordner else f"{original_stamm}{endung}"
            if original in vorhanden and original != rel:
                funde.append({"kopie": rel, "original": original})
                break
    return funde


FRONTMATTER_ZEILE = re.compile(r'^\s*(?:-\s+)?(?:[\w-]+:\s*)?"?\[\[[^\n]*\]\]"?\s*$|^[\w-]+:\s')


def rohe_quellpfade(zeile, rel, ziele):
    """Quellen-Wikilinks im Fließtext, die Pfad (`/`) oder Anker (`#`) ohne Kurz-Alias (`|↗`, `|17.11.` o. Ä.) tragen."""
    if FRONTMATTER_ZEILE.match(zeile):
        return []
    roh = []
    for treffer in WIKILINK.finditer(INLINE_CODE.sub(" ", zeile)):
        if treffer.group(0).startswith("!"):
            continue
        ziel, _, alias = treffer.group(1).replace("\\|", "|").partition("|")
        if alias.rstrip("\\").strip() or ("/" not in ziel and "#" not in ziel):
            continue
        pfad = ziele.aufloesen(ziel.partition("#")[0], rel)[0]
        if pfad and pfad.startswith((EINGANG_ORDNER, IMPORTE_ORDNER)):
            roh.append(treffer.group(0))
    return roh


def hat_ersten_satz(text):
    """Wahr, wenn vor der ersten Überschrift nach dem Titel eine Textzeile steht (keine Liste,
    Tabelle, Einbettung oder Zitatblock) – der erste Satz eines Steckbriefs."""
    zeilen = [z.strip() for z in ohne_code(koerper(text)).split("\n") if z.strip()]
    if zeilen and re.match(r"^#\s", zeilen[0]):
        zeilen = zeilen[1:]
    for zeile in zeilen:
        if zeile.startswith("#"):
            return False
        if not re.match(r"^(?:[-*+]\s|\d+[.)]\s|\||>|!\[\[|%%)", zeile):
            return True
    return False


def erkenntnisinteressen(vault):
    """Namen der Erkenntnisinteressen (klein geschrieben): die `## `-Überschriften nach
    `# Erkenntnisinteressen` bis zu einer `# `-Überschrift „Wünsche …“; None ohne Datei."""
    pfad = auf_platte(vault, ERKENNTNISINTERESSEN)
    if not pfad.is_file():
        return None
    namen, drin = set(), False
    for zeile in ohne_code(koerper(lies(pfad))).split("\n"):
        kopf = re.match(r"^(#{1,2})\s+(.+?)\s*#*\s*$", zeile)
        if not kopf:
            continue
        if kopf.group(1) == "#":
            if drin and kopf.group(2).startswith("Wünsche"):
                break
            drin = drin or kopf.group(2) == "Erkenntnisinteressen"
        elif drin:
            namen.add(kopf.group(2).lower())
    return namen


def form_hinweise(vault, seiten, melde, ziele):
    """Hinweise zu Formregeln: Kurz-Alias bei Pfad-/Anker-Quellenlinks, kein `seitenstatus` im Wiki
    sowie erster Satz auf neuen Wiki-Seiten."""
    zeilen, neue_pfade = lauf_zeilen(vault)
    for rel, neue in sorted(zeilen.items()):
        pfad = auf_platte(vault, rel)
        if not (rel.startswith((WIKI_ORDNER, INSIGHTS_ORDNER)) and ist_seite(rel) and pfad.is_file()):
            continue
        vorhanden = set(annehmen(lies(pfad)).split("\n"))
        roh = [link for zeile in neue if zeile in vorhanden
               for link in rohe_quellpfade(annehmen(nfc(zeile)), rel, ziele)]
        if roh:
            melde("hinweis", "belegform", rel,
                  f"{len(roh)} neue(r) Quellenlink(s) mit Pfad/Anker ohne Kurz-Alias (z. B. [[Quelle|↗]]), etwa {roh[0]}")
    wiki_vorschlag = wiki_als_vorschlag(vault)
    for rel, text in sorted(seiten.items()):
        status = seitenstatus(text)
        erlaubt = {"bestätigt", "verworfen", "umgesetzt"} | ({VORSCHLAG_STATUS} if wiki_vorschlag else set())
        if rel.startswith(WIKI_ORDNER) and status and status not in erlaubt:
            melde("fehler", "wiki_seitenstatus", rel,
                  f"Wiki-Seite trägt seitenstatus: {status} – im Wiki direkt ohne seitenstatus führen")
        if rel.startswith(WIKI_ORDNER) and typ(text) != "synthese" and rel in neue_pfade and not hat_ersten_satz(text):
            melde("hinweis", "erster_satz", rel, "neue Seite der KI ohne ersten Satz vor der ersten Überschrift")


def geteilt_hinweise(bestand, ziele, melde):
    """Prüft Dateien in `6 🤝 Geteilte Ergebnisse/` auf versehentlich verbliebene interne Artefakte (CriticMarkup,
    `[!kommentar]`-Anmerkungen oder interne Vault-Links außerhalb von `6 🤝 Geteilte Ergebnisse/`)."""
    for rel, pfad in sorted(bestand.dateien.items()):
        if not rel.startswith(GETEILT_ORDNER) or versteckt(rel):
            continue
        endung = posixpath.splitext(rel)[1].lower()
        if endung == ".md":
            text = lies(pfad)
            rumpf = koerper(text)
            if anzahl_vorschlaege(rumpf) > 0:
                melde("hinweis", "geteilt_unsauber", rel,
                      "enthält offene CriticMarkup-Vorschläge – vor externer Freigabe auflösen")
            if re.search(r"^>\s*\[!kommentar\]", ohne_code(rumpf), re.MULTILINE | re.IGNORECASE):
                melde("hinweis", "geteilt_unsauber", rel,
                      "enthält interne [!kommentar]-Anmerkungen – vor externer Freigabe entfernen")
            ohne_c = ohne_code(rumpf)
            if re.search(r"<!--\s*/?brain-", ohne_c):
                melde("hinweis", "geteilt_unsauber", rel,
                      "enthält interne brain-unit-Kommentare – vor externer Freigabe entfernen")
            wikilinks = [m.group(0) for m in WIKILINK.finditer(ohne_c)]
            externe_ziele = []
            for ziel in links(rumpf):
                aufgeloest, _ = ziele.aufloesen(ziel, rel)
                if aufgeloest and not aufgeloest.startswith(GETEILT_ORDNER):
                    externe_ziele.append(ziel)
            beispiel = (wikilinks or externe_ziele or [None])[0]
            if beispiel:
                melde("hinweis", "geteilt_unsauber", rel,
                      f"enthält internen Vault-Link (für externe Empfänger nicht auflösbar): {beispiel}")
        elif endung in (".html", ".htm"):
            if "obsidian://" in lies(pfad):
                melde("hinweis", "geteilt_unsauber", rel,
                      "enthält internen obsidian://-Link – vor externer Freigabe entfernen")


def begleitnotiz_hinweise(bestand, ziele, melde):
    """Hinweise zu Begleitnotizen „… (Inhalt).md“ in Eingang und Teamwissen (nicht versteckt):
    Das Frontmatter-Feld `original` muss die passende Datei im selben Ordner verlinken."""
    for rel, pfad in sorted(bestand.dateien.items()):
        if (not rel.endswith(BEGLEITNOTIZ_ENDUNG)
                or not rel.startswith((EINGANG_ORDNER,) + TEAMWISSEN_BEREICHE)
                or versteckt(rel)):
            continue
        original = feld_roh(lies(pfad), "original")
        if not original:
            melde("hinweis", "original_fehlt", rel, "Begleitnotiz ohne Feld original im YAML (`original: \"[[Datei.ext]]\"`)")
            continue
        verweise = links_mit_anker(original)
        ziel, _ = ziele.aufloesen(verweise[0][0], rel) if verweise else (None, [])
        if ziel is None:
            melde("hinweis", "original_unbekannt", rel, f"original verweist auf keine vorhandene Datei: {original}")
            continue
        erwartet = rel[: -len(BEGLEITNOTIZ_ENDUNG)]
        if (posixpath.splitext(ziel)[0] != erwartet and ziel != erwartet) or ziel == rel:
            melde("hinweis", "original_andere_datei", rel,
                  f"original verweist nicht auf die Datei neben der Begleitnotiz („{posixpath.basename(erwartet)}.…“): {original}")


def _pruefe_insight_seite(rel, text, belegtext, originale, angelegt, interessen, zitat_seiten, melde):
    """Prüft Status, Interesse, Mindest-Originale und Zitat-Wiederholungen einer Insight-Seite."""
    art = typ(text)
    if art == "insight":
        if len(originale) < MINDEST_ORIGINALE:
            melde("hinweis", "wenige_originale", rel,
                  f"{len(originale)} Original(e) als Beleg; mindestens {MINDEST_ORIGINALE} – fortschreiben "
                  "oder nur im Bericht nennen")
        for treffer in ZITAT.finditer(ohne_code(belegtext)):
            zitat = normiert(treffer.group(1)).lower()
            if len(zitat.split()) >= DOPPELT_MINDESTWOERTER and (angelegt, rel) not in zitat_seiten[zitat]:
                zitat_seiten[zitat].append((angelegt, rel))
        interesse = feld_roh(text, "interesse")
        if not interesse:
            melde("fehler", "ohne_interesse", rel, "type: insight ohne Feld interesse")
        elif interessen is not None and interesse.lower() not in interessen:
            melde("hinweis", "interesse_unbekannt", rel,
                  f"Interesse unbekannt: „{interesse}“ steht nicht in {ERKENNTNISINTERESSEN}")
    if art in ("insight", "synthese", "map"):
        status = seitenstatus(text)
        if status not in INSIGHT_STATUS:
            melde("fehler", "insight_status", rel,
                  f"ungültiger oder fehlender Status: „{status}“ (erlaubt: {', '.join(sorted(INSIGHT_STATUS))})")


def _pruefe_seiten_belege(rel, text, belegtext, ziele, herkunft_art, insight, melde):
    """Prüft Beleglinks einer Seite auf KI-/Außenquellen-Regeln und liefert interne `originale`."""
    originale, gemeldet_ki, gemeldet_ext = set(), set(), set()
    if insight:
        belege = set(links_mit_anker(belegtext))
        unmarkiert_ki = unmarkierte_belege(belegtext, "🤖")
        unmarkiert_ext = unmarkierte_belege(abschnitte_ohne(belegtext, INSIGHT_EXTERNE_ABSCHNITTE), "🌐")
        for ziel, anker in links_mit_anker(koerper(text)):
            pfad, _ = ziele.aufloesen(ziel, rel)
            if pfad is None or (ziel, anker) not in belege:
                continue
            if pfad.startswith(OUTPUTS_ORDNER):
                melde("hinweis", "kein_original", rel, f"belegt mit einer KI-Ausgabe, kein Original: [[{ziel}]]")
            elif zone(pfad) is not None and herkunft_art(pfad) == "ki":
                if (ziel, anker) in unmarkiert_ki and ziel not in gemeldet_ki:
                    gemeldet_ki.add(ziel)
                    melde("hinweis", "kein_original", rel,
                          f"KI-Zusammenstellung (herkunft: ki) ohne 🤖 als Beleg, kein Original: [[{ziel}]]")
            elif zone(pfad) is not None and herkunft_art(pfad) == "extern":
                if (ziel, anker) in unmarkiert_ext and ziel not in gemeldet_ext:
                    gemeldet_ext.add(ziel)
                    melde("hinweis", "externe_quelle_unmarkiert", rel,
                          f"externe Quelle (herkunft: extern) ohne 🌐-Kennzeichnung als Beleg – intern und extern klar trennen: [[{ziel}]]")
            elif zone(pfad) is not None:
                originale.add(pfad)
    elif rel.startswith(WIKI_ORDNER):
        im_haupttext = externe_belege_im_haupttext(
            ablehnen(text), rel, ziele, lambda p: herkunft_art(p) == "extern"
        )
        for ziel in im_haupttext:
            melde("fehler", "externe_quelle_im_haupttext", rel,
                  f"externe Quelle im Wiki-Haupttext statt unter „## 🌐 Externe Impulse“: [[{ziel}]]")
    return originale


def pruefe(vault, inklusive_insights=False):
    """Prüft Teamwissen und optional Insights; liefert Befunde und offene Vorschläge, ändert nichts."""
    bestand = Bestand(vault, inklusive_insights=inklusive_insights)
    ziele = bestand.linkziele()
    interessen = erkenntnisinteressen(vault)
    befunde = []
    offen = {"vorschlaege": 0, "seiten": 0, "neue_seiten": 0}

    def melde(stufe, art, seite, text):
        befunde.append({"stufe": stufe, "art": art, "seite": seite, "text": text})

    herkunft_cache = {}

    def herkunft_art(pfad):
        if pfad not in herkunft_cache:
            datei = bestand.dateien.get(pfad)
            quelltext = lies(datei) if datei and pfad.endswith(".md") else ""
            if quelltext and feld(quelltext, "herkunft") == "ki":
                herkunft_cache[pfad] = "ki"
            elif ist_externe_quelle(pfad, quelltext):
                herkunft_cache[pfad] = "extern"
            else:
                herkunft_cache[pfad] = "intern"
        return herkunft_cache[pfad]

    jetzt = datetime.now().astimezone()
    zitat_seiten = defaultdict(list)
    for rel, text in sorted(bestand.texte.items()):
        insight = rel.startswith(INSIGHTS_ORDNER)
        belegtext = abschnitte_ohne(koerper(text), WEGWEISER)
        originale = _pruefe_seiten_belege(rel, text, belegtext, ziele, herkunft_art, insight, melde)
        angelegt = feld_roh(text, "created")
        try:
            zukunft = angelegt and datetime.fromisoformat(angelegt).astimezone() > jetzt + timedelta(minutes=5)
        except ValueError:
            zukunft = False
        if zukunft:
            melde("hinweis", "created_zukunft", rel, f"created liegt in der Zukunft: {angelegt}")
        if insight:
            _pruefe_insight_seite(rel, text, belegtext, originale, angelegt, interessen, zitat_seiten, melde)
        fehlende_metadaten = fehlende_pflichtmetadaten(text)
        if "summary" in fehlende_metadaten:
            melde("hinweis", "ohne_summary", rel, "keine summary (Notizkarte) im YAML")
        if rel.startswith(TEAMWISSEN_BEREICHE):
            if not rel.endswith(BEGLEITNOTIZ_ENDUNG) and "aliases" in fehlende_metadaten:
                melde("hinweis", "ohne_aliases", rel, "aliases fehlt oder ist leer (ohne bestätigte Aliase: aliases: [])")
            anzahl = anzahl_vorschlaege(koerper(text))
            offen["vorschlaege"] += anzahl
            offen["seiten"] += anzahl > 0
            offen["neue_seiten"] += seitenstatus(text) == VORSCHLAG_STATUS
    for zitat, seiten in sorted(zitat_seiten.items()):
        seiten = [rel for _, rel in sorted(seiten)]
        for rel in seiten[1:]:
            andere = posixpath.basename(seiten[0])[:-3]
            melde("hinweis", "doppeltes_zitat", rel,
                  f"Zitat steht schon in [[{andere}]] – dort fortschreiben statt doppelt belegen: „{zitat[:60]}“")
    _ergaenze_datei_und_form_hinweise(vault, bestand, ziele, melde)
    return befunde, offen


def _ergaenze_datei_und_form_hinweise(vault, bestand, ziele, melde):
    from brain_quellen_bewegung import erkenne_quellen_bewegungen

    begleitnotiz_hinweise(bestand, ziele, melde)
    geteilt_hinweise(bestand, ziele, melde)
    bewegungen = erkenne_quellen_bewegungen(vault, bestand, ziele, ruhezeit_sekunden=0)
    verschoben_von = {e["von"]: e["nach"] for e in bewegungen["verschoben"]}
    entfernt_set = {e["pfad"] for e in bewegungen["entfernt"]}
    for eintrag in bewegungen["verschoben"]:
        seiten = f" (verlinkt in: {', '.join(eintrag['verlinkt_in'])})" if eintrag["verlinkt_in"] else ""
        melde("hinweis", "quelle_verschoben", eintrag["nach"],
              f"verschoben/umbenannt von „{eintrag['von']}“ – `quellen-nachziehen` aktualisiert Verweise{seiten}")
    for eintrag in bewegungen["entfernt"]:
        if eintrag["verlinkt_in"]:
            for seite in eintrag["verlinkt_in"]:
                melde("fehler", "quelle_entfernt", seite,
                      f"verlinkte Eingangsquelle fehlt ohne Nachfolger: „{eintrag['pfad']}“ – unter „Für euch“ klären")
        else:
            melde("hinweis", "quelle_entfernt", eintrag["pfad"],
                  "früher verarbeitete Eingangsquelle wurde entfernt (keine offenen Seitenlinks)")
    for rel, text in sorted(bestand.texte.items()):
        if not rel.startswith(TEAMWISSEN_BEREICHE):
            continue
        _, _, offene_links = analysiere_seite(text, rel, ziele)
        for link in offene_links:
            melde("hinweis", "link_unaufgeloest", rel, f"nicht auflösbarer Link im Teamwissen: [[{link}]]")
    del verschoben_von, entfernt_set
    for eintrag in offene_dateianhaenge(bestand, ziele):
        ziel = f" ({eintrag['begleitnotiz']})" if eintrag["begleitnotiz"] else ""
        melde("hinweis", f"dateianhang_{eintrag['status']}", eintrag["pfad"],
              ANHANG_STATUS_TEXT[eintrag["status"]] + ziel)
    for konf in konfliktkopien_finden(bestand.dateien):
        melde("hinweis", "konfliktkopie", konf["kopie"],
              f"mögliche Sync-Konfliktkopie zu [[{konf['original']}]] – abgleichen und bereinigen")
    form_hinweise(vault, bestand.texte, melde, ziele)


def befehl_pruefen(vault, als_json, inklusive_insights=False):
    befunde, offen = pruefe(vault, inklusive_insights)
    fehler = [b for b in befunde if b["stufe"] == "fehler"]
    if als_json:
        print(json.dumps({"befunde": befunde, "offene_vorschlaege": offen}, ensure_ascii=False, indent=2))
    else:
        print(f"Prüfung: {len(fehler)} Fehler, {len(befunde) - len(fehler)} Hinweise")
        print(f"Offene Vorschläge: {offen['vorschlaege']} auf {offen['seiten']} Seiten; "
              f"{offen['neue_seiten']} neue Seiten mit seitenstatus: vorschlag")
        for befund in befunde:
            print(f"  {befund['stufe']:<8} {befund['art']:<20} {befund['seite']}: {befund['text']}")
    return 1 if fehler else 0


def _pflege_belege_sammler(dateien, ziele):
    """Liefert eine Funktion `belege(text, rel) -> (originale, unklar)` mit Cache für Begleitnotizen."""
    quellen_cache = {}

    def original(pfad):
        if pfad not in quellen_cache:
            ziel = pfad
            if pfad.endswith(".md"):
                quelltext = lies(dateien[pfad])
                if feld(quelltext, "herkunft") == "ki":
                    ziel = None
                elif pfad.endswith(BEGLEITNOTIZ_ENDUNG):
                    verweise = links(feld_roh(quelltext, "original"))
                    ziel, treffer = ziele.aufloesen(verweise[0], pfad) if len(verweise) == 1 else (None, [])
                    if len(treffer) != 1 or not ziel or not ziel.startswith((EINGANG_ORDNER, IMPORTE_ORDNER)):
                        ziel = None
            quellen_cache[pfad] = ziel
        return quellen_cache[pfad]

    def belege(text, rel):
        originale, unklar = set(), set()
        for ziel in links(abschnitte_ohne(koerper(text), WEGWEISER)):
            pfad, treffer = ziele.aufloesen(ziel, rel)
            if len(treffer) > 1 or pfad is None:
                unklar.add(ziel)
            elif pfad.startswith((EINGANG_ORDNER, IMPORTE_ORDNER)):
                quelle = original(pfad)
                (originale if quelle else unklar).add(quelle or ziel)
        return originale, unklar

    return belege


def pflegebestand(vault):
    """Lesende Fakten für die Pflege; Nutzen, Überschneidungen und Umfang beurteilt die KI."""
    verzeichnis = seitenverzeichnis_abfragen(vault)
    roh_dateien = dateien_in_bereichen(vault, TEAMWISSEN_BEREICHE + (EINGANG_ORDNER, IMPORTE_ORDNER))
    dateien = {
        rel: pfad for rel, pfad in roh_dateien.items()
        if not ist_geschuetzter_ordner(vault, rel)
        and not (rel.endswith(".md") and ist_geschuetzter_typ(vault, typ(lies(pfad))))
    }
    texte = {rel: lies(pfad) for rel, pfad in dateien.items()
             if rel.startswith(TEAMWISSEN_BEREICHE) and rel.endswith(".md")}
    ziele = Linkziele(dateien)
    belege = _pflege_belege_sammler(dateien, ziele)
    eingehend, moeglich_eingehend, mehrdeutig = defaultdict(set), defaultdict(set), defaultdict(list)

    for rel, text in texte.items():
        for ziel in links(ablehnen(text)):
            pfad, treffer = ziele.aufloesen(ziel, rel)
            if len(treffer) > 1:
                mehrdeutig[rel].append({"link": ziel, "kandidaten": treffer})
                for moeglich in treffer:
                    if moeglich in texte and moeglich != rel:
                        moeglich_eingehend[moeglich].add(rel)
            elif pfad in texte and pfad != rel:
                eingehend[pfad].add(rel)

    seiten, quellmaterial = [], []
    for rel, text in sorted(texte.items()):
        aktuelle, offene_aktuell = belege(ablehnen(text), rel)
        mit_vorschlaegen, offene_vorgeschlagen = belege(annehmen(text), rel)
        eintrag = {
            "seite": rel,
            "seitenstatus": seitenstatus(text),
            "eingehende_links": sorted(eingehend[rel]),
            "moegliche_eingehende_links": sorted(moeglich_eingehend[rel]),
            "originale": sorted(aktuelle),
            "zusaetzliche_originale_im_vorschlag": sorted(mit_vorschlaegen - aktuelle),
            "belege": len(aktuelle),
            "ungeklaerte_links_oder_belege": sorted(offene_aktuell | offene_vorgeschlagen),
            "mehrdeutige_links": mehrdeutig[rel],
            "woerter": len(ohne_code(ablehnen(koerper(text))).split()),
            "fehlende_metadaten": [name for name in fehlende_pflichtmetadaten(text)
                                   if name != "aliases" or not rel.endswith(BEGLEITNOTIZ_ENDUNG)],
        }
        if rel.endswith(BEGLEITNOTIZ_ENDUNG):
            quellmaterial.append(eintrag)
        else:
            eintrag["verwaist"] = (None if not eingehend[rel] and moeglich_eingehend[rel]
                                   else not eingehend[rel])
            seiten.append(eintrag)
    return {
        "verzeichnis": verzeichnis,
        "seiten": seiten,
        "quellmaterial": quellmaterial,
        "massstab": "Keine festen Wort- oder Beleggrenzen. Jede Wissensseite auf Nutzen und Übersichtlichkeit prüfen. "
                    "Vorgeschlagene Originale separat, ungeklärte Belege nicht als Originale zählen.",
    }


def befehl_pflege(vault, als_json):
    ergebnis = pflegebestand(vault)
    if als_json:
        print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    else:
        print(f"Pflege: {len(ergebnis['seiten'])} Wissensseiten, "
              f"{len(ergebnis['quellmaterial'])} Begleitnotizen. Rein lesend.")
        print(ergebnis["massstab"])
        for seite in ergebnis["seiten"]:
            zusatz = ("Verwaisung ungeklärt" if seite.get("verwaist") is None
                      else "verwaist" if seite["verwaist"] else "verlinkt")
            offen = len(seite["zusaetzliche_originale_im_vorschlag"])
            print(f"  {seite['seite']}: {seite['belege']} zugeordnete Originale"
                  + (f", {offen} zusätzliche vorgeschlagen" if offen else "")
                  + f", {seite['woerter']} Wörter; {zusatz}")
    return 0
