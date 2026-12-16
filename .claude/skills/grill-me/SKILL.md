---
name: grill-me
description: "🔥 Nimmt dich in ein strukturiertes Kreuzverhör zu einem Plan, Design, Konzept oder Vorhaben: baut einen Entscheidungsbaum (Design Tree) auf, stellt Runde für Runde alle aktuell klärbaren Fragen (Frontier) jeweils mit einer klaren Empfehlung und hört erst auf, wenn keine blinden Annahmen mehr übrig sind. Use when: /grill-me, grill me, grill mich, nimm mich ins Kreuzverhör, hinterfrage meinen Plan, löchere mich mit Fragen, stress-test my plan."
argument-hint: "🔥 Worüber soll ich dich ins Kreuzverhör nehmen? (Plan, Architektur, Konzept, Entscheidung)"
user-invocable: true
disable-model-invocation: false
metadata:
  quelle: https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling (Grundlage); Prüfkategorien und laufende Entscheidungsliste nach lokale Erweiterung
  quelle-stand: "4a9b270 (2026-10-31)"
  anpassung: "Der interne Vorlage plan-discuss wurde nicht übernommen, nur die fünf Prüfkategorien und das laufende Mitschreiben von Entscheidungen."
---

# 🔥 grill-me – Strukturiertes Kreuzverhör für Pläne & Konzepte

*(Adaptiert nach [`mattpocock/skills`](https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling) für dieses Repository.)*

Nimm den Nutzer unerbittlich, aber konstruktiv ins Kreuzverhör, bis ihr ein vollständig geteiltes Verständnis erreicht habt. Modelliere das Vorhaben gedanklich als **Entscheidungsbaum (Design Tree)**: Jede Grundsatzentscheidung verzweigt in Folgeentscheidungen, die von ihr abhängen.

## Ablauf in Runden (Frontier-Prinzip)

Arbeite den Entscheidungsbaum in **Runden** ab:

1. **Frontier bestimmen:** Die **Frontier** umfasst alle Entscheidungen, deren Voraussetzungen bereits geklärt sind – also genau die Fragen, die du *jetzt* stellen kannst, ohne Antworten raten zu müssen, die du noch nicht gehört hast.
2. **Ganze Frontier auf einmal fragen:** Stelle alle Fragen der aktuellen Frontier in einer gemeinsamen Runde. Nummeriere jede Frage (`Q1`, `Q2`, …) und gib zu jeder Frage deine **konkrete Empfehlung** an. Warte danach auf die Antworten des Nutzers, bevor du in die nächste Runde gehst.
   - *(Hinweis für VS Code: Wenn es nur 1–3 kompakte Entscheidungen sind, kannst du ergänzend das `ask_user`-Tool mit vorausgefülltem `default` nutzen; bei komplexeren Architektur-/Konzeptfragen nutze das untenstehende Markdown-Format, damit der Nutzer einfach mit „Ja zu Q1, bei Q2 lieber B" antworten kann.)*
3. **Auf „Ja" optimieren:** Formuliere jede Frage und Empfehlung so, dass ein kurzes „Ja" oder „Passt" des Nutzers deine empfohlene Antwort direkt übernimmt.
4. **Baum fortschreiben:** Jede Antwortrunde verändert den Baum: Geklärte Entscheidungen verschieben die Frontier nach außen und schalten Folgefragen frei. Berechne die neue Frontier und stelle die nächste Runde. Eine Frage, deren Sinn noch von einer offenen Frage dieser Runde abhängt, gehört zwingend in eine *spätere* Runde.

## Format einer Fragerunde

```markdown
❓ **Q1** – **<Kurztitel der Entscheidung>**: <Frage und Kontext; gerne mit 2–3 klaren Optionen und ihren Trade-offs>

➡️ **Empfehlung:** <Deine empfohlene Wahl + 1 Satz Begründung>

---

❓ **Q2** – **<Kurztitel der Entscheidung>**: <Frage und Kontext>

➡️ **Empfehlung:** <Deine empfohlene Wahl + 1 Satz Begründung>
```

## Fakten suchen vs. Entscheidungen erfragen

- **Fakten ermitteln ist dein Job, niemals der des Nutzers:** Wenn eine Frontier-Frage von einer Tatsache abhängt, die bereits im Repository, im `PKM` oder in den Tools steht, schlage sie selbst nach (bzw. nutze einen Subagenten mit frischem Kontextfenster). Frage den Nutzer niemals nach Dingen, die du selbst im Bestand nachsehen kannst (beachte dabei die Schutzregeln aus der `AGENTS.md` des Vaults, etwa gesperrte Archiv- und Privatbereiche).
- **Nicht blockieren:** Wenn eine Recherche im Hintergrund läuft, ist sie eine noch ungeklärte Voraussetzung – halte nur die Fragen zurück, die direkt davon abhängen, und stelle den Rest der Frontier sofort.
- **Entscheidungen gehören dem Nutzer:** Lege jede echte Richtungs-, Scope- oder Abwägungsfrage offen vor und warte auf die Antwort.

## Prüfkategorien für die Frontier

Gehe bei der Auswahl der Fragen systematisch diese Kategorien durch, damit nichts Wichtiges ungefragt bleibt. Nicht jede Runde braucht jede Kategorie.

- **Begriffe:** Unscharfe oder doppelt belegte Begriffe benennen und einen eindeutigen vorschlagen. Verwenden Plan und Bestand (Brain, Code, Wiki) für dieselbe Sache unterschiedliche Wörter, lass die Nutzerin oder den Nutzer für dieses Vorhaben eines wählen.
- **Regeln und Randfälle:** Mit konkreten Grenzfällen testen („Was passiert, wenn X leer ist?", „Kann Y ohne Z existieren?", „Was, wenn A vor B geschieht?").
- **Annahmen:** Unausgesprochenes sichtbar machen („Du nimmst an, dass X immer gilt – was bricht, wenn nicht?").
- **Widersprüche:** Aussagen des Plans gegeneinander und gegen den Bestand prüfen; Konflikte offenlegen.
- **Vollständigkeit:** Lücken suchen: Fehlerfall, Zeitüberschreitung, Betroffene, vorhandene Daten, Verantwortliche.

## Entscheidungen mitführen

Sobald eine Entscheidung oder ein Begriff feststeht, halte sie in einer laufenden Liste **Entscheidungen** fest (eine Zeile je Entscheidung, mit Begründung) und zeige sie zu Beginn jeder weiteren Runde kurz. Die Liste steht im Chat; in eine Datei schreibst du sie nur auf Wunsch (Zwischenstände nach `tmp/` im Code-Workspace außerhalb des Vaults, Ergebnisse auf Bestellung an den Ort, den die `AGENTS.md` des Vaults für KI-Ausarbeitungen vorsieht).

## Abschluss (Exit-Kriterium)

Die Session ist erst beendet, wenn die **Frontier leer** ist: Jeder Ast des Entscheidungsbaums wurde besucht, nichts Wichtiges wurde stillschweigend angenommen.

Dieser Abschluss fasst die Entscheidungsliste zusammen und nennt offene Fragen sowie sinnvolle nächste Schritte (z. B. `/roast-me` mit Struktur-Check).

Setze den Plan **erst dann** in Code, Text oder Dateien um, wenn der Nutzer bestätigt, dass ihr ein gemeinsames Verständnis erreicht habt (oder fasse das Ergebnis am Ende kompakt als abgestimmte Spezifikation / Entscheidungsliste zusammen).
