"""Tests der Schreibrechte und Prüfregeln für Teamwissen, Eingang und Insights (brain_schreibregeln)."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import verarbeitung
from testwerkzeug import (
    CHANGELOGS,
    DAILY,
    DOSSIER,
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


class SchreibrechteTests(VaultTest):
    def setUp(self):
        super().setUp()
        self.alle_erledigt()

    def test_verbotene_zonen_bleiben_unveraendert(self):
        text = "---\nstatus: vorschlag\n---\n# Neu\nText.\n"
        for rel in (IMPORT, ZETTEL, "7 🗃️ Zettelkasten/Neu.md", "6 🤝 Geteilte Ergebnisse/Pitch/Handout.md",
                    "8 📂 Archiv/Neu.md", "9 ⚙️ System/Neu.md", "9 ⚙️ System/Schema-Vorschläge.md",
                    ERKENNTNISINTERESSEN, "Schema.md", ".obsidian/versteckt.md", "5 📤 KI-Outputs/.versteckt/X.md"):
            vorher = (self.vault / rel).read_bytes() if (self.vault / rel).exists() else None
            code, _, fehler = self.schreiben(rel, text)
            self.assertEqual(code, 2, rel)
            self.assertIn("Keine Schreibrechte", fehler)
            nachher = (self.vault / rel).read_bytes() if (self.vault / rel).exists() else None
            self.assertEqual(vorher, nachher, rel)
        self.assertIn("Alex", self.schreiben(ZETTEL, text)[2])
        self.assertIn("Archiv", self.schreiben("8 📂 Archiv/Neu.md", text)[2])
        self.assertIn("--freigabe", self.schreiben("8 📂 Archiv/Neu.md", text)[2])

    def test_freigabe_hebt_grenzen_auf(self):
        text = "# Neu\nText.\n"
        for rel in (IMPORT, ZETTEL, "6 🤝 Geteilte Ergebnisse/Pitch/Handout.md", "8 📂 Archiv/Neu.md", "9 ⚙️ System/Neu.md", "Schema.md"):
            code, _, fehler = self.schreiben(rel, text, "--freigabe", "Nutzer hat im Chat bestätigt")
            self.assertEqual(code, 0, f"{rel}: {fehler}")
            self.assertIn("Mit Freigabe geschrieben", fehler)
            geschrieben = (self.vault / rel).read_text(encoding="utf-8")
            if rel == IMPORT:
                self.assertEqual(verarbeitung.koerper(geschrieben), text)
                self.assertEqual(self.verarbeitet_hash(rel), self.quellen_hash(rel))
            else:
                self.assertEqual(geschrieben, text, rel)

    def test_freigabe_nicht_fuer_versteckte_pfade_und_nicht_leer(self):
        text = "# Neu\n"
        versteckt = self.vault / ".obsidian/versteckt.md"
        vorher = versteckt.read_bytes() if versteckt.exists() else None
        code, _, fehler = self.schreiben(".obsidian/versteckt.md", text, "--freigabe", "ok")
        self.assertEqual(code, 2)
        self.assertEqual(vorher, versteckt.read_bytes() if versteckt.exists() else None)
        code, _, fehler = self.schreiben("8 📂 Archiv/Neu.md", text, "--freigabe", "  ")
        self.assertEqual(code, 2)
        self.assertIn("braucht einen Grund", fehler)
        self.assertFalse((self.vault / "8 📂 Archiv/Neu.md").exists())

    def test_freigabe_erlaubt_direkte_aenderung_im_teamwissen(self):
        alt = (self.vault / TECHNIK).read_text(encoding="utf-8")
        neu = alt + "\nDirekt ergänzt.\n"
        self.assertEqual(self.schreiben(TECHNIK, neu)[0], 5)
        self.assertEqual(self.schreiben(TECHNIK, neu, "--freigabe", "bestätigt")[0], 0)
        self.assertEqual((self.vault / TECHNIK).read_text(encoding="utf-8"), neu)

    def test_teamwissen_und_outputs_erlaubt(self):
        vorschlag = ("---\nstatus: vorschlag\nsummary: Neu\naliases: []\n---\n# Neu\n"
                     "Text.[[2026-10-20|¹]]\n")
        for rel in ("4 🛠️ Arbeitsraum/Neu.md", "4 🛠️ Arbeitsraum/_Archiv/2025/P.md"):
            self.assertEqual(self.schreiben(rel, vorschlag)[0], 0, rel)
        wiki_direkt = ("---\ntype: wiki\nsummary: Neu\naliases: []\n---\n# Neu\n"
                       "Text.[[2026-10-20|¹]]\n")
        idee_direkt = ("---\ntype: idee\nsummary: Neu\naliases: []\n---\n# Gesangskurs\n"
                       "Idee, noch nicht beschlossen.[[2026-10-20|¹]]\n")
        self.assertEqual(self.schreiben("3 📖 Wiki/Neu.md", wiki_direkt)[0], 0)
        self.assertEqual(self.schreiben(IDEE, idee_direkt)[0], 0)
        entwurf_ohne_fussnote = "---\nseitenstatus: vorschlag\nsummary: Pitch\naliases: []\n---\n# Pitch\nFreier Entwurf ohne Fußnoten.\n"
        self.assertEqual(self.schreiben("4 🛠️ Arbeitsraum/Pitch.md", entwurf_ohne_fussnote)[0], 0)
        for rel in ("5 📤 KI-Outputs/📄 Dossiers/Neu.md", "5 📤 KI-Outputs/Alex/Neu.md",
                    CHANGELOGS + "2026 KW44 Wochenbericht.md", "5 📤 KI-Outputs/💡 KI-Insights/Neu.md"):
            self.assertEqual(self.schreiben(rel, "# Neu\nText.\n")[0], 0, rel)
        self.assertEqual(self.schreiben(DOSSIER, "# Ergebnis\nGanz neu geschrieben.\n")[0], 0)


class PruefregelTeamwissenTests(VaultTest):
    """Arbeitsraum: 100 % CriticMarkup-Vorschlagspflicht (außer `vorschlag`). Wiki: direktes Schreiben mit Beleg."""

    ARBEITSRAUM_SEITE = "4 🛠️ Arbeitsraum/🛠️ Technik/Lena.md"
    WIKI_SEITE = "3 📖 Wiki/👥 Akteure/Lena.md"
    TEXT = ("---\ntype: vorhaben\naliases:\n  - Leni\nsummary: Nachbarin\nupdated:\n  - \"[[2026-10-20]]\"\n---\n"
            "# Lena\n\nLena ist meine Nachbarin.\nSie mag Tee.\n")
    WIKI_TEXT = ("---\ntype: wiki\naliases:\n  - Leni\nsummary: Nachbarin\nupdated:\n  - \"[[2026-10-20]]\"\n---\n"
                 "# Lena\n\nLena wohnt nebenan.[[2026-10-20|¹]]\n")

    def setUp(self):
        super().setUp()
        self.schreibe(self.ARBEITSRAUM_SEITE, self.TEXT)
        self.schreibe(self.WIKI_SEITE, self.WIKI_TEXT)

    def test_neuer_listenpunkt_nur_mit_strich_im_vorschlag(self):
        liste = self.TEXT + "\n## Rolle\n- Wohnt nebenan.\n"
        self.schreibe(self.ARBEITSRAUM_SEITE, liste)
        richtig = liste + "{++- Hat einen Garten.++}{>>[[2026-10-20]]<<}\n"
        self.assertEqual(self.schreiben(self.ARBEITSRAUM_SEITE, richtig)[0], 0)
        self.schreibe(self.ARBEITSRAUM_SEITE, liste)
        falsch = liste + "- {++Hat einen Garten.++}{>>[[2026-10-20]]<<}\n"
        self.assertEqual(self.schreiben(self.ARBEITSRAUM_SEITE, falsch)[0], 5)

    def test_neuer_abschnitt_mit_leerzeilen_im_vorschlag(self):
        mit_abschnitt = self.TEXT + "\n## Rolle\n\nWohnt nebenan.\n"
        self.schreibe(self.ARBEITSRAUM_SEITE, mit_abschnitt)
        richtig = mit_abschnitt.replace(
            "## Rolle", "{++## Garten\n\nSie hat einen Garten.[[2026-10-20|¹]]\n\n++}{>>Grund<<}## Rolle")
        self.assertEqual(self.schreiben(self.ARBEITSRAUM_SEITE, richtig)[0], 0)
        self.assertEqual(verarbeitung.ablehnen(richtig), mit_abschnitt)
        self.assertIn("Garten.[[2026-10-20|¹]]\n\n## Rolle", verarbeitung.annehmen(richtig))
        self.schreibe(self.ARBEITSRAUM_SEITE, mit_abschnitt)
        falsch = mit_abschnitt.replace(
            "## Rolle", "{++## Garten\n\nSie hat einen Garten.++}{>>Grund<<}\n\n## Rolle")
        self.assertEqual(self.schreiben(self.ARBEITSRAUM_SEITE, falsch)[0], 5)

    def test_neuer_vorschlag_erlaubt_auch_neben_offenem(self):
        for vorschlag in ("Sie mag {~~Tee~>Kaffee~~}{>>seit Oktober, [[2026-10-20|20.10.2026]]<<}.",
                          "{~~Sie mag Tee.~>Sie mag Kaffee.~~}{>>[[2026-10-20]]<<}",
                          "{--Sie mag Tee.--}{>>stimmt nicht mehr<<}",
                          "Sie mag Tee.\n{++Sie hat einen Garten.++}{>>[[2026-10-20]]<<}"):
            code, _, fehler = self.schreiben(self.ARBEITSRAUM_SEITE, self.TEXT.replace("Sie mag Tee.", vorschlag))
            self.assertEqual(code, 0, (vorschlag, fehler))
            self.schreibe(self.ARBEITSRAUM_SEITE, self.TEXT)
        offen = self.TEXT.replace("Sie mag Tee.", "Sie mag {~~Tee~>Kaffee~~}{>>[[2026-10-20]]<<}.")
        self.schreibe(self.ARBEITSRAUM_SEITE, offen)
        zweiter = offen.replace("Lena ist meine Nachbarin.", "Lena ist meine {~~Nachbarin~>Kollegin~~}{>>[[2026-10-21]]<<}.")
        code, _, fehler = self.schreiben(self.ARBEITSRAUM_SEITE, zweiter)
        self.assertEqual(code, 0, fehler)

    def test_eigenen_offenen_vorschlag_ueberarbeiten_und_zurueckziehen(self):
        offen = self.TEXT.replace("Sie mag Tee.", "Sie mag {~~Tee~>Kaffee~~}{>>[[2026-10-20]]<<}.")
        self.schreibe(self.ARBEITSRAUM_SEITE, offen)
        self.assertEqual(self.schreiben(self.ARBEITSRAUM_SEITE, offen.replace("Kaffee~~", "Kakao~~"))[0], 0)
        self.assertEqual(self.schreiben(self.ARBEITSRAUM_SEITE, self.TEXT)[0], 0)

    def test_direkte_aenderung_im_arbeitsraum_verweigert(self):
        vorher = (self.vault / self.ARBEITSRAUM_SEITE).read_bytes()
        for neu in (self.TEXT.replace("Sie mag Tee.", "Sie mag Kaffee."),
                    self.TEXT.replace("Lena ist meine Nachbarin.\n", ""),
                    self.TEXT + "Neue Zeile ohne Vorschlag.\n",
                    self.TEXT.replace("Sie mag Tee.", "Sie mag Tee. ^tee")):
            code, _, fehler = self.schreiben(self.ARBEITSRAUM_SEITE, neu)
            self.assertEqual(code, 5, neu)
            self.assertIn("Nur als Vorschlag", fehler)
            self.assertEqual((self.vault / self.ARBEITSRAUM_SEITE).read_bytes(), vorher)

    def test_direkte_ergaenzung_im_wiki_braucht_originalbeleg_und_erlaubt_kurzbadge_und_wikilinks(self):
        neu = self.WIKI_TEXT + "\nDer Termin dauerte einen Tag. [[2026-10-20|↗]]\n"
        self.assertEqual(self.schreiben(self.WIKI_SEITE, neu)[0], 0)
        # Kurzdatum |20.10., Anhängen an bestehenden Absatz sowie normale [[Wikilinks]] im Wegweiser sind direkt erlaubt
        erweitert = (self.WIKI_TEXT.rstrip("\n") + " Sie trinkt Tee. [[2026-10-20|20.10.]]\n\n"
                     "## Siehe auch\n- [[Max]]\n")
        self.assertEqual(self.schreiben(self.WIKI_SEITE, erweitert)[0], 0)
        self.schreibe(self.WIKI_SEITE, self.WIKI_TEXT)
        gedankengang = (self.WIKI_TEXT + "\nDer Termin dauerte einen Tag.\n"
                        "Er endete am Nachmittag. [[2026-10-20|↗]]\n")
        self.assertEqual(self.schreiben(self.WIKI_SEITE, gedankengang)[0], 0)
        mit_anker = self.WIKI_TEXT + "\nDer Termin dauerte einen Tag. [[2026-10-20#Abschnitt|↗]]\n"
        self.schreibe(self.WIKI_SEITE, mit_anker)
        korrigiert = mit_anker.replace("einen Tag.", "zwei Tage.")
        self.assertEqual(self.schreiben(self.WIKI_SEITE, korrigiert)[0], 0)
        self.schreibe(self.WIKI_SEITE, self.WIKI_TEXT)
        self.schreibe(DAILY, "---\nherkunft: ki\n---\n# Zusammenstellung\nDer Termin dauerte einen Tag.\n")
        for falsch in (
            self.WIKI_TEXT + "\nDer Termin dauerte einen Tag.\n",
            self.WIKI_TEXT + "\nDer Termin dauerte einen Tag. [[Projekt A]]\n",
            self.WIKI_TEXT + "\nDer Termin dauerte einen Tag. [[2026-10-20|↗]]\n",
        ):
            code, _, fehler = self.schreiben(self.WIKI_SEITE, falsch)
            self.assertEqual(code, 5, falsch)
            self.assertIn("Schreibregel im Wiki", fehler)

    def test_neue_wiki_und_ideen_seiten_ohne_seitenstatus_und_ohne_criticmarkup(self):
        rel = "3 📖 Wiki/Neue Seite.md"
        basis = "---\ntype: wiki\nsummary: Thema\naliases: []\n---\n# Thema\n"
        # Im Wiki sind weder `seitenstatus: vorschlag` noch `seitenstatus: kandidat` noch CriticMarkup erlaubt
        for verboten_status in ("vorschlag", "kandidat"):
            mit_status = f"---\ntype: wiki\nseitenstatus: {verboten_status}\nsummary: Thema\naliases: []\n---\n# Thema\n\nEin Fakt.[[2026-10-20|¹]]\n"
            code, _, fehler = self.schreiben(rel, mit_status)
            self.assertEqual(code, 5, verboten_status)
            self.assertIn("ohne `seitenstatus`", fehler)
        mit_kritik = basis + "\n{++Ein Fakt.[[2026-10-20|¹]]++}{>>Grund<<}\n"
        self.assertEqual(self.schreiben(rel, mit_kritik)[0], 5)
        self.assertEqual(self.schreiben(rel, basis + "\nEin Fakt.[[2026-10-20|¹]]\n")[0], 0)
        gruppiert = "3 📖 Wiki/Neue Gruppe.md"
        self.assertEqual(self.schreiben(
            gruppiert, basis + "\nEin Fakt.\nEin zusammengehöriger Aspekt.[[2026-10-20|¹]]\n"
        )[0], 0)
        # Ideen liegen unter 3 📖 Wiki/🌱 Ideen/, wie alle Wiki-Seiten ohne seitenstatus und mit Beleg
        idee_rel = "3 📖 Wiki/🌱 Ideen/Neue Idee.md"
        idee_ok = "---\ntype: idee\nsummary: Idee\naliases: []\n---\n# Idee\n\n- Punkt A.\n- Punkt B.[[2026-10-20|¹]]\n"
        idee_unbelegt = "---\ntype: idee\nsummary: Idee\naliases: []\n---\n# Idee\n\n- Punkt ohne Beleg.\n"
        self.assertEqual(self.schreiben(idee_rel, idee_unbelegt)[0], 5)
        self.assertEqual(self.schreiben(idee_rel, idee_ok)[0], 0)
        self.assertEqual(self.schreiben("3 📖 Wiki/Ohne Beleg.md", basis + "\nEin Fakt ohne Beleg.\n")[0], 5)
        self.assertEqual(self.schreiben(
            rel, basis + "\nEin Fakt ohne Beleg.\n", "--freigabe", "Neue Seite bestätigt"
        )[0], 0)

    def test_neue_seite_status_metadaten_und_schutz_im_arbeitsraum(self):
        rel = "4 🛠️ Arbeitsraum/⚖️ Pitch/Entwurf.md"
        code, _, fehler = self.schreiben(rel, "---\ntype: vorhaben\n---\n# Entwurf\n")
        self.assertEqual(code, 5)
        self.assertIn("seitenstatus: vorschlag", fehler)
        # `seitenstatus: kandidat` gibt es auch im Arbeitsraum nicht mehr
        self.assertEqual(self.schreiben(rel, "---\ntype: vorhaben\nseitenstatus: kandidat\nsummary: Erst\naliases: []\n---\n# Entwurf\n")[0], 5)
        self.assertFalse((self.vault / rel).exists())

        # Unbestätigter KI-Entwurf (`seitenstatus: vorschlag`) darf direkt ohne CriticMarkup weiterbearbeitet werden; Frontmatter bleibt geschützt
        neu = ("---\ntype: vorhaben\nseitenstatus: vorschlag\nsummary: Erst\naliases: []\n---\n# Entwurf\n"
               "Erster Entwurf.\n")
        self.assertEqual(self.schreiben(rel, neu)[0], 0)
        ausgebaut = neu + "\nDirekt ohne CriticMarkup am eigenen KI-Vorschlag ergänzt.\n"
        self.assertEqual(self.schreiben(rel, ausgebaut)[0], 0)
        for falsch in (
            ausgebaut.replace("summary: Erst", "summary: Zweit"),
            ausgebaut.replace("aliases: []", "aliases: [N]"),
            ausgebaut.replace("seitenstatus: vorschlag\n", ""),
        ):
            self.assertEqual(self.schreiben(rel, falsch)[0], 5, falsch)
            self.assertEqual(self.lies(rel), ausgebaut)
        self.assertEqual(self.schreiben(self.WIKI_SEITE, self.WIKI_TEXT.replace("type: wiki", "type: wiki\nseitenstatus: vorschlag"))[0], 5)

        # Sobald das Team den Entwurf übernommen hat (kein seitenstatus: vorschlag mehr), gilt 100 % CriticMarkup-Ordnerschutz
        uebernommen = ausgebaut.replace("seitenstatus: vorschlag\n", "")
        self.schreibe(rel, uebernommen)
        self.assertEqual(self.schreiben(rel, uebernommen + "\nDirekter Eingriff.\n")[0], 5)
        mit_kritik = uebernommen.replace("Erster Entwurf.", "{~~Erster Entwurf.~>Geprüfter Entwurf.~~}{>>Begründung<<}")
        self.assertEqual(self.schreiben(rel, mit_kritik)[0], 0)

        # Begleitnotiz im Arbeitsraum braucht keinen seitenstatus
        sidecar = "4 🛠️ Arbeitsraum/⚖️ Pitch/Konzept (Inhalt).md"
        sidecar_text = "---\ntype: resource\ndateiart: pdf\noriginal: \"[[Konzept.pdf]]\"\n---\n# Konzept\nSeite 1.\n"
        self.assertEqual(self.schreiben(sidecar, sidecar_text)[0], 0)
        self.assertEqual(self.schreiben(sidecar, sidecar_text.replace("Seite 1.", "Seite 1 und 2."))[0], 0)

    def test_frontmatter(self):
        heute = self.WIKI_TEXT.replace('  - "[[2026-10-20]]"', '  - "[[2026-10-20]]"\n  - "[[2026-10-29]]"')
        self.assertEqual(self.schreiben(self.WIKI_SEITE, heute)[0], 5)
        code, _, fehler = self.schreiben(self.WIKI_SEITE, heute.replace("summary: Nachbarin", "summary: Freundin"))
        self.assertEqual(code, 5)
        self.assertIn("summary", fehler)
        self.assertEqual(self.schreiben(self.WIKI_SEITE, heute.replace("  - Leni\n", "  - Lena B.\n"))[0], 5)
        self.assertEqual(self.schreiben(self.WIKI_SEITE, heute.replace("type: wiki", "type: person"))[0], 5)
        self.assertEqual(self.schreiben(self.WIKI_SEITE, heute.replace("summary: Nachbarin", "summary: Nachbarin\npeople:\n  - \"[[Max]]\""))[0], 5)
        self.schreibe(TECHNIK, "---\nsummary:\ntopics: []\n---\n# Rechner\nMacBook.\n")
        gefuellt = "---\nsummary: Der Rechner\ntopics:\n  - \"[[Technik]]\"\n---\n# Rechner\nMacBook.\n"
        self.assertEqual(self.schreiben(TECHNIK, gefuellt)[0], 5)
        self.assertEqual(self.schreiben(TECHNIK, gefuellt, "--freigabe", "Metadatenpflege bestätigt")[0], 0)
        self.assertEqual(self.schreiben(TECHNIK, gefuellt.replace("Der Rechner", "Mein Rechner"))[0], 5)
        self.schreibe(PROJEKT, "# Projekt A\n")
        self.assertEqual(self.schreiben(PROJEKT, "---\nsummary: Ein Vorhaben\n---\n# Projekt A\n")[0], 5)

    def test_neue_seite_braucht_summary_und_aliases(self):
        text = "---\nsummary: Konzept\naliases: []\n---\n# Konzept\n"
        for falsch in (text.replace("summary: Konzept\n", ""), text.replace("summary: Konzept", "summary:"),
                       text.replace("summary: Konzept", "summary: null # leer"),
                       text.replace("summary: Konzept", 'summary: "  "'),
                       text.replace("summary: Konzept", "summary: |"),
                       text.replace("aliases: []\n", ""), text.replace("aliases: []", "aliases: [Anderer Name]")):
            self.assertEqual(self.schreiben("3 📖 Wiki/Neu.md", falsch)[0], 5)
        self.assertFalse((self.vault / "3 📖 Wiki/Neu.md").exists())

    def test_summary_block_und_leere_aliasliste_sind_gueltig(self):
        text = "---\nsummary: |\n  Eigenständiger Nutzen.\naliases: [] # noch keine\n---\n# Neu\n"
        self.assertEqual(self.schreiben("3 📖 Wiki/Neu.md", text)[0], 0)
        befunde = [b for b in self.befunde() if b["seite"] == "3 📖 Wiki/Neu.md"]
        self.assertFalse(any(b["art"] in {"ohne_summary", "ohne_aliases"} for b in befunde))

    def test_criticmarkup_im_frontmatter_auch_mit_freigabe_verboten(self):
        falsch = self.WIKI_TEXT.replace("summary: Nachbarin", "summary: {~~Nachbarin~>Kollegin~~}")
        for zusatz in ((), ("--freigabe", "bestätigt")):
            self.assertEqual(self.schreiben(self.WIKI_SEITE, falsch, *zusatz)[0], 5)
        self.assertEqual(self.lies(self.WIKI_SEITE), self.WIKI_TEXT)


class InsightStatusTests(VaultTest):
    """Den Status bestätigt oder verworfen setzt oder entfernt nur das Team (sonst Exit 3)."""

    def insight(self, status, feld="status"):
        zeile = f"{feld}: {status}\n" if status else ""
        return f"---\ntype: insight\ninteresse: Themen in Bewegung\n{zeile}---\n# Muster\nAus [[2026-10-20]].\n"

    def test_insight_status_und_seitenstatus_schutz(self):
        neu = "5 📤 KI-Outputs/💡 KI-Insights/Neu.md"
        for feld in ("status", "seitenstatus"):
            for status in ("bestätigt", "verworfen"):
                code, _, fehler = self.schreiben(neu, self.insight(status, feld))
                self.assertEqual(code, 3, (feld, status))
                self.assertIn("nur das Team", fehler)
        self.assertFalse((self.vault / neu).exists())
        self.assertEqual(self.schreiben(neu, self.insight("vermutung", "seitenstatus"))[0], 0)
        self.assertEqual(self.schreiben(neu, self.insight("vermutung", "seitenstatus").replace("Aus", "Laut"))[0], 0)

        for status in ("bestätigt", "verworfen"):
            self.schreibe(INSIGHT, self.insight(status))
            self.assertEqual(self.schreiben(INSIGHT, self.insight(status, "seitenstatus"))[0], 0)
            for anderer in ("vermutung", "", "bestätigt" if status == "verworfen" else "verworfen"):
                self.assertEqual(self.schreiben(INSIGHT, self.insight(anderer))[0], 3, (status, anderer))
            self.assertEqual(self.schreiben(INSIGHT, self.insight(status).replace("Aus", "Laut"))[0], 0)


class EingangTests(VaultTest):
    """Im Eingang nur Notizkarte, angehängte Blockanker und neue Begleitnotizen (sonst Exit 2)."""

    BASIS = "---\ntype: daily\ndate: 2026-10-20\n---\n# 20.10.\n- Heute am Rechner gearbeitet.\n- Gesangskurs wäre schön\n"

    def setUp(self):
        super().setUp()
        self.schreibe(DAILY, self.BASIS)

    def test_notizkarte_und_anker_erlaubt(self):
        neu = ("---\ntype: daily\ndate: 2026-10-20\nsummary: \"Arbeit am Rechner und eine Idee.\"\n"
               "people:\n  - \"[[Max]]\"\nupdated:\n  - \"[[2026-10-29]]\"\n---\n# 20.10.\n"
               "- Heute am Rechner gearbeitet. ^rechner\n- Gesangskurs wäre schön\n")
        code, _, fehler = self.schreiben(DAILY, neu)
        self.assertEqual(code, 0, fehler)
        weiter = neu.replace("schön\n", "schön ^gesang\n").replace("Arbeit am", "Arbeit an dem")
        self.assertEqual(self.schreiben(DAILY, weiter.replace("date: 2026-10-20\n", "date: 2026-10-20\ntype: x\n", 1))[0], 2,
                         "vorhandenes type darf nicht geändert werden")
        self.assertEqual(self.schreiben(DAILY, weiter)[0], 0)

    def test_idee_text_andere_felder_und_entfernte_anker_verweigert(self):
        for neu in (self.BASIS.replace("schön\n", "schön #idee\n"),
                    self.BASIS.replace("gearbeitet.", "gearbeitet!"),
                    self.BASIS.replace("date: 2026-10-20", "date: 2026-10-21"),
                    self.BASIS + "- Neue Zeile\n",
                    self.BASIS.replace("schön\n", "schön {++und günstig++}{>>x<<}\n")):
            vorher = (self.vault / DAILY).read_bytes()
            code, _, fehler = self.schreiben(DAILY, neu)
            self.assertEqual(code, 2, neu)
            self.assertIn("Keine Schreibrechte", fehler)
            self.assertEqual(vorher, (self.vault / DAILY).read_bytes())
        self.schreibe(DAILY, self.BASIS.replace("gearbeitet.", "gearbeitet. ^rechner"))
        self.assertEqual(self.schreiben(DAILY, self.BASIS)[0], 2, "vorhandener Anker darf nicht verschwinden")

    def test_neue_eingangsquelle_erlaubt_und_offen_bestehende_geschuetzt(self):
        ordner = "1 📥 Eingang/2026/10/"
        self.assertEqual(self.schreiben(ordner + "Strategiepapier (Inhalt).md", "# Inhalt\nTranskript\n")[0], 0)
        self.assertEqual(self.schreiben(ordner + "Strategiepapier (Inhalt).md", "# Inhalt\nkorrigiert\n")[0], 0)
        quelle = ordner + "Strategiepapier.md"
        self.assertEqual(self.schreiben(quelle, "---\ntype: note\nauthor: Robin\n---\n# Inhalt\nOriginal.\n")[0], 0)
        self.assertEqual(self.verarbeitet_hash(quelle), "", "neue Eingangsquelle bleibt bis `erledigt` unverarbeitet")
        self.assertEqual(self.schreiben(quelle, "---\ntype: note\nauthor: Robin\n---\n# Inhalt\nÜberschrieben.\n")[0], 2)
        self.assertEqual(self.schreiben("2 🔄 Importe/Strategiepapier.md", "# Inhalt\n")[0], 2)
        self.assertEqual(self.schreiben("1 📥 Eingang/.versteckt/X (Inhalt).md", "# X\n")[0], 2)

    def test_importe_nur_notizkarte_und_anker(self):
        basis = "---\nauthor: Projekt-Ordner (Import)\n---\n## Folie 1\nStatus grün.\n"
        self.schreibe(IMPORT, basis)
        mit_karte = basis.replace("---\n##", "summary: \"Statusbericht.\"\n---\n##").replace("grün.", "grün. ^status")
        code, _, fehler = self.schreiben(IMPORT, mit_karte)
        self.assertEqual(code, 0, fehler)
        for neu in (mit_karte.replace("grün", "rot"), mit_karte.replace("(Import)", "(KI)")):
            code, _, fehler = self.schreiben(IMPORT, neu)
            self.assertEqual(code, 2, neu)
            self.assertIn("in Importen", fehler)
        self.assertEqual(self.schreiben("2 🔄 Importe/Newsletter/Ein Artikel (Inhalt).md", "# X\n")[0], 2,
                         "Begleitnotizen gibt es in Importen nicht")

    def test_dateisync_bleibt_bis_erledigt_offen(self):
        rel = "2 🔄 Importe/Projektteam/Bericht.pdf.md"
        import_hash = "a" * 64
        text = (
            "---\ntype: resource\nimport_art: dateisync\n"
            f'source_hash: "{import_hash}"\n---\n# Original\n'
        )
        self.alle_erledigt()
        self.schreibe(rel, text)
        with_anchor = text.replace("# Original", "# Original ^beleg")
        code, ausgabe, fehler = self.schreiben(rel, with_anchor)
        self.assertEqual(code, 0, fehler)
        self.assertIn("bis `erledigt` unverarbeitet", ausgabe)
        self.assertEqual(self.verarbeitet_hash(rel), "")
        self.assertEqual({e["pfad"]: e["verarbeitet_hash"] for e in self.scan()["importe"]["neu"]}[rel],
                         self.quellen_hash(rel))

        mit_karte = with_anchor.replace("import_art: dateisync\n", 'import_art: dateisync\nsummary: "Import"\n')
        self.assertEqual(self.schreiben(rel, mit_karte)[0], 0)
        self.assertEqual(self.verarbeitet_hash(rel), "")
        self.assertEqual(self.cli("erledigt", rel)[0], 0)
        self.assertEqual(self.verarbeitet_hash(rel), self.quellen_hash(rel))
        self.assertNotIn(rel, self.pfade(self.scan()["importe"]["neu"]))
        self.assertNotIn(rel, self.pfade(self.scan()["importe"]["geaendert"]))

    def test_dateisync_mit_ungueltigem_hash_wird_abgewiesen(self):
        rel = "2 🔄 Importe/Projektteam/Bericht.pdf.md"
        text = "---\nimport_art: dateisync\nsource_hash: falsch\n---\n# Original\n"
        self.schreibe(rel, text)
        code, _, fehler = self.cli("scan")
        self.assertEqual(code, 2)
        self.assertIn("source_hash", fehler)
        self.assertEqual(self.lies(rel), text)

    def test_scan_wertet_frontmatter_und_anker_nicht_als_inhalt(self):
        self.alle_erledigt()
        aktuell = self.lies(DAILY)
        # Frontmatter-Änderung (z. B. durch Obsidian Properties) und angehängte Blockanker ändern verarbeitet_hash nicht
        self.schreibe(DAILY, aktuell.replace("date: 2026-10-20\n", "date: '2026-10-20'\ntopics:\n  - \"[[Max]]\"\n")
                                    .replace("gearbeitet.", "gearbeitet. ^r"))
        self.schreibe(IMPORT, self.lies(IMPORT) + "- Neu\n")
        ergebnis = self.scan()
        self.assertEqual(ergebnis["quellen"]["geaendert"], [])
        self.assertEqual(self.pfade(ergebnis["importe"]["geaendert"]), [IMPORT])


class SeitenverzeichnisTests(VaultTest):
    def test_seitencheck_liest_direkt_ohne_obsidian_cli(self):
        self.schreibe(
            WIKI,
            '---\ntype: person\nseitenstatus: vorschlag\naliases: [Maxi]\nsummary: "Kollege"\n---\n# Max\n',
        )
        vorher = self.stand()
        code, ausgabe, fehler = self.cli("seitencheck")
        self.assertEqual(code, 0, fehler)
        zeilen = json.loads(ausgabe)
        self.assertEqual({z["path"] for z in zeilen}, {TECHNIK, PROJEKT, WIKI})
        max_zeile = next(z for z in zeilen if z["path"] == WIKI)
        self.assertEqual(max_zeile["Seite"], "Max")
        self.assertEqual(max_zeile["Aliase"], ["Maxi"])
        self.assertEqual(max_zeile["Worum es geht"], "Kollege")
        self.assertEqual(max_zeile["Seitenstatus"], "vorschlag")
        kompakt_code, kompakt_ausgabe, _ = self.cli("seitencheck", "--kompakt")
        self.assertEqual(kompakt_code, 0)
        self.assertIn("Maxi", kompakt_ausgabe)
        self.assertEqual(self.stand(), vorher)

    def test_abfrage_ausfall_verhindert_jede_neuanlage_auch_sidecar_und_freigabe(self):
        vorher = self.stand()
        text = "---\nsummary: Neu\naliases: []\n---\n# Neu\n"
        with patch_ueberall("seitenverzeichnis_abfragen", side_effect=verarbeitung.Abbruch("Lesefehler")):
            for name in ("Neu.md", "Datei (Inhalt).md"):
                for zusatz in ((), ("--freigabe", "bestätigt")):
                    self.assertEqual(self.schreiben("3 📖 Wiki/" + name, text, *zusatz)[0], 2)
        self.assertEqual(self.stand(), vorher)

    def test_pruefung_vor_jeder_neuen_seite_nicht_nur_einmal(self):
        text = "---\nsummary: Neu\naliases: []\n---\n# Neu\n"
        with patch_ueberall("seitenverzeichnis_abfragen", wraps=verarbeitung.seitenverzeichnis_abfragen) as geprueft:
            for name in ("Eins.md", "Zwei.md"):
                self.assertEqual(self.schreiben("3 📖 Wiki/" + name, text)[0], 0)
        self.assertEqual(geprueft.call_count, 2)

    def test_bereichssymlink_und_lesefehler_nicht_schweigend_uebergehen(self):
        bereich = self.vault / verarbeitung.WIKI_ORDNER
        ziel = self.vault / "Ausgelagert"
        bereich.rename(ziel)
        bereich.symlink_to(ziel, target_is_directory=True)
        with self.assertRaisesRegex(verarbeitung.Abbruch, "symbolischer Link"):
            verarbeitung.dateien_in_bereichen(self.vault, (verarbeitung.WIKI_ORDNER,))
        bereich.unlink()
        ziel.rename(bereich)

        def verweigert(*args, **kwargs):
            kwargs["onerror"](PermissionError("Ordner nicht lesbar"))
            return iter(())

        with mock.patch("verarbeitung.os.walk", side_effect=verweigert):
            self.assertEqual(self.cli("seitencheck")[0], 2)


class KiTextAendernTests(VaultTest):
    """Im Wiki 100 % Direkt-Modus ohne CriticMarkup; geschützt sind allein Team-Kommentare (`> [!kommentar]`, Exit 5)."""

    SEITE = "3 📖 Wiki/👥 Akteure/Lena.md"
    KOPF = "---\ntype: wiki\naliases: []\nsummary: Nachbarin\nupdated:\n  - \"[[2026-10-20]]\"\n---\n# Lena\n\n"
    EINLEITUNG = KOPF + "Lena arbeitet im Nachbarteam. [[2026-10-20|↗]]\n"
    VOLL = EINLEITUNG + "\n## Verlauf\n\nSie mag Tee. [[2026-10-20|↗]]\n"
    KOMMENTAR = (
        "\n> [!kommentar] [[Robin (Robin Muster)|Robin]] · 14.11.2026 15:20\n"
        "> Stimmt nur für grünen Tee, siehe [[2026-10-20|↗]].\n"
    )

    def setUp(self):
        super().setUp()
        self.schreibe(self.SEITE, self.VOLL)

    def test_wiki_direkt_aenderbar_criticmarkup_im_wiki_immer_abgewiesen(self):
        code, _, fehler = self.schreiben(self.SEITE, self.VOLL.replace("Sie mag Tee.", "Sie mag Kaffee.").replace("## Verlauf", "## Entwicklung"))
        self.assertEqual(code, 0, fehler)
        self.assertIn("Sie mag Kaffee.", self.lies(self.SEITE))
        # CriticMarkup im Wiki wird immer abgewiesen
        for unnoetig_kritik in (
            self.lies(self.SEITE).replace("Sie mag Kaffee.", "Sie mag {~~Kaffee~>Kakao~~}{>>Grund<<}."),
            self.lies(self.SEITE) + "\n{++Neuer Absatz. [[2026-10-20|↗]]++}{>>Grund<<}\n",
        ):
            code_k, _, fehler_k = self.schreiben(self.SEITE, unnoetig_kritik)
            self.assertEqual(code_k, 5)
            self.assertIn("direkt schreiben statt CriticMarkup", fehler_k)
        # Absatz darf direkt gelöscht werden, solange die Seite nicht komplett geleert wird
        ohne_absatz = self.EINLEITUNG + "\n## Entwicklung\n"
        self.assertEqual(self.schreiben(self.SEITE, ohne_absatz)[0], 0)

    def test_neuer_text_braucht_weiter_einen_beleg(self):
        self.assertEqual(self.schreiben(self.SEITE, self.VOLL.replace("Sie mag Tee. [[2026-10-20|↗]]", "Sie mag Kaffee."))[0], 5)

    def test_team_kommentar_callout_bleibt_unantastbar(self):
        mit_kommentar = self.VOLL + self.KOMMENTAR
        self.schreibe(self.SEITE, mit_kommentar)
        # KI-Absatz daneben bleibt direkt änderbar
        erlaubt = mit_kommentar.replace("Sie mag Tee.", "Sie mag Kaffee.")
        self.assertEqual(self.schreiben(self.SEITE, erlaubt)[0], 0)
        # Kommentar selbst darf weder direkt noch per CriticMarkup geändert oder gelöscht werden
        for verboten in (
            erlaubt.replace("grünen Tee", "schwarzen Tee"),
            erlaubt.replace("grünen Tee", "{~~grünen~>schwarzen~~} Tee"),
            erlaubt.replace(self.KOMMENTAR, ""),
            erlaubt + "\n> [!kommentar] KI · 14.11.2026 16:00\n> Eigene Notiz [[2026-10-20|↗]]\n",
        ):
            self.assertEqual(self.schreiben(self.SEITE, verboten)[0], 5)

    def test_externe_webquelle_nur_unter_externe_impulse_und_keine_reine_fachseite(self):
        web_quelle = "2 🔄 Importe/Web/anthropic.com/Working with AI.md"
        self.schreibe(
            web_quelle,
            '---\ntype: resource\nherkunft: extern\nimport_art: web\nsource_url: "https://www.anthropic.com/research/working-with-ai"\n'
            'source_hash: "' + ("a" * 64) + '"\n---\n# Working with AI\n\nStudie.\n',
        )
        # Im Haupttext einer Fachseite verboten (Exit 5), unter ## 🌐 Externe Impulse erlaubt (Exit 0)
        im_haupttext = self.VOLL + "\nAnthropic beobachtet neue Muster. [[Working with AI|↗]]\n"
        code_h, _, fehler_h = self.schreiben(self.SEITE, im_haupttext)
        self.assertEqual(code_h, 5)
        self.assertIn("Externe Impulse", fehler_h)

        im_abschnitt = self.VOLL + "\n## 🌐 Externe Impulse\n\n- Anthropic (2026) beobachtet neue Muster. [[Working with AI|↗]]\n"
        self.assertEqual(self.schreiben(self.SEITE, im_abschnitt)[0], 0)

        # Reine Fachseite ohne internes Original verboten, in 💎 Fundstücke erlaubt
        self.cli("seitencheck")
        fach_neu = "---\ntype: wiki\nsummary: Neu\naliases: []\n---\n# Neu\n\n## 🌐 Externe Impulse\n\nNur extern. [[Working with AI|↗]]\n"
        self.assertEqual(self.schreiben("3 📖 Wiki/💡 Begriffe/Neu.md", fach_neu, "--neu")[0], 5)
        self.cli("seitencheck")
        fund_neu = "---\ntype: wiki\nsummary: Tool\naliases: []\n---\n# Tool\n\nReferenzwerk. [[Working with AI|↗]]\n"
        self.assertEqual(self.schreiben("3 📖 Wiki/💎 Fundstücke/Tool.md", fund_neu, "--neu")[0], 0)


if __name__ == "__main__":
    unittest.main()
