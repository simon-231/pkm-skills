#!/usr/bin/env python3
"""Konvertiert eine Eingangsdatei lesend für eine spätere Begleitnotiz."""

import argparse
import json
import re
import sys
from pathlib import Path
from zipfile import BadZipFile

from import_sync import ImportErrorMessage, convert, convert_xlsx
from verarbeitung import (
    BILD_FORMATE, DOKUMENT_FORMATE, datei_sha256, ist_geheime_datei, jetzt, loese_vault_datei_auf, nfc, standard_vault,
)


DATEIARTEN = {
    ".pptx": "powerpoint",
    ".docx": "word",
    ".pdf": "pdf",
    ".eml": "email",
    ".msg": "email",
}


class Konflikt(Exception):
    pass


def _standard_konvertierung(pfad):
    endung = Path(pfad).suffix.lower()
    if endung == ".xlsx":
        return "xlsx"
    if endung == ".eml":
        return "eml"
    if endung == ".pdf":
        return "pdfium"
    return "markitdown"


def baue_begleitnotiz(pfad, inhalt, source_hash, summary="", konvertierung=None):
    """Baut ein vollständiges Begleitnotiz-Gerüst inkl. Frontmatter, original, source_hash und konvertierung."""
    pfad = Path(pfad)
    zeit = jetzt()
    datum = zeit[:10]
    dateiname = nfc(pfad.name)
    titel = nfc(pfad.stem)
    dateiart = DATEIARTEN.get(pfad.suffix.lower())
    methode = konvertierung or _standard_konvertierung(pfad)
    kopf = ["---", "type: resource"]
    if dateiart:
        kopf.append(f"dateiart: {dateiart}")
    kopf.extend([
        f"original: {json.dumps(f'[[{dateiname}]]', ensure_ascii=False)}",
        f'source_hash: "{source_hash}"',
        f"konvertierung: {methode}",
        f'created: "{zeit}"',
        "updated:",
        f'  - "[[{datum}]]"',
        f"summary: {json.dumps(summary, ensure_ascii=False)}",
        "---",
        f"# {titel}",
        "",
        f"**Original:** [[{dateiname}]]",
        "",
        "## Wiedergabe",
        "",
        inhalt.rstrip(),
    ])
    return "\n".join(kopf)


def _pruefe_visuelle_weiche(pfad, nur_text):
    endung = pfad.suffix.lower()
    if endung in BILD_FORMATE:
        raise ImportErrorMessage(
            "Bilddateien bitte mit visuell_zu_markdown.py plan auswerten (Bildbeschreibung + Text)."
        )
    if nur_text:
        return
    if endung == ".pptx":
        raise ImportErrorMessage(
            "PowerPoint-Dateien (.pptx) bitte mit visuell_zu_markdown.py plan auswerten "
            "(Bildbeschreibung + Folien-Hashes; Notanker: --nur-text)."
        )
    if endung == ".pdf":
        from konvertierung_sandbox import SandboxError, run_visuell_worker

        try:
            analyse = run_visuell_worker(pfad)
        except SandboxError as fehler:
            raise ImportErrorMessage(str(fehler)) from fehler
        if any(e["art"] == "vision" for e in analyse["einheiten"]):
            raise ImportErrorMessage(
                "PDF enthält visuelle Seiten/Folien; bitte mit visuell_zu_markdown.py plan auswerten "
                "(Bildbeschreibung + Seiten-Hashes; Notanker: --nur-text)."
            )


def umwandeln(pfad, erwartet=None, *, nur_text=False, vault=None):
    pfad = Path(loese_vault_datei_auf(pfad, vault))
    rel = nfc(pfad.as_posix())
    if ist_geheime_datei(rel):
        raise ImportErrorMessage(".env-Dateien, Schlüssel und Zertifikate werden nicht geöffnet.")
    if pfad.is_symlink() or not pfad.is_file():
        raise ImportErrorMessage("Die Quelle ist keine reguläre Datei oder ein symbolischer Link.")
    if pfad.suffix.lower() in BILD_FORMATE:
        raise ImportErrorMessage(
            "Bilddateien bitte mit visuell_zu_markdown.py plan auswerten (Bildbeschreibung + Text)."
        )
    if pfad.suffix.lower() not in DOKUMENT_FORMATE:
        raise ImportErrorMessage(f"Dateiformat nicht unterstützt: {pfad.suffix or '(ohne Endung)'}")
    if erwartet is not None and not re.fullmatch(r"[0-9a-f]{64}", erwartet):
        raise ImportErrorMessage("--erwartet braucht den vollständigen SHA-256 aus dem Scan.")
    source_hash = datei_sha256(pfad)
    if erwartet is not None and source_hash != erwartet:
        raise Konflikt("Die Quelle hat sich seit dem Scan geändert; erneut scannen.")
    _pruefe_visuelle_weiche(pfad, nur_text)

    if pfad.suffix.lower() == ".xlsx":
        inhalt = convert_xlsx(pfad, data_only=False)
        werte = convert_xlsx(pfad)
        if inhalt != werte:
            inhalt = (
                "## Zellinhalte und Formeln\n\n" + inhalt
                + "\n\n## Gespeicherte Ergebniswerte\n\n" + werte
                + "\n\n*(Ergebniswerte können fehlen oder veraltet sein; Formeln werden nicht neu berechnet.)*"
            )
        inhalt += "\n\n*(Diagramme, Bilder und Formatierungen sind nicht vollständig erfasst.)*"
    else:
        inhalt = convert(pfad)
    if not inhalt.strip():
        raise ImportErrorMessage("Der Konverter hat keinen Text erzeugt; die Datei bleibt unverarbeitet.")
    if datei_sha256(pfad) != source_hash:
        raise Konflikt("Die Quelle hat sich während der Konvertierung geändert; nichts ausgegeben.")
    return inhalt, source_hash


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datei", type=Path, help="Quelldatei aus dem Scan")
    parser.add_argument("--erwartet", help="vollständiger SHA-256 der Quelle aus dem Scan")
    parser.add_argument("-o", "--ausgabe", type=Path, help="neue temporäre Markdown-Datei; niemals überschreiben")
    parser.add_argument("--begleitnotiz", action="store_true",
                        help="direkt als vollständiges Begleitnotiz-Gerüst (type: resource, original, source_hash) ausgeben")
    parser.add_argument("--summary", default="", help="optionale Kurzfassung für --begleitnotiz")
    parser.add_argument("--nur-text", action="store_true",
                        help="Notanker: erzwingt reine Textkonvertierung auch bei .pptx oder Bild-PDFs")
    parser.add_argument("--vault", type=Path, default=standard_vault(),
                        help="Vault-Pfad für relative Pfade aus scan --json")
    parser.add_argument("--lokal-erlauben", action="store_true",
                        help="nur nach ausdrücklicher Zustimmung: lokal ohne Sandbox umwandeln, falls sie nicht startet")
    args = parser.parse_args(argv)
    if args.lokal_erlauben:
        from konvertierung_sandbox import lokal_erlauben

        lokal_erlauben()
    try:
        erwartet = args.erwartet.lower() if args.erwartet is not None else None
        quelldatei = loese_vault_datei_auf(args.datei, args.vault)
        inhalt, source_hash = umwandeln(quelldatei, erwartet, nur_text=args.nur_text, vault=args.vault)
        ausgabetext = baue_begleitnotiz(quelldatei, inhalt, source_hash, args.summary) if args.begleitnotiz else inhalt
        if args.ausgabe:
            with args.ausgabe.open("x", encoding="utf-8", newline="\n") as ausgabe:
                ausgabe.write(ausgabetext.rstrip() + "\n")
        else:
            print(ausgabetext)
        print(f"Original-SHA-256: {source_hash}", file=sys.stderr)
        return 0
    except Konflikt as fehler:
        print(f"Konflikt: {fehler}", file=sys.stderr)
        return 3
    except (ImportErrorMessage, OSError, UnicodeError, BadZipFile) as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
