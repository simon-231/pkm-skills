"""Tests für Links, Unicode-Namen und CriticMarkup (brain_grundlagen, brain_seiten)."""

import unicodedata
import unittest
from urllib.parse import quote

import verarbeitung
from testwerkzeug import INSIGHT, PROJEKT, VaultTest
from verarbeitung import Linkziele, links, pruefsumme


class LinkTests(unittest.TestCase):
    RECHNER = "4 🛠️ Arbeitsraum/Technik/Rechner.md"
    DETAIL = "4 🛠️ Arbeitsraum/Technik/Unter/Detail.md"
    PROJEKT = "4 🛠️ Arbeitsraum/Mein Projekt.md"

    def setUp(self):
        self.ziele = Linkziele([
            self.RECHNER, self.DETAIL, "1 📥 Eingang/2026/10/2026-10-20.md", self.PROJEKT,
            "4 🛠️ Arbeitsraum/A/Doppelt.md",
            "4 🛠️ Arbeitsraum/Lang/Pfad/noch tiefer/Doppelt.md",
            "3 📖 Wiki/Bilder/foto.png",
        ])
        self.von = "3 📖 Wiki/👥 Akteure/Max.md"

    def loese(self, text, von=None):
        return [self.ziele.aufloesen(ziel, von or self.von)[0] for ziel in links(text)]

    def test_linkaufloesung_formate_und_sonderfaelle(self):
        self.assertEqual(
            self.loese("[[Rechner|Gerät]] ![[Rechner#Abschnitt]] [[2026-10-20#^abc]]"),
            [self.RECHNER, "1 📥 Eingang/2026/10/2026-10-20.md"],
        )
        self.assertEqual(
            self.loese(f"[[/{self.RECHNER[:-3]}]] [[Unter/Detail]] | [[Mein Projekt\\|Projekt]] |"),
            [self.RECHNER, self.DETAIL, self.PROJEKT],
        )
        self.assertEqual(
            self.loese("[a](../Rechner.md) [b](Unter/Detail.md#Abschnitt)",
                       von="4 🛠️ Arbeitsraum/Technik/Unter/X.md"),
            [self.RECHNER, self.DETAIL],
        )
        self.assertEqual(self.loese(f"[p]({quote(self.PROJEKT)}) [q](<Mein Projekt.md>)"), [self.PROJEKT, self.PROJEKT])
        text = "[w](https://example.org/Rechner.md) [m](mailto:a@b.de)\n```\n[[Rechner]]\n```\n`[[Mein Projekt]]`\n~~~md\n[[Doppelt]]\n~~~\n"
        self.assertEqual(links(text), [])
        pfad, kandidaten = self.ziele.aufloesen("Doppelt", self.von)
        self.assertEqual((pfad, len(kandidaten)), ("4 🛠️ Arbeitsraum/A/Doppelt.md", 2))
        self.assertEqual(self.ziele.aufloesen("Gibt es nicht", self.von), (None, []))
        self.assertEqual(self.ziele.aufloesen("foto.png", self.von)[0], "3 📖 Wiki/Bilder/foto.png")
        self.assertEqual(links('---\nquelle: "[[Rechner]]"\n---\nText'), ["Rechner"])


class UnicodeTests(VaultTest):
    def test_nfd_dateiname_wird_nfc_erfasst_und_verlinkt(self):
        nfd = unicodedata.normalize("NFD", "1 📥 Eingang/Ärger über Öl.md")
        self.schreibe(nfd, "# Ärger\n")
        self.schreibe(INSIGHT, "# Muster\n[[" + unicodedata.normalize("NFD", "Ärger über Öl") + "]]\n")
        self.alle_erledigt()
        nfc_pfad = "1 📥 Eingang/Ärger über Öl.md"
        self.assertEqual(self.verarbeitet_hash(nfc_pfad), pruefsumme("# Ärger".encode("utf-8")))
        self.assertEqual(self.cli("check", INSIGHT, "--inklusive-insights")[0], 0)
        self.schreibe(nfd, self.lies(nfd) + "mehr\n")
        ergebnis = self.scan()
        self.assertEqual(self.pfade(ergebnis["quellen"]["geaendert"]), [nfc_pfad])
        self.assertEqual(ergebnis["betroffene_seiten"][0]["seite"], INSIGHT)
        self.assertEqual(self.cli("erledigt", nfc_pfad)[0], 0)
        self.assertEqual(self.scan()["quellen"]["geaendert"], [])


class VorschlagsformTests(unittest.TestCase):
    """CriticMarkup wie im Plugin KI-Vorschläge."""

    def test_ablehnen_und_annehmen(self):
        text = ("Max mag {~~Tee~>Kaffee~~}{>>Quelle [[2026-10-20]]<<}.\n{++Neue Zeile++} {>>Grund<<}\n"
                "{--Weg damit--}{>>Grund<<}\n`{++Code++}`\n```\n{--bleibt--}\n```\n")
        # Eine Zeile, die nur aus einem Vorschlag besteht, verschwindet samt Zeilenumbruch.
        self.assertEqual(verarbeitung.ablehnen(text), "Max mag Tee.\nWeg damit\n`{++Code++}`\n```\n{--bleibt--}\n```\n")
        self.assertEqual(verarbeitung.annehmen(text), "Max mag Kaffee.\nNeue Zeile\n`{++Code++}`\n```\n{--bleibt--}\n```\n")
        self.assertIn("Kaffee (Quelle [[2026-10-20]])", verarbeitung.annehmen(text, kommentare_behalten=True))
        self.assertEqual(verarbeitung.ablehnen("A{++ und B++}{>>x<<}.\n"), "A.\n")
        self.assertEqual(verarbeitung.anzahl_vorschlaege(text), 3)
        self.assertEqual(verarbeitung.anzahl_vorschlaege("`{++a++}`"), 0)


if __name__ == "__main__":
    unittest.main()
