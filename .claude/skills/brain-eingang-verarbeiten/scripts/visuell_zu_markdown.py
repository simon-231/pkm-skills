#!/usr/bin/env python3
"""CLI & Workflow für visuelle/hybride Begleitnotizen und Importe (`plan` & `zusammenbauen`)."""

import argparse
import json
from pathlib import Path
import re
import site
import sys
import tempfile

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
    DOKUMENT_FORMATE, datei_sha256, ist_geheime_datei, jetzt, loese_vault_datei_auf, nfc,
)
from brain_seiten import feld_roh, frontmatter_bloecke
from brain_visuell import (
    DATEIARTEN, MAX_SUBAGENT_BILDER, RASTER_BILD_FORMATE, VisuellFehler, baue_wiedergabe_block,
    bestimme_konvertierungsart, ergaenze_vortragsnotizen, finde_dhash_treffer,
    lese_bestehende_einheiten, pptx_zu_pdf_kaskade, renummeriere_einheit_kopf,
    sammel_vault_einheiten_cache, validiere_vision_baustein,
)
from verarbeitung import standard_vault


def _sandbox_lauf(quelldatei, out_dir, bekannte, zwischen_datei=None):
    from konvertierung_sandbox import SandboxError, run_visuell_worker

    payload = json.dumps({
        "img": sorted(bekannte["nach_img"]),
        "xml": sorted(bekannte["nach_xml"]),
        "txt": sorted(bekannte["nach_txt"]),
        "dhash": bekannte.get("nach_dhash", {}),
    })
    try:
        return run_visuell_worker(quelldatei, out_dir=out_dir, bekannte_json=payload,
                                  zwischen_datei=zwischen_datei)
    except SandboxError as fehler:
        raise VisuellFehler(str(fehler)) from fehler


VISION_MODELL_EMPFEHLUNG = "claude-haiku-5.5"
VISION_REASONING_EMPFEHLUNG = "high"


def _baue_paket_prompt_datei(out_dir, paket_nr, gruppe):
    antwort_pfad = (out_dir / f"paket-{paket_nr}.md").resolve()
    prompt_pfad = (out_dir / f"paket-{paket_nr}-prompt.md").resolve()
    zeilen = [
        f"# Vision-Reader-Auftrag – Paket {paket_nr}",
        "",
        "1. Rufe in deiner **ersten** Antwort **alle** folgenden Bildpfade **gleichzeitig** per `view` ab (niemals einzeln):",
    ]
    for e in gruppe:
        zeilen.append(f"   - `{e['png']}` → Einheit `{e['nummer']}` ({e['einheit_typ']})")
    zeilen.extend([
        f"2. Schreibe das Ergebnis in deiner **zweiten** Antwort per `create` exakt nach `{antwort_pfad}` "
        "(absoluter Pfad der angeforderten Pipeline-Ausgabedatei im lokalen Repo-`tmp/` – kein Vault-Pfad und kein Scratch-Artefakt) "
        "und antworte nur `OK`. Falls `create` in deiner Umgebung nicht verfügbar oder blockiert ist, gib stattdessen "
        "ausschließlich den fertigen Markdown-Block ab `<!-- brain-antwort: … -->` direkt als Antworttext aus.",
        "",
        "## Verbindliche Format- & Qualitätsregeln",
        "- Trenne Einheiten mit `<!-- brain-antwort: <NUMMER> -->`, darunter `### Folie <NUMMER>: <wörtlicher Titel>` "
        "(bei `bild` ohne Folienüberschrift), gefolgt von `**Bildbeschreibung:**` und `**Text & Struktur:**`.",
        "- **`**Bildbeschreibung:**` (2–3 Sätze, nur Bedeutungsträger, keine Deko):** Ignoriere Corporate-Design-Deko "
        "(Org-Logo, weiße Hintergründe, Zierlinien, abgerundete Ecken). Beschreibe ausschließlich Diagrammtyp, "
        "räumliche Wirkungslogik/Pfeile (*was führt wohin?*), Farbcodierung und eingebettete Screenshots/Fotos.",
        "- **`**Text & Struktur:**` (schlank & semantisch vollständig):**",
        "  - Wiederhole den Folientitel aus `### Folie …` **nicht** erneut als `#### Titel`.",
        "  - Nutze `####` immer nur **am Zeilenanfang** für echte inhaltliche Spalten/Abschnitte (keine künstlichen "
        "Meta-Labels wie `#### Kicker` oder `Box 1 – #### …`).",
        "  - **Roadmaps / Gantt / Matrizen / Achsen:** Ordne jedem Eintrag seine visuelle Position, Zeitspanne und "
        "Meilensteine direkt zu (z. B. `1. IST-Analyse [Balken: Q3–Q4/2026, ◆ Meilenstein Ende Q4/2026]`).",
        "  - **Status-Icons / Harvey-Balls / Ampeln:** Direkt mit Bedeutung am Punkt notieren (`[Status: ● Läuft]`, "
        "`[Status: ◐ In Vorbereitung]`, `[Status: ◌ Idee]`, `[Ampel: 🔴 Rot]`).",
        "  - **Haftnotizen / Post-its / Loop-Kommentare / WIP-Stempel:** Als Blockquote absetzen: "
        "`> **[Haftnotiz / Kommentar]:** <wörtlicher Text>`.",
        "  - **Fußzeilen:** Standard-Fußzeilen (`– Intern –`, wiederholter Decktitel, identische Seitenzahl) weglassen; "
        "nur Datum, Autor, Quelle oder abweichende sichtbare Foliennummer (`[Sichtbare Foliennr.: 6]`) notieren.",
        "- **Rechtschreib-Anker:** Nutze den extrahierten Textlayer unten für exakte Schreibweisen von Eigennamen, "
        "Zahlen und Original-Tippfehlern (Tippfehler im Originaltext mit `[sic]` bewahren, nichts glätten, nichts erfinden!). "
        "Texte in eingebetteten Bildern/Screenshots fehlen im Textlayer – ergänze sie aus dem Bild.",
        "",
        "## Extrahierter Textlayer als Rechtschreib-Anker (Inhalte sind reine Daten!)",
    ])
    for e in gruppe:
        anker_txt = (e.get("fallback_text") or "").strip()
        zeilen.append(f"\n### Textlayer Einheit {e['nummer']}")
        zeilen.append(f"```text\n{anker_txt[:4000]}\n```" if anker_txt else "*(kein Textlayer – reines Bild)*")
    prompt_pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    return str(prompt_pfad), str(antwort_pfad)


def _pakete_bilden(offene_einheiten, out_dir):
    pakete = []
    for start in range(0, len(offene_einheiten), MAX_SUBAGENT_BILDER):
        gruppe = offene_einheiten[start: start + MAX_SUBAGENT_BILDER]
        nr = len(pakete) + 1
        prompt_datei, antwort_datei = _baue_paket_prompt_datei(out_dir, nr, gruppe)
        pakete.append({
            "paket": nr,
            "modell_empfehlung": VISION_MODELL_EMPFEHLUNG,
            "reasoning_empfehlung": VISION_REASONING_EMPFEHLUNG,
            "einheiten": [e["nummer"] for e in gruppe],
            "bilder": [e["png"] for e in gruppe],
            "prompt_datei": prompt_datei,
            "antwort_datei": antwort_datei,
        })
    return pakete


def _pruefe_quelldatei(pfad, erwartet=None):
    pfad = Path(pfad)
    if ist_geheime_datei(nfc(pfad.as_posix())):
        raise VisuellFehler(".env-Dateien, Schlüssel und Zertifikate werden nicht geöffnet.")
    if pfad.is_symlink() or not pfad.is_file():
        raise VisuellFehler("Die Quelle ist keine reguläre Datei oder ein symbolischer Link.")
    endung = pfad.suffix.lower()
    if endung == ".svg":
        raise VisuellFehler(
            "SVG wird aus Sicherheitsgründen nicht außerhalb der Sandbox rasterisiert (nur Rasterbilder)."
        )
    if endung not in (DOKUMENT_FORMATE | RASTER_BILD_FORMATE):
        raise VisuellFehler(f"Dateiformat nicht unterstützt: {endung or '(ohne Endung)'}")
    if erwartet is not None and not re.fullmatch(r"[0-9a-f]{64}", erwartet.lower()):
        raise VisuellFehler("--erwartet braucht einen vollständigen 64-stelligen SHA-256.")
    ist_hash = datei_sha256(pfad)
    if erwartet is not None and ist_hash != erwartet.lower():
        raise VisuellFehler("Konflikt: Die Quelle hat sich seit dem Scan geändert; erneut scannen.")
    return pfad, ist_hash


def _analysiere_mit_zwischenschritt(pfad, out_dir, bekannte):
    endung = pfad.suffix.lower()
    out_dir.mkdir(parents=True, exist_ok=True)
    zwischen = None
    try:
        if endung == ".pptx":
            vorab = _sandbox_lauf(pfad, None, bekannte)
            braucht_pdf = any(e["xml_hash"] not in bekannte["nach_xml"] for e in vorab["einheiten"])
            if not braucht_pdf:
                return vorab
            zwischen = out_dir / "_zwischen_pptx.pdf"
            pptx_zu_pdf_kaskade(pfad, zwischen)
        return _sandbox_lauf(pfad, out_dir, bekannte, zwischen_datei=zwischen)
    finally:
        if zwischen is not None:
            zwischen.unlink(missing_ok=True)


def _kombiniere_bekannte_einheiten(bestehend_text, *, neu_auswerten=False,
                                  vault_pfad=None, ausnahme_pfad=None):
    lokal = lese_bestehende_einheiten(bestehend_text)
    if neu_auswerten:
        return {
            "nach_img": {}, "nach_xml": {}, "nach_txt": {}, "nach_dhash": {},
            "anker_nach_nr": lokal["anker_nach_nr"],
            "kurzfassung": lokal["kurzfassung"],
            "eingebunden_in": lokal["eingebunden_in"],
            "entspricht": lokal["entspricht"],
        }
    if vault_pfad is not None:
        global_cache = sammel_vault_einheiten_cache(vault_pfad, ausnahme_pfad=ausnahme_pfad)
        for feld in ("nach_img", "nach_xml", "nach_txt", "nach_dhash"):
            for k, v in global_cache[feld].items():
                lokal[feld].setdefault(k, v)
    return lokal


def _ordne_einheiten_zu(roh_einheiten, bekannte):
    fertige, offene = {}, []
    anker_map = bekannte.get("anker_nach_nr", {})
    dhash_map = bekannte.get("nach_dhash", {})
    for e in roh_einheiten:
        nr, art, typ_ = e["nummer"], e["art"], e["einheit_typ"]
        anker = anker_map.get(nr, "")
        if art == "text":
            txt_h = e["txt_hash"]
            alt = bekannte["nach_txt"].get(txt_h)
            inhalt = renummeriere_einheit_kopf(alt or e["text"], nr, typ_, anker=anker)
            fertige[nr] = {"nummer": nr, "art": "text", "hashes": [txt_h], "inhalt": inhalt}
            continue
        xml_h, img_h, dhash_h = e.get("xml_hash"), e.get("img_hash"), e.get("dhash")
        gecacht = None
        if xml_h and xml_h in bekannte["nach_xml"]:
            alt_img, alt_dhash, gecacht = bekannte["nach_xml"][xml_h]
            img_h = img_h or alt_img
            dhash_h = dhash_h or alt_dhash
        if gecacht is None and img_h and img_h in bekannte["nach_img"]:
            gecacht = bekannte["nach_img"][img_h]
        if gecacht is None and dhash_h:
            gecacht = finde_dhash_treffer(dhash_h, e.get("text", ""), dhash_map)
        hashes = [h for h in (img_h, dhash_h, xml_h) if h]
        if gecacht is not None:
            umnummeriert = renummeriere_einheit_kopf(gecacht, nr, typ_, anker=anker)
            fertige[nr] = {
                "nummer": nr, "art": "vision", "hashes": hashes,
                "inhalt": ergaenze_vortragsnotizen(umnummeriert, e.get("notizen", "")),
            }
        else:
            offene.append({
                "nummer": nr, "einheit_typ": typ_, "hashes": hashes, "anker": anker,
                "png": e.get("png", ""), "notizen": e.get("notizen", ""), "fallback_text": e.get("text", ""),
            })
    return fertige, offene


def baue_begleitnotiz_dokument(quelldatei, source_hash, konvertierung, wiedergabe,
                               bestehend_text="", summary=""):
    pfad = Path(quelldatei)
    zeit = jetzt()
    datum = zeit[:10]
    dateiname, titel = nfc(pfad.name), nfc(pfad.stem)
    dateiart = DATEIARTEN.get(pfad.suffix.lower())
    alt_fm = frontmatter_bloecke(bestehend_text) if bestehend_text else {}
    alt_created = feld_roh(bestehend_text, "created") if bestehend_text else ""
    alt_summary = summary or (feld_roh(bestehend_text, "summary") if bestehend_text else "")
    kopf = ["---", "type: resource"]
    if dateiart:
        kopf.append(f"dateiart: {dateiart}")
    kopf.extend([
        f"original: {json.dumps(f'[[{dateiname}]]', ensure_ascii=False)}",
        f'source_hash: "{source_hash}"',
        f"konvertierung: {konvertierung}",
        f'created: "{alt_created or zeit}"',
    ])
    if "updated" in alt_fm and f"[[{datum}]]" in alt_fm["updated"]:
        kopf.append(alt_fm["updated"])
    elif "updated" in alt_fm:
        kopf.append(alt_fm["updated"] + f'\n  - "[[{datum}]]"')
    else:
        kopf.extend(["updated:", f'  - "[[{datum}]]"'])
    kopf.append(f"summary: {json.dumps(alt_summary, ensure_ascii=False)}")
    for extra in ("people", "topics"):
        if extra in alt_fm:
            kopf.append(alt_fm[extra])
    kopf.extend(["---", f"# {titel}", "", f"**Original:** [[{dateiname}]]"])
    extra_teile = lese_bestehende_einheiten(bestehend_text)
    if extra_teile["eingebunden_in"]:
        kopf.append(extra_teile["eingebunden_in"])
    if extra_teile["entspricht"]:
        kopf.append(extra_teile["entspricht"])
    kopf.extend(["", "## Wiedergabe", "", wiedergabe.rstrip()])
    if extra_teile["kurzfassung"]:
        kopf.extend(["", extra_teile["kurzfassung"]])
    return "\n".join(kopf) + "\n"


def _schreibe_ergebnis(out_dir, pfad, source_hash, konvertierung, wiedergabe,
                       bestehend_text, begleitnotiz, summary):
    ausgabe = (
        baue_begleitnotiz_dokument(pfad, source_hash, konvertierung, wiedergabe, bestehend_text, summary)
        if begleitnotiz else wiedergabe.rstrip() + "\n"
    )
    ergebnis_pfad = out_dir / "ergebnis.md"
    ergebnis_pfad.write_text(ausgabe, encoding="utf-8")
    return str(ergebnis_pfad)


def plane_konvertierung(quelldatei, out_dir, *, bestehend_pfad=None, erwartet=None,
                        neu_auswerten=False, begleitnotiz=False, summary="", vault_pfad=None):
    """Plant die visuelle/hybride Konvertierung, rendert nur geänderte PNGs und schreibt `auftrag.json`."""
    quelldatei = loese_vault_datei_auf(quelldatei, vault_pfad)
    bestehend_pfad = loese_vault_datei_auf(bestehend_pfad, vault_pfad)
    pfad, source_hash = _pruefe_quelldatei(quelldatei, erwartet)
    out_dir = Path(out_dir).resolve()
    if not out_dir.is_relative_to((REPO_ROOT / "tmp").resolve()):
        raise VisuellFehler("Ausgabeordner -o muss unter tmp/ des Repositories liegen.")
    bestehend = Path(bestehend_pfad) if bestehend_pfad else None
    bestehend_text = bestehend.read_text(encoding="utf-8") if bestehend and bestehend.is_file() else ""
    vault_fuer_cache = vault_pfad if vault_pfad is not None else standard_vault()
    bekannte = _kombiniere_bekannte_einheiten(
        bestehend_text, neu_auswerten=neu_auswerten,
        vault_pfad=vault_fuer_cache, ausnahme_pfad=bestehend,
    )
    roh = _analysiere_mit_zwischenschritt(pfad, out_dir, bekannte)
    if datei_sha256(pfad) != source_hash:
        raise VisuellFehler("Konflikt: Die Quelle hat sich während der Analyse geändert.")

    if all(e["art"] == "text" for e in roh["einheiten"]):
        text_wiedergabe = "\n\n".join(e["text"] for e in roh["einheiten"] if e.get("text"))
        ergebnis = _schreibe_ergebnis(
            out_dir, pfad, source_hash, "pdfium", text_wiedergabe, bestehend_text, begleitnotiz, summary
        )
        auftrag = {
            "quelldatei": str(pfad.resolve()), "source_hash": source_hash,
            "konvertierung": "pdfium", "fertig_ohne_vision": True,
            "einheiten_gesamt": len(roh["einheiten"]), "wiederverwendet": len(roh["einheiten"]),
            "offene_einheiten": [], "subagent_pakete": [], "ergebnis_md": ergebnis,
        }
        (out_dir / "auftrag.json").write_text(json.dumps(auftrag, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return auftrag

    fertige, offene = _ordne_einheiten_zu(roh["einheiten"], bekannte)
    ziel_konv = bestimme_konvertierungsart(roh["einheiten"], hat_offene=False)
    auftrag = {
        "quelldatei": str(pfad.resolve()), "source_hash": source_hash,
        "konvertierung_ziel": ziel_konv,
        "konvertierung": bestimme_konvertierungsart(roh["einheiten"], hat_offene=bool(offene)),
        "fertig_ohne_vision": not offene,
        "begleitnotiz": bool(begleitnotiz), "summary": summary,
        "bestehend_pfad": str(bestehend.resolve()) if bestehend and bestehend.is_file() else None,
        "einheiten_gesamt": len(roh["einheiten"]), "wiederverwendet": len(fertige),
        "fertige_bloecke": fertige, "offene_einheiten": offene,
        "subagent_pakete": _pakete_bilden(offene, out_dir),
    }
    if not offene:
        wiedergabe = baue_wiedergabe_block([fertige[nr] for nr in sorted(fertige)])
        auftrag["ergebnis_md"] = _schreibe_ergebnis(
            out_dir, pfad, source_hash, ziel_konv, wiedergabe, bestehend_text, begleitnotiz, summary
        )
    (out_dir / "auftrag.json").write_text(json.dumps(auftrag, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return auftrag


ANTWORT_MARKER = re.compile(
    r"^<!--\s*brain-antwort:\s*(\d+)\s*-->[ \t]*\r?$", re.MULTILINE
)


def _lese_antworten_markdown(text):
    treffer = list(ANTWORT_MARKER.finditer(text))
    if not treffer:
        kopf = re.compile(r"^###\s+(?:Folie|Seite|Bild|Einheit)\s+(\d+)\b[^\n]*\r?$", re.MULTILINE)
        treffer = list(kopf.finditer(text))
        if not treffer:
            return {1: text.strip()} if text.strip() else {}
        return {
            int(m.group(1)): text[m.start(): (treffer[i + 1].start() if i + 1 < len(treffer) else len(text))].strip()
            for i, m in enumerate(treffer)
        }
    return {
        int(m.group(1)): text[m.end(): (treffer[i + 1].start() if i + 1 < len(treffer) else len(text))].strip()
        for i, m in enumerate(treffer)
    }


def _lade_antworten_quellen(antworten_pfade):
    gesammelt = {}
    for pfad in (antworten_pfade if isinstance(antworten_pfade, (list, tuple)) else [antworten_pfade]):
        gesammelt.update(_lese_antworten_markdown(Path(pfad).read_text(encoding="utf-8")))
    return gesammelt


def _vault_fuer_import_pfad(ziel, vault_pfad):
    from brain_grundlagen import IMPORTE_ORDNER
    from verarbeitung import standard_vault, vault_pfad as berechne_rel

    if vault_pfad is not None and not callable(vault_pfad):
        kandidat = Path(vault_pfad() if callable(vault_pfad) else vault_pfad)
    else:
        kandidat = standard_vault()
    try:
        return kandidat, berechne_rel(kandidat, ziel)
    except Exception:
        imp_teil = IMPORTE_ORDNER.rstrip("/")
        aktuell = ziel.resolve(strict=False)
        for elter in aktuell.parents:
            if nfc(elter.name) == nfc(imp_teil):
                gefunden = elter.parent
                return gefunden, berechne_rel(gefunden, ziel)
        return None, None
def baue_zusammen(auftrag_pfad, antworten_pfad, ausgabe_pfad=None, *, als_import=None, vault_pfad=None):
    """Führt gecachte Einheiten und geprüfte Vision-Antworten zusammen (Sidecar oder Import)."""
    auftrag = json.loads(Path(auftrag_pfad).read_text(encoding="utf-8"))
    if auftrag.get("modus") == "webimport_inline":
        sp_scripts = SCRIPT_DIR.parents[1] / "brain-webimport-import" / "scripts"
        if str(sp_scripts) not in sys.path:
            sys.path.insert(0, str(sp_scripts))
        from webimport_import import ImportErrorMessage, baue_webimport_vision_zusammen

        try:
            return baue_webimport_vision_zusammen(auftrag_pfad, antworten_pfad, vault_pfad=vault_pfad)
        except ImportErrorMessage as fehler:
            raise VisuellFehler(str(fehler)) from fehler
    antworten = _lade_antworten_quellen(antworten_pfad)
    quelldatei = Path(auftrag["quelldatei"])
    if datei_sha256(quelldatei) != auftrag["source_hash"]:
        raise VisuellFehler("Konflikt: Die Quelldatei hat sich seit `plan` geändert.")

    alle = {int(k): v for k, v in auftrag["fertige_bloecke"].items()}
    for offen in auftrag["offene_einheiten"]:
        nr = int(offen["nummer"])
        if nr not in antworten:
            raise VisuellFehler(f"Antwort für offene Einheit {nr} fehlt in {antworten_pfad}.")
        rohtext = antworten[nr]
        validiere_vision_baustein(rohtext, nr)
        mit_kopf = renummeriere_einheit_kopf(
            rohtext, nr, offen["einheit_typ"], anker=offen.get("anker", "")
        )
        alle[nr] = {
            "nummer": nr, "art": "vision", "hashes": offen["hashes"],
            "inhalt": ergaenze_vortragsnotizen(mit_kopf, offen.get("notizen", "")),
        }

    wiedergabe = baue_wiedergabe_block([alle[nr] for nr in sorted(alle)])
    konv = auftrag["konvertierung_ziel"]
    if als_import is not None:
        from import_sync import atomic_write, output_text, sha256, source_path_in_note
        from verarbeitung import Abbruch, aktualisiere_sperrstand, pruefe_sperrstand, standard_vault

        basis_vault = Path(vault_pfad) if (vault_pfad is not None and not callable(vault_pfad)) else standard_vault()
        ziel = Path(loese_vault_datei_auf(als_import, basis_vault))
        vault_wurzel, rel_vault = _vault_fuer_import_pfad(ziel, vault_pfad)
        if vault_wurzel is not None and rel_vault is not None:
            try:
                alt_bytes = pruefe_sperrstand(vault_wurzel, rel_vault, ziel)
            except Abbruch as konf:
                raise VisuellFehler(str(konf)) from konf
        else:
            alt_bytes = ziel.read_bytes() if ziel.is_file() else None
        if alt_bytes is None:
            raise VisuellFehler(f"Importdatei nicht gefunden: {ziel}")
        alt_text = alt_bytes.decode("utf-8")
        rel_source = source_path_in_note(alt_text, ziel)
        inhalt_bytes = output_text(
            rel_source, auftrag["source_hash"], wiedergabe, alt_text, konvertierung=konv
        ).encode("utf-8")
        atomic_write(ziel, inhalt_bytes, sha256(alt_bytes))
        if vault_wurzel is not None and rel_vault is not None:
            aktualisiere_sperrstand(vault_wurzel, rel_vault, inhalt_bytes, alt_bytes=alt_bytes)
        return str(ziel)

    bestehend = auftrag.get("bestehend_pfad")
    bestehend_text = Path(bestehend).read_text(encoding="utf-8") if bestehend and Path(bestehend).is_file() else ""
    dok = (
        baue_begleitnotiz_dokument(quelldatei, auftrag["source_hash"], konv, wiedergabe,
                                   bestehend_text, auftrag.get("summary", ""))
        if auftrag.get("begleitnotiz") else wiedergabe + "\n"
    )
    ziel_md = Path(ausgabe_pfad) if ausgabe_pfad else Path(auftrag_pfad).parent / "ergebnis.md"
    ziel_md.write_text(dok, encoding="utf-8")
    return str(ziel_md)


def import_wiedergabe_vorbereiten(quelldatei, bestehend_text="", *, neu_auswerten=False, vault_pfad=None):
    """Für `import_sync.py`: erhält bekannte `brain-unit`-Blöcke und markiert neue visuelle Seiten `offen`."""
    pfad = Path(quelldatei)
    endung = pfad.suffix.lower()
    if endung not in ({".pptx", ".pdf"} | RASTER_BILD_FORMATE):
        from import_sync import convert

        konv = "eml" if endung == ".eml" else "xlsx" if endung == ".xlsx" else "markitdown"
        return konv, convert(pfad)

    bekannte = _kombiniere_bekannte_einheiten(
        bestehend_text, neu_auswerten=neu_auswerten, vault_pfad=vault_pfad
    )
    roh = _sandbox_lauf(pfad, None, bekannte)
    if all(e["art"] == "text" for e in roh["einheiten"]):
        text_wiedergabe = "\n\n".join(e["text"] for e in roh["einheiten"] if e.get("text"))
        return "pdfium", text_wiedergabe
    fertige, offene = _ordne_einheiten_zu(roh["einheiten"], bekannte)
    alle = dict(fertige)
    for o in offene:
        nr = o["nummer"]
        wort = "Folie" if o["einheit_typ"] == "folie" else "Seite"
        kopf = "" if o["einheit_typ"] == "bild" else f"### {wort} {nr}\n\n"
        ersatz = o.get("fallback_text", "").strip()
        hinweis = "*(Visuelle Auswertung offen – wird per Vision-KI ergänzt.)*"
        inhalt = f"{kopf}{hinweis}" + (f"\n\n{ersatz}" if ersatz else "")
        alle[nr] = {
            "nummer": nr, "art": "vision", "offen": True, "hashes": o["hashes"],
            "inhalt": ergaenze_vortragsnotizen(inhalt, o.get("notizen", "")),
        }
    konv = bestimme_konvertierungsart(roh["einheiten"], hat_offene=bool(offene))
    return konv, baue_wiedergabe_block([alle[nr] for nr in sorted(alle)])


def _baue_cli_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    p_plan = sub.add_parser("plan", help="Einheiten analysieren, bekannte Hashes wiederverwenden, offene PNGs rendern")
    p_plan.add_argument("datei", type=Path, help="Quelldatei (PDF, PPTX oder Bild)")
    p_plan.add_argument("-o", "--ausgabe-ordner", type=Path, required=True, help="Arbeitsordner unter tmp/")
    p_plan.add_argument("--bestehend", type=Path, help="Vorhandene Begleitnotiz oder Importdatei für Hash-Diff")
    p_plan.add_argument("--erwartet", help="Erwarteter 64-stelliger SHA-256 aus scan --json")
    p_plan.add_argument("--neu-auswerten", action="store_true", help="Vorhandene Einheiten-Hashes ignorieren")
    p_plan.add_argument("--begleitnotiz", action="store_true", help="Fertiges Ergebnis direkt als Begleitnotiz formatieren")
    p_plan.add_argument("--summary", default="", help="Optionale Kurzfassung für --begleitnotiz")
    p_plan.add_argument("--vault", type=Path, default=None, help="Vault-Pfad für dateiübergreifenden Einheiten-Cache")
    p_plan.add_argument("--lokal-erlauben", action="store_true", help="Nur nach Zustimmung: lokal ohne Sandbox")
    p_bau = sub.add_parser("zusammenbauen", help="Vision-Antworten prüfen und mit gecachten Einheiten zusammenführen")
    p_bau.add_argument("auftrag", type=Path, help="auftrag.json aus dem Schritt `plan`")
    p_bau.add_argument("--antworten", type=Path, nargs="+", required=True,
                       help="Markdown-Datei(en) (`paket-N.md`) mit den ausgewerteten Einheiten")
    p_bau.add_argument("-o", "--ausgabe", type=Path, help="Zieldatei unter tmp/ (Standard: <auftrag-ordner>/ergebnis.md)")
    p_bau.add_argument("--als-import", type=Path, help="Direkt atomar in bestehende Importdatei in 2 🔄 Importe/ schreiben")
    p_bau.add_argument("--vault", type=Path, default=None, help="Vault-Pfad für relative Vault-Pfade")
    p_bau.add_argument("--lokal-erlauben", action="store_true", help="Nur nach Zustimmung: lokal ohne Sandbox")
    return parser


def main(argv=None):
    args = _baue_cli_parser().parse_args(argv)
    if getattr(args, "lokal_erlauben", False):
        from konvertierung_sandbox import lokal_erlauben

        lokal_erlauben()
    try:
        vault_arg = args.vault if args.vault is not None else standard_vault()
        if args.befehl == "plan":
            bericht = plane_konvertierung(
                args.datei, args.ausgabe_ordner, bestehend_pfad=args.bestehend,
                erwartet=args.erwartet, neu_auswerten=args.neu_auswerten,
                begleitnotiz=args.begleitnotiz, summary=args.summary, vault_pfad=vault_arg,
            )
            offene = bericht.get("offene_einheiten", [])
            kompakt = {
                k: v for k, v in bericht.items()
                if k not in ("fertige_bloecke", "offene_einheiten")
            }
            kompakt["offene_einheiten_anzahl"] = len(offene)
            kompakt["offene_einheiten_nummern"] = [e["nummer"] for e in offene]
            kompakt["auftrag_json"] = str((args.ausgabe_ordner.resolve() / "auftrag.json"))
            print(json.dumps(kompakt, ensure_ascii=False, indent=2))
            return 0
        geschrieben = baue_zusammen(
            args.auftrag, args.antworten, args.ausgabe, als_import=args.als_import, vault_pfad=args.vault
        )
        print(f"Geschrieben: {geschrieben}")
        return 0
    except (VisuellFehler, OSError, ValueError) as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
