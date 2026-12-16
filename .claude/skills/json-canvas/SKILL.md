---
name: json-canvas
description: "🗺️ Erstellt und bearbeitet Obsidian JSON Canvas Dateien (.canvas) nach JSON Canvas Spec 1.0 mit Knoten (Text, Datei, Link, Gruppe), Kanten, Farben und sauberem Layout. Use when: /json-canvas, .canvas Datei, Obsidian Canvas, Mindmap in Obsidian, visuelles Board in Obsidian, Canvas erstellen."
argument-hint: "🗺️ Welche .canvas-Datei oder welches visuelle Board soll erstellt oder bearbeitet werden?"
user-invocable: true
disable-model-invocation: false
---

# 🗺️ JSON Canvas (`json-canvas`)

*(Adaptiert nach [`kepano/obsidian-skills`](https://github.com/kepano/obsidian-skills/tree/main/skills/json-canvas) gemäß [JSON Canvas Spec 1.0](https://jsoncanvas.org/spec/1.0/).)*

## Dateistruktur

Eine `.canvas`-Datei enthält zwei Top-Level-Arrays:

```json
{
  "nodes": [],
  "edges": []
}
```

*(Hinweis für das `PKM`: Verlinke in `file`-Nodes Pfade aus `8 📂 Archiv/` nur nach Rückfrage und ausdrücklicher Bestätigung.)*

## Workflows

1. **Neues Canvas erstellen:**
   - Grundstruktur `{"nodes": [], "edges": []}` anlegen.
   - Eindeutige 16-stellige Hex-IDs vergeben (z. B. `"6f0ad84f44ce9c17"`).
   - Knoten (`nodes`) mit Pflichtfeldern `id`, `type`, `x`, `y`, `width`, `height` eintragen.
   - Kanten (`edges`) mit validen `fromNode`- und `toNode`-Referenzen ergänzen.
   - JSON parsen und prüfen, dass alle IDs eindeutig sind und jede Kante auf existierende Knoten zeigt.
2. **Bestehendes Canvas erweitern:**
   - `.canvas`-Datei als JSON lesen.
   - Neue Position (`x`, `y`) mit 50–100px Abstand zu bestehenden Knoten wählen (Vielfache von 10 oder 20 für sauberes Grid).
   - Gruppen-Knoten (`type: "group"`) im `nodes`-Array **vor** ihren inneren Knoten einordnen (Array-Reihenfolge bestimmt den Z-Index: erster Eintrag = unterste Ebene).

## Knoten-Typen (`nodes`)

Gemeinsame Attribute: `id` (16-char Hex), `type` (`text` | `file` | `link` | `group`), `x`, `y`, `width`, `height`, optional `color` (`"1"` Rot, `"2"` Orange, `"3"` Gelb, `"4"` Grün, `"5"` Cyan, `"6"` Violett oder Hex `"#FF0000"`).

### 1. Text-Knoten (`type: "text"`)
```json
{
  "id": "6f0ad84f44ce9c17",
  "type": "text",
  "x": 0,
  "y": 0,
  "width": 360,
  "height": 180,
  "text": "# Kerngedanke\n\nHier steht **Obsidian Markdown** mit [[Wikilinks]]."
}
```
**Wichtig:** Zeilenumbrüche im JSON-String als `\n` schreiben (nicht doppelt escapen als `\\n`).

### 2. Datei-Knoten (`type: "file"`)
```json
{
  "id": "a1b2c3d4e5f67890",
  "type": "file",
  "x": 450,
  "y": 0,
  "width": 400,
  "height": 280,
  "file": "5 📤 KI-Outputs/💡 KI-Insights/AI-Driven Engineering erfordert neben Enablement auch Organisationsgestaltung.md",
  "subpath": "#Kernaussage"
}
```

### 3. Link-Knoten (`type: "link"`)
```json
{
  "id": "c3d4e5f678901234",
  "type": "link",
  "x": 900,
  "y": 0,
  "width": 360,
  "height": 200,
  "url": "https://obsidian.md"
}
```

### 4. Gruppen-Knoten (`type: "group"`)
```json
{
  "id": "d4e5f6789012345a",
  "type": "group",
  "x": -40,
  "y": -60,
  "width": 950,
  "height": 420,
  "label": "Themencluster",
  "color": "5"
}
```

## Kanten (`edges`)

```json
{
  "id": "0123456789abcdef",
  "fromNode": "6f0ad84f44ce9c17",
  "fromSide": "right",
  "fromEnd": "none",
  "toNode": "a1b2c3d4e5f67890",
  "toSide": "left",
  "toEnd": "arrow",
  "color": "4",
  "label": "stützt"
}
```

- `fromSide` / `toSide`: `top`, `right`, `bottom`, `left`
- `fromEnd` (Standard `none`) / `toEnd` (Standard `arrow`): `none` oder `arrow`

## Empfohlene Knoten-Größen

| Knoten-Typ | Breite (`width`) | Höhe (`height`) |
|---|---|---|
| Kleiner Text | 220–300 | 80–140 |
| Mittlerer Text | 320–450 | 160–280 |
| Großer Text | 450–600 | 300–500 |
| Datei-Vorschau | 320–500 | 220–400 |

## Referenzen

- [references/EXAMPLES.md](references/EXAMPLES.md)
- [JSON Canvas Spec 1.0](https://jsoncanvas.org/spec/1.0/)
