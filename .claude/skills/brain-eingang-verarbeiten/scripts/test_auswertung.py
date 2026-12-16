"""Tests für zuletzt bearbeitete Seiten, Zitate und Berichte (brain_auswertung)."""

import json
import unittest

from testwerkzeug import CHANGELOGS, DAILY, IDEE, INSIGHT, VaultTest, WIKI, ZETTEL


class ZuletztTests(VaultTest):
    def test_reihenfolge_beschreibung_und_grenzen(self):
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: Kollege\ncreated: 2026-09-01\nupdated:\n  - \"[[2026-09-02]]\"\n"
                            "  - \"[[2026-10-25]]\"\n---\n# Max\nText.\n")
        self.schreibe(IDEE, "---\ncreated: \"2026-10-26T10:00:00+01:00\"\n---\n# Neu\n**Ein [[Rechner|Gerät]] hilft.** Zweiter Satz.\n")
        self.schreibe(INSIGHT, "---\ntype: insight\nstatus: vermutung\nupdated: 2026-10-20\n---\n# Muster\n**Kernaussage:** Wir mögen Muster.\n")
        self.schreibe(ZETTEL, "---\nupdated: 2026-10-31\n---\n# Zettel\n")
        self.schreibe(CHANGELOGS + "2026-10-01 Verarbeitung.md", "# Alt\n")
        self.schreibe(CHANGELOGS + "2026-10-26 Verarbeitung.md", "# Neu\n")
        vorher = self.stand()
        code, ausgabe, _ = self.cli("zuletzt", "--inklusive-insights", "--json")
        self.assertEqual(code, 0)
        ergebnis = json.loads(ausgabe)
        self.assertEqual([s["name"] for s in ergebnis["seiten"][:3]], ["Gesangskurs", "Max", "Muster"])
        self.assertEqual([s["stand"] for s in ergebnis["seiten"][:3]], ["2026-10-26", "2026-10-25", "2026-10-20"])
        beschreibungen = {s["name"]: s["beschreibung"] for s in ergebnis["seiten"][:3]}
        self.assertEqual(beschreibungen, {"Gesangskurs": "Ein Gerät hilft.", "Max": "Kollege", "Muster": "Wir mögen Muster."})
        self.assertEqual(ergebnis["seiten"][2]["bereich"], "Insights · vermutung")
        self.assertEqual(ergebnis["seiten"][0]["bereich"], "Wiki · 🌱 Ideen")
        self.assertFalse(any("Zettel" in s["seite"] for s in ergebnis["seiten"]))
        self.assertEqual(ergebnis["changelog"], CHANGELOGS + "2026-10-26 Verarbeitung.md")
        self.assertEqual(len(json.loads(self.cli("zuletzt", "--anzahl", "1", "--inklusive-insights", "--json")[1])["seiten"]), 1)
        self.assertEqual(vorher, self.stand())


class ZitateUndIndexTests(VaultTest):
    def test_zitate_prueft_inline_tabellen_vorschlaege_und_blockzitate(self):
        self.schreibe(DAILY, "# 20.10.\n## Abend\nIch habe **heute** am Rechner\nlange gearbeitet und war sehr müde.\n")
        self.schreibe(INSIGHT, "---\ntype: insight\nstatus: vermutung\n---\n# Muster\n"
                               "| [[2026-10-20#Abend\\|20.10.]] | „heute am Rechner lange gearbeitet“ |\n"
                               "| [[2026-10-20#Abend\\|20.10.]] | „am Rechner … war sehr müde“ |\n"
                               "| [[2026-10-20#Abend\\|20.10.]] | „steht nirgends in der Quelle“ |\n"
                               "- {++„sehr müde“++}{>>[[2026-10-20#Abend|20.10.]]<<}\n\n"
                               "Absatz ohne Quellenlink: „wird nicht geprüft“.\n")
        self.assertEqual(self.cli("zitate", INSIGHT, "--json")[0], 2)
        code, ausgabe, _ = self.cli("zitate", INSIGHT, "--inklusive-insights", "--json")
        self.assertEqual(code, 1)
        self.assertEqual([b["gefunden"] for b in json.loads(ausgabe)], [True, True, False, True])

        rel = "4 🛠️ Arbeitsraum/Formate/Praxisreise.md"
        self.schreibe(rel, '---\nquellen:\n  - "[[2026-10-20|20.10.]]"\n---\n# X\n'
                           "> Ich habe heute am Rechner lange gearbeitet und war sehr müde.\n> Frei erfundenes Zitat.\n")
        self.assertEqual([b["gefunden"] for b in json.loads(self.cli("zitate", rel, "--json")[1])], [True, False])

    def test_zitate_ignoriert_markdown_links_seitentitel_und_einzelwoerter(self):
        ziel = "3 📖 Wiki/🎯 Unsere Themen/Thema X.md"
        self.schreibe(ziel, "---\ntype: wiki\nsummary: s\naliases: []\n---\n# Thema X\n## Unterpunkt\nText.\n")
        self.schreibe(DAILY, "# 20.10.\nWir waren müde.\n")
        self.schreibe(
            WIKI,
            "---\ntype: wiki\nsummary: s\naliases: []\n---\n# Max\n"
            "- Strang „[Thema X](<../🎯 Unsere Themen/Thema X.md>)“ und Abschnitt „Unterpunkt“ in [[Thema X]].[[2026-10-20|¹]]\n"
            "- Einzelwort „müde“ wird nicht als Zitat gewertet.[[2026-10-20|¹]]\n",
        )
        self.assertEqual(self.cli("zitate", WIKI)[0], 0)

    def test_seitenindex_schreibt_alle_bereiche_inkl_zettelkasten_ohne_archiv(self):
        self.schreibe(
            WIKI,
            '---\ntype: wiki\nseitenstatus: bestätigt\naliases:\n  - "Maxi"\n'
            'summary: |\n  Erste Zeile.\n  Zweite Zeile.\n---\n# Max\nText.\n',
        )
        self.schreibe("6 🤝 Geteilte Ergebnisse/Pitch/Handout.md", "# Handout\nBereit für Stakeholder.\n")
        self.schreibe("1 📥 Eingang/2026/10/Entwurf.md", "---\nverarbeiten: nein\n---\n# Privat\n")
        vorher_wiki = self.lies(WIKI)

        code, ausgabe, fehler = self.cli("index", "--json")
        self.assertEqual(code, 0, fehler)
        nach_pfad = {e["pfad"]: e for e in json.loads(ausgabe)["eintraege"]}
        for erwartet in (WIKI, "6 🤝 Geteilte Ergebnisse/Pitch/Handout.md", DAILY, INSIGHT, ZETTEL):
            self.assertIn(erwartet, nach_pfad)
        self.assertNotIn("8 📂 Archiv/Alt.md", nach_pfad)
        self.assertNotIn("1 📥 Eingang/2026/10/Entwurf.md", nach_pfad)
        self.assertEqual(nach_pfad[WIKI]["summary"], "Erste Zeile. Zweite Zeile.")

        index_datei = self.vault / "seitenindex.txt"
        vorher_mtime = index_datei.stat().st_mtime_ns
        code_team, team_text, _ = self.cli("index", "--ohne-zettelkasten")
        self.assertEqual(code_team, 0)
        self.assertNotIn("Zettelkasten", team_text)
        self.assertNotIn(ZETTEL, team_text)
        self.assertEqual(index_datei.stat().st_mtime_ns, vorher_mtime)
        self.assertEqual(self.lies(WIKI), vorher_wiki)


if __name__ == "__main__":
    unittest.main()
