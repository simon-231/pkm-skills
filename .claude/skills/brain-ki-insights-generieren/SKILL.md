---
name: brain-ki-insights-generieren
description: "Lauf im PKM auf ausdrücklichen Auftrag, Modus „Woche“ oder „Monat“: stellt die Leitfragen aus 9 ⚙️ System/Erkenntnisinteressen.md an Eingang und Teamwissen, schreibt Vermutungen über unsere Arbeit (Muster, Entscheidungen, Spannungsfelder, Thesen) mit Belegen aus den Originalen in 5 📤 KI-Outputs/💡 KI-Insights und schließt den Wochen- bzw. Monatsbericht ab; im Modus „Monat“ zusätzlich Synthesen und Karten. Use when: KI-Insights generieren, Erkenntnisse ableiten, auswerten, Wochenlauf, Monatslauf, Synthesen, Karten. Kein Lauf ohne Auftrag."
argument-hint: "Modus „Woche“ oder „Monat“ (optional mit Woche/Monat, z. B. 'Monat 2026-11')"
user-invocable: true
disable-model-invocation: true
---

# KI-Insights generieren (`/brain-ki-insights-generieren`)

Lies `AGENTS.md` und `PKM/9 ⚙️ System/Erkenntnisinteressen.md`. Formate: Vorlagen `Insight`, `Spannungsfeld`, `Synthese`, `Karte`, `Wochenbericht`, `Monatsbericht` in `PKM/9 ⚙️ System/Templates/`.

**Grenzen:** schreibt in `5 📤 KI-Outputs/` (💡 KI-Insights und 📰 Berichte). Wiki und Eingang werden gelesen; geschützte Typen (`type: journal`), `geschuetzte_ordner` und Namen mit einem `geschuetzte_marker` bleiben ausgeschlossen. Alles darüber hinaus nur nach Rückfrage und ausdrücklicher Bestätigung (`AGENTS.md`, Regel 2). Nur auf ausdrücklichen Auftrag. Ohne genannten Modus: „Woche“.

## Ablauf „Woche“

1. **Starten:** `lauf-start` (legt die Hinweis-Sperre `aktiver_lauf.json` mit Lauf-ID, Rechner, Autor und Datei-Prüfsummen an), danach `bericht` (Wochenbericht; `--datum` für eine vergangene Woche).
2. **Erst alles laden, dann deuten:** vor dem ersten Schreiben (a) alle Dateien des Eingangs und der Importe (`dateien "1 📥 Eingang"`, `dateien "2 🔄 Importe"`) vollständig lesen, auch Pakete und Begleitnotizen, große in Abschnitten; (b) `4 🛠️ Arbeitsraum` und `3 📖 Wiki`, um Widersprüche zwischen Arbeitsstand, gelebter Praxis und Nachschlagewissen zu sehen; (c) alle bestehenden Insights mit unseren Status-Änderungen und den Wochenbericht. Erst dann Muster über Zeit, Widersprüche und Querverbindungen suchen. Bei zu viel Kontext in Paketen lesen (Subagenten liefern nur Entwürfe); Ungelesenes im Bericht nennen.
3. **Fortschreiben vor Neuanlage:** Passt ein Fund zu einer bestehenden Seite (gleiches Thema, gleiche Quelle, gleiches Zitat), diese fortschreiben. Neu nur mit mindestens **zwei verschiedenen Originalen**, höchstens fünf neue Seiten je Lauf; was darunter bleibt, als Beobachtung im Rückblick. Jede Seite mit `type: insight`, `interesse: <Überschrift aus Erkenntnisinteressen.md>` (sonst `Unzugeordnet`), `seitenstatus: vermutung`, `staerke` und `created` = tatsächliche Schreibzeit.
4. **Beleggüte & Trennung intern vs. extern:**
   - **Interne Originale** sind Protokolle, Einträge und interne Projektdokumente/importierte Seiten – nur sie zählen für `MINDEST_ORIGINALE` (mindestens 2 interne Originale für eine neue Insight-Seite) und für die `staerke`-Punkte (`●○○` bis `●●●`).
   - **Externe Webquellen (`2 🔄 Importe/Web/`, `herkunft: extern`, `import_art: web`)** werden ausdrücklich mitberücksichtigt (als Außen-Spiegel, Bestätigung, Kontrast oder Impuls für „Offen“), dürfen sich aber **niemals unkenntlich mit internen Quellen vermischen**: Jede Zeile bzw. Tabellenzelle mit einem externen Beleg trägt zwingend **`🌐`** samt Absender (z. B. `🌐 **Anthropic (2026):** „…“[[Working with AI|³]]`) oder steht unter einer `### 🌐 …`-Überschrift (`pruefen --inklusive-insights` meldet sonst `externe_quelle_unmarkiert`). Im Kasten optional transparent ergänzen (`· + 1× 🌐`).
   - **KI-Zusammenstellungen (`herkunft: ki`, etwa ChatGPT-Pakete) und eigene Ableitungen** tragen `🤖`, zählen nicht als Original und nie als einziger Grund für eine Seite; Fehlanzeigen („nicht belegt“) sind kein Beleg. Fehlt `herkunft: ki` an einer erkennbaren KI-Zusammenstellung, unter „Für euch“ nennen. Paket-Dateinamen ohne Anführungszeichen schreiben, sonst wertet `zitate` sie als Zitat.
5. **Form nach Inhalt** (Vorlage `Insight`, Spannungsfelder `Spannungsfeld`): „Dafür“ nur, was die Aussage stützt; was nur Relevanz zeigt oder ungeklärt ist, gehört nach „Offen“. Spannungsfeld nur, wenn beide Pole belegt und ungelöst sind; sonst These oder offene Frage. Thesen: oben der Satz aus dem Eintrag mit Quelle. Titel und `summary` sagen etwas über unsere Arbeit, nicht über eine Person.
6. **„Was fehlt?“:** Leitfragen ohne Seite, Gegenbelege, Themen nur eines Autors, nicht vollständig Gelesenes – nachlesen, bis ein Durchgang nichts Neues findet, höchstens dreimal.
7. **Abschließen:** `schreiben`, `pruefen --inklusive-insights` (Hinweise `wenige_originale`, `doppeltes_zitat`, `kein_original` und `created_zukunft` auflösen oder begründet im Bericht lassen), `zitate --inklusive-insights`. Im Wochenbericht Abschnitt `### YYYY-MM-DD HH:MM KI-Insights (Woche)`: Bilanzzeile (mit „n Dateien gelesen“), **Rückblick** in drei Zeilen – *neu*, *gestärkt oder geschwächt*, *offen fürs Weekly* – und „Für euch“ ergänzen. Vorhandene Punkte, insbesondere Pflegeempfehlungen, Kandidaten und Aliasvorschläge, sowie fremde Laufabschnitte **erhalten**, nur echte Dubletten vermeiden; nicht jedes Mal ersetzen und keine Befunde wegen fünf Punkten streichen. Eigene Funde mit den `für euch?`-Zeilen und offenen Vorschlägen verbinden. Hängen Seiten zusammen: „Synthese-Vorschlag: …“. `lauf-ende --lauf <ID>` prüft Änderungen, verifiziert die eigene Lauf-ID, schreibt `letzter_lauf.json` und entfernt `aktiver_lauf.json`; kurz berichten.

## Zusätzlich im Modus „Monat“

Bericht ist der Monatsbericht (`bericht --monat`), Abschnitt `### … KI-Insights (Monat)`. Erst die Wochenberichte des Monats lesen, dann:

Auch im Monatsbericht bestehende „Für euch“-Punkte und die Pflegebilanz erhalten und neue Punkte dedupliziert ergänzen, nicht überschreiben.

- **Synthesen** (Vorlage `Synthese`, `type: synthese`, `seitenstatus: vermutung`): wenn mehrere Seiten zusammen etwas sagen, was keine einzelne sagt – aus den Synthese-Vorschlägen der Woche oder bestehenden Synthesen mit neuen Belegen. Pflicht: „Kurz gesagt“ und „Was dazugehört“ mit Originalbeleg je Baustein; frische, unbestätigte Bausteine in „Kurz gesagt“ benennen.
- **Karten** (Vorlage `Karte`, `type: map`, `seitenstatus: vermutung`): bestehende Karten um neue Seiten ergänzen; ab etwa fünf Seiten zu einem Thema eine neue Karte, höchstens zwei je Monat.
- **Vermutungen ohne neuen Beleg seit drei Monaten** im Bericht nennen; wir entscheiden über `verworfen`.
- **Neue Erkenntnisinteressen:** Wünsche aus `Erkenntnisinteressen.md` als Leitfrage-Entwurf unter „Für euch“; häufen sich unter `Unzugeordnet` Seiten zu einem Thema, ein neues Interesse vorschlagen.

## Werkzeug

`.claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py` – Standardprüfungen lesen nur Teamwissen; diesen Lauf mit `--inklusive-insights` ausdrücklich auf KI-Insights erweitern. Befehle und Exit-Codes stehen im Skill `brain-eingang-verarbeiten`. `bestätigt` und `verworfen` setzt die KI nur auf ausdrückliche Anweisung im Chat (sonst Exit 3; dann `--freigabe "<Grund>"`).
