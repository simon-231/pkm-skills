"""Tests für Prüfungen, Pflegefakten und Formhinweise (brain_pruefen)."""

import json
import unittest

import verarbeitung
from testwerkzeug import (
    DAILY,
    ERKENNTNISINTERESSEN,
    IDEE,
    IMPORT,
    INSIGHT,
    PROJEKT,
    TECHNIK,
    VaultTest,
    WIKI,
    ZETTEL,
    patch_ueberall,
)


class PruefenTests(VaultTest):
    def test_regelverstoesse_und_beleggüte_werden_gemeldet(self):
        self.assertEqual(self.cli("pruefen")[0], 0)
        kaputt = "5 📤 KI-Outputs/💡 KI-Insights/Kaputt.md"
        karte = "5 📤 KI-Outputs/💡 KI-Insights/Karte.md"
        synthese = "5 📤 KI-Outputs/💡 KI-Insights/Synthese.md"
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: x\n---\n# Max\nSiehe [[Ergebnis]].\n")
        self.schreibe(INSIGHT, "---\ntype: insight\nstatus: vermutung\nsummary: x\n---\n# Muster\n"
                               "Nur [[2026-10-20]] und [[Ergebnis]].\n## Verbindungen\n- [[Kaputt]]\n")
        self.schreibe(kaputt, "---\ntype: insight\nstatus: offen\ninteresse: Spannungsfelder\n---\n# Kaputt\n")
        self.schreibe(karte, "---\ntype: map\nsummary: x\n---\n# Karte\n")
        self.schreibe(synthese, "---\ntype: synthese\nstatus: bestätigt\nsummary: x\n---\n# Synthese\n")
        vorher = self.stand()
        code, ergebnis = self.pruefen()
        self.assertEqual(vorher, self.stand())
        self.assertEqual(code, 1)
        befunde = {(b["stufe"], b["art"], b["seite"]) for b in ergebnis["befunde"]}
        self.assertLessEqual({
            ("fehler", "ohne_interesse", INSIGHT), ("hinweis", "kein_original", INSIGHT),
            ("fehler", "insight_status", kaputt), ("fehler", "insight_status", karte),
            ("hinweis", "ohne_summary", kaputt),
        }, befunde)
        self.assertFalse({b for b in befunde if b[2] == synthese})

    def test_beleggüte_und_ki_markierung_pro_zelle(self):
        for name in ("Budget", "Plan"):
            self.schreibe(f"1 📥 Eingang/2026/10/Paket/{name}.md", "---\ntype: resource\nherkunft: ki\n---\n# Paket\n")
        kopf = "---\ntype: insight\nstatus: vermutung\ninteresse: Thesen\nsummary: x\n---\n# I\n"
        faelle = (
            ("unmarkiert neben markiert", "[[Budget|¹]]\n🤖 [[Budget|¹]]\n", {"Budget"}),
            ("getrennte Tabellenzellen", "| 🤖 [[Budget|¹]] | [[Plan\\|²]] |\n", {"Plan"}),
            ("escapte Pipe in einer Zelle", r"| 🤖 [[Budget|¹]] \| [[Plan|²]] |", set()),
            ("Emoji im Link oder Code zählt nicht", "[[🤖 Praxis-Workshops]] `🤖` [[Budget|¹]]\n", {"Budget"}),
            ("Wegweiser zählt nicht als Beleg", "🤖 [[Budget|¹]]\n## Verlauf und Verbindungen\n- [[Budget|¹]]\n", set()),
        )
        for name, text, erwartet in faelle:
            with self.subTest(name=name):
                self.schreibe(INSIGHT, kopf + text)
                texte = [b["text"] for b in self.befunde("kein_original") if b["seite"] == INSIGHT]
                self.assertEqual(len(texte), len(erwartet))
                for ziel in erwartet:
                    self.assertTrue(any(f"[[{ziel}]]" in t for t in texte))

    def test_interesse_unbekannt(self):
        def insight(interesse):
            return f"---\ntype: insight\nstatus: vermutung\ninteresse: {interesse}\nsummary: x\n---\n# I\n"
        self.schreibe("5 📤 KI-Outputs/💡 KI-Insights/A.md", insight("Themen in Bewegung"))
        self.schreibe("5 📤 KI-Outputs/💡 KI-Insights/B.md", insight("Gibt es nicht"))
        self.schreibe("5 📤 KI-Outputs/💡 KI-Insights/C.md", insight("Neues Interesse"))
        self.assertEqual(self.befunde("interesse_unbekannt"), [], "ohne Datei keine Prüfung")
        self.schreibe(ERKENNTNISINTERESSEN, "---\ntype: note\n---\n## Vorab\n# Erkenntnisinteressen\nText.\n"
                      "## Themen in Bewegung\nLeitfrage.\n### Regeln\n## Spannungsfelder\n"
                      "# Wünsche für neue Interessen\n## Neues Interesse\n")
        befunde = self.befunde("interesse_unbekannt")
        self.assertEqual(sorted(b["seite"] for b in befunde),
                         ["5 📤 KI-Outputs/💡 KI-Insights/B.md", "5 📤 KI-Outputs/💡 KI-Insights/C.md"])
        self.assertTrue(all(b["stufe"] == "hinweis" and "Interesse unbekannt" in b["text"] for b in befunde))
        self.assertEqual(self.pruefen()[0], 0)

    def test_offene_vorschlaege_werden_gezaehlt(self):
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: x\naliases: []\n---\n# Max\nMag {~~Tee~>Kaffee~~}{>>[[2026-10-20]]<<}.\n"
                            "{++Fährt Rad.++}{>>[[2026-10-20]]<<}\n`{++kein Vorschlag++}`\n")
        self.schreibe(TECHNIK, "---\nsummary: x\naliases: []\n---\n# Rechner\n{--MacBook.--}{>>verkauft<<}\n")
        self.schreibe("4 🛠️ Arbeitsraum/Pitch.md", "---\nstatus: vorschlag\nsummary: x\naliases: []\n---\n# Pitch\n")
        self.schreibe(INSIGHT, "# Muster\n{++Zählt nicht im Teamwissen.++}\n")
        code, ergebnis = self.pruefen()
        self.assertEqual(code, 0, "ein offener Vorschlag ist kein Fehler")
        self.assertEqual(ergebnis["offene_vorschlaege"], {"vorschlaege": 3, "seiten": 2, "neue_seiten": 1})
        self.assertIn("Offene Vorschläge: 3 auf 2 Seiten; 1 neue Seiten mit seitenstatus: vorschlag", self.cli("pruefen")[1])
        # seitenstatus: vorschlag (oder sonstige KI-Status) im 3 📖 Wiki meldet pruefen als Fehler
        self.schreibe(IDEE, "---\ntype: idee\nseitenstatus: vorschlag\nsummary: x\naliases: []\n---\n# Gesangskurs\nIdee. [[2026-10-20|↗]]\n")
        code_wiki, erg_wiki = self.pruefen()
        self.assertEqual(code_wiki, 1)
        self.assertTrue(any(b["art"] == "wiki_seitenstatus" and b["seite"] == IDEE for b in erg_wiki["befunde"]))

    def test_check_und_scan_ignorieren_links_in_vorschlaegen(self):
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: x\n---\n# Max\n{++Fährt Rad.++}{>>[[2026-10-20]]<<}\n")
        self.alle_erledigt()
        self.schreibe(DAILY, self.lies(DAILY) + "Geändert.\n")
        code, ausgabe, _ = self.cli("check", WIKI, "--json")
        self.assertEqual((code, json.loads(ausgabe)["quellen"]), (0, []))
        self.assertNotIn(WIKI, [e["seite"] for e in self.scan()["betroffene_seiten"]])

    def test_mehrdeutig_ohne_hauptarchiv(self):
        self.schreibe("3 📖 Wiki/👥 Akteure/Nora.md", "# Nora\n")
        self.schreibe("8 📂 Archiv/Alt/Nora.md", "# alt\n")
        self.schreibe("5 📤 KI-Outputs/Robin/Export/Nora.md", "# export-kopie\n")
        self.schreibe("3 📖 Wiki/💡 Begriffe/Verweis.md", "# V\n[[Nora]]{-- [[Toter Link]]--}{>>entfernt<<}\n")
        self.alle_erledigt()
        scan_erg = self.scan()
        self.assertEqual(scan_erg["warnungen"]["mehrdeutig"], [])
        self.assertNotIn({"seite": "3 📖 Wiki/💡 Begriffe/Verweis.md", "link": "Toter Link"},
                         scan_erg["warnungen"]["nicht_aufloesbar"])
        # Das Projektarchiv ist kein Hauptarchiv: gleichnamige Seiten dort machen den Link mehrdeutig.
        self.schreibe("4 🛠️ Arbeitsraum/_Archiv/2025/Nora.md", "# alt\n")
        self.assertEqual(len(self.scan()["warnungen"]["mehrdeutig"]), 1)

class PflegeTests(VaultTest):
    def test_pflege_backlinks_belege_und_gesperrte_bereiche(self):
        self.schreibe("1 📥 Eingang/Quelle.pdf", "Testdatei")
        self.schreibe("1 📥 Eingang/Quelle (Inhalt).md", '---\noriginal: "[[Quelle.pdf]]"\n---\nWiedergabe.\n')
        self.schreibe(WIKI, "---\nsummary: Max\naliases: []\n---\n# Max\n[[Max]] [[Projekt A]] [[Quelle.pdf]] [[Quelle (Inhalt)]]\n"
                            "{++[[Ein Artikel]]++}{>>Beleg<<}\n")
        self.schreibe(DAILY, "[[Rechner]]\n")
        self.schreibe(ZETTEL, "[[Rechner]]\n")

        vorher = self.stand()
        lesen = verarbeitung.lies

        def erlaubt(pfad):
            rel = verarbeitung.vault_pfad(self.vault, pfad)
            self.assertFalse(rel.startswith(("7 🗃️ Zettelkasten/", "8 📂 Archiv/")))
            return lesen(pfad)

        with patch_ueberall("lies", side_effect=erlaubt):
            code, ausgabe, fehler = self.cli("pflege", "--json")
        self.assertEqual(code, 0, fehler)
        self.assertEqual(self.stand(), vorher)
        seiten = {s["seite"]: s for s in json.loads(ausgabe)["seiten"]}
        self.assertTrue(seiten[TECHNIK]["verwaist"])
        self.assertFalse(seiten[PROJEKT]["verwaist"])
        self.assertTrue(seiten[WIKI]["verwaist"], "Selbstlink verhindert Verwaisung nicht")
        self.assertEqual(seiten[WIKI]["belege"], 1, "Original + Begleitnotiz zählen als ein Beleg; Vorschlag separat")
        self.assertEqual(seiten[WIKI]["zusaetzliche_originale_im_vorschlag"], [IMPORT])


class FormUndFreigabeHinweiseTests(VaultTest):
    SEITE = "3 📖 Wiki/👥 Akteure/Lena.md"

    def test_kurzbeleg_und_normale_wikilinks_im_wiki_erlaubt_rohe_quellpfade_gemeldet(self):
        ziel = "3 📖 Wiki/👥 Akteure/Kim.md"
        eintrag = "1 📥 Eingang/2026/10/2026-10-20/2026-10-20 Notiz.md"
        alt = (f"---\ntype: wiki\nsummary: Nachbarin\naliases: []\n---\n# Lena\n\n"
               f"Lena kennt [[Kim]] ([[1 📥 Eingang/2026/10/2026-10-20/2026-10-20 Notiz]]).\n")
        self.schreibe(self.SEITE, alt)
        self.schreibe(ziel, "---\ntype: wiki\nsummary: Kollege\naliases: []\n---\n# Kim\nKollege. [[2026-10-20 Notiz|↗]]\n")
        self.schreibe(eintrag, "---\nauthor: Robin\n---\n# Notiz\n")
        self.alle_erledigt()
        self.assertEqual(self.befunde("belegform"), [])

        self.cli("lauf-start")
        # Kurz-Badge |↗, Kurzdatum |20.10. und normale [[Wikilinks]] auf andere Seiten sind ohne Hinweis gültig
        gut = alt + "\nSie mag Tee. [[2026-10-20 Notiz#Abend|↗]] Siehe [[Kim]].\n"
        self.assertEqual(self.schreiben(self.SEITE, gut)[0], 0)
        self.assertEqual(self.befunde("belegform"), [])

        # Roher Quellpfad/Anker ohne Kurz-Alias wird als Hinweis gemeldet
        schlecht = gut + "\nTrinkt Kaffee. [[1 📥 Eingang/2026/10/2026-10-20/2026-10-20 Notiz#Abend]]\n"
        self.assertEqual(self.schreiben(self.SEITE, schlecht)[0], 0)
        self.assertEqual(len(self.befunde("belegform")), 1)
        self.assertEqual(self.cli("lauf-ende")[0], 0)
        self.assertEqual(len(self.befunde("belegform")), 1)

    def test_geteilt_meldet_interne_artefakte_und_laesst_saubere_dateien_in_ruhe(self):
        sauber_md = "6 🤝 Geteilte Ergebnisse/Pitch/Handout.md"
        unsauber_md = "6 🤝 Geteilte Ergebnisse/Pitch/Entwurf.md"
        unsauber_html = "6 🤝 Geteilte Ergebnisse/Pitch/Deck.html"
        self.schreibe(sauber_md, "# Handout\n\nSauberer Text mit [Weblink](https://example.org).\n")
        self.schreibe(unsauber_md, "# Entwurf\n\n{++Offen++}\n\n> [!kommentar] Robin · 16.11.2026 10:00\n> Intern\n\nSiehe [[Max]].\n")
        self.schreibe(unsauber_html, '<a href="obsidian://open?vault=Brain">Intern</a>\n')
        befunde = self.befunde("geteilt_unsauber")
        self.assertEqual({b["seite"] for b in befunde}, {unsauber_md, unsauber_html})
        self.assertEqual([b for b in self.pruefen()[1]["befunde"] if b["seite"].startswith("6 🤝 Geteilte Ergebnisse/")], befunde)

    def test_insights_trennen_externe_quellen_per_weltkugel_und_zaehlen_nur_interne_originale(self):
        web_quelle = "2 🔄 Importe/Web/anthropic.com/Working with AI.md"
        insight = "5 📤 KI-Outputs/💡 KI-Insights/Praxis und Forschung.md"
        self.schreibe(
            web_quelle,
            '---\ntype: resource\nherkunft: extern\nimport_art: web\nsource_url: "https://www.anthropic.com/research/working-with-ai"\n'
            'source_hash: "' + ("b" * 64) + '"\nsummary: Studie\n---\n# Working with AI\n\nBefund.\n',
        )
        basis = (
            '---\ntype: insight\ninteresse: Themen in Bewegung\nseitenstatus: vermutung\nstaerke: 2\n'
            'created: "2026-10-20T12:00:00+02:00"\nsummary: Abgleich\n---\n# Praxis und Forschung\n\n## Belege\n'
        )
        # Nur 1 internes Original + unmarkierte externe Quelle -> beide Hinweise schlagen an
        self.schreibe(insight, basis + "- Intern [[2026-10-20|¹]]\n- Extern ohne Marker [[Working with AI|²]]\n")
        arten = {b["art"] for b in self.pruefen()[1]["befunde"] if b["seite"] == insight}
        self.assertIn("externe_quelle_unmarkiert", arten)
        self.assertIn("wenige_originale", arten)

        # 2 interne Originale + 🌐-Kennzeichnung -> sauber
        self.schreibe(insight, basis + "- Intern [[2026-10-20|¹]]\n- Intern 2 [[Ein Artikel|²]]\n- 🌐 Anthropic: [[Working with AI|³]]\n")
        arten_sauber = {b["art"] for b in self.pruefen()[1]["befunde"] if b["seite"] == insight}
        self.assertNotIn("externe_quelle_unmarkiert", arten_sauber)
        self.assertNotIn("wenige_originale", arten_sauber)


if __name__ == "__main__":
    unittest.main()
