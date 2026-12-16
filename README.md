# Privates PKM – Starter- & Migrationspaket (macOS)

Dieses eigenständige Paket bringt dein privates Obsidian-PKM (mit **Obsidian Sync**) auf den aktuellen Stand der Solo-PKM-Architektur – komplett ohne fremde oder dienstliche Inhalte, optimiert für **Claude Code** und **Codex** unter **macOS**.

## Was steckt drin?

- **23 Skills** unter `.claude/skills/` (per `setup.py` auch nach `.agents/skills/` für Codex verlinkt):
  - **7 PKM-Kern-Skills** inkl. kompletter Datei- und Markdown-Sidecar-Verarbeitung (`verarbeitung.py`, `datei_zu_markdown.py`, `visuell_zu_markdown.py`, `eml_zu_markdown.py`, `konvertierung_sandbox.py`, `import_sync.py`, `web_import.py`, `references/dateianhaenge.md`): `brain-erfassen`, `brain-fundstueck`, `brain-chat-sichern`, `brain-nachschlagen`, `brain-eingang-verarbeiten`, `brain-pflege-und-aufraeumen`, `brain-ki-insights-generieren`
  - **6 Obsidian-Skills:** `obsidian-markdown`, `obsidian-bases`, `json-canvas`, `obsidian-cli`, `defuddle`, `knap`
  - **6 Alltags- & Denk-Skills:** `humanizer`, `grill-me`, `roast-me`, `i-have-adhd`, `caveman`, `andrej-karpathy-skills`
  - **4 Visualisierungs-Skills:** `mermaid`, `drawio`, `excalidraw`, `i-need-slides`
- **3 Eigenbau-Obsidian-Plugins** unter `plugins/`:
  - `ki-vorschlaege` (CriticMarkup-Vorschläge im Arbeitsraum per Klick annehmen/ablehnen)
  - `notiz-starter` (konfigurierbare Buttons für Vorlagen über Templater)
  - `team-kommentar` (schlanker Solo-Kommentar `> [!kommentar] TT.MM.JJJJ HH:mm`)
- **Vault-Vorlage** unter `vault-vorlage/`:
  - `AGENTS.md`, `🏠 Home.md`
  - `9 ⚙️ System/Verarbeitung/brain.json` (Solo-Modus, `geteilt: false`, Journal-Schutz `type: journal`, privater Schutzordner, On-Demand-Sidecars für `📊 Präsentationen` & `📚 Material`, schnelle Notiz-Backups)
  - `9 ⚙️ System/Verarbeitung/Kategorien.md` & `Relevanz.md` + **9 Obsidian-Bases** (`.base`)
  - **18 Solo-Vorlagen** unter `9 ⚙️ System/Templates/`
- **`setup.py`** für die 1-Schritt-Einrichtung auf dem Mac + **`MIGRATION-PROMPT.md`** für die geführte Umstellung deines bestehenden privaten Vaults.

## Einrichtung auf dem privaten Mac (5 Minuten)

1. **Paket entpacken** an deinen Wunschort für Code/Werkzeuge (außerhalb des Obsidian-Vaults, damit `.venv` und `tmp/backups/` nicht über Obsidian Sync laufen – z. B. `~/Dev/PKM`).
2. **Terminal im entpackten Ordner öffnen** und `setup.py` mit dem Pfad zu deinem privaten Obsidian-Vault ausführen:
   ```sh
   python3 setup.py --vault "/Pfad/zu/deinem/Obsidian-Vault"
   ```
   *(Legt `.venv` an, installiert `requirements.txt`, schreibt `.vault-path`, verlinkt `.agents/skills` → `.claude/skills` und kopiert die 3 Plugins nach `<vault>/.obsidian/plugins/`.)*
3. **Obsidian einmal neu laden** (*Cmd+R*) und unter *Einstellungen → Community-Plugins* die drei Plugins (`KI-Vorschläge`, `Notiz-Starter`, `Team-Kommentar`) bei Bedarf aktivieren.
4. **Migration mit Claude Code oder Codex starten:**
   - Öffne diesen Workspace-Ordner (`~/Dev/PKM`) in **Claude Code** oder **Codex**.
   - Kopiere den Start-Prompt aus **`MIGRATION-PROMPT.md`** in den Chat.
   - Der Agent macht zuerst ein vollständiges Backup deines Vaults, analysiert deine bestehende Struktur + alten Skills, schlägt dir passende Wiki-Rubriken und Schutzordner vor und migriert erst nach deiner Freigabe.

## Wichtig bei Obsidian Sync

- **Code, `.venv`, Skills und `tmp/backups/` liegen bewusst in diesem separaten Workspace** – so belastet nichts dein Obsidian-Sync-Kontingent.
- **Keine Symlinks im Vault nötig** (du startest Claude Code / Codex immer in diesem Workspace-Ordner).
- In `vault-vorlage/9 ⚙️ System/Verarbeitung/brain.json` ist `"backup_nur_notizen": true` gesetzt, sodass `verarbeitung.py lauf-start` blitzschnelle Notiz-Backups unter `tmp/backups/` erzeugt.
