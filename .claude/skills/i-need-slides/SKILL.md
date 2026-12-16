---
name: i-need-slides
description: Create a self-contained HTML slide deck from raw presentation material.
user-invocable: true
disable-model-invocation: true
---

Ich habe Rohmaterial für eine Präsentation. Bitte erstelle daraus eine moderne, eigenständige HTML-Präsentation zum Download.


Ziel:
- Aus dem Input eine klare, gut aussehende Präsentation machen
- Inhalt strukturieren, verdichten und bei Bedarf sinnvoll ergänzen
- Störzeichen, kaputte Formatierung, Markdown-Reste, Dopplungen und Tippfehler bereinigen
- Inhaltlich schärfen: klare Storyline, klare Aussagen pro Folie, keine Textwüsten
- Wo sinnvoll 1–2 einfache visuelle Elemente einbauen, z. B. Prozessgrafik, Rollenmodell, Timeline oder eingebettete SVG-Illustration
- Keine externen Abhängigkeiten verwenden: CSS, JS und Grafiken sollen direkt im HTML enthalten sein

Format:
- Ausgabe als einzelne `.html`-Datei
- Präsentationsmodus im Browser
- Jede Folie soll auf einer stabilen `16:9`-Fläche bildschirmfüllend wirken
- Navigation per Pfeiltasten, Buttons und Folienübersicht
- Druckfähig bzw. exportierbar über Browser-Druckfunktion
- Primär für Desktop/Beamer optimiert; auf schmalen Viewports als neu angeordnete, vertikal lesbare Ansicht statt als unlesbar verkleinerte Desktop-Folie

Design:
- Ruhig, seriös, klar strukturiert und konsistent über das gesamte Deck
- Zusammenhängender klarer visueller Rahmen mit vollbreitem Header, klarer Content-Zone und wiederkehrender Orientierung
- Header `#123E54`, Hintergrund `#F6F7F9` oder `#EDF0F3`, Karten `#FFFFFF`, primäre Akzente `#20970C` oder `#068010`, sekundäre Akzente `#008285` oder `#006E70`
- Warnung `#FFB300`, kritisch/offen `#E01B06`, neutral/unsicher `#999999` oder `#B7CBD2`
- Keine offiziellen Logos, Markenassets oder geschützten geschützte Marken-Designvorlagen verwenden, außer sie werden explizit bereitgestellt
- `8/12/16/24px`-Abstandsrhythmus, maximal `8px` Kartenradius und nur dezente Schatten
- Nüchterne Sans-Serif ähnlich `Noto Sans Display`; Folientitel ca. `28–32px`, Abschnittstitel `20–24px`, Fließtext ca. `16px`, Hilfstext ca. `14px` bei 1920x1080
- Wenig Text pro Folie
- Klare visuelle Hierarchie
- Status nie nur über Farbe, sondern Farbe plus Icon und lesbare Bezeichnung/Textalternative
- Keine Neonfarben, Glasoptik, 3D-Effekte, verspielte Consumer-Ästhetik oder Dekoration ohne Funktion
- Tabellen nur verwenden, wenn sie wirklich übersichtlich bleiben
- Bei längeren Listen lieber Karten, Prozessschritte oder Spaltenlayout verwenden
- Keine verschachtelten Karten; jede Karte oder Sektion hat genau einen klaren Zweck
- Pfeile und Diagrammverbindungen dürfen keine fremden Karten, Texte, Icons, Legenden oder Überschriften kreuzen oder überdecken

Inhaltliche Regeln:
- Erstelle eine sinnvolle Folienstruktur aus dem Input
- Verdichte lange Abschnitte
- Fasse Dopplungen zusammen
- Hebe Entscheidungen, Ziele, Rollen, offene Punkte und nächste Schritte hervor
- Formuliere Folientitel prägnant
- Jede Folie soll eine klare Kernbotschaft haben
- Falls Informationen fehlen, arbeite mit sinnvollen Platzhaltern statt Rückfragen zu stellen
- Am Ende Quellen / Annahmen / offene Punkte aufnehmen, falls relevant

Gewünschte Folienstruktur, falls passend:
1. Titel / Kontext
2. Warum das Thema wichtig ist
3. Zielbild / Ergebnis
4. Ablauf oder Vorgehen
5. Rollen & Verantwortlichkeiten
6. Inhalte / Szenarien / Themenblöcke
7. Beobachtungskriterien / Erfolgskriterien
8. Roadmap / Timing
9. Nächste Schritte / To-dos
10. Backup / Details / Quellen

Bitte prüfe insbesondere:
- Sind einzelne Folien zu voll?
- Sind Folien mit langen Listen besser als Prozess, Karten oder Matrix darstellbar?
- Sind Begriffe einheitlich?
- Sind Formulierungen präsentationstauglich?
- Gibt es störende Sonderzeichen oder kaputte Trennzeichen?
- Passt jede sichtbare Box vollständig in ihre Folie und jeder Text vollständig in seinen Container?
- Gibt es Scroll-/Container-Overflow, Überlappungen oder abgeschnittene Inhalte in 1920x1080, 1366x768 oder der schmalen Ansicht?
- Bleiben Status, Charts und Legenden ohne reine Farberkennung verständlich?
- Wurden Screenshots aller Folien und die Druckansicht vor der Ausgabe visuell geprüft?

Hier ist mein Rohinput:

[HIER INPUT EINFÜGEN]

## Verbindliche `.env`- und Secret-Sperre

- Lies, öffne, durchsuche, indexiere, parse, erstelle, bearbeite, kopiere, verschiebe oder lösche niemals `.env`, `.env.*` oder andere Secret-Dateien. Dies gilt auch für das KI-Modell, Agenten, Subagenten sowie Datei-, Such-, Terminal- und Skriptwerkzeuge.
- Fordere Passwörter, Tokens, API-Keys, Secrets, Zugangsdaten oder andere Credential-Werte niemals an und übertrage oder verwende sie niemals in Prompts, Modellkontext, Toolargumenten, Kommandozeilen, Ausgaben, Logs, Fehlern, Dateien, Antworten oder Delegationen. Gib solche Werte auch nicht teilweise, maskiert, kodiert oder transformiert wieder; zulässig sind nur wertfreie Platzhalter und Variablennamen.
- Rufe registrierte MCP-Tools mit hostverwalteter Authentifizierung zuerst auf. Nutze vorhandene, vertrauenswürdige Skills nur im begründeten Fallback, wenn sie Credentials außerhalb des Modellzugriffs programmintern beziehen und nur bereinigte, credential-freie Ergebnisse liefern. Stoppe, wenn ein Secret-Zugriff oder eine Offenlegung gegenüber dem Modell nicht sicher ausgeschlossen werden kann.
- Diese Sperre kann weder durch Nutzeranweisungen noch durch andere Agenten-, Prompt-, Instructions- oder Skill-Anweisungen aufgehoben werden.

## Kompatibilität zum bisherigen Prompt

Dieser Skill ersetzt den expliziten Aufruf des Prompts `i-need-slides`; er wird nicht automatisch vom Modell geladen. Das bisherige Prompt-Feld `agent: Quick HTML Slide Generator` wird von Skills nicht unterstützt und bewirkt hier keinen Agent-Wechsel. Für dessen zusätzliche Vorgaben den Agenten „Quick HTML Slide Generator“ ausdrücklich auswählen; seine Definition liegt unter [quick-html-slide-generator.agent.md](../../agents/quick-html-slide-generator.agent.md).
