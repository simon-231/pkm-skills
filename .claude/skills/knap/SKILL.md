---
name: knap
description: "⚙️ Rendert Markdown-Notizen aus Templates und strukturierten JSON- oder CSV-Daten über die Knap-CLI (inkl. Batch-Generierung und Defuddle-Pipelines). Use when: /knap, knap, JSON oder CSV in Markdown-Notizen umwandeln, Batch-Notizen aus Template generieren, Defuddle-JSON in Notiz rendern."
argument-hint: "⚙️ Welches Template und welche JSON-/CSV-Datenquelle sollen gerendert werden?"
user-invocable: true
disable-model-invocation: false
---

# ⚙️ Knap (`knap`)

*(Adaptiert nach [`kepano/obsidian-skills`](https://github.com/kepano/obsidian-skills/tree/main/skills/knap).)*

Nutze die Knap-CLI (`npx knap` oder `knap`), um Markdown-Vorlagen mit Variablen, Filtern und Logik aus JSON- oder CSV-Daten zu rendern.

*(Wichtige Grenze im `PKM`: In den regulären Zonen des `PKM` werden einzelne Einträge über die Vault-Vorlagen in `9 ⚙️ System/Templates/` bzw. in den Läufen über `verarbeitung.py` geschrieben. Nutze `knap` nur für ausdrücklich beauftragte Daten-Importe, Batch-Aufbereitungen in `tmp/` oder externe Pipelines.)*

## Offline-Hilfe der CLI

```bash
npx knap --help
npx knap help syntax
npx knap help filters
npx knap help filter date
npx knap help tags
```

## Verwendung

Einzelnes Template mit JSON-Daten rendern:

```bash
npx knap render template.md --data article.json -o output.md
```

Inline-Template und JSON-String übergeben:

```bash
npx knap render -t '# {{ title | trim }}' --data-json '{"title":"Hallo"}'
```

Variablen überschreiben oder per Pipe (`stdin`) übergeben:

```bash
npx knap render template.md --data article.json --set 'title=Neuer Titel'
cat article.json | npx knap render template.md --data -
```

## Template-Syntax & Validierung

Nutze `{{ variable }}` für Werte, `|` für Filter und `{% ... %}` für Bedingungen/Schleifen. Für sauberes YAML-Frontmatter `yaml_property` verwenden:

```knap
---
{{ title | yaml_property:"title" }}
{{ tags | yaml_property:"tags" }}
---
# {{ title | trim }}
{% if author %}
Von {{ author }}
{% endif %}

{{ content }}
```

Vorab validieren (prüft Syntax und Filternamen ohne Datei-Output):

```bash
npx knap validate template.md
```

## Kombination mit Defuddle (Webseite → Markdown-Notiz)

```bash
npx defuddle parse https://example.com/article --md --json \
  | npx knap render template.md --data - -o tmp/notiz.md
```

## Batch-Generierung (CSV / JSON-Array → viele Notizen)

Immer zuerst mit `--dry-run` prüfen:

```bash
npx knap batch template.md --data articles.csv --output-dir tmp/notes \
  --filename '{{ title | safe_name }}.md' --dry-run
```
