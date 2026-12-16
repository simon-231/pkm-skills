"""Testhilfen für das Brain-Werkzeug: gemeinsame Vault-Fixtures und Patches über mehrere Module.

`verarbeitung.py` stellt alle Namen der Module `brain_*.py` bereit, aber jedes Modul ruft seine eigene
Bindung auf. Ein Patch nur an `verarbeitung` wirkt deshalb nicht auf Aufrufe aus anderen Modulen;
dafür gibt es `patch_ueberall`.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import verarbeitung

MODULE = (
    "verarbeitung", "brain_grundlagen", "brain_konfig", "brain_seiten", "brain_schreibregeln",
    "brain_lauf", "brain_auswertung", "brain_quellen_bewegung", "brain_pruefen",
)


@contextlib.contextmanager
def patch_ueberall(name, **kwargs):
    """Ersetzt `name` in allen Modulen durch dasselbe Mock-Objekt (`side_effect`, `return_value`, `wraps`)."""
    ersatz = mock.MagicMock(**kwargs)
    with contextlib.ExitStack() as stapel:
        for modul in MODULE:
            geladen = sys.modules.get(modul)
            if geladen is not None and hasattr(geladen, name):
                stapel.enter_context(mock.patch.object(geladen, name, new=ersatz))
        yield ersatz


DAILY = "1 📥 Eingang/2026/10/2026-10-20.md"
TECHNIK = "4 🛠️ Arbeitsraum/🛠️ Technik/Rechner.md"
PROJEKT = "4 🛠️ Arbeitsraum/Projekt A.md"
WIKI = "3 📖 Wiki/👥 Akteure/Max.md"
IDEE = "3 📖 Wiki/🌱 Ideen/Gesangskurs.md"
GETEILT = "6 🤝 Geteilte Ergebnisse/Extern/Handout.md"
IMPORT = "2 🔄 Importe/Newsletter/Ein Artikel.md"
INSIGHT = "5 📤 KI-Outputs/💡 KI-Insights/Muster.md"
DOSSIER = "5 📤 KI-Outputs/📄 Dossiers/Ergebnis.md"
CHANGELOGS = "5 📤 KI-Outputs/📰 Berichte/"
ZETTEL = "7 🗃️ Zettelkasten/Zettel.md"
ERKENNTNISINTERESSEN = "9 ⚙️ System/Erkenntnisinteressen.md"
SPERRE = "9 ⚙️ System/Verarbeitung/aktiver_lauf.json"
LETZTER_LAUF = "9 ⚙️ System/Verarbeitung/letzter_lauf.json"


class LeererVaultTest(unittest.TestCase):
    """Leerer temporärer Vault mit `schreibe`, `lies` und `cli`."""

    VAULT_NAME = "Vault"

    def setUp(self):
        verzeichnis = tempfile.TemporaryDirectory()
        self.addCleanup(verzeichnis.cleanup)
        self.vault = Path(verzeichnis.name).resolve() / self.VAULT_NAME
        self.vault.mkdir()

    def schreibe(self, rel, text, alter_sekunden=1200):
        pfad = self.vault / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(text, encoding="utf-8")
        if alter_sekunden:
            stempel = time.time() - alter_sekunden
            os.utime(pfad, (stempel, stempel))
        return pfad

    def lies(self, rel):
        return (self.vault / rel).read_text(encoding="utf-8")

    def cli(self, *argumente):
        ausgabe, fehler = io.StringIO(), io.StringIO()
        with redirect_stdout(ausgabe), redirect_stderr(fehler):
            code = verarbeitung.main(["--vault", str(self.vault), *argumente])
        return code, ausgabe.getvalue(), fehler.getvalue()


class VaultTest(LeererVaultTest):
    """Vault mit Beispielseiten in allen Bereichen und isolierter Testumgebung (ohne offenes Obsidian)."""

    def setUp(self):
        super().setUp()
        umgebung = mock.patch.dict(os.environ, {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CEILING_DIRECTORIES": str(self.vault.parent),
            "MOMENTUM_BRAIN_BACKUP_DIR": str(self.vault.parent / "backups"),
        })
        umgebung.start()
        self.addCleanup(umgebung.stop)
        self.schreibe(DAILY, "# 20.10.\nHeute am Rechner gearbeitet.\n")
        self.schreibe(TECHNIK, "# Rechner\nMacBook.\n")
        self.schreibe(PROJEKT, "# Projekt A\n")
        self.schreibe(IMPORT, "# Ein Artikel\n- Markierung\n")
        self.schreibe(WIKI, "---\ntype: person\n---\n# Max\nArbeitet am [[Rechner|Gerät]] (siehe [[2026-10-20#Abend]]).\n")
        self.schreibe(INSIGHT, "# Muster\nAus [[Ein Artikel#^abc]] und [[Projekt A]].\n")
        self.schreibe(ZETTEL, "# Zettel von Alex\n")
        self.schreibe("8 📂 Archiv/Alt.md", "# Alt\n")
        self.schreibe(DOSSIER, "# Ergebnis\n")
        self.schreibe(".obsidian/versteckt.md", "# versteckt\n")
        self.schreibe("4 🛠️ Arbeitsraum/Bild.png", "kein Markdown")

    def schreiben(self, rel, text, *zusatz):
        """Schreibt über das Werkzeug: bei neuer Datei mit --neu, sonst direkt."""
        entwurf = self.vault.parent / "entwurf.md"
        entwurf.write_text(text, encoding="utf-8")
        art = [] if (self.vault / rel).exists() else ["--neu"]
        return self.cli("schreiben", rel, "--von", str(entwurf), *art, *zusatz)

    def alle_erledigt(self, ausser=()):
        """Markiert alle erfassten Quellen im Vault als verarbeitet (außer den angegebenen Präfixen)."""
        pfade = [
            rel for rel in verarbeitung.Bestand(self.vault).erfasst
            if not any(rel.startswith(p) for p in ausser)
        ]
        if pfade:
            self.assertEqual(self.cli("erledigt", *pfade)[0], 0)

    def scan(self, *zusatz):
        code, ausgabe, _ = self.cli("scan", "--inklusive-insights", "--json", *zusatz)
        self.assertEqual(code, 0)
        return json.loads(ausgabe)

    def pruefen(self):
        code, ausgabe, _ = self.cli("pruefen", "--inklusive-insights", "--json")
        return code, json.loads(ausgabe)

    def befunde(self, art=None):
        befunde = self.pruefen()[1]["befunde"]
        return [b for b in befunde if art is None or b["art"] == art]

    def verarbeitet_hash(self, rel):
        return verarbeitung.verarbeitet_hash_lesen(self.lies(rel))

    def quellen_hash(self, rel):
        return verarbeitung.quellen_hash(self.lies(rel))

    def hash(self, rel):
        return verarbeitung.pruefsumme((self.vault / rel).read_bytes())

    def stand(self):
        return {p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}

    @staticmethod
    def pfade(liste):
        return [eintrag["pfad"] for eintrag in liste]
