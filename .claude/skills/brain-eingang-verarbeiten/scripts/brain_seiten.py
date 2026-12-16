"""Seiten des Brain: Frontmatter, Menschentext-Erkennung und der Bestand an Dateien."""

import os
import posixpath
import re
from datetime import datetime
from pathlib import Path

from brain_grundlagen import (
    Abbruch, EINGANG_ORDNER, FUNDSTUECKE_ORDNER, IMPORTE, IMPORTE_ORDNER, INSIGHTS_ORDNER,
    Linkziele, RUHEZEIT_SEKUNDEN, SPERRE, VERARBEITET_FELD, TEAMWISSEN_BEREICHE, WEB_IMPORTE_ORDNER,
    auf_platte, ist_frisch_geaendert, ist_seite, lies, links_mit_anker, nfc, pruefsumme, versteckt, zone,
)
from brain_konfig import ist_geschuetzter_ordner, ist_geschuetzter_typ, ohne_geschuetzte_abschnitte


def dateien_im_vault(vault):
    """Alle sichtbaren Dateien ohne Symlinks als {NFC-Pfad: Pfad auf der Platte}."""
    ergebnis = {}
    for wurzel, ordner, namen in os.walk(vault):
        ordner[:] = sorted(
            o for o in ordner if not o.startswith(".") and not os.path.islink(os.path.join(wurzel, o))
        )
        for name in namen:
            voll = os.path.join(wurzel, name)
            if name.startswith(".") or os.path.islink(voll):
                continue
            ergebnis[nfc(os.path.relpath(voll, vault).replace(os.sep, "/"))] = Path(voll)
    return ergebnis


def dateien_in_bereichen(vault, bereiche):
    """Dateien nur in den genannten Bereichen; versteckte und verlinkte Pfade nicht betreten,
    geschützte Ordner und Namen mit einem `geschuetzte_marker` (brain.json) auslassen."""
    ergebnis = {}

    def fehler(ursache):
        raise ursache

    for bereich in bereiche:
        start = auf_platte(vault, bereich.rstrip("/"))
        if start.is_symlink():
            raise Abbruch(f"Bereich ist ein symbolischer Link, wird nicht betreten: {bereich}")
        if not start.exists():
            continue
        if not start.is_dir():
            raise Abbruch(f"Bereich ist kein Ordner: {bereich}")
        for wurzel, ordner, namen in os.walk(start, onerror=fehler):
            ordner[:] = sorted(
                o for o in ordner if not o.startswith(".")
                and not os.path.islink(os.path.join(wurzel, o))
            )
            for name in namen:
                voll = Path(wurzel) / name
                if name.startswith(".") or voll.is_symlink():
                    continue
                rel = nfc(os.path.relpath(voll, vault).replace(os.sep, "/"))
                if ist_geschuetzter_ordner(vault, rel):
                    continue
                ergebnis[rel] = voll
    return ergebnis


def aliase_lesen(text):
    """Liest `aliases` aus dem Frontmatter als Liste einzelner Strings (Inline-Liste oder YAML-Punkte)."""
    block = frontmatter_bloecke(text).get("aliases", "")
    if not block:
        return []
    zeilen = block.splitlines()
    kopf = zeilen[0].split(":", 1)[1].strip()
    kopf = kopf if kopf.startswith(("'", '"', "[")) else kopf.split("#", 1)[0].strip()
    if kopf.startswith("[") and "]" in kopf:
        innen = kopf[1:kopf.rfind("]")].strip()
        return [t.strip().strip("\"'") for t in innen.split(",") if t.strip().strip("\"'")] if innen else []
    eintraege = []
    for zeile in zeilen[1:]:
        treffer = re.match(r"^\s*-\s*(.+?)\s*$", zeile)
        if treffer:
            wert = treffer.group(1).strip().strip("\"'")
            if wert:
                eintraege.append(wert)
    return eintraege


def summary_lesen(text):
    """Liest `summary` (auch mehrzeilige `|`/`>`-Blöcke) aus dem Frontmatter; leer ohne gültigen Wert."""
    block = frontmatter_bloecke(text).get("summary", "")
    if not block:
        return ""
    zeilen = block.splitlines()
    kopf = zeilen[0].split(":", 1)[1].strip()
    if kopf in {"|", ">", "|-", ">-", "|+", ">+"}:
        return " ".join(z.strip() for z in zeilen[1:] if z.strip() and not z.lstrip().startswith("#"))
    einzeln = feld_roh(text, "summary")
    return "" if einzeln.lower() in {"null", "~", "[]"} else einzeln


def seitenverzeichnis_abfragen(vault):
    """Liest alle Teamwissen-Seiten (Vorhaben, Ideen, Wiki) direkt von der Platte (ohne offenes Obsidian)."""
    dateien = dateien_in_bereichen(vault, TEAMWISSEN_BEREICHE)
    zeilen = []
    for rel, pfad in sorted(dateien.items()):
        if not rel.lower().endswith(".md") or versteckt(rel) or ist_geschuetzter_ordner(vault, rel):
            continue
        text = lies(pfad)
        if ist_geschuetzter_typ(vault, typ(text)):
            continue
        aliase = aliase_lesen(text)
        status = seitenstatus(text) or None
        zeilen.append({
            "path": rel,
            "Seite": posixpath.basename(rel)[:-3],
            "Aliase": aliase,
            "Worum es geht": summary_lesen(text),
            "Seitenstatus": status,
        })
    return zeilen


def seitenverzeichnis_kompakt(vault):
    """Kompaktes nach Ordnern gruppiertes Seitenverzeichnis (ohne `(Inhalt)`-Ballast, bleibt < 20 KB)."""
    eintraege = seitenverzeichnis_abfragen(vault)
    ausgabe, begleit, aktueller_ordner = [], 0, None
    for eintrag in eintraege:
        pfad = eintrag["path"]
        if pfad.endswith(" (Inhalt).md"):
            begleit += 1
            continue
        ordner = posixpath.dirname(pfad)
        if ordner != aktueller_ordner:
            if ausgabe:
                ausgabe.append("")
            ausgabe.append(f"## {ordner}")
            aktueller_ordner = ordner
        zusatz = []
        if eintrag["Seitenstatus"]:
            zusatz.append(f"Status: {eintrag['Seitenstatus']}")
        if eintrag["Aliase"]:
            zusatz.append("Aliase: " + ", ".join(eintrag["Aliase"]))
        klammer = f" ({'; '.join(zusatz)})" if zusatz else ""
        kurz = (eintrag["Worum es geht"] or "–").replace("\n", " ").strip()
        if len(kurz) > 110:
            kurz = kurz[:109].rstrip() + "…"
        ausgabe.append(f"- {eintrag['Seite']}{klammer}: {kurz}")
    if begleit:
        ausgabe.append(f"\n# Begleitnotizen „… (Inhalt).md“ im Teamwissen ausgeblendet: {begleit} (Voll-JSON: seitencheck)")
    return "\n".join(ausgabe)


class Bestand:
    """Aktueller Stand: alle Dateien, erfasste Quellen (Eingang, Importe) mit Fließtext-Hash und
    gespeichertem `verarbeitet_hash`, sowie Texte der Seiten im gewählten Umfang."""

    def __init__(self, vault, inklusive_insights=False, freigegebene_typen=()):
        self.vault = vault
        alle_dateien = dateien_im_vault(vault)
        self.dateien = {
            rel: pfad for rel, pfad in alle_dateien.items()
            if not ist_geschuetzter_ordner(vault, rel)
        }
        self.erfasst = {}
        self.verarbeitet = {}
        self.vision_offen = set()
        self.zonen = {}
        self.texte = {}
        for rel, pfad in list(sorted(self.dateien.items())):
            bereich = zone(rel)
            if bereich is None and not ist_seite(rel):
                if rel.lower().endswith(".md") and ist_geschuetzter_typ(vault, typ(lies(pfad)), freigegebene_typen):
                    self.dateien.pop(rel, None)
                continue
            if bereich is None and rel.startswith(INSIGHTS_ORDNER) and not inklusive_insights:
                continue
            text = lies(pfad)
            if ist_geschuetzter_typ(vault, typ(text), freigegebene_typen):
                self.dateien.pop(rel, None)
                continue
            if bereich is None:
                self.texte[rel] = text
                continue
            if bereich == IMPORTE_ORDNER.rstrip("/") or zone(rel) == "importe":
                if ist_dateiimport(text):
                    original_hash(text, rel)
            self.erfasst[rel] = quellen_hash(text, vault=vault)
            self.verarbeitet[rel] = verarbeitet_hash_lesen(text)
            if ist_vision_offen(text):
                self.vision_offen.add(rel)
            self.zonen[rel] = bereich

    def status(self, rel):
        """neu, geaendert, aktuell oder None (nicht erfasst / nicht vorhanden)."""
        if rel not in self.erfasst:
            return None
        bisher = self.verarbeitet.get(rel)
        if not bisher:
            return "neu"
        if rel in self.vision_offen:
            return "geaendert"
        return "aktuell" if bisher == self.erfasst[rel] else "geaendert"

    def linkziele(self):
        """Alle sichtbaren Dateien im Vault als Linkziele."""
        return Linkziele(set(self.dateien))


FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE | re.DOTALL)
BLOCKANKER_ENDE = re.compile(r"(?: \^[A-Za-z0-9-]+)+$")


def zusaetze(zeile):
    """Zerlegt eine Zeile in (Text, Menge angehängter Blockanker ` ^id`)."""
    zeile = zeile.rstrip()
    treffer = BLOCKANKER_ENDE.search(zeile)
    if not treffer:
        return zeile, set()
    return zeile[: treffer.start()].rstrip(), set(re.findall(r"\^[A-Za-z0-9-]+", treffer.group(0)))


def ohne_zusaetze(text):
    """Körper ohne angehängte Blockanker – für Notizkarten-Vergleich und Fließtext-Hash."""
    return "\n".join(zusaetze(z)[0] for z in koerper(text).split("\n"))


def quellen_hash(text, vault=None):
    """16-stelliger SHA-256 über den normalisierten Fließtext (ohne Frontmatter, Blockanker und geschützte Abschnitte)."""
    bereinigt = ohne_geschuetzte_abschnitte(vault, text) if vault is not None else text
    kern = nfc(ohne_zusaetze(bereinigt)).strip()
    return pruefsumme(kern.encode("utf-8"))


def verarbeitet_hash_lesen(text):
    """Liest `verarbeitet_hash` aus dem Frontmatter (leer, wenn nicht gesetzt)."""
    return feld_roh(text, VERARBEITET_FELD).lower()


def setze_verarbeitet_hash(text, wert):
    """Setzt oder aktualisiert `verarbeitet_hash` im Frontmatter; legt Frontmatter an, falls keins da ist."""
    zeile = f'{VERARBEITET_FELD}: "{wert}"'
    treffer = FRONTMATTER.match(text)
    if not treffer:
        return f"---\n{zeile}\n---\n" + text
    fm = treffer.group(1)
    muster = re.compile(rf"^{VERARBEITET_FELD}\s*:.*$", re.MULTILINE)
    if muster.search(fm):
        neu_fm = muster.sub(zeile, fm, count=1)
    else:
        ende = "" if fm.endswith("\n") or not fm else "\n"
        neu_fm = f"{fm}{ende}{zeile}\n"
    rest = text[treffer.end():]
    return f"---\n{neu_fm}---\n{rest}"


def feld_roh(text, name):
    """Liest ein einzeiliges Frontmatter-Feld mit Groß- und Kleinschreibung (leer, wenn nicht vorhanden)."""
    match = FRONTMATTER.match(text)
    if not match:
        return ""
    wert = re.search(rf"^{name}\s*:\s*(.*?)\s*$", match.group(1), re.MULTILINE)
    return wert.group(1).strip("\"' ") if wert else ""


def feld(text, name):
    """Wie feld_roh, aber klein geschrieben (für Vergleiche wie type und status)."""
    return feld_roh(text, name).lower()


VISION_OFFEN_MARKER = re.compile(r"<!--\s*brain-unit:[^>]*\bstatus:\s*offen\b")
VORLAGEN_TYPEN = frozenset({"meeting", "note", "daily"})
VORLAGEN_ABSCHNITTE = ("vorbereitung", "notizen", "entscheidungen", "nächste schritte", "naechste schritte")
LEERE_AUFZAEHLUNG = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s*(?:\[\s*\])?\s*$")
KOMMENTAR_ZEILE = re.compile(r"^\s*<!--.*-->\s*$")


def ist_vision_offen(text):
    """Wahr, wenn eine Quelle noch unausgewertete visuelle Einheiten (`vision_offen` / `status: offen`) trägt."""
    return feld(text, "konvertierung") == "vision_offen" or bool(VISION_OFFEN_MARKER.search(koerper(text)))


def ist_leere_vorlage(text, rel=None):
    """Wahr für Eingangsnotizen aus einer Vorlage, deren Körper außer Überschriften noch keinen Inhalt hat."""
    if rel is not None:
        if (not rel.startswith(EINGANG_ORDNER) or not rel.lower().endswith(".md")
                or rel.endswith(" (Inhalt).md")):
            return False
    if ist_dateiimport(text) or feld(text, "herkunft") == "ki":
        return False
    zeilen = ohne_zusaetze(text).splitlines()
    ueberschriften = [z.lstrip("#").strip().casefold() for z in zeilen if z.lstrip().startswith("#")]
    hat_vorlagen_kopf = bool(FRONTMATTER.match(text)) and typ(text) in VORLAGEN_TYPEN
    hat_meeting_geruest = sum(any(a in u for a in VORLAGEN_ABSCHNITTE) for u in ueberschriften) >= 2
    if not (hat_vorlagen_kopf or hat_meeting_geruest):
        return False
    for zeile in zeilen:
        s = zeile.strip()
        if not s or s.startswith("#") or LEERE_AUFZAEHLUNG.match(zeile) or KOMMENTAR_ZEILE.match(zeile):
            continue
        return False
    return True


def unfertige_vorlagen_entnehmen(bestand, ergebnis):
    """Nimmt leere Eingangs-Vorlagen aus `quellen` heraus; liefert ihre Pfade."""
    leer = []
    for status in ("neu", "geaendert"):
        behalten = []
        for eintrag in ergebnis["quellen"][status]:
            rel = eintrag["pfad"]
            pfad = bestand.dateien.get(rel)
            if pfad is not None and ist_leere_vorlage(lies(pfad), rel):
                leer.append(rel)
            else:
                behalten.append(eintrag)
        ergebnis["quellen"][status] = behalten
    return sorted(dict.fromkeys(leer))


def ist_zurueckgestellt(vault, rel):
    """Eingangsnotiz mit `verarbeiten: nein` im Frontmatter: ihr Autor hält sie zurück, bis sie fertig ist."""
    if not rel.startswith(EINGANG_ORDNER) or not rel.endswith(".md"):
        return False
    pfad = auf_platte(vault, rel)
    return pfad.is_file() and feld(lies(pfad), "verarbeiten") in {"nein", "false", "no"}


def ist_quelle_in_bearbeitung(bestand, ziele, rel, ruhezeit_sekunden=RUHEZEIT_SEKUNDEN, eigen_geschrieben=()):
    """Wahr, wenn eine offene Markdown-Quelle gerade noch bearbeitet wird (< Ruhezeit seit Änderung).

    Ausgenommen sind Dateien, die der aktive Lauf selbst geschrieben hat, verwaltete Datei-/Seitenimporte
    (`source_hash`/`import_art: dateisync`, die atomar per Importer entstehen) sowie KI-erzeugte
    Begleitnotizen `… (Inhalt).md`, sofern deren Originaldatei nicht selbst gerade bearbeitet wird.
    """
    if not ruhezeit_sekunden or ruhezeit_sekunden <= 0 or rel in eigen_geschrieben:
        return False
    pfad = bestand.dateien.get(rel)
    if pfad is None:
        return False
    if rel.endswith(" (Inhalt).md") and rel.startswith(EINGANG_ORDNER):
        verweise = links_mit_anker(feld_roh(lies(pfad), "original"))
        if len(verweise) == 1:
            orig, kandidaten = ziele.aufloesen(verweise[0][0], rel)
            if len(kandidaten) == 1 and orig in bestand.dateien:
                return ist_frisch_geaendert(bestand.dateien[orig], ruhezeit_sekunden)
        return False
    if zone(rel) == IMPORTE and ist_dateiimport(lies(pfad)):
        return False
    return ist_frisch_geaendert(pfad, ruhezeit_sekunden)


def ist_dateiimport(text):
    return feld(text, "import_art") == "dateisync" or bool(feld_roh(text, "source_hash"))


def original_hash(text, rel):
    """Liest den vollständigen SHA-256 der Originaldatei aus einer Importnotiz."""
    wert = feld_roh(text, "source_hash").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", wert):
        raise Abbruch(f"{rel}: fehlt ein gültiger source_hash (64-stelliger SHA-256).")
    return wert


def typ(text):
    return feld(text, "type")


def seitenstatus(text):
    """Seitenstatus: `seitenstatus`, sonst das ältere `status` (Alex' Zettelkasten behält es)."""
    return feld(text, "seitenstatus") or feld(text, "status")


def koerper(text):
    """Text ohne Frontmatter."""
    return FRONTMATTER.sub("", text, count=1)


def frontmatter_bloecke(text):
    """Frontmatter als {Schlüssel: Textblock}; leer, wenn keins vorhanden."""
    treffer = FRONTMATTER.match(text)
    if not treffer:
        return {}
    bloecke, schluessel = {}, None
    for zeile in treffer.group(0).splitlines()[1:-1]:
        kopf = re.match(r"^([^\s#][^:]*):", zeile)
        if kopf:
            schluessel = kopf.group(1).strip()
            bloecke[schluessel] = [zeile]
        elif schluessel is not None:
            bloecke[schluessel].append(zeile)
    return {k: "\n".join(v) for k, v in bloecke.items()}


def ohne_wert(block):
    """Wahr, wenn ein Frontmatter-Block keinen Wert trägt (`summary:`, `summary: ""`, `people: []`)."""
    zeilen = block.split("\n")
    kopf = zeilen[0].split(":", 1)[1].strip()
    roh = kopf if kopf.startswith(("'", '"')) else kopf.split("#", 1)[0].strip()
    leer = (not roh or roh.lower() in {"null", "~", "[]"}
            or bool(re.fullmatch(r"""(?:"\s*"|'\s*')\s*(?:#.*)?""", kopf))
            or roh in {"|", ">", "|-", ">-", "|+", ">+"})
    return leer and not any(z.strip() and not z.lstrip().startswith("#") for z in zeilen[1:])


def leere_aliasliste(block):
    return bool(re.fullmatch(r"aliases\s*:\s*\[\s*\]\s*(?:#.*)?", block))


def fehlende_pflichtmetadaten(text):
    fm = frontmatter_bloecke(text)
    return [name for name in ("summary", "aliases")
            if name not in fm or (ohne_wert(fm[name]) and not (name == "aliases" and leere_aliasliste(fm[name])))]


LISTENZEILE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def inhaltsbloecke(zeilen):
    """Liefert zusammenhängende Absätze und Listenpunkte; Überschriften, Tabellen und Zitat-/Kommentarblöcke nicht."""
    bloecke = []
    index = 0
    code = False
    while index < len(zeilen):
        zeile = zeilen[index]
        if zeile.lstrip().startswith("```"):
            code = not code
            index += 1
            continue
        if code or not zeile.strip() or zeile.lstrip().startswith(("#", "|", ">")):
            index += 1
            continue
        start = index
        liste = bool(LISTENZEILE.match(zeile))
        index += 1
        while index < len(zeilen) and zeilen[index].strip():
            aktuell = zeilen[index]
            if aktuell.lstrip().startswith(("```", "#", "|", ">")):
                break
            if liste and LISTENZEILE.match(aktuell):
                break
            if not liste and LISTENZEILE.match(aktuell):
                break
            index += 1
        bloecke.append((start, index, "\n".join(zeilen[start:index]), liste))
    return bloecke


def ist_externe_quelle(pfad, quelltext=""):
    """Wahr, wenn `pfad` eine externe Web-Quelle (`2 🔄 Importe/Web/`, `import_art: web` oder `herkunft: extern`) ist."""
    if pfad.startswith(WEB_IMPORTE_ORDNER):
        return True
    if not pfad.endswith(".md") or not quelltext:
        return False
    return feld(quelltext, "herkunft") == "extern" or feld(quelltext, "import_art") == "web"


def belegte_neuergaenzung(vault, rel, block, *, nur_intern=False):
    """Mindestens ein Link im Block muss eindeutig auf ein Original in `1 📥 Eingang/` oder `2 🔄 Importe/` führen."""
    verweise = links_mit_anker(block)
    if not verweise:
        return False
    dateien = dateien_in_bereichen(vault, TEAMWISSEN_BEREICHE + (EINGANG_ORDNER, IMPORTE_ORDNER))
    ziele = Linkziele(dateien)
    for ziel, _ in verweise:
        pfad, kandidaten = ziele.aufloesen(ziel, rel)
        if len(kandidaten) != 1 or not pfad or zone(pfad) is None:
            continue
        quelle = lies(dateien[pfad]) if pfad in dateien and pfad.endswith(".md") else ""
        if feld(quelle, "herkunft") == "ki":
            continue
        if nur_intern and ist_externe_quelle(pfad, quelle):
            continue
        return True
    return False


def wegweiser_zeilen_indizes(zeilen, muster):
    """Indizes aller Zeilen, die in einem Wegweiser-Abschnitt (`muster` auf Überschrift) liegen."""
    indizes, ebene = set(), None
    for idx, zeile in enumerate(zeilen):
        kopf = re.match(r"^(#{1,6})\s+(.*)$", zeile)
        if kopf and ebene is not None and len(kopf.group(1)) <= ebene:
            ebene = None
        if kopf and ebene is None and muster.search(kopf.group(2)):
            ebene = len(kopf.group(1))
            indizes.add(idx)
            continue
        if ebene is not None:
            indizes.add(idx)
    return indizes


def direkte_ergaenzung_verstoss(alle_zeilen, start, ende, vault, rel, wegweiser_indizes=()):
    """Prüft direkt geänderte oder ergänzte Zeilen im Wiki: Jeder betroffene Sachblock außerhalb von
    Wegweiser-Abschnitten braucht einen Quellenbeleg (`[[Quelle|↗]]`) auf ein Original im Eingang oder Import."""
    bloecke = [
        b for b in inhaltsbloecke(alle_zeilen)
        if b[0] < ende and b[1] > start and not all(i in wegweiser_indizes for i in range(b[0], b[1]))
    ]
    if not bloecke:
        return None
    zusammen = "\n".join(block[2] for block in bloecke)
    if not belegte_neuergaenzung(vault, rel, zusammen):
        return "Jede zusammenhängende Tatsachengruppe braucht mindestens einen Quellenbeleg (`[[Quelle|↗]]`) auf ein Original im Eingang oder Import."
    return None


def menschliche_zeilen(text):
    """Indizes geschützter Kommentar-/Zitatzeilen (`> …`, insb. `> [!kommentar]`) außerhalb von Codeblöcken."""
    mensch = set()
    code = False
    for index, zeile in enumerate(koerper(text).splitlines()):
        if zeile.lstrip().startswith("```"):
            code = not code
            continue
        if not code and zeile.lstrip().startswith(">"):
            mensch.add(index)
    return mensch
