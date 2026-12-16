# Migrations-Prompt für Claude Code / Codex auf dem privaten Mac

Kopiere den folgenden Prompt in eine neue Sitzung von **Claude Code** oder **Codex**, die in diesem Workspace-Ordner gestartet wurde (nachdem `python3 setup.py --vault "<Pfad>"` erfolgreich lief):

---

Ich möchte meinen bestehenden privaten Obsidian-Vault (Pfad steht in `.vault-path`, läuft über Obsidian Sync) an die neue Solo-PKM-Architektur aus `vault-vorlage/` angleichen.

Bitte gehe **schrittweise** vor und verändere in Phase 1 noch **keine einzige Datei** im Vault:

### Phase 1 – Bestandsaufnahme & Plan (nur lesend!)
1. Lies `CLAUDE.md` / `AGENTS.md` in diesem Workspace sowie `vault-vorlage/AGENTS.md`, `vault-vorlage/9 ⚙️ System/Verarbeitung/brain.json` und `vault-vorlage/9 ⚙️ System/Verarbeitung/Kategorien.md`.
2. Analysiere meinen bestehenden Vault (Ordnerstruktur, Dateianzahl, vorhandene `AGENTS.md`, vorhandene alte Skills, Vorlagen, Journals, sensible/private Bereiche, bestehende Präsentationen/Materialien und Wiki-/Wissensnotizen).
3. Erstelle mir einen konkreten, übersichtlichen Migrationsplan mit Vorschlägen zu:
   - **Ziel-Ordnerstruktur (`1`–`5`, `8`, `9`; ohne `6 🤝 Geteilte Ergebnisse` und ohne `7 🗃️ Zettelkasten`)**: Was landet wo, welche Alt-Ordner werden zusammengeführt oder ins `8 📂 Archiv` verschoben?
   - **Passende Wiki-Rubriken unter `3 📖 Wiki/`**: Leite sie aus meinem echten Bestand ab (Ausgangsbasis: `💡 Konzepte & Methoden`, `🛠️ How-tos & Werkzeuge`, `👥 Akteure`, `💎 Fundstücke`, `🌱 Ideen`, `📎 Sonstiges` plus 1–2 zu meinem privaten Bestand passende Rubriken).
   - **Privatsphäre & Schutzzonen in `brain.json`**: Welche Ordner sollen in `geschuetzte_ordner` (z. B. Finanzen, Gesundheit, Verträge, Privates) und wie sollen bestehende Journals auf `type: journal` geschützt werden? Markiert der Vault Privates per Zeichen im Namen (z. B. `🔒`), kommt dieses Zeichen in `geschuetzte_marker`. Schreibt der Nutzer im Wiki selbst und will KI-Änderungen dort nur als Vorschlag, gilt `"wiki_modus": "vorschlag"`.
   - **Alte Skills & alte `AGENTS.md`**: Was davon ist veraltet und kann weg, und gibt es eigene private Workflows/Skills, die wir behalten oder übernehmen sollten?
   - **Alte Eingangs-/Tagesnotizen**: Welche Altquellen markieren wir als bereits erledigt (`verarbeitet_hash`), und welche jüngeren Notizen bleiben bewusst offen für den ersten Testlauf?

Stelle mir alle offenen Entscheidungen gebündelt zur Freigabe.

### Phase 2 – Backup & Umsetzung (erst nach meiner Freigabe!)
1. Lege **vor jeder Änderung** ein vollständiges ZIP-Backup meines gesamten Vaults unter `tmp/backups/pkm-vor-migration-YYYYMMDD-HHMMSS.zip` an und prüfe Dateianzahl + Archiv-Integrität.
2. Übernimm die abgestimmten Dateien aus `vault-vorlage/` (`AGENTS.md`, `🏠 Home.md`, `brain.json`, `Kategorien.md`, `Relevanz.md`, Templates, `.base`-Dateien) und passe sie auf meine bestätigten Wiki-Rubriken und Schutzordner an.
3. Migriere die Ordnerstruktur verlustfrei (keine Inhalte kürzen oder löschen; alte Links möglichst intakt halten).
4. Verifiziere das Ergebnis mit:
   - `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" index`
   - `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" vorab`
   - `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" pruefen`
5. Gib mir am Ende eine knappe Übersicht, was umgezogen wurde, wo das Backup liegt und ob noch 1–2 manuelle Schritte in Obsidian (z. B. Templater-/Notiz-Starter-Konfiguration) sinnvoll sind.
