---
name: obsidian-bases
description: "🗃️ Erstellt und bearbeitet Obsidian Bases (.base-Dateien) mit Tabellen-, Karten- und Listenansichten, Filtern, Formeln (Formulas) und Zusammenfassungen – inkl. Abfrage der Bases im PKM (9 ⚙️ System/Verarbeitung/). Use when: /obsidian-bases, .base Datei, Obsidian Base, table view, card view, Base Filter, Base Formel, Notizkarten.base, Seitenverzeichnis.base, KI-Insights.base."
argument-hint: "🗃️ Welche .base-Datei soll erstellt, angepasst oder abgefragt werden?"
user-invocable: true
disable-model-invocation: false
---

# 🗃️ Obsidian Bases (`obsidian-bases`)

*(Adaptiert nach [`kepano/obsidian-skills`](https://github.com/kepano/obsidian-skills/tree/main/skills/obsidian-bases) und abgestimmt auf das `PKM`.)*

## Bases im `PKM`

Im `PKM` dienen `.base`-Dateien unter `9 ⚙️ System/Verarbeitung/` (`Notizkarten.base`, `Seitenverzeichnis.base`, `Vorhaben.base`, `Ideen.base`, `KI-Insights.base`, `Zuletzt.base`, `Teile.base`, `Was wir dazu wissen.base`) als zentrale Übersichten:
- **Abfrage über Obsidian-CLI:**
  ```bash
  obsidian base:query path="9 ⚙️ System/Verarbeitung/Notizkarten.base" view="Alle" format=json
  ```
- **Schutzregel:** Jede neue oder geänderte `.base`-Datei im `PKM` muss `8 📂 Archiv/` in ihren globalen Filtern ausschließen – Abweichungen nur nach Rückfrage und ausdrücklicher Bestätigung.
- **Teamwissen vor Neuanlage:** Das bestehende Seitenverzeichnis zeigt in „Teamwissen (Tageslauf)“ Namen, Aliase und Summaries (und in „Offene Vorschläge im Teamwissen“ eventuelle `seitenstatus: vorschlag` im Arbeitsraum; im `3 📖 Wiki/` gibt es weder `vorschlag` noch `kandidat`). Vor jeder neuen Teamwissen-Seite (auch Begleitnotizen) `verarbeitung.py seitencheck --kompakt` ausführen und vollständig lesen; bei Fehler Lauf abbrechen, kein Fallback.

## Workflow: Eine `.base`-Datei erstellen oder ändern

1. **Datei anlegen:** `.base`-Datei im Vault mit validem YAML-Inhalt erstellen.
2. **Scope über `filters` definieren:** Globale Filter setzen (nach Ordner, Tag, `type` oder Datum).
3. **`formulas` ergänzen (optional):** Berechnete Spalten im `formulas`-Block definieren.
4. **Views konfigurieren:** Mindestens eine Ansicht (`table`, `cards`, `list` oder `map`) mit `order` (anzuzeigende Spalten) anlegen.
5. **Validieren:** Prüfen, dass das YAML fehlerfrei parst, alle Strings mit Sonderzeichen (`:`, `{`, `}`, `[`, `]`, `!`, `&`, `|`) korrekt gequotet sind und jede referenzierte `formula.X` im `formulas`-Block existiert.

## Schema einer `.base`-Datei

```yaml
# Globale Filter gelten für ALLE Views in der Base
filters:
  and:
    - '!file.inFolder("8 📂 Archiv")'
    - 'status == "active"'

# Berechnete Eigenschaften (Formulas)
formulas:
  formula_name: 'expression'

# Anzeigenamen für Spalten
properties:
  property_name:
    displayName: "Anzeigename"
  formula.formula_name:
    displayName: "Berechnetes Feld"

# Eigene Summary-Formeln
summaries:
  custom_summary_name: 'values.mean().round(3)'

# Eine oder mehrere Ansichten (Views)
views:
  - type: table # table | cards | list | map
    name: "Ansichtsname"
    limit: 25
    groupBy:
      property: property_name
      direction: ASC # ASC | DESC
    filters:
      and:
        - 'status == "active"'
    order:
      - file.name
      - property_name
      - formula.formula_name
    summaries:
      property_name: Average
```

## Filter-Syntax & Operatoren

Filter können ein einzelner String oder ein rekursives Objekt mit genau **einem** Schlüssel (`and`, `or` oder `not`) sein:

```yaml
filters:
  and:
    - 'type == "note"'
    - or:
        - 'file.hasTag("idee")'
        - 'file.hasTag("frage")'
    - not:
        - 'file.inFolder("8 📂 Archiv")'
```

Operatoren: `==`, `!=`, `>`, `<`, `>=`, `<=`, `&&`, `||`, `!`.

## Die 3 Arten von Properties

1. **Note Properties (Frontmatter):** `author` oder `note.author`, `summary`, `type`, `status`.
2. **File Properties (Datei-Metadaten):**
   - `file.name` (Dateiname), `file.basename` (ohne Endung), `file.path` (relativer Pfad), `file.folder` (Elternordner), `file.ext` (Endung)
   - `file.size` (Bytes), `file.ctime` (Erstellt), `file.mtime` (Geändert)
   - `file.tags` (Liste aller Tags), `file.links` (ausgehende Links), `file.backlinks` (eingehende Links), `file.embeds`, `file.properties`
3. **Formula Properties:** `formula.<name>`

Das Schlüsselwort `this` verweist im Hauptbereich auf die `.base`-Datei selbst und bei Einbettung (`![[MeineBase.base]]`) auf die einbettende Notiz.

## Wichtige Formel-Regeln & Fallstricke

Vollständige Funktionsreferenz für `Date`, `String`, `Number`, `List`, `File`, `Link`, `Object` und `RegExp` siehe [references/FUNCTIONS_REFERENCE.md](references/FUNCTIONS_REFERENCE.md).

### 1. Duration-Falle bei Datums-Differenzen
Wenn man zwei Daten voneinander abzieht (`now() - file.ctime`), ist das Ergebnis vom Typ **Duration** (keine Zahl!). `Duration` unterstützt `.round()` oder `.floor()` **nicht** direkt – immer zuerst `.days`, `.hours` oder `.minutes` aufrufen:

```yaml
# RICHTIG:
days_old: '(now() - file.ctime).days.round(0)'
days_until_due: 'if(due_date, (date(due_date) - today()).days, "")'

# FALSCH (führt zu Fehler):
# '(now() - file.ctime).round(0)'
```

### 2. Null-Checks mit `if()`
Properties existieren nicht auf jeder Notiz. Immer mit `if(prop, ..., "")` absichern.

### 3. YAML-Quoting bei Formeln
Wenn eine Formel doppelte Anführungszeichen (`"..."`) enthält, die gesamte Formel in einfache Anführungszeichen (`'...'`) einschließen:

```yaml
formulas:
  status_icon: 'if(status == "bestätigt", "✅", "⏳")'
```

## Einbetten in Markdown-Notizen

```markdown
![[Notizkarten.base]]
![[Notizkarten.base#Alle]]
```

## Referenzen

- [references/FUNCTIONS_REFERENCE.md](references/FUNCTIONS_REFERENCE.md)
- [Obsidian Bases Syntax Docs](https://help.obsidian.md/bases/syntax)
