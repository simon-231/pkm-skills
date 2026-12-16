# Privates PKM – Arbeitsanweisung für KI-Agenten (Claude Code)

Dieser Code-Workspace betreibt das persönliche Wissens- und Arbeitssystem (PKM) im Obsidian-Vault (Pfad in `.vault-path` bzw. Umgebungsvariable `PKM_VAULT`).

## Verbindliche Grundregeln

1. **Vor jeder Arbeit im Vault `AGENTS.md` im Vault vollständig lesen.** Dort stehen alle Zonen-, Privatsphäre- und Schreibregeln.
2. **Eiserne Schreibregel im Vault:** Nutze niemals `Edit`, `Write` oder Shell-Umleitungen direkt auf Dateien im Vault. Jeder Schreibzugriff läuft über `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" schreiben …` bzw. `erledigt …` (Zwischendateien für `--von` liegen ausschließlich in `tmp/` außerhalb des Vaults).
3. **Kein Lauf ohne ausdrücklichen Auftrag.** Erfassen, Chat-Sicherung und Nachschlagen verändern keine anderen Seiten.
4. **Privatsphäre & Schutzzonen (`9 ⚙️ System/Verarbeitung/brain.json`):**
   - `type: journal`, konfigurierte `geschuetzte_ordner` / `geschuetzte_abschnitte` und Namen mit einem `geschuetzte_marker` (z. B. `🔒`) werden von allen Standard-Läufen, Suchen und Index-Aufrufen automatisch ausgeschlossen.
   - `8 📂 Archiv/` bleibt ohne ausdrückliche Bestätigung (`--freigabe`) unangetastet.
5. **Datei- & Sidecar-Verarbeitung:** PDFs, Office-Dateien, E-Mails und Bilder werden über `datei_zu_markdown.py`, `visuell_zu_markdown.py` und `eml_zu_markdown.py` (mit `konvertierung_sandbox.py` unter macOS) als Begleitnotizen `… (Inhalt).md` verarbeitet. In `📊 Präsentationen/` und `📚 Material/` entstehen Sidecars ausschließlich **on-demand** bei konkretem Bedarf.
6. **Sprache & Faktentreue:** Deutsch mit echten Umlauten (`ä`, `ö`, `ü`, `ß`), nichts erfinden, Quellen mit Datum/Wikilink belegen.

## Skills

Alle 23 Skills liegen unter `.claude/skills/` (und per Symlink unter `.agents/skills/`):

- **PKM-Kern & Dateiverarbeitung:** `brain-erfassen`, `brain-fundstueck`, `brain-chat-sichern`, `brain-nachschlagen`, `brain-eingang-verarbeiten` (inkl. `verarbeitung.py`, `datei_zu_markdown.py`, `visuell_zu_markdown.py`, `eml_zu_markdown.py`, `konvertierung_sandbox.py`, `import_sync.py`), `brain-pflege-und-aufraeumen`, `brain-ki-insights-generieren`
- **Obsidian:** `obsidian-markdown`, `obsidian-bases`, `json-canvas`, `obsidian-cli`, `defuddle`, `knap`
- **Denken & Text:** `humanizer`, `grill-me`, `roast-me`, `i-have-adhd`, `caveman`, `andrej-karpathy-skills`
- **Visualisierung:** `mermaid`, `drawio`, `excalidraw`, `i-need-slides`
