#!/usr/bin/env python3
"""Spiegelt freigegebene Quelldateien als Markdown nach `2 🔄 Importe/`.

Standardmäßig nur Vorschau. Erst `--apply` schreibt in den Vault; Originaldateien bleiben
unverändert an ihrem Quellort. `verarbeitet_hash` im Frontmatter wird erst durch `verarbeitung.py
erledigt` nach erfolgreicher Verarbeitung gesetzt (und bei Quelländerungen bewusst zurückgesetzt).
"""

import argparse
import codecs
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import math
import os
import re
import stat
import struct
import sys
import tempfile
import unicodedata
from pathlib import Path

SCRIPT_DIR = str(Path(__file__).resolve().parent)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from verarbeitung import (
    BILD_FORMATE, IMPORTE_ORDNER, IMPORT_RUHEZEIT_MINUTEN, IMPORT_RUHEZEIT_SEKUNDEN,
    feld_roh, frontmatter_bloecke, ist_frisch_geaendert, ist_vision_offen, koerper, lade_brain_konfig, standard_vault,
)
import konvertierung_sandbox as _konvertierung_sandbox  # noqa: F401

RASTER_BILD_FORMATE = set(BILD_FORMATE) - {".svg"}
VISUELLE_IMPORT_FORMATE = {".pdf", ".pptx"} | RASTER_BILD_FORMATE
SUPPORTED = {".docx", ".eml", ".msg", ".pdf", ".pptx", ".xlsx"} | RASTER_BILD_FORMATE
IGNORED_EXTENSIONS = {".aspx", ".url"}
IGNORED_NAMES = {".ds_store"}
PROTECTED_DIRECTORY = "Kein Download, nur zur Ansicht"
GESCHUETZTE_MARKER = []  # aus brain.json (`geschuetzte_marker`, z. B. "🔒"), gesetzt je Vault
EXCLUDED_SUBFOLDER_NAMES = frozenset({"archiv", "00 archiv", "_archiv", "alte konzepte"})
FORBIDDEN_FILENAME_CHARS = re.compile(r'[\x00-\x1f\\/:*?"<>|#^\[\]]')
DEFAULT_SOURCE_NAME = "Projekt-Ordner"
SOURCE_EXCLUSIONS = {DEFAULT_SOURCE_NAME: ("00 Archiv", "09 Material")}
SOURCE_FILE_EXCLUSIONS = {
    DEFAULT_SOURCE_NAME: (
        "01 Aktueller Stand/AI4DevOps Sammlung aller Summaries/AI4DevOps_Reporting Template.docx",
        "03 Statusberichte/Reporting Template.pptx",
    )
}


class ImportErrorMessage(Exception):
    pass


def nfc(text):
    return unicodedata.normalize("NFC", text)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def yaml_string(value):
    return json.dumps(value, ensure_ascii=False)


def raise_walk_error(error):
    raise error


def safe_relative_path(path):
    parts = Path(path).parts
    for part in parts:
        if (not part or part in {".", ".."} or FORBIDDEN_FILENAME_CHARS.search(part)
                or part.endswith((" ", "."))):
            raise ImportErrorMessage(f"Quellpfad enthält einen im Vault unzulässigen Namen: {path}")
    return Path(*(nfc(part) for part in parts))


def safe_source_name(source_name):
    if not source_name or Path(source_name).is_absolute():
        raise ImportErrorMessage("--name muss ein sichtbarer relativer Ordnerpfad sein.")
    name = safe_relative_path(source_name)
    if not name.parts or any(part.startswith(".") for part in name.parts):
        raise ImportErrorMessage("--name muss ein sichtbarer relativer Ordnerpfad sein.")
    return name.as_posix()


def skipped_component(part):
    lowered = part.casefold()
    return (part.startswith(".") or part == PROTECTED_DIRECTORY
            or any(marker in nfc(part) for marker in GESCHUETZTE_MARKER)
            or lowered == ".env" or lowered.endswith(".env") or lowered.startswith(".env."))


def source_files(source, excludes, only):
    """Listet sichtbare reguläre Dateien; Links und geschützte Ordner werden nicht verfolgt."""
    for root, dirs, names in os.walk(source, followlinks=False, onerror=raise_walk_error):
        root_path = Path(root)
        relative_root = root_path.relative_to(source)
        dirs[:] = sorted(
            name for name in dirs
            if not skipped_component(name)
            and nfc(name).casefold() not in EXCLUDED_SUBFOLDER_NAMES
            and in_scope((relative_root / name).as_posix(), None, excludes)
            and (not only or any(
                matches_path(item, (relative_root / name).as_posix())
                or matches_path((relative_root / name).as_posix(), item)
                for item in only
            ))
            and not (root_path / name).is_symlink()
        )
        for name in sorted(names):
            relative = nfc((relative_root / name).as_posix())
            path = root_path / name
            if path.is_symlink() or any(skipped_component(part) for part in Path(relative).parts):
                continue
            if name.casefold() in IGNORED_NAMES or Path(name).suffix.casefold() in IGNORED_EXTENSIONS:
                continue
            if is_excluded_subfolder(relative) or any(matches_path(relative, item) for item in excludes):
                continue
            if only and not any(relative == item or relative.startswith(item.rstrip("/") + "/") for item in only):
                continue
            yield relative, path


def note_metadata(existing_text):
    """Behält Notizkarten-Felder (`herkunft`, `summary`, …) und einen bisherigen `verarbeitet_hash`,
    damit eine geänderte Quelle als `geändert` (statt `neu`) erkannt wird, bis `erledigt` läuft."""
    blocks = frontmatter_bloecke(existing_text)
    return [
        blocks[name]
        for name in ("herkunft", "summary", "people", "topics", "updated", "verarbeitet_hash")
        if name in blocks
    ]


def output_text(source_relative, original_hash, body, existing_text="", *, konvertierung=None, source_name=None):
    raw_label = Path(source_name).name if source_name else "Projekt-Ordner"
    label = "Projekt-Ordner" if raw_label == "Projekt-Ordner" else raw_label
    fields = [
        "type: resource",
        f"author: {yaml_string(f'{label} (Import)')}",
        "import_art: dateisync",
        f"source_path: {yaml_string(source_relative)}",
        f"source_hash: {yaml_string(original_hash)}",
    ]
    if konvertierung:
        fields.append(f"konvertierung: {konvertierung}")
    fields.extend(note_metadata(existing_text))
    return "---\n" + "\n".join(fields) + "\n---\n\n" + body.rstrip() + "\n"


def target_for(vault, source_name, source_relative):
    relative = safe_relative_path(source_relative)
    target_name = safe_source_name(source_name)
    import_root = vault / IMPORTE_ORDNER
    target = import_root / target_name / Path(*relative.parts[:-1]) / (relative.name + ".md")
    root = (import_root / target_name).resolve()
    resolved = target.resolve(strict=False)
    if not root.is_relative_to(vault) or not resolved.is_relative_to(root):
        raise ImportErrorMessage(f"Zielpfad verlässt den Importordner: {source_relative}")
    current = vault
    for part in target.relative_to(vault).parts:
        current = current / part
        if current.is_symlink():
            raise ImportErrorMessage(f"Zielpfad enthält einen symbolischen Link: {current}")
    return target


def source_hash_in_note(text, target):
    fields = frontmatter_bloecke(text)
    if fields.get("import_art", "").split(":", 1)[-1].strip() != "dateisync":
        raise ImportErrorMessage(f"Vorhandene Zieldatei ist kein verwalteter Import: {target}")
    field = fields.get("source_hash", "")
    match = re.fullmatch(r'''source_hash:\s*["']?([0-9a-f]{64})["']?\s*''', field)
    if not match:
        raise ImportErrorMessage(f"Importdatei hat keinen gültigen source_hash: {target}")
    return match.group(1)


def source_path_in_note(text, target):
    fields = frontmatter_bloecke(text)
    field = fields.get("source_path", "")
    value = field.split(":", 1)[-1].strip()
    try:
        path = json.loads(value) if value.startswith('"') else value.strip("'")
    except json.JSONDecodeError as error:
        raise ImportErrorMessage(f"Importdatei hat einen ungültigen source_path: {target}") from error
    if not path or Path(path).is_absolute() or ".." in Path(path).parts:
        raise ImportErrorMessage(f"Importdatei hat einen ungültigen source_path: {target}")
    return nfc(Path(path).as_posix())


def is_excluded_subfolder(relative):
    return any(nfc(part).casefold() in EXCLUDED_SUBFOLDER_NAMES for part in Path(relative).parts[:-1])


def in_scope(relative, only, excludes):
    return (
        (not only or any(matches_path(relative, item) for item in only))
        and not any(matches_path(relative, item) for item in excludes)
        and not is_excluded_subfolder(relative)
    )


def matches_path(path, prefix):
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")


def normalize_filters(paths):
    result = set()
    for path in paths:
        normalized = safe_relative_path(path).as_posix()
        if normalized == ".":
            raise ImportErrorMessage("Filterpfad darf nicht leer sein.")
        result.add(normalized)
    return result


def existing_imports(vault, source_name, excludes=()):
    source_parts = Path(source_name).parts
    root = vault / Path(IMPORTE_ORDNER) / Path(*source_parts)
    current = vault
    for part in (*Path(IMPORTE_ORDNER).parts, *source_parts):
        current = current / part
        if current.is_symlink():
            raise ImportErrorMessage(f"Importpfad ist ein symbolischer Link: {current}")
    if not root.is_dir():
        return
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=raise_walk_error):
        folder_path = Path(folder)
        relative_folder = folder_path.relative_to(root)
        dirs[:] = sorted(
            name for name in dirs
            if not skipped_component(name)
            and nfc(name).casefold() not in EXCLUDED_SUBFOLDER_NAMES
            and not (folder_path / name).is_symlink()
            and in_scope(nfc((relative_folder / name).as_posix()), None, excludes)
        )
        for name in sorted(names):
            path = folder_path / name
            if skipped_component(name) or path.is_symlink() or path.suffix.casefold() != ".md":
                continue
            relative_target = path.relative_to(root)
            source_relative = Path(
                *relative_target.parts[:-1], relative_target.name[:-3]
            ).as_posix()
            if not in_scope(nfc(source_relative), None, excludes):
                continue
            text = path.read_text(encoding="utf-8")
            fields = frontmatter_bloecke(text)
            if fields.get("import_art", "").split(":", 1)[-1].strip() != "dateisync":
                continue
            yield path, source_path_in_note(text, path), source_hash_in_note(text, path)


def markdown_image_placeholder(match):
    label = match.group(1).strip() or "Grafik"
    return f"*({label}, Inhalt nicht erfasst)*"


def replace_image_links(text):
    return re.sub(r"!\[([^\]\n]*)\]\([^\)\n]+\)", markdown_image_placeholder, text)


def cell_text(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, datetime):
        rendered = value.isoformat(sep=" ")
    elif isinstance(value, (date, time)):
        rendered = value.isoformat()
    else:
        rendered = str(value)
    return rendered.replace("|", r"\|").replace("\r\n", "<br>").replace("\n", "<br>")


def row_is_empty(row):
    return not any(cell_text(value) for value in row)


def render_xlsx_sheet(worksheet):
    rows = [tuple(row) for row in worksheet.iter_rows(values_only=True)]
    groups = []
    current = []
    for row in rows:
        if row_is_empty(row):
            if current:
                groups.append(current)
                current = []
        else:
            current.append(row)
    if current:
        groups.append(current)

    rendered = [f"## {worksheet.title}"]
    for group in groups:
        first_values = [cell_text(value) for value in group[0]]
        first_values = [value for value in first_values if value]
        if len(group) == 1 and len(first_values) == 1:
            if first_values[0] != worksheet.title:
                rendered.extend(("", f"### {first_values[0]}"))
            continue
        if len(group[0]) > 1 and sum(bool(cell_text(value)) for value in group[0]) == 1:
            heading = first_values[0]
            if heading != worksheet.title:
                rendered.extend(("", f"### {heading}"))
            group = group[1:]
            if not group:
                continue

        active_columns = [
            index for index in range(max(len(row) for row in group))
            if any(index < len(row) and cell_text(row[index]) for row in group)
        ]
        if not active_columns:
            continue
        first_row = group[0]
        has_header = len(group) > 1 and sum(
            bool(cell_text(value)) for value in first_row
        ) > 1
        if has_header:
            headers = [
                cell_text(first_row[index]) if index < len(first_row) else ""
                for index in active_columns
            ]
            data_rows = group[1:]
        else:
            headers = [f"Spalte {index + 1}" for index in active_columns]
            data_rows = group
        headers = [value or f"Spalte {index + 1}" for index, value in zip(active_columns, headers)]
        rendered.extend((
            "",
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
        ))
        for row in data_rows:
            values = [cell_text(row[index]) if index < len(row) else "" for index in active_columns]
            rendered.append("| " + " | ".join(values) + " |")
    return "\n".join(rendered).strip()


def convert_xlsx(path, *, data_only=True):
    from konvertierung_sandbox import SandboxError, convert_file

    try:
        return convert_file(path, xlsx_data_only=data_only)
    except SandboxError as error:
        raise ImportErrorMessage(str(error)) from error


def _convert_xlsx_local(path, *, data_only=True):
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise ImportErrorMessage("openpyxl fehlt; installiere die XLSX-Extras aus requirements.txt.") from error
    try:
        workbook = load_workbook(path, read_only=True, data_only=data_only)
    except (OSError, ValueError) as error:
        raise ImportErrorMessage(f"XLSX-Datei konnte nicht geöffnet werden: {error}") from error
    try:
        body = "\n\n".join(render_xlsx_sheet(sheet) for sheet in workbook.worksheets)
    finally:
        workbook.close()
    if not body.strip():
        raise ImportErrorMessage("Arbeitsmappe enthält keine lesbaren Zellinhalte.")
    return body


def read_msg_property(ole, property_tag, encoding):
    for stream_type in ("001F", "001E"):
        stream_name = f"__substg1.0_{property_tag}{stream_type}"
        if not ole.exists(stream_name):
            continue
        raw = ole.openstream(stream_name).read()
        decoder = "utf-16-le" if stream_type == "001F" else encoding
        return raw.decode(decoder, errors="replace").rstrip("\x00").strip()
    return ""


def msg_metadata(path):
    try:
        import olefile
    except ImportError as error:
        raise ImportErrorMessage("olefile fehlt; installiere die Outlook-Extras aus requirements.txt.") from error
    try:
        ole = olefile.OleFileIO(path)
        try:
            properties = ole.openstream("__properties_version1.0").read()
            codepage = None
            sent_at = None
            for offset in range(32, len(properties) - 15, 16):
                tag = struct.unpack_from("<I", properties, offset)[0]
                if tag == 0x3FFD0003:
                    codepage = struct.unpack_from("<I", properties, offset + 8)[0]
                elif tag == 0x00390040:
                    ticks = struct.unpack_from("<Q", properties, offset + 8)[0]
                    sent_at = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(
                        microseconds=ticks // 10
                    )
            encoding = f"cp{codepage}" if codepage else "cp1252"
            try:
                codecs.lookup(encoding)
            except LookupError:
                encoding = "cp1252"
            sender = read_msg_property(ole, "0C1A", encoding) or read_msg_property(ole, "0042", encoding)
            return sender, sent_at, codepage
        finally:
            ole.close()
    except (OSError, ValueError, struct.error, olefile.OleFileError) as error:
        raise ImportErrorMessage(f"MSG-Metadaten konnten nicht gelesen werden: {error}") from error


def repair_cp1252_controls(text, codepage):
    if codepage != 1252:
        return text
    replacements = {}
    for codepoint in range(0x80, 0xA0):
        try:
            replacements[codepoint] = bytes([codepoint]).decode("cp1252")
        except UnicodeDecodeError:
            continue
    return text.translate(str.maketrans(replacements))


def add_msg_metadata(body, sender, sent_at):
    if sender:
        body = re.sub(r"(?m)^\*\*From:\*\*.*$", lambda _: f"**From:** {sender}", body, count=1)
    if sent_at:
        date_line = f"**Date:** {sent_at.strftime('%Y-%m-%d %H:%M UTC')}"
        if re.search(r"(?m)^\*\*From:\*\*.*$", body):
            body = re.sub(r"(?m)^(\*\*From:\*\*.*)$", lambda m: f"{m.group(1)}\n{date_line}", body, count=1)
        elif body.startswith("# Email Message\n\n"):
            body = body.replace("# Email Message\n\n", f"# Email Message\n\n{date_line}\n", 1)
    return body


def convert(path):
    from konvertierung_sandbox import SandboxError, convert_file

    try:
        return convert_file(path)
    except SandboxError as error:
        raise ImportErrorMessage(str(error)) from error


def _convert_local(path):
    suffix = path.suffix.casefold()
    if suffix == ".eml":
        from eml_zu_markdown import umwandeln

        return umwandeln(path)
    if suffix == ".xlsx":
        return _convert_xlsx_local(path)
    if suffix == ".pdf":
        from brain_visuell import VisuellFehler, extrahiere_pdf_text_lokal

        try:
            body = extrahiere_pdf_text_lokal(path)
        except VisuellFehler as error:
            raise ImportErrorMessage(str(error)) from error
        if not body or not body.strip():
            raise ImportErrorMessage("Konverter hat keinen Text erzeugt; Datei bleibt unverarbeitet.")
        return body
    try:
        from markitdown import MarkItDown, MarkItDownException
    except ImportError as error:
        raise ImportErrorMessage("MarkItDown fehlt; installiere die Abhängigkeiten aus requirements.txt.") from error
    try:
        result = MarkItDown(enable_plugins=False).convert(path)
    except (MarkItDownException, OSError) as error:
        raise ImportErrorMessage(f"MarkItDown konnte nicht konvertieren: {error}") from error
    body = result.text_content
    if not body or not body.strip():
        raise ImportErrorMessage("Konverter hat keinen Text erzeugt; Datei bleibt unverarbeitet.")
    body = replace_image_links(body)
    if suffix == ".msg":
        sender, sent_at, codepage = msg_metadata(path)
        body = add_msg_metadata(repair_cp1252_controls(body, codepage), sender, sent_at)
        body += "\n\n> Importhinweis: Anhänge der MSG-Datei werden nicht übernommen."
    return body


def atomic_write(target, data, expected_existing_hash):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ImportErrorMessage(f"Ziel ist ein symbolischer Link; nichts geschrieben: {target}")
    current = sha256(target.read_bytes()) if target.is_file() else None
    if current != expected_existing_hash:
        raise ImportErrorMessage(f"Zieldatei wurde parallel geändert; nichts geschrieben: {target}")
    mode = stat.S_IMODE(target.stat().st_mode) if target.is_file() else 0o644
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".import-sync-", suffix=".part")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        current = sha256(target.read_bytes()) if target.is_file() else None
        if current != expected_existing_hash:
            raise ImportErrorMessage(f"Zieldatei wurde parallel geändert; nichts geschrieben: {target}")
        os.replace(temporary, target)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


KOPIE_NAME_MUSTER = re.compile(
    r"(?:(?:\s*[-–—]\s*|\s+)Kopie(?:\s*\(\d+\)|\s+\d+)?|\bCopy of\s+|\s+\(\d+\)$)",
    re.IGNORECASE,
)


def _ist_kopie_dateiname(rel_pfad):
    return bool(KOPIE_NAME_MUSTER.search(Path(rel_pfad).stem))


def _pptx_zwillinge(gefundene):
    """Liefert `(ordner, stamm)` -> relativer `.pptx`-Pfad für PDF-Export-Zwillinge im selben Ordner."""
    mapping = {}
    for relative, _ in gefundene:
        p = Path(nfc(relative))
        if p.suffix.casefold() == ".pptx":
            mapping[(p.parent.as_posix().casefold(), p.stem.casefold())] = relative
    return mapping


def _ist_pdf_zwilling_zu_pptx(relative, pptx_zwillinge):
    p = Path(nfc(relative))
    if p.suffix.casefold() != ".pdf" or not pptx_zwillinge:
        return None
    return pptx_zwillinge.get((p.parent.as_posix().casefold(), p.stem.casefold()))


def _convert_import_entry(original, existing_text, converter, neu_auswerten, vault=None):
    if converter is not convert:
        return None, converter(original)
    from visuell_zu_markdown import VisuellFehler, import_wiedergabe_vorbereiten

    try:
        return import_wiedergabe_vorbereiten(
            original, existing_text, neu_auswerten=neu_auswerten, vault_pfad=vault
        )
    except VisuellFehler as error:
        raise ImportErrorMessage(str(error)) from error


def _sync_source_entry(vault, source_name, relative, original, apply, list_only,
                       converter, min_age_seconds, targets, current_hashes, counts,
                       neu_auswerten=False, moved_by_hash=None, pptx_zwillinge=None):
    target = target_for(vault, source_name, relative)
    key = target.as_posix().casefold()
    if key in targets:
        raise ImportErrorMessage(f"Mehrere Quelldateien haben dasselbe Vault-Ziel: {relative}")
    targets.add(key)
    if list_only:
        counts["aufgelistet"] = counts.get("aufgelistet", 0) + 1
        print(f"PRÜFUNG AUSGELASSEN  {relative}")
        return
    pptx_partner = _ist_pdf_zwilling_zu_pptx(relative, pptx_zwillinge)
    if pptx_partner and not target.exists():
        counts["Duplikat"] = counts.get("Duplikat", 0) + 1
        print(f"DUPLIKAT ÜBERSPRUNGEN  {relative}  (PPTX-Original vorhanden: {pptx_partner})")
        return
    if min_age_seconds and ist_frisch_geaendert(original, min_age_seconds):
        counts["in Bearbeitung"] += 1
        print(f"IN BEARBEITUNG  {relative} (< {min_age_seconds / 60:g} Min.)")
        return

    original_bytes = original.read_bytes()
    source_hash = sha256(original_bytes)
    gleiche = current_hashes.setdefault(source_hash, [])
    target_exists = target.exists()
    if target_exists and not target.is_file():
        raise ImportErrorMessage(f"Ziel existiert, ist aber keine Datei: {target}")
    if not target_exists and gleiche and _ist_kopie_dateiname(relative):
        counts["Duplikat"] = counts.get("Duplikat", 0) + 1
        print(f"DUPLIKAT ÜBERSPRUNGEN  {relative}  (identisch mit {gleiche[0]})")
        return
    gleiche.append(relative)
    existing_bytes = target.read_bytes() if target_exists else None
    existing_text = existing_bytes.decode("utf-8") if existing_bytes is not None else ""
    existing_hash = source_hash_in_note(existing_text, target) if target_exists else None
    erzwinge_visuell = neu_auswerten and original.suffix.casefold() in VISUELLE_IMPORT_FORMATE
    if existing_hash == source_hash and not erzwinge_visuell:
        counts["unverändert"] += 1
        offen_hinweis = "  (visuelle Einheiten noch offen)" if ist_vision_offen(existing_text) else ""
        print(f"UNVERÄNDERT  {relative}  [{source_hash}]{offen_hinweis}")
        return

    status = "geändert" if target_exists else "neu"
    counts[status] += 1
    print(f"{status.upper()}  {relative}  [{source_hash}]")
    if not apply:
        return
    donor_text = (moved_by_hash or {}).get(source_hash, "") if not target_exists else ""
    base_text = existing_text or donor_text
    if donor_text and not erzwinge_visuell:
        konvertierung, body = feld_roh(donor_text, "konvertierung") or None, koerper(donor_text).strip()
    else:
        konvertierung, body = _convert_import_entry(original, base_text, converter, neu_auswerten, vault=vault)
    if sha256(original.read_bytes()) != source_hash:
        raise ImportErrorMessage("Quelldatei änderte sich während der Konvertierung; erneut versuchen.")
    content = output_text(relative, source_hash, body, base_text, konvertierung=konvertierung, source_name=source_name).encode("utf-8")
    atomic_write(target, content, sha256(existing_bytes) if existing_bytes is not None else None)
    try:
        from verarbeitung import aktualisiere_sperrstand, vault_pfad as berechne_rel

        aktualisiere_sperrstand(vault, berechne_rel(vault, target), content, alt_bytes=existing_bytes)
    except Exception:
        pass
    zusatz = " (visuelle Auswertung offen)" if konvertierung == "vision_offen" else ""
    print(f"  geschrieben: {target.relative_to(vault)}{zusatz}")


def _missing_imports_by_hash(vault, source_name, excludes, only, seen_sources):
    """Mappt `source_hash -> Notiztext` für bestehende Importe, deren Quelldatei am alten Pfad fehlt."""
    by_hash = {}
    try:
        for target, old_source, old_hash in existing_imports(vault, source_name, excludes):
            if in_scope(old_source, only, excludes) and old_source not in seen_sources and old_hash not in by_hash:
                by_hash[old_hash] = target.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ImportErrorMessage):
        return {}
    return by_hash


def run(source, vault, source_name, apply, excludes, only, list_only=False,
        converter=convert, min_age_seconds=IMPORT_RUHEZEIT_SEKUNDEN, neu_auswerten=False):
    if min_age_seconds and min_age_seconds < 0:
        raise ImportErrorMessage("--ruhezeit darf nicht negativ sein.")
    source = source.expanduser().resolve(strict=True)
    vault = vault.expanduser().resolve(strict=True)
    GESCHUETZTE_MARKER[:] = lade_brain_konfig(vault)["geschuetzte_marker"]
    source_name = safe_source_name(source_name)
    if not source.is_dir():
        raise ImportErrorMessage(f"Quellordner ist kein Verzeichnis: {source}")
    if any(skipped_component(part) for part in source.parts):
        raise ImportErrorMessage("Der Quellpfad enthält einen ausgeblendeten oder geschützten Ordner.")
    if source == vault or source.is_relative_to(vault) or vault.is_relative_to(source):
        raise ImportErrorMessage("Quellordner und Vault dürfen sich nicht überlappen.")
    if apply:
        from verarbeitung import Abbruch, pruefe_fremde_sperre

        try:
            pruefe_fremde_sperre(vault)
        except Abbruch as fehler:
            raise ImportErrorMessage(str(fehler)) from fehler
    source_key = Path(source_name).name
    source_exclusions = (
        *SOURCE_EXCLUSIONS.get(source_name, SOURCE_EXCLUSIONS.get(source_key, ())),
        *SOURCE_FILE_EXCLUSIONS.get(source_name, SOURCE_FILE_EXCLUSIONS.get(source_key, ())),
    )
    excludes = normalize_filters((*excludes, *source_exclusions))
    only = normalize_filters(only)
    for path in source_exclusions:
        print(f"AUSGESCHLOSSEN  {path} (Vorgabe für {source_name})")

    counts = {
        "neu": 0, "geändert": 0, "unverändert": 0, "in Bearbeitung": 0,
        "nicht unterstützt": 0, "verschoben": 0, "entfernt": 0, "Fehler": 0,
    }
    gefundene = sorted(source_files(source, excludes, only), key=lambda x: (_ist_kopie_dateiname(x[0]), x[0]))
    seen_sources = {relative for relative, _ in gefundene}
    pptx_zwillinge = _pptx_zwillinge(gefundene)
    moved_by_hash = _missing_imports_by_hash(vault, source_name, excludes, only, seen_sources) if apply else {}
    targets, current_hashes = set(), {}
    for relative, original in gefundene:
        if original.suffix.casefold() not in SUPPORTED:
            counts["nicht unterstützt"] += 1
            print(f"NICHT UNTERSTÜTZT  {relative}")
            continue
        try:
            _sync_source_entry(
                vault, source_name, relative, original, apply, list_only,
                converter, min_age_seconds, targets, current_hashes, counts,
                neu_auswerten=neu_auswerten, moved_by_hash=moved_by_hash,
                pptx_zwillinge=pptx_zwillinge,
            )
        except (OSError, UnicodeError, ImportErrorMessage) as error:
            counts["Fehler"] += 1
            print(f"FEHLER  {relative}: {error}", file=sys.stderr)

    if not list_only:
        try:
            for target, old_source, old_hash in existing_imports(vault, source_name, excludes):
                if not in_scope(old_source, only, excludes) or old_source in seen_sources:
                    continue
                moved_to = current_hashes.get(old_hash, [])
                if len(moved_to) == 1:
                    counts["verschoben"] += 1
                    print(f"VERSCHOBEN  {old_source} -> {moved_to[0]} (alte Datei bleibt erhalten)")
                else:
                    counts["entfernt"] += 1
                    print(f"QUELLE FEHLT  {old_source} (Import bleibt erhalten: {target.relative_to(vault)})")
        except (OSError, UnicodeError, ImportErrorMessage) as error:
            counts["Fehler"] += 1
            print(f"FEHLER beim Prüfen vorhandener Importe: {error}", file=sys.stderr)

    print("Bilanz: " + ", ".join(f"{name} {count}" for name, count in counts.items()))
    return 1 if counts["Fehler"] else 0


def has_pending_import_changes(source, vault, source_name, min_age_seconds=IMPORT_RUHEZEIT_SEKUNDEN, extra_excludes=()):
    """Rein lesender Schnellcheck für `vorab`: True, wenn mind. 1 Quelldatei neu/geändert (> Ruhezeit) ist."""
    try:
        src = Path(source).expanduser().resolve(strict=True)
        vlt = Path(vault).expanduser().resolve(strict=True)
        name = safe_source_name(source_name)
    except (OSError, ImportErrorMessage):
        return True
    GESCHUETZTE_MARKER[:] = lade_brain_konfig(vlt)["geschuetzte_marker"]
    if not src.is_dir() or any(skipped_component(p) for p in src.parts):
        return True
    if src == vlt or src.is_relative_to(vlt) or vlt.is_relative_to(src):
        return True
    key = Path(name).name
    excl = normalize_filters((
        *extra_excludes, *SOURCE_EXCLUSIONS.get(name, SOURCE_EXCLUSIONS.get(key, ())),
        *SOURCE_FILE_EXCLUSIONS.get(name, SOURCE_FILE_EXCLUSIONS.get(key, ())),
    ))
    seen_hashes = set()
    try:
        gefundene = sorted(source_files(src, excl, set()), key=lambda x: (_ist_kopie_dateiname(x[0]), x[0]))
        pptx_zwillinge = _pptx_zwillinge(gefundene)
        for relative, original in gefundene:
            if original.suffix.casefold() not in SUPPORTED:
                continue
            target = target_for(vlt, name, relative)
            if not target.exists() and _ist_pdf_zwilling_zu_pptx(relative, pptx_zwillinge):
                continue
            if min_age_seconds and ist_frisch_geaendert(original, min_age_seconds):
                continue
            digest = sha256(original.read_bytes())
            if not target.exists() and digest in seen_hashes and _ist_kopie_dateiname(relative):
                continue
            seen_hashes.add(digest)
            if not target.is_file():
                return True
            if source_hash_in_note(target.read_text(encoding="utf-8"), target) != digest:
                return True
    except (OSError, UnicodeError, ImportErrorMessage):
        return True
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quelle", type=Path, help="Quellordner; wird nur gelesen (oder --alle nutzen)")
    parser.add_argument("--alle", action="store_true",
                        help="Alle Importquellen aus .import-sources synchronisieren")
    parser.add_argument("--vault", type=Path, default=standard_vault())
    parser.add_argument("--name", default=DEFAULT_SOURCE_NAME, help=f"Unterordner unter {IMPORTE_ORDNER.rstrip('/')}")
    parser.add_argument("--apply", action="store_true", help="Konvertieren und Import-Markdown schreiben (Standard: Vorschau)")
    parser.add_argument("--list-only", action="store_true", help="Nur Dateinamen/Formate auflisten, keine Dateiinhalte lesen")
    parser.add_argument("--exclude-dir", action="append", default=[], metavar="RELATIVER_PFAD",
                        help="Zusätzlicher auszuschließender Quellordner; mehrfach verwendbar")
    parser.add_argument("--only", action="append", default=[], metavar="RELATIVER_PFAD",
                        help="Nur diese Datei oder diesen Unterordner synchronisieren; mehrfach verwendbar")
    parser.add_argument("--ruhezeit", type=float, default=IMPORT_RUHEZEIT_MINUTEN, metavar="MINUTEN",
                        help=f"Quelldateien überspringen, die vor weniger als N Minuten geändert wurden (Standard: {IMPORT_RUHEZEIT_MINUTEN}; 0 = sofort)")
    parser.add_argument("--neu-auswerten", action="store_true",
                        help="Vorhandene Einheiten-Hashes visueller Quellen ignorieren und neu vorbereiten")
    parser.add_argument("--lokal-erlauben", action="store_true",
                        help="Nur nach ausdrücklicher Zustimmung: lokal ohne Sandbox umwandeln, falls sie nicht startet")
    args = parser.parse_args(argv)
    if args.lokal_erlauben:
        from konvertierung_sandbox import lokal_erlauben

        lokal_erlauben()
    try:
        if args.alle:
            from verarbeitung import importquellen_lesen

            quellen = importquellen_lesen()
            if not quellen:
                raise ImportErrorMessage("Keine Importquellen in .import-sources konfiguriert.")
            rc = 0
            for eintrag in quellen:
                print(f"=== Importquelle: {eintrag['name']} ({eintrag['quelle']}) ===")
                kombi_excl = {*args.exclude_dir, *(eintrag.get("excludes") or ())}
                rc = max(rc, run(Path(eintrag["quelle"]), args.vault, eintrag["name"], args.apply,
                                 kombi_excl, args.only, args.list_only,
                                 min_age_seconds=args.ruhezeit * 60, neu_auswerten=args.neu_auswerten))
            return rc
        if args.quelle is None:
            raise ImportErrorMessage("Bitte --quelle <Ordner> oder --alle angeben.")
        return run(args.quelle, args.vault, args.name, args.apply, set(args.exclude_dir),
                   args.only, args.list_only, min_age_seconds=args.ruhezeit * 60,
                   neu_auswerten=args.neu_auswerten)
    except (OSError, ImportErrorMessage) as error:
        print(f"FEHLER: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
