"""Tests für Zonen-Gleichbehandlung (`4 🛠️ Arbeitsraum`, `3 📖 Wiki`) und gesperrte Alt-/Freigabeordner."""

import unittest

import verarbeitung
from testwerkzeug import LeererVaultTest, patch_ueberall


ARBEITSRAUM = "4 🛠️ Arbeitsraum/🔥 Beispiel/🔥 Beispiel.md"
WIKI = "3 📖 Wiki/👥 Akteure/Beispiel.md"
QUELLE = "1 📥 Eingang/2026/2026-11-10 Quelle.md"


class BeideBereicheTests(LeererVaultTest):
    VAULT_NAME = "PKM"

    def setUp(self):
        super().setUp()
        self.schreibe(ARBEITSRAUM, "# Vorhaben\nBestehender Text.\n")
        self.schreibe(WIKI, "# Beispiel\nBestehender Text.\n")
        self.schreibe(QUELLE, "# Quelle\nOriginal.\n")

    def test_arbeitsraum_und_wiki_sind_geschuetztes_teamwissen(self):
        self.assertEqual({s["path"] for s in verarbeitung.seitenverzeichnis_abfragen(self.vault)}, {ARBEITSRAUM, WIKI})
        for rel in (ARBEITSRAUM, WIKI):
            with self.subTest(rel=rel):
                alt = (self.vault / rel).read_bytes()
                entwurf = self.schreibe("entwurf.txt", "# Geändert\n")
                self.assertEqual(self.cli("schreiben", rel, "--von", str(entwurf))[0], 5)
                self.assertEqual((self.vault / rel).read_bytes(), alt)
                with patch_ueberall("lies_vorher_stand", return_value="# Titel\nAlt.\n"):
                    self.schreibe(rel, "# Titel\nGeändert.\n")
                    self.assertEqual(len(verarbeitung.lauf_verstoesse(self.vault, {"lauf": "t123", "geschrieben": [rel]})), 1)

    def test_brain_json_marker_schuetzt_dateien_und_ordner_mit_zeichen(self):
        import json

        self.schreibe("9 ⚙️ System/Verarbeitung/brain.json", json.dumps({"modus": "solo", "geschuetzte_marker": ["🔒"]}))
        datei = "4 🛠️ Arbeitsraum/🔥 Beispiel/Gehalt 🔒.md"
        ordner = "3 📖 Wiki/🔒 Familie/Notiz.md"
        for rel in (datei, ordner):
            self.schreibe(rel, "---\ntype: note\nsummary: Privat\naliases: []\n---\n# Privat\n")
        dateien_out = self.cli("dateien", "--alle")[1].splitlines()
        verzeichnis = {s["path"] for s in verarbeitung.seitenverzeichnis_abfragen(self.vault)}
        for rel in (datei, ordner):
            with self.subTest(rel=rel):
                self.assertNotIn(rel, dateien_out)
                self.assertNotIn(rel, verzeichnis)
                self.assertNotIn("🔒", self.cli("index", "--stdout")[1])
                entwurf = self.schreibe("p.txt", "# Neu\n")
                self.assertEqual(self.cli("schreiben", rel, "--von", str(entwurf))[0], 2)
        self.assertIn(ARBEITSRAUM, dateien_out)
        # Auch im Eingang: keine Quelle für scan.
        eingang = "1 📥 Eingang/2026/2026-11-11 Arzt 🔒.md"
        self.schreibe(eingang, "# Arzt\nPrivat.\n")
        offen = {e["pfad"] for e in json.loads(self.cli("scan", "--json")[1])["quellen"]["neu"]}
        self.assertIn(QUELLE, offen)
        self.assertNotIn(eingang, offen)
        # Kein Beleg aus einer geschützten Datei, kein check auf ihr.
        neu = "3 📖 Wiki/👥 Akteure/Neu.md"
        entwurf = self.schreibe("b.txt", "---\nsummary: Neu\naliases: []\n---\n# Neu\nFakt. [[2026-11-11 Arzt 🔒|↗]]\n")
        self.assertEqual(self.cli("schreiben", neu, "--von", str(entwurf), "--neu")[0], 5)
        self.assertEqual(self.cli("check", datei)[0], 2)

    def test_brain_json_wiki_modus_vorschlag(self):
        import json

        self.schreibe("9 ⚙️ System/Verarbeitung/brain.json", json.dumps({"modus": "solo", "wiki_modus": "vorschlag"}))
        # Bestehender Text: direkte Ergänzung gesperrt, CriticMarkup-Vorschlag erlaubt.
        direkt = self.schreibe("d.txt", "# Beispiel\nBestehender Text.\nNeu belegt. [[2026-11-10 Quelle|↗]]\n")
        self.assertEqual(self.cli("schreiben", WIKI, "--von", str(direkt))[0], 5)
        vorschlag = self.schreibe("v.txt", "# Beispiel\nBestehender Text.{++ Neu belegt. [[2026-11-10 Quelle|↗]]++}\n")
        self.assertEqual(self.cli("schreiben", WIKI, "--von", str(vorschlag))[0], 0)
        unbelegt = self.schreibe("u.txt", "# Beispiel\nBestehender Text.{++ Neu belegt. [[2026-11-10 Quelle|↗]]++}{++\n\nOhne Beleg.++}\n")
        self.assertEqual(self.cli("schreiben", WIKI, "--von", str(unbelegt))[0], 5)
        belegt = self.schreibe("b2.txt", "# Beispiel\nBestehender Text.{++ Neu belegt. [[2026-11-10 Quelle|↗]]++}{++\n\nAuch belegt. [[2026-11-10 Quelle|↗]]++}\n")
        self.assertEqual(self.cli("schreiben", WIKI, "--von", str(belegt))[0], 0)
        # Neue Seite: braucht seitenstatus: vorschlag und einen Beleg.
        neu = "3 📖 Wiki/👥 Akteure/Neu.md"
        ohne_status = self.schreibe("n1.txt", "---\nsummary: Neu\naliases: []\n---\n# Neu\nFakt. [[2026-11-10 Quelle|↗]]\n")
        self.assertEqual(self.cli("schreiben", neu, "--von", str(ohne_status), "--neu")[0], 5)
        ohne_beleg = self.schreibe("n2.txt", "---\nseitenstatus: vorschlag\nsummary: Neu\naliases: []\n---\n# Neu\nFakt.\n")
        self.assertEqual(self.cli("schreiben", neu, "--von", str(ohne_beleg), "--neu")[0], 5)
        gut = self.schreibe("n3.txt", "---\nseitenstatus: vorschlag\nsummary: Neu\naliases: []\n---\n# Neu\nFakt. [[2026-11-10 Quelle|↗]]\n")
        self.assertEqual(self.cli("schreiben", neu, "--von", str(gut), "--neu")[0], 0)

    def test_brain_json_ungueltiger_wiki_modus(self):
        import json

        self.schreibe("9 ⚙️ System/Verarbeitung/brain.json", json.dumps({"wiki_modus": "frei"}))
        self.assertNotEqual(self.cli("dateien")[0], 0)

    def test_alte_ordner_und_geteilt_sind_ohne_freigabe_gesperrt(self):
        entwurf = self.schreibe("entwurf.txt", "---\nseitenstatus: vorschlag\nsummary: Neu\naliases: []\n---\n# Neu\n")
        for gesperrt in ("2 📚 Teamwissen/Neu.md", "2 🎯 Unsere Vorhaben/Neu.md", "6 🤝 Geteilte Ergebnisse/Pitch/Handout.md"):
            self.assertEqual(self.cli("schreiben", gesperrt, "--von", str(entwurf), "--neu")[0], 2)
            self.assertFalse((self.vault / gesperrt).exists())

    def test_brain_json_solo_schuetzt_journal_typ_ordner_und_abschnitte(self):
        import json

        self.schreibe("9 ⚙️ System/Verarbeitung/brain.json", json.dumps({
            "name": "PKM",
            "modus": "solo",
            "autoren": ["Robin"],
            "zettelkasten": False,
            "geschuetzte_typen": ["journal"],
            "geschuetzte_ordner": ["4 🛠️ Arbeitsraum/🌍 Areas/🧔 Persönlich/🔒 Privat & HR"],
            "geschuetzte_abschnitte": ["## 📔 Journal"],
        }))
        journal = "1 📥 Eingang/2026/11/2026-11-26/2026-11-26 Journal.md"
        privat = "4 🛠️ Arbeitsraum/🌍 Areas/🧔 Persönlich/🔒 Privat & HR/LED.md"
        privat_pdf = "4 🛠️ Arbeitsraum/🌍 Areas/🧔 Persönlich/🔒 Privat & HR/Unterschrift.pdf"
        daily = "1 📥 Eingang/2026/11/2026-11-25/2026-11-25.md"
        self.schreibe(journal, "---\ntype: journal\n---\n# Journal\nGeheimer Gedanke.\n")
        self.schreibe(privat, "---\ntype: note\nsummary: Privat\naliases: []\n---\n# LED\n")
        self.schreibe(privat_pdf, "%PDF-1.4")
        self.schreibe(daily, "---\ntype: daily\n---\n# Tag\n## 📝 Kurznotizen\nFakt A.\n## 📔 Journal\nPrivat B.\n")

        # 1. scan, dateien, index und seitencheck blenden Journal & geschützten Ordner komplett aus
        scan_erg = json.loads(self.cli("scan", "--json")[1])
        offen = {e["pfad"] for e in scan_erg["quellen"]["neu"]}
        self.assertIn(daily, offen)
        self.assertNotIn(journal, offen)
        dateien_out = self.cli("dateien", "--alle")[1].splitlines()
        self.assertNotIn(journal, dateien_out)
        self.assertNotIn(privat, dateien_out)
        self.assertNotIn(privat_pdf, dateien_out)
        index_txt = self.cli("index", "--stdout")[1]
        self.assertIn("# PKM – Seitenindex", index_txt)
        self.assertNotIn("Journal.md", index_txt)
        self.assertNotIn("Privat & HR", index_txt)
        self.assertNotIn(privat, {s["path"] for s in verarbeitung.seitenverzeichnis_abfragen(self.vault)})

        # 2. Geschützter Abschnitt ändert den quellen_hash nicht (Altbestand-Schutz)
        h1 = verarbeitung.quellen_hash(self.lies(daily), vault=self.vault)
        self.schreibe(daily, "---\ntype: daily\n---\n# Tag\n## 📝 Kurznotizen\nFakt A.\n## 📔 Journal\nGeändert!\n")
        self.assertEqual(verarbeitung.quellen_hash(self.lies(daily), vault=self.vault), h1)

        # 3. Schreiben auf Journal oder geschützten Ordner ist ohne --freigabe gesperrt, mit --freigabe + --inklusive-typ lesbar
        entwurf = self.schreibe("j_neu.txt", "---\ntype: journal\n---\n# Neu\n")
        self.assertEqual(self.cli("schreiben", "1 📥 Eingang/2026/11/2026-11-26/Test.md", "--von", str(entwurf), "--neu")[0], 2)
        self.assertEqual(self.cli("dateien", "--inklusive-typ", "journal")[0], 2)
        mit_fg = self.cli("dateien", "--inklusive-typ", "journal", "--freigabe", "Reflexionslauf")[1].splitlines()
        self.assertIn(journal, mit_fg)

        # 4. On-Demand-Materialordner (📊 Präsentationen, 📚 Material) stehen im seitenindex.txt, fehlen aber bei --ohne-on-demand
        folie = "4 🛠️ Arbeitsraum/📊 Präsentationen/2026-07 KI-Kosten.pptx"
        self.schreibe(folie, "PPTX")
        self.assertIn(folie, self.cli("index", "--stdout")[1])
        self.assertIn(folie, self.cli("dateien", "4 🛠️ Arbeitsraum", "--alle")[1].splitlines())
        self.assertNotIn(folie, self.cli("dateien", "4 🛠️ Arbeitsraum", "--alle", "--ohne-on-demand")[1].splitlines())


if __name__ == "__main__":
    unittest.main()
