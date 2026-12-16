# Wartung von `verarbeitung.py`

Das Werkzeug war in zwei Wochen auf über 3.000 Zeilen in einer Datei gewachsen, weil jede neue Regel direkt dort landete. Diese Regeln verhindern, dass es wieder so kommt. Sie gelten für Menschen und KI.

## Wohin gehört neuer Code?

Das Werkzeug besteht aus Modulen in `scripts/`. Jedes Modul darf nur von den Modulen darüber in dieser Tabelle importieren, nie von denen darunter (sonst entstehen Zyklen):

| Modul | Inhalt |
| --- | --- |
| `brain_grundlagen.py` | Konstanten, Pfade, Prüfsummen, Links, CriticMarkup (Vorschläge auf der Seite) |
| `brain_konfig.py` | Optionale Vault-Konfiguration (`9 ⚙️ System/Verarbeitung/brain.json`: Modus `team`\|`solo`, aktive Bereiche, geschützte Typen/Ordner/Abschnitte) |
| `brain_seiten.py` | Frontmatter (`verarbeitet_hash`, `aliases`, `summary`), Menschentext-Erkennung (`menschliche_zeilen`), Dateibestand (`Bestand`), `seitencheck` direkt aus dem Dateibestand |
| `brain_schreibregeln.py` | Schreibrecht und Zonenregeln, Prüfregeln für Teamwissen |
| `brain_lauf.py` | Läufe ohne Git: Hinweis-Sperre (`aktiver_lauf.json`), lokale Vorher-Kopien, `letzter_lauf.json` |
| `brain_auswertung.py` | wörtliche Zitate in Belegen, Berichte, zuletzt bearbeitete Seiten |
| `brain_quellen_bewegung.py` | Quellenregister (`quellenregister.json`), Hash-Abgleich für umbenannte/verschobene & entfernte Eingangsquellen, zonenkonformes `quellen-nachziehen` |
| `brain_visuell.py` | Klassifikation visueller/hybrider Quellen (PPTX, Bilder, PDFs), Einheiten-Hashes (`img:`, `dhash:`, `xml:`, `txt:`), `brain-unit`-Parser & Pflichtvalidierung (`Bildbeschreibung` + `Text & Struktur`) |
| `brain_pruefen.py` | Befunde, Hinweise, Pflegefakten, offene Dateianhänge (inkl. `eingebunden_in`-Kontext und `nachbarn_im_ordner`) |
| `verarbeitung.py` | Befehle (`befehl_…`), Kommandozeile und Einstiegspunkt |

`verarbeitung.py` stellt alle Namen der Module weiter bereit (`from brain_… import *`), weil `import_sync.py`, `webimport_import.py`, `datei_zu_markdown.py`, Tests und `SKILL.md` darauf zugreifen. Neue Funktionen kommen in das Modul, in dem sie fachlich hingehören, nie ans Ende von `verarbeitung.py`.

Ein neuer Befehl braucht zwei Stellen: die Funktion `befehl_…` und ihren Eintrag in `baue_parser` (`neuer_befehl(…)` mit `lambda vault, a: …`). `main` wird nicht angefasst. Gemeinsame Optionen kommen aus `json_option` und `insights_option`.

Wächst ein Modul über etwa 600 Zeilen, wird ein fachlich abgeschlossener Teil in ein neues `brain_….py` ausgelagert (Präfix `brain_`, damit der Name nicht mit Modulen anderer Skills kollidiert, die ebenfalls im Suchpfad liegen).

## Grenzen (`test_struktur.py`)

- Überwacht die Skriptordner von `brain-eingang-verarbeiten`, `brain-webimport-import` (`webimport_browser.py` → `webimport_extraktion.py` → `webimport_import.py`) und `brain-fundstueck` (`web_import.py`).
- Eine Funktion hat höchstens 80 Zeilen. Längere Funktionen werden in Schritte zerlegt.
- Ein Modul hat höchstens 800 Zeilen.
- Die Ausnahmen in `test_struktur.py` dürfen nur schrumpfen. Wird eine Funktion kürzer, senkt der Test selbst den Eintrag oder verlangt seine Streichung. Die Grenze anzuheben ist keine Lösung.

## Tests patchen

Jedes Modul ruft seine eigene Bindung eines Namens auf. Ein `mock.patch("verarbeitung.lies")` wirkt deshalb nur auf Aufrufe aus `verarbeitung.py`. Für Namen, die mehrere Module nutzen, gibt es `patch_ueberall(name, …)` in `testwerkzeug.py`.

## Wohin gehört ein neuer Test?

Die Testdateien folgen den Themen der Module; `testwerkzeug.py` enthält die gemeinsamen Vault-Fixtures (`LeererVaultTest`, `VaultTest`, `GitHilfe`) und die Beispielpfade (`DAILY`, `WIKI`, `TECHNIK` …).

| Datei | Prüft |
| --- | --- |
| `test_grundlagen.py` | Links, Unicode-Namen, CriticMarkup, Herkunftsvermerk-Format |
| `test_befehle.py` | `scan`, `vorab`, Vorlagen-Schutz, Ruhezeit, `dateien`, `schreiben`, `erledigt`, `check` |
| `test_lauf.py` | Läufe ohne Git, Hinweis-Sperre (`aktiver_lauf.json`), Vorher-Kopien, Sync-Konfliktkopien |
| `test_schreibregeln.py` | Schreibrechte, Prüfregeln für Teamwissen, Eingang und Insights, Seitenverzeichnis vor Neuanlage |
| `test_pruefen.py` | `pruefen`, `pflege`, Formhinweise |
| `test_auswertung.py` | `zuletzt`, `zitate`, `bericht` |
| `test_bereiche.py` | Vorhaben und Wiki werden als Teamwissen gleich behandelt; Vorlagen-Einstellungen |
| `test_begleitdateien.py`, `test_import_sync.py`, `test_konvertierung_sandbox.py`, `test_eml_zu_markdown.py`, `test_visuell.py` | Begleitdateien, Import, Dateiumwandlung, visuelle/hybride Verarbeitung & Einheiten-Hashing |
| `test_struktur.py` | Größengrenzen und Übergänge (auch für die Testdateien: höchstens 800 Zeilen) |

## Übergänge brauchen ein Ablaufdatum

Kompatibilitätscode für ältere Formate oder Layouts (etwa das frühere `2 📚 Teamwissen/` oder der Klammervermerk `(Notiz, 10.11.2026)`) bleibt sonst für immer. Jeder solche Code trägt einen Kommentar:

```python
# ÜBERGANG bis 2026-12-31: liest das alte Format X; danach entfernen
```

`test_struktur.py` schlägt fehl, sobald ein Datum überschritten ist. Dann wird der Code entfernt oder das Datum mit Begründung im Protokoll verlängert.

## Vor jeder Änderung

- Neue Tests nur bei kritischen Invarianten (Schreibschutz, Sandbox, Sperren/Datenverlust, echte Regressionen; max. 1–3 Fälle in bestehenden Dateien) – kein Test-Overhead für Kleinkram (siehe `.github/copilot-instructions.md`).
- Während der Arbeit gezielt nur die betroffene Testdatei starten; den vollen Lauf (`python3 -m unittest discover -s ".claude/skills/brain-eingang-verarbeiten/scripts" -p "test_*.py"`) höchstens einmal vor dem Commit prüfen.
- `Funktionsweise.html` und Protokolleintrag in `9 ⚙️ System/PKM-Dokumentation/` nur nachziehen, wenn sich Regeln, Zonen oder Bedienung für Menschen ändern; für reine Code-/Interna-Fixes reichen Code, gezielter Test (wo nötig), ggf. `SKILL.md`/`WARTUNG.md` und ein sprechender Commit mit `Offen:`/`Verworfen:` (siehe `.github/copilot-instructions.md`).
