"""Grundlagen des Brain-Werkzeugs: Konstanten, Pfade, Register, Links und Vorschläge (CriticMarkup)."""

import hashlib
import json
import os
import posixpath
import re
import stat
import tempfile
import time
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote


def nfc(text):
    return unicodedata.normalize("NFC", text)


EINGANG_ORDNER = nfc("1 📥 Eingang/")
# Importe: Quellen, deren Text allein ein Import schreibt (etwa ein gespiegelter Sync-Ordner); die KI setzt nur die Notizkarte.
IMPORTE_ORDNER = nfc("2 🔄 Importe/")
WIKI_ORDNER = nfc("3 📖 Wiki/")
UNSERE_THEMEN_ORDNER = WIKI_ORDNER + nfc("🎯 Unsere Themen/")
FUNDSTUECKE_ORDNER = WIKI_ORDNER + nfc("💎 Fundstücke/")
ARBEITSRAUM_ORDNER = nfc("4 🛠️ Arbeitsraum/")
VORHABEN_ORDNER = ARBEITSRAUM_ORDNER
IDEEN_ORDNER = WIKI_ORDNER + nfc("🌱 Ideen/")
WEB_IMPORTE_ORDNER = IMPORTE_ORDNER + "Web/"
TEAMWISSEN_BEREICHE = (ARBEITSRAUM_ORDNER, WIKI_ORDNER)
OUTPUTS_ORDNER = nfc("5 📤 KI-Outputs/")
INSIGHTS_ORDNER = OUTPUTS_ORDNER + nfc("💡 KI-Insights/")
BERICHTE_ORDNER = OUTPUTS_ORDNER + nfc("📰 Berichte/")
CHANGELOGS = BERICHTE_ORDNER
GETEILT_ORDNER = nfc("6 🤝 Geteilte Ergebnisse/")
ZETTELKASTEN_ORDNER = nfc("7 🗃️ Zettelkasten/")  # optionaler Zettelkasten-Bereich
SYSTEM_ORDNER = nfc("9 ⚙️ System/")
ERKENNTNISINTERESSEN = SYSTEM_ORDNER + "Erkenntnisinteressen.md"
VERARBEITUNG = SYSTEM_ORDNER + "Verarbeitung"
SEITENINDEX_DATEI = "seitenindex.txt"
INDEX_BEREICHE = TEAMWISSEN_BEREICHE + (GETEILT_ORDNER, ZETTELKASTEN_ORDNER, OUTPUTS_ORDNER, EINGANG_ORDNER, IMPORTE_ORDNER)
SPERRE = VERARBEITUNG + "/aktiver_lauf.json"
LETZTER_LAUF = VERARBEITUNG + "/letzter_lauf.json"
QUELLENREGISTER = VERARBEITUNG + "/quellenregister.json"
SPERRE_GUELTIG_STUNDEN = 6
RUHEZEIT_MINUTEN = 15  # Schutz vor Verarbeitung gerade noch bearbeiteter Dateien im Eingang
RUHEZEIT_SEKUNDEN = RUHEZEIT_MINUTEN * 60
IMPORT_RUHEZEIT_MINUTEN = 60  # längere Ruhezeit für Sync-Quelldateien (Office-Decks im Aufbau)
IMPORT_RUHEZEIT_SEKUNDEN = IMPORT_RUHEZEIT_MINUTEN * 60
SEITEN_ORDNER = TEAMWISSEN_BEREICHE + (INSIGHTS_ORDNER,)
VERWALTUNG = {"AGENTS.md"}
INSIGHT_STATUS = {"vermutung", "bestätigt", "verworfen"}
MINDEST_ORIGINALE = 2  # unterschiedliche Originale je Insight
DOPPELT_MINDESTWOERTER = 5  # ab dieser Länge gilt ein mehrfach genutztes Zitat als doppelter Beleg
NUR_MENSCHEN_STATUS = {"bestätigt", "verworfen"}
VORSCHLAG_STATUS = "vorschlag"
# Gesperrt (nur mit --freigabe) ist nur das Hauptarchiv; lokale _Archiv/-Ordner (etwa das Projektarchiv) sind normaler Bestand.
HAUPTARCHIV = nfc("8 📂 Archiv")

QUELLE, IMPORTE = "quelle", "importe"
GRUPPEN = {QUELLE: "quellen", IMPORTE: "importe"}
STATUS_TEXT = {
    "neu": "neu", "geaendert": "geändert", "geloescht": "gelöscht",
    "aktuell": "aktuell", "ungeprueft": "ungeprüft",
}
DOKUMENT_FORMATE = frozenset({".pdf", ".docx", ".pptx", ".xlsx", ".eml", ".msg", ".txt", ".csv", ".html", ".htm"})
BILD_FORMATE = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg"})
GEHEIME_DATEIENDUNGEN = frozenset({
    ".env", ".pem", ".key", ".p12", ".pfx", ".p7b", ".p7c", ".cer", ".crt", ".der", ".jks", ".keystore", ".kdbx",
})
ANHANG_STATUS_TEXT = {
    "fehlt": "Begleitnotiz fehlt",
    "geaendert": "Original seit der Begleitnotiz geändert",
    "ohne_hash": "Originalstand der vorhandenen Begleitnotiz unbekannt",
    "ungueltiger_hash": "Ungültiger source_hash in der Begleitnotiz",
    "konflikt": "Begleitnotiz ist belegt oder mehrdeutig",
    "nicht_unterstuetzt": "Dateiformat nicht automatisch unterstützt",
    "transkript": "Besprechungstranskript benötigt eine Zusammenfassung",
}


class Abbruch(Exception):
    """Fachlicher Abbruch mit Meldung und Exit-Code."""

    def __init__(self, meldung, code=2):
        super().__init__(meldung)
        self.code = code


VERARBEITET_FELD = "verarbeitet_hash"


def pruefsumme(daten):
    """Erste 16 Hex-Zeichen von SHA-256 über die Datei-Bytes."""
    return hashlib.sha256(daten).hexdigest()[:16]


def datei_sha256(pfad):
    """Vollständiger SHA-256 einer Datei, ohne sie ganz in den Speicher zu laden."""
    digest = hashlib.sha256()
    with Path(pfad).open("rb") as datei:
        for block in iter(lambda: datei.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ist_geheime_datei(rel):
    name = posixpath.basename(rel).casefold()
    return (name == ".env" or name.startswith(".env.") or name.endswith(".env") or ".env." in name
            or posixpath.splitext(name)[1] in GEHEIME_DATEIENDUNGEN)


def jetzt():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ist_frisch_geaendert(pfad, ruhezeit_sekunden=RUHEZEIT_SEKUNDEN, jetzt_ts=None):
    """Wahr, wenn `pfad` vor weniger als `ruhezeit_sekunden` zuletzt geändert wurde."""
    if not ruhezeit_sekunden or ruhezeit_sekunden <= 0:
        return False
    stempel = time.time() if jetzt_ts is None else jetzt_ts
    try:
        alter = stempel - Path(pfad).stat().st_mtime
    except OSError:
        return False
    return alter < ruhezeit_sekunden


def versteckt(rel):
    return any(t.startswith(".") for t in rel.split("/"))


def ist_archivpfad(rel):
    """Nur das Hauptarchiv 8 📂 Archiv ist gesperrt (nur mit --freigabe); _Archiv/-Ordner im Teamwissen nicht."""
    return rel.split("/")[0] == HAUPTARCHIV


def zone(rel):
    """Quellen-Zone eines Vault-Pfads (NFC, mit /): QUELLE (Eingang), IMPORTE oder None."""
    if not rel.lower().endswith(".md") or versteckt(rel) or ist_archivpfad(rel):
        return None
    if rel.startswith(IMPORTE_ORDNER):
        return IMPORTE
    if rel.startswith(EINGANG_ORDNER):
        return QUELLE
    return None


def erfasst(rel):
    """Wahr, wenn die Datei eine erfasste Quelle ist (Eingang oder Importe)."""
    return zone(rel) is not None


def ist_seite(rel):
    """Seite in Teamwissen oder Insights (ohne Verwaltungsdateien)."""
    return (rel.lower().endswith(".md") and rel.startswith(SEITEN_ORDNER) and not versteckt(rel)
            and rel.rsplit("/", 1)[-1] not in VERWALTUNG)


def auf_platte(vault, rel):
    """Findet den Pfad auf der Platte zu einem NFC-Pfad, auch wenn er dort NFD heißt."""
    aktuell = Path(vault)
    teile = rel.split("/")
    for index, teil in enumerate(teile):
        try:
            namen = os.listdir(aktuell)
        except OSError:
            return aktuell.joinpath(*teile[index:])
        treffer = teil if teil in namen else next((n for n in namen if nfc(n) == teil), None)
        if treffer is None:
            return aktuell.joinpath(*teile[index:])
        aktuell = aktuell / treffer
    return aktuell


def vault_pfad(vault, angabe):
    """Wandelt eine Pfadangabe (ab Vault-Wurzel oder absolut) in einen NFC-Vault-Pfad mit `/` um."""
    angabe = str(angabe)
    if os.path.isabs(angabe) or Path(angabe).is_absolute():
        voll = nfc(os.path.join(os.path.realpath(os.path.dirname(angabe)), os.path.basename(angabe))).replace("\\", "/")
        wurzel = nfc(os.path.realpath(vault)).replace("\\", "/").rstrip("/") + "/"
        passt = voll.lower().startswith(wurzel.lower()) if os.name == "nt" else voll.startswith(wurzel)
        if not passt:
            raise Abbruch(f"Pfad liegt außerhalb des Vaults: {angabe}")
        rel = voll[len(wurzel):]
    else:
        rel = nfc(angabe.replace("\\", "/").replace(os.sep, "/"))
    rel = posixpath.normpath(rel)
    if rel in ("", ".", "..") or rel.startswith("../"):
        raise Abbruch(f"Ungültiger Pfad im Vault: {angabe}")
    return rel


def loese_vault_datei_auf(angabe, vault=None):
    """Löst relative Vault-Pfade (z. B. aus `scan --json`) über `vault` auf, falls lokal nicht vorhanden."""
    if angabe is None:
        return None
    pfad = Path(angabe)
    if pfad.is_absolute() or pfad.exists() or pfad.is_symlink() or vault is None:
        return pfad
    try:
        rel = vault_pfad(vault, angabe)
    except Abbruch:
        return pfad
    kandidat = auf_platte(vault, rel)
    return kandidat if (kandidat.exists() or kandidat.is_symlink()) else pfad


def lies(pfad):
    return nfc(Path(pfad).read_bytes().decode("utf-8", "replace"))


def _umask():
    maske = os.umask(0)
    os.umask(maske)
    return maske


def atomar_schreiben(ziel, daten, nur_neu=False, pruefung=None):
    """Schreibt über eine temporäre Datei im selben Ordner (ohne .tmp/.lock für Sync) und tauscht sie in einem Schritt aus."""
    ziel = Path(ziel)
    modus = stat.S_IMODE(os.stat(ziel).st_mode) if ziel.is_file() else 0o666 & ~_umask()
    handle, temporaer = tempfile.mkstemp(dir=ziel.parent, prefix=".verarbeitung-", suffix=".part")
    try:
        with os.fdopen(handle, "wb") as ausgabe:
            ausgabe.write(daten)
            ausgabe.flush()
            os.fsync(ausgabe.fileno())
        os.chmod(temporaer, modus)
        if pruefung:
            pruefung()
        if nur_neu:
            try:
                os.link(temporaer, ziel)
            except FileExistsError:
                raise Abbruch(f"Konflikt: {ziel.name} ist inzwischen entstanden. Nichts geschrieben.", 3)
            except OSError:
                if os.path.lexists(ziel):
                    raise Abbruch(f"Konflikt: {ziel.name} ist inzwischen entstanden. Nichts geschrieben.", 3)
                os.replace(temporaer, ziel)
        else:
            os.replace(temporaer, ziel)
    finally:
        if os.path.lexists(temporaer):
            os.unlink(temporaer)


ZAUN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ZAUN_ENDE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*\r?$")
INLINE_CODE = re.compile(r"(`+).+?\1")
WIKILINK = re.compile(r"!?\[\[([^\[\]\n]+?)\]\]")
MARKDOWN_LINK = re.compile(
    r"!?\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\(\s*(<[^<>\n]*>|(?:[^\s()]|\([^\s()]*\))+)"
    r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'))?\s*\)"
)
SCHEMA = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.\-]*:|//)")


def ohne_code(text):
    """Ersetzt Code-Blöcke und Inline-Code durch Leerraum."""
    ausgabe, zaun = [], None
    for zeile in text.split("\n"):
        oeffnung = ZAUN.match(zeile)
        if zaun is None:
            if oeffnung:
                zaun = oeffnung.group(1)
                ausgabe.append("")
            else:
                ausgabe.append(zeile)
            continue
        ende = ZAUN_ENDE.match(zeile)
        if ende and ende.group(1)[0] == zaun[0] and len(ende.group(1)) >= len(zaun):
            zaun = None
        ausgabe.append("")
    return INLINE_CODE.sub(" ", "\n".join(ausgabe))


KRITIK = re.compile(
    r"(?:\{\+\+([\s\S]*?)\+\+\}|\{--([\s\S]*?)--\}|\{~~([\s\S]*?)~>([\s\S]*?)~~\})"
    r"(?:[ \t]?\{>>([\s\S]*?)<<\})?"
)
LEER = "\x01"


def _code_schuetzen(text):
    """Ersetzt Code-Blöcke und Inline-Code durch Platzhalter (wie das Plugin: dort gelten keine
    Vorschläge); liefert (Text, Wiederherstellung)."""
    ablage = []

    def merke(inhalt):
        ablage.append(inhalt)
        return f"\x00{len(ablage) - 1}\x00"

    zeilen, block, zaun = [], [], None
    for zeile in text.split("\n"):
        if zaun is None:
            oeffnung = ZAUN.match(zeile)
            if oeffnung:
                zaun, block = oeffnung.group(1), [zeile]
            else:
                zeilen.append(INLINE_CODE.sub(lambda m: merke(m.group(0)), zeile))
            continue
        block.append(zeile)
        ende = ZAUN_ENDE.match(zeile)
        if ende and ende.group(1)[0] == zaun[0] and len(ende.group(1)) >= len(zaun):
            zeilen.append(merke("\n".join(block)))
            zaun, block = None, []
    if block:
        zeilen.append(merke("\n".join(block)))

    def zurueck(geschuetzt):
        return re.sub(r"\x00(\d+)\x00", lambda m: ablage[int(m.group(1))], geschuetzt)

    return "\n".join(zeilen), zurueck


def _kritik_aufloesen(text, annehmen, kommentare_behalten=False):
    geschuetzt, zurueck = _code_schuetzen(text)

    def ersetze(treffer):
        einfuegen, loeschen, alt, neu = treffer.group(1, 2, 3, 4)
        if einfuegen is not None:
            ergebnis = einfuegen if annehmen else ""
        elif loeschen is not None:
            ergebnis = "" if annehmen else loeschen
        else:
            ergebnis = neu if annehmen else alt
        kommentar = treffer.group(5) if kommentare_behalten else None
        return (ergebnis + (f" ({kommentar})" if kommentar else "")) or LEER

    aufgeloest = KRITIK.sub(ersetze, geschuetzt)
    # Eine Zeile, die nur aus Vorschlägen bestand und dabei leer wird, verschwindet samt Zeilenumbruch.
    aufgeloest = re.sub(r"^[ \t\x01]*\x01[ \t\x01]*(?:\n|\Z)", "", aufgeloest, flags=re.MULTILINE)
    return zurueck(aufgeloest.replace(LEER, ""))


def ablehnen(text):
    """Text, wie er nach „Alle ablehnen“ aussähe: bisherige Fassung ohne offene Vorschläge."""
    return _kritik_aufloesen(text, annehmen=False)


def annehmen(text, kommentare_behalten=False):
    """Text, wie er nach „Alle annehmen“ aussähe; mit kommentare_behalten bleibt die Begründung
    (etwa der Quellenlink) als Text stehen."""
    return _kritik_aufloesen(text, annehmen=True, kommentare_behalten=kommentare_behalten)


def anzahl_vorschlaege(text):
    """Offene CriticMarkup-Vorschläge außerhalb von Code."""
    return len(KRITIK.findall(_code_schuetzen(text)[0]))


PFAD_DATUM = re.compile(r"(?<!\d)(\d{4})[-_](\d{2})[-_](\d{2})(?!\d)")


def pfad_datum(rel):
    """Datum `YYYY-MM-DD` aus dem Dateinamen oder einem Ordner des Pfads (auch `YYYY_MM_DD`); None ohne."""
    for teil in reversed(rel.split("/")):
        treffer = PFAD_DATUM.search(teil)
        if treffer:
            return "-".join(treffer.groups())
    return None


def im_filter(rel, ordner=None, von=None, bis=None):
    """Wahr, wenn der Pfad unter einem der Ordner liegt (leer: alle) und sein Datum im Zeitraum.
    Mit Zeitraum fallen Pfade ohne Datum heraus."""
    if ordner and not any(rel.startswith(o) for o in ordner):
        return False
    if von or bis:
        datum = pfad_datum(rel)
        if datum is None or (von and datum < von) or (bis and datum > bis):
            return False
    return True


def filter_ordner(vault, angaben):
    """Ordnerangaben als NFC-Präfixe mit abschließendem Schrägstrich."""
    return [vault_pfad(vault, a).rstrip("/") + "/" for a in angaben or [] if a.strip() not in ("", ".", "./")]


def links_mit_anker(text):
    """Liefert (Linkziel, Überschrift oder Block) je Link, ohne Alias; Anker leer, wenn keiner."""
    text = ohne_code(text)
    paare = []
    for treffer in WIKILINK.finditer(text):
        ziel, _, anker = treffer.group(1).replace("\\|", "|").split("|", 1)[0].partition("#")
        if ziel.strip():
            paare.append((ziel.strip(), anker.strip()))
    for treffer in MARKDOWN_LINK.finditer(text):
        ziel = treffer.group(1).strip()
        if ziel.startswith("<") and ziel.endswith(">"):
            ziel = ziel[1:-1].strip()
        if not ziel or SCHEMA.match(ziel):
            continue
        ziel, _, anker = ziel.partition("#")
        if unquote(ziel).strip():
            paare.append((unquote(ziel).strip(), unquote(anker).strip()))
    return list(dict.fromkeys((nfc(z), nfc(a)) for z, a in paare))


def links(text):
    """Liefert die Linkziele (ohne Alias, Überschrift, Block) einer Notiz, ohne Dubletten."""
    return list(dict.fromkeys(ziel for ziel, _ in links_mit_anker(text)))


def _ziel_rang(pfad):
    if ist_archivpfad(pfad):
        return 2
    if pfad.startswith((EINGANG_ORDNER, IMPORTE_ORDNER) + TEAMWISSEN_BEREICHE):
        return 0
    return 1


class Linkziele:
    """Löst Links wie Obsidian auf: Vault-Pfad, relativ zur Datei, dann (Teil-)Pfad per Suffix."""

    def __init__(self, pfade):
        self.klein = {}
        self.nach_name = defaultdict(list)
        for pfad in sorted(pfade):
            self.klein.setdefault(pfad.lower(), pfad)
            self.nach_name[pfad.rsplit("/", 1)[-1].lower()].append(pfad)

    def aufloesen(self, ziel, von):
        """Gibt (Pfad oder None, Kandidaten) zurück; mehr als ein Kandidat heißt mehrdeutig."""
        ziel = nfc(ziel).strip()
        absolut = ziel.startswith("/")
        ziel = ziel.lstrip("/")
        if not ziel:
            return None, []
        varianten = [ziel] if ziel.lower().endswith(".md") else [ziel + ".md", ziel]
        for variante in varianten:
            treffer = self.klein.get(posixpath.normpath(variante).lower())
            if treffer:
                return treffer, [treffer]
        if not absolut:
            ordner = posixpath.dirname(von)
            for variante in varianten:
                relativ = posixpath.normpath(posixpath.join(ordner, variante))
                if relativ != ".." and not relativ.startswith("../"):
                    treffer = self.klein.get(relativ.lower())
                    if treffer:
                        return treffer, [treffer]
        for variante in varianten:
            suffix = posixpath.normpath(variante).lower()
            if suffix.startswith("../") or suffix == "..":
                continue
            kandidaten = [
                p for p in self.nach_name.get(suffix.rsplit("/", 1)[-1], [])
                if p.lower() == suffix or p.lower().endswith("/" + suffix)
            ]
            if kandidaten:
                kandidaten.sort(key=lambda p: (_ziel_rang(p), len(p), p))
                return kandidaten[0], kandidaten
        return None, []
