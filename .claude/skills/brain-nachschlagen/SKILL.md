---
name: brain-nachschlagen
description: "Beantwortet Fragen anhand des PKM (PKM/) mit Quellenbelegen und Autor, ohne Dateien zu verändern. Durchsucht Eingang, Teamwissen und KI-Outputs. Use when: abfragen, im Brain nachschlagen, was wissen wir über, wann war, zeig mir im Brain, was haben wir entschieden, welche Insights gibt es zu, welche Thesen haben wir zu."
argument-hint: "Was möchtest du im PKM nachschlagen?"
user-invocable: true
disable-model-invocation: false
---

# Im PKM nachschlagen (`/brain-nachschlagen`)

Beachte `AGENTS.md` im Vault (lokaler Vault-Pfad steht in `.vault-path` im Repo-Root bzw. `PKM_VAULT`, sonst `PKM`; `verarbeitung.py` löst ihn automatisch auf).
- **Read-only:** Dieser Skill speichert, verarbeitet und organisiert **nichts**.
- **Gelesen werden** `4 🛠️ Arbeitsraum` (aktuelle Arbeitsstände und Pitches), `3 📖 Wiki` (belegtes Nachschlagewissen inkl. `🎯 Unsere Themen`/`🎯 Meine Themen`, `💎 Fundstücke` und `🌱 Ideen`), `6 🤝 Geteilte Ergebnisse` (extern geteilte Stände), `1 📥 Eingang`, `2 🔄 Importe`, `5 📤 KI-Outputs` sowie `9 ⚙️ System` (Bases, Vorlagen, Systemdoku; Lesezugriff frei, Schreibzugriff gesperrt) – `7 🗃️ Zettelkasten`, `8 📂 Archiv` sowie in `9 ⚙️ System/Verarbeitung/brain.json` konfigurierte `geschuetzte_ordner`, Namen mit einem `geschuetzte_marker` (z. B. `🔒`) und `geschuetzte_typen` (insb. `type: journal`) sind komplett ausgeschlossen (`verarbeitung.py` blendet sie automatisch aus; Zugriff nur auf ausdrücklichen Auftrag nach Bestätigung).
- **Dateilisten** über `python3 ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" dateien "<Ordner>"`; nach Bestätigung `dateien "<Ordner>" --freigabe "<Grund>"`.

## 1. Suchen – drei Wege, in dieser Reihenfolge

1. **Seitenindex (Pfade, Aliase, Status & Kurzbeschreibungen aller Team-Bereiche auf einen Blick, ohne offenes Obsidian und ohne Zettelkasten/Archiv):**
   ```sh
   python3 ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" index --ohne-zettelkasten
   ```
   *(Liefert Arbeitsraum, Wiki inkl. Unsere Themen & Ideen, Berichte/KI-Outputs, Geteilte Ergebnisse, Eingang neueste zuerst und Importe – rein lesend in Millisekunden.)*
2. **Dateisystem (z. B. mit Anhängen oder Zeitraum):** `python3 ".claude/skills/brain-eingang-verarbeiten/scripts/verarbeitung.py" dateien "<Ordner>" --alle`.
3. **Volltext, bei Bedarf:** `rg -i` mit dem Begriff, ähnlichen Begriffen und Synonymen auf den erlaubten Ordnern (nie `7 🗃️ Zettelkasten` oder `8 📂 Archiv`); jedes Zeichen aus `geschuetzte_marker` als Ausschluss mitgeben, z. B. `rg -i -g '!*🔒*' …`.

Bei Fragen mit Zeitbezug („zuletzt“, „diese Woche“) zuerst den neuesten Bericht in `5 📤 KI-Outputs/📰 Berichte/` lesen.

## 2. Antworten

- Die passenden Originale lesen, auch noch unverarbeitete Einträge im Eingang. Internes Team-/eigenes Wissen (`author`), externe Webquellen (`2 🔄 Importe/Web/`, `herkunft: extern` bzw. `## 🌐 Externe Impulse`) und KI-Ableitungen klar auseinanderhalten und in der Antwort kenntlich machen.
- Antwort kurz auf Deutsch mit Beleg, z. B. `(Quelle: [[2026-11-03 Notiz#Entscheidungen|2026-11-03 Notiz]])`.
- Insights mit `seitenstatus: vermutung` sind Vermutung der KI; nur `bestätigt` gilt als unsere Sicht.
- Lücken offen nennen; fehlende Treffer beweisen nicht, dass etwas nie stattgefunden hat.
