"""Tests für Git-freie Läufe, Hinweis-Sperre (`aktiver_lauf.json`), lokale Vorher-Kopien und Konfliktkopien."""

import json
import os
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import verarbeitung
from testwerkzeug import DAILY, LETZTER_LAUF, SPERRE, TECHNIK, VaultTest, WIKI


class LaufTests(VaultTest):
    def test_lauf_komplett_ohne_git_mit_lokaler_vorher_kopie(self):
        self.alle_erledigt()
        with mock.patch.dict(os.environ, {"MOMENTUM_BRAIN_AUTOR": "Alex"}):
            code, ausgabe, _ = self.cli("lauf-start")
        self.assertEqual(code, 0, ausgabe)
        self.assertTrue((self.vault / SPERRE).is_file())
        self.assertFalse((self.vault / "9 ⚙️ System/Verarbeitung/verarbeitung.lock").exists())

        sperre = json.loads((self.vault / SPERRE).read_text(encoding="utf-8"))
        lauf_id = sperre["lauf"]
        self.assertEqual(sperre["autor"], "Alex")
        self.assertTrue(sperre["rechner"])
        self.assertIn("datei_stand", sperre)
        self.assertEqual(self.cli("lauf-start")[0], 4)

        neu = "3 📖 Wiki/Orte/Ort.md"
        inhalt = "---\ntype: wiki\nsummary: Ort\naliases: []\n---\n# Ort\n\nEin Ort.[[2026-10-20|¹]]\n"
        sidecar = "1 📥 Eingang/2026/10/Deck (Inhalt).md"
        self.assertEqual(self.schreiben(neu, inhalt)[0], 0)
        self.assertEqual(self.schreiben(sidecar, "---\ntype: resource\n---\n# Deck\nFolie 1\n", "--offen")[0], 0)
        ablage = verarbeitung.lauf_ablage(lauf_id)
        self.assertTrue(ablage.is_dir())

        code, ausgabe, fehler = self.cli("lauf-ende", "--lauf", lauf_id)
        self.assertEqual(code, 0, ausgabe + fehler)
        self.assertFalse((self.vault / SPERRE).exists())
        self.assertFalse(ablage.exists())

        letzter = verarbeitung.letzter_lauf_info(self.vault)
        self.assertEqual(letzter["lauf"], lauf_id)
        self.assertEqual(letzter["autor"], "Alex")
        self.assertEqual(letzter["neue_pfade"], [neu, sidecar])
        self.assertIn(neu, letzter["neue_zeilen"])
        self.assertNotIn(sidecar, letzter["neue_zeilen"])
        self.assertNotIn("neue_zeilen", self.scan()["stand"]["letzter_lauf"])
        self.assertTrue((self.vault / LETZTER_LAUF).is_file())

    def test_lauf_ende_erkennt_fremde_lauf_id_aus_cloud_sync(self):
        self.assertEqual(self.cli("lauf-start")[0], 0)
        eigene_id = json.loads((self.vault / SPERRE).read_text(encoding="utf-8"))["lauf"]
        self.schreibe(SPERRE, json.dumps({
            "lauf": "fremdlauf999",
            "start": verarbeitung.jetzt(),
            "autor": "Kim",
            "rechner": "macbook-kim",
        }))
        code, _, fehler = self.cli("lauf-ende", "--lauf", eigene_id)
        self.assertEqual(code, 4)
        self.assertIn("fremdlauf999", fehler)
        self.assertTrue((self.vault / SPERRE).is_file())
        # Aufräumen für sauberes Testende
        verarbeitung.shutil.rmtree(verarbeitung.lauf_ablage(eigene_id), ignore_errors=True)

    def test_lauf_ende_prueft_teamwissen_gegen_vorher_kopie(self):
        self.assertEqual(self.cli("lauf-start")[0], 0)
        lauf_id = json.loads((self.vault / SPERRE).read_text(encoding="utf-8"))["lauf"]
        try:
            vorschlag = self.lies(TECHNIK).replace("MacBook.", "{~~MacBook.~>MacBook Pro.~~}{>>Grund<<}")
            self.assertEqual(self.schreiben(TECHNIK, vorschlag)[0], 0)
            # Manipulation direkt auf der Platte nach dem Schreiben wird bei lauf-ende gegen die Vorher-Kopie erkannt
            self.schreibe(TECHNIK, "# Rechner\nDirekt ohne Vorschlag überschrieben.\n")
            code, _, fehler = self.cli("lauf-ende")
            self.assertEqual(code, 2)
            self.assertIn("Lauf-Prüfung fehlgeschlagen", fehler)
            self.assertTrue((self.vault / SPERRE).is_file())
            # Mit ausdrücklicher --freigabe geschriebener Stand besteht lauf-ende, nachträgliche Platten-Manipulation nicht
            self.schreibe(TECHNIK, vorschlag)
            self.assertEqual(self.schreiben(TECHNIK, "# Rechner\nFreigegeben.\n", "--freigabe", "Nutzer bestätigt")[0], 0)
            self.schreibe(TECHNIK, "# Rechner\nDanach heimlich verändert.\n")
            self.assertEqual(self.cli("lauf-ende")[0], 2)
            self.schreibe(TECHNIK, "# Rechner\nFreigegeben.\n")
            self.assertEqual(self.cli("lauf-ende", "--lauf", lauf_id)[0], 0)
        finally:
            verarbeitung.shutil.rmtree(verarbeitung.lauf_ablage(lauf_id), ignore_errors=True)

    def test_sperre_jung_blockiert_alt_wird_uebernommen(self):
        self.assertEqual(self.cli("lauf-ende")[0], 2)
        self.schreibe(SPERRE, json.dumps({"lauf": "abc", "start": verarbeitung.jetzt()}))
        self.assertEqual(self.cli("lauf-start")[0], 4)
        self.assertEqual(self.cli("lauf-start", "--force")[0], 0)
        self.assertEqual(self.cli("lauf-ende")[0], 0)

        self.schreibe(SPERRE, json.dumps({"lauf": "alt123", "start": "2020-01-01T08:00:00+01:00"}))
        code, ausgabe, _ = self.cli("lauf-start")
        self.assertEqual(code, 0)
        self.assertIn("übernommen", ausgabe)
        self.assertEqual(self.cli("lauf-ende")[0], 0)
        self.assertFalse((self.vault / SPERRE).exists())

    def test_sperrstand_und_zurueckgestellte_notizen(self):
        self.alle_erledigt()
        self.schreibe(DAILY, "# 20.10.\nNeu.\n")
        self.assertEqual(self.cli("lauf-start")[0], 0)
        karte = "---\nsummary: Kurz.\n---\n# 20.10.\nNeu.\n"
        self.assertEqual(self.schreiben(DAILY, karte, "--offen")[0], 0)
        self.assertEqual(self.cli("erledigt", DAILY)[0], 0)
        self.assertEqual(self.verarbeitet_hash(DAILY), self.quellen_hash(DAILY))

        # Fremde Änderung während des Laufs löst Konflikt (Exit 3) aus
        self.schreibe(DAILY, "# 20.10.\nVon Hand geändert.\n")
        code, _, fehler = self.cli("erledigt", DAILY)
        self.assertEqual(code, 3)
        self.assertIn("Konflikt", fehler)

        sync_datei = "2 🔄 Importe/Newsletter/Sync.md"
        self.schreibe(sync_datei, "---\nauthor: Import\n---\n# Sync\nText.\n")
        self.scan()
        self.schreibe(sync_datei, "---\nauthor: Import\n---\n# Sync\nZwischenzeitlich geändert.\n")
        self.assertEqual(self.cli("erledigt", sync_datei)[0], 3)
        self.assertEqual(self.cli("lauf-ende")[0], 0)

        self.alle_erledigt()
        entwurf = "1 📥 Eingang/2026/10/2026-10-21 Entwurf.md"
        fertig = "1 📥 Eingang/2026/10/2026-10-22 Fertig.md"
        self.schreibe(entwurf, "---\nverarbeiten: nein\n---\n# Noch nicht\n")
        self.schreibe(fertig, "# Fertig\n")
        ergebnis = json.loads(self.cli("scan", "--json")[1])
        self.assertEqual([e["pfad"] for e in ergebnis["quellen"]["neu"]], [fertig])
        self.assertEqual(ergebnis["zurueckgestellt"], [entwurf])

    def test_sync_konfliktkopien_werden_in_scan_und_pruefen_gemeldet(self):
        kopie_md = "3 📖 Wiki/👥 Akteure/Max-MACBOOK-ALEX.md"
        base_orig = "9 ⚙️ System/Verarbeitung/Ansicht.base"
        base_kopie = "9 ⚙️ System/Verarbeitung/Ansicht (1).base"
        harmlos = "1 📥 Eingang/2026/10/2026-10-20 (2).md"
        sp_basis = "2 🔄 Importe/WebImport/Projekt-News--.md"
        sp_ausgabe = "2 🔄 Importe/WebImport/Projekt-News---2026---KW10-11.md"
        self.schreibe(kopie_md, "# Max Konflikt\n")
        self.schreibe(base_orig, "views: []\n")
        self.schreibe(base_kopie, "views: []\n")
        self.schreibe(harmlos, "# Reguläre zweite Notiz\n")
        self.schreibe(sp_basis, "# Übersicht\n")
        self.schreibe(sp_ausgabe, "# Ausgabe KW10-11\n")

        scan_json = self.scan()
        paare = {(k["kopie"], k["original"]) for k in scan_json["konfliktkopien"]}
        self.assertEqual(paare, {(kopie_md, WIKI), (base_kopie, base_orig)})
        self.assertIn("Konfliktkopien (Sync): 2", self.cli("scan")[1])

        befunde = {(b["seite"], b["art"]) for b in self.befunde("konfliktkopie")}
        self.assertEqual(befunde, {(kopie_md, "konfliktkopie"), (base_kopie, "konfliktkopie")})

    def test_zip_backup_vor_lauf_inhalt_ausschluesse_und_rotation_auf_15(self):
        self.schreibe(".obsidian-robin/workspace.json", '{"tabs": []}\n')
        self.schreibe("1 📥 Eingang/.env.secret", "TOKEN=geheim\n")
        self.schreibe("1 📥 Eingang/Thumbs.db", "windows-cache")

        backup_dir = verarbeitung.backup_ordner()
        backup_dir.mkdir(parents=True, exist_ok=True)
        alte_zips = []
        for idx in range(16):
            alt = backup_dir / f"pkm-2020-01-{idx + 1:02d}T00-00-00Z-alt{idx:02d}.zip"
            alt.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
            alte_zips.append(alt)

        self.schreibe(DAILY, "# Stand aktuell\n")
        code, ausgabe, fehler = self.cli("lauf-start")
        self.assertEqual(code, 0, ausgabe + fehler)
        self.assertIn("Backup (ZIP):", ausgabe)
        sperre = json.loads((self.vault / SPERRE).read_text(encoding="utf-8"))
        neues_zip = Path(sperre["backup_zip"])
        self.assertEqual(self.cli("lauf-ende", "--lauf", sperre["lauf"])[0], 0)

        vorhanden = sorted(backup_dir.glob("pkm-*.zip"))
        self.assertEqual(len(vorhanden), 15)
        self.assertEqual(vorhanden[-1], neues_zip)
        for geloescht in alte_zips[:2]:
            self.assertFalse(geloescht.exists())

        with zipfile.ZipFile(neues_zip, "r") as archiv:
            namen = set(archiv.namelist())
            self.assertIn(DAILY, namen)
            self.assertFalse(any(n.startswith(".obsidian") for n in namen))
            self.assertNotIn(SPERRE, namen)
            self.assertNotIn("1 📥 Eingang/.env.secret", namen)
            self.assertNotIn("1 📥 Eingang/Thumbs.db", namen)

    def test_parallele_schreibprozesse_verlieren_keine_eintraege_in_aktiver_lauf_json(self):
        import subprocess
        import sys

        self.alle_erledigt()
        pfade = []
        for idx in range(4):
            rel = f"1 📥 Eingang/2026/11/2026-11-17/Notiz {idx}.md"
            self.schreibe(rel, f"---\ntype: note\nauthor: Robin\nsummary:\n---\n# Notiz {idx}\nInhalt {idx}.\n")
            pfade.append(rel)

        self.assertEqual(self.cli("lauf-start")[0], 0)
        sperre_vorher = json.loads((self.vault / SPERRE).read_text(encoding="utf-8"))
        skript = Path(verarbeitung.__file__).resolve()
        prozesse = [
            subprocess.Popen(
                [sys.executable, str(skript), "--vault", str(self.vault),
                 "schreiben", rel, "--ersetze=summary:", f"--durch=summary: Karte {idx}", "--offen"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            for idx, rel in enumerate(pfade)
        ]
        for p in prozesse:
            out, err = p.communicate(timeout=15)
            self.assertEqual(p.returncode, 0, out + err)

        sperre_nachher = json.loads((self.vault / SPERRE).read_text(encoding="utf-8"))
        self.assertEqual(sorted(sperre_nachher["geschrieben"]), sorted(pfade))
        ergebnis = self.scan()
        self.assertEqual(sorted(self.pfade(ergebnis["quellen"]["neu"])), sorted(pfade))
        self.assertEqual(self.cli("lauf-ende", "--lauf", sperre_vorher["lauf"])[0], 0)

    def test_fremde_laufsperre_blockiert_schreiben_erledigt_und_schuetzt_sperre(self):
        import import_sync

        self.alle_erledigt()
        fremd_json = json.dumps({
            "lauf": "fremd999",
            "start": verarbeitung.jetzt(),
            "autor": "Kim",
            "rechner": "fremder-macbook-host",
            "geschrieben": [],
            "neu_angelegt": [],
            "datei_stand": {},
        }, ensure_ascii=False, indent=2) + "\n"
        self.schreibe(SPERRE, fremd_json)

        neu_rel = "1 📥 Eingang/2026/11/2026-11-25/Neu.md"
        code_neu, _, err_neu = self.schreiben(neu_rel, "# Neu\nInhalt.\n", "--neu", "--offen")
        self.assertEqual(code_neu, 4)
        self.assertIn("fremder-macbook-host", err_neu)
        self.assertFalse((self.vault / neu_rel).exists())

        code_upd, _, _ = self.schreiben(DAILY, "---\nsummary: Neu\n---\n" + self.lies(DAILY), "--offen")
        self.assertEqual(code_upd, 4)
        self.assertEqual(self.cli("erledigt", DAILY)[0], 4)

        # Rein lesender Scan verändert die fremde Sperrdatei nicht
        self.schreibe("1 📥 Eingang/2026/11/2026-11-25/Lokal.md", "# Lokal\nText.\n")
        self.scan()
        self.assertEqual((self.vault / SPERRE).read_text(encoding="utf-8"), fremd_json)

        # Auch import_sync --apply blockiert vor dem Schreiben bei fremder Sperre
        quelle = self.vault.parent / "sync_quelle"
        quelle.mkdir()
        (quelle / "Test.md").write_text("# Quelle\nInhalt.\n", encoding="utf-8")
        with self.assertRaisesRegex(import_sync.ImportErrorMessage, "fremder-macbook-host"):
            import_sync.run(quelle, self.vault, "Team", apply=True, excludes=set(), only=set(), min_age_seconds=0)
        self.assertEqual((self.vault / SPERRE).read_text(encoding="utf-8"), fremd_json)

        # Abgelaufene fremde Sperre (>= 6 Std.) blockiert Einzel-Erfassung nicht und bleibt unangetastet
        alt_json = fremd_json.replace(json.loads(fremd_json)["start"], "2020-01-01T08:00:00+01:00")
        self.schreibe(SPERRE, alt_json)
        self.assertEqual(self.schreiben(neu_rel, "# Neu\nInhalt.\n", "--neu", "--offen")[0], 0)
        self.assertEqual((self.vault / SPERRE).read_text(encoding="utf-8"), alt_json)


if __name__ == "__main__":
    unittest.main()
