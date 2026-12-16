"""Läufe ohne Git: Hinweis-Sperrdatei (`aktiver_lauf.json`), lokale Vorher-Snapshots und Laufprüfung."""

import contextlib
import difflib
import getpass
import json
import os
import re
import shutil
import socket
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from brain_grundlagen import (
    Abbruch, LETZTER_LAUF, SPERRE, SPERRE_GUELTIG_STUNDEN, TEAMWISSEN_BEREICHE,
    annehmen, atomar_schreiben, auf_platte, ist_geheime_datei, ist_seite, jetzt, lies, nfc, pruefsumme,
)
from brain_konfig import lade_brain_konfig
from brain_schreibregeln import BEGLEITNOTIZ_ENDUNG, teamwissen_verstoesse

MAX_LAUF_BACKUPS = 15
BACKUP_PRAEFIX = "pkm-"
BACKUP_IGNORIERTE_NAMEN = frozenset({"thumbs.db", "desktop.ini"})


def _repo_tmp():
    kandidat = Path(__file__).resolve().parents[4]
    if (
        (kandidat / ".github").is_dir()
        or (kandidat / ".claude").is_dir()
        or (kandidat / ".agents").is_dir()
        or (kandidat / ".vault-path").is_file()
    ):
        return kandidat / "tmp"
    return Path.home() / ".local" / "state" / "agentic-brain" / "tmp"


@contextlib.contextmanager
def sperre_dateilock():
    """Serialisiert lokale Schreibzugriffe paralleler Prozesse auf `aktiver_lauf.json`."""
    ordner = _repo_tmp()
    ordner.mkdir(parents=True, exist_ok=True)
    lock_pfad = ordner / "brain-sperre.lock"
    with lock_pfad.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def backup_ordner():
    """Lokaler Ordner außerhalb des Vaults für die rotierenden Vor-Lauf-ZIP-Sicherungen."""
    env = (os.environ.get("MOMENTUM_BRAIN_BACKUP_DIR") or "").strip()
    return Path(env).expanduser() if env else _repo_tmp() / "backups"


BACKUP_TEXT_ENDUNGEN = frozenset({
    ".md", ".base", ".canvas", ".json", ".yaml", ".yml", ".txt", ".csv", ".html", ".htm", ".js", ".css", ".py", ".svg",
})
BACKUP_MAX_DATEIGROESSE_MB = 25


def _backup_dateien(vault, ziel_ordner, nur_notizen=False):
    """Alle zu sichernden Dateien im Vault (ohne versteckte Ordner, Symlinks, Secrets und Sperre)."""
    vault_pfad = Path(vault).resolve()
    ausnahme = ziel_ordner.resolve()
    max_bytes = BACKUP_MAX_DATEIGROESSE_MB * 1024 * 1024
    for wurzel, ordner, namen in os.walk(vault_pfad):
        wurzel_pfad = Path(wurzel)
        ordner[:] = sorted(
            o for o in ordner
            if not o.startswith(".")
            and not (wurzel_pfad / o).is_symlink()
            and (wurzel_pfad / o).resolve() != ausnahme
        )
        for name in sorted(namen):
            if name.startswith(".") or name.lower() in BACKUP_IGNORIERTE_NAMEN:
                continue
            voll = wurzel_pfad / name
            if voll.is_symlink():
                continue
            rel = nfc(voll.relative_to(vault_pfad).as_posix())
            if rel == SPERRE or ist_geheime_datei(rel):
                continue
            if nur_notizen and os.path.splitext(name)[1].lower() not in BACKUP_TEXT_ENDUNGEN:
                continue
            try:
                if not nur_notizen and voll.stat().st_size > max_bytes:
                    continue
            except OSError:
                continue
            yield voll, rel


def sichere_vault_zip(vault, lauf_id, max_staende=MAX_LAUF_BACKUPS):
    """Sichert den Vault vor einem Lauf lokal als ZIP (macOS & Windows) und behält die letzten `max_staende`."""
    nur_notizen = bool(lade_brain_konfig(vault).get("backup_nur_notizen"))
    ordner = backup_ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    stempel = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    ziel = ordner / f"{BACKUP_PRAEFIX}{stempel}-{lauf_id}.zip"
    temporaer = ordner / f".{ziel.name}.part"
    try:
        with zipfile.ZipFile(
            temporaer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False
        ) as archiv:
            for voll, rel in _backup_dateien(vault, ordner, nur_notizen=nur_notizen):
                archiv.write(voll, arcname=rel)
        os.replace(temporaer, ziel)
    finally:
        if temporaer.exists():
            temporaer.unlink(missing_ok=True)
    vorhandene = sorted(
        p for p in ordner.glob(f"{BACKUP_PRAEFIX}*.zip") if p.is_file() and not p.is_symlink()
    )
    for veraltet in vorhandene[: max(0, len(vorhandene) - max_staende)]:
        veraltet.unlink(missing_ok=True)
    return ziel


def lauf_ablage(lauf_id):
    """Lokaler Ordner außerhalb von Sync (`<repo>/tmp/brain-lauf-<id>`) für Vorher-Kopien des Laufs."""
    return _repo_tmp() / f"brain-lauf-{lauf_id}"


def lauf_autor(vault=None):
    """Ermittelt den lokalen Ausführenden über `brain.json` (Solo) oder System-Login (über `brain.json` oder System-Login)."""
    roh = (os.environ.get("MOMENTUM_BRAIN_AUTOR") or "").strip()
    if not roh and vault is not None:
        konfig = lade_brain_konfig(vault)
        if konfig["modus"] == "solo" and len(konfig["autoren"]) == 1:
            return konfig["autoren"][0]
    roh = roh or (getpass.getuser() or "").strip()
    return roh or "unbekannt"


def letzter_lauf_info(vault):
    """Informationen zum letzten abgeschlossenen Brain-Lauf aus `letzter_lauf.json` (leer ohne Datei)."""
    pfad = auf_platte(vault, LETZTER_LAUF)
    if not pfad.is_file():
        return {}
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return daten if isinstance(daten, dict) else {}


def letzter_lauf_kurz(vault):
    """Kompakte Metadaten des letzten Laufs ohne `neue_zeilen`-Diffs (für `scan --json`)."""
    return {k: v for k, v in letzter_lauf_info(vault).items() if k != "neue_zeilen"}


def dateien_stand_snapshot(vault):
    """Aktueller Byte-Stand aller sichtbaren Markdown-Dateien im Vault für Optimistic Locking im Lauf."""
    from brain_seiten import dateien_im_vault

    return {
        rel: pruefsumme(pfad.read_bytes())
        for rel, pfad in dateien_im_vault(vault).items()
        if rel.lower().endswith(".md")
    }


def merke_vorher_stand(inhalt, rel, alt_bytes):
    """Speichert vor dem ersten Überschreiben im Lauf eine lokale Kopie unter `tmp/brain-lauf-<id>/`."""
    lauf_id = inhalt.get("lauf")
    if not lauf_id:
        return
    neu_angelegt = inhalt.setdefault("neu_angelegt", [])
    if rel in neu_angelegt:
        return
    ziel = lauf_ablage(lauf_id) / "vorher" / rel
    if ziel.is_file():
        return
    if alt_bytes is None:
        neu_angelegt.append(rel)
        return
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes(alt_bytes)


def lies_vorher_stand(ablage, rel, neu_angelegt):
    """Vorher-Inhalt einer im Lauf beschriebenen Datei als String (`""`, wenn im Lauf neu angelegt)."""
    if rel in set(neu_angelegt or ()):
        return ""
    if not ablage:
        return None
    vorher = Path(ablage) / "vorher" / rel
    return nfc(vorher.read_bytes().decode("utf-8", "replace")) if vorher.is_file() else None


def hinzugefuegte_zeilen(alt_text, neu_text):
    """Zeilen, die `neu_text` gegenüber `alt_text` netto neu einführt."""
    alt_zeilen = (alt_text or "").splitlines()
    neu_zeilen = (neu_text or "").splitlines()
    neu = []
    for art, _, _, j1, j2 in difflib.SequenceMatcher(a=alt_zeilen, b=neu_zeilen, autojunk=False).get_opcodes():
        if art in ("insert", "replace"):
            neu.extend(neu_zeilen[j1:j2])
    return neu


def sperre_alter(sperre):
    """(Alter in Stunden, Inhalt) einer vorhandenen Sperrdatei; das Alter aus `start`, sonst Dateidatum."""
    roh = sperre.read_text(encoding="utf-8", errors="replace").strip()
    try:
        inhalt = json.loads(roh)
    except ValueError:
        inhalt = {}
    if not isinstance(inhalt, dict):
        inhalt = {}
    try:
        beginn = datetime.fromisoformat(inhalt["start"])
    except (ValueError, KeyError, TypeError):
        beginn = datetime.fromtimestamp(sperre.stat().st_mtime).astimezone()
    if beginn.tzinfo is None:
        beginn = beginn.astimezone()
    stunden = (datetime.now().astimezone() - beginn).total_seconds() / 3600
    return stunden, (inhalt or roh)


def aktive_sperre_info(vault):
    """Liefert Metadaten einer aktiven Sperrdatei (< SPERRE_GUELTIG_STUNDEN), sonst None."""
    sperre = auf_platte(vault, SPERRE)
    if not sperre.is_file():
        return None
    stunden, vorhanden = sperre_alter(sperre)
    if stunden >= SPERRE_GUELTIG_STUNDEN:
        return None
    return {"stunden": round(stunden, 2), "inhalt": vorhanden}


def ist_fremde_sperre(inhalt):
    """True, wenn `inhalt` zu einem anderen Rechner (`rechner != socket.gethostname()`) gehört."""
    if not isinstance(inhalt, dict):
        return False
    fremd = (inhalt.get("rechner") or "").strip()
    return bool(fremd) and fremd != socket.gethostname()


def lies_sperre(vault):
    """Inhalt einer noch gültigen Sperrdatei (< SPERRE_GUELTIG_STUNDEN) oder None."""
    info = aktive_sperre_info(vault)
    inhalt = info["inhalt"] if info else None
    return inhalt if isinstance(inhalt, dict) else None


def pruefe_fremde_sperre(vault):
    """Bricht mit Exit 4 ab, wenn auf einem anderen Rechner ein aktiver Brain-Lauf (< 6 Std.) läuft."""
    info = aktive_sperre_info(vault)
    inhalt = info["inhalt"] if info else None
    if ist_fremde_sperre(inhalt):
        raise Abbruch(
            f"Aktiver Brain-Lauf auf fremdem Rechner {inhalt.get('rechner')!r} "
            f"(von {inhalt.get('autor', '?')}, vor {info['stunden']} Std., {SPERRE}) – nichts geschrieben.",
            4,
        )


def merke_scan_stand(vault, bestand):
    """Ergänzt im eigenen Lauf neu hinzugekommene Dateien (z. B. nach Sync-Sync) in `aktiver_lauf.json`."""
    with sperre_dateilock():
        inhalt = lies_sperre(vault)
        if inhalt is None or ist_fremde_sperre(inhalt):
            return
        stand = inhalt.setdefault("datei_stand", {})
        geschrieben = inhalt.setdefault("geschrieben", [])
        vorher_wurzel = lauf_ablage(inhalt["lauf"]) / "vorher" if inhalt.get("lauf") else None
        geaendert = False
        for rel, pfad in bestand.dateien.items():
            if not rel.lower().endswith(".md"):
                continue
            if rel not in stand:
                stand[rel] = pruefsumme(pfad.read_bytes())
                geaendert = True
            elif vorher_wurzel and (vorher_wurzel / rel).is_file() and rel not in geschrieben:
                geschrieben.append(rel)
                stand[rel] = pruefsumme(pfad.read_bytes())
                geaendert = True
        if geaendert:
            atomar_schreiben(auf_platte(vault, SPERRE),
                             (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def pruefe_sperrstand(vault, rel, ziel):
    """Prüft auf fremde Laufsperre sowie Datei-Konflikte im eigenen Lauf; liefert gelesene Datei-Bytes."""
    pruefe_fremde_sperre(vault)
    vorhanden = ziel.read_bytes() if ziel.is_file() else None
    inhalt = lies_sperre(vault)
    if inhalt is None or vorhanden is None:
        return vorhanden
    erwartet = (inhalt.get("datei_stand") or {}).get(rel)
    aktuell = pruefsumme(vorhanden)
    if erwartet is not None and aktuell != erwartet:
        raise Abbruch(
            f"Konflikt: {rel} wurde während des Laufs von anderer Seite geändert "
            f"(erwartet {erwartet}, aktuell {aktuell}). Nichts geschrieben.",
            3,
        )
    return vorhanden


def aktualisiere_sperrstand(vault, rel, daten, alt_bytes=None, freigabe=None):
    """Hält in der eigenen aktiven Lauf-Datei Schreibstand, lokale Vorher-Kopie und geschriebene Pfade fest."""
    with sperre_dateilock():
        pruefe_fremde_sperre(vault)
        inhalt = lies_sperre(vault)
        if inhalt is None:
            return
        merke_vorher_stand(inhalt, rel, alt_bytes)
        inhalt.setdefault("datei_stand", {})[rel] = pruefsumme(daten)
        geschrieben = inhalt.setdefault("geschrieben", [])
        if rel not in geschrieben:
            geschrieben.append(rel)
        if freigabe:
            inhalt.setdefault("freigegeben", {})[rel] = pruefsumme(daten)
        atomar_schreiben(auf_platte(vault, SPERRE),
                         (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def entferne_aus_sperrstand(vault, rel):
    """Entfernt einen mitumgezogenen Begleitnotiz-Pfad aus `datei_stand` und `geschrieben` der aktiven Sperre."""
    with sperre_dateilock():
        pruefe_fremde_sperre(vault)
        inhalt = lies_sperre(vault)
        if inhalt is None:
            return
        (inhalt.get("datei_stand") or {}).pop(rel, None)
        geschrieben = inhalt.get("geschrieben") or []
        if rel in geschrieben:
            geschrieben.remove(rel)
        atomar_schreiben(auf_platte(vault, SPERRE),
                         (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def eigen_geschriebene_pfade(vault):
    """Pfade, die der aktuell laufende Lauf selbst geschrieben hat und die seitdem unverändert blieben."""
    info = aktive_sperre_info(vault)
    inhalt = info["inhalt"] if info and isinstance(info.get("inhalt"), dict) else None
    if not inhalt:
        return set()
    stand = inhalt.get("datei_stand") or {}
    eigene = set()
    for rel in inhalt.get("geschrieben") or ():
        pfad = auf_platte(vault, rel)
        if rel in stand and pfad.is_file() and pruefsumme(pfad.read_bytes()) == stand[rel]:
            eigene.add(nfc(rel))
    return eigene

    """Pfade, die der aktuell laufende Lauf selbst geschrieben hat und die seitdem unverändert blieben."""
    info = aktive_sperre_info(vault)
    inhalt = info["inhalt"] if info and isinstance(info.get("inhalt"), dict) else None
    if not inhalt:
        return set()
    stand = inhalt.get("datei_stand") or {}
    eigene = set()
    for rel in inhalt.get("geschrieben") or ():
        pfad = auf_platte(vault, rel)
        if rel in stand and pfad.is_file() and pruefsumme(pfad.read_bytes()) == stand[rel]:
            eigene.add(nfc(rel))
    return eigene


def importquellen_lesen(repo_root=None):
    """Liest lokale Sync-Importquellen (`Name = Pfad`, optional `| exclude: a; b`) aus `.import-sources`."""
    wurzel = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[4]
    direkt = wurzel / ".import-sources"
    if not direkt.is_file():
        return []
    quellen = []
    for zeile in direkt.read_text(encoding="utf-8", errors="replace").splitlines():
        roh = zeile.strip()
        if not roh or roh.startswith("#"):
            continue
        optionen = [teil.strip() for teil in roh.split("|")]
        treffer = re.match(r"^(?:[-*+]\s+)?(.+?)\s*(?:=|→|->)\s*(.+?)\s*$", optionen[0])
        if not treffer:
            continue
        name = treffer.group(1).strip().strip("`\"'")
        pfad_roh = treffer.group(2).strip().strip("`\"'")
        if any(z in name or z in pfad_roh for z in ("<", ">", "…")) or not name or not pfad_roh:
            continue
        excludes = []
        for opt in optionen[1:]:
            if opt.lower().startswith("exclude:"):
                excludes.extend(x.strip().strip("`\"'") for x in opt.split(":", 1)[1].split(";") if x.strip())
        eintrag = {"name": name, "quelle": str(Path(os.path.expandvars(pfad_roh)).expanduser())}
        if excludes:
            eintrag["excludes"] = excludes
        quellen.append(eintrag)
    return quellen


def lauf_verstoesse(vault, inhalt):
    """Prüft Teamwissen-Änderungen des Laufs gegen die lokalen Vorher-Kopien."""
    dateien = inhalt.get("geschrieben") or []
    neu_angelegt = inhalt.get("neu_angelegt") or []
    freigegeben = inhalt.get("freigegeben") or {}
    ablage = lauf_ablage(inhalt["lauf"]) if inhalt.get("lauf") else None
    fehler = []
    for rel in dateien:
        if not rel.startswith(TEAMWISSEN_BEREICHE) or not rel.endswith(".md"):
            continue
        if rel.endswith(BEGLEITNOTIZ_ENDUNG):
            continue
        aktuell = auf_platte(vault, rel)
        if not aktuell.is_file():
            fehler.append(f"{rel}: Teamwissen-Datei wurde im Lauf gelöscht")
            continue
        if freigegeben.get(rel) == pruefsumme(aktuell.read_bytes()):
            continue
        alt = lies_vorher_stand(ablage, rel, neu_angelegt)
        if alt is None:
            continue
        meldungen = teamwissen_verstoesse(alt, lies(aktuell), vault, rel)
        if meldungen:
            fehler.append(f"{rel}: " + "; ".join(meldungen))
    return fehler


def sperre_anlegen(sperre, daten, force):
    """Legt die Hinweis-Sperrdatei an oder übernimmt eine abgelaufene Sperre; jüngere brechen mit Exit 4 ab."""
    sperre.parent.mkdir(parents=True, exist_ok=True)
    if sperre.is_file() and not force:
        stunden, vorhanden = sperre_alter(sperre)
        if stunden < SPERRE_GUELTIG_STUNDEN:
            raise Abbruch(
                f"Aktiver Lauf von vor {stunden:.1f} Stunden ({SPERRE}):\n{vorhanden}\n"
                "Läuft schon eine Verarbeitung auf diesem oder einem anderen Rechner? Kurz im Team abstimmen. "
                "Nur wenn sicher kein Lauf mehr läuft: lauf-start --force.",
                4,
            )
        print(f"Hinweis: Abgelaufene Sperrdatei von vor {stunden:.0f} Stunden übernommen (liegen gebliebener Lauf "
              f"{vorhanden.get('lauf', '?') if isinstance(vorhanden, dict) else '?'}). Im Bericht unter „Technik“ nennen.")
        force = True
    if force:
        atomar_schreiben(sperre, daten)
    else:
        try:
            handle = os.open(sperre, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            raise Abbruch(f"Sperrdatei ist eben entstanden ({SPERRE}); läuft ein zweiter Lauf?", 4)
        with os.fdopen(handle, "wb") as ausgabe:
            ausgabe.write(daten)


def befehl_lauf_start(vault, force, lauf_id_erwartet=None):
    """Startet einen Lauf (ohne Git): schreibt Hinweis-Sperre mit Lauf-ID, Rechner, Autor und Datei-Prüfsummen."""
    del lauf_id_erwartet
    sperre = auf_platte(vault, SPERRE)
    zeit = jetzt()
    lauf_id = uuid.uuid4().hex[:12]
    autor = lauf_autor(vault)
    rechner = socket.gethostname()
    inhalt = {
        "lauf": lauf_id,
        "start": zeit,
        "autor": autor,
        "rechner": rechner,
        "geschrieben": [],
        "neu_angelegt": [],
    }
    sperre_anlegen(sperre, (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), force)
    erfolgreich = False
    try:
        ablage = lauf_ablage(lauf_id)
        shutil.rmtree(ablage, ignore_errors=True)
        ablage.mkdir(parents=True, exist_ok=True)
        backup_pfad = sichere_vault_zip(vault, lauf_id)
        inhalt["backup_zip"] = str(backup_pfad)
        inhalt["datei_stand"] = dateien_stand_snapshot(vault)
        atomar_schreiben(sperre, (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        erfolgreich = True
    finally:
        if not erfolgreich:
            sperre.unlink(missing_ok=True)
    print(f"Lauf gestartet: {zeit}, Kennung {lauf_id}, Autor {autor}, Rechner {rechner} ({SPERRE} angelegt)")
    print(f"Backup (ZIP): {backup_pfad}")
    return 0


def befehl_lauf_ende(vault, erwartete_lauf_id=None):
    """Prüft die Lauf-Änderungen, verifiziert die eigene Lauf-ID, schreibt `letzter_lauf.json` und räumt auf."""
    sperre = auf_platte(vault, SPERRE)
    if not sperre.is_file():
        raise Abbruch("Keine aktive Lauf-Datei vorhanden – wurde lauf-start ausgeführt?")
    try:
        inhalt = json.loads(sperre.read_text(encoding="utf-8"))
    except ValueError:
        inhalt = {}
    aktuelle_id = inhalt.get("lauf")
    if erwartete_lauf_id and aktuelle_id != erwartete_lauf_id:
        raise Abbruch(
            f"Konflikt beim Lauf-Ende: {SPERRE} gehört inzwischen zu Lauf {aktuelle_id!r} "
            f"(von {inhalt.get('autor', '?')} auf {inhalt.get('rechner', '?')}), erwartet war {erwartete_lauf_id!r}. "
            "Möglicher Parallel-Lauf über Sync – Sperrdatei bleibt zur Prüfung erhalten.",
            4,
        )
    verstosse = lauf_verstoesse(vault, inhalt)
    if verstosse:
        raise Abbruch("Lauf-Prüfung fehlgeschlagen; Lauf bleibt offen:\n- " + "\n- ".join(verstosse))

    zeit = jetzt()
    geschrieben = list(inhalt.get("geschrieben") or [])
    neu_angelegt = list(inhalt.get("neu_angelegt") or [])
    ablage = lauf_ablage(aktuelle_id) if aktuelle_id else None
    lauf_zeilen_map = {}
    for rel in geschrieben:
        if not ist_seite(rel) or rel.endswith(BEGLEITNOTIZ_ENDUNG):
            continue
        aktuell = auf_platte(vault, rel)
        if not aktuell.is_file() or not rel.endswith(".md"):
            continue
        alt = lies_vorher_stand(ablage, rel, neu_angelegt)
        if alt is not None:
            lauf_zeilen_map[rel] = hinzugefuegte_zeilen(annehmen(alt), annehmen(lies(aktuell)))

    letzter = {
        "lauf": aktuelle_id,
        "start": inhalt.get("start"),
        "zeit": zeit,
        "autor": inhalt.get("autor"),
        "rechner": inhalt.get("rechner"),
        "backup_zip": inhalt.get("backup_zip"),
        "geschrieben": geschrieben,
        "neue_pfade": [p for p in neu_angelegt if auf_platte(vault, p).is_file()],
        "neue_zeilen": lauf_zeilen_map,
    }
    letzter_pfad = auf_platte(vault, LETZTER_LAUF)
    letzter_pfad.parent.mkdir(parents=True, exist_ok=True)
    atomar_schreiben(letzter_pfad, (json.dumps(letzter, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    from brain_auswertung import seitenindex_schreiben
    from brain_quellen_bewegung import aktualisiere_quellenregister_bewahrend

    _, index_eintraege = seitenindex_schreiben(vault)
    _, quellen_anzahl = aktualisiere_quellenregister_bewahrend(vault)
    sperre.unlink(missing_ok=True)
    if ablage and ablage.exists():
        shutil.rmtree(ablage, ignore_errors=True)
    print(f"Lauf beendet: {zeit}, Kennung {aktuelle_id} ({len(geschrieben)} Datei(en) geschrieben, "
          f"seitenindex.txt: {len(index_eintraege)} Einträge, quellenregister.json: {quellen_anzahl} Quellen)")
    return 0
