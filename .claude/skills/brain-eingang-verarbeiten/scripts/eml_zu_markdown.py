#!/usr/bin/env python3
"""Wandelt eine E-Mail (.eml) in Markdown um, damit sie wie PDF, DOCX und PPTX gelesen werden kann.

Nur lesend, nur Standardbibliothek. Ausgabe: Kopf (Von, An, Cc, Datum, Betreff), Text und eine Liste
der Anhänge und eingebetteten Teile. Transport-Header (Received usw.) entfallen. Das Ergebnis gehört
nach tmp/ (außerhalb des Vaults), nicht in den Vault.

    eml_zu_markdown.py <datei.eml> [-o tmp/name.md] [--anhaenge-nach tmp/anhaenge]
"""

import argparse
import email
import email.policy
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

KOPFZEILEN = (("Von", "from"), ("An", "to"), ("Cc", "cc"), ("Datum", "date"), ("Betreff", "subject"))
BILD_HINWEIS = "Grafik, Inhalt nicht erfasst"
BLOCK_TAGS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote"}


class _HtmlText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.teile = []
        self._ignoriert = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self._ignoriert += 1
        elif tag in BLOCK_TAGS:
            self.teile.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self._ignoriert = max(0, self._ignoriert - 1)
        elif tag in BLOCK_TAGS:
            self.teile.append("\n")

    def handle_data(self, daten):
        if not self._ignoriert:
            self.teile.append(daten)


def html_zu_text(html):
    parser = _HtmlText()
    parser.feed(html)
    return "".join(parser.teile)


def bereinigen(text):
    zeilen = [zeile.rstrip() for zeile in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip()


def kopf(nachricht):
    zeilen = []
    for name, feld in KOPFZEILEN:
        wert = nachricht[feld]
        if wert is None or not str(wert).strip():
            continue
        if feld == "date":
            try:
                wert = wert.datetime.isoformat(sep=" ", timespec="minutes")
            except (AttributeError, ValueError):
                pass
        zeilen.append(f"**{name}:** {' '.join(str(wert).split())}")
    return zeilen


def text_und_teile(nachricht):
    """Liefert den Nachrichtentext und alle übrigen Teile (Anhänge, eingebettete Bilder)."""
    plain = nachricht.get_body(preferencelist=("plain",))
    html = nachricht.get_body(preferencelist=("html",))
    if plain is not None:
        text = plain.get_content()
    elif html is not None:
        text = html_zu_text(html.get_content())
    else:
        text = ""
    textteile = {id(plain), id(html)}
    teile = [t for t in nachricht.walk() if not t.is_multipart() and id(t) not in textteile]
    return bereinigen(text), teile


def groesse(teil):
    daten = teil.get_payload(decode=True)
    return len(daten) if daten is not None else 0


def lesbare_groesse(byte):
    return f"{byte} B" if byte < 1024 else f"{byte / 1024:.0f} KB" if byte < 1024 * 1024 else f"{byte / 1024 / 1024:.1f} MB"


def teil_zeile(teil):
    name = teil.get_filename() or "(ohne Namen)"
    typ = teil.get_content_type()
    zeile = f"- `{name}` ({typ}, {lesbare_groesse(groesse(teil))})"
    return f"{zeile} – {BILD_HINWEIS}" if typ.startswith("image/") else zeile


def anhaenge_speichern(teile, ziel):
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    gespeichert = []
    for index, teil in enumerate(teile, 1):
        daten = teil.get_payload(decode=True)
        if not daten:
            continue
        name = Path(teil.get_filename() or f"teil-{index}").name
        pfad = ziel / name
        zaehler = 1
        while pfad.exists():
            zaehler += 1
            pfad = ziel / f"{Path(name).stem}-{zaehler}{Path(name).suffix}"
        pfad.write_bytes(daten)
        gespeichert.append(pfad)
    return gespeichert


def umwandeln(pfad, anhaenge_nach=None):
    nachricht = email.message_from_bytes(Path(pfad).read_bytes(), policy=email.policy.default)
    text, teile = text_und_teile(nachricht)
    betreff = " ".join(str(nachricht["subject"] or "(ohne Betreff)").split())
    ausgabe = [f"# {betreff}", "", *kopf(nachricht), "", "## Text", "", text or "(kein Text)"]
    if teile:
        ausgabe += ["", "## Anhänge und eingebettete Teile", "", *(teil_zeile(t) for t in teile)]
        if anhaenge_nach:
            for datei in anhaenge_speichern(teile, anhaenge_nach):
                ausgabe.append(f"- gespeichert: `{datei}`")
    return "\n".join(ausgabe) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="E-Mail (.eml) nach Markdown umwandeln (nur lesend)")
    parser.add_argument("datei", help="Pfad der .eml-Datei")
    parser.add_argument("-o", "--ausgabe", help="Markdown-Datei (sonst Standardausgabe), z. B. unter tmp/")
    parser.add_argument("--anhaenge-nach", help="Ordner, in den Anhänge gespeichert werden (z. B. unter tmp/)")
    args = parser.parse_args(argv)
    if not Path(args.datei).is_file():
        print(f"FEHLER: Datei nicht gefunden: {args.datei}", file=sys.stderr)
        return 2
    markdown = umwandeln(args.datei, args.anhaenge_nach)
    if args.ausgabe:
        Path(args.ausgabe).write_text(markdown, encoding="utf-8")
    else:
        sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
