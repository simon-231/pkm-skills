"""Tests für Vorschau-, Apply-, Ausschluss- und Ruhezeit-Invarianten von import_sync."""

import contextlib
from datetime import datetime, timezone
import hashlib
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import import_sync
import verarbeitung


class ImportSyncTests(unittest.TestCase):
    @staticmethod
    def write_source(path, data, age_seconds=4200):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if age_seconds:
            stamp = time.time() - age_seconds
            os.utime(path, (stamp, stamp))
        return path

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.source = root / "source"
        self.vault = root / "PKM"
        self.source.mkdir()
        self.vault.mkdir()
        self.original = self.source / "03 Statusberichte" / "Bericht.pptx"
        self.write_source(self.original, b"source-v1")
        self.output = "## Folie 1\nStatus grün.\n"

    def run_sync(self, apply=False, converter=None, source_name="Projektteam",
                 excludes=(), only=(), **options):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = import_sync.run(
                self.source, self.vault, source_name, apply, set(excludes), list(only),
                converter=converter or (lambda path: self.output), **options
            )
        return code, out.getvalue(), err.getvalue()

    def target(self):
        return self.vault / "2 🔄 Importe/Projektteam/03 Statusberichte/Bericht.pptx.md"

    def test_preview_apply_erledigt_und_aenderungs_zyklus(self):
        # 1. Vorschau und --list-only schreiben nichts
        code, out, _ = self.run_sync()
        self.assertEqual(code, 0)
        self.assertIn("NEU  03 Statusberichte/Bericht.pptx", out)
        self.assertFalse(self.target().exists())
        with patch.object(Path, "read_bytes", side_effect=AssertionError("read content")):
            self.assertEqual(self.run_sync(list_only=True)[0], 0)

        # 2. Apply legt verwalteten Import an; bleibt offen bis `erledigt`; unveränderte Quelle wird übersprungen
        self.assertEqual(self.run_sync(apply=True)[0], 0)
        target = self.target()
        rel_target = str(target.relative_to(self.vault))
        self.assertIn(f'source_hash: "{hashlib.sha256(b"source-v1").hexdigest()}"', target.read_text(encoding="utf-8"))
        self.assertIn("UNVERÄNDERT", self.run_sync(apply=True, converter=lambda _p: self.fail("reconverted"))[1])
        self.assertIn(rel_target, [e["pfad"] for e in verarbeitung.scan(self.vault)["importe"]["neu"]])

        with patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(verarbeitung.main(["--vault", str(self.vault), "erledigt", rel_target]), 0)
        self.assertNotIn(rel_target, [e["pfad"] for e in verarbeitung.scan(self.vault)["importe"]["neu"]])

        # 3. Geänderte Quelle erhält Notizkarten-Metadaten (`summary`, `people`) und öffnet den Import wieder
        header, body = target.read_text(encoding="utf-8").split("\n---\n\n", 1)
        target.write_text(header + '\nsummary: Statusbericht\npeople:\n  - "[[Robin]]"\n---\n\n' + body, encoding="utf-8")
        self.write_source(self.original, b"source-v2")
        self.output = "## Folie 1\nStatus blau.\n"
        self.assertEqual(self.run_sync(apply=True)[0], 0)
        updated = target.read_text(encoding="utf-8")
        self.assertIn("summary: Statusbericht", updated)
        self.assertIn('  - "[[Robin]]"', updated)
        self.assertIn("Status blau.", updated)
        self.assertEqual([e["pfad"] for e in verarbeitung.scan(self.vault)["importe"]["geaendert"]], [rel_target])

    def test_brain_json_marker_werden_nicht_importiert(self):
        import json as _json
        konfig = self.vault / "9 ⚙️ System/Verarbeitung/brain.json"
        konfig.parent.mkdir(parents=True, exist_ok=True)
        konfig.write_text(_json.dumps({"geschuetzte_marker": ["🔒"]}), encoding="utf-8")
        self.write_source(self.source / "Gehalt 🔒.pdf", b"privat")
        self.write_source(self.source / "🔒 Privat" / "Brief.pdf", b"privat")
        code, out, err = self.run_sync(apply=True)
        self.assertNotIn("🔒", out + err)
        self.assertEqual([p for p in (self.vault / "2 🔄 Importe").rglob("*") if "🔒" in p.name], [])

    def test_ausschluesse_geschuetzte_ordner_und_ueberschreibschutz(self):
        # Pfad-Ausbruch über import_name wird verweigert
        with self.assertRaises(import_sync.ImportErrorMessage):
            import_sync.run(self.source, self.vault, "../../outside", False, set(), [])

        # Manuell angelegte Zieldatei wird niemals überschrieben
        target = self.target()
        target.parent.mkdir(parents=True)
        target.write_text("# Von Hand angelegt\n", encoding="utf-8")
        code, _, err = self.run_sync(apply=True)
        self.assertEqual(code, 1)
        self.assertIn("kein verwalteter Import", err)
        self.assertEqual(target.read_text(encoding="utf-8"), "# Von Hand angelegt\n")
        target.unlink()

        # Geschützte/versteckte Ordner, Archiv-/Alte-Konzepte-Unterordner, nicht unterstützte Formate & Ordner-Ausschlüsse (auch mit --only)
        self.write_source(self.source / import_sync.PROTECTED_DIRECTORY / "secret.pdf", b"protected")
        self.write_source(self.source / ".hidden" / "private.pdf", b"hidden")
        self.write_source(self.source / "Projekt Dev" / "Archiv" / "Backup.pptx", b"nested-archive")
        self.write_source(self.source / "02 Ergebnisse" / "Alte Konzepte" / "Vorstand.pptx", b"old-concept")
        self.write_source(self.source / "clip.mp4", b"video")
        self.write_source(self.source / "09 Material" / "Material.pdf", b"material")
        self.write_source(self.source / "04 Stakeholder" / "Beispiel.pdf", b"source")
        projekt_root = self.vault / "2 🔄 Importe/Projekt-Ordner"
        existing_excl = projekt_root / "09 Material/Alt.pdf.md"
        existing_excl.parent.mkdir(parents=True, exist_ok=True)
        existing_excl.write_text(import_sync.output_text("09 Material/Alt.pdf", "a" * 64, "Alt"), encoding="utf-8")
        nested_excl = projekt_root / "Projekt Dev/Archiv/Alt.pptx.md"
        nested_excl.parent.mkdir(parents=True, exist_ok=True)
        nested_excl.write_text(import_sync.output_text("Projekt Dev/Archiv/Alt.pptx", "b" * 64, "Alt"), encoding="utf-8")

        code, out, err = self.run_sync(source_name="Projekt-Ordner", apply=True, excludes=["04 Stakeholder"])
        self.assertEqual(code, 0, err)
        self.assertNotIn("secret.pdf", out)
        self.assertNotIn("private.pdf", out)
        self.assertNotIn("Backup.pptx", out)
        self.assertNotIn("Vorstand.pptx", out)
        self.assertIn("NICHT UNTERSTÜTZT", out)
        self.assertFalse((projekt_root / "09 Material/Material.pdf.md").exists())
        self.assertFalse((projekt_root / "Projekt Dev/Archiv/Backup.pptx.md").exists())
        self.assertFalse((projekt_root / "02 Ergebnisse/Alte Konzepte").exists())
        self.assertFalse((projekt_root / "04 Stakeholder").exists())
        self.assertTrue(existing_excl.is_file())
        self.assertTrue(nested_excl.is_file())

        code, out, _ = self.run_sync(
            source_name="Dateisystem/Projekt-Ordner", apply=True, only=["Projekt Dev/Archiv"],
            converter=lambda _p: self.fail("excluded nested archive converted"),
        )
        self.assertEqual(code, 0)
        self.assertFalse((self.vault / "2 🔄 Importe/Dateisystem/Projekt-Ordner/Projekt Dev/Archiv").exists())

        code, out, _ = self.run_sync(
            source_name="Dateisystem/Projekt-Ordner", apply=True, only=["09 Material"],
            converter=lambda _p: self.fail("excluded source converted"),
        )
        self.assertEqual(code, 0)
        self.assertIn("AUSGESCHLOSSEN", out)
        code, _, err = self.run_sync(source_name="Dateisystem/Projekt-Ordner", apply=True, only=["03 Statusberichte"])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.vault / "2 🔄 Importe/Dateisystem/Projekt-Ordner/03 Statusberichte/Bericht.pptx.md").is_file())

    def test_fehler_quellaenderung_und_verschobene_quellen_schuetzen_bestand(self):
        # Konverterfehler und Quellänerung während der Konvertierung hinterlassen keine Teildatei
        code, _, _ = self.run_sync(apply=True, converter=lambda _p: (_ for _ in ()).throw(import_sync.ImportErrorMessage("kaputt")))
        self.assertEqual(code, 1)
        self.assertFalse(self.target().exists())

        def mutiere_quelle(path):
            path.write_bytes(b"source-v2")
            return "output"

        code, _, err = self.run_sync(apply=True, converter=mutiere_quelle)
        self.assertEqual(code, 1)
        self.assertIn("Quelldatei änderte sich", err)
        self.assertFalse(self.target().exists())

        # Verschobene Quelle behält bestehenden Import im Vault UND übernimmt Notizkarte + verarbeitet_hash am neuen Ort
        self.write_source(self.original, b"source-v1")
        self.assertEqual(self.run_sync(apply=True)[0], 0)
        old_target = self.target()
        old_rel = str(old_target.relative_to(self.vault))
        h_head, h_body = old_target.read_text(encoding="utf-8").split("\n---\n\n", 1)
        old_target.write_text(
            h_head + '\nherkunft: ki\nsummary: "Verschobenes Deck"\ntopics:\n  - "[[Praxis-Community]]"\n---\n\n' + h_body,
            encoding="utf-8",
        )
        with patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(verarbeitung.main(["--vault", str(self.vault), "erledigt", old_rel]), 0)

        moved = self.source / "04 Stakeholder" / self.original.name
        moved.parent.mkdir(exist_ok=True)
        self.original.rename(moved)
        self.assertTrue(import_sync.has_pending_import_changes(self.source, self.vault, "Projektteam"))
        self.assertIn("VERSCHOBEN", self.run_sync()[1])
        self.assertEqual(self.run_sync(apply=True, converter=lambda _p: self.fail("should reuse moved body"))[0], 0)
        self.assertFalse(import_sync.has_pending_import_changes(self.source, self.vault, "Projektteam"))
        moved_target = self.vault / "2 🔄 Importe/Projektteam/04 Stakeholder" / (self.original.name + ".md")
        moved_text = moved_target.read_text(encoding="utf-8")
        self.assertIn("herkunft: ki", moved_text)
        self.assertIn('summary: "Verschobenes Deck"', moved_text)
        self.assertEqual(verarbeitung.scan(self.vault)["importe"], {"neu": [], "geaendert": []})
        self.assertTrue(self.target().is_file())
        moved.unlink()
        self.assertIn("QUELLE FEHLT", self.run_sync()[1])
        self.assertTrue(self.target().is_file())

    def test_ruhezeit_schuetzt_dateien_in_bearbeitung(self):
        fresh = self.write_source(self.source / "03 Statusberichte" / "Live.docx", b"draft", age_seconds=0)
        code, out, _ = self.run_sync(apply=True)
        self.assertEqual(code, 0)
        self.assertIn("IN BEARBEITUNG  03 Statusberichte/Live.docx", out)
        self.assertFalse((self.vault / "2 🔄 Importe/Projektteam/03 Statusberichte/Live.docx.md").exists())
        self.assertTrue(self.target().is_file())

        self.write_source(self.original, b"editing-v2", age_seconds=1800)
        code, out, _ = self.run_sync(apply=True, converter=lambda _p: self.fail("fresh file converted"))
        self.assertEqual(code, 0)
        self.assertNotIn("QUELLE FEHLT", out)
        self.assertIn("Status grün.", self.target().read_text(encoding="utf-8"))

        self.write_source(fresh, b"finished", age_seconds=3700)
        self.write_source(self.source / "03 Statusberichte" / "Live - Kopie.docx", b"finished", age_seconds=3700)
        code, out, _ = self.run_sync(apply=True)
        self.assertEqual(code, 0)
        self.assertIn("DUPLIKAT ÜBERSPRUNGEN  03 Statusberichte/Live - Kopie.docx", out)
        self.assertFalse((self.vault / "2 🔄 Importe/Projektteam/03 Statusberichte/Live - Kopie.docx.md").exists())
        self.assertTrue((self.vault / "2 🔄 Importe/Projektteam/03 Statusberichte/Live.docx.md").is_file())

        # PDF-Export-Zwilling neben gleichnamiger .pptx im selben Ordner wird übersprungen (sofern noch nicht importiert)
        self.write_source(self.source / "03 Statusberichte" / "Deck.pptx", b"pptx-master", age_seconds=3700)
        self.write_source(self.source / "03 Statusberichte" / "Deck.pdf", b"pdf-export", age_seconds=3700)
        code, out, _ = self.run_sync(apply=True)
        self.assertEqual(code, 0)
        self.assertIn("DUPLIKAT ÜBERSPRUNGEN  03 Statusberichte/Deck.pdf  (PPTX-Original vorhanden", out)
        self.assertTrue((self.vault / "2 🔄 Importe/Projektteam/03 Statusberichte/Deck.pptx.md").is_file())
        self.assertFalse((self.vault / "2 🔄 Importe/Projektteam/03 Statusberichte/Deck.pdf.md").exists())
        self.assertFalse(import_sync.has_pending_import_changes(self.source, self.vault, "Projektteam"))

        # .import-sources im Repo-Root wird von importquellen_lesen bevorzugt eingelesen
        imp_cfg = Path(self.temp.name) / ".import-sources"
        imp_cfg.write_text(f"Dateisystem/Projektteam = {self.source}\n", encoding="utf-8")
        quellen = verarbeitung.importquellen_lesen(Path(self.temp.name))
        self.assertEqual(quellen, [{"name": "Dateisystem/Projektteam", "quelle": str(self.source)}])

    def test_textreparatur_fuer_msg_und_bildplatzhalter(self):
        sent_at = datetime(2026, 11, 9, 12, 30, tzinfo=timezone.utc)
        body = "# Email Message\n\n**From:** /O=EXCHANGELABS/CN=RECIPIENTS\n**Subject:** S\n\nMinimum \x84ok\x94.\n"
        repaired = import_sync.add_msg_metadata(import_sync.repair_cp1252_controls(body, 1252), "Projekt Team", sent_at)
        self.assertIn("**From:** Projekt Team", repaired)
        self.assertIn("Minimum „ok”.", repaired)
        self.assertEqual(
            import_sync.replace_image_links("A ![B](b.jpg) ![](c.png)"),
            "A *(B, Inhalt nicht erfasst)* *(Grafik, Inhalt nicht erfasst)*",
        )


if __name__ == "__main__":
    unittest.main()
