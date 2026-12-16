"""Größengrenzen gegen Wildwuchs: Funktionen und Module dürfen nicht unbemerkt wachsen.

Neue Logik gehört in ein passendes Modul oder in kleine Funktionen, nicht an eine große angehängt
(Regeln: WARTUNG.md). Die Ausnahmen unten dürfen nur schrumpfen: Wird eine Funktion kürzer als ihre
Grenze, muss der Eintrag gesenkt oder gestrichen werden.
"""

import ast
import re
import unittest
from datetime import date
from pathlib import Path

HIER = Path(__file__).resolve().parent
SKILLS_WURZEL = HIER.parents[1]
SKRIPT_ORDNER = (
    HIER,
    SKILLS_WURZEL / "brain-webimport-import" / "scripts",
    SKILLS_WURZEL / "brain-fundstueck" / "scripts",
)
UEBERGANG = re.compile(r"#\s*ÜBERGANG bis (\d{4}-\d{2}-\d{2})")

MAX_FUNKTION = 80
# Bekannte Ausnahmen mit ihrer heutigen Länge; Ziel ist, sie aufzuteilen und die Einträge zu streichen.
AUSNAHMEN = {}
MAX_MODUL = 800


def funktionslaengen(pfad):
    baum = ast.parse(pfad.read_text(encoding="utf-8"))
    return {n.name: n.end_lineno - n.lineno + 1 for n in ast.walk(baum) if isinstance(n, ast.FunctionDef)}


def werkzeuge():
    return [
        pfad
        for ordner in SKRIPT_ORDNER
        for pfad in sorted(ordner.glob("*.py"))
        if not pfad.name.startswith("test_")
    ]


def testdateien():
    return [
        pfad
        for ordner in SKRIPT_ORDNER
        for pfad in sorted(ordner.glob("test_*.py"))
    ]


class StrukturTests(unittest.TestCase):
    def test_funktionen_bleiben_unter_der_grenze(self):
        for pfad in werkzeuge():
            erlaubt = AUSNAHMEN.get(pfad.name, {})
            for name, laenge in funktionslaengen(pfad).items():
                grenze = erlaubt.get(name, MAX_FUNKTION)
                with self.subTest(modul=pfad.name, funktion=name):
                    self.assertLessEqual(
                        laenge, grenze,
                        f"{name} hat {laenge} Zeilen (Grenze {grenze}); aufteilen statt die Grenze anzuheben")

    def test_ausnahmen_sind_noch_noetig(self):
        alle_werkzeuge = {p.name: p for p in werkzeuge()}
        for modul, ausnahmen in AUSNAHMEN.items():
            laengen = funktionslaengen(alle_werkzeuge[modul])
            for name, grenze in ausnahmen.items():
                with self.subTest(modul=modul, funktion=name):
                    self.assertIn(name, laengen, "Funktion gibt es nicht mehr: Eintrag streichen")
                    self.assertGreater(laengen[name], MAX_FUNKTION, "Funktion ist kurz genug: Eintrag streichen")
                    self.assertGreater(laengen[name], grenze - 10, f"Grenze auf {laengen[name]} senken")

    def test_module_bleiben_unter_der_grenze(self):
        for pfad in werkzeuge() + testdateien():
            zeilen = len(pfad.read_text(encoding="utf-8").splitlines())
            grenze = MAX_MODUL
            with self.subTest(modul=pfad.name):
                self.assertLessEqual(zeilen, grenze, f"{pfad.name} hat {zeilen} Zeilen (Grenze {grenze}); aufteilen")

    def test_keine_abgelaufenen_uebergaenge(self):
        heute = date.today()
        for pfad in werkzeuge():
            for nummer, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), 1):
                treffer = UEBERGANG.search(zeile)
                if treffer:
                    with self.subTest(modul=pfad.name, zeile=nummer):
                        frist = date.fromisoformat(treffer.group(1))
                        self.assertGreaterEqual(frist, heute, f"Übergang seit {frist} abgelaufen: entfernen oder begründet verlängern")


if __name__ == "__main__":
    unittest.main()
