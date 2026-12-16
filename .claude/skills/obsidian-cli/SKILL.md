---
name: obsidian-cli
description: "💎 Interagiert mit einem laufenden Obsidian-Vault über die offizielle Obsidian-CLI (Bases abfragen, Suche, Backlinks, Tags, Plugin-/Theme-Debugging) – unter Beachtung der PKM-Regeln (CLI als reine Leseschicht; Schreiben über verarbeitung.py). Use when: /obsidian-cli, obsidian cli, obsidian base:query, obsidian search, obsidian plugin:reload, obsidian dev:errors."
argument-hint: "💎 Welcher Obsidian-CLI-Befehl oder welche Base-Abfrage soll ausgeführt werden?"
user-invocable: true
disable-model-invocation: false
---

# 💎 Obsidian CLI (`obsidian-cli`)

*(Adaptiert nach [`kepano/obsidian-skills`](https://github.com/kepano/obsidian-skills/tree/main/skills/obsidian-cli) und abgestimmt auf `AGENTS.md`.)*

Nutze die offizielle `obsidian`-CLI, um mit einer laufenden Obsidian-Instanz zu interagieren (Obsidian muss geöffnet sein).

## Verbindliche Regeln für das `PKM`

Laut `AGENTS.md` gilt für unser Team-Brain:
1. **Die CLI ist im `PKM` reine Leseschicht:** Geschrieben wird in den Abläufen ausschließlich über `verarbeitung.py` (und bei Zetteln über `zettelkasten.py`), sonst über das Dateisystem. Verwende `obsidian property:set`, `obsidian create` oder `obsidian append` **nicht** für Notizkarten oder reguläre Vault-Schreibvorgänge im `PKM`.
2. **Schutzregeln:** Frage Dateien unter `8 📂 Archiv/` nur nach Rückfrage und ausdrücklicher Bestätigung über die CLI ab.
3. **Kein Pflicht-Einsatz für Läufe & Nachschlagen:** `verarbeitung.py seitencheck` und `verarbeitung.py index --ohne-zettelkasten` lesen Pfade, Aliase, Status und Summaries direkt per Python – Brain-Läufe und `/brain-nachschlagen` funktionieren daher komplett ohne laufende Obsidian-App. Die CLI dient optional für interaktive Live-Inspektionen, Plugin-Reload (`plugin:reload`) und Debugging (`dev:errors`).

## Bases im `PKM` abfragen (Hauptanwendungsfall)

```bash
# Notizkarten (summary, people, topics) als JSON abfragen
obsidian base:query path="9 ⚙️ System/Verarbeitung/Notizkarten.base" view="Alle" format=json

# Weitere System-Bases im PKM
obsidian vault="PKM" base:query path="9 ⚙️ System/Verarbeitung/Seitenverzeichnis.base" view="Teamwissen (Tageslauf)" format=json
obsidian vault="PKM" base:query path="9 ⚙️ System/Verarbeitung/Seitenverzeichnis.base" view="Kandidaten" format=json
obsidian base:query path="9 ⚙️ System/Verarbeitung/Seitenverzeichnis.base" view="Nach Kategorie" format=json
obsidian base:query path="9 ⚙️ System/Verarbeitung/Vorhaben.base" view="Laufend" format=json
obsidian base:query path="9 ⚙️ System/Verarbeitung/Vorhaben.base" view="Alle nach Stand" format=json
obsidian base:query path="9 ⚙️ System/Verarbeitung/KI-Insights.base" view="Nach Interesse" format=json
```

*Hinweise:*
- `format=json` bevorzugen (`format=md` verliert Gruppierungen wie „Nach Kategorie"). In `json` können Listenfelder (`people`, `topics`) als Text statt als Array zurückkommen.
- Falls mehrere Vaults offen sind, `vault="PKM"` als ersten Parameter voranstellen.
- Für Neuanlagen nicht nur den Exit-Code prüfen: `python3 ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" seitencheck` kontrolliert auch Vault-Pfad und Vollständigkeit gegen die sichtbaren Teamwissen-Dateien. Die semantische Zuordnung anhand der Base bleibt Aufgabe der KI; der Schreibbefehl wiederholt den technischen Check.

## Allgemeine CLI-Syntax

- **Parameter** mit `=`: `obsidian vault="PKM" search query="Praxis-Community" limit=10`
- **Flags** ohne Wert: `total`, `silent`, `--copy`
- **Hilfe:** `obsidian help` zeigt alle verfügbaren Kommandos der installierten Version (Dokumentation: https://help.obsidian.md/cli).

### Lesende Abfragen

```bash
obsidian search query="Suchbegriff" limit=10
obsidian backlinks file="Notizname"
obsidian tags sort=count counts
obsidian tasks todo
```

## Plugin- & Theme-Entwicklung (z. B. für `.obsidian/plugins/`)

Beim Entwickeln oder Prüfen der lokalen Obsidian-Plugins im Vault (`KI-Vorschläge`, `Notiz-Starter`, `Team-Kommentar`, `Fluent Outliner`; Eigenbau-Quellen unter `plugins/`, Verteilung über `scripts/sync_obsidian_plugins.py`):

1. **Plugin neu laden:**
   ```bash
   obsidian plugin:reload id=<plugin-id>
   ```
2. **Fehler & Konsole prüfen:**
   ```bash
   obsidian dev:errors
   obsidian dev:console level=error
   ```
3. **Visuell / DOM prüfen:**
   ```bash
   obsidian dev:screenshot path=tmp/obsidian-check.png
   obsidian dev:dom selector=".workspace-leaf" text
   obsidian dev:css selector=".workspace-leaf" prop=background-color
   ```
