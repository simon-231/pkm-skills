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
