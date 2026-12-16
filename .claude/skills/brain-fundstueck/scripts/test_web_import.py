"""Fokussierte Sicherheits- und Sandbox-Tests für `web_import.py` (ohne Netzwerk)."""

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import web_import as wi  # noqa: E402
import konvertierung_sandbox  # noqa: E402

SANDBOX = sys.platform == "darwin" and konvertierung_sandbox.SANDBOX_EXEC.is_file()
URL = "https://www.anthropic.com/research/working-with-ai"


def beispiel_html(absatz="Studie zu neuen Arbeitsmustern mit KI-Systemen im Alltag von Entwicklerteams und Wissensarbeit."):
    return (
        '<html><head><title>Working with AI \\ Anthropic</title>'
        '<meta property="og:site_name" content="Anthropic"></head><body>'
        "<nav>Navigation Pricing Login</nav>"
        f"<article><h1>Working with AI</h1><p>{absatz} "
        '<a href="/research/details?utm_source=x">Mehr</a> '
        '<a href="https://example.org/geheim?access_token=abc">Token</a></p>'
        '<img src="/chart.png" alt="Verteilung der Aufgaben">'
        "<script>alert(1)</script></article><footer>Footer</footer></body></html>"
    )


class WebImportTests(unittest.TestCase):
    def test_url_bereinigung_ssrf_und_secret_schutz(self):
        url, domain = wi.url_bereinigen(URL + "?utm_source=linkedin&fbclid=123&topic=agents#kapitel")
        self.assertEqual((url, domain), (URL + "?topic=agents", "anthropic.com"))
        for verboten in (
            "http://www.anthropic.com/research/working-with-ai",
            "https://orgde.webimport.com/sites/KI/SitePages/Home.aspx",
            "https://localhost/artikel",
            "https://127.0.0.1/artikel",
            "https://169.254.169.254/latest/meta-data",
            "https://intranet.example.org/seite",
            "https://example.org/artikel?access_token=geheim",
            "https://user:pw@example.org/artikel",
        ):
            with self.subTest(url=verboten), self.assertRaises(wi.ImportErrorMessage):
                wi.url_bereinigen(verboten)

    @unittest.skipUnless(SANDBOX, "macOS sandbox-exec erforderlich")
    def test_sandbox_html_extraktion_entfernt_navigation_tokens_und_skripte(self):
        daten = wi.inhalt_aus_html(beispiel_html(), URL)
        self.assertEqual(daten["titel"], "Working with AI")
        self.assertEqual(daten["autor"], "Anthropic")
        self.assertIn("# Working with AI", daten["text"])
        self.assertIn("[Mehr](https://www.anthropic.com/research/details)", daten["text"])
        self.assertNotIn("access_token", daten["text"])
        self.assertNotIn("Navigation Pricing", daten["text"])
        self.assertIn("Verteilung der Aufgaben, Inhalt nicht erfasst", daten["text"])

    @unittest.skipUnless(SANDBOX, "macOS sandbox-exec erforderlich")
    def test_apply_bewahrt_notizkarte_kommentar_und_achtet_laufsperre(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            def fetcher(u):
                return u, beispiel_html(), False

            puffer = io.StringIO()
            with redirect_stdout(puffer), redirect_stderr(puffer):
                code = wi.run(
                    [URL], vault, apply=True, gefunden_von="[[Robin (Robin Muster)|Robin]]",
                    kommentar="Spannend für Praxis-Community", fetcher=fetcher, heute=date(2026, 11, 25),
                )
            self.assertEqual(code, 0)
            ziel = vault / "2 🔄 Importe/Web/anthropic.com/Working with AI.md"
            text = ziel.read_text(encoding="utf-8")
            self.assertIn("herkunft: extern", text)
            self.assertIn("import_art: web", text)
            self.assertIn('kommentar: "Spannend für Praxis-Community"', text)

            # Notizkarte ergänzen und Artikel-Update einspielen -> Notizkarte + Kommentar bleiben erhalten
            ziel.write_text(text.replace("---\n\n#", 'summary: "Studie von Anthropic"\n---\n\n#'), encoding="utf-8")
            def fetcher_neu(u):
                return u, beispiel_html("Aktualisierte Studie mit neuen Zahlen aus über einer Million Gesprächen."), False

            with redirect_stdout(puffer), redirect_stderr(puffer):
                self.assertEqual(wi.run([URL], vault, apply=True, fetcher=fetcher_neu, heute=date(2026, 11, 26)), 0)
            aktualisiert = ziel.read_text(encoding="utf-8")
            self.assertIn('summary: "Studie von Anthropic"', aktualisiert)
            self.assertIn('kommentar: "Spannend für Praxis-Community"', aktualisiert)
            self.assertEqual(aktualisiert.count("herkunft: extern"), 1)

            # Aktiver Brain-Lauf blockiert --apply
            sperre = vault / "9 ⚙️ System/Verarbeitung/aktiver_lauf.json"
            sperre.parent.mkdir(parents=True, exist_ok=True)
            sperre.write_text('{"lauf": "fremd"}', encoding="utf-8")
            with self.assertRaises(wi.ImportErrorMessage):
                wi.run([URL], vault, apply=True, fetcher=fetcher_neu)


if __name__ == "__main__":
    unittest.main()
