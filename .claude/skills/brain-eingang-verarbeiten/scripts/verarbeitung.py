"""Werkzeug der Abläufe im PKM (Schema v6): Verarbeitungsstand, Schreibrechte und Prüfungen.

Verarbeitungsstand: Jede verarbeitete Quelle in `1 📥 Eingang/` und `2 🔄 Importe/` trägt im Frontmatter
`verarbeitet_hash` (16-stelliger SHA-256 über den normalisierten Fließtext ohne Frontmatter und Blockanker).
Fehlt das Feld, ist die Quelle neu; weicht der Fließtext-Hash ab, ist sie geändert.
Während eines Laufs (`lauf-start`) merkt sich `aktiver_lauf.json` automatisch den Datei-Stand zum Schutz vor
gleichzeitigen Änderungen (kein `hash`-Befehl und kein `--erwartet` nötig).

Schreibrechte (`schreiben`):
- `1 📥 Eingang/`: neue Quellen frei (bleiben bis `erledigt` unverarbeitet); an bestehenden Quellen nur Notizkarte
  (summary, people, topics, updated, herkunft, verarbeitet_hash), angehängte Blockanker ` ^id`
  und Begleitnotizen „… (Inhalt).md“.
- `2 🔄 Importe/`: wie der Eingang, aber ohne Begleitnotizen – Text und Dateien schreibt allein der Import.
- `3 📖 Wiki/` (7 Rubriken inkl. `🌱 Ideen/`): 100 % Direkt-Modus ohne CriticMarkup und ohne `seitenstatus`.
  Belegte neue Seiten, Sätze, Absätze, Listenpunkte und Strukturpflege schreibt die KI direkt mit Kurzbeleg
  (`[[Quelle|↗]]` bzw. `[[Quelle|TT.MM.]]`) und normalen `[[Wikilinks]]` auf andere Seiten; Unsicherheiten
  stehen erkennbar im Satz. Geschützt sind im Wiki allein menschliche `> [!kommentar]`-Callouts.
  Vor jeder Neuanlage prüft das Werkzeug das Seitenverzeichnis im Dateibestand.
  Vorhandenes Frontmatter bleibt unverändert; additive Metadatenpflege braucht eine Freigabe.
  Ausnahme: Begleitnotizen „… (Inhalt).md“ (1:1-Umwandlung einer Datei) sind neu und korrigiert frei, ohne Status.
- `4 🛠️ Arbeitsraum/`: unsere geschützte Werkbank; bestehende Seiten ändert oder ergänzt die KI ausschließlich
  als CriticMarkup (`ablehnen(neu) == ablehnen(alt)`), auch bei Zeilen mit älteren Quellenlinks.
  Neue KI-Seiten im Arbeitsraum tragen `seitenstatus: vorschlag`, `summary` und `aliases: []` und dürfen
  bis zur Annahme durch das Team direkt ohne CriticMarkup weiterbearbeitet werden.
- `5 📤 KI-Outputs/`: frei; den Status `bestätigt` oder `verworfen` einer Insight setzt oder entfernt nur das Team.
- sonst gesperrt: `6 🤝 Geteilte Ergebnisse/`, `7 🗃️ Zettelkasten/`, `8 📂 Archiv/`, `9 ⚙️ System/`.
- `--freigabe "<Grund>"` hebt diese Grenzen (auch Eingang, Vorschlagspflicht und Status) für einen
  Aufruf auf – nur nach ausdrücklicher Bestätigung durch den Nutzer im Chat. Versteckte Pfade bleiben gesperrt.
- `dateien --freigabe "<Grund>"` listet auch `8 📂 Archiv/`, ebenfalls nur nach Bestätigung.

Pfadangaben (außer --von) gelten ab Vault-Wurzel oder sind absolut. `schreiben` nimmt den neuen Inhalt aus
`--von DATEI`, von `--stdin` oder als `--ersetze ALT --durch NEU` im aktuellen Text (jede Stelle genau einmal).
Exit-Codes: 0 in Ordnung · 1 Befund (check: veraltet, pruefen: Fehler, zitate: nicht gefunden) ·
2 Fehler oder keine Schreibrechte (auch: Eingang über Notizkarte und Anker hinaus geändert) ·
3 Konflikt (Datei seit dem Laufstart/Scan geändert oder Status bestätigt/verworfen verletzt) ·
4 Sperrdatei eines laufenden Laufs (jünger als 6 Stunden) · 5 nur als Vorschlag (Teamwissen).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from brain_grundlagen import *  # noqa: F401,F403
from brain_konfig import *  # noqa: F401,F403
from brain_seiten import *  # noqa: F401,F403
from brain_schreibregeln import *  # noqa: F401,F403
from brain_lauf import *  # noqa: F401,F403
from brain_auswertung import *  # noqa: F401,F403
from brain_quellen_bewegung import *  # noqa: F401,F403
from brain_pruefen import *  # noqa: F401,F403



def befehl_seitencheck(vault, kompakt=False):
    if kompakt:
        print(seitenverzeichnis_kompakt(vault))
    else:
        print(json.dumps(seitenverzeichnis_abfragen(vault), ensure_ascii=False, indent=2))
    return 0


def befehl_quellen_nachziehen(vault, apply=False, als_json=False, inklusive_insights=False):
    import io
    from contextlib import redirect_stdout

    def schreibe_seite(seite, neu_text):
        with redirect_stdout(io.StringIO()):
            befehl_schreiben(
                vault, seite, von=None, neu=False, freigabe=None, offen=True,
                aus_stdin=False, ersetze=[lies(auf_platte(vault, seite))], durch=[neu_text],
            )

    ausgabe = quellen_nachziehen_bericht(
        vault, apply=apply, inklusive_insights=inklusive_insights, schreibe_seite_fn=schreibe_seite
    )
    print(json.dumps(ausgabe, ensure_ascii=False, indent=2) if als_json else quellen_nachziehen_text(ausgabe))
    return 0


def _ruhezeit_sekunden_pruefen(ruhezeit_minuten):
    if ruhezeit_minuten is None:
        return RUHEZEIT_SEKUNDEN
    if ruhezeit_minuten < 0:
        raise Abbruch("--ruhezeit darf nicht negativ sein.")
    return ruhezeit_minuten * 60


def scan(vault, ordner=None, von=None, bis=None, inklusive_insights=False, merke_stand=True,
         ruhezeit_sekunden=RUHEZEIT_SEKUNDEN):
    """Prüft `verarbeitet_hash` der Quellen in Eingang und Importen gegen ihren Fließtext. Ordner und
    Zeitraum (Datum im Pfad) grenzen Quellen und Importe ein, etwa für eine Tranche. Dateien, die vor
    weniger als `ruhezeit_sekunden` geändert wurden, bleiben unangetastet (`in_bearbeitung`). Insights
    werden nur mit ausdrücklichem Opt-in geprüft."""
    bestand = Bestand(vault, inklusive_insights=inklusive_insights)
    ergebnis = {gruppe: {"neu": [], "geaendert": []} for gruppe in GRUPPEN.values()}
    verarbeitet_anzahl = 0
    for rel, wert in sorted(bestand.erfasst.items()):
        bisher = bestand.verarbeitet.get(rel)
        gruppe = ergebnis[GRUPPEN[bestand.zonen[rel]]]
        vis_offen = rel in bestand.vision_offen
        zusatz = {"vision_offen": True} if vis_offen else {}
        if not bisher:
            gruppe["neu"].append({"pfad": rel, "verarbeitet_hash": wert, **zusatz})
        elif bisher != wert or vis_offen:
            gruppe["geaendert"].append({"pfad": rel, "verarbeitet_hash": wert, "bisher": bisher, **zusatz})
        else:
            verarbeitet_anzahl += 1
    for gruppe in GRUPPEN.values():
        for status, eintraege in ergebnis[gruppe].items():
            ergebnis[gruppe][status] = [e for e in eintraege if im_filter(e["pfad"], ordner, von, bis)]
    ergebnis["filter"] = {"ordner": list(ordner or []), "von": von, "bis": bis}
    ergebnis["zurueckgestellt"] = zurueckgestellte_entnehmen(vault, ergebnis)

    ziele = bestand.linkziele()
    frisch = frische_quellen_entnehmen(vault, bestand, ziele, ergebnis, ruhezeit_sekunden)
    bewegungen = erkenne_quellen_bewegungen(
        vault, bestand, ziele, ordner, von, bis, ruhezeit_sekunden=ruhezeit_sekunden, frische_pfade=frisch
    )
    ergebnis["quellen_bewegungen"] = bewegungen
    ergebnis["dateianhaenge"] = offene_dateianhaenge(
        bestand, ziele, ordner, von, bis, ruhezeit_sekunden=ruhezeit_sekunden, frische_anhaenge=frisch
    )
    ergebnis["in_bearbeitung"] = sorted(dict.fromkeys(frisch))
    ergebnis["unfertig_leer"] = unfertige_vorlagen_entnehmen(bestand, ergebnis)
    ergebnis["nachbarn_im_ordner"] = nachbarn_im_ordner_finden(bestand, ergebnis)
    ergebnis["ruhezeit_minuten"] = round(ruhezeit_sekunden / 60, 2) if ruhezeit_sekunden else 0
    ausgenommen = (
        set(ergebnis["zurueckgestellt"])
        | set(ergebnis["in_bearbeitung"])
        | set(ergebnis["unfertig_leer"])
    )
    betroffen, ohne_quelle, mehrdeutig, offen = [], [], [], []
    for rel, text in sorted(bestand.texte.items()):
        quellen, mehrdeutige, offene = analysiere_seite(text, rel, ziele)
        if not quellen and typ(text) == "insight":
            ohne_quelle.append(rel)
        mehrdeutig += [{"seite": rel, **eintrag} for eintrag in mehrdeutige]
        offen += [{"seite": rel, "link": link} for link in offene]
        geaendert = [
            {"pfad": q, "status": s} for q in quellen
            if q not in ausgenommen and (s := bestand.status(q)) == "geaendert"
        ]
        gemeldet = {quelle["pfad"] for quelle in geaendert}
        for eintrag in dateianhang_quellen(text, rel, bestand, ziele, ergebnis["dateianhaenge"]):
            if eintrag["pfad"] not in ausgenommen and eintrag["status"] in ("geaendert", "ungeprueft") and eintrag["pfad"] not in gemeldet:
                geaendert.append(eintrag)
                gemeldet.add(eintrag["pfad"])
        if geaendert:
            betroffen.append({"seite": rel, "quellen": geaendert})
    ergebnis.update({
        "betroffene_seiten": betroffen,
        "konfliktkopien": konfliktkopien_finden(bestand.dateien),
        "warnungen": {"ohne_quellenlink": ohne_quelle, "mehrdeutig": mehrdeutig, "nicht_aufloesbar": offen},
        "stand": {"verarbeitet": verarbeitet_anzahl, "gesamt": len(bestand.erfasst), "letzter_lauf": letzter_lauf_kurz(vault)},
    })
    if merke_stand:
        merke_scan_stand(vault, bestand)
    return ergebnis


def frische_quellen_entnehmen(vault, bestand, ziele, ergebnis, ruhezeit_sekunden):
    """Nimmt frisch geänderte Quellen (< Ruhezeit) aus neu und geändert heraus; liefert ihre Pfade."""
    if not ruhezeit_sekunden or ruhezeit_sekunden <= 0:
        return []
    eigene = eigen_geschriebene_pfade(vault)
    pfade = []
    for gruppe in GRUPPEN.values():
        for status in ("neu", "geaendert"):
            behalten = []
            for eintrag in ergebnis[gruppe][status]:
                if ist_quelle_in_bearbeitung(bestand, ziele, eintrag["pfad"], ruhezeit_sekunden, eigene):
                    pfade.append(eintrag["pfad"])
                else:
                    behalten.append(eintrag)
            ergebnis[gruppe][status] = behalten
    return pfade


def zurueckgestellte_entnehmen(vault, ergebnis):
    """Nimmt Eingangsnotizen mit `verarbeiten: nein` aus neu und geändert heraus; liefert ihre Pfade."""
    pfade = []
    for gruppe in GRUPPEN.values():
        for status in ("neu", "geaendert"):
            behalten = []
            for eintrag in ergebnis[gruppe][status]:
                if ist_zurueckgestellt(vault, eintrag["pfad"]):
                    pfade.append(eintrag["pfad"])
                else:
                    behalten.append(eintrag)
            ergebnis[gruppe][status] = behalten
    return pfade


def befehl_scan(vault, als_json, kurz, ordner=None, von=None, bis=None, inklusive_insights=False,
                ruhezeit_minuten=RUHEZEIT_MINUTEN):
    sekunden = _ruhezeit_sekunden_pruefen(ruhezeit_minuten)
    ergebnis = scan(vault, filter_ordner(vault, ordner), von, bis, inklusive_insights, ruhezeit_sekunden=sekunden)
    print(json.dumps(ergebnis, ensure_ascii=False, indent=2) if als_json else scan_text(ergebnis, kurz))
    return 0


def _offene_importquellen_pruefen(vault, importquellen, import_ruhezeit_sekunden):
    """Filtert konfigurierte Importquellen auf solche mit tatsächlich neuen/geänderten Quelldateien."""
    if not importquellen:
        return []
    from import_sync import has_pending_import_changes

    return [
        eintrag for eintrag in importquellen
        if has_pending_import_changes(
            eintrag["quelle"], vault, eintrag["name"], min_age_seconds=import_ruhezeit_sekunden,
            extra_excludes=eintrag.get("excludes") or (),
        )
    ]


def vorab_pruefen(vault, ordner=None, von=None, bis=None, ohne_importcheck=False, repo_root=None,
                  ruhezeit_sekunden=RUHEZEIT_SEKUNDEN, import_ruhezeit_sekunden=None):
    """Rein lesender Schnellcheck vor lauf-start: prüft Sperre, Importquellen und offene Quellen/Anhänge."""
    if import_ruhezeit_sekunden is None:
        import_ruhezeit_sekunden = IMPORT_RUHEZEIT_SEKUNDEN if ruhezeit_sekunden == RUHEZEIT_SEKUNDEN else ruhezeit_sekunden
    sperre = aktive_sperre_info(vault)
    alle_importe = [] if ohne_importcheck else importquellen_lesen(repo_root)
    offene_importe = (
        [] if sperre is not None or ohne_importcheck
        else _offene_importquellen_pruefen(vault, alle_importe, import_ruhezeit_sekunden)
    )
    ergebnis = scan(vault, filter_ordner(vault, ordner), von, bis, inklusive_insights=False,
                    merke_stand=False, ruhezeit_sekunden=ruhezeit_sekunden)
    beweg = ergebnis["quellen_bewegungen"]
    verschoben_offen = sum(1 for e in beweg["verschoben"] if e["verlinkt_in"])
    entfernt_offen = sum(1 for e in beweg["entfernt"] if e["verlinkt_in"])
    anzahlen = {
        "quellen_neu": len(ergebnis["quellen"]["neu"]),
        "quellen_geaendert": len(ergebnis["quellen"]["geaendert"]),
        "quellen_verschoben": len(beweg["verschoben"]),
        "quellen_entfernt": len(beweg["entfernt"]),
        "importe_neu": len(ergebnis["importe"]["neu"]),
        "importe_geaendert": len(ergebnis["importe"]["geaendert"]),
        "dateianhaenge": len(ergebnis["dateianhaenge"]),
        "betroffene_seiten": len(ergebnis["betroffene_seiten"]),
        "konfliktkopien": len(ergebnis.get("konfliktkopien") or []),
        "in_bearbeitung": len(ergebnis.get("in_bearbeitung") or []),
        "unfertig_leer": len(ergebnis.get("unfertig_leer") or []),
        "zurueckgestellt": len(ergebnis.get("zurueckgestellt") or []),
    }
    offene_arbeit = (
        any(
            anzahlen[k] > 0
            for k in ("quellen_neu", "quellen_geaendert", "importe_neu", "importe_geaendert",
                      "dateianhaenge", "betroffene_seiten", "konfliktkopien")
        )
        or verschoben_offen > 0
        or entfernt_offen > 0
    )
    wartet_auf_ruhe = bool(ruhezeit_sekunden > 0 and anzahlen["in_bearbeitung"] > 0)
    handlungsbedarf = offene_arbeit and not wartet_auf_ruhe
    aktion = (
        "AKTIVER_LAUF" if sperre is not None
        else "IMPORT_PRUEFEN" if offene_importe
        else "LAUF_STARTEN" if handlungsbedarf
        else "KEIN_LAUF_NOETIG"
    )
    return {
        "aktion": aktion,
        "handlungsbedarf": handlungsbedarf,
        "wartet_auf_ruhe": wartet_auf_ruhe and offene_arbeit,
        "aktiver_lauf": sperre,
        "importquellen": alle_importe,
        "importquellen_offen": offene_importe,
        "ruhezeit_minuten": ergebnis["ruhezeit_minuten"],
        "anzahlen": anzahlen,
    }


def befehl_vorab(vault, als_json, ordner=None, von=None, bis=None, ohne_importcheck=False,
                 ruhezeit_minuten=None):
    sekunden = _ruhezeit_sekunden_pruefen(ruhezeit_minuten)
    import_sekunden = IMPORT_RUHEZEIT_SEKUNDEN if ruhezeit_minuten is None else sekunden
    bericht = vorab_pruefen(
        vault, ordner, von, bis, ohne_importcheck=ohne_importcheck,
        ruhezeit_sekunden=sekunden, import_ruhezeit_sekunden=import_sekunden,
    )
    print(json.dumps(bericht, ensure_ascii=False, indent=2) if als_json else vorab_text(bericht))
    return 4 if bericht["aktion"] == "AKTIVER_LAUF" else 0


def freigabe_pruefen(freigabe):
    """Leere Freigabe ist keine Freigabe; liefert den bereinigten Grund oder None."""
    if freigabe is None:
        return None
    grund = freigabe.strip()
    if not grund:
        raise Abbruch("--freigabe braucht einen Grund (was der Nutzer bestätigt hat).")
    return grund


def befehl_dateien(vault, praefixe, alle, von=None, bis=None, freigabe=None, inklusive_typen=None,
                   ohne_on_demand=False):
    """Listet Markdown-Dateien unter den Präfixen, ohne `8 📂 Archiv` sowie ohne in `brain.json`
    geschützte Ordner und Typen. Mit `--alle` auch Anhänge (mit `--ohne-on-demand` ohne On-Demand-Materialordner)."""
    freigabe = freigabe_pruefen(freigabe)
    if inklusive_typen and not freigabe:
        raise Abbruch("--inklusive-typ erfordert --freigabe \"<Grund>\" (nur nach Auftrag durch den Nutzer).")
    bestand = dateien_im_vault(vault)
    praefixe = filter_ordner(vault, praefixe) or [""]
    ausgelassen = 0
    for rel, pfad in sorted(bestand.items()):
        if not any(rel.startswith(p) for p in praefixe) or (not alle and not rel.endswith(".md")):
            continue
        if ohne_on_demand and not rel.endswith(".md") and ist_on_demand_material(vault, rel):
            continue
        if (ist_archivpfad(rel) or ist_geschuetzter_ordner(vault, rel)) and not freigabe:
            ausgelassen += 1
            continue
        if rel.endswith(".md") and ist_geschuetzter_typ(vault, typ(lies(pfad)), inklusive_typen or ()):
            ausgelassen += 1
            continue
        if not im_filter(rel, None, von, bis):
            continue
        print(rel)
    if freigabe:
        print(f"# mit Freigabe (inkl. Archiv/Schutz): {freigabe}", file=sys.stderr)
    else:
        print(f"# ausgelassen (Archiv/geschützt, nur nach Freigabe): {ausgelassen}", file=sys.stderr)
    return 0


def neue_daten(ziel, rel, von, aus_stdin, ersetze, durch, neu, basis_bytes=None):
    """Neuer Dateiinhalt: aus einer Datei, von stdin oder als Ersetzung im aktuellen Text (jede Stelle genau einmal)."""
    if [bool(von), bool(aus_stdin), bool(ersetze or durch)].count(True) != 1:
        raise Abbruch("Genau eine Quelle für den neuen Inhalt angeben: --von, --stdin oder --ersetze/--durch.")
    if von:
        return Path(von).read_bytes()
    if aus_stdin:
        return sys.stdin.buffer.read()
    if neu or basis_bytes is None:
        raise Abbruch(f"--ersetze braucht eine vorhandene Datei: {rel}")
    if len(ersetze or []) != len(durch or []):
        raise Abbruch("Zu jedem --ersetze gehört genau ein --durch (gleiche Reihenfolge).")
    try:
        text = basis_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise Abbruch(f"{rel} ist kein gültiges UTF-8; --ersetze nicht möglich.")
    for alt, ersatz in zip(ersetze, durch):
        if not alt:
            raise Abbruch("--ersetze darf nicht leer sein.")
        stelle = alt if alt in text else nfc(alt)
        anzahl = text.count(stelle)
        if anzahl != 1:
            raise Abbruch(f"--ersetze muss genau eine Stelle in {rel} treffen, gefunden: {anzahl}. "
                          f"Nichts geschrieben. Gesucht: {alt[:80]!r}")
        text = text.replace(stelle, ersatz)
    return text.encode("utf-8")


def pruefe_schreibinhalt(vault, rel, alt_text, neu_text, freigabe):
    """Prüft Status- und Teamwissen-Regeln vor dem Schreiben."""
    if rel.startswith(INSIGHTS_ORDNER) and not freigabe:
        verstoss = status_verstoss(alt_text, neu_text)
        if verstoss:
            raise Abbruch(f"Konflikt in {rel}: {verstoss}. Nichts geschrieben. "
                          "Nach ausdrücklicher Bestätigung durch den Nutzer: --freigabe \"<Grund>\".", 3)
    if not rel.startswith(TEAMWISSEN_BEREICHE):
        return
    fm = FRONTMATTER.match(neu_text)
    if fm and re.search(r"\{(?:\+\+|--|~~|>>)", fm.group(1)):
        raise Abbruch(f"CriticMarkup im Frontmatter von {rel} ist nicht erlaubt. Nichts geschrieben.", 5)
    if not freigabe and not rel.endswith(BEGLEITNOTIZ_ENDUNG):
        meldungen = teamwissen_verstoesse(alt_text, neu_text, vault, rel)
        if meldungen:
            if rel.startswith(WIKI_ORDNER) and not wiki_als_vorschlag(vault):
                hinweis_zeile = (
                    "\nIm 3 📖 Wiki direkt mit Quellenbeleg (`[[Quelle|↗]]`) und ohne CriticMarkup schreiben "
                    "(Unsicherheiten erkennbar im Satz formulieren, Unbelegtes unter „Für euch“ nennen; "
                    "`> [!kommentar]`-Blöcke unverändert lassen) "
                    "oder nach ausdrücklicher Bestätigung durch den Nutzer mit --freigabe \"<Grund>\" schreiben."
                )
                kopf = f"Schreibregel im Wiki verletzt: {rel}. Nichts geschrieben.\n- "
            else:
                hinweis_zeile = (
                    "\nFassung anpassen (Änderungen an bestehendem Text als CriticMarkup-Vorschlag), Unklares im Bericht unter „Für euch“ nennen "
                    "oder nach ausdrücklicher Bestätigung durch den Nutzer direkt mit --freigabe \"<Grund>\" schreiben."
                )
                kopf = f"Nur als Vorschlag: {rel}. Nichts geschrieben.\n- "
            raise Abbruch(kopf + "\n- ".join(meldungen) + hinweis_zeile, 5)
    if not alt_text:
        seitenverzeichnis_abfragen(vault)


def befehl_schreiben(vault, angabe, von, neu, freigabe=None, offen=False,
                     aus_stdin=False, ersetze=None, durch=None):
    freigabe = freigabe_pruefen(freigabe)
    rel = vault_pfad(vault, angabe)
    ziel = auf_platte(vault, rel)
    if os.path.islink(ziel):
        raise Abbruch(f"Ziel ist ein symbolischer Link, wird nicht beschrieben: {rel}")
    alt_bytes = pruefe_sperrstand(vault, rel, ziel)
    if neu and os.path.lexists(ziel):
        raise Abbruch(f"Konflikt: {rel} existiert bereits. Nichts geschrieben.", 3)
    if not neu and alt_bytes is None:
        raise Abbruch(f"Konflikt: {rel} existiert nicht (mehr). Nichts geschrieben.", 3)
    daten = neue_daten(ziel, rel, von, aus_stdin, ersetze, durch, neu, basis_bytes=alt_bytes)
    neu_text = nfc(daten.decode("utf-8", "replace"))
    alt_text = nfc(alt_bytes.decode("utf-8", "replace")) if alt_bytes is not None else ""
    grund = schreibrecht(rel, vault=vault, alt_text=alt_text, neu_text=neu_text)
    if grund in (EINGANG_GRUND, IMPORTE_GRUND) and eingang_ausnahme(
        rel, alt_text, neu_text, ist_neu=alt_bytes is None
    ):
        grund = None
    if grund and freigabe and not versteckt(rel):
        grund = None
    if grund:
        raise Abbruch(f"Keine Schreibrechte für {rel}: {grund}. Nichts geschrieben. "
                      "Nach ausdrücklicher Bestätigung durch den Nutzer: --freigabe \"<Grund>\".")
    pruefe_schreibinhalt(vault, rel, alt_text, neu_text, freigabe)
    dateiimport = erfasst(rel) and zone(rel) == IMPORTE and ist_dateiimport(neu_text)
    if dateiimport:
        original_hash(neu_text, rel)
    neue_eingangsquelle = (
        alt_bytes is None
        and rel.startswith(EINGANG_ORDNER)
        and not rel.endswith(BEGLEITNOTIZ_ENDUNG)
    )
    hinweis = "nicht erfasst"
    if erfasst(rel):
        if (
            not dateiimport
            and not neue_eingangsquelle
            and not offen
            and not ist_vision_offen(neu_text)
            and not ist_leere_vorlage(neu_text, rel)
            and not ist_geschuetzter_typ(vault, typ(neu_text))
        ):
            wert = quellen_hash(neu_text, vault=vault)
            neu_text = setze_verarbeitet_hash(neu_text, wert)
            daten = neu_text.encode("utf-8")
            hinweis = f"{VERARBEITET_FELD} gesetzt ({wert})"
        else:
            hinweis = "bleibt bis `erledigt` unverarbeitet"

    def pruefen():
        if neu:
            if os.path.lexists(ziel):
                raise Abbruch(f"Konflikt: {rel} existiert bereits. Nichts geschrieben.", 3)
            return
        if not ziel.is_file() or ziel.read_bytes() != alt_bytes:
            raise Abbruch(f"Konflikt: {rel} wurde parallel geändert. Nichts geschrieben.", 3)

    if freigabe:
        print(f"Mit Freigabe geschrieben: {rel} – {freigabe}", file=sys.stderr)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    atomar_schreiben(ziel, daten, nur_neu=neu, pruefung=pruefen)
    aktualisiere_sperrstand(vault, rel, daten, alt_bytes=alt_bytes, freigabe=freigabe)
    print(f"Geschrieben: {rel} ({hinweis})")
    return 0


def befehl_erledigt(vault, angaben):
    """Markiert gelesene Quellen in Eingang und Importen durch `verarbeitet_hash` im Frontmatter als verarbeitet."""
    pruefe_fremde_sperre(vault)
    konflikte, fehler = [], []
    for angabe in angaben:
        rel = vault_pfad(vault, angabe)
        ziel = auf_platte(vault, rel)
        if not ziel.is_file():
            konflikte.append(f"{rel}: Datei fehlt; nicht als verarbeitet markiert.")
            continue
        if not erfasst(rel):
            fehler.append(f"{rel}: wird nicht erfasst (nur Markdown-Quellen in Eingang und Importen).")
            continue
        try:
            alt_bytes = pruefe_sperrstand(vault, rel, ziel)
        except Abbruch as konf:
            konflikte.append(str(konf))
            continue
        alt_text = nfc(alt_bytes.decode("utf-8", "replace"))
        if ist_geschuetzter_ordner(vault, rel) or ist_geschuetzter_typ(vault, typ(alt_text)):
            fehler.append(f"{rel}: geschützter Ordner oder Typ laut brain.json; nicht als verarbeitet markiert.")
            continue
        if ist_vision_offen(alt_text):
            fehler.append(
                f"{rel}: visuelle Auswertung noch offen (zuerst mit visuell_zu_markdown.py abschließen)."
            )
            continue
        if ist_leere_vorlage(alt_text, rel):
            fehler.append(
                f"{rel}: leere Vorlage ohne Inhalt; nicht als verarbeitet markiert."
            )
            continue
        if zone(rel) == IMPORTE and ist_dateiimport(alt_text):
            original_hash(alt_text, rel)
        wert = quellen_hash(alt_text, vault=vault)
        if verarbeitet_hash_lesen(alt_text) != wert:
            neu_text = setze_verarbeitet_hash(alt_text, wert)
            daten = neu_text.encode("utf-8")
            try:
                atomar_schreiben(
                    ziel, daten,
                    pruefung=lambda z=ziel, b=alt_bytes, r=rel: (
                        None if z.is_file() and z.read_bytes() == b
                        else (_ for _ in ()).throw(Abbruch(f"{r}: wurde parallel geändert.", 3))
                    ),
                )
            except Abbruch as konf:
                konflikte.append(str(konf))
                continue
            aktualisiere_sperrstand(vault, rel, daten, alt_bytes=alt_bytes)
        print(f"Erledigt: {rel} [{wert}]")
    for meldung in konflikte:
        print(f"Konflikt: {meldung}", file=sys.stderr)
    for meldung in fehler:
        print(f"Fehler: {meldung}", file=sys.stderr)
    if not konflikte and not fehler and angaben:
        aktualisiere_quellenregister_bewahrend(vault)
    return 3 if konflikte else 2 if fehler else 0


def befehl_check(vault, angabe, als_json, inklusive_insights=False):
    rel = vault_pfad(vault, angabe)
    if ist_gesperrter_pfad(vault, rel):
        raise Abbruch(f"Geschützter Pfad (Archiv oder brain.json): {rel}. Wird nicht gelesen.", 2)
    if rel.startswith(INSIGHTS_ORDNER) and not inklusive_insights:
        raise Abbruch(f"KI-Insight außerhalb des Standardumfangs: {rel}. "
                      "Nur im passenden Lauf mit --inklusive-insights prüfen.")
    pfad = auf_platte(vault, rel)
    if not pfad.is_file():
        raise Abbruch(f"Seite nicht gefunden: {rel}")
    bestand = Bestand(vault, inklusive_insights=inklusive_insights)
    ziele = bestand.linkziele()
    text = lies(pfad)
    quellen, mehrdeutig, offen = analysiere_seite(text, rel, ziele)
    eintraege = [{"pfad": q, "status": bestand.status(q) or "nicht erfasst"} for q in quellen]
    nach_pfad = {e["pfad"]: e for e in eintraege}
    anhaenge = offene_dateianhaenge(bestand, ziele, ruhezeit_sekunden=0)
    for eintrag in dateianhang_quellen(text, rel, bestand, ziele, anhaenge):
        bisher = nach_pfad.get(eintrag["pfad"])
        if bisher and bisher["status"] in ("aktuell", "nicht erfasst"):
            bisher["status"] = eintrag["status"]
        elif not bisher:
            eintraege.append(eintrag)
    veraltet = [e for e in eintraege if e["status"] in ("neu", "geaendert", "ungeprueft")]
    ergebnis = {
        "seite": rel,
        "seite_status": bestand.status(rel) or "nicht erfasst",
        "quellen": eintraege,
        "veraltet": bool(veraltet),
        "mehrdeutig": mehrdeutig,
        "nicht_aufloesbar": offen,
    }
    if als_json:
        print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    else:
        print(f"Seite: {rel} (selbst: {STATUS_TEXT.get(ergebnis['seite_status'], ergebnis['seite_status'])})")
        print(f"Verlinkte Quellen: {len(eintraege)}")
        for eintrag in eintraege:
            print(f"  {STATUS_TEXT.get(eintrag['status'], eintrag['status']):<13} {eintrag['pfad']}")
        for eintrag in mehrdeutig:
            print(f"  Hinweis: [[{eintrag['link']}]] ist mehrdeutig, gewählt: {eintrag['gewaehlt']}")
        for link in offen:
            print(f"  Hinweis: [[{link}]] ist nicht auflösbar")
        if veraltet:
            print(f"Ergebnis: möglicherweise veraltet ({len(veraltet)} Quelle(n) neu, geändert oder ungeprüft).")
        else:
            print("Ergebnis: aktuell.")
    return 1 if veraltet else 0


def standard_vault():
    """Findet den Vault standardmäßig: `PKM_VAULT`, `MOMENTUM_BRAIN_VAULT`, `.vault-path` im Repo-Root oder `<Repo>/PKM`."""
    for var in ("PKM_VAULT", "MOMENTUM_BRAIN_VAULT"):
        env = (os.environ.get(var) or "").strip().strip('"').strip("'")
        if env:
            return Path(os.path.expandvars(env)).expanduser()
    repo_root = Path(__file__).resolve().parents[4]
    konfig = repo_root / ".vault-path"
    if konfig.is_file():
        for zeile in konfig.read_text(encoding="utf-8-sig").splitlines():
            pfad = zeile.strip().strip('"').strip("'")
            if pfad and not pfad.startswith("#"):
                return Path(os.path.expandvars(pfad)).expanduser()
    return repo_root / "PKM"


def json_option(parser):
    parser.add_argument("--json", action="store_true")


def insights_option(parser, hilfe="auch KI-Insights lesen und prüfen (Standard: nur Teamwissen)"):
    parser.add_argument("--inklusive-insights", action="store_true", help=hilfe)


def neuer_befehl(befehle, name, hilfe, aufruf):
    """Legt einen Unterbefehl an; `aufruf(vault, args)` führt ihn aus und liefert den Exit-Code."""
    parser = befehle.add_parser(name, help=hilfe)
    parser.set_defaults(aufruf=aufruf)
    return parser


def baue_erledigt_parser(befehle):
    erledigt = neuer_befehl(befehle, "erledigt", "Quellen durch verarbeitet_hash im Frontmatter als verarbeitet markieren",
                            lambda vault, a: befehl_erledigt(vault, a.pfade))
    erledigt.add_argument("pfade", nargs="+", metavar="PFAD")


def _baue_schreiben_parser(befehle):
    schreiben = neuer_befehl(
        befehle, "schreiben", "Datei schreiben (im Lauf mit automatischem Konfliktschutz)",
        lambda vault, a: befehl_schreiben(vault, a.pfad, a.von, a.neu, a.freigabe, a.offen,
                                          a.aus_stdin, a.ersetze, a.durch))
    schreiben.add_argument("pfad")
    schreiben.add_argument("--von", metavar="DATEI", help="Datei mit dem neuen Inhalt")
    schreiben.add_argument("--stdin", action="store_true", dest="aus_stdin",
                           help="neuen Inhalt von der Standardeingabe lesen")
    schreiben.add_argument("--ersetze", action="append", metavar="ALT",
                           help="Stelle im aktuellen Text, die genau einmal vorkommt (wiederholbar, mit --durch; "
                                "bei führendem '-' als --ersetze=ALT)")
    schreiben.add_argument("--durch", action="append", metavar="NEU", help="Ersatz zum jeweiligen --ersetze")
    schreiben.add_argument("--freigabe", metavar="GRUND",
                           help="Schreibgrenzen für diesen Aufruf aufheben – nur nach ausdrücklicher Bestätigung durch den Nutzer")
    schreiben.add_argument("--offen", action="store_true",
                           help="Quelle im Eingang oder in Importen noch nicht als verarbeitet markieren; erst `erledigt` setzt verarbeitet_hash")
    schreiben.add_argument("--neu", action="store_true", help="Datei darf noch nicht existieren")


def _baue_scan_und_dateien_parser(befehle):
    scan_parser = neuer_befehl(
        befehle, "scan", "Änderungen seit dem letzten Lauf melden",
        lambda vault, a: befehl_scan(vault, a.json, a.kurz, a.ordner, a.von, a.bis,
                                     a.inklusive_insights, a.ruhezeit))
    json_option(scan_parser)
    scan_parser.add_argument("--kurz", action="store_true", help="nur Anzahlen")
    insights_option(scan_parser)
    scan_parser.add_argument("--ordner", nargs="+", metavar="ORDNER", help="nur Quellen unter diesen Ordnern (Tranche)")
    dateien_parser = neuer_befehl(
        befehle, "dateien", "Dateien unter Präfixen auflisten, ohne 8 📂 Archiv und geschützte Zonen",
        lambda vault, a: befehl_dateien(vault, a.praefixe, a.alle, a.von, a.bis, a.freigabe,
                                        a.inklusive_typ, a.ohne_on_demand))
    dateien_parser.add_argument("praefixe", nargs="*", metavar="ORDNER")
    dateien_parser.add_argument("--alle", action="store_true", help="auch Anhänge, nicht nur Markdown")
    dateien_parser.add_argument("--ohne-on-demand", action="store_true",
                                help="Nicht-Markdown-Dateien in On-Demand-Materialordnern (📊 Präsentationen, 📚 Material) auslassen")
    dateien_parser.add_argument("--freigabe", metavar="GRUND",
                                help="auch 8 📂 Archiv und geschützte Zonen listen – nur nach Bestätigung durch den Nutzer")
    dateien_parser.add_argument("--inklusive-typ", action="append", default=[], metavar="TYP",
                                help="geschützten Typ aus brain.json (z. B. journal) mit --freigabe einbeziehen")
    seitencheck_parser = neuer_befehl(
        befehle, "seitencheck", "Teamwissen-Seitenverzeichnis (Namen, Aliase, Summaries, Status) ausgeben",
        lambda vault, a: befehl_seitencheck(vault, kompakt=a.kompakt))
    seitencheck_parser.add_argument(
        "--kompakt", action="store_true",
        help="kompakte einzeilige Übersicht ohne `(Inhalt)`-Begleitnotizen (< 20 KB)")
    vorab_parser = neuer_befehl(
        befehle, "vorab", "rein lesender Schnellcheck vor lauf-start (Sperre, Importquellen, Handlungsbedarf)",
        lambda vault, a: befehl_vorab(vault, a.json, a.ordner, a.von, a.bis, a.ohne_importcheck, a.ruhezeit))
    json_option(vorab_parser)
    vorab_parser.add_argument("--ordner", nargs="+", metavar="ORDNER", help="nur Quellen unter diesen Ordnern")
    vorab_parser.add_argument("--ohne-importcheck", action="store_true",
                              help="Importquellen aus .import-sources überspringen (nach import_sync)")
    scan_parser.add_argument(
        "--ruhezeit", type=float, default=RUHEZEIT_MINUTEN, metavar="MINUTEN",
        help=f"Dateien überspringen, die vor weniger als N Minuten geändert wurden (Standard: {RUHEZEIT_MINUTEN}; 0 = sofort)",
    )
    vorab_parser.add_argument(
        "--ruhezeit", type=float, default=None, metavar="MINUTEN",
        help=f"Ruhezeit in Minuten überschreiben (Standard: {RUHEZEIT_MINUTEN} Eingang, {IMPORT_RUHEZEIT_MINUTEN} Importquellen; 0 = sofort)",
    )
    for p in (scan_parser, dateien_parser, vorab_parser):
        p.add_argument("--von", metavar="YYYY-MM-DD", help="nur Pfade mit Datum ab diesem Tag")
        p.add_argument("--bis", metavar="YYYY-MM-DD", help="nur Pfade mit Datum bis zu diesem Tag")


def baue_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--vault", type=Path, default=standard_vault(), help="Vault-Wurzel")
    befehle = parser.add_subparsers(dest="befehl", required=True)
    _baue_scan_und_dateien_parser(befehle)

    _baue_schreiben_parser(befehle)
    baue_erledigt_parser(befehle)

    zitate_parser = neuer_befehl(
        befehle, "zitate", "wörtliche Ausschnitte in Belegen gegen die Quellen prüfen",
        lambda vault, a: befehl_zitate(vault, a.seiten, a.json, a.inklusive_insights))
    zitate_parser.add_argument("seiten", nargs="*", metavar="SEITE", help="ohne Angabe: alle Seiten im Teamwissen")
    insights_option(zitate_parser, "auch KI-Insights ohne Seitenangabe einbeziehen")
    json_option(zitate_parser)

    bericht = neuer_befehl(befehle, "bericht", "Pfad des Wochen- oder Monatsberichts nennen",
                           lambda vault, a: befehl_bericht(vault, a.datum, a.monat, a.json))
    bericht.add_argument("--datum", metavar="YYYY-MM-DD", help="Stichtag (Standard: heute)")
    bericht.add_argument("--monat", action="store_true", help="Monatsbericht statt Wochenbericht")
    json_option(bericht)

    pruefen = neuer_befehl(befehle, "pruefen", "Teamwissen prüfen, offene Vorschläge zählen (ändert nichts)",
                           lambda vault, a: befehl_pruefen(vault, a.json, a.inklusive_insights))
    json_option(pruefen)
    insights_option(pruefen)
    pflege = neuer_befehl(befehle, "pflege", "lesende Pflegefakten: Teamwissen-Backlinks, Originale, Kandidaten und Umfang",
                          lambda vault, a: befehl_pflege(vault, a.json))
    json_option(pflege)

    check = neuer_befehl(befehle, "check", "prüfen, ob die Quellen einer Seite unverändert sind",
                         lambda vault, a: befehl_check(vault, a.seite, a.json, a.inklusive_insights))
    check.add_argument("seite")
    json_option(check)
    insights_option(check, "KI-Insight ausdrücklich in die Prüfung einbeziehen")

    zuletzt_parser = neuer_befehl(
        befehle, "zuletzt", "zuletzt bearbeitete Seiten mit Kurzbeschreibung (ändert nichts)",
        lambda vault, a: befehl_zuletzt(vault, a.anzahl, a.json, a.inklusive_insights))
    zuletzt_parser.add_argument("--anzahl", type=int, default=30)
    json_option(zuletzt_parser)
    insights_option(zuletzt_parser, "KI-Insights ebenfalls anzeigen (Standard: nur Teamwissen)")

    index_parser = neuer_befehl(
        befehle, "index", "seitenindex.txt aktualisieren oder (mit --ohne-zettelkasten) rein lesend für Team-Brain ausgeben",
        lambda vault, a: befehl_index(vault, a.json, a.stdout, a.ohne_zettelkasten))
    json_option(index_parser)
    index_parser.add_argument("--stdout", action="store_true", help="nur ausgeben, seitenindex.txt nicht schreiben")
    index_parser.add_argument("--ohne-zettelkasten", action="store_true",
                              help="nur Team-Brain-Bereiche (ohne 7 🗃️ Zettelkasten) rein lesend ausgeben")

    start = neuer_befehl(befehle, "lauf-start", "Hinweis-Sperre (`aktiver_lauf.json`) und Datei-Stand vor dem Lauf anlegen",
                         lambda vault, a: befehl_lauf_start(vault, a.force))
    start.add_argument("--force", action="store_true", help="vorhandene aktive Lauf-Datei übergehen, auch eine junge")
    ende = neuer_befehl(befehle, "lauf-ende", "Lauf prüfen, `letzter_lauf.json` schreiben und Sperrdatei entfernen",
                        lambda vault, a: befehl_lauf_ende(vault, a.lauf))
    ende.add_argument("--lauf", metavar="KENNUNG", help="erwartete Lauf-ID aus lauf-start verifizieren")
    nachziehen = neuer_befehl(
        befehle, "quellen-nachziehen",
        "Verweise auf verschobene/umbenannte Eingangs-Quellen zonenkonform nachziehen (Vorschau, mit --apply schreiben)",
        lambda vault, a: befehl_quellen_nachziehen(vault, a.apply, a.json, a.inklusive_insights))
    nachziehen.add_argument("--apply", action="store_true", help="Änderungen schreiben (ohne --apply nur Vorschau)")
    json_option(nachziehen)
    insights_option(nachziehen)
    return parser


def main(argv=None):
    for strom in (sys.stdout, sys.stderr):  # Windows-Konsole: Emoji in Pfaden ausgeben können
        if hasattr(strom, "reconfigure"):
            try:
                strom.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass
    parser = baue_parser()
    args = parser.parse_args(argv)
    vault = args.vault.resolve()
    if not vault.is_dir():
        parser.error(f"Vault nicht gefunden: {vault}")
    try:
        return args.aufruf(vault, args)
    except Abbruch as fehler:
        print(fehler, file=sys.stderr)
        return fehler.code
    except (OSError, UnicodeError) as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
