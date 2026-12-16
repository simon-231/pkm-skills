---
name: drawio
description: "📐 Erstellt und bearbeitet editierbare draw.io-/diagrams.net-Diagramme (.drawio, mxfile): Architektur, Flussdiagramm, Swimlane, Abhängigkeitskarte; exportiert nach SVG, PNG oder PDF. Mermaid bleibt Standard; draw.io nur, wenn ein editierbares Diagramm in draw.io gewünscht ist. Use when: /drawio, drawio, draw.io, diagrams.net, .drawio Datei, editierbares Diagramm, Swimlane, Diagramm als SVG/PNG/PDF exportieren."
argument-hint: "📐 Was soll das Diagramm zeigen? (optional: Format svg | png | pdf, Zielpfad)"
user-invocable: true
disable-model-invocation: false
metadata:
  quelle: angepasster lokaler Skill
  quelle-stand: "4a9b270 (2026-10-31)"
  anpassung: "Ins Deutsche übertragen; PowerShell-Skripte durch Python-Portierung ersetzt (scripts/create_drawio.py, scripts/render_drawio.py), macOS-CLI-Pfad ergänzt; xml-reference.md (englisch) bis auf den Skriptverweis unverändert übernommen."
---

# 📐 drawio – editierbare draw.io-Diagramme

Nutze diesen Skill, wenn jemand ein **editierbares** `draw.io`-/`diagrams.net`-Diagramm will. Für schnelle Diagramme im Text bleibt der Skill `mermaid` der Standard, für handgezeichnete Skizzen `excalidraw`.

## Voraussetzungen

- `python3` (nur Standardbibliothek).
- Für den Export optional eine draw.io-CLI. Gefunden wird sie über `DRAWIO_CLI`, `drawio` im PATH, `/Applications/draw.io.app/Contents/MacOS/draw.io` (macOS) oder `C:\Program Files\draw.io\draw.io.exe` (Windows). Ohne CLI wird die editierbare `.drawio`-Datei trotzdem geliefert.

### Ohne die Skripte

Du verlierst Auto-Layout, Kollisionsauflösung und die `THEME`-Palette, kannst aber weiterhin:

- das `mxfile`-XML **von Hand schreiben**; Palette sowie Form- und Kantenvorlagen stehen in [xml-reference.md](xml-reference.md).
- eine `.drawio`-Datei **direkt mit der CLI exportieren**, z. B. auf macOS:
  `"/Applications/draw.io.app/Contents/MacOS/draw.io" --export --format svg --output "<ziel>.svg" "<quelle>.drawio"`

## Ablauf

1. Leite aus der Anfrage die beste Diagrammstruktur ab und wähle Richtung und Gruppierung so, dass sich wenig Kanten kreuzen und nichts überlappt.
2. Vergib Kategorien, damit verwandte Knoten dieselbe Farbe teilen und unverwandte Gruppen unterscheidbar bleiben.
3. Baue eine minimale JSON-Spec aus Knoten und Kanten.
4. Schreibe die `.drawio`-Datei mit `create_drawio.py`.
5. Möchte die Nutzerin oder der Nutzer eine Vorschau oder einen Export, nutze `render_drawio.py`.
6. Nenne den Dateipfad und fasse kurz zusammen, was das Diagramm zeigt.

**Ablageorte:** Zwischenstände nach `tmp/` im Code-Workspace, nie in einen `tmp/`-Ordner im Vault. Ein bestelltes Ergebnis gehört an den Ort, den die `AGENTS.md` des Vaults für KI-Ausarbeitungen vorsieht; im Vault sonst nichts anlegen.

## Standardverhalten

- Erst eine editierbare `.drawio`-Datei erzeugen.
- Große rohe XML-Blöcke nicht im Chat ausgeben, außer jemand verlangt es.
- Einfache, gut lesbare Beschriftungen und stabile IDs verwenden.
- Ohne Formatwunsch für Vorschau oder Export `svg` wählen.
- Moderner, kontraststarker Stil: abgerundete Karten, klar unterscheidbare Kategoriefarben, gut lesbare Schrift.

## Gestaltungsregeln

- Keine überlappenden Boxen, weder auf oberster Ebene noch im selben Container.
- Pfeile so führen, dass sie möglichst keine anderen Boxen durchschneiden.
- Bei dichten Diagrammen rechtwinklige Verbinder mit abgerundeten Ecken bevorzugen; geschwungene, wenn sie Kreuzungen oder lange Umwege vermeiden.
- Mindestens eine Lücke zwischen Geschwisterknoten lassen; lieber Zeilen oder Spalten ergänzen als zusammenzuquetschen.
- Kurze, umbrochene Beschriftungen mit ausreichend Abstand und hohem Farbkontrast.
- Farbkonsistenz je Kategorie: gleiche Kategorie, gleiche Palette; andere Kategorie, deutlich andere Palette.
- Ein aufgeräumter Systemkarten-Look statt Skizze oder Gedränge.

Die Palette für generierte Diagramme steht im Dictionary `THEME` in `scripts/create_drawio.py` (maßgeblich). Für das Handbearbeiten von rohem `mxfile`-XML (Farben, Formvorlagen, Diagrammtypen) gilt [xml-reference.md](xml-reference.md); beide Paletten unterscheiden sich bewusst und werden nicht angeglichen.

## Generator

Schreibe die JSON-Spec in eine Datei und erzeuge daraus das Diagramm:

```bash
python3 ".claude/skills/drawio/scripts/create_drawio.py" "tmp/diagramm-spec.json" "tmp/diagramm.drawio"
```

Export (mit `--format png` oder `--format pdf` für die anderen Formate):

```bash
python3 ".claude/skills/drawio/scripts/render_drawio.py" "tmp/diagramm.drawio" "tmp/diagramm.svg" --format svg
```

`render_drawio.py` endet mit Exit-Code 2, wenn keine CLI gefunden wurde; die `.drawio`-Datei bleibt dann unberührt.

## Aufbau der JSON-Spec

```json
{
  "page": "Page-1",
  "direction": "horizontal",
  "nodes_per_row": 5,
  "page_width": 2200,
  "page_height": 1600,
  "nodes": [
    {"id": "user", "label": "Nutzer", "shape": "actor", "category": "external"},
    {"id": "api", "label": "API", "shape": "process", "category": "service"},
    {"id": "db", "label": "Datenbank", "shape": "database", "category": "storage"}
  ],
  "edges": [
    {"from": "user", "to": "api", "label": "Anfrage", "edge_style": "curved"},
    {"from": "api", "to": "db", "label": "Abfrage", "edge_style": "orthogonal"}
  ]
}
```

Unterstützte Formen (`shape`): `process`, `terminator`, `decision`, `database`, `note`, `actor`, `input`, `document`.

Empfohlene Kategorien (`category`): `external`, `service`, `storage`, `control`, `output`, `note`.

Kantenstile (`edge_style`): `orthogonal`, `curved`, `straight`, `dashed`.

Weitere optionale Felder: `direction` (`horizontal` | `vertical`), `gap_x`, `gap_y`, `start_x`, `start_y`, `overlap_padding`; je Knoten `x`, `y`, `width`, `height`; je Kante `color`, `dashed`.

Fehlen `x` und `y`, ordnet der Generator die Knoten automatisch an. Würde eine vorgegebene Position einen anderen Knoten überlappen, verschiebt er sie, bis die Kollision aufgelöst ist.

## Hinweise

- Der Generator schreibt unkomprimiertes, editierbares `mxfile`-XML.
- Sonderzeichen und Umlaute in Beschriftungen werden korrekt maskiert und als UTF-8 geschrieben.
- Wegen größerer Standardabstände, Kollisionsauflösung und geführter Kanten bleiben Überlappungen selten.
