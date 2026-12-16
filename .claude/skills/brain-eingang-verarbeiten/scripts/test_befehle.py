"""Tests der Befehle scan, dateien, schreiben, erledigt und check."""

import io
import json
import os
import unittest
from pathlib import Path
from unittest import mock

import verarbeitung
from testwerkzeug import DAILY, IMPORT, INSIGHT, SPERRE, TECHNIK, VaultTest, WIKI, patch_ueberall


class ScanTests(VaultTest):
    def test_scan_und_erledigt_erfassen_nur_eingang_und_importe(self):
        vorher = self.stand()
        self.assertEqual(self.cli("scan")[0], 0)
        self.assertEqual(self.stand(), vorher)

        self.alle_erledigt()
        self.assertEqual(self.verarbeitet_hash(DAILY), self.quellen_hash(DAILY))
        umbenannt = "1 📥 Eingang/2026/10/2026-10-20 Rechner.md"
        (self.vault / DAILY).rename(self.vault / umbenannt)
        self.assertEqual(self.scan()["quellen"], {"neu": [], "geaendert": []})
        (self.vault / umbenannt).rename(self.vault / DAILY)

        neu = "1 📥 Eingang/2026/10/2026-10-21.md"
        self.schreibe(DAILY, self.lies(DAILY) + "Nachgetragen.\n")
        self.schreibe(neu, "# 21.10.\n")
        self.schreibe(IMPORT, self.lies(IMPORT) + "- Neue Markierung\n")
        self.schreibe(TECHNIK, "# Rechner\nMacBook Pro.\n")
        ergebnis = self.scan()
        self.assertEqual(self.pfade(ergebnis["quellen"]["neu"]), [neu])
        self.assertEqual(self.pfade(ergebnis["quellen"]["geaendert"]), [DAILY])
        self.assertEqual(self.pfade(ergebnis["importe"]["geaendert"]), [IMPORT])

    def test_betroffene_seiten_warnungen_symlinks_und_insights_opt_in(self):
        mehrdeutig = "3 📖 Wiki/💡 Begriffe/Mehrdeutig.md"
        self.schreibe("4 🛠️ Arbeitsraum/A/Doppelt.md", "# A\n")
        self.schreibe("4 🛠️ Arbeitsraum/B/Tiefer/Doppelt.md", "# B\n")
        self.schreibe(mehrdeutig, "# M\n[[Doppelt]] [[Fehlt]]\n")
        os.symlink(self.vault / DAILY, self.vault / "1 📥 Eingang/Verweis.md")
        self.schreibe(INSIGHT, "---\ntype: insight\nstatus: vermutung\n---\n# Muster\n[[2026-10-20]]\n")
        self.alle_erledigt()
        self.assertNotIn("1 📥 Eingang/Verweis.md", verarbeitung.Bestand(self.vault).erfasst)

        self.schreibe(DAILY, self.lies(DAILY) + "Neu.\n")
        ohne_opt_in = json.loads(self.cli("scan", "--json")[1])
        self.assertEqual([e["seite"] for e in ohne_opt_in["betroffene_seiten"]], [WIKI])
        self.assertEqual(len(ohne_opt_in["warnungen"]["mehrdeutig"]), 1)
        self.assertIn({"seite": mehrdeutig, "link": "Fehlt"}, ohne_opt_in["warnungen"]["nicht_aufloesbar"])

        mit_opt_in = self.scan()
        self.assertIn(INSIGHT, [e["seite"] for e in mit_opt_in["betroffene_seiten"]])


class SchreibenUndErledigtTests(VaultTest):
    def setUp(self):
        super().setUp()
        self.alle_erledigt()

    def test_schreiben_modi_konfliktschutz_und_grenzen(self):
        self.schreibe(DAILY, "# 20.10.\nHeute am Rechner gearbeitet.\n")
        neu = "---\nsummary: Arbeit am Rechner\n---\n# 20.10.\nHeute am Rechner gearbeitet.\n"
        self.assertEqual(self.schreiben(DAILY, neu, "--offen")[0], 0)
        self.assertEqual(self.verarbeitet_hash(DAILY), "")
        self.assertEqual(self.cli("erledigt", DAILY)[0], 0)
        self.assertEqual(self.verarbeitet_hash(DAILY), self.quellen_hash(DAILY))
        self.assertEqual(self.cli("schreiben", DAILY, "--ersetze", "Heute", "--durch", "Gestern")[0], 2)
        self.assertEqual(self.cli("erledigt", TECHNIK)[0], 2)

        self.assertEqual(self.cli("schreiben", INSIGHT, "--ersetze", "Projekt A", "--durch", "Projekt B")[0], 0)
        self.assertEqual(self.cli("schreiben", INSIGHT, "--ersetze", "fehlt", "--durch", "x")[0], 2)
        ziel = "4 🛠️ Arbeitsraum/Orte/Stdin/Ort.md"
        text = "---\nseitenstatus: vorschlag\nsummary: Ort\naliases: []\n---\n# Ort\n"
        with mock.patch("verarbeitung.sys.stdin", io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="utf-8")):
            self.assertEqual(self.cli("schreiben", ziel, "--neu", "--stdin")[0], 0)

        self.assertEqual(self.cli("lauf-start")[0], 0)
        self.schreibe(INSIGHT, "# Muster\nDas Team war schneller.\n")
        entwurf = self.vault.parent / "entwurf.md"
        entwurf.write_text("# Muster\nNeu.\n", encoding="utf-8")
        self.assertEqual(self.cli("schreiben", INSIGHT, "--von", str(entwurf))[0], 3)
        self.assertEqual(self.lies(INSIGHT), "# Muster\nDas Team war schneller.\n")
        self.assertEqual(self.cli("lauf-ende")[0], 0)
        self.assertEqual(self.cli("schreiben", ziel, "--von", str(entwurf), "--neu")[0], 3)

    def test_check_aktuell_und_veraltet(self):
        self.assertEqual(self.cli("check", WIKI)[0], 0)
        self.schreibe(DAILY, self.lies(DAILY) + "Nachgetragen.\n")
        code, ausgabe, _ = self.cli("check", WIKI, "--json")
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(ausgabe)["veraltet"])
        self.assertEqual(self.cli("check", INSIGHT)[0], 2)


class DateienVorabUndRuhezeitTests(VaultTest):
    def test_vault_aufloesung_und_hauptarchiv_schutz(self):
        with unittest.mock.patch.dict(os.environ, {"PKM_VAULT": '"/tmp/mein-sync-vault"'}):
            self.assertEqual(verarbeitung.standard_vault(), Path("/tmp/mein-sync-vault"))
        konfig = self.vault / ".vault-path"
        konfig.write_bytes('\ufeff# Kommentar\r\n"/tmp/aus-datei-vault"\r\n'.encode("utf-8"))
        with unittest.mock.patch.dict(os.environ, {"PKM_VAULT": ""}, clear=False):
            with unittest.mock.patch("verarbeitung.Path.resolve", return_value=self.vault / "a/b/c/d/verarbeitung.py"):
                self.assertEqual(verarbeitung.standard_vault(), Path("/tmp/aus-datei-vault"))
        self.assertEqual(verarbeitung.vault_pfad(self.vault, r"3 📖 Wiki\👥 Akteure\Max.md"), WIKI)

        self.schreibe("8 📂 Archiv/Alt/Seite.md", "# alt\n")
        self.schreibe("4 🛠️ Arbeitsraum/_Archiv/2025/P.md", "# alt\n")
        _, ausgabe, _ = self.cli("dateien", ".")
        self.assertNotIn("8 📂 Archiv", ausgabe)
        self.assertIn("4 🛠️ Arbeitsraum/_Archiv/2025/P.md", ausgabe)
        self.assertIn("8 📂 Archiv/Alt/Seite.md", self.cli("dateien", ".", "--freigabe", "bestätigt")[1])

    def test_vorab_ruhezeit_leere_vorlagen_und_nachbarn(self):
        self.alle_erledigt()
        tag = "1 📥 Eingang/2026/11/2026-11-17/"
        morgen_alex = tag + "2026-11-17 Termin Alex.md"
        entwurf = tag + "Entwurf.md"
        leere_vorlage = tag + "2026-11-17 Vorbereitung.md"
        self.schreibe(morgen_alex, "---\ntype: meeting\nauthor: Alex\n---\n# Termin\n- Punkt C\n")
        self.assertEqual(self.cli("erledigt", morgen_alex)[0], 0)
        self.schreibe(entwurf, "---\nverarbeiten: nein\n---\nNoch unfertig.\n")
        self.schreibe(leere_vorlage, (
            "---\ntype: meeting\nauthor: Robin\nsummary:\n---\n"
            "# 💬 2026-11-17 Vorbereitung\n## 📋 Vorbereitung\n\n## 📝 Notizen\n* \n## ✅ Entscheidungen\n"
        ))
        vorher = self.stand()
        with mock.patch("verarbeitung.importquellen_lesen", return_value=[]):
            daten = json.loads(self.cli("vorab", "--json")[1])
            self.assertEqual(daten["aktion"], "KEIN_LAUF_NOETIG")
            self.assertEqual(daten["anzahlen"]["unfertig_leer"], 1)
        self.assertEqual(self.stand(), vorher, "vorab muss rein lesend bleiben")
        self.assertEqual(self.cli("erledigt", leere_vorlage)[0], 2)

        with mock.patch("verarbeitung.importquellen_lesen", return_value=[{"name": "Team", "quelle": "/tmp/q"}]):
            with mock.patch("import_sync.has_pending_import_changes", return_value=False):
                self.assertEqual(json.loads(self.cli("vorab", "--json")[1])["aktion"], "KEIN_LAUF_NOETIG")
            with mock.patch("import_sync.has_pending_import_changes", return_value=True):
                self.assertEqual(json.loads(self.cli("vorab", "--json")[1])["aktion"], "IMPORT_PRUEFEN")

        # 15-Minuten-Ruhezeit: frische Datei blockiert `vorab`, reife Datei wird samt Nachbarn in `scan` gemeldet
        reif = tag + "2026-11-17 Termin Robin.md"
        frisch = tag + "2026-11-17 Live.md"
        self.schreibe(reif, "# Termin\n- Punkt S\n", alter_sekunden=1200)
        self.schreibe(frisch, "# Live\nGerade im Tippen.\n", alter_sekunden=60)
        with mock.patch("verarbeitung.importquellen_lesen", return_value=[]):
            wartend = json.loads(self.cli("vorab", "--json")[1])
            self.assertEqual((wartend["aktion"], wartend["wartet_auf_ruhe"]), ("KEIN_LAUF_NOETIG", True))

        gemischt = self.scan()
        self.assertEqual(self.pfade(gemischt["quellen"]["neu"]), [reif])
        self.assertEqual(gemischt["in_bearbeitung"], [frisch])
        self.assertEqual(gemischt["nachbarn_im_ordner"], [morgen_alex])
        self.assertEqual(sorted(self.pfade(self.scan("--ruhezeit", "0")["quellen"]["neu"])), sorted([reif, frisch]))

        self.schreibe(SPERRE, json.dumps({"lauf": "abc", "start": verarbeitung.jetzt()}))
        with mock.patch("verarbeitung.importquellen_lesen", return_value=[]):
            code, sperr_json, _ = self.cli("vorab", "--json")
            self.assertEqual((code, json.loads(sperr_json)["aktion"]), (4, "AKTIVER_LAUF"))

    def test_verschobene_quelle_zieht_wiki_direkt_arbeitsraum_als_criticmarkup_und_begleitnotiz_nach(self):
        pdf_alt = "1 📥 Eingang/2026/10/Folie.pdf"
        pdf_neu = "1 📥 Eingang/2026/10/Archiviert/Folie Final.pdf"
        sidecar_alt = "1 📥 Eingang/2026/10/Folie (Inhalt).md"
        sidecar_neu = "1 📥 Eingang/2026/10/Archiviert/Folie Final (Inhalt).md"
        pdf_bytes = b"%PDF-1.4 Beispiel"
        pdf_sha = verarbeitung.hashlib.sha256(pdf_bytes).hexdigest()
        (self.vault / pdf_alt).parent.mkdir(parents=True, exist_ok=True)
        (self.vault / pdf_alt).write_bytes(pdf_bytes)
        self.schreibe(sidecar_alt, f'---\ntype: resource\noriginal: "[[Folie.pdf]]"\nsource_hash: "{pdf_sha}"\n---\n# Folie\n')
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: Max\naliases: []\n---\n# Max\nArbeitet am [[Rechner]] [[2026-10-20#Abend|20.10.]] [[Folie (Inhalt)|↗]].\n")
        self.schreibe(TECHNIK, "---\ntype: vorhaben\nsummary: Rechner\naliases: []\n---\n# Rechner\nSiehe [[2026-10-20|Notiz]] im Raum.\n")
        self.alle_erledigt()

        umbenannt = "1 📥 Eingang/2026/10/2026-10-20 Team-Checkin.md"
        (self.vault / DAILY).rename(self.vault / umbenannt)
        (self.vault / pdf_neu).parent.mkdir(parents=True, exist_ok=True)
        (self.vault / pdf_alt).rename(self.vault / pdf_neu)
        os.utime(self.vault / umbenannt, (1000, 1000))
        os.utime(self.vault / pdf_neu, (1000, 1000))

        with mock.patch("verarbeitung.importquellen_lesen", return_value=[]):
            vorab = json.loads(self.cli("vorab", "--json")[1])
        self.assertEqual(vorab["aktion"], "LAUF_STARTEN")
        self.assertEqual(vorab["anzahlen"]["quellen_verschoben"], 2)

        code, nachzug_json, fehler = self.cli("quellen-nachziehen", "--apply", "--json")
        self.assertEqual(code, 0, fehler)
        erg = json.loads(nachzug_json)
        self.assertEqual(len(erg["geschrieben"]), 3)
        self.assertFalse((self.vault / sidecar_alt).exists())
        self.assertTrue((self.vault / sidecar_neu).is_file())
        self.assertIn('original: "[[Folie Final.pdf]]"', self.lies(sidecar_neu))
        self.assertIn("[[2026-10-20 Team-Checkin#Abend|20.10.]]", self.lies(WIKI))
        self.assertIn("[[Folie Final (Inhalt)|↗]]", self.lies(WIKI))
        self.assertNotIn("{++", self.lies(WIKI))
        arbeitsraum_neu = self.lies(TECHNIK)
        self.assertIn("{~~[[2026-10-20|Notiz]]~>[[2026-10-20 Team-Checkin|Notiz]]~~}", arbeitsraum_neu)
        relevante = [
            b for b in self.pruefen()[1]["befunde"]
            if b["art"] in {"quelle_verschoben", "quelle_entfernt", "link_unaufgeloest", "original_unbekannt", "original_andere_datei"}
        ]
        self.assertEqual(relevante, [])

        with mock.patch("verarbeitung.importquellen_lesen", return_value=[]):
            self.assertEqual(json.loads(self.cli("vorab", "--json")[1])["aktion"], "KEIN_LAUF_NOETIG")

    def test_verschobene_quelle_im_wiki_vorschlagsmodus_als_criticmarkup(self):
        self.schreibe("9 ⚙️ System/Verarbeitung/brain.json", json.dumps({"modus": "solo", "wiki_modus": "vorschlag"}))
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: Max\naliases: []\n---\n# Max\nArbeitet am [[Rechner]] [[2026-10-20|↗]].\n")
        self.alle_erledigt()
        umbenannt = "1 📥 Eingang/2026/10/2026-10-20 Team-Checkin.md"
        (self.vault / DAILY).rename(self.vault / umbenannt)
        os.utime(self.vault / umbenannt, (1000, 1000))
        code, nachzug_json, fehler = self.cli("quellen-nachziehen", "--apply", "--json")
        self.assertEqual(code, 0, fehler)
        self.assertIn("{~~[[2026-10-20|↗]]~>[[2026-10-20 Team-Checkin|↗]]~~}", self.lies(WIKI))
        self.assertIn({"seite": WIKI, "modus": "vorschlag"}, json.loads(nachzug_json)["geschrieben"])

    def test_entfernte_verlinkte_quelle_weckt_vorab_und_bleibt_ohne_datenverlust_im_fehlerbefund(self):
        self.schreibe(WIKI, "---\ntype: wiki\nsummary: Max\naliases: []\n---\n# Max\nStand laut [[2026-10-20|↗]].\n")
        self.alle_erledigt()
        wiki_vorher = self.lies(WIKI)
        (self.vault / DAILY).unlink()

        with mock.patch("verarbeitung.importquellen_lesen", return_value=[]):
            vorab = json.loads(self.cli("vorab", "--json")[1])
        self.assertEqual(vorab["aktion"], "LAUF_STARTEN")
        self.assertEqual(vorab["anzahlen"]["quellen_entfernt"], 1)

        code_p, pruef = self.pruefen()
        self.assertEqual(code_p, 1)
        self.assertTrue(any(b["art"] == "quelle_entfernt" and b["stufe"] == "fehler" and b["seite"] == WIKI
                            for b in pruef["befunde"]))
        # Auch nach lauf-start + lauf-ende bleibt die ungelöste Entfernung gemeldet und der Wiki-Text unangetastet
        self.assertEqual(self.cli("lauf-start")[0], 0)
        self.assertEqual(self.cli("lauf-ende")[0], 0)
        self.assertEqual(self.lies(WIKI), wiki_vorher)
        self.assertEqual(len(self.befunde("quelle_entfernt")), 1)


if __name__ == "__main__":
    unittest.main()

