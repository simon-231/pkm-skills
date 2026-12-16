#!/usr/bin/env python3
"""Visuelle & hybride Dateiverarbeitung (PPTX, Bilder, PDFs) mit inkrementellem Einheiten-Hash."""

import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import re
import shutil
import site
import subprocess
import sys
import xml.etree.ElementTree as _stdlib_et
from zipfile import BadZipFile, ZipFile

try:
    from defusedxml import ElementTree as ET
except ImportError:  # pragma: no cover - defusedxml ist in requirements.txt enthalten
    ET = _stdlib_et

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
_venv_kandidaten = (
    *(REPO_ROOT / ".venv" / "lib").glob("python*/site-packages"),
    REPO_ROOT / ".venv" / "Lib" / "site-packages",
)
for _sp in _venv_kandidaten:
    if _sp.is_dir() and str(_sp) not in sys.path:
        site.addsitedir(str(_sp))
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from brain_grundlagen import (
    BILD_FORMATE, DOKUMENT_FORMATE, datei_sha256, ist_geheime_datei, jetzt, nfc,
)
from brain_seiten import feld_roh, frontmatter_bloecke, koerper

MAX_SUBAGENT_BILDER = 5
RENDER_ZIEL_LANG = 2400
RENDER_MIN_LANG = 1920
RENDER_MAX_LANG = 2560
HASH_RASTER_LANG = 960
MAX_BILD_PIXEL = 64_000_000
MAX_ZIP_EINZEL_BYTES = 128 * 1024 * 1024
MAX_ZIP_GESAMT_BYTES = 512 * 1024 * 1024
MAX_ZIP_EINTRAG_ZAHL = 5000
MAX_PDF_SEITEN = 1000
RASTER_BILD_FORMATE = frozenset(BILD_FORMATE - {".svg"})
ENDE_MARKER = "<!-- /brain-wiedergabe -->"
UNIT_ENDE_MARKER = "<!-- /brain-unit -->"
DATEIARTEN = {".pptx": "powerpoint", ".docx": "word", ".pdf": "pdf", ".eml": "email", ".msg": "email"}
UNIT_KOMMENTAR = re.compile(r"^<!--\s*brain-unit:\s*(\d+)\s*\|\s*([^\n>]+?)\s*-->[ \t]*\r?$", re.MULTILINE)
KOPF_ZEILE = re.compile(r"^(###\s+(?:Folie|Seite)\s+)\d+(\b.*)$")
BILD_KOPF_ZEILE = re.compile(r"^###\s+(?:Folie|Seite|Bild|Grafik|Einheit)\s+\d+\b.*$", re.IGNORECASE)
DYNAMISCHES_PPTX_FELD = re.compile(
    rb'(<a:fld\b[^>]*\btype="(?:datetime[^"]*|slidenum)"[^>]*>).*?(</a:fld>)',
    re.DOTALL,
)
PPTX_XML_RAUSCHEN = re.compile(
    rb"<(?:p14:creationId|p15:sldGuideLst|p:transition)\b[^>]*(?:/>|>.*?</(?:p14:creationId|p15:sldGuideLst|p:transition)>)"
    rb"|<mc:AlternateContent\b[^>]*>(?:(?!</mc:AlternateContent>).)*?<p:transition\b.*?</mc:AlternateContent>"
    rb"|<p:sp\b[^>]*>(?:(?!</p:sp>).)*?<p:ph\b[^>]*\btype=\"(?:sldNum|dt|ftr|hdr)\"[^>]*/>.*?</p:sp>",
    re.DOTALL,
)
DHASH_MAX_DISTANZ = 6
WORT_DECKUNG_MIN = 0.88
BILD_PFLICHT = re.compile(
    r"\*\*Bildbeschreibung:\*\*[ \t]*\n*(.+?)(?=\n+\s*\*\*Text\s*&\s*Struktur:\*\*)",
    re.DOTALL,
)
TEXT_PFLICHT = re.compile(
    r"\*\*Text\s*&\s*Struktur:\*\*[ \t]*\n*(.+?)(?=\n+\s*\*\*Vortragsnotizen:\*\*|\Z)",
    re.DOTALL,
)
VORTRAGSNOTIZEN_BLOCK = re.compile(r"\n*\*\*Vortragsnotizen:\*\*.*\Z", re.DOTALL)


class VisuellFehler(Exception):
    """Fachlicher Fehler bei der visuellen Vorbereitung oder beim Zusammenbauen."""


def berechne_text_hash(text):
    norm = re.sub(r"\s+", " ", nfc(text or "")).strip()
    return "txt:" + hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def _normiertes_grau_bild(pil_img, *, maskiere_fusszeile=False):
    from PIL import Image

    grau = pil_img.convert("L")
    breite, hoehe = grau.size
    skala = HASH_RASTER_LANG / float(max(breite, hoehe, 1))
    ziel_b, ziel_h = max(1, round(breite * skala)), max(1, round(hoehe * skala))
    norm = grau.resize((ziel_b, ziel_h), Image.Resampling.BILINEAR)
    if maskiere_fusszeile:
        norm.paste(128, (round(ziel_b * 0.75), round(ziel_h * 0.93), ziel_b, ziel_h))
    return norm, ziel_b, ziel_h


def berechne_bild_hash(pil_img, *, maskiere_fusszeile=False, zusatz=""):
    """Graustufen-Hash; maskiert bei mehrseitigen Decks rechts unten Seitenzahl & Auto-Datum."""
    norm, ziel_b, ziel_h = _normiertes_grau_bild(pil_img, maskiere_fusszeile=maskiere_fusszeile)
    digest = hashlib.sha256()
    digest.update(f"{ziel_b}x{ziel_h}\n".encode("ascii"))
    digest.update(norm.tobytes())
    notiz = re.sub(r"\s+", " ", nfc(zusatz or "")).strip()
    if notiz:
        digest.update(b"\nnotes:" + notiz.encode("utf-8"))
    return "img:" + digest.hexdigest()[:16]


def berechne_dhash(pil_img, *, maskiere_fusszeile=False):
    """64-Bit-Gradienten-Hash (`dhash:<16-hex>`) für plattformübergreifenden PDF-/PPTX-Folienabgleich."""
    from PIL import Image

    norm, _, _ = _normiertes_grau_bild(pil_img, maskiere_fusszeile=maskiere_fusszeile)
    raster = norm.resize((9, 8), Image.Resampling.BOX).tobytes()
    bits = 0
    for zeile in range(8):
        versatz = zeile * 9
        for spalte in range(8):
            bits = (bits << 1) | (1 if raster[versatz + spalte] > raster[versatz + spalte + 1] else 0)
    return f"dhash:{bits:016x}"


def _inhalt_worte(text):
    bereinigt = re.sub(r"[–—-]\s*Intern\s*[–—-]", " ", nfc(text or ""), flags=re.IGNORECASE)
    return frozenset(re.findall(r"[a-zäöüß]{3,}", bereinigt.casefold())) - {"intern"}


def finde_dhash_treffer(dhash_str, folien_text, dhash_cache):
    """Sucht einen gecachten Vision-Block über dHash-Distanz + strenge Wortabdeckung im Markdown."""
    if not dhash_str or not dhash_str.startswith("dhash:") or not dhash_cache:
        return None
    ziel_bits = int(dhash_str.partition(":")[2], 16)
    ziel_worte = _inhalt_worte(folien_text)
    bester_abstand, bester_inhalt = DHASH_MAX_DISTANZ + 1, None
    for kand_hash, inhalt in dhash_cache.items():
        if not kand_hash.startswith("dhash:"):
            continue
        abstand = (ziel_bits ^ int(kand_hash.partition(":")[2], 16)).bit_count()
        if abstand > DHASH_MAX_DISTANZ or abstand >= bester_abstand:
            continue
        kopf = inhalt.splitlines()[0] if inhalt else ""
        m_txt = TEXT_PFLICHT.search(inhalt)
        block_worte = _inhalt_worte(f"{kopf}\n{m_txt.group(1) if m_txt else ''}")
        if ziel_worte:
            deckung = len(ziel_worte & block_worte) / float(len(ziel_worte))
            if deckung < WORT_DECKUNG_MIN:
                continue
        elif block_worte and abstand > 2:
            continue
        bester_abstand, bester_inhalt = abstand, inhalt
    return bester_inhalt


def speichere_ziel_png(pil_img, ziel_pfad):
    from PIL import Image

    breite, hoehe = pil_img.size
    lang = max(breite, hoehe, 1)
    if lang > RENDER_MAX_LANG:
        skala = RENDER_MAX_LANG / float(lang)
        pil_img = pil_img.resize((max(1, round(breite * skala)), max(1, round(hoehe * skala))), Image.Resampling.LANCZOS)
    if pil_img.mode not in ("RGB", "RGBA", "L"):
        pil_img = pil_img.convert("RGB")
    ziel_pfad.parent.mkdir(parents=True, exist_ok=True)
    pil_img.save(ziel_pfad, format="PNG", optimize=True)


def _pruefe_zip_grenzen(zf):
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_EINTRAG_ZAHL:
        raise VisuellFehler(f"PPTX-Archiv überschreitet Eintragsgrenze ({len(infos)} > {MAX_ZIP_EINTRAG_ZAHL}).")
    gesamt = 0
    for info in infos:
        if info.file_size > MAX_ZIP_EINZEL_BYTES:
            raise VisuellFehler(f"PPTX-Eintrag zu groß ({info.filename}: {info.file_size} Bytes).")
        gesamt += info.file_size
        if gesamt > MAX_ZIP_GESAMT_BYTES:
            raise VisuellFehler("PPTX-Archiv überschreitet entpackte Gesamtgrößengrenze (Zip-Bomb-Schutz).")


def _ziel_pfad_in_zip(basis_datei, rel_target):
    if rel_target.startswith("/"):
        return rel_target.lstrip("/")
    ordner = posixpath.dirname(basis_datei)
    return posixpath.normpath(posixpath.join(ordner, rel_target))


def _rels_lesen(zf, rels_pfad):
    if rels_pfad not in zf.namelist():
        return []
    baum = ET.fromstring(zf.read(rels_pfad))
    eintraege = []
    for rel in baum:
        if rel.attrib.get("TargetMode", "").lower() == "external":
            continue
        eintraege.append((rel.attrib.get("Id", ""), rel.attrib.get("Type", ""), rel.attrib.get("Target", "")))
    return eintraege


def _pptx_text_aus_xml(xml_bytes, *, ohne_platzhalter=()):
    baum = ET.fromstring(xml_bytes)
    teile = []
    for el in baum.iter():
        if not (el.tag.endswith("}sp") or el.tag.endswith("}tc")):
            continue
        if el.tag.endswith("}sp"):
            ph_typen = {ph.attrib.get("type", "") for ph in el.iter() if ph.tag.endswith("}ph")}
            if ohne_platzhalter and (ph_typen & set(ohne_platzhalter)):
                continue
        absaetze = []
        for p in el.iter():
            if not p.tag.endswith("}p"):
                continue
            stuecke = [
                k.text if k.tag.endswith("}t") and k.text
                else ("\n" if k.tag.endswith("}br") else (" " if k.tag.endswith("}tab") else ""))
                for k in p.iter()
            ]
            zeile = re.sub(r"[ \t]{2,}", " ", "".join(stuecke)).strip()
            if zeile:
                absaetze.append(zeile)
        if absaetze:
            teile.append("\n".join(absaetze))
    return "\n".join(teile)


def _bereinige_slide_xml_fuer_hash(roh_xml):
    bereinigt = DYNAMISCHES_PPTX_FELD.sub(rb"\1\2", roh_xml)
    return PPTX_XML_RAUSCHEN.sub(b"", bereinigt)


def pptx_folien_xml_infos(pptx_pfad):
    """Liest Folienreihenfolge, XML-+Medien-Hash, Rohtext und Vortragsnotizen sicher mit defusedxml."""
    try:
        with ZipFile(pptx_pfad) as zf:
            _pruefe_zip_grenzen(zf)
            namen = set(zf.namelist())
            if "ppt/presentation.xml" not in namen:
                raise VisuellFehler("Ungültige PPTX-Struktur: ppt/presentation.xml fehlt.")
            pres = ET.fromstring(zf.read("ppt/presentation.xml"))
            pres_rels = {
                rid: _ziel_pfad_in_zip("ppt/presentation.xml", ziel)
                for rid, _, ziel in _rels_lesen(zf, "ppt/_rels/presentation.xml.rels")
            }
            folien_pfade = []
            for el in pres.iter():
                if el.tag.endswith("}sldId"):
                    for attr, wert in el.attrib.items():
                        if attr.endswith("}id") and wert in pres_rels:
                            folien_pfade.append(pres_rels[wert])
            infos = []
            sichtbar_nr = 0
            for idx, slide_pfad in enumerate(folien_pfade, 1):
                roh_xml = zf.read(slide_pfad)
                sld_baum = ET.fromstring(roh_xml)
                if sld_baum.attrib.get("show", "1").lower() in ("0", "false"):
                    continue
                sichtbar_nr += 1
                bereinigt = _bereinige_slide_xml_fuer_hash(roh_xml)
                digest = hashlib.sha256(re.sub(rb"\s+", b" ", bereinigt))
                rels_pfad = posixpath.join(
                    posixpath.dirname(slide_pfad), "_rels", posixpath.basename(slide_pfad) + ".rels"
                )
                notizen = ""
                for _, typ, ziel in sorted(_rels_lesen(zf, rels_pfad), key=lambda x: (x[1], x[2])):
                    ziel_pfad = _ziel_pfad_in_zip(slide_pfad, ziel)
                    if typ.endswith("/notesSlide") and ziel_pfad in namen:
                        notizen = _pptx_text_aus_xml(
                            zf.read(ziel_pfad), ohne_platzhalter=("sldNum", "dt", "hdr", "ftr")
                        )
                    elif typ.endswith("/slideLayout"):
                        digest.update(b"\nlayout:" + ziel_pfad.encode("utf-8"))
                    elif ziel_pfad in namen and not typ.endswith("/notesMaster"):
                        digest.update(b"\nasset:" + hashlib.sha256(zf.read(ziel_pfad)).digest())
                notizen_norm = re.sub(r"\s+", " ", nfc(notizen)).strip()
                if notizen_norm:
                    digest.update(b"\nnotes:" + notizen_norm.encode("utf-8"))
                infos.append({
                    "nummer": idx,
                    "pdf_seite": sichtbar_nr,
                    "xml_hash": "xml:" + digest.hexdigest()[:16],
                    "notizen": nfc(notizen).strip(),
                    "rohtext": nfc(_pptx_text_aus_xml(roh_xml)).strip(),
                })
            if not infos:
                raise VisuellFehler("PPTX enthält keine sichtbaren Folien.")
            return infos
    except VisuellFehler:
        raise
    except Exception as fehler:
        raise VisuellFehler(f"PPTX konnte nicht gelesen werden: {fehler}") from fehler


def _pdf_seite_untersuchen(page, idx, raw):
    breite, hoehe = page.get_size()
    flaeche = max(1.0, float(breite) * float(hoehe))
    textpage = page.get_textpage()
    try:
        roh_text = textpage.get_text_bounded().replace("\r\n", "\n").replace("\r", "\n")
    finally:
        textpage.close()
    text = nfc(roh_text).strip()
    zeichen = len(re.sub(r"\s+", "", text))
    bild_flaeche = 0.0
    hat_bild = False
    for img_obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=4):
        hat_bild = True
        links, unten, rechts, oben = img_obj.get_bounds()
        bild_flaeche += max(0.0, float(rechts - links) * float(oben - unten))
    pfade = sum(1 for _ in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=4))
    querformat = breite > hoehe * 1.05
    komplett_leer = zeichen == 0 and not hat_bild and pfade == 0
    ist_visuell = not komplett_leer and (
        querformat
        or zeichen < 80
        or (bild_flaeche / flaeche) >= 0.15
        or (pfade >= 25 and zeichen < 1500)
    )
    return {
        "nummer": idx,
        "art": "vision" if ist_visuell else "text",
        "einheit_typ": "folie" if querformat else "seite",
        "text": text or "*(Leerseite)*",
    }


def analysiere_pdf_seiten_lokal(pdf_pfad):
    """Klassifiziert jede PDF-Seite ausschließlich mit pypdfium2 (PDFium, keine Zweit-PDF-Library)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    infos = []
    try:
        doc = pdfium.PdfDocument(str(pdf_pfad))
        try:
            gesamt = len(doc)
            if gesamt == 0:
                raise VisuellFehler("PDF enthält keine Seiten.")
            if gesamt > MAX_PDF_SEITEN:
                raise VisuellFehler(f"PDF überschreitet Seitengrenze ({gesamt} > {MAX_PDF_SEITEN}).")
            for idx in range(1, gesamt + 1):
                page = doc[idx - 1]
                try:
                    infos.append(_pdf_seite_untersuchen(page, idx, raw))
                finally:
                    page.close()
        finally:
            doc.close()
    except VisuellFehler:
        raise
    except Exception as fehler:
        raise VisuellFehler(f"PDF-Analyse fehlgeschlagen: {fehler}") from fehler
    return infos


def extrahiere_pdf_text_lokal(pdf_pfad):
    """Extrahiert den gesamten PDF-Text seitenweise ausschließlich über pypdfium2 (innerhalb der Sandbox)."""
    import pypdfium2 as pdfium

    seiten_texte = []
    try:
        doc = pdfium.PdfDocument(str(pdf_pfad))
        try:
            gesamt = len(doc)
            if gesamt > MAX_PDF_SEITEN:
                raise VisuellFehler(f"PDF überschreitet Seitengrenze ({gesamt} > {MAX_PDF_SEITEN}).")
            for idx in range(gesamt):
                page = doc[idx]
                try:
                    tp = page.get_textpage()
                    try:
                        txt = nfc(tp.get_text_bounded().replace("\r\n", "\n").replace("\r", "\n")).strip()
                    finally:
                        tp.close()
                finally:
                    page.close()
                if txt:
                    seiten_texte.append(txt)
        finally:
            doc.close()
    except VisuellFehler:
        raise
    except Exception as fehler:
        raise VisuellFehler(f"PDF-Textextraktion fehlgeschlagen: {fehler}") from fehler
    return "\n\n".join(seiten_texte)


def rendere_pdf_auswahl_lokal(pdf_pfad, einheiten, out_dir, bekannte_img, nur_nummern=None,
                              bekannte_dhash=None):
    """Rendert benötigte visuelle Seiten via pypdfium2, berechnet `img:`/`dhash:` und spart bekannte PNGs."""
    import pypdfium2 as pdfium

    mehrseitig = len(einheiten) > 1
    stellen = max(2, len(str(len(einheiten))))
    doc = pdfium.PdfDocument(str(pdf_pfad))
    try:
        if len(doc) != len(einheiten):
            raise VisuellFehler(
                f"Seitenzahl weicht ab (erwartet {len(einheiten)}, gerendert {len(doc)})."
            )
        for eintrag in einheiten:
            nr = eintrag["nummer"]
            pdf_seite = eintrag.get("pdf_seite", nr)
            if eintrag["art"] != "vision" or (nur_nummern is not None and nr not in nur_nummern):
                continue
            page = doc[pdf_seite - 1]
            try:
                b_pt, h_pt = page.get_size()
                lang_pt = max(b_pt, h_pt, 1.0)
                skala = (RENDER_ZIEL_LANG / lang_pt) if lang_pt * 2.5 < RENDER_MIN_LANG else 2.5
                skala = max(RENDER_MIN_LANG / lang_pt, min(RENDER_MAX_LANG / lang_pt, skala))
                pil_img = page.render(scale=skala).to_pil()
            finally:
                page.close()
            img_hash = berechne_bild_hash(pil_img, maskiere_fusszeile=mehrseitig)
            dhash = berechne_dhash(pil_img, maskiere_fusszeile=mehrseitig)
            eintrag["img_hash"] = img_hash
            eintrag["dhash"] = dhash
            im_cache = (img_hash in bekannte_img) or (
                finde_dhash_treffer(dhash, eintrag.get("text", ""), bekannte_dhash) is not None
            )
            if not im_cache and out_dir is not None:
                png_pfad = out_dir / f"unit-{nr:0{stellen}d}.png"
                speichere_ziel_png(pil_img, png_pfad)
                eintrag["png"] = str(png_pfad.resolve())
    finally:
        doc.close()


def verarbeite_einzelbild_lokal(bild_pfad, out_dir, bekannte_img):
    from PIL import Image, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = MAX_BILD_PIXEL
    try:
        with Image.open(bild_pfad) as roh:
            roh.load()
            kopie = roh.copy()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as fehler:
        raise VisuellFehler(f"Bilddatei konnte nicht geöffnet werden: {fehler}") from fehler
    img_hash = berechne_bild_hash(kopie, maskiere_fusszeile=False)
    dhash = berechne_dhash(kopie, maskiere_fusszeile=False)
    eintrag = {
        "nummer": 1, "art": "vision", "einheit_typ": "bild",
        "img_hash": img_hash, "dhash": dhash, "notizen": "",
    }
    if img_hash not in bekannte_img and out_dir is not None:
        png_pfad = out_dir / "unit-01.png"
        speichere_ziel_png(kopie, png_pfad)
        eintrag["png"] = str(png_pfad.resolve())
    return [eintrag]


def _pptx_zu_pdf_windows(arbeits_pptx, pdf_ziel):
    ps = shutil.which("pwsh") or shutil.which("powershell")
    if not ps:
        raise VisuellFehler("PowerShell für Windows-PowerPoint-Export nicht verfügbar.")
    skript = (
        "$ErrorActionPreference = 'Stop'; "
        "$ppt = New-Object -ComObject PowerPoint.Application; "
        "try { "
        "$pres = $ppt.Presentations.Open($args[0], -1, 0, 0); "
        "$pres.SaveAs($args[1], 32); "
        "$pres.Close() "
        "} finally { [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($ppt) }"
    )
    proc = subprocess.run(
        [ps, "-NoProfile", "-NonInteractive", "-Command", skript,
         str(arbeits_pptx.resolve()), str(pdf_ziel.resolve())],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0 or not pdf_ziel.is_file() or pdf_ziel.stat().st_size == 0:
        pdf_ziel.unlink(missing_ok=True)
        raise VisuellFehler(f"Windows-PowerPoint PDF-Export fehlgeschlagen: {proc.stderr.strip()}")


def _pptx_zu_pdf_macos(arbeits_pptx, pdf_ziel):
    if not Path("/Applications/Microsoft PowerPoint.app").exists():
        raise VisuellFehler("Microsoft PowerPoint.app ist nicht unter /Applications installiert.")
    pdf_ziel.touch()
    skript = """
    on run argv
        set inFile to POSIX file (item 1 of argv)
        set outFile to POSIX file (item 2 of argv)
        set targetName to item 3 of argv
        tell application "Microsoft PowerPoint"
            open inFile
            repeat 30 times
                if exists presentation targetName then exit repeat
                delay 0.25
            end repeat
            set targetPres to presentation targetName
            save targetPres in outFile as save as PDF
            close targetPres saving no
        end tell
    end run
    """
    proc = subprocess.run(
        ["osascript", "-e", skript, str(arbeits_pptx.resolve()),
         str(pdf_ziel.resolve()), arbeits_pptx.name],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0 or not pdf_ziel.is_file() or pdf_ziel.stat().st_size == 0:
        pdf_ziel.unlink(missing_ok=True)
        raise VisuellFehler(f"PowerPoint PDF-Export fehlgeschlagen: {proc.stderr.strip()}")


def _kopiere_pptx_nur_sichtbare_folien(pptx_pfad, arbeits_pptx):
    """Kopiert PPTX nach `tmp/` und entfernt ausgeblendete Folien (`show="0"`) aus `presentation.xml`."""
    try:
        with ZipFile(pptx_pfad, "r") as zf_in:
            _pruefe_zip_grenzen(zf_in)
            namen = set(zf_in.namelist())
            pres_rels = {
                rid: _ziel_pfad_in_zip("ppt/presentation.xml", ziel)
                for rid, _, ziel in _rels_lesen(zf_in, "ppt/_rels/presentation.xml.rels")
            }
            versteckte_rids = set()
            for rid, ziel_pfad in pres_rels.items():
                if ziel_pfad.startswith("ppt/slides/") and ziel_pfad in namen:
                    baum = ET.fromstring(zf_in.read(ziel_pfad))
                    if baum.attrib.get("show", "1").lower() in ("0", "false"):
                        versteckte_rids.add(rid)
            if not versteckte_rids:
                shutil.copy2(pptx_pfad, arbeits_pptx)
                return
            pres_xml = zf_in.read("ppt/presentation.xml")
            for rid in versteckte_rids:
                pres_xml = re.sub(
                    rb'<p:sldId\b[^>]*\br:id="' + re.escape(rid.encode("utf-8")) + rb'"[^>]*/?>',
                    b"", pres_xml,
                )
            eintraege = [(info, pres_xml if info.filename == "ppt/presentation.xml" else zf_in.read(info.filename))
                         for info in zf_in.infolist()]
        with ZipFile(arbeits_pptx, "w") as zf_out:
            for info, inhalt in eintraege:
                zf_out.writestr(info, inhalt)
    except (BadZipFile, OSError):
        shutil.copy2(pptx_pfad, arbeits_pptx)


def pptx_zu_pdf_kaskade(pptx_pfad, pdf_ziel):
    """Konvertiert PPTX nach PDF über eine Arbeitskopie in tmp/ via Microsoft PowerPoint (macOS/Windows)."""
    pdf_ziel.parent.mkdir(parents=True, exist_ok=True)
    arbeits_pptx = pdf_ziel.parent / f"_work_{pptx_pfad.name}"
    _kopiere_pptx_nur_sichtbare_folien(pptx_pfad, arbeits_pptx)
    try:
        if sys.platform == "win32":
            _pptx_zu_pdf_windows(arbeits_pptx, pdf_ziel)
        else:
            _pptx_zu_pdf_macos(arbeits_pptx, pdf_ziel)
    finally:
        arbeits_pptx.unlink(missing_ok=True)


def _parse_meta_attribute(meta_str):
    daten = {"hashes": []}
    for teil in meta_str.split("|"):
        schluessel, _, wert = teil.strip().partition(":")
        k, v = schluessel.strip().lower(), wert.strip()
        if k == "hash" and v:
            daten["hashes"].append(v)
        elif k in {"img", "xml", "txt", "dhash"} and v:
            daten["hashes"].append(f"{k}:{v}")
        elif k and v:
            daten[k] = v
    return daten


def lese_bestehende_einheiten(markdown_text):
    """Extrahiert fertige `brain-unit`-Blöcke (ohne `status: offen`) sowie Zusatzabschnitte aus Sidecar/Import."""
    ergebnis = {
        "nach_img": {}, "nach_xml": {}, "nach_txt": {}, "nach_dhash": {}, "anker_nach_nr": {},
        "kurzfassung": "", "eingebunden_in": "", "entspricht": "",
    }
    if not markdown_text:
        return ergebnis
    rumpf = koerper(markdown_text)
    eingebunden = re.search(r"^\*\*Eingebunden in:\*\*.*$", rumpf, re.MULTILINE)
    if eingebunden:
        ergebnis["eingebunden_in"] = eingebunden.group(0).strip()
    entspricht = re.search(r"^\*\*Entspricht:\*\*.*$", rumpf, re.MULTILINE)
    if entspricht:
        ergebnis["entspricht"] = entspricht.group(0).strip()
    kurz = re.search(r"^##\s+Kurzfassung\b.*$", rumpf, re.MULTILINE | re.DOTALL)
    if kurz:
        ergebnis["kurzfassung"] = kurz.group(0).strip()

    bereich = rumpf.split(ENDE_MARKER, 1)[0]
    if kurz and ENDE_MARKER not in rumpf and UNIT_ENDE_MARKER not in rumpf:
        bereich = rumpf[: kurz.start()]
    for m_anker in re.finditer(r"^###\s+(?:Folie|Seite)\s+(\d+)\b[^\n]*?(\s+\^[A-Za-z0-9-]+)[ \t]*$", rumpf, re.MULTILINE):
        ergebnis["anker_nach_nr"][int(m_anker.group(1))] = m_anker.group(2).strip()
    treffer = list(UNIT_KOMMENTAR.finditer(bereich))
    for idx, match in enumerate(treffer):
        ende = treffer[idx + 1].start() if idx + 1 < len(treffer) else len(bereich)
        roh_abschnitt = bereich[match.end():ende]
        if UNIT_ENDE_MARKER in roh_abschnitt:
            roh_abschnitt = roh_abschnitt.split(UNIT_ENDE_MARKER, 1)[0]
        inhalt = roh_abschnitt.strip()
        meta = _parse_meta_attribute(match.group(2))
        if meta.get("status") == "offen" or not inhalt:
            continue
        hashes = meta["hashes"]
        img_h = next((h for h in hashes if h.startswith("img:")), None)
        xml_h = next((h for h in hashes if h.startswith("xml:")), None)
        txt_h = next((h for h in hashes if h.startswith("txt:")), None)
        dhash_h = next((h for h in hashes if h.startswith("dhash:")), None)
        if img_h:
            ergebnis["nach_img"][img_h] = inhalt
        if xml_h:
            ergebnis["nach_xml"][xml_h] = (img_h, dhash_h, inhalt)
        if txt_h:
            ergebnis["nach_txt"][txt_h] = inhalt
        if dhash_h:
            ergebnis["nach_dhash"][dhash_h] = inhalt
    return ergebnis


def sammel_vault_einheiten_cache(vault_pfad, ausnahme_pfad=None):
    """Liest vorhandene `brain-unit`-Blöcke aus Eingang, Importen und Teamwissen für dateiübergreifendes Caching."""
    cache = {"nach_img": {}, "nach_xml": {}, "nach_txt": {}, "nach_dhash": {}}
    if vault_pfad is None or not Path(vault_pfad).is_dir():
        return cache
    ausnahme = Path(ausnahme_pfad).resolve() if ausnahme_pfad and Path(ausnahme_pfad).exists() else None
    vault = Path(vault_pfad)
    for ordner in ("1 📥 Eingang", "2 🔄 Importe", "3 📖 Wiki", "4 🛠️ Arbeitsraum"):
        wurzel = vault / nfc(ordner)
        if not wurzel.is_dir():
            continue
        for md in wurzel.rglob("*.md"):
            if md.is_symlink() or (ausnahme is not None and md.resolve() == ausnahme):
                continue
            try:
                roh = md.read_text(encoding="utf-8")
            except OSError:
                continue
            if "<!-- brain-unit:" not in roh:
                continue
            teil = lese_bestehende_einheiten(roh)
            for feld in ("nach_img", "nach_xml", "nach_txt", "nach_dhash"):
                for k, v in teil[feld].items():
                    cache[feld].setdefault(k, v)
    return cache


def _normalisiere_innere_ueberschriften(zeilen, kopf_titel=""):
    """Bereinigt Inline-`####`, stuft `#`–`###` auf `####` herab und entfernt doppelte Titelblöcke."""
    titel_norm = re.sub(r"\s+", " ", kopf_titel).strip().casefold()
    normiert, in_code, skip_naechste = [], False, False
    for idx, z in enumerate(zeilen):
        if skip_naechste:
            skip_naechste = False
            continue
        if z.lstrip().startswith("```"):
            in_code = not in_code
            normiert.append(z)
            continue
        if not in_code:
            inline_h = re.match(r"^([^#\n][^\n]*?)\s*[–—-]\s*#{1,6}\s+(.+)$", z)
            if inline_h:
                z = f"#### {inline_h.group(1).strip()}: {inline_h.group(2).strip()}"
            m = re.match(r"^(#{1,4})(\s+.+)$", z)
            if m:
                z = "####" + m.group(2)
                h_txt = m.group(2).strip().rstrip(":").casefold()
                naechste = zeilen[idx + 1].strip() if idx + 1 < len(zeilen) else ""
                if h_txt in {"titel", "haupttitel", "folientitel"} and titel_norm and (
                    re.sub(r"\s+", " ", naechste).casefold() == titel_norm
                ):
                    skip_naechste = True
                    continue
        normiert.append(z)
    return normiert


def renummeriere_einheit_kopf(inhalt, nummer, einheit_typ, titel="", anker=""):
    zeilen = inhalt.strip().splitlines()
    anker_zusatz = f" {anker.strip()}" if anker and anker.strip() else ""
    if einheit_typ == "bild":
        if zeilen and BILD_KOPF_ZEILE.match(zeilen[0]):
            zeilen = zeilen[1:]
        return "\n".join(_normalisiere_innere_ueberschriften(zeilen)).strip()
    wort = "Folie" if einheit_typ == "folie" else "Seite"
    if zeilen and KOPF_ZEILE.match(zeilen[0]):
        kopf_zeile = re.sub(r"^###\s+(?:Folie|Seite)\s+\d+", f"### {wort} {nummer}", zeilen[0], count=1)
        ext_titel = kopf_zeile.partition(":")[2].strip() if ":" in kopf_zeile else titel
        if anker_zusatz and anker.strip() not in kopf_zeile:
            kopf_zeile = kopf_zeile.rstrip() + anker_zusatz
        rumpf = _normalisiere_innere_ueberschriften(zeilen[1:], ext_titel)
        return "\n".join([kopf_zeile, *rumpf]).strip()
    kopf = f"### {wort} {nummer}: {titel.strip()}" if titel and titel.strip() else f"### {wort} {nummer}"
    rumpf = _normalisiere_innere_ueberschriften(zeilen, titel)
    return f"{kopf}{anker_zusatz}\n\n" + "\n".join(rumpf).strip()


def ergaenze_vortragsnotizen(inhalt, notizen):
    kern = VORTRAGSNOTIZEN_BLOCK.sub("", inhalt.strip()).rstrip()
    sauber = (notizen or "").strip()
    if not sauber:
        return kern
    return f"{kern}\n\n**Vortragsnotizen:**\n{sauber}"


def validiere_vision_baustein(inhalt, nummer):
    """Erzwingt nicht-leere Blöcke `**Bildbeschreibung:**` und `**Text & Struktur:**`."""
    bild, text = BILD_PFLICHT.search(inhalt or ""), TEXT_PFLICHT.search(inhalt or "")
    bild_ok = bool(bild and re.sub(r"\s+", "", bild.group(1)))
    text_ok = bool(text and re.sub(r"\s+", "", text.group(1)))
    if not bild_ok or not text_ok:
        fehlt = [n for ok, n in ((bild_ok, "**Bildbeschreibung:**"), (text_ok, "**Text & Struktur:**")) if not ok]
        raise VisuellFehler(f"Einheit {nummer}: Pflichtabschnitt(e) fehlen oder sind leer ({', '.join(fehlt)}).")


def formatiere_einheit_kommentar(nummer, art, hashes, *, offen=False):
    status = ["status: offen"] if offen else []
    teile = [f"brain-unit: {nummer}", f"art: {art}", *status, *(f"hash: {h}" for h in hashes if h)]
    return f"<!-- {' | '.join(teile)} -->"


TOC_SCHWELLE_EINHEITEN = 15


def _baue_einheiten_verzeichnis(bloecke):
    zeilen = [f"### Verzeichnis ({len(bloecke)} Einheiten – für gezieltes Lesen per `view_range`)"]
    for e in bloecke:
        erste = next((z.strip() for z in e["inhalt"].splitlines() if z.strip()), "")
        m = re.match(r"^###\s+((?:Folie|Seite)\s+\d+(?::\s*[^\n^]+)?)", erste)
        nr = e["nummer"]
        zeilen.append(f"- {m.group(1).strip() if m else f'Einheit {nr}'}")
    return "\n".join(zeilen)


def baue_wiedergabe_block(bloecke):
    """Setzt kommentierte Einheitenblöcke samt optionalem Kurzverzeichnis (> 15) und Endmarker zusammen."""
    teile = [_baue_einheiten_verzeichnis(bloecke)] if len(bloecke) > TOC_SCHWELLE_EINHEITEN else []
    for e in bloecke:
        kopf = formatiere_einheit_kommentar(e["nummer"], e["art"], e["hashes"], offen=e.get("offen", False))
        teile.append(f"{kopf}\n{e['inhalt'].strip()}")
    return "\n\n".join(teile) + f"\n{ENDE_MARKER}"


def bestimme_konvertierungsart(einheiten, *, hat_offene=False):
    if hat_offene:
        return "vision_offen"
    arten = {e["art"] for e in einheiten}
    return "vision" if arten == {"vision"} else "pdfium" if arten == {"text"} else "hybrid"


def worker_analyse_und_render(quelldatei, out_dir=None, bekannte_json="", zwischen_pdf=None):
    """Läuft isoliert in `sandbox-exec`: klassifiziert Quelle, hasht Einheiten und rendert offene PNGs."""
    pfad = Path(quelldatei)
    bekannte = json.loads(bekannte_json) if bekannte_json else {"img": [], "xml": [], "txt": [], "dhash": {}}
    bekannte_img = set(bekannte.get("img", ()))
    bekannte_xml = set(bekannte.get("xml", ()))
    bekannte_dhash = bekannte.get("dhash") or {}
    endung = pfad.suffix.lower()
    ziel_dir = Path(out_dir) if out_dir else None

    if endung == ".pptx":
        folien = pptx_folien_xml_infos(pfad)
        einheiten = [
            {"nummer": f["nummer"], "pdf_seite": f["pdf_seite"], "art": "vision",
             "einheit_typ": "folie", "xml_hash": f["xml_hash"], "notizen": f["notizen"], "text": f["rohtext"]}
            for f in folien
        ]
        offene_nr = {e["nummer"] for e in einheiten if e["xml_hash"] not in bekannte_xml}
        if offene_nr and zwischen_pdf is not None:
            rendere_pdf_auswahl_lokal(
                Path(zwischen_pdf), einheiten, ziel_dir, bekannte_img, offene_nr,
                bekannte_dhash=bekannte_dhash,
            )
        return {"format": "pptx", "einheiten": einheiten}

    if endung == ".pdf":
        einheiten = analysiere_pdf_seiten_lokal(pfad)
        for e in einheiten:
            if e["art"] == "text":
                e["txt_hash"] = berechne_text_hash(e["text"])
        if any(e["art"] == "vision" for e in einheiten):
            rendere_pdf_auswahl_lokal(
                pfad, einheiten, ziel_dir, bekannte_img, bekannte_dhash=bekannte_dhash
            )
        return {"format": "pdf", "einheiten": einheiten}

    if endung in RASTER_BILD_FORMATE:
        einheiten = verarbeite_einzelbild_lokal(pfad, ziel_dir, bekannte_img)
        return {"format": "bild", "einheiten": einheiten}

    raise VisuellFehler(
        f"Nicht als visuelle Sandbox-Quelle unterstützt: {endung} "
        "(SVG wird aus Sicherheitsgründen nicht außerhalb der Sandbox rasterisiert)."
    )

