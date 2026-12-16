---
name: brain-pflege-und-aufraeumen
description: "Monatlicher oder gezielter Pflegelauf im PKM auf ausdrücklichen Auftrag: prüft Teamwissen auf Nutzen, Verlinkung, Überschneidungen, Form und fehlende Metadaten, pflegt 3 📖 Wiki/ (inkl. 🌱 Ideen/) direkt ohne CriticMarkup, schützt 4 🛠️ Arbeitsraum/ per CriticMarkup, erzeugt fehlende Begleitnotizen (Sidecars) und bündelt Strukturentscheidungen mit klarer Empfehlung. Auch rein lesender Probelauf. Use when: /brain-pflege-und-aufraeumen, Pflege, aufräumen, Lint, Teamwissen pflegen, Vorhaben archivieren, Sidecar, Begleitnotiz zu Dateien im Teamwissen. Kein Lauf ohne Auftrag."
argument-hint: "Optional: Monat, Bereich oder Vorhaben (z. B. 'Probelauf', 'Monat 2026-11' oder '3 📖 Wiki')"
user-invocable: true
disable-model-invocation: true
---

# Pflege und Aufräumen (`/brain-pflege-und-aufraeumen`)

**Eiserne Schreib- & Ausführungsregeln:**
- Lies `AGENTS.md` im Vault (Pfad automatisch über `.vault-path` / `PKM_VAULT`). Nur auf ausdrücklichen Auftrag (vor größeren Seitenumbenennungen kurz im Team abstimmen, damit Obsidian Sync synchronisiert ist).
- **Niemals** `edit`, `create`, `apply_patch` oder Shell-Umleitungen direkt im Vault nutzen – ausnahmslos `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" schreiben …` (Windows: `.venv\Scripts\python.exe …`) mit ausgeschriebenem Skriptpfad ohne Shell-Variablen (`$V`), `$(…)`, Schleifen oder Inline-Python aufrufen.
- Zwischendateien für `--von` ausschließlich in `tmp/` des Repos ablegen (nie `/tmp`) und einzeln per `rm tmp/<datei>` löschen. Dokument-/Bildkonvertierungen laufen zwingend über die Sandbox (`datei_zu_markdown.py` / `visuell_zu_markdown.py`, nie `markitdown` direkt).
- `1 📥 Eingang/` und `2 🔄 Importe/` nie bereinigen, kürzen, verschieben oder löschen; `5 📤 KI-Outputs/💡 KI-Insights`, `7 🗃️ Zettelkasten/` und `8 📂 Archiv/` bleiben ausgeschlossen; `6 🤝 Geteilte Ergebnisse/` wird im Lauf nur geprüft (`geteilt_unsauber`), nie ungefragt beschrieben.

## Zonenprinzip in der Pflege

- **`3 📖 Wiki/` (7 Rubriken inkl. `🎯 Unsere Themen/`, `💎 Fundstücke/` und `🌱 Ideen/`) → 100 % Direkt-Modus (0 % CriticMarkup):** Inhaltliche Aktualisierungen, Form-/Linkkorrekturen, Rückverweise (`[[Seitenname]]`) und Gliederungsumbauten setzt du im Wiki **direkt ohne CriticMarkup** um (Quellen als Kurzbeleg `[[Quelle|↗]]` bzw. `[[Quelle|17.11.]]`; Unsicherheiten erkennbar im Satz formulieren, z. B. *„Stand 11/2026 noch offen: …“*). Im Wiki gibt es **keinen** `seitenstatus` (`pruefen` meldet `wiki_seitenstatus`). Geschützt bleiben im Wiki allein menschliche `> [!kommentar]`-Blöcke (unantastbar).
- **`4 🛠️ Arbeitsraum/` → 100 % Ordnerschutz (CriticMarkup):** Bestehende Team-Seiten nie direkt ändern (nur noch unbestätigte eigene KI-Entwürfe mit `seitenstatus: vorschlag` dürfen direkt weiterbearbeitet werden). Freie Arbeitsnotizen, Varianten, offene Fragen und To-dos sind im Arbeitsraum ausdrücklich gewollt – kein Wiki-Formzwang und keine ungefragten Unterseiten wegen des Umfangs!

## Ablauf

Bei ausdrücklich bestelltem **Probelauf** ausschließlich den Abschnitt „Rein lesender Probelauf“ ausführen.

1. **Starten:** Zuerst `seitencheck --kompakt` (bei Fehler sofort abbrechen, nichts schreiben). Dann `lauf-start` (Lauf-ID merken; verwaiste eigene Sperre > 30 Min. nach `individual-instructions.md` lösen), `bericht --monat`, `bericht` und `scan --kurz` (sind Quellen im Eingang offen oder Konfliktkopien vorhanden, Eingangslauf bzw. Konfliktbereinigung empfehlen und `check`-Veraltet-Prüfung überspringen).
2. **Überblick & Lesen:** `pflege --json` und `pruefen` ausführen. Namen, Aliase und Summaries auf Überschneidungen prüfen und die betroffenen Wissensseiten vollständig lesen, um Nutzen und Übersichtlichkeit qualitativ zu beurteilen (keine starren Wort- oder Beleggrenzen).
3. **Direkt pflegen vs. zur Entscheidung stellen:**

   | Befund | Aktion |
   | --- | --- |
   | **Verwaiste Seite** (`verwaist: true` in `pflege --json`) | Nutzen prüfen: wertvolle Seite → passenden Rückverweis `[[Seitenname]]` im `3 📖 Wiki/` **direkt** ergänzen (im `4 🛠️ Arbeitsraum/` als CriticMarkup); sonst Zusammenführen oder Archivieren unter „Für euch“ empfehlen |
   | **Veraltete Aussage** (`check` meldet geänderte Quellen bei sauberem `scan`, max. Top-10-Seiten) | Im `3 📖 Wiki/` Aussage **direkt** anhand der Originalquelle aktualisieren (Unsicheres im Satz kenntlich machen, echte Widersprüche unter „Für euch“); im `4 🛠️ Arbeitsraum/` als CriticMarkup |
   | **Falsches Zitat** (`zitate`) | Im `3 📖 Wiki/` **direkt** anhand der Originalquelle korrigieren; im `4 🛠️ Arbeitsraum/` als CriticMarkup |
   | **Form- & Linkmängel im `3 📖 Wiki/`** (lose „Stand“-Liste statt Sachabschnitte; offene Fragen/`#frage`/„Offen“; rohe Quellpfade mit `/` oder `#` ohne Kurz-Alias `[[Quelle\|↗]]`; externe Webquellen im Haupttext statt unter `## 🌐 Externe Impulse`; fehlende Querverweise; verschobene Eingangsquellen `quelle_verschoben` → `quellen-nachziehen --apply`) | Im `3 📖 Wiki/` **direkt** bereinigen bzw. umbauen (`quellen-nachziehen --apply` zieht den `4 🛠️ Arbeitsraum/` als CriticMarkup mit); herausgelöste noch offene Fragen sowie ersatzlos entfernte Quellen (`quelle_entfernt`) unter „Für euch“ im Wochenbericht sichern |
   | **Widerspruch `🎯 Unsere Themen/` ↔ `4 🛠️ Arbeitsraum/`** | Aktuellen Beschluss-/Arbeitsstand im `4 🛠️ Arbeitsraum/` als maßgeblich betrachten; im Wiki **direkt** angleichen (mit Kurzbeleg) oder bei Unklarheit unter „Für euch“ nennen |
   | **Erwähnt, aber ohne eigene Seite** (auch aus `herkunft: ki` nach Volltextsuche in Eingang/Importen) | **Ergänzen vor Neuanlegen!** Nur bei klarem eigenem Nutzen + Originalbeleg nach erneutem `seitencheck --kompakt` im `3 📖 Wiki/` **direkt ohne `seitenstatus`** (`summary`, `aliases: []`) anlegen; bei dünner Basis keine Hülle anlegen, sondern auf der Hauptseite miterwähnen; fehlen Originale → Importvorschlag unter „Für euch“ |
   | **Datei ohne/mit veraltetem Sidecar** (`.pdf`, `.docx`, `.pptx`, `.eml`, Bild in `3 📖 Wiki/` oder `4 🛠️ Arbeitsraum/`) | `<Dateiname ohne Endung> (Inhalt).md` per Sandbox-Werkzeug und `schreiben --neu` (bzw. Update) direkt neben der Datei anlegen (siehe unten) |
   | **Fehlende Pflichtmetadaten** (`summary`/`aliases`), **`wiki_seitenstatus`** (unerlaubter `seitenstatus` im Wiki), **Überschneidungen/Dünnes/Aufgeblähtes**, **falscher Wiki-Ordner**, **abgeschlossenes Vorhaben**, **`konfliktkopie`** oder **`geteilt_unsauber`** | Nicht eigenmächtig verschieben, zusammenführen, löschen oder Frontmatter überschreiben → mit Zielseite und Begründung unter „Für euch“ aufführen (und im interaktiven Lauf gebündelt per `ask_user` zur Direkt-Umsetzung anbieten) |

4. **Abschließen & Entscheiden:**
   - `pruefen` und (für geänderte Seiten) `zitate "<Seite1>" …` ausführen.
   - Monatsbericht um `### YYYY-MM-DD HH:MM Pflege und Aufräumen` (1 Bilanzzeile inkl. „offene Vorschläge: n“) und Wochenbericht um `#### Direkt ergänzt` sowie neue, deduplizierte „Für euch“-Empfehlungen ergänzen; `lauf-ende --lauf "<ID>"` ausführen und `tmp/` aufräumen.
   - **Interaktiver Abschluss (Klartext-Workflow):** Liegen entscheidungsreife Aufräum-Punkte vor (z. B. Seiten zusammenführen, fehlende `summary`/`aliases` setzen, Alt-`seitenstatus` bereinigen), biete sie am Ende **einmal gebündelt** mit 2–3 konkreten Optionen und `⭐ Empfehlung` über `ask_user` an und setze bestätigte Punkte direkt mit `--freigabe "<bestätigte Aktion>"` um.

## Rein lesender Probelauf

Nur auf ausdrücklichen Auftrag: `seitencheck --kompakt`, `pflege --json`, Seiten lesen und beurteilen, `pruefen` und `zitate`. Ergebnis knapp und scannbar im Chat (Werkzeugfakten getrennt von konkreten Empfehlungen samt `⭐ Empfehlung`). **Kein** `lauf-start`, `lauf-ende`, `schreiben` oder Berichts-Eintrag.

## Zusammenführen nach ausdrücklicher Bestätigung

Nur für bestätigte Seiten: Inhalt im `3 📖 Wiki/` direkt in die Zielseite einarbeiten, eingehende Teamwissen-Links auf `[[Neu|Alt]]` umstellen und den alten Namen als Alias der Zielseite eintragen (`schreiben --freigabe "<bestätigte Aktion>"`). Anker gesondert prüfen; Verweise aus `1 📥 Eingang/` und `2 🔄 Importe/` nie umschreiben. Alte Datei nur nach ausdrücklicher Einzelbestätigung löschen; Verschieben nach `8 📂 Archiv/` übernimmt ein Mensch.

## Markdown-Sidecars für Dateien im Teamwissen

Dateien, die direkt in aktiven Arbeitsordnern unter `3 📖 Wiki/` oder `4 🛠️ Arbeitsraum/` liegen, erhalten hier ihre Begleitnotiz. **Ausnahme (On-Demand-Sammlungen):** Dateien unter `📊 Präsentationen/`, `📚 Material/` (bzw. `on_demand_ordner` in `brain.json`) stehen bereits im `seitenindex.txt`, erhalten im Pflegelauf aber **keine** automatischen Sidecars (Sidecars dort nur gezielt bei konkretem Nutzungsauftrag anlegen; bereits vorhandene Sidecars bei geänderter Quelldatei aktualisieren):

1. **Finden:** `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" dateien "4 🛠️ Arbeitsraum" "3 📖 Wiki" --alle --ohne-on-demand` (prüft `.pdf`, `.docx`, `.pptx`, `.eml` und Rasterbilder außerhalb von On-Demand-Sammlungen gegen `<Name> (Inhalt).md` + `source_hash`).
2. **Umwandeln (Sandbox):** Nach [../brain-eingang-verarbeiten/references/dateianhaenge.md](../brain-eingang-verarbeiten/references/dateianhaenge.md) – `.docx`/`.eml` via `datei_zu_markdown.py --begleitnotiz`, `.pptx`/`.pdf`/Bilder via `visuell_zu_markdown.py plan --begleitnotiz` (bei Updates mit `--bestehend`) + parallele Vision-Subagenten (`claude-haiku-5.5`, `reasoning_effort: "high"`, ≤ 5 Bilder/Paket) + `visuell_zu_markdown.py zusammenbauen`. Secrets bleiben gesperrt.
3. **Schreiben:** Vor Neuanlage `seitencheck --kompakt` prüfen, dann `<Dateiname ohne Endung> (Inhalt).md` ohne `seitenstatus` (`type: resource`, `original`, `konvertierung`) per `verarbeitung.py schreiben` anlegen/aktualisieren und im Bericht nennen.

