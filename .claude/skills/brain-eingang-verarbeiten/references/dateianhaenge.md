# Eingangsdateien & Begleitnotizen (`dateianhaenge`)

Nur lesen und anwenden, wenn `vorab` oder `scan` offene `dateianhaenge` (> 0) meldet. Im Tageslauf werden ausschließlich Dateien aus `1 📥 Eingang/` umgewandelt (Dateien im Teamwissen übernimmt `/brain-pflege-und-aufraeumen`).

## 1. Statuswerte aus `scan`

Alle `dateianhaenge` im gewählten Umfang beachten, auch ohne verknüpften Markdown-Eintrag:
- `fehlt`: Begleitnotiz zum angegebenen Zielpfad neu erstellen (`schreiben --neu --offen`).
- `geaendert`: aus dem geänderten Original aktualisieren (`schreiben --offen`), vorhandene Notizkarten und eigene Ergänzungen erhalten.
- `ohne_hash`: ältere Begleitnotiz vollständig mit dem Original abgleichen, bevor ihr `source_hash` ergänzt wird.
- `ungueltiger_hash` oder `konflikt`: nichts überschreiben, Befund unter „Für euch“ im Wochenbericht nennen.
- `transkript` (`.vtt`): **keine** Begleitnotiz anlegen – eigene Meeting-Notiz nach `/brain-erfassen` mit knapper Zusammenfassung und möglichst vollständigem, chronologischem Gesprächsverlauf mit Sprecherzuordnung, ohne Zeitmarken; danach `.vtt` löschen (`AGENTS.md`, Regel 8).
- Nicht unterstützte Formate: mit Pfad und Grund im Bericht nennen, nicht als verarbeitet ausgeben. `.env`-Dateien, Schlüssel und Zertifikate werden nie geöffnet.

Das Ziel nennt `scan --json`: normalerweise `<Name> (Inhalt).md`; teilen sich mehrere Dateien im selben Ordner den Stamm, trägt das Ziel die Originalendung (z. B. `Vortrag.pdf (Inhalt).md` und `Vortrag.pptx (Inhalt).md`).

**Reihenfolge & Einbettungs-Kontext (`eingebunden_in`, lokaler Unterordner `./Anhänge`):**
- Obsidian legt eingefügte Anhänge und Screenshots in allen Profilen (`.obsidian`, `.obsidian-*`) im lokalen Unterordner `./Anhänge` ab; ihre Begleitnotizen entstehen direkt daneben in `Anhänge/<Name> (Inhalt).md`.
- Lies zuerst die offenen `.md`-Notizen und wandle **immer zuerst Dokumente (`.pdf`, `.pptx`, `.docx`, `.xlsx`) und danach Einzelbilder/Screenshots** um.
- `scan --json` liefert zu jedem Eintrag in `dateianhaenge` das Feld `eingebunden_in` mit `quelle` (einbettende Notiz) und `kontext` (Überschrift + umgebende Stichpunkte). Übernimm bei eingebetteten Anhängen immer `**Eingebunden in:** [[<Dateiname der einbettenden Notiz>]]` direkt unter `**Original:**` (bei mehreren Notizen alle verlinken) und gib diesen Gesprächskontext den Vision-Subagenten zur Einordnung mit.
- Zeigt ein eingebettetes `Pasted image` / Bildschirmfoto 1:1 eine Folie oder Seite eines mitgelieferten PDF-/PPTX-Decks, verankere in der Begleitnotiz zusätzlich `**Entspricht:** [[<Deck-Begleitnotiz>#Folie N]]`: `**Bildbeschreibung:**` und `**Text & Struktur:**` bleiben erhalten (Pflichtvalidierung), benennen bei deckungsgleichen Folien gezielt den gezeigten Ausschnitt und verweisen für Details auf die Deck-Begleitnotiz.

## 2. Weiche: Textdokumente vs. Visuelle & Hybride Quellen (PPTX, Bilder, PDFs)

| Dateityp | Werkzeug | Ergebnis (`konvertierung:`) |
| --- | --- | --- |
| `.docx`, `.xlsx`, `.eml`, `.msg`, `.txt`, `.csv`, `.html`, `.htm` | `datei_zu_markdown.py --begleitnotiz` | `markitdown` / `xlsx` / `eml` |
| `.pptx`, alle Rasterbilder (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.bmp`, `.tif`, `.tiff`) sowie `.pdf` (automatische Seitenprüfung in `sandbox-exec` via `pypdfium2`) | `visuell_zu_markdown.py plan` (+ Vision-Subagenten → `zusammenbauen`) | `vision` / `hybrid` / `pdfium` (bei reinen Fließtext-PDFs) |

### 2a. Text- und Tabellendokumente (`datei_zu_markdown.py`)

```sh
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/datei_zu_markdown.py" "<Quelldatei>" --erwartet "<SHA-256 aus scan --json>" --begleitnotiz -o "tmp/<stamm>-begleitnotiz.md"
```

- Läuft isoliert in `konvertierung_sandbox.py`, löst Vault-relative Pfade direkt aus `scan --json` automatisch über `.vault-path` auf und prüft den SHA-256 vor und nach der Umwandlung. EML (`eml_zu_markdown.py`, optional `--anhaenge-nach tmp/<ordner>`) und XLSX (Zellinhalte/Formeln plus gespeicherte Ergebniswerte) nutzen ihre Spezialkonverter; MSG-Anhänge werden nicht übernommen.
- Lies `tmp/<stamm>-begleitnotiz.md` vollständig, ergänze `summary` (sowie ggf. `people`, `topics`, `**Eingebunden in:** [[…]]`, `## Kurzfassung`) – nichts hinzuerfinden.
- Vor dem Schreiben erneut `scan --json` prüfen, dann per `verarbeitung.py schreiben "<Ziel>" --neu --offen --von "tmp/<stamm>-begleitnotiz.md"` (ohne `--neu` bei Update) speichern und `tmp/<stamm>-begleitnotiz.md` löschen.

### 2b. Präsentationen (`.pptx`), Bilder & PDFs (`visuell_zu_markdown.py` mit Einheiten-Hashes)

`visuell_zu_markdown.py` prüft PDFs lokal seitenweise (Querformat, Scan `< 80` Zeichen, Bildfläche `≥ 15 %` oder `≥ 25` Vektorformen bei `< 1.500` Zeichen → `art: vision`, sonst `art: text`; ausgeblendete PPTX-Folien `show="0"` werden übersprungen), berechnet verschiebungssichere Einheiten-Hashes (`img:<16-hex>` mit maskiertem Seitenzahl-/Auto-Datums-Eck rechts unten, `dhash:<16-hex>` + Wortabdeckungs-Prüfung für plattformübergreifende PDF-/PPTX-Exporte + bei `.pptx` rauschbereinigtes `xml:<16-hex>` inkl. Medien & Speaker Notes) und übernimmt unveränderte `<!-- brain-unit: … -->`-Blöcke sowohl aus der bestehenden Begleitnotiz als auch vault-weit aus anderen bereits ausgewerteten Decks automatisch (inkl. Umnummerierung `### Folie X:`, Erhalt von Blockankern `^…` und `**Entspricht:**`-Zeilen sowie Herabstufung innerer `#`–`###`-Überschriften auf `####`+).

1. **Planen & offene Einheiten rendern** (`<Quelldatei>` und `--bestehend` akzeptieren Vault-relative Pfade direkt aus `scan --json`):
   ```sh
   .venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/visuell_zu_markdown.py" plan "<Quelldatei>" --erwartet "<SHA-256 aus scan --json>" --bestehend "<Vorhandene Begleitnotiz falls geaendert>" --begleitnotiz -o "tmp/visuell-<slug>"
   ```
   *(Soll eine alte Begleitnotiz ohne `brain-unit`-Hashes einmalig komplett neu ausgewertet werden: `--neu-auswerten` ergänzen.)*
2. **Sofort fertig (`"fertig_ohne_vision": true`):** Handelt es sich um ein reines Text-PDF oder wurden in einer Präsentation nur Folien verschoben/gelöscht, liegt `tmp/visuell-<slug>/ergebnis.md` direkt fertig vor (**0 Vision-Aufrufe**). Weiter bei Schritt 5.
3. **Offene Bilder in ≤ 5er-Paketen parallel auswerten (`claude-haiku-5.5`, `high`):** `visuell_zu_markdown.py plan` erzeugt für jedes Paket automatisch `tmp/visuell-<slug>/paket-<K>-prompt.md` inkl. **extrahiertem Textlayer als Rechtschreib-Anker** (`modell_empfehlung: "claude-haiku-5.5"`, `reasoning_empfehlung: "high"`). Starte für jedes Paket aus `subagent_pakete` (nie mehr als **5 PNGs je Subagent** wegen des 10-Bilder-Kontextlimits!) parallel einen Subagenten mit `model: "claude-haiku-5.5"` und `reasoning_effort: "high"`. Übergib im `task`-Prompt immer die **absoluten** Pfade `prompt_datei` und `antwort_datei` aus `subagent_pakete` (nie relative `tmp/…`-Pfade, da `view`/`create` absolute Pfade verlangen!), damit der Subagent alle `unit-XX.png` in **einem** parallelen `view`-Schritt liest und `paket-<K>.md` im ersten Durchlauf schreibt:
   - `**Bildbeschreibung:**` 2–3 prägnante Sätze **nur zu Bedeutungsträgern** (Diagrammtyp, Wirkungslogik/Pfeile, Farbcodierung, eingebettete Screenshots – **keine** Corporate-Design-Deko wie Firmen-Logo, Zierlinien oder „weißer Hintergrund“).
   - `**Text & Struktur:**` Wortgetreuer Text in sauberer `####`-Hierarchie am Zeilenanfang (ohne Titel-Dopplung und ohne Standard-Fußzeilen `– Intern –`): exakte Schreibweisen & `[sic]`-Tippfehler aus dem Textlayer-Anker übernehmen, bei Roadmaps/Gantts/Matrizen Zeitspannen & Koordinaten je Punkt explizit zuordnen (`[Balken: Q3–Q4/2026, ◆ Ende Q4/2026]`), Status-Icons/Harvey-Balls direkt auflösen (`[Status: ● Läuft]`) und Haftnotizen/Post-its/WIP-Stempel als Blockquote (`> **[Haftnotiz / Kommentar]:** …`) absetzen.
4. **Zusammenbauen & validieren:** Baue die Begleitnotiz direkt aus den Markdown-Paketdateien zusammen (vorhandene PPTX-Vortragsnotizen hängt das Skript automatisch an):
   ```sh
   .venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/visuell_zu_markdown.py" zusammenbauen "tmp/visuell-<slug>/auftrag.json" --antworten "tmp/visuell-<slug>/paket-1.md" "tmp/visuell-<slug>/paket-2.md"
   ```
5. **Speichern & aufräumen:** Lies `tmp/visuell-<slug>/ergebnis.md`, ergänze `summary` (und ggf. `people`, `topics`, `**Eingebunden in:** [[…]]`, `## Kurzfassung`), prüfe `scan --json` auf unveränderten Original-Hash, schreibe mit `verarbeitung.py schreiben "<Ziel>" --neu --offen --von "tmp/visuell-<slug>/ergebnis.md"` (ohne `--neu` bei Update) und lösche `tmp/visuell-<slug>/`.

### 2c. Offene visuelle Importe (`2 🔄 Importe/` mit `konvertierung: vision_offen`)

Hat `import_sync.py --apply` für eine neue oder geänderte `.pptx`, ein Bild oder ein visuelles `.pdf` `konvertierung: vision_offen` gesetzt (`erledigt` sperrt solche Quellen bis zum Abschluss), führe dieselben Schritte 1–4 mit der Originaldatei aus dem Quellordner (`source_path`) und `--bestehend "<Importdatei im Vault>"` (ohne `--begleitnotiz`) aus und schreibe das Ergebnis atomar zurück:

```sh
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/visuell_zu_markdown.py" zusammenbauen "tmp/visuell-<slug>/auftrag.json" --antworten "tmp/visuell-<slug>/paket-1.md" --als-import "<Pfad zur Importdatei im Vault>"
```

*(Bei offenen importierten Seiten unter `2 🔄 Importe/Import/` mit `import_art: webimport` und `konvertierung: vision_offen`: falls kein `tmp/visuell-sp-…/auftrag.json` mehr vorliegt, `webimport_import.py abrufen --apply --mit-bildern "<source_url>"` ausführen, die erzeugten Vision-Pakete auswerten und mit `webimport_import.py zusammenbauen` abschließen.)*

Die fertige Begleitnotiz bzw. Importdatei (`--als-import` aktualisiert `aktiver_lauf.json` automatisch) im selben Lauf mit Notizkarte (`schreiben --offen`, ggf. `herkunft: ki`) versehen, wie jede andere Quelle ins Wiki einarbeiten und mit `erledigt` abschließen. Originaldateien nie verändern und nie an `erledigt` übergeben; Original und Begleitnotiz zählen in der Bilanz als **eine** Quelle.

## 3. Pflichtfelder & Format der Begleitnotiz (`type: resource`)

`datei_zu_markdown.py --begleitnotiz` und `visuell_zu_markdown.py` setzen diese Felder automatisch:
- Kein `seitenstatus` (auch nicht im Teamwissen – 1:1-Umwandlung ohne Freigabepflicht).
- `original: "[[<Dateiname mit Endung>]]"` im Frontmatter plus `**Original:** [[<Dateiname mit Endung>]]` im Text (`pruefen` kontrolliert beides).
- `source_hash: "<64-stelliger SHA-256 aus scan --json>"` und `konvertierung: vision | hybrid | pdfium | markitdown | xlsx | eml`.
- `dateiart`: `.pptx` → `powerpoint`, `.docx` → `word`, `.pdf` → `pdf`, `.eml`/`.msg` → `email`; bei Bildern, XLSX, Importen und Sonstigem weglassen.
- In `## Wiedergabe` stehen vor jeder visuellen/hybriden Einheit die unsichtbaren Einheiten-Kommentare `<!-- brain-unit: N | art: vision|text | hash: … -->` bis `<!-- /brain-wiedergabe -->` – diese Kommentare nie manuell löschen, da sie bei späteren Datei-Updates die Neuauswertung unveränderter Folien/Seiten ersparen.
