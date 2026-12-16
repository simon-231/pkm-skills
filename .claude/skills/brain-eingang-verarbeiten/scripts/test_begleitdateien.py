import contextlib
from email.message import EmailMessage
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

import datei_zu_markdown
import konvertierung_sandbox as sandbox
import verarbeitung
from testwerkzeug import patch_ueberall


class EingangsdateienTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.vault = Path(self.temp.name)
        self.ordner = "1 📥 Eingang/2026/11/2026-11-10/"

    def datei(self, rel, daten=b"Original", alter_sekunden=1200):
        pfad = self.vault / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(daten)
        if alter_sekunden:
            stempel = time.time() - alter_sekunden
            os.utime(pfad, (stempel, stempel))
        return pfad

    def begleitnotiz(self, rel, original, source_hash=None):
        hash_ = f'\nsource_hash: "{source_hash}"' if source_hash is not None else ""
        text = f'---\ntype: resource\noriginal: "[[{original}]]"{hash_}\n---\n# Wiedergabe\n'
        return self.datei(rel, text.encode("utf-8"))

    def offen(self, **filter_):
        ergebnis = verarbeitung.scan(self.vault, **filter_)
        return {eintrag["pfad"]: eintrag for eintrag in ergebnis["dateianhaenge"]}

    def test_klassifikation_begleitnotiz_kollision_und_konflikte(self):
        pdf = self.ordner + "Vortrag.pdf"
        pptx = self.ordner + "Vortrag.pptx"
        vtt = self.ordner + "Meeting.vtt"
        video = self.ordner + "Video.mp4"
        for p in (pdf, pptx, vtt, video):
            self.datei(p)

        offen = self.offen()
        self.assertEqual(offen[pdf]["begleitnotiz"], self.ordner + "Vortrag.pdf (Inhalt).md")
        self.assertEqual(offen[pptx]["begleitnotiz"], self.ordner + "Vortrag.pptx (Inhalt).md")
        self.assertEqual((offen[vtt]["status"], offen[video]["status"]), ("transkript", "nicht_unterstuetzt"))

        # Falsche oder doppelte Begleitnotiz meldet Konflikt; korrekter Hash schließt Anhang ab
        self.begleitnotiz(self.ordner + "Vortrag.pdf (Inhalt).md", "Andere.pdf")
        self.assertEqual(self.offen()[pdf]["status"], "konflikt")
        hash_ = hashlib.sha256(b"Original").hexdigest()
        self.begleitnotiz(self.ordner + "Vortrag.pdf (Inhalt).md", "Vortrag.pdf", hash_)
        self.assertNotIn(pdf, self.offen())

        # Geändertes Original öffnet Sidecar wieder und wird in `pruefe` + `check` erkannt
        seite = "3 📖 Wiki/Vortrag.md"
        self.datei(seite, b"# Vortrag\n[[Vortrag.pdf]]\n")
        with contextlib.redirect_stdout(io.StringIO()):
            verarbeitung.befehl_erledigt(self.vault, [self.ordner + "Vortrag.pdf (Inhalt).md"])
        self.datei(pdf, b"Neuer Inhalt")
        self.assertEqual(self.offen()[pdf]["status"], "geaendert")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verarbeitung.befehl_check(self.vault, seite, True), 1)

    def test_secrets_und_zertifikate_werden_nicht_gelesen(self):
        oeffentlich = self.ordner + "Bericht.pdf"
        self.datei(oeffentlich)
        self.datei(self.ordner + "credentials.env")
        self.datei(self.ordner + "zertifikat.pem")
        self.datei(self.ordner + ".env.local")
        with patch_ueberall("datei_sha256", wraps=verarbeitung.datei_sha256) as hash_:
            offen = self.offen()
        self.assertEqual(list(offen), [oeffentlich])
        self.assertEqual([call.args[0] for call in hash_.call_args_list], [self.vault / oeffentlich])

    def test_sidecar_lebenszyklus_ruhezeit_und_einbettungs_kontext(self):
        # 1. Sidecar per `schreiben --offen` lässt Original unangetastet und öffnet die Quelle im Scan
        original = self.ordner + "Nachricht.eml"
        sidecar = self.ordner + "Nachricht (Inhalt).md"
        self.datei(original)
        hash_ = self.offen()[original]["sha256"]
        quelle = Path(self.temp.name) / "entwurf.md"
        quelle.write_text(f'---\ntype: resource\noriginal: "[[Nachricht.eml]]"\nsource_hash: "{hash_}"\n---\n# N\n', encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verarbeitung.befehl_schreiben(self.vault, sidecar, quelle, True, offen=True), 0)
        self.assertEqual((self.vault / original).read_bytes(), b"Original")
        self.assertEqual([e["pfad"] for e in verarbeitung.scan(self.vault)["quellen"]["neu"]], [sidecar])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(verarbeitung.befehl_erledigt(self.vault, [original]), 2)

        # 2. Frische Anhänge (< 15 Min.) warten in `in_bearbeitung`
        frisch = self.ordner + "Entwurf.pdf"
        self.datei(frisch, b"Noch offen", alter_sekunden=0)
        self.assertIn(frisch, verarbeitung.scan(self.vault)["in_bearbeitung"])

        # 3. Eingebettete Bilder in `./Anhänge/` liefern Einbettungs-Kontext
        notiz = self.ordner + "2026-11-10 Abstimmung.md"
        bild = self.ordner + "Anhänge/Scorecard Entwurf.png"
        self.datei(notiz, (
            "---\ntype: meeting\nauthor: Robin\n---\n# Abstimmung\n"
            "- KPI-Diskussion: ![KPI](Anh%C3%A4nge/Scorecard%20Entwurf.png)\n"
        ).encode("utf-8"))
        self.datei(bild, b"PNG")
        offen = self.offen()
        self.assertEqual(offen[bild]["eingebunden_in"][0]["quelle"], notiz)
        self.assertIn("KPI-Diskussion", offen[bild]["eingebunden_in"][0]["kontext"])


class DateiKonvertierenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ordner = Path(self.temp.name)

    @unittest.skipUnless(sys.platform == "darwin" and sandbox.SANDBOX_EXEC.is_file(), "macOS-Sandbox nötig")
    def test_excel_enthaelt_formeln_und_hinweise_in_sandbox(self):
        from openpyxl import Workbook

        pfad = self.ordner / "Tabelle.xlsx"
        arbeitsmappe = Workbook()
        blatt = arbeitsmappe.active
        blatt["A1"], blatt["A2"], blatt["B2"] = "Wert", 42, "=A2*2"
        arbeitsmappe.save(pfad)
        arbeitsmappe.close()
        text, _ = datei_zu_markdown.umwandeln(pfad, verarbeitung.datei_sha256(pfad))
        self.assertIn("=A2*2", text)
        self.assertIn("nicht neu berechnet", text)

    def test_hash_konflikt_secret_sperre_und_ueberschreibschutz(self):
        # Secrets & Bilder werden vor dem Hashing abgewiesen
        for name in ("credentials.env", "bild.png"):
            pfad = self.ordner / name
            pfad.write_bytes(b"nicht lesen")
            with mock.patch.object(datei_zu_markdown, "datei_sha256") as hash_:
                with self.assertRaises(datei_zu_markdown.ImportErrorMessage):
                    datei_zu_markdown.umwandeln(pfad, "0" * 64)
                hash_.assert_not_called()

        # Geänderte Quelle vor oder während der Konvertierung löst Konflikt aus
        pfad = self.ordner / "Dokument.docx"
        pfad.write_bytes(b"vorher")
        hash_ = verarbeitung.datei_sha256(pfad)
        with mock.patch.object(datei_zu_markdown, "convert", return_value="Text") as konverter:
            with self.assertRaises(datei_zu_markdown.Konflikt):
                datei_zu_markdown.umwandeln(pfad, "0" * 64)
            konverter.assert_not_called()

        def aendern(_):
            pfad.write_bytes(b"nachher")
            return "Text"

        with mock.patch.object(datei_zu_markdown, "convert", side_effect=aendern):
            with self.assertRaises(datei_zu_markdown.Konflikt):
                datei_zu_markdown.umwandeln(pfad, hash_)

        # Bestehende Ausgabedatei wird niemals überschrieben; --begleitnotiz schreibt Gerüst mit source_hash
        pfad.write_bytes(b"Original")
        erwartet = verarbeitung.datei_sha256(pfad)
        vorhanden = self.ordner / "vorhanden.md"
        vorhanden.write_text("Vorhanden", encoding="utf-8")
        with mock.patch.object(datei_zu_markdown, "convert", return_value="Neu"), \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(datei_zu_markdown.main([str(pfad), "--erwartet", erwartet, "-o", str(vorhanden)]), 2)
        self.assertEqual(vorhanden.read_text(encoding="utf-8"), "Vorhanden")

        begleit = self.ordner / "begleit.md"
        vault_dir = self.ordner / "ausgelagert_vault"
        (vault_dir / "1 📥 Eingang").mkdir(parents=True)
        (vault_dir / "1 📥 Eingang/Dokument.docx").write_bytes(b"Original")
        with mock.patch.object(datei_zu_markdown, "convert", return_value="Seite 1"), \
             contextlib.redirect_stderr(io.StringIO()):
            code = datei_zu_markdown.main([
                "1 📥 Eingang/Dokument.docx", "--vault", str(vault_dir),
                "--erwartet", erwartet, "--begleitnotiz", "--summary", "Kurz.", "-o", str(begleit),
            ])
        self.assertEqual(code, 0)
        self.assertIn(f'source_hash: "{erwartet}"', begleit.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
