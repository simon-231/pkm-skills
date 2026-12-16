---
type: resource
dateiart: powerpoint
original: "[[Impulsvortrag KI im Fachbereich.pptx]]"
source_hash: "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
konvertierung: vision
created: "2026-11-04T19:00:00+01:00"
updated:
  - "[[2026-11-04]]"
summary: "Foliensatz zum Impulsvortrag KI im Fachbereich: drei Kernbotschaften und eine Live-Demo."
---
# Impulsvortrag KI im Fachbereich

**Original:** [[Impulsvortrag KI im Fachbereich.pptx]]
**Eingebunden in:** [[2026-11-04 Nachbereitung Impulsvortrag]]

## Wiedergabe

<!-- brain-unit: 1 | art: vision | hash: img:8f4c2e91a03b77d2 | xml:44a1bc09e3127f00 -->
### Folie 1: KI im Fachbereich – drei Dinge, die wir gelernt haben

**Bildbeschreibung:** Titelfolie auf dunkelgrünem Hintergrund mit Firmen-Logo oben links und einem dreiteiligen Prozesspfeil rechts.

**Text & Struktur:**
- **Haupttitel:** KI im Fachbereich – drei Dinge, die wir gelernt haben
- **Prozesspfeil:** Ausprobieren → Im Team teilen → Im Alltag verankern
<!-- /brain-wiedergabe -->

## Kurzfassung
- …

%%
Erfundenes Beispiel (Begleitnotiz neben `Impulsvortrag KI im Fachbereich.pptx`) – nur die Form übernehmen, nicht den Inhalt.
Für alles, was kein Text ist (PDF, DOCX, PPTX, XLSX, E-Mail, Bild): direkt neben der Datei, Name wie die Datei mit Zusatz „(Inhalt)“ ohne zweite Endung; `type: resource`; `original`: Wikilink auf die Originaldatei samt Endung (immer, `verarbeitung.py pruefen` meldet fehlende oder falsche Verweise); `source_hash`: 64-stelliger SHA-256 des Originals; `konvertierung`: `vision`, `hybrid`, `markitdown`, `xlsx` oder `eml`; `dateiart`: `powerpoint`, `word`, `pdf` oder `email` (bei Bild, XLSX, Import und Sonstigem das Feld weglassen); überall ohne `seitenstatus` (1:1-Umwandlung ohne Freigabepflicht).
Präsentationen (`.pptx`), Einzelbilder und bild-/folienlastige PDF-Seiten werden mit `visuell_zu_markdown.py` in scharfe Einzel-PNGs gerendert und in ≤ 5er-Paketen per Vision-Subagenten ausgewertet. Jede visuelle Einheit trägt unsichtbar ihren Einheiten-Hash (`<!-- brain-unit: N | art: vision | hash: … -->` bis `<!-- /brain-wiedergabe -->`), damit bei späteren Datei-Updates nur veränderte oder neue Folien/Seiten neu gerendert und ausgewertet werden, und enthält zwingend beide Abschnitte `**Bildbeschreibung:**` (was dargestellt ist: Diagramm-/Bildtyp, Aufbau, Pfeile, Farben, Symbole, Post-its) und `**Text & Struktur:**` (wortgetreuer Text in korrekter räumlicher Zuordnung; Handschrift mit `~~gestrichen~~` und `[?]`, bei textlosen Bildern `*(kein Text im Bild)*`). Vorhandene Vortragsnotizen aus `.pptx` ergänzt das Werkzeug automatisch.
Vor einer neuen Begleitnotiz im Teamwissen trotzdem `verarbeitung.py seitencheck` ausführen und lesen; bei Fehler abbrechen. Die Quelldatei bleibt unverändert.
%%
