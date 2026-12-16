---
name: obsidian-markdown
description: "📝 Erstellt und bearbeitet Obsidian Flavored Markdown (.md) mit Wikilinks, Block-IDs, Embeds, Callouts, YAML-Properties (Frontmatter) und Obsidian-spezifischer Syntax – abgestimmt auf das PKM (AGENTS.md). Use when: /obsidian-markdown, Obsidian Markdown, wikilinks, callouts, frontmatter, properties, embeds, block-id, Obsidian-Notiz formatieren."
argument-hint: "📝 Welche Notiz oder welches Obsidian-Markdown-Element soll erstellt oder bearbeitet werden?"
user-invocable: true
disable-model-invocation: false
---

# 📝 Obsidian Flavored Markdown (`obsidian-markdown`)

*(Adaptiert nach [`kepano/obsidian-skills`](https://github.com/kepano/obsidian-skills/tree/main/skills/obsidian-markdown) und abgestimmt auf das `PKM`.)*

Erstelle und bearbeite valides Obsidian Flavored Markdown. Obsidian erweitert CommonMark und GitHub Flavored Markdown (GFM) um Wikilinks, Embeds, Callouts, YAML-Properties (Frontmatter), Kommentare und Hervorhebungen.

## Verbindliche Regeln im `PKM`

Wenn du innerhalb von `PKM` arbeitest, gilt vorrangig `AGENTS.md`:
1. **Schutzregeln:** `8 📂 Archiv/` nur nach Rückfrage und ausdrücklicher Bestätigung lesen, listen, zitieren oder ändern.
2. **Schreibrechte & CriticMarkup:** Im `4 🛠️ Arbeitsraum` gilt 100 % Ordnerschutz – bestehende Seiten ändert oder ergänzt die KI ausschließlich als CriticMarkup-Vorschlag (`{~~alt~>neu~~}{>>Grund<<}`, `{--alt--}{>>Grund<<}`, `{++neu++}{>>Grund<<}`) über `verarbeitung.py` (Ausnahme: unbestätigte KI-Entwürfe mit `seitenstatus: vorschlag` dürfen ohne CriticMarkup weiterbearbeitet werden). Im `3 📖 Wiki` (7 Rubriken inkl. `🌱 Ideen/`) schreibt und pflegt die KI direkt mit Originalbeleg ohne `seitenstatus` und ohne CriticMarkup (Unsicherheiten erkennbar im Satz formulieren; geschützt bleiben im Wiki allein menschliche `> [!kommentar]`-Blöcke). `6 🤝 Geteilte Ergebnisse` ist ohne ausdrückliche Freigabe gesperrt.
3. **Echte Umlaute:** In deutschsprachigen Texten, Titeln und Notizen immer echte Umlaute (`ä, ö, ü, Ä, Ö, Ü, ß`) verwenden.
4. **Quellenbelege & Wikilinks:** Zusammenhängende Aussagen im `3 📖 Wiki` verlinken am Ende des Gedankengangs das Original im Eingang oder Import über einen kompakten Kurzbeleg (`[[Quelle|↗]]` oder bei datierten Quellen `[[2026-10-29 Team-Meeting#Entscheidungen|29.10.]]`, ohne separates Quellenverzeichnis; bestehende Hochzahlen `¹…` haben Bestandsschutz). Andere Seiten in Wiki oder Arbeitsraum werden im Fließtext als normale Obsidian-Wikilinks (`[[Seitenname]]`) verlinkt.

## Workflow: Eine Obsidian-Notiz aufbauen

1. **Frontmatter (Properties) anlegen** am Dateianfang (z. B. `type`, `created`, `updated`, `author`, `tags`, `summary` gemäß den Vorlagen unter `PKM/9 ⚙️ System/Templates/`). Details zu allen Property-Typen in [references/PROPERTIES.md](references/PROPERTIES.md).
2. **Inhalt strukturieren** mit Standard-Markdown plus den untenstehenden Obsidian-Erweiterungen.
3. **Interne Verknüpfungen als Wikilinks (`[[Notiz]]`)** setzen – Standard-Markdown-Links (`[Text](url)`) nur für externe URLs verwenden.
4. **Inhalte einbetten** (andere Notizen, Bases, Bilder, PDFs) mit `![[embed]]`. Details in [references/EMBEDS.md](references/EMBEDS.md).
5. **Callouts nutzen** für hervorgehobene Hinweise über `> [!type]`. Details in [references/CALLOUTS.md](references/CALLOUTS.md).

## Interne Links (Wikilinks)

```markdown
[[Notizname]]                          Link auf eine Notiz
[[Notizname|Anzeigetext]]              Link mit eigenem Anzeigetext
[[Notizname#Überschrift]]              Link auf eine Überschrift
[[Notizname#^block-id]]                Link auf einen exakten Absatz/Block
[[#Überschrift in derselben Notiz]]    Link innerhalb derselben Datei
```

Eine Block-ID wird mit `^block-id` am Ende eines Absatzes vergeben:

```markdown
Dieser Absatz kann direkt referenziert werden. ^mein-block-anker
```

Bei Listen und Zitaten steht die Block-ID mit einer Leerzeile Abstand unter dem Block:

```markdown
> Ein Zitatblock

^zitat-id
```

## Embeds (Einbettungen)

Ein `!` vor einem Wikilink bettet den Inhalt direkt ein:

```markdown
![[Notizname]]                         Ganze Notiz einbetten
![[Notizname#Überschrift]]             Abschnitt einbetten
![[Notizkarten.base#Alle]]             Obsidian Base mit bestimmter View einbetten
![[bild.png]]                          Bild einbetten
![[bild.png|300]]                      Bild mit 300px Breite einbetten
![[dokument.pdf#page=3]]               PDF-Seite 3 einbetten
```

Siehe [references/EMBEDS.md](references/EMBEDS.md) für Audio, Video, Such-Embeds und externe Bilder.

## Callouts

```markdown
> [!note]
> Einfacher Hinweis-Callout.

> [!warning] Eigener Titel
> Callout mit eigenem Titel.

> [!faq]- Standardmäßig eingeklappt
> Faltbarer Callout (- eingeklappt, + ausgeklappt).
```

Häufige Typen: `note`, `tip`, `warning`, `info`, `example`, `quote`, `bug`, `danger`, `success`, `failure`, `question`, `abstract`, `todo`.
Vollständige Liste in [references/CALLOUTS.md](references/CALLOUTS.md).

## Properties (YAML-Frontmatter)

```yaml
---
type: note
created: "2026-10-29T14:00:00+01:00"
updated:
  - "[[2026-10-29]]"
author: Ich
tags:
  - idee
aliases:
  - Alternativname
summary: "Kurze Zusammenfassung der Notiz in 1–2 Sätzen."
---
```

Siehe [references/PROPERTIES.md](references/PROPERTIES.md) für alle Obsidian-Property-Typen und Tag-Regeln.

## Kommentare, Hervorhebungen, Mathe & Mermaid

```markdown
Sichtbarer Text %%aber dieser Teil ist in der Leseansicht ausgeblendet%% weiter im Text.

==Hervorgehobener Text (Highlight)==

Inline-Mathe: $e^{i\pi} + 1 = 0$

Fußnote im Text[^1] oder Inline-Fußnote^[Direkt im Satz erklärt].

[^1]: Inhalt der Fußnote.
```

Um Knoten in einem Mermaid-Diagramm mit einer Obsidian-Notiz zu verknüpfen, `class NodeName internal-link;` ergänzen.

## Referenzen

- [references/PROPERTIES.md](references/PROPERTIES.md)
- [references/CALLOUTS.md](references/CALLOUTS.md)
- [references/EMBEDS.md](references/EMBEDS.md)
- [Obsidian Flavored Markdown Docs](https://help.obsidian.md/obsidian-flavored-markdown)
