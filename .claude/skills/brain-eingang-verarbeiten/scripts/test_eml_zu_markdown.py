"""Prüft die Umwandlung von E-Mails (.eml) nach Markdown an erzeugten Testnachrichten."""

import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

import eml_zu_markdown


def nachricht(betreff="Über Konzepte", plain="Hallo Welt\n\n\n\nZweiter Absatz", html=None):
    msg = EmailMessage()
    msg["From"] = "Anna <anna@example.com>"
    msg["To"] = "Ben <ben@example.com>"
    msg["Subject"] = betreff
    msg["Date"] = "Fri, 30 Oct 2026 14:17:36 +0000"
    msg["Received"] = "from irgendwo by anderswo"
    if plain is not None:
        msg.set_content(plain)
    if html is not None:
        if plain is None:
            msg.set_content(html, subtype="html")
        else:
            msg.add_alternative(html, subtype="html")
    return msg


class EmlTest(unittest.TestCase):
    def setUp(self):
        verzeichnis = tempfile.TemporaryDirectory()
        self.addCleanup(verzeichnis.cleanup)
        self.ordner = Path(verzeichnis.name)

    def speichern(self, msg):
        pfad = self.ordner / "test.eml"
        pfad.write_bytes(bytes(msg))
        return pfad

    def test_konvertiert_kopf_klartext_html_und_anhaenge(self):
        msg = nachricht(betreff="Größe & Prüfung – äöü", plain="Nur Klartext\n\n\n\nAbsatz 2", html="<p>Nur HTML</p>")
        msg.add_attachment(b"%PDF-1.4 test", maintype="application", subtype="pdf", filename="Angebot.pdf")
        msg.add_attachment(b"\x89PNG....", maintype="image", subtype="png", filename="image.png")
        ausgabe = eml_zu_markdown.umwandeln(self.speichern(msg))
        self.assertTrue(ausgabe.startswith("# Größe & Prüfung – äöü\n"))
        self.assertIn("**Von:** Anna <anna@example.com>", ausgabe)
        self.assertIn("Nur Klartext\n\nAbsatz 2", ausgabe)
        self.assertNotIn("Nur HTML", ausgabe)
        self.assertNotIn("Received", ausgabe)
        self.assertIn("- `Angebot.pdf` (application/pdf, 13 B)", ausgabe)
        self.assertIn(eml_zu_markdown.BILD_HINWEIS, ausgabe)

        html_only = nachricht(plain=None, html="<html><head><style>x{}</style></head><body><p>Eins &amp; zwei</p></body></html>")
        aus_html = eml_zu_markdown.umwandeln(self.speichern(html_only))
        self.assertIn("Eins & zwei", aus_html)
        self.assertNotIn("x{}", aus_html)

    def test_pfad_traversal_und_namenskollision_bei_anhaengen(self):
        msg = nachricht()
        msg.add_attachment(b"eins", maintype="application", subtype="pdf", filename="../../böse.pdf")
        msg.add_attachment(b"zwei", maintype="application", subtype="pdf", filename="böse.pdf")
        ziel = self.ordner / "anhaenge"
        eml_zu_markdown.umwandeln(self.speichern(msg), ziel)
        self.assertEqual({p.name: p.read_bytes() for p in ziel.iterdir()}, {"böse.pdf": b"eins", "böse-2.pdf": b"zwei"})
        self.assertFalse((self.ordner.parent / "böse.pdf").exists())
        self.assertEqual(eml_zu_markdown.main([str(self.ordner / "fehlt.eml")]), 2)


if __name__ == "__main__":
    unittest.main()
