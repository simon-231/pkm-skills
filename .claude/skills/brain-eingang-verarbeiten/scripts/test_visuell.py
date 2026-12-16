"""Tests für visuelle & hybride Dateiverarbeitung, Einheiten-Hashes und inkrementelle Sidecars."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

from PIL import Image, ImageDraw
from pptx import Presentation

import brain_visuell as bv
import datei_zu_markdown
import import_sync
import konvertierung_sandbox as sandbox
import verarbeitung
import visuell_zu_markdown as vzm


def baue_test_folie_bild(titel_farbe, seitenzahl_text, fussnoten_punkt=False):
    """Erzeugt ein 16:9-Folienbild mit farbigem Inhaltsblock und Seitenzahl rechts unten."""
    bild = Image.new("RGB", (1600, 900), (245, 245, 240))
    draw = ImageDraw.Draw(bild)
    draw.rectangle((100, 120, 720, 520), fill=titel_farbe)
    if fussnoten_punkt:
        draw.rectangle((80, 860, 260, 885), fill=(20, 20, 20))
    # Rechts unten im Fußzeilen-Eck (x > 75 %, y > 93 %): Seitenzahl / Auto-Datum
    if seitenzahl_text == "1":
        draw.rectangle((1420, 855, 1460, 885), fill=(10, 10, 10))
    else:
        draw.rectangle((1480, 855, 1560, 885), fill=(10, 10, 10))
    return bild


def baue_synthetisches_pdf(pfad, seiten_specs):
    """Baut ein gültiges PDF ohne Zusatzbibliotheken (`seiten_specs`: Liste aus (breite, hoehe, text))."""
    objekte = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        None,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    kids = []
    for breite, hoehe, text in seiten_specs:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 11 Tf 50 {hoehe - 60} Td ({escaped}) Tj ET".encode("latin-1", "replace")
        inhalt_nr = len(objekte) + 1
        objekte.append(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream")
        seite_nr = len(objekte) + 1
        kids.append(f"{seite_nr} 0 R")
        objekte.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {breite} {hoehe}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {inhalt_nr} 0 R >>".encode("ascii")
        )
    objekte[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode("ascii")

    teile = [b"%PDF-1.4\n"]
    offsets = [0]
    for idx, koerper in enumerate(objekte, 1):
        offsets.append(sum(len(t) for t in teile))
        teile.append(f"{idx} 0 obj\n".encode("ascii") + koerper + b"\nendobj\n")
    xref_pos = sum(len(t) for t in teile)
    xref = [f"xref\n0 {len(objekte) + 1}\n0000000000 65535 f \n".encode("ascii")]
    for off in offsets[1:]:
        xref.append(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = (
        f"trailer\n<< /Size {len(objekte) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")
    Path(pfad).write_bytes(b"".join(teile + xref + [trailer]))


class VisuelleVerarbeitungTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.job_parent = vzm.REPO_ROOT / "tmp"
        self.job_parent.mkdir(parents=True, exist_ok=True)
        self.job_dir = Path(tempfile.mkdtemp(dir=self.job_parent, prefix="test-visuell-"))
        self.addCleanup(lambda: shutil.rmtree(self.job_dir, ignore_errors=True))

    def test_bild_hash_ignoriert_seitenzahl_erkennt_aber_inhalt_und_fussnote(self):
        folie_s1 = baue_test_folie_bild((20, 110, 70), "1")
        folie_s2 = baue_test_folie_bild((20, 110, 70), "2")
        geaendert = baue_test_folie_bild((180, 40, 40), "1")
        mit_fussnote = baue_test_folie_bild((20, 110, 70), "1", fussnoten_punkt=True)

        h1 = bv.berechne_bild_hash(folie_s1, maskiere_fusszeile=True)
        h2 = bv.berechne_bild_hash(folie_s2, maskiere_fusszeile=True)
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, bv.berechne_bild_hash(geaendert, maskiere_fusszeile=True))
        self.assertNotEqual(h1, bv.berechne_bild_hash(mit_fussnote, maskiere_fusszeile=True))
        self.assertNotEqual(h1, bv.berechne_bild_hash(folie_s1, maskiere_fusszeile=True, zusatz="Neue Notiz"))

    def test_pptx_xml_infos_neutralisiert_dynamisches_datum_und_liest_notizen(self):
        pptx_a = self.root / "DeckA.pptx"
        pptx_b = self.root / "DeckB.pptx"
        prs = Presentation()
        s1 = prs.slides.add_slide(prs.slide_layouts[0])
        s1.shapes.title.text = "Strategie 2027"
        s1.notes_slide.notes_text_frame.text = "Wichtiger Sprechtext für Folie 1"
        prs.save(pptx_a)

        # Kopie mit dynamischem <a:fld type="datetime1">-Feld und unterschiedlichem Datums-Cache
        def injiziere_datum(quelle, ziel, datum_text):
            with ZipFile(quelle, "r") as zin, ZipFile(ziel, "w") as zout:
                for item in zin.infolist():
                    daten = zin.read(item.filename)
                    if item.filename == "ppt/slides/slide1.xml":
                        feld_xml = (
                            f'<a:p xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                            f'<a:fld id="{{11111111-2222-3333-4444-555555555555}}" type="datetime1">'
                            f"<a:t>{datum_text}</a:t></a:fld></a:p>"
                        ).encode("utf-8")
                        daten = daten.replace(b"</p:spTree>", feld_xml + b"</p:spTree>")
                    zout.writestr(item, daten)

        pptx_d1 = self.root / "DeckDatum1.pptx"
        pptx_d2 = self.root / "DeckDatum2.pptx"
        injiziere_datum(pptx_a, pptx_d1, "14.10.2026")
        injiziere_datum(pptx_a, pptx_d2, "17.11.2026")

        info_d1 = bv.pptx_folien_xml_infos(pptx_d1)
        info_d2 = bv.pptx_folien_xml_infos(pptx_d2)
        self.assertEqual(info_d1[0]["xml_hash"], info_d2[0]["xml_hash"])
        self.assertEqual(info_d1[0]["notizen"], "Wichtiger Sprechtext für Folie 1")

        # Geänderte Notiz verändert den XML-Hash sofort
        prs2 = Presentation(pptx_a)
        prs2.slides[0].notes_slide.notes_text_frame.text = "Geänderter Sprechtext"
        prs2.save(pptx_b)
        self.assertNotEqual(info_d1[0]["xml_hash"], bv.pptx_folien_xml_infos(pptx_b)[0]["xml_hash"])

        # Gestückelte <a:r>/<a:t>-Runs in Notizen (wie bei PowerPoint-Rechtschreibmarkern) erzeugen keine Doppelleerzeichen;
        # unsichtbares XML-Rauschen (creationId, transition, statische sldNum-Box) verändert den xml_hash nicht
        def injiziere_runs_und_rauschen(quelle, ziel, creation_id, sld_nr):
            with ZipFile(quelle, "r") as zin, ZipFile(ziel, "w") as zout:
                for item in zin.infolist():
                    daten = zin.read(item.filename)
                    if item.filename == "ppt/slides/slide1.xml":
                        rausch_xml = (
                            f'<p:sp><p:nvSpPr><p:cNvPr id="99" name="SlideNum"/><p:cNvSpPr/>'
                            f'<p:nvPr><p:ph type="sldNum" idx="12"/></p:nvPr></p:nvSpPr>'
                            f'<p:spPr/><p:txBody><a:bodyPr/><a:p><a:r><a:t>{sld_nr}</a:t></a:r></a:p></p:txBody></p:sp>'
                        ).encode("utf-8")
                        ext_xml = (
                            f'<p:transition spd="med"><p:fade/></p:transition>'
                            f'<p:extLst><p:ext uri="{{BB962C8B}}"><p14:creationId '
                            f'xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" '
                            f'val="{creation_id}"/></p:ext></p:extLst>'
                        ).encode("utf-8")
                        daten = daten.replace(b"</p:spTree>", rausch_xml + b"</p:spTree>")
                        daten = daten.replace(b"</p:sld>", ext_xml + b"</p:sld>")
                    elif item.filename == "ppt/notesSlides/notesSlide1.xml":
                        split_p = (
                            b"<a:p><a:r><a:t>Die Folie </a:t></a:r><a:r><a:t>zeigt</a:t></a:r>"
                            b"<a:r><a:t> </a:t></a:r><a:r><a:t>Quellen</a:t></a:r>"
                            b"<a:r><a:t>: v4.95</a:t></a:r></a:p>"
                        )
                        daten = daten.replace(b"<a:p>", split_p + b"<a:p>", 1)
                    zout.writestr(item, daten)

        pptx_r1, pptx_r2 = self.root / "DeckRausch1.pptx", self.root / "DeckRausch2.pptx"
        injiziere_runs_und_rauschen(pptx_a, pptx_r1, "111111", "10")
        injiziere_runs_und_rauschen(pptx_a, pptx_r2, "999999", "90")
        info_r1, info_r2 = bv.pptx_folien_xml_infos(pptx_r1), bv.pptx_folien_xml_infos(pptx_r2)
        self.assertEqual(info_r1[0]["xml_hash"], info_r2[0]["xml_hash"])
        self.assertIn("Die Folie zeigt Quellen: v4.95", info_r1[0]["notizen"])
        self.assertNotIn("  ", info_r1[0]["notizen"])

        # import_wiedergabe_vorbereiten startet bei neuer PPTX keinen PowerPoint-PDF-Export
        with mock.patch.object(vzm, "pptx_zu_pdf_kaskade", side_effect=AssertionError("kein PowerPoint beim Sync")):
            konv, _ = vzm.import_wiedergabe_vorbereiten(pptx_r1)
        self.assertEqual(konv, "vision_offen")

    def test_pdf_klassifikation_unterscheidet_text_scan_und_querformat_folie(self):
        pdf_pfad = self.root / "Gemischt.pdf"
        langer_text = "Dies ist ein ausführlicher Fließtext im Hochformat ohne Grafiken. " * 4
        baue_synthetisches_pdf(pdf_pfad, [
            (595, 842, langer_text),      # Seite 1: Hochformat mit genug Fließtext -> text
            (842, 474, langer_text),      # Seite 2: 16:9-Querformat -> vision (folie)
            (595, 842, "Nur Fusszeile"),  # Seite 3: Hochformat, < 80 Zeichen -> vision (seite/Scan)
        ])
        infos = bv.analysiere_pdf_seiten_lokal(pdf_pfad)
        self.assertEqual([(e["nummer"], e["art"], e["einheit_typ"]) for e in infos], [
            (1, "text", "seite"),
            (2, "vision", "folie"),
            (3, "vision", "seite"),
        ])

    def test_inkrementeller_folien_diff_verschiebung_und_loeschung_ohne_neuauswertung(self):
        f1 = baue_test_folie_bild((20, 110, 70), "1")
        f2 = baue_test_folie_bild((30, 80, 150), "2")
        pdf_v1 = self.root / "Präsentation.pdf"
        f1.save(pdf_v1, "PDF", resolution=100.0, save_all=True, append_images=[f2])

        j1 = self.job_dir / "lauf1"
        auftrag1 = vzm.plane_konvertierung(pdf_v1, j1, begleitnotiz=True, summary="Kurzüberblick")
        self.assertEqual([e["nummer"] for e in auftrag1["offene_einheiten"]], [1, 2])
        self.assertFalse(auftrag1["fertig_ohne_vision"])

        antworten1 = self.root / "ant1.md"
        antworten1.write_text(
            "<!-- brain-antwort: 1 -->\n### Folie 1: Auftakt\n\n"
            "**Bildbeschreibung:** Grünes Rechteck links oben auf hellem Folienhintergrund.\n\n"
            "**Text & Struktur:**\n- Kernpunkt A\n\n"
            "<!-- brain-antwort: 2 -->\n### Folie 2: Architektur\n\n"
            "**Bildbeschreibung:** Blaues Rechteck mit Architekturkasten.\n\n"
            "**Text & Struktur:**\n- Kernpunkt B\n",
            encoding="utf-8",
        )
        sidecar_v1 = Path(vzm.baue_zusammen(j1 / "auftrag.json", [antworten1]))
        text_v1 = sidecar_v1.read_text(encoding="utf-8")
        self.assertIn("konvertierung: vision", text_v1)
        self.assertIn("### Folie 1: Auftakt", text_v1)
        self.assertIn("### Folie 2: Architektur", text_v1)

        # Neue Folie vorn eingefügt; alte Folie 1 & 2 rücken auf Platz 2 & 3 (mit geänderter Fußzeilen-Nr.!)
        f_neu = baue_test_folie_bild((190, 90, 20), "1")
        f1_verschoben = baue_test_folie_bild((20, 110, 70), "2")
        f2_verschoben = baue_test_folie_bild((30, 80, 150), "3")
        pdf_v2 = self.root / "Präsentation.pdf"
        f_neu.save(pdf_v2, "PDF", resolution=100.0, save_all=True, append_images=[f1_verschoben, f2_verschoben])

        j2 = self.job_dir / "lauf2"
        auftrag2 = vzm.plane_konvertierung(pdf_v2, j2, bestehend_pfad=sidecar_v1, begleitnotiz=True)
        self.assertEqual(auftrag2["wiederverwendet"], 2)
        self.assertEqual([e["nummer"] for e in auftrag2["offene_einheiten"]], [1])
        self.assertTrue((j2 / "unit-01.png").is_file())
        self.assertFalse((j2 / "unit-02.png").exists())
        self.assertFalse((j2 / "unit-03.png").exists())

        antworten2 = self.root / "paket-1.md"
        antworten2.write_text(
            "<!-- brain-antwort: 1 -->\n### Folie 1: Agenda\n\n"
            "**Bildbeschreibung:** Oranger Kasten als neue Agenda.\n\n**Text & Struktur:**\n- Agenda\n",
            encoding="utf-8",
        )
        sidecar_v2 = Path(vzm.baue_zusammen(j2 / "auftrag.json", [antworten2]))
        text_v2 = sidecar_v2.read_text(encoding="utf-8")
        self.assertIn("### Folie 1: Agenda\n\n**Bildbeschreibung:** Oranger Kasten", text_v2)
        self.assertIn("### Folie 2: Auftakt", text_v2)
        self.assertIn("### Folie 3: Architektur", text_v2)
        self.assertIn('summary: "Kurzüberblick"', text_v2)

        # Folie 1 wieder gelöscht -> 100 % aus bestehenden Hashes bedient, 0 Vision-Aufrufe!
        f1.save(pdf_v2, "PDF", resolution=100.0, save_all=True, append_images=[f2])
        j3 = self.job_dir / "lauf3"
        auftrag3 = vzm.plane_konvertierung(pdf_v2, j3, bestehend_pfad=sidecar_v2, begleitnotiz=True)
        self.assertTrue(auftrag3["fertig_ohne_vision"])
        self.assertEqual(auftrag3["offene_einheiten"], [])
        text_v3 = Path(auftrag3["ergebnis_md"]).read_text(encoding="utf-8")
        self.assertIn("### Folie 1: Auftakt", text_v3)
        self.assertIn("### Folie 2: Architektur", text_v3)

    def test_validierung_lehnt_fehlende_bildbeschreibung_oder_text_ab(self):
        for unvollstaendig in (
            "Nur loser Text ohne Pflichtblöcke",
            "**Bildbeschreibung:** Ein Diagramm.\n\n**Text & Struktur:**   \n",
            "**Bildbeschreibung:**   \n\n**Text & Struktur:**\n- Punkt 1",
        ):
            with self.subTest(inhalt=unvollstaendig):
                with self.assertRaisesRegex(bv.VisuellFehler, "Pflichtabschnitt"):
                    bv.validiere_vision_baustein(unvollstaendig, 1)

    def test_einzelbild_import_sync_vision_offen_sperre_und_geteilt_pruefung(self):
        source = self.root / "sync_quelle"
        vault = self.root / "vault"
        source.mkdir()
        vault.mkdir()
        bild_pfad = source / "Schaubild.png"
        baue_test_folie_bild((40, 120, 90), "1").save(bild_pfad, "PNG")

        # datei_zu_markdown verweist bei Bildern gezielt auf visuell_zu_markdown.py
        with self.assertRaisesRegex(import_sync.ImportErrorMessage, "visuell_zu_markdown"):
            datei_zu_markdown.umwandeln(bild_pfad)

        with contextlib.redirect_stdout(io.StringIO()):
            code = import_sync.run(source, vault, "Team", True, set(), [], min_age_seconds=0)
        self.assertEqual(code, 0)
        import_md = vault / "2 🔄 Importe/Team/Schaubild.png.md"
        self.assertTrue(import_md.is_file())
        self.assertIn("konvertierung: vision_offen", import_md.read_text(encoding="utf-8"))

        # Solange vision_offen, meldet `scan` Handlungsbedarf und `erledigt` verweigert den Abschluss
        scan_erg = verarbeitung.scan(vault, ruhezeit_sekunden=0)
        self.assertTrue(scan_erg["importe"]["neu"][0].get("vision_offen"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            erledigt_code = verarbeitung.befehl_erledigt(vault, ["2 🔄 Importe/Team/Schaubild.png.md"])
        self.assertEqual(erledigt_code, 2)
        self.assertIn("visuelle Auswertung noch offen", err.getvalue())

        # Über plan + zusammenbauen --als-import auflösen -> danach klappt `erledigt`
        job = self.job_dir / "import-bild"
        with contextlib.redirect_stdout(io.StringIO()):
            vzm.main(["plan", str(bild_pfad), "--bestehend", str(import_md), "-o", str(job)])
        ant = self.root / "bild-ant.md"
        ant.write_text(
            "<!-- brain-antwort: 1 -->\n**Bildbeschreibung:** Grünes Kachel-Schaubild.\n\n"
            "**Text & Struktur:**\n*(kein Text im Bild)*\n",
            encoding="utf-8",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            bau_code = vzm.main(["zusammenbauen", str(job / "auftrag.json"), "--antworten", str(ant),
                                 "--als-import", str(import_md)])
        self.assertEqual(bau_code, 0)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verarbeitung.befehl_erledigt(vault, ["2 🔄 Importe/Team/Schaubild.png.md"]), 0)

        # In `6 🤝 Geteilte Ergebnisse/` wird ein verbliebener brain-unit-Kommentar als geteilt_unsauber erkannt
        geteilt = vault / "6 🤝 Geteilte Ergebnisse/Demo/Auszug.md"
        geteilt.parent.mkdir(parents=True, exist_ok=True)
        geteilt.write_text("# Auszug\n\n<!-- brain-unit: 1 | art: vision | hash: img:1234 -->\nText\n", encoding="utf-8")
        befunde, _ = verarbeitung.pruefe(vault)
        self.assertTrue(any(b["art"] == "geteilt_unsauber" and "brain-unit" in b["text"] for b in befunde))

    def test_sicherheitsgrenzen_xxe_zip_bomb_sandbox_tmp_und_svg(self):
        # 1. Schreibordner außerhalb tmp/ und ungesandboxte SVGs werden abgelehnt
        with self.assertRaisesRegex(sandbox.SandboxError, "unter tmp/"):
            sandbox._pruefe_schreibordner([self.root])
        svg_pfad = self.root / "Grafik.svg"
        svg_pfad.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        with self.assertRaisesRegex(bv.VisuellFehler, "SVG"):
            vzm.plane_konvertierung(svg_pfad, self.job_dir / "svg-test")

        # 2. XXE/DOCTYPE und Zip-Bomben in PPTX werden abgewiesen; datei_zu_markdown erzwingt visuell_zu_markdown
        boese_pptx = self.root / "xxe.pptx"
        with ZipFile(boese_pptx, "w") as zf:
            zf.writestr(
                "ppt/presentation.xml",
                b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "boom">]><p:presentation/>',
            )
        with self.assertRaisesRegex(bv.VisuellFehler, "PPTX konnte nicht gelesen werden"):
            bv.pptx_folien_xml_infos(boese_pptx)

        gross_pptx = self.root / "gross.pptx"
        Presentation().save(gross_pptx)
        with self.assertRaisesRegex(import_sync.ImportErrorMessage, "visuell_zu_markdown"):
            datei_zu_markdown.umwandeln(gross_pptx)
        with unittest.mock.patch.object(bv, "MAX_ZIP_GESAMT_BYTES", 100):
            with self.assertRaisesRegex(bv.VisuellFehler, "Zip-Bomb|Eintrag zu groß"):
                bv.pptx_folien_xml_infos(gross_pptx)

        # 3. PDF-Textextraktion läuft über sandbox-exec; Folien-PDF ohne --nur-text wird geblockt
        folie_pdf = self.root / "Folie.pdf"
        baue_synthetisches_pdf(folie_pdf, [(842, 474, "Kurzer Folientitel")])
        with self.assertRaisesRegex(import_sync.ImportErrorMessage, "visuell_zu_markdown"):
            datei_zu_markdown.umwandeln(folie_pdf)
        self.assertIn("Kurzer Folientitel", datei_zu_markdown.umwandeln(folie_pdf, nur_text=True)[0])

        pdf_pfad = self.root / "SandboxTest.pdf"
        baue_synthetisches_pdf(pdf_pfad, [(595, 842, "Sicherer Text in PDFium Sandbox. " * 5)])
        with mock.patch.object(sandbox, "_run_worker", wraps=sandbox._run_worker) as spy:
            self.assertIn("Sicherer Text in PDFium Sandbox", import_sync.convert(pdf_pfad))
            self.assertGreaterEqual(spy.call_count, 1)

    def test_ausgeblendete_folien_vault_cache_anker_entspricht_und_h4(self):
        # 1. Ausgeblendete PPTX-Folien (`show="0"`) werden weder gezählt noch gerendert
        prs = Presentation()
        layout = prs.slide_layouts[6]
        prs.slides.add_slide(layout)
        versteckt = prs.slides.add_slide(layout)
        versteckt._element.set("show", "0")
        prs.slides.add_slide(layout)
        pptx_pfad = self.root / "MitVersteckterFolie.pptx"
        prs.save(pptx_pfad)
        infos = bv.pptx_folien_xml_infos(pptx_pfad)
        self.assertEqual([f["nummer"] for f in infos], [1, 3])
        self.assertEqual([f["pdf_seite"] for f in infos], [1, 2])
        kopie = self.root / "sichtbar.pptx"
        bv._kopiere_pptx_nur_sichtbare_folien(pptx_pfad, kopie)
        with ZipFile(kopie) as zf:
            self.assertEqual(zf.read("ppt/presentation.xml").count(b"<p:sldId "), 2)

        # 2. Vault-weiter Cache wiederverwendet identische Folie in anderer Datei (0 offene Vision-Einheiten)
        #    und erhält **Entspricht:**, Blockanker ^folie-1 sowie H4-Normalisierung innerer Überschriften
        vault = self.root / "vault_cache"
        (vault / "1 📥 Eingang").mkdir(parents=True)
        f1 = baue_test_folie_bild((25, 100, 80), "1")
        pdf_a = self.root / "Deck_A.pdf"
        pdf_b = self.root / "Deck_B.pdf"
        f1.save(pdf_a, "PDF", resolution=100.0)
        f1.save(pdf_b, "PDF", resolution=100.0)

        ja = self.job_dir / "deck_a"
        plan_a = vzm.plane_konvertierung(pdf_a, ja, begleitnotiz=True)
        pkt_a = plan_a["subagent_pakete"][0]
        self.assertEqual(pkt_a["modell_empfehlung"], "claude-haiku-5.5")
        self.assertEqual(pkt_a["reasoning_empfehlung"], "high")
        self.assertTrue(Path(pkt_a["prompt_datei"]).is_file())
        ant_a = self.root / "ant_a.md"
        ant_a.write_text(
            "<!-- brain-antwort: 1 -->\n### Folie 1: Zielbild\n\n"
            "**Bildbeschreibung:** Grüner Kasten.\n\n**Text & Struktur:**\n"
            "#### Titel\nZielbild\nBox 1 – #### Teilziel\n# Innere H1\n- Punkt",
            encoding="utf-8",
        )
        sc_a = Path(vzm.baue_zusammen(ja / "auftrag.json", [ant_a]))
        txt_a = sc_a.read_text(encoding="utf-8")
        self.assertIn("#### Innere H1", txt_a)
        self.assertIn("#### Box 1: Teilziel", txt_a)
        self.assertNotIn("#### Titel", txt_a)
        (vault / "1 📥 Eingang/Deck_A (Inhalt).md").write_text(txt_a, encoding="utf-8")

        vorlage_b = self.root / "Deck_B_alt (Inhalt).md"
        vorlage_b.write_text(
            '---\ntype: resource\nsummary: "Alt"\n---\n# Deck_B\n\n**Original:** [[Deck_B.pdf]]\n'
            "**Eingebunden in:** [[Meeting]]\n**Entspricht:** [[Deck_A (Inhalt)#Folie 1]]\n\n"
            "## Wiedergabe\n\n### Folie 1: Alt ^folie-1-ziel\nText\n",
            encoding="utf-8",
        )
        (vault / "1 📥 Eingang/Deck_B.pdf").write_bytes(pdf_b.read_bytes())
        (vault / "1 📥 Eingang/Deck_B_alt (Inhalt).md").write_text(vorlage_b.read_text(encoding="utf-8"), encoding="utf-8")
        jb = self.job_dir / "deck_b"
        auftrag_b = vzm.plane_konvertierung(
            "1 📥 Eingang/Deck_B.pdf", jb, bestehend_pfad="1 📥 Eingang/Deck_B_alt (Inhalt).md",
            begleitnotiz=True, vault_pfad=vault,
        )
        self.assertTrue(auftrag_b["fertig_ohne_vision"])
        self.assertEqual(auftrag_b["offene_einheiten"], [])
        txt_b = Path(auftrag_b["ergebnis_md"]).read_text(encoding="utf-8")
        self.assertIn("**Entspricht:** [[Deck_A (Inhalt)#Folie 1]]", txt_b)
        self.assertIn("^folie-1-ziel", txt_b)

        # 3. Große Decks (> 15 Einheiten) erhalten automatisch ein Kurzverzeichnis, ohne brain-unit-Parsing zu stören
        grosse_bloecke = [
            {"nummer": i, "art": "vision", "hashes": [f"img:{i:016x}"],
             "inhalt": f"### Folie {i}: Thema {i}\n\n**Bildbeschreibung:** B.\n\n**Text & Struktur:**\n- T"}
            for i in range(1, 17)
        ]
        wiedergabe_gross = bv.baue_wiedergabe_block(grosse_bloecke)
        self.assertIn("### Verzeichnis (16 Einheiten", wiedergabe_gross)
        self.assertIn("- Folie 16: Thema 16", wiedergabe_gross)
        geparst = bv.lese_bestehende_einheiten(f"---\ntype: resource\n---\n\n{wiedergabe_gross}\n")
        self.assertEqual(len(geparst["nach_img"]), 16)

        # 4. Cross-Format-Cache (`dhash:` + Wortabdeckung): minimal abweichender Render-Export wird wiederverwendet,
        #    inhaltlich geänderter Folientext im selben Layout dagegen sauber neu ausgewertet
        f_orig = baue_test_folie_bild((25, 100, 80), "1")
        f_hinting = f_orig.copy()
        f_hinting.putpixel((200, 200), (26, 101, 81))  # anderer img:-SHA256, aber identischer dHash
        dh = bv.berechne_dhash(f_orig, maskiere_fusszeile=True)
        self.assertNotEqual(
            bv.berechne_bild_hash(f_orig, maskiere_fusszeile=True),
            bv.berechne_bild_hash(f_hinting, maskiere_fusszeile=True),
        )
        cache_block = (
            "### Folie 1: Zielbild Transformation\n\n"
            "**Bildbeschreibung:** Kasten.\n\n"
            "**Text & Struktur:**\n- Pilotierung in vier Workstreams und zwei Wellen"
        )
        self.assertEqual(
            bv.finde_dhash_treffer(dh, "Zielbild Transformation Pilotierung in vier Workstreams", {dh: cache_block}),
            cache_block,
        )
        self.assertIsNone(
            bv.finde_dhash_treffer(dh, "Zielbild Transformation Neue Partnerzeile TLT ergänzt", {dh: cache_block})
        )

    def test_als_import_aktualisiert_sperrstand_im_laufenden_lauf(self):
        import io
        import verarbeitung
        from unittest import mock

        vault = self.root / "vault_sperre"
        (vault / "1 📥 Eingang").mkdir(parents=True)
        f1 = baue_test_folie_bild((25, 100, 80), "1")
        pdf_a = self.root / "Sperre_Deck.pdf"
        f1.save(pdf_a, "PDF", resolution=100.0)
        job = self.job_dir / "sperre_deck"
        vzm.plane_konvertierung(pdf_a, job, begleitnotiz=True)
        ant = self.root / "ant_sperre.md"
        ant.write_text(
            "<!-- brain-antwort: 1 -->\n### Folie 1: Zielbild\n\n"
            "**Bildbeschreibung:** Grüner Kasten.\n\n**Text & Struktur:**\n- Punkt",
            encoding="utf-8",
        )
        imp_rel = "2 🔄 Importe/Projekt/Sperre_Deck.pptx.md"
        imp_ziel = vault / imp_rel
        imp_ziel.parent.mkdir(parents=True, exist_ok=True)
        imp_ziel.write_text(
            f'---\ntype: resource\nauthor: "Projekt-Ordner (Import)"\nimport_art: dateisync\n'
            f'source_path: "Sperre_Deck.pptx"\nsource_hash: "{bv.datei_sha256(pdf_a)}"\n'
            f"konvertierung: vision_offen\n---\n\n*(Visuelle Auswertung offen)*\n",
            encoding="utf-8",
        )
        with mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(verarbeitung.main(["--vault", str(vault), "lauf-start"]), 0)
        vzm.baue_zusammen(job / "auftrag.json", [ant], als_import=imp_rel, vault_pfad=vault)
        with mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(
                verarbeitung.main([
                    "--vault", str(vault), "schreiben", imp_rel, "--offen",
                    "--ersetze", "konvertierung: vision",
                    "--durch", 'konvertierung: vision\nherkunft: ki\nsummary: "Testdeck"',
                ]),
                0,
            )
            self.assertEqual(verarbeitung.main(["--vault", str(vault), "erledigt", imp_rel]), 0)
            self.assertEqual(verarbeitung.main(["--vault", str(vault), "lauf-ende"]), 0)


