"""Auswertungen: wörtliche Zitate in Belegen, Berichte und zuletzt bearbeitete Seiten."""

import json
import posixpath
import re
from collections import defaultdict
from datetime import datetime

from brain_grundlagen import (
    ANHANG_STATUS_TEXT, ARBEITSRAUM_ORDNER, Abbruch, CHANGELOGS, EINGANG_ORDNER, GETEILT_ORDNER,
    IMPORTE_ORDNER, INDEX_BEREICHE, INSIGHTS_ORDNER, MARKDOWN_LINK, OUTPUTS_ORDNER, RUHEZEIT_MINUTEN,
    SEITENINDEX_DATEI, SPERRE, STATUS_TEXT, SYSTEM_ORDNER, VERARBEITUNG, WIKILINK, WIKI_ORDNER,
    ZETTELKASTEN_ORDNER, annehmen, atomar_schreiben, auf_platte, ist_archivpfad, jetzt, lies, links,
    ohne_code, pfad_datum, pruefsumme, vault_pfad, zone,
)
from brain_konfig import (
    aktive_index_bereiche, ist_geschuetzter_ordner, ist_geschuetzter_typ, ist_on_demand_material,
    lade_brain_konfig, ohne_geschuetzte_abschnitte,
)
from brain_seiten import (
    Bestand, FRONTMATTER, aliase_lesen, dateien_in_bereichen, feld_roh, frontmatter_bloecke,
    ist_zurueckgestellt, koerper, seitenstatus, summary_lesen, typ,
)


ZITAT = re.compile(r"„([^“\n]{3,600})“")
AUSLASSUNG = re.compile(r"\s*(?:…|\.\.\.|\[…\]|\[\.\.\.\])\s*")
ZITAT_MINDESTWOERTER = 2  # auch kurze Zitate prüfen; einzelne Wörter sind Begriffe, keine Belege
BEGRIFF_DATEIEN = ("AGENTS.md",)
BEGRIFF_ORDNER = (SYSTEM_ORDNER + "Templates/", VERARBEITUNG + "/")
UEBERSCHRIFT = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)
FETT = re.compile(r"\*\*([^*\n]{2,80})\*\*")
BASE_NAME = re.compile(r"^\s*name:\s*(.+?)\s*$", re.MULTILINE)


def zitat_teile(zitat):
    """Teilstücke eines Zitats zwischen Auslassungen; kurze Stücke nur, wenn sonst nichts bleibt."""
    teile = [s.strip(" .,;:") for s in AUSLASSUNG.split(zitat)]
    return [t for t in teile if len(t) > 3] or [t for t in teile if t]


def normiert(text):
    """Vergleichsform: ohne Hervorhebung, Escapes, Anführungszeichen und Zeilenumbrüche."""
    text = text.replace("**", "").replace("__", "").replace("\\", "")
    text = re.sub(r"[\"“”„‚‘’»«]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def begriffsform(text):
    return normiert(text).strip(" .,;:…").lower()


def begriffe(bestand):
    """Begriffe, die in „…“ stehen, ohne Zitat zu sein: Überschriften, fett Gesetztes und selbst
    Zitiertes in AGENTS und Vorlagen, die Ansichtsnamen der Bases und die Titel aller Seiten."""
    gefunden = set()
    for rel, pfad in bestand.dateien.items():
        if ist_archivpfad(rel):
            continue
        if rel.endswith(".md"):
            gefunden.add(begriffsform(posixpath.basename(rel)[:-3]))
        if rel.endswith("/AGENTS.md") or rel in BEGRIFF_DATEIEN or rel.startswith(BEGRIFF_ORDNER):
            if rel.endswith(".base"):
                gefunden |= {begriffsform(n) for n in BASE_NAME.findall(lies(pfad))}
            elif rel.endswith(".md"):
                text = lies(pfad)
                for muster in (UEBERSCHRIFT, FETT, ZITAT):
                    gefunden |= {begriffsform(t) for t in muster.findall(text)}
    gefunden.discard("")
    return gefunden


def absaetze(zeilen):
    """Nummer des Absatzes je Zeile: Zeilen bis zur nächsten Leerzeile oder Überschrift gehören zusammen."""
    nummern, aktuell = [], 0
    for zeile in zeilen:
        if not zeile.strip() or zeile.lstrip().startswith("#"):
            aktuell += 1
            nummern.append(aktuell)
            aktuell += 1
            continue
        nummern.append(aktuell)
    return nummern


def zitate(vault, angaben=None, inklusive_insights=False):
    """Prüft jedes Zitat „…“ (ab zwei Wörtern) gegen die Quellen (Eingang, Importe), die in derselben
    Zeile oder im selben Absatz verlinkt sind, dazu Blockzitate (`>`) gegen die Quellen im YAML-Feld
    `quellen`. Vorschläge werden in der angenommenen Fassung geprüft, samt Quellenlink aus der
    Begründung. Kein Zitat ist ein Begriff (siehe `begriffe`), ein „…“ mit Wikilink darin und eine
    Überschrift der im Absatz verlinkten Seiten. Ohne Opt-in: alle Seiten im Teamwissen. Insights
    werden nur mit ausdrücklichem Opt-in einbezogen. Ändert nichts."""
    bestand = Bestand(vault, inklusive_insights=inklusive_insights)
    ziele = bestand.linkziele()
    seiten = [vault_pfad(vault, a) for a in angaben] if angaben else sorted(bestand.texte)
    if not inklusive_insights and any(rel.startswith(INSIGHTS_ORDNER) for rel in seiten):
        raise Abbruch("KI-Insights außerhalb des Standardumfangs. "
                      "Nur im passenden Lauf `--inklusive-insights` angeben.")
    quelltexte, ueberschriften_cache = {}, {}
    befunde = []
    bekannt = begriffe(bestand)

    def ist_quelle(pfad):
        return pfad and zone(pfad) is not None and pfad in bestand.dateien

    def quelltext(quelle):
        if quelle not in quelltexte:
            roh = ohne_geschuetzte_abschnitte(vault, lies(bestand.dateien[quelle]))
            quelltexte[quelle] = normiert(roh)
        return quelltexte[quelle]

    def ueberschriften(pfad):
        if pfad not in ueberschriften_cache:
            text = lies(bestand.dateien[pfad]) if pfad.endswith(".md") else ""
            ueberschriften_cache[pfad] = {begriffsform(t) for t in UEBERSCHRIFT.findall(text)}
        return ueberschriften_cache[pfad]

    def pruefe_zitat(rel, nummer, zitat, quellen):
        teile = zitat_teile(zitat)
        gefunden = bool(teile) and any(all(s in quelltext(q) for s in teile) for q in quellen)
        befunde.append({"seite": rel, "zeile": nummer, "zitat": zitat, "quellen": quellen, "gefunden": gefunden})

    for rel in seiten:
        pfad = bestand.dateien.get(rel)
        if pfad is None:
            raise Abbruch(f"Seite nicht gefunden: {rel}")
        text = lies(pfad)
        yaml_quellen = [
            p for p in (ziele.aufloesen(z, rel)[0] for z in links(frontmatter_bloecke(text).get("quellen", "")))
            if ist_quelle(p)
        ]
        zeilen = [annehmen(z, kommentare_behalten=True) for z in koerper(text).splitlines()]
        absatz = absaetze(zeilen)
        # Je Absatz: Quellen (Belege) und alle verlinkten Seiten (für Überschriften als Begriffe).
        absatz_quellen, absatz_seiten = defaultdict(list), defaultdict(set)
        for nummer, zeile in enumerate(zeilen):
            for ziel in links(zeile):
                ziel_pfad, _ = ziele.aufloesen(ziel, rel)
                if not ziel_pfad or ziel_pfad not in bestand.dateien:
                    continue
                absatz_seiten[absatz[nummer]].add(ziel_pfad)
                if ist_quelle(ziel_pfad) and ziel_pfad not in absatz_quellen[absatz[nummer]]:
                    absatz_quellen[absatz[nummer]].append(ziel_pfad)
        for nummer, zeile in enumerate(zeilen, 1):
            if yaml_quellen and zeile.lstrip().startswith(">") and len(zeile.lstrip("> ").split()) >= ZITAT_MINDESTWOERTER:
                pruefe_zitat(rel, nummer, normiert(zeile.lstrip().lstrip(">").strip()), yaml_quellen)
                continue
            quellen = absatz_quellen.get(absatz[nummer - 1]) or []
            if not quellen:
                continue
            for treffer in ZITAT.finditer(ohne_code(zeile)):
                if "[[" in treffer.group(1) or MARKDOWN_LINK.search(treffer.group(1)):
                    continue
                zitat = normiert(treffer.group(1))
                kurz = begriffsform(zitat)
                if len(zitat.split()) < ZITAT_MINDESTWOERTER or kurz in bekannt:
                    continue
                if any(kurz in ueberschriften(p) for p in absatz_seiten.get(absatz[nummer - 1], ())):
                    continue
                pruefe_zitat(rel, nummer, zitat, quellen)
    return befunde


def befehl_zitate(vault, angaben, als_json, inklusive_insights=False):
    befunde = zitate(vault, angaben, inklusive_insights)
    fehlend = [b for b in befunde if not b["gefunden"]]
    if als_json:
        print(json.dumps(befunde, ensure_ascii=False, indent=2))
    else:
        print(f"Zitate: {len(befunde)} geprüft, {len(befunde) - len(fehlend)} wörtlich in der Quelle, {len(fehlend)} nicht gefunden")
        for befund in fehlend:
            print(f"  nicht gefunden  {befund['seite']}:{befund['zeile']}: „{befund['zitat'][:80]}“")
    return 1 if fehlend else 0


def bericht_pfad(datum, monat=False):
    """Pfad des Wochenberichts (ISO-Kalenderwoche) oder Monatsberichts für ein Datum."""
    if monat:
        return f"{CHANGELOGS}{datum:%Y-%m} Monatsbericht.md"
    jahr, woche, _ = datum.isocalendar()
    return f"{CHANGELOGS}{jahr} KW{woche:02d} Wochenbericht.md"


def befehl_bericht(vault, datum_text, monat, als_json):
    try:
        datum = datetime.strptime(datum_text, "%Y-%m-%d") if datum_text else datetime.now().astimezone()
    except ValueError:
        raise Abbruch(f"Datum bitte als YYYY-MM-DD: {datum_text}")
    rel = bericht_pfad(datum, monat)
    pfad = auf_platte(vault, rel)
    vorhanden = pfad.is_file()
    ergebnis = {
        "pfad": rel,
        "vorhanden": vorhanden,
        "zeitraum": f"{datum:%Y-%m}" if monat else "{0}-W{1:02d}".format(*datum.isocalendar()[:2]),
    }
    if als_json:
        print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    else:
        print(f"{'Monatsbericht' if monat else 'Wochenbericht'}: {rel}")
        print(f"zeitraum: {ergebnis['zeitraum']}")
        print(f"vorhanden: {'ja' if vorhanden else 'nein (mit schreiben --neu anlegen)'}")
    return 0


DATUM = re.compile(r"\d{4}-\d{2}-\d{2}")


def stand(text):
    """(jüngstes Datum aus updated und created, created) aus dem Frontmatter.

    Verlässlicher als das Dateidatum, das auch Git, Sync und Plugins ändern.
    """
    match = FRONTMATTER.match(text)
    if not match:
        return "", ""
    daten, angelegt, im_updated = [], "", False
    for zeile in match.group(1).splitlines():
        if zeile and not zeile[0].isspace() and not zeile.startswith("-"):
            im_updated = zeile.startswith("updated")
            if zeile.startswith("created"):
                angelegt = zeile.split(":", 1)[1].strip().strip("\"' ")
                daten += DATUM.findall(zeile)
        if im_updated:
            daten += DATUM.findall(zeile)
    return max(daten, default=""), angelegt


def kurzbeschreibung(text, laenge=220):
    """Erster Satz des ersten Absatzes, ohne Überschriften, Formatierung und Linkziele."""
    for zeile in koerper(text).splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith(("#", "|", "---", "![[", "```")):
            continue
        zeile = WIKILINK.sub(lambda m: m.group(1).split("|")[-1].split("#")[0], zeile)
        zeile = re.sub(r"\*\*Kernaussage:\*\*\s*", "", zeile).replace("**", "").lstrip("->*+ ").strip()
        satz = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", zeile, maxsplit=1)[0]
        return satz if len(satz) <= laenge else satz[: laenge - 1].rstrip() + "…"
    return ""


def zuletzt(vault, anzahl, inklusive_insights=False):
    """Die zuletzt bearbeiteten Seiten im gewählten Umfang, jüngste zuerst."""
    bestand = Bestand(vault, inklusive_insights=inklusive_insights)
    seiten = []
    for rel, text in bestand.texte.items():
        name = rel.rsplit("/", 1)[-1][:-3]
        if rel.startswith(INSIGHTS_ORDNER):
            bereich = "Insights" + (f" · {seitenstatus(text)}" if seitenstatus(text) else "")
        elif rel.startswith(ARBEITSRAUM_ORDNER):
            teile = rel.split("/")
            bereich = "Arbeitsraum" + (f" · {teile[1]}" if len(teile) > 2 else "")
        else:
            teile = rel.split("/")
            bereich = "Wiki" + (f" · {teile[1]}" if len(teile) > 2 else "")
        datum, angelegt = stand(text)
        seiten.append({
            "seite": rel, "name": name, "bereich": bereich, "stand": datum, "created": angelegt,
            "beschreibung": feld_roh(text, "summary") or kurzbeschreibung(text),
        })
    seiten.sort(key=lambda s: (s["stand"], s["created"], s["name"]), reverse=True)

    def bericht_stand(rel):
        datum, angelegt = stand(lies(bestand.dateien[rel]))
        return datum, angelegt, rel

    changelogs = sorted(
        (rel for rel in bestand.dateien
         if rel.startswith(CHANGELOGS) and rel.endswith(".md")), key=bericht_stand
    )
    return {
        "changelog": changelogs[-1] if changelogs else None,
        "gesamt": len(seiten),
        "seiten": seiten[:anzahl],
    }


def befehl_zuletzt(vault, anzahl, als_json, inklusive_insights=False):
    ergebnis = zuletzt(vault, anzahl, inklusive_insights)
    if als_json:
        print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
        return 0
    if ergebnis["changelog"]:
        print(f"Neuester Bericht: [[{ergebnis['changelog'][:-3]}]]")
    bereiche = "Teamwissen und Insights" if inklusive_insights else "Teamwissen"
    print(f"Zuletzt bearbeitet: {len(ergebnis['seiten'])} von {ergebnis['gesamt']} Seiten in {bereiche}")
    for seite in ergebnis["seiten"]:
        beschreibung = f" – {seite['beschreibung']}" if seite["beschreibung"] else " – noch ohne Beschreibung"
        print(f"- {seite['stand'] or 'ohne Datum'} · [[{seite['name']}]] ({seite['bereich']}){beschreibung}")
    return 0


def _index_einzeilig(wert):
    return re.sub(r"[\t\r\n]+", " ", (wert or "")).strip()


def seitenindex_eintraege(vault, inklusive_zettelkasten=True):
    """Alle Markdown-Dateien des Vaults sowie Nicht-Markdown-Artefakte in On-Demand-Sammlungen
    (`📊 Präsentationen/`, `📚 Material/`) – ohne Archiv, System, geschützte Ordner/Typen und `verarbeiten: nein`."""
    bereiche = aktive_index_bereiche(vault, inklusive_zettelkasten=inklusive_zettelkasten)
    dateien = dateien_in_bereichen(vault, bereiche)
    vorhandene_rel = set(dateien)
    eintraege = []
    for rel, pfad in sorted(dateien.items()):
        if ist_archivpfad(rel) or ist_geschuetzter_ordner(vault, rel):
            continue
        if not rel.lower().endswith(".md"):
            if not ist_on_demand_material(vault, rel):
                continue
            stamm = posixpath.splitext(rel)[0]
            hat_sidecar = (stamm + " (Inhalt).md") in vorhandene_rel or (rel + " (Inhalt).md") in vorhandene_rel
            endung = posixpath.splitext(rel)[1].lstrip(".").upper() or "DATEI"
            status_txt = "Sidecar vorhanden" if hat_sidecar else "On-Demand (ohne Sidecar)"
            eintraege.append({
                "pfad": rel,
                "titel": _index_einzeilig(posixpath.basename(rel)),
                "aliase": [],
                "seitenstatus": "",
                "summary": f"[{endung} · {status_txt}]",
            })
            continue
        if ist_zurueckgestellt(vault, rel):
            continue
        text = lies(pfad)
        if ist_geschuetzter_typ(vault, typ(text)):
            continue
        titel = posixpath.basename(rel)[:-3]
        zusammenfassung = summary_lesen(text) or kurzbeschreibung(text)
        eintraege.append({
            "pfad": rel,
            "titel": _index_einzeilig(titel),
            "aliase": [_index_einzeilig(a) for a in aliase_lesen(text) if _index_einzeilig(a)],
            "seitenstatus": _index_einzeilig(seitenstatus(text)),
            "summary": _index_einzeilig(zusammenfassung),
        })
    return eintraege


def _index_zeile(eintrag):
    zusatz = []
    if eintrag["seitenstatus"]:
        zusatz.append(f"Status: {eintrag['seitenstatus']}")
    if eintrag["aliase"]:
        zusatz.append(f"Aliase: {', '.join(eintrag['aliase'])}")
    meta = f" [{' | '.join(zusatz)}]" if zusatz else ""
    beschreibung = f" — {eintrag['summary']}" if eintrag["summary"] else ""
    return f"- `{eintrag['pfad']}`{meta}{beschreibung}"


def _untergruppe_schreiben(zeilen, liste, absteigend=False):
    sortiert = sorted(
        liste,
        key=(lambda e: (pfad_datum(e["pfad"]) or "", e["pfad"])) if absteigend else (lambda e: e["pfad"]),
        reverse=absteigend,
    )
    nach_unterordner = defaultdict(list)
    for e in sortiert:
        teile = e["pfad"].split("/")
        unter = teile[1] if len(teile) > 2 else ""
        nach_unterordner[unter].append(e)
    for unter in (list(nach_unterordner) if absteigend else sorted(nach_unterordner)):
        if unter:
            zeilen.append(f"### {unter}")
        for e in nach_unterordner[unter]:
            zeilen.append(_index_zeile(e))


def seitenindex_text(eintraege, inklusive_zettelkasten=True, vault_name="PKM"):
    """Formatiert die Seitenindex-Einträge als gegliederten Markdown-Text."""
    nach_bereich = defaultdict(list)
    for e in eintraege:
        nach_bereich[e["pfad"].split("/", 1)[0] + "/"].append(e)

    zeilen = [
        f"# {vault_name} – Seitenindex (Stand: {jetzt()}, {len(eintraege)} Dateien)",
        "Abruf einzelner Dateien in WebImport: Bibliotheks-Basis-URL + exakt angegebener Relativpfad (`download_raw_file=true`).",
        "Lesereihenfolge & Einordnung: 1) Arbeitsraum = aktuelle Arbeitsstände, 2) Wiki = belegtes Nachschlagewissen & Ideen, "
        "3) Berichte & Geteilte Ergebnisse = jüngste Berichte und extern freigegebene Stände, 4) Eingang & Importe = Originalquellen/Belege (neueste zuerst), "
        "5) KI-Insights (`Status: vermutung` = unbestätigte KI-Hypothese; nur `bestätigt` gilt als bestätigte Sicht)"
        + (", 6) Zettelkasten = Alex' persönlicher Denkraum." if inklusive_zettelkasten else "."),
        "",
    ]
    sektionen = [
        (ARBEITSRAUM_ORDNER, "1. Arbeitsraum (`4 🛠️ Arbeitsraum/`)", False),
        (WIKI_ORDNER, "2. Wiki & Ideen (`3 📖 Wiki/`)", False),
        (OUTPUTS_ORDNER, "3. Berichte, KI-Insights & Dossiers (`5 📤 KI-Outputs/`)", True),
        (GETEILT_ORDNER, "4. Geteilte Ergebnisse (`6 🤝 Geteilte Ergebnisse/`)", False),
        (EINGANG_ORDNER, "5. Eingang – Originale & Protokolle (`1 📥 Eingang/`, neueste zuerst)", True),
        (IMPORTE_ORDNER, "6. Importe – gespiegelte Dokumente & Seiten (`2 🔄 Importe/`)", False),
    ]
    if inklusive_zettelkasten:
        sektionen.append((ZETTELKASTEN_ORDNER, "7. Zettelkasten – Alex' Denkraum (`7 🗃️ Zettelkasten/`)", False))

    for praefix, titel, absteigend in sektionen:
        gruppe = nach_bereich.get(praefix, [])
        if not gruppe:
            continue
        zeilen.append(f"## {titel} ({len(gruppe)})")
        if praefix == EINGANG_ORDNER:
            for e in sorted(gruppe, key=lambda x: (pfad_datum(x["pfad"]) or "", x["pfad"]), reverse=True):
                zeilen.append(_index_zeile(e))
        else:
            _untergruppe_schreiben(zeilen, gruppe, absteigend=absteigend)
        zeilen.append("")
    return "\n".join(zeilen).rstrip() + "\n"


def seitenindex_schreiben(vault):
    """Schreibt `seitenindex.txt` in die Vault-Wurzel für externe KI-Leser."""
    konfig = lade_brain_konfig(vault)
    mit_zk = bool(konfig["zettelkasten"])
    eintraege = seitenindex_eintraege(vault, inklusive_zettelkasten=mit_zk)
    ziel = auf_platte(vault, SEITENINDEX_DATEI)
    atomar_schreiben(ziel, seitenindex_text(eintraege, inklusive_zettelkasten=mit_zk, vault_name=konfig["name"]).encode("utf-8"))
    return ziel, eintraege


def befehl_index(vault, als_json=False, nur_ausgeben=False, ohne_zettelkasten=False):
    konfig = lade_brain_konfig(vault)
    mit_zk = bool(konfig["zettelkasten"]) and not ohne_zettelkasten
    if nur_ausgeben or ohne_zettelkasten:
        eintraege = seitenindex_eintraege(vault, inklusive_zettelkasten=mit_zk)
        if als_json:
            print(json.dumps({"anzahl": len(eintraege), "eintraege": eintraege}, ensure_ascii=False, indent=2))
        else:
            print(seitenindex_text(eintraege, inklusive_zettelkasten=mit_zk, vault_name=konfig["name"]), end="")
        return 0
    ziel, eintraege = seitenindex_schreiben(vault)
    if als_json:
        print(json.dumps({"datei": SEITENINDEX_DATEI, "anzahl": len(eintraege), "eintraege": eintraege},
                         ensure_ascii=False, indent=2))
    else:
        print(f"Seitenindex geschrieben: {ziel} ({len(eintraege)} Einträge)")
    return 0


def _scan_warnungen_und_konflikte(zeilen, ergebnis, kurz):
    warnungen = ergebnis["warnungen"]
    zeilen.append("")
    zeilen.append(
        f"Warnungen: {len(warnungen['ohne_quellenlink'])} Insights ohne Quellenlink, "
        f"{len(warnungen['mehrdeutig'])} mehrdeutige Links, {len(warnungen['nicht_aufloesbar'])} nicht auflösbare Links"
    )
    if not kurz:
        for seite in warnungen["ohne_quellenlink"]:
            zeilen.append(f"  ohne Quellenlink: {seite}")
        for eintrag in warnungen["mehrdeutig"]:
            zeilen.append(
                f"  mehrdeutig: [[{eintrag['link']}]] in {eintrag['seite']} → {eintrag['gewaehlt']} "
                f"(von {len(eintrag['kandidaten'])} Kandidaten)"
            )
        for eintrag in warnungen["nicht_aufloesbar"]:
            zeilen.append(f"  nicht auflösbar: [[{eintrag['link']}]] in {eintrag['seite']}")
    kopien = ergebnis.get("konfliktkopien") or []
    if kopien:
        zeilen.append(f"Konfliktkopien (Sync): {len(kopien)}")
        if not kurz:
            for eintrag in kopien:
                zeilen.append(f"  konfliktkopie: {eintrag['kopie']} ↔ {eintrag['original']}")
    beweg = ergebnis.get("quellen_bewegungen") or {}
    verschoben = beweg.get("verschoben") or []
    entfernt = beweg.get("entfernt") or []
    if verschoben or entfernt:
        zeilen.append(f"Quellenbewegungen im Eingang: {len(verschoben)} verschoben/umbenannt, {len(entfernt)} entfernt")
        if not kurz:
            for e in verschoben:
                ziel_info = f" [verlinkt in {len(e['verlinkt_in'])} Seite(n)]" if e["verlinkt_in"] else ""
                zeilen.append(f"  verschoben: {e['von']} → {e['nach']}{ziel_info}")
            for e in entfernt:
                ziel_info = f" [verlinkt in: {', '.join(e['verlinkt_in'])}]" if e["verlinkt_in"] else " [unverlinkt]"
                zeilen.append(f"  entfernt:   {e['pfad']}{ziel_info}")


def scan_text(ergebnis, kurz):
    zeilen = []
    stand = ergebnis["stand"]
    lauf = stand["letzter_lauf"]
    zeilen.append(
        f"Quellenstand: {stand['verarbeitet']} von {stand['gesamt']} verarbeitet, "
        f"letzter Lauf: {lauf.get('zeit') or '–'}"
    )
    filter_ = ergebnis.get("filter") or {}
    if filter_.get("ordner") or filter_.get("von") or filter_.get("bis"):
        teile = [f"Ordner {', '.join(filter_['ordner'])}" if filter_.get("ordner") else "",
                 f"von {filter_['von']}" if filter_.get("von") else "", f"bis {filter_['bis']}" if filter_.get("bis") else ""]
        zeilen.append("Filter für Quellen und Importe: " + ", ".join(t for t in teile if t))
    for gruppe, name in {"quellen": "Quellen (Eingang)", "importe": "Importe"}.items():
        daten = ergebnis[gruppe]
        zeilen.append("")
        zeilen.append(f"{name}: {len(daten['neu'])} neu, {len(daten['geaendert'])} geändert")
        if not kurz:
            for status in ("neu", "geaendert"):
                for eintrag in daten[status]:
                    vis = "  [visuell offen]" if eintrag.get("vision_offen") else ""
                    zeilen.append(f"  {STATUS_TEXT[status]:<9} {eintrag['pfad']}{vis}")
    nachbarn = ergebnis.get("nachbarn_im_ordner") or []
    if nachbarn and not kurz:
        zeilen.append("")
        zeilen.append(f"Bereits verarbeitete Nachbarn im selben Ordner (Kontext): {len(nachbarn)}")
        for pfad in nachbarn:
            zeilen.append(f"  nachbar:  {pfad}")
    ruhe = ergebnis.get("ruhezeit_minuten", RUHEZEIT_MINUTEN)
    zeilen.append("")
    zeilen.append(f"In Bearbeitung (< {ruhe:g} Min. seit Änderung): {len(ergebnis.get('in_bearbeitung', []))}")
    if not kurz:
        for pfad in ergebnis.get("in_bearbeitung", []):
            zeilen.append(f"  in Bearbeitung: {pfad}")
    leer = ergebnis.get("unfertig_leer") or []
    if leer or not kurz:
        zeilen.append("")
        zeilen.append(f"Leere Vorlagen (noch ohne Inhalt): {len(leer)}")
        if not kurz:
            for pfad in leer:
                zeilen.append(f"  leere Vorlage: {pfad}")
    zeilen.append("")
    zeilen.append(f"Zurückgestellt (`verarbeiten: nein`): {len(ergebnis.get('zurueckgestellt', []))}")
    if not kurz:
        for pfad in ergebnis.get("zurueckgestellt", []):
            zeilen.append(f"  zurückgestellt: {pfad}")
    zeilen.append("")
    zeilen.append(f"Eingangsdateien mit Handlungsbedarf: {len(ergebnis['dateianhaenge'])}")
    if not kurz:
        for eintrag in ergebnis["dateianhaenge"]:
            ziel = f" → {eintrag['begleitnotiz']}" if eintrag["begleitnotiz"] else ""
            hash_ = f"  [SHA-256: {eintrag['sha256']}]" if eintrag["sha256"] else ""
            einb = (f"  [eingebettet in: {', '.join(posixpath.basename(x['quelle']) for x in eintrag['eingebunden_in'])}]"
                    if eintrag.get("eingebunden_in") else "")
            zeilen.append(f"  {ANHANG_STATUS_TEXT[eintrag['status']]}: {eintrag['pfad']}{ziel}{hash_}{einb}")
    zeilen.append("")
    zeilen.append(f"Betroffene Seiten (verlinken geänderte/ungeprüfte Quellen): {len(ergebnis['betroffene_seiten'])}")
    if not kurz:
        for eintrag in ergebnis["betroffene_seiten"]:
            zeilen.append(f"  {eintrag['seite']}")
            for quelle in eintrag["quellen"]:
                zeilen.append(f"    ← {STATUS_TEXT[quelle['status']]}: {quelle['pfad']}")
    _scan_warnungen_und_konflikte(zeilen, ergebnis, kurz)
    return "\n".join(zeilen)


def vorab_text(bericht):
    z = bericht["anzahlen"]
    ruhe = bericht.get("ruhezeit_minuten", RUHEZEIT_MINUTEN)
    beweg_txt = (
        f", {z.get('quellen_verschoben', 0)} verschoben, {z.get('quellen_entfernt', 0)} entfernt"
        if (z.get("quellen_verschoben") or z.get("quellen_entfernt"))
        else ""
    )
    zeilen = [
        f"Handlungsbedarf im Vault: {'ja' if bericht['handlungsbedarf'] else 'nein'} "
        f"(Quellen: {z['quellen_neu']} neu, {z['quellen_geaendert']} geändert{beweg_txt} · "
        f"Importe: {z['importe_neu']} neu, {z['importe_geaendert']} geändert · "
        f"Anhänge: {z['dateianhaenge']} · Betroffene Seiten: {z['betroffene_seiten']} · "
        f"Konfliktkopien: {z['konfliktkopien']} · "
        f"In Bearbeitung (< {ruhe:g} Min.): {z['in_bearbeitung']} · "
        f"Leere Vorlagen: {z.get('unfertig_leer', 0)} · Zurückgestellt: {z['zurueckgestellt']})",
    ]
    offene_importe = {q["name"] for q in bericht.get("importquellen_offen") or ()}
    zeilen.append(
        f"Konfigurierte Importquellen: {len(bericht['importquellen'])}"
        + (f" ({len(offene_importe)} mit Änderungen)" if bericht["importquellen"] else "")
    )
    for quelle in bericht["importquellen"]:
        status = " [Änderungen erkannt]" if quelle["name"] in offene_importe else " [unverändert]"
        zeilen.append(f"  {quelle['name']} → {quelle['quelle']}{status}")
    sperre = bericht["aktiver_lauf"]
    if sperre is not None:
        zeilen.append(f"Aktiver Lauf: vor {sperre['stunden']} Std. ({SPERRE}) – nicht parallel starten.")
    hinweise = {
        "KEIN_LAUF_NOETIG": (
            f"wartet auf {ruhe:g}-Min.-Ruhe im Eingang (Dateien in Bearbeitung) – sofort ohne lauf-start beenden."
            if bericht.get("wartet_auf_ruhe")
            else "sofort ohne lauf-start, ohne seitencheck und ohne Wochenbericht beenden."
        ),
        "IMPORT_PRUEFEN": "import_sync.py Vorschau prüfen (bei Änderungen --apply), danach `vorab --ohne-importcheck`.",
        "LAUF_STARTEN": "AGENTS.md lesen, lauf-start und Verarbeitung starten.",
        "AKTIVER_LAUF": "abbrechen und aktiven Lauf abwarten.",
    }
    zeilen.append(f"Ergebnis: {bericht['aktion']} – {hinweise[bericht['aktion']]}")
    return "\n".join(zeilen)
