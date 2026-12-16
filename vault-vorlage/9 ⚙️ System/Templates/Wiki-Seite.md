---
type: wiki
created: "2026-11-05T19:00:00+01:00"
updated:
  - "[[2026-11-05]]"
summary: "Interne Plattform für Agenten-Workflows, seit Oktober 2026 im Pilotbetrieb bei zwei Teams."
aliases: []
---
# Agentenplattform Atlas

Die interne Plattform, auf der zwei Bereiche seit Oktober 2026 Agenten-Workflows erproben. [[2026-11-03 Pilot Atlas#Stand|↗]]

## Pilotbetrieb
Atlas läuft seit Oktober 2026 bei zwei Pilotteams; über den Rollout entscheidet das Management im ersten Quartal. [[2026-11-03 Pilot Atlas#Stand|↗]]

## Erfahrungen
Der Testlauf zeigte: Eine Freigabe dauert etwa einen Tag. [[2026-11-05 Freigaben auf Atlas|↗]] Zum Hintergrund siehe [[Ich]].

%%
Erfundenes Beispiel – nur die Form übernehmen, nicht den Inhalt.
Eine Sache pro Seite in `3 📖 Wiki/<Art der Seite>/` (siehe „Ordner im Wiki“ am Ende), aufgebaut wie ein enzyklopädischer Wiki-Artikel (`AGENTS.md`, „Stil und Einarbeitungsmuster: Arbeitsraum vs. Wiki vs. Geteilte Ergebnisse“).
1. Der erste Satz sagt, was die Sache für uns ist; `summary` sagt es in einem Satz.
2. Abschnitte nach Inhalt benennen (z. B. „Rolle“, „Zusammenarbeit mit uns“, „Kernideen“, „Bedeutung für unsere Arbeit“). Keine Abschnitte „Stand“ oder „Offen“; zusammenhängender Text vor Stichpunkten.
3. Im Satz steht der Gegenstand im Subjekt und die Quelle im kompakten Kurzbeleg (`[[YYYY-MM-DD Titel#Überschrift|↗]]` oder `[[YYYY-MM-DD Titel|05.11.]]`) – keine Sätze nach dem Muster „Die Ausgabe KW22 beschreibt …“ oder „Die Monatsmeldung nennt …“. Datum oder Quelle stehen nur im Satztext, wenn eine Zahl/Angabe stichtagsgebunden ist („Stand 09/2026“) oder es sich um eine persönliche Einschätzung oder offene Hypothese handelt.
4. Keine offenen Fragen, Aufgaben, Checkboxen oder `#frage` auf der Seite; Unklares oder Widersprüchliches gehört in den Wochenbericht unter „Für euch“.
5. Zusammenhängende Aussagen derselben Quelle tragen am Ende des Gedankengangs einen kompakten Quellen-Wikilink (`[[Quelle|↗]]`, ohne Durchzählzwang und ohne separates Quellenverzeichnis; bestehende Hochzahlen `¹…` haben Bestandsschutz). Andere Teamwissen-Seiten im Fließtext als normale Obsidian-Wikilinks verlinken (`[[Ich]]`). Externe Webartikel (`2 🔄 Importe/Web/`, `herkunft: extern`) stehen auf Fachseiten ausschließlich am Seitenende unter `## 🌐 Externe Impulse` (vor `## Siehe auch`; 1–2 Sätze mit Absender/Jahr im Normalfall, ausführlicher bei hoher Ergiebigkeit) und nie im internen Haupttext.
6. Vor jeder KI-Neuanlage `verarbeitung.py seitencheck --kompakt`; passende bestehende Seite zuerst ergänzen. Neue Wiki-Seite am Zielort immer direkt ohne `seitenstatus` mit `summary` und `aliases: []` anlegen (`vorschlag` und `kandidat` sind im Wiki verboten). Im Wiki schreibt und pflegt die KI direkt ohne CriticMarkup; Unsicherheiten erkennbar im Satz formulieren, Unbelegtes unter „Für euch“ nennen. Geschützt sind im Wiki allein menschliche `> [!kommentar]`-Blöcke (`AGENTS.md`, Regel 4).

Ordner im Wiki – siehe `9 ⚙️ System/Verarbeitung/Kategorien.md` des jeweiligen Vaults:
1. Unser eigenes Thema, Format, Selbstverständnis, Kennzahlen oder die Fakten-/Verlaufschronik eines unserer Vorhaben? → `🎯 Unsere Themen/` (im Team-Brain; aktive Entwürfe, Pitches und To-dos liegen daneben in `4 🛠️ Arbeitsraum/`).
2. Ein Konzept, eine Methode, ein Ansatz, Modell, Fachbegriff oder eine Messgröße? → `💡 Konzepte & Methoden/`.
3. Eine Initiative, ein Programm, Format, Regelwerk oder Umfeldthema im eigenen Umfeld? → `📎 Sonstiges/`.
4. Eine konkrete Anleitung, ein Setup oder praktischer Werkzeug-Handgriff? → `🛠️ How-tos & Werkzeuge/`.
5. Eine Person, Einheit, ein Partner oder eine Rolle beziehungsweise Zielgruppe? → `👥 Akteure/`, mit `art: person`, `einheit`, `partner` oder `rolle`.
6. Eine dauerhafte Referenz ohne reinen Artikelcharakter (Online-Nachschlagewerk, Repo, externes Tool, prägendes Werk)? → `💎 Fundstücke/` (mit `url` und `gefunden_von`, über `/brain-fundstueck`; einzelne Webartikel/Studien gehen als Volltext nach `2 🔄 Importe/Web/` und unter `## 🌐 Externe Impulse` auf bestehende Fachseiten).
7. Eine noch nicht beschlossene Idee? → `🌱 Ideen/` (`type: idee`, Vorlage `Idee`).
8. Nichts davon passt gut? → `📎 Sonstiges/`; bei unklarer Zuordnung einen Punkt unter „Für euch“ nennen.
%%
