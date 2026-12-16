---
type: changelog
created: "<ISO-Zeitstempel>"
updated:
  - "[[YYYY-MM-DD]]"
zeitraum: YYYY-MM
summary: "<ein Satz: was dieser Monat gepflegt, gebündelt und erkannt hat>"
---
# YYYY-MM Monatsbericht

## Für euch
Punkte je mit Link: Synthesen und Insights zur Bestätigung, mögliche Doppelungen, Vorschläge älter als ein Monat, Verbesserungen am Brain – mit Namen, wenn eine Person gemeint ist. Bestehende Punkte erhalten und neue dedupliziert ergänzen, kein starres Fünf-Punkte-Limit.

## Rückblick
Was der Monat gezeigt hat, mit Links auf die Wochenberichte.

## Was sich geändert hat
### YYYY-MM-DD HH:MM Pflege und Aufräumen
**Bilanz:** 40 Seiten geprüft · 7 Vorschläge · 2 mögliche Doppelungen · offene Vorschläge: 15
- **Vorschlag** [[Seite]] – was und warum
- **mögliche Doppelung:** [[Seite]] und [[Seite]] – warum
### YYYY-MM-DD HH:MM KI-Insights (Monat)
**Bilanz:** 2 Synthesen neu · 1 aktualisiert · 1 Karte neu · 3 Vermutungen ohne neuen Beleg seit drei Monaten
- **neu** [[Synthese]] – was und warum

## Technik
Lauf-Kennung (`lauf`), Ausführender (`autor`), Ergebnis von `pruefen` und `zitate` über den ganzen Bestand (nur was tatsächlich gelaufen ist), Einschätzung der KI getrennt davon.
Rückgängig machen: über Obsidians *Dateiwiederherstellung* (`file-recovery`, 3-Minuten-Snapshots) oder die Obsidian Sync-Versionshistorie der betroffenen Seite.

%%
Vorlage ohne Templater: gleicher Aufbau wie der [[9 ⚙️ System/Templates/Wochenbericht|Wochenbericht]], mit `zeitraum: YYYY-MM`. Pfad: `verarbeitung.py bericht --monat`.
Die Pflegebilanz bleibt hier; vollständige Empfehlungen und die Kandidatenliste stehen zusätzlich im Wochenbericht unter „Für euch“. Insights überschreiben weder diese Bilanz noch vorhandene Berichtspunkte.
%%
