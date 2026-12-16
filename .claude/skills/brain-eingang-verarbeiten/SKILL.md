---
name: brain-eingang-verarbeiten
description: "Regelmäßiger oder manueller Lauf im PKM auf ausdrücklichen Auftrag: prüft zuerst rein lesend per `vorab`, ob Neues vorliegt (stiller Sofort-Exit ohne Backup/Wochenbericht bei Nullrunden), und verarbeitet neue/geänderte Quellen aus 1 📥 Eingang und 2 🔄 Importe ins 3 📖 Wiki (inkl. 🎯 Unsere Themen) sowie sparsame CriticMarkup-Impulse im 4 🛠️ Arbeitsraum. Deutet nichts (das macht /brain-ki-insights-generieren). Use when: /brain-eingang-verarbeiten, Eingang verarbeiten, einsortieren, Tageslauf, einarbeiten. Kein Lauf ohne Auftrag."
argument-hint: "Optional: Zeitraum oder Ordner (z. B. 'Verarbeite alles Neue' oder 'Verarbeite den 3. bis 7.11.2026')"
user-invocable: true
disable-model-invocation: false
---

# Eingang verarbeiten (`/brain-eingang-verarbeiten`)

**Eiserne Schreibregel im Vault:** Wende **niemals** `edit`, `create`, `apply_patch` oder Shell-Umleitungen direkt auf Dateien im Vault an. Jeder Schreibzugriff im Vault läuft ausnahmslos über `verarbeitung.py schreiben` oder `erledigt` (Zwischendateien für `--von` liegen ausschließlich in `tmp/` außerhalb des Vaults).

**Grenzen & Befehlsstil:**
- Beschreiben, nicht deuten. `5 📤 KI-Outputs/💡 KI-Insights` sowie in `9 ⚙️ System/Verarbeitung/brain.json` konfigurierte `geschuetzte_ordner`, `geschuetzte_marker` (Datei- oder Ordnernamen mit einem Zeichen wie `🔒`), `geschuetzte_typen` (z. B. `type: journal`) und `geschuetzte_abschnitte` werden weder gelesen noch ins Wiki übernommen (`verarbeitung.py` schließt sie automatisch aus); `6 🤝 Geteilte Ergebnisse` wird im Tageslauf nie beschrieben. Mit `"wiki_modus": "vorschlag"` in `brain.json` gilt im Wiki dieselbe Regel wie im Arbeitsraum: bestehender Text nur als CriticMarkup-Vorschlag, neue Seiten mit `seitenstatus: vorschlag` und Quellenbeleg (Standard `direkt`: im Wiki direkt mit Beleg).
- Befehle immer ausgeschrieben und einzeln aufrufen (macOS: `.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" …`, Windows: `.venv\Scripts\python.exe …`), ohne Shell-Variablen (`$V`), `$(…)`, Schleifen oder Inline-Skripte. Der Vault-Pfad wird automatisch über `.vault-path` bzw. `PKM_VAULT` aufgelöst.

## Sandbox (für Import und Dateiwiedergabe)

Dokument- und Bildkonvertierungen laufen unter macOS zwingend über `konvertierung_sandbox.py` (`sandbox-exec`: kein Netzwerk, keine Vault-Schreibzugriffe, keine Eltern-Zugangsdaten, Timeout 120 s; für `visuell_zu_markdown.py` ist Schreibzugriff ausschließlich auf den jeweiligen Arbeitsordner unter `tmp/` erlaubt, nur der reine Zwischenexport `.pptx → PDF` läuft über eine Kopie in `tmp/` via `Microsoft PowerPoint.app`). **Startet die Sandbox nicht** („Sandbox … nicht verfügbar“), Nutzer mit Risikohinweis (volle lokale Rechte) fragen und erst nach ausdrücklicher Einzel-Zustimmung mit `--lokal-erlauben` wiederholen (`import_sync.py`, `datei_zu_markdown.py`, `visuell_zu_markdown.py`). Scheitert die Konvertierung **in** der Sandbox, gibt es keinen lokalen Rückfall und keinen Direktaufruf von `markitdown`.

## Ablauf

### 0. Rein lesender Vorab-Check (Fast-Exit bei Leerlauf)

Führe **vor** `AGENTS.md`, `seitencheck` und `lauf-start` als allerersten Schritt den rein lesenden Schnellcheck aus (bei Zeitraum/Ordner im Auftrag mit `--von`/`--bis` bzw. `--ordner`):

```sh
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" vorab
```

- **`Ergebnis: KEIN_LAUF_NOETIG`:** Sofort beenden! `vorab` hat dabei auch alle konfigurierten `.import-sources` rein lesend auf neue/geänderte Quelldateien (> 60 Min. Import-Ruhezeit, ohne bytegleiche `- Kopie`/`(1)`-Duplikate, ohne PDF-Export-Zwillinge neben gleichnamiger `.pptx` und ohne `Archiv`-/`Alte Konzepte`-Unterordner) geprüft. Kein `AGENTS.md` lesen, kein `seitencheck`, kein `lauf-start` (schont die 15 ZIP-Backups und vermeidet Sync-Sperren), kein Eintrag im Wochenbericht. Gerade noch bearbeitete Dateien (`in_bearbeitung`, letzte Änderung < 15 Min. im Eingang bzw. < 60 Min. in Importquellen), leere Vorlagen ohne Inhalt (`unfertig_leer`), zurückgestellte Notizen (`verarbeiten: nein`) und unveränderte Importquellen lösen keinen Lauf aus. Antworte in einem knappen Satz („Vorab-Check: kein Lauf nötig.“; ggf. mit Hinweis auf Dateien < 15 Min. in Bearbeitung).
- **`Ergebnis: AKTIVER_LAUF` (Exit 4):** Sofort stoppen und melden (siehe „Abbruch“).
- **`Ergebnis: IMPORT_PRUEFEN`:** Nur wenn `vorab` tatsächlich neue oder geänderte Quelldateien in `.import-sources` erkannt hat, Vorschau prüfen (`import_sync.py --alle`) und bei erwartbaren `NEU`-/`GEÄNDERT`-Dateien mit `--apply` synchronisieren (`import_sync.py` übernimmt bei reinen Ordner-Verschiebungen `VERSCHOBEN` bestehende Notizkarten und `verarbeitet_hash` automatisch; Sonderfälle: `.claude/skills/import_sync.py`; Fehler für die Bilanz merken). Danach `vorab --ohne-importcheck` aufrufen: lautet das Ergebnis nun `KEIN_LAUF_NOETIG`, ebenfalls sofort still beenden.

### 1. Lauf starten & Umfang erfassen (nur bei `LAUF_STARTEN`)

1. Lies jetzt `AGENTS.md` im Vault vollständig (Einordnung bei Unsicherheit: `Funktionsweise.html#wohin`, Vorlagen unter `9 ⚙️ System/Templates/`).
2. Führe `lauf-start` aus (legt lokales ZIP-Backup unter `tmp/backups/` und `aktiver_lauf.json` an; **Lauf-ID merken**), danach `bericht` (Wochenbericht-Pfad) und `scan --json` (liefert offene Quellen, `quellen_bewegungen` für umbenannte/entfernte Eingangsquellen, `nachbarn_im_ordner` sowie `dateianhaenge` samt `eingebunden_in`-Kontext). Meldet `scan` verschobene Eingangsquellen (`quellen_bewegungen.verschoben` nicht leer), ziehe deren Verweise und Begleitnotizen sofort vorab per `quellen-nachziehen --apply` zonenkonform nach (Wiki & Begleitnotizen direkt, Arbeitsraum als CriticMarkup; entfernte Quellen mit offenen Verweisen nicht löschen, sondern unter „Für euch“ nennen).
3. Führe **einmalig** `seitencheck --kompakt` aus und lies die vollständige Liste (wird sie abgeschnitten, mit `view_range` komplett lesen – Stichwortsuche ersetzt das Lesen nicht; Voll-JSON inkl. Begleitnotizen bei Bedarf über `seitencheck`).
4. **Gesamten offenen Eingang im Zusammenhang verarbeiten:** Sichte zuerst alle offenen Quellen des Laufs gemeinsam, statt Datei für Datei isoliert abzuarbeiten – so erkennst du parallele Mitschriften mehrerer Autoren zum selben Termin, Themenordner, verlinkte Vorläufer und eingebettete Screenshots/PDFs sofort als zusammengehörig. Nur bei Abbruchgründen, echten Quellenwidersprüchen oder Rückfragen nach `AGENTS.md` Regel 2 stoppen.

### 2. Eingangsdateien & gemeinsames Lesen

- **1. Offene Markdown-Notizen (+ relevante `nachbarn_im_ordner`) zuerst lesen:** Lies zuerst alle verarbeitungsreifen `.md`-Einträge aus `scan`, damit du den Gesprächskontext vor der Anhang-Umwandlung kennst. Prüfe auch `nachbarn_im_ordner` (bereits früher am Tag verarbeitete Notizen/Decks im selben Ordner) sowie verlinkte Vorläufer und lies sie bei gleichem Termin/Thema als Kontext mit (nicht erneut `erledigt` setzen!). Dateien in `in_bearbeitung` (< 15 Min.), `unfertig_leer` (leere Vorlagen) und `zurueckgestellt` (`verarbeiten: nein`) nie lesen, beschreiben oder `erledigt` setzen (`--ruhezeit 0` nur auf ausdrücklichen Wunsch; leere Vorlagen bleiben immer ausgenommen).
- **2. Offene `dateianhaenge` (> 0) oder Importe mit `konvertierung: vision_offen`:** Lies [references/dateianhaenge.md](./references/dateianhaenge.md). Wandle **zuerst Dokumente (PDF/PPTX/DOCX)** und **danach eingebettete Bilder** (in Obsidian standardmäßig unter `./Anhänge/`) anhand von `eingebunden_in` (`quelle` + `kontext` aus `scan --json`) sowie bereits gelesener Notizen und Decks um (`datei_zu_markdown.py` für Textdokumente, `visuell_zu_markdown.py` + parallele Vision-Subagenten à ≤ 5 Bilder für PPTX, Bilder und bild-/folienlastige PDFs). Danach erneut `scan` aufrufen und die fertigen Begleitnotizen mitlesen. (Liegen weder `dateianhaenge` noch `vision_offen`-Importe vor, diese Referenzdatei nicht laden.)
- **Große Mengen (ab ~30 Quellen):** In Paketen mit Leser-Subagenten arbeiten – Pakete nach Tages-/Themenordnern schneiden, nie mitten durch denselben Ordner oder Termin (max. 3 Dateien > 20 KB oder 8 kleinere je Paket; abschnittsweise je ≤ 100 Zeilen per `view_range` bis Dateiende lesen und „Zeilen gesamt / gelesen bis“ melden; Überblick über `tmp/` mitgeben und danach löschen). Aussagen aus Subagent-Entwürfen erst nach eigener Prüfung der Originalstelle übernehmen.

### 3. Notizkarte & Einarbeiten ins Teamwissen

1. **Notizkarten konsistent in 1 Aufruf je Quelle setzen (`schreiben … --offen`):** `summary` (1–2 Sätze), `people`, `topics` (bei zusammengehörigen Mitschriften einheitlich benennen) und `updated` (heute ergänzen) in **einem** Aufruf per wiederholbarem `--ersetze`/`--durch` schreiben (nicht erst `summary` und in einer zweiten Runde `updated`; bei offenen `vision_offen`-Importen zuerst Schritt 2 `visuell_zu_markdown.py … --als-import` abschließen und danach die Notizkarte setzen); bei KI-Zusammenstellungen ohne Originalprotokoll `herkunft: ki`; Blockanker ` ^lesbare-id` nur wo nötig. `--offen` lässt `verarbeitet_hash` noch weg, bis Schritt 4 abgeschlossen ist. `author` und Quelltext nie ändern (Importtexte schreibt allein `import_sync.py`).
2. **Gemeinsamer Themenabgleich & Fundliste:** Alle offenen Quellen gemeinsam gegen den `seitencheck`-Überblick abgleichen und eine konsolidierte Fundliste führen (`direkt im Wiki` | `neue Wiki-/Ideenseite` | `CriticMarkup im Arbeitsraum` | `nur Quelle/Tagesgeschäft` | `bewusst offen`). Komplementäre Punkte mehrerer Mitschreibender zusammenführen, statt nur eine Notiz zu übernehmen; nichts Heikles (Konflikte, Engpässe, Kritik, Abweichungen zwischen Mitschriften) weglassen, sondern sachlich mit Beleg aufnehmen und unter „Für euch“ nennen.
3. **`3 📖 Wiki/` (Rubriken gemäß `<Vault>/9 ⚙️ System/Verarbeitung/Kategorien.md`, inkl. `🌱 Ideen/` – 100 % Direkt-Modus):**
   - Alle belegten Fakten, Zahlen, Statusstände, chronologischen Entwicklungen (`## 🗓️ Entwicklung <Jahr>` unter `🎯 Unsere Themen/`) und unbeschlossenen Ideen (`3 📖 Wiki/🌱 Ideen/`, `type: idee`, Vorlage `Idee`) gehören hierhin.
   - **Immer direkt schreiben, ändern und löschen – 0 % CriticMarkup im Wiki!** (Ausnahme: `"wiki_modus": "vorschlag"` in `brain.json` – dann gilt im Wiki die Arbeitsraum-Regel: bestehender Text nur als CriticMarkup, neue Seiten mit `seitenstatus: vorschlag`, jede Ergänzung mit Beleg.) **Schwerpunkt statt Streuung:** Einen Fund genau einmal ausführlich auf der fachlichen Hauptseite darstellen; anderswo (insbesondere auf Personen-/Akteursseiten bloßer Gesprächsteilnehmer) höchstens einen knappen Verweissatz setzen oder ganz weglassen, statt Meeting-Protokolle auf alle Beteiligten zu verteilen.
   - **Einfache, lokale Quellennennung & normale Wikilinks (ohne Durchzähl- oder Pfadzwang):** Zusammenhängende Sätze (auch über mehrere Absätze) tragen am Ende des Gedankengangs einen kompakten Quellen-Wikilink **`[[Quelldatei|↗]]`** (oder bei datierten Quellen `[[2026-11-17 Titel|17.11.]]`; kein Durchnummerieren `¹…²⁷` über die Seite nötig, `#Abschnitt` nur wo hilfreich). Belegen mehrere Quellen denselben Punkt, beide setzen (`[[Quelle A|↗]] [[Quelle B|↗]]`), Details aus einem Anhang/Screenshot direkt mit dessen Begleitnotiz belegen. Andere Wiki-/Arbeitsraum-Seiten im Fließtext einfach als normale Obsidian-Wikilinks **`[[Seitenname]]`** (bzw. `[[Seitenname|Anzeigetext]]`) verlinken – keine relativen `../`-Pfade nötig!
   - **Enzyklopädischer Stil & Umgang mit Unsicherheit:** Gegenstand ins Subjekt, Quelle in den Kurzbeleg (keine Sätze wie *„Die Ausgabe KW22 beschreibt …“*). Ist eine Zuordnung, Zahl, Zeitangabe oder Verbindung **unsicher, vorläufig oder noch unbeschlossen**, formuliere diese Unsicherheit **direkt erkennbar im Satz** (z. B. *„Laut Entwurf vom 17.11.2026 noch offen: …“*, *„Stand 09/2026 (Entwurf): …“*, *„Idee, noch nicht beschlossen: …“*) mit Kurzbeleg – **niemals** als CriticMarkup! Echte Quellenwidersprüche oder völlig Unbelegtes unter „Für euch“ im Wochenbericht melden.
   - Menschliche `> [!kommentar]`-Blöcke sind im Wiki unantastbar (nie durch die KI ändern oder löschen).
   - **Externe Webquellen (`2 🔄 Importe/Web/`, `import_art: web`, `herkunft: extern`):** Der Haupttext von Wiki-Fachseiten bleibt 100 % internes Team- und eigenes Wissen. Aussagen aus externen Webartikeln stehen auf bestehenden Fachseiten ausschließlich am Seitenende unter **`## 🌐 Externe Impulse`** (vor `## Siehe auch`, technisch geprüft): **1–2 Sätze (1 Bullet) mit Absender/Jahr sind der Normalfall**, bei für das Thema besonders ergiebigen Quellen darf der Block dort auch etwas ausführlicher sein. Reine Webartikel lösen **keine** neuen Fachseiten außerhalb von `💎 Fundstücke/` und **keine** CriticMarkup-Vorschläge im `4 🛠️ Arbeitsraum/` aus.
4. **`4 🛠️ Arbeitsraum/` (100 % Ordnerschutz):** Bestehende Team-Seiten **nie direkt** ändern (Exit 5; nur unbestätigte eigene KI-Entwürfe mit `seitenstatus: vorschlag` dürfen direkt weiterbearbeitet werden) und keine Meeting-Chronik anhängen. Nur bei echten Ziel-, Beschluss-, Schritt- oder Kernannahmeänderungen sparsamen CriticMarkup-Vorschlag setzen (`{~~alt~>neu~~}{>>Quelle: [[…]]<<}` bzw. `{++…++}{>>Quelle: [[…]]<<}`; bei neuen Abschnitten trennende Leerzeilen **innerhalb** `{++…\n\n++}` halten).
5. **Neuanlage & Rückverweis:** Ergänzen vor Neuanlegen. Nur wenn wirklich eine neue Seite angelegt wird, unmittelbar davor `seitencheck --kompakt` prüfen und die passende Vorlage unter `9 ⚙️ System/Templates/` lesen. Im **`3 📖 Wiki/`** (inkl. `🌱 Ideen/`) schreibt die KI neue belegte Seiten immer direkt **ohne `seitenstatus`** (bei `wiki_modus: vorschlag` mit `seitenstatus: vorschlag`) (mit `summary`, `aliases: []`, Akteure mit `art`, Ideen mit `type: idee` und `vorhaben`). Reicht die Substanz für eine eigene Wiki-Seite noch nicht, keine dünne Hülle anlegen, sondern auf der übergeordneten Seite miterwähnen. Im **`4 🛠️ Arbeitsraum/`** tragen neue KI-Seiten `seitenstatus: vorschlag`, `summary` und `aliases: []`. Rückverweis (`[[Neue Seite]]`) auf der passendsten bestehenden Seite setzen (im Wiki direkt, im Arbeitsraum als CriticMarkup). Vorhandenes Frontmatter bestehender Seiten nie ändern; nie CriticMarkup im Frontmatter.

| Sonderfall | Regel |
| --- | --- |
| KI-Chat (`type: ai-chat`) | Nur Positionen, Entscheidungen und vom Autor bestätigte Ergebnisse belegen Fakten/Ideen; „Offene KI-Impulse (unbestätigt)“ nicht ins Wiki übernehmen |
| KI-Recherche (`herkunft: ki`) | Belegt selbst nichts: per Volltextsuche Originale in Eingang/Importen suchen und Seite daraus bauen; fehlen Originale, Import unter „Für euch“ vorschlagen |
| Externe Webquelle (`herkunft: extern` / `import_art: web`) | Nur Notizkarte + auf passenden bestehenden Wiki-Seiten unter `## 🌐 Externe Impulse` (1–2 Sätze Standard, mehr bei hoher Ergiebigkeit); nie im Haupttext, keine neuen Fachseiten, 0 Vorschläge im `4 🛠️ Arbeitsraum/` |
| Historischer Nachimport (`source_stand` deutlich älter als bestehender Wiki-Stand) | Notizkarte setzen; auf Wiki-Seiten nur fehlende Strukturfakten/Meilensteine datiert unter `## 🗓️ Entwicklung <Jahr>` ergänzen (sofern nicht durch neuere Quellen abgedeckt) – niemals `🔎 Aktueller Fokus` mit überholten Ständen überschreiben |
| Operative Tagesabsprache | Terminanbahnung, Einzelversand, Kurz-Orga ohne neuen Sachstand bleibt allein über die Notizkarte (`summary`) im Eingang |
| Umbenannte / entfernte Quelle (`quellen_bewegungen`) | Eindeutige Verschiebungen (1:1-Hash-Match) per `quellen-nachziehen --apply` nachziehen (Wiki & Begleitnotiz direkt, Arbeitsraum – und bei `wiki_modus: vorschlag` auch Wiki – als CriticMarkup); ersatzlos entfernte Quellen (`quelle_entfernt`) nie auf der Wissensseite löschen, sondern unter „Für euch“ im Wochenbericht melden |
| Offene Frage / Aufgabe / Widerspruch / `konfliktkopie` | Nichts auf der Seite bzw. Konfliktkopie nie überschreiben – Punkt unter „Für euch“ im Wochenbericht |

### 4. Prüfen & Abschließen

1. **Prüfen:** `pruefen` ausführen. Wurden in diesem Lauf Seiten in `3 📖 Wiki/` oder `4 🛠️ Arbeitsraum/` geändert oder neu angelegt, gezielt `zitate "<GeänderteSeite1>" …` für genau diese Seiten aufrufen (ohne geänderte Teamwissen-Seiten `zitate` überspringen). Neue/geänderte Aussagen sachlich gegen die Originalstelle prüfen.
2. **Quellen abschließen:** `erledigt "<Pfad1>" "<Pfad2>" …` für alle vollständig gelesenen Quellen in einem Stapelaufruf ausführen (setzt den 16-stelligen Fließtext-`verarbeitet_hash`).
3. **Wochenbericht ergänzen:** `updated` im Frontmatter um heute ergänzen und Abschnitt `### YYYY-MM-DD HH:MM Eingang verarbeiten` (Vorlage `Wochenbericht`, per `schreiben`) mit Bilanzzeile („gelesen: n von m“, „offene Vorschläge: n“ aus `pruefen`), `#### Direkt ergänzt` und neuen `- **für euch?** [[Seite]] – ein Satz`-Punkten eintragen. Hat eine gelesene Quelle keine Teamwissen-Änderung ergeben, Grund knapp nennen. **Kein Duplikat-Spam:** Dieselben Lauf-Hinweise nicht gleichzeitig oben unter `## Für euch` und im Lauf-Abschnitt doppelt ausformulieren; bereits unter `## Für euch` stehende offene Punkte, Dateien in Bearbeitung (< 15 Min.), leere Vorlagen (`unfertig_leer`), zurückgestellte `verarbeiten: nein`-Notizen und fehlende `Importquellen` nicht erneut als „für euch?“ eintragen.
4. **Lauf beenden:** `scan --kurz` und `lauf-ende --lauf "<ID>"` ausführen, temporäre Dateien in `tmp/` aufräumen, knapp berichten.

## Abbruch

- **`vorab` / `lauf-start` Exit 4** (anderer Lauf aktiv): abbrechen, im Team klären. Nie `--force`, außer `individual-instructions.md` erlaubt es ausdrücklich für eine verwaiste Sperre desselben Rechners (> 30 Min., kein Prozess).
- **`lauf-ende` Exit 4** (fremde Lauf-ID über Sync aufgetaucht): sofort stoppen und melden.
- **`schreiben` Exit 3** (Konflikt): Datei neu lesen, anpassen. **Exit 5:** Im `4 🛠️ Arbeitsraum/` als CriticMarkup-Vorschlag schreiben; im `3 📖 Wiki/` fehlenden Quellenbeleg (`[[Quelle|↗]]`) ergänzen und direkt ohne CriticMarkup und ohne `seitenstatus` schreiben (bei `wiki_modus: vorschlag` wie im Arbeitsraum) (`> [!kommentar]`-Blöcke nie antasten).
- **`seitencheck` fehlgeschlagen:** sofort abbrechen, nichts schreiben, kein `erledigt`, nicht mit `--freigabe` umgehen.
- Nach gestartetem `lauf-start`: kein `lauf-ende` ohne Abschnitt im Wochenbericht.

## Kurzreferenz (`verarbeitung.py`)

Architektur & Größengrenzen bei Codeänderungen: [WARTUNG.md](./WARTUNG.md).

```sh
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" vorab
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" vorab --ohne-importcheck
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" lauf-start
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" bericht
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" seitencheck --kompakt
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" scan
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" quellen-nachziehen --apply
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" dateien "<Ordner>" --alle
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" schreiben "<Pfad>" --offen --ersetze="<alt1>" --durch="<neu1>" --ersetze="<alt2>" --durch="<neu2>"
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" schreiben "<Pfad>" --von "tmp/<datei>.md"
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" erledigt "<Pfad1>" "<Pfad2>"
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" pruefen
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" zitate "<GeänderteSeite>"
.venv/bin/python ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" lauf-ende --lauf "<ID>"
```

Kleine Änderungen (Notizkarte, Satz, Link, Wochenbericht-Abschnitt) immer mit `--ersetze`/`--durch` schreiben (mehrzeilige Strings als echte mehrzeilige `"..."`-Argumente übergeben – **nie** ANSI-C-Quoting `$'...\n...'` verwenden!), `--von "tmp/…"` nur für neue oder weitgehend neue Seiten (wie Begleitnotizen; `rm "tmp/…"` immer erst **nach** abgeschlossenem `schreiben` ausführen, nie parallel im selben Turn!). Exit-Codes: `0` ok · `1` Befund · `2` Fehler/keine Rechte · `3` Konflikt · `4` aktiver Lauf · `5` nur als Vorschlag.

