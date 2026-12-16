<%* const { titel: noteTitle } = await tp.user.neu(tp, { ordner: "[4 🛠️ Arbeitsraum/]", frage: "Titel (optional; leer lassen oder abbrechen behält den Dateinamen)" }) -%>
---
type: vorhaben
vorhabensart:
vorhabensstand: geplant
vorhaben: []
created: "<% new Date().toISOString() %>"
updated:
  - "[[<% tp.date.now("YYYY-MM-DD") %>]]"
summary:
aliases: []
---
# <% noteTitle %>

## 🧭 Zweck und Verantwortung

<% tp.file.cursor() %>

## 🎯 Ziel

## 🔎 Aktueller Fokus

## 👣 Nächste Schritte

## 🔗 Unterlagen und Wiki-Wissen

%%
Arbeitsstand eines aktiven Vorhabens in unserer geschützten Werkbank `4 🛠️ Arbeitsraum/` (0 % externe externe Freigaben!).
- Ordner und Hauptseite tragen denselben Namen mit Icon in `4 🛠️ Arbeitsraum/<Icon Name>/`.
- `vorhabensart`: `dauerhaft` oder `projekt`.
- `vorhabensstand`: `geplant`, `laufend` oder `abgeschlossen`.
- `vorhaben`: Liste der Dächer oder Vorhaben, zu denen es gehört, z. B. `["[[3 📖 Wiki/🎯 Unsere Themen/PKM]]", "[[3 📖 Wiki/🎯 Unsere Themen/AI-Driven Engineering (Leitthema)]]"]`.
- Hier schreiben der Nutzer frei (ohne Fußnotenpflicht, mit offenen Fragen, Varianten und To-dos).
- Belegte Fakten, Kennzahlen und die chronologische Entwicklung (`## 🗓️ Entwicklung <Jahr>`) pflegt der Tageslauf auf der zugehörigen Wissensseite in `3 📖 Wiki/🎯 Unsere Themen/`.
- Harter Ordnerschutz: An bestehenden Seiten im Arbeitsraum darf die KI nichts direkt ändern oder anhängen – jede KI-Änderung ist ausschließlich als CriticMarkup-Vorschlag erlaubt (`AGENTS.md`, Regel 4; Ausnahme: KI-Entwürfe mit `seitenstatus: kandidat` dürfen ohne CriticMarkup bearbeitet werden). Neue KI-Seiten im Arbeitsraum tragen `seitenstatus: vorschlag` (bzw. `kandidat`), `summary` und `aliases: []`.
%%
