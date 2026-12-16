"""Schreibregeln je Zone: was die KI wo schreiben darf."""

import difflib
import posixpath
import re

from brain_grundlagen import (
    ARBEITSRAUM_ORDNER, EINGANG_ORDNER, FUNDSTUECKE_ORDNER, GETEILT_ORDNER, IMPORTE_ORDNER,
    Linkziele, MARKDOWN_LINK, NUR_MENSCHEN_STATUS, OUTPUTS_ORDNER, SYSTEM_ORDNER, TEAMWISSEN_BEREICHE,
    VERARBEITET_FELD, VORSCHLAG_STATUS, WIKILINK, WIKI_ORDNER, ZETTELKASTEN_ORDNER, ablehnen, annehmen,
    anzahl_vorschlaege, ist_archivpfad, lies, links, links_mit_anker, ohne_code, versteckt, zone,
)
from brain_konfig import ist_geschuetzter_ordner, ist_geschuetzter_typ, wiki_als_vorschlag
from brain_seiten import (
    FRONTMATTER, LISTENZEILE, belegte_neuergaenzung, dateien_in_bereichen, direkte_ergaenzung_verstoss,
    fehlende_pflichtmetadaten, frontmatter_bloecke, inhaltsbloecke, ist_externe_quelle, koerper,
    leere_aliasliste, menschliche_zeilen, ohne_zusaetze, seitenstatus, typ, wegweiser_zeilen_indizes, zusaetze,
)


KARTEN_FELDER = {"summary", "people", "topics"}
# herkunft: ki kennzeichnet KI-Zusammenstellungen ohne Originalprotokoll; verarbeitet_hash merkt den Stand.
EINGANG_FELDER = KARTEN_FELDER | {"updated", "herkunft", VERARBEITET_FELD}
BEGLEITNOTIZ_ENDUNG = " (Inhalt).md"
EINGANG_GRUND = ("im Eingang an bestehenden Quellen nur Notizkarte (summary, people, topics, updated, "
                 "verarbeitet_hash), angehängte Blockanker oder eine Begleitnotiz „… (Inhalt).md“")
IMPORTE_GRUND = ("in Importen nur Notizkarte (summary, people, topics, updated, verarbeitet_hash) "
                 "und angehängte Blockanker – Text und Dateien schreibt allein der Import")


def eingang_ausnahme(rel, alt_text, neu_text, *, ist_neu=None):
    """Erlaubte KI-Schreibvorgänge in Eingang und Importen:
    - im Eingang (`1 📥 Eingang/`): neue Quellen anlegen sowie Begleitnotizen „… (Inhalt).md“ (neu oder korrigiert);
    - an bestehenden Quellen (Eingang & Importe): nur die Notizkarte (summary, people, topics, updated, herkunft,
      verarbeitet_hash), ein fehlendes type und angehängte Blockanker am Zeilenende. Der Quelltext bleibt unverändert."""
    if ist_neu is None:
        ist_neu = not alt_text
    if rel.startswith(EINGANG_ORDNER) and (ist_neu or posixpath.basename(rel).endswith(BEGLEITNOTIZ_ENDUNG)):
        return True
    if ist_neu or not alt_text:
        return False
    alt_fm, neu_fm = frontmatter_bloecke(alt_text), frontmatter_bloecke(neu_text)
    for schluessel in set(alt_fm) | set(neu_fm):
        if schluessel == "type" and "type" not in alt_fm:
            continue
        if schluessel not in EINGANG_FELDER and alt_fm.get(schluessel) != neu_fm.get(schluessel):
            return False
    if bool(FRONTMATTER.match(alt_text)) and not FRONTMATTER.match(neu_text):
        return False
    alt_zeilen, neu_zeilen = koerper(alt_text).split("\n"), koerper(neu_text).split("\n")
    if len(alt_zeilen) != len(neu_zeilen):
        return False
    for alt, neu in zip(alt_zeilen, neu_zeilen):
        if alt == neu:
            continue
        alt_kern, alt_zus = zusaetze(alt)
        neu_kern, neu_zus = zusaetze(neu)
        if alt_kern != neu_kern or not alt_zus <= neu_zus:
            return False
    return True


def menschentext_betroffen(alt, alte_zeilen, von, bis, zwischenspeicher):
    """Wahr, wenn alte_zeilen[von:bis] geschützten Menschentext enthält."""
    if "zeilen" not in zwischenspeicher:
        passt = len(koerper(alt).splitlines()) == len(alte_zeilen)
        zwischenspeicher["zeilen"] = menschliche_zeilen(alt) if passt else None
    mensch = zwischenspeicher["zeilen"]
    return mensch is None or any(i in mensch for i in range(von, bis) if alte_zeilen[i].strip())


def _neue_seite_basis_verstoesse(neu, *, im_wiki=False):
    """Pflichtregeln für neue KI-Seiten: im Wiki immer ohne `seitenstatus`, im Arbeitsraum mit `seitenstatus: vorschlag`."""
    meldungen = []
    status = seitenstatus(neu)
    if im_wiki:
        if status:
            meldungen.append(f"neue Wiki-Seite mit `seitenstatus: {status}` – im Wiki immer direkt ohne `seitenstatus` schreiben")
    elif status != VORSCHLAG_STATUS:
        meldungen.append("neue Seite im Arbeitsraum braucht `seitenstatus: vorschlag`")
    fm = frontmatter_bloecke(neu)
    if "summary" in fehlende_pflichtmetadaten(neu):
        meldungen.append("neue Seite ohne ausgefüllte summary")
    if not leere_aliasliste(fm.get("aliases", "")):
        meldungen.append("neue Seite braucht aliases: []; konkrete Aliase erst nach Bestätigung")
    if any(z.lstrip().startswith(">") for z in koerper(neu).splitlines()):
        meldungen.append("neue KI-Seite darf keinen ungekennzeichneten Zitat- oder Kommentarblock enthalten")
    return meldungen


def _kritik_ausserhalb_hinweis(alt, neu):
    if anzahl_vorschlaege(koerper(neu)) > anzahl_vorschlaege(koerper(alt)):
        return (" (Hinweis: Text oder Leerzeilen außerhalb von CriticMarkup mitverändert – "
                "trennende Leerzeilen neuer Absätze innerhalb `{++…\\n\\n++}` einschließen.)")
    return ""


def _kommentar_verstoss(alt_a, alte_zeilen, neue_zeilen):
    """Prüft, ob ein geschützter Team-Kommentar (`> …`) verändert/gelöscht oder neu eingefügt wurde."""
    herkunft = {}
    for art, alt_start, alt_ende, neu_start, neu_ende in difflib.SequenceMatcher(
        a=alte_zeilen, b=neue_zeilen, autojunk=False
    ).get_opcodes():
        if art == "equal":
            continue
        if art != "insert" and menschentext_betroffen(alt_a, alte_zeilen, alt_start, alt_ende, herkunft):
            return "Team-Kommentar (`> [!kommentar]`) direkt geändert oder gelöscht – menschliche Kommentare bleiben unverändert."
        if art != "delete" and any(z.lstrip().startswith(">") for z in neue_zeilen[neu_start:neu_ende]):
            return "Direkte Ergänzungen dürfen keinen Kommentar- oder Zitatblock einfügen."
    return None


def arbeitsraum_verstoesse(alt, neu, vault, rel, bereich="Im Arbeitsraum (4 🛠️ Arbeitsraum)"):
    """Prüfregel im Arbeitsraum (`4 🛠️ Arbeitsraum/`): 100 % CriticMarkup-Ordnerschutz für bestehende Team-Seiten;
    unbestätigte KI-Entwürfe (`seitenstatus: vorschlag`) darf die KI direkt weiterbearbeiten.
    Gilt mit `wiki_modus: vorschlag` in brain.json genauso im Wiki."""
    if not alt:
        return _neue_seite_basis_verstoesse(neu)
    alt_a, neu_a = ablehnen(alt), ablehnen(neu)
    meldungen = []
    alt_fm, neu_fm = frontmatter_bloecke(alt_a), frontmatter_bloecke(neu_a)
    for schluessel in sorted(set(alt_fm) | set(neu_fm)):
        if alt_fm.get(schluessel) != neu_fm.get(schluessel):
            meldungen.append(f"Frontmatter „{schluessel}“ geändert – Metadaten und Status nur nach Bestätigung ändern")
    if seitenstatus(alt_a) == VORSCHLAG_STATUS:
        verstoss = _kommentar_verstoss(alt_a, koerper(alt_a).splitlines(), koerper(neu_a).splitlines())
        if verstoss:
            meldungen.append(verstoss)
        return meldungen
    if koerper(alt_a) != koerper(neu_a):
        meldungen.append(
            f"{bereich} darf bestehender Inhalt weder direkt geändert noch direkt ergänzt werden – "
            "nur als CriticMarkup-Vorschlag erlaubt." + _kritik_ausserhalb_hinweis(alt, neu)
        )
    return meldungen


def teamwissen_verstoesse(alt, neu, vault, rel, _direkt=False):
    """Zwei-Zonen-Regel: Im Arbeitsraum 100 % CriticMarkup-Schutz (außer unbestätigte `vorschlag`-Entwürfe);
    im Wiki (7 Rubriken inkl. `🌱 Ideen/`) 100 % Direkt-Modus ohne CriticMarkup und ohne `seitenstatus`
    (geschützt sind im Wiki allein `> [!kommentar]`-Blöcke; externe Quellen auf Fachseiten nur unter `## 🌐 Externe Impulse`)."""
    if rel.startswith(ARBEITSRAUM_ORDNER):
        return arbeitsraum_verstoesse(alt, neu, vault, rel)
    im_wiki = rel.startswith(WIKI_ORDNER)
    if im_wiki and not _direkt and wiki_als_vorschlag(vault):
        meldungen = arbeitsraum_verstoesse(alt, neu, vault, rel, bereich="Im Wiki (3 📖 Wiki, wiki_modus: vorschlag)")
        if meldungen:
            return meldungen
        if not alt:
            bloecke = inhaltsbloecke(koerper(neu).splitlines())
            if not bloecke:
                return meldungen
            zusammen = "\n".join(block[2] for block in bloecke)
            if not belegte_neuergaenzung(vault, rel, zusammen):
                return ["Neue Wiki-Seite braucht mindestens einen Quellenbeleg (`[[Quelle|↗]]`) auf ein Original im Eingang oder Import."]
            return _wiki_externe_verstoesse(vault, rel, neu, zusammen=zusammen, ist_neu=True)
        # Vorschläge müssen nach dem Annehmen dieselben Beleg- und Quellenregeln erfüllen wie direkte Ergänzungen.
        return teamwissen_verstoesse(annehmen(alt), annehmen(neu), vault, rel, _direkt=True)
    if not alt:
        meldungen = _neue_seite_basis_verstoesse(neu, im_wiki=im_wiki)
        if im_wiki and anzahl_vorschlaege(koerper(neu)) > 0:
            meldungen.append("Im 3 📖 Wiki direkt schreiben – CriticMarkup gibt es nur im 4 🛠️ Arbeitsraum.")
        bloecke = inhaltsbloecke(koerper(neu).splitlines())
        if im_wiki and bloecke:
            zusammen = "\n".join(block[2] for block in bloecke)
            if not belegte_neuergaenzung(vault, rel, zusammen):
                meldungen.append("Neue Wiki-Seite braucht mindestens einen Quellenbeleg (`[[Quelle|↗]]`) auf ein Original im Eingang oder Import.")
            else:
                meldungen.extend(_wiki_externe_verstoesse(vault, rel, neu, zusammen=zusammen, ist_neu=True))
        return meldungen
    alt_a, neu_a = ablehnen(alt), ablehnen(neu)
    meldungen = []
    alt_fm, neu_fm = frontmatter_bloecke(alt_a), frontmatter_bloecke(neu_a)
    for schluessel in sorted(set(alt_fm) | set(neu_fm)):
        if alt_fm.get(schluessel) != neu_fm.get(schluessel):
            meldungen.append(f"Frontmatter „{schluessel}“ geändert – Metadaten und Status nur nach Bestätigung ändern")
    if im_wiki and anzahl_vorschlaege(koerper(neu)) > anzahl_vorschlaege(koerper(alt)):
        meldungen.append(
            "Im 3 📖 Wiki direkt schreiben statt CriticMarkup zu verwenden "
            "(CriticMarkup gilt nur im 4 🛠️ Arbeitsraum; Unsicherheiten erkennbar im Satz formulieren)."
        )
    alte_zeilen, neue_zeilen = koerper(alt_a).splitlines(), koerper(neu_a).splitlines()
    verstoss = _kommentar_verstoss(alt_a, alte_zeilen, neue_zeilen)
    if verstoss:
        meldungen.append(verstoss)
        return meldungen
    if inhaltsbloecke(alte_zeilen) and not inhaltsbloecke(neue_zeilen):
        meldungen.append("Bestehende Wiki-Seite darf nicht vollständig geleert werden.")
        return meldungen
    wegweiser = wegweiser_zeilen_indizes(neue_zeilen, WIKI_WEGWEISER)
    for art, _, _, neu_start, neu_ende in difflib.SequenceMatcher(
        a=alte_zeilen, b=neue_zeilen, autojunk=False
    ).get_opcodes():
        if art in ("insert", "replace"):
            beleg_verstoss = direkte_ergaenzung_verstoss(
                neue_zeilen, neu_start, neu_ende, vault, rel, wegweiser_indizes=wegweiser
            )
            if beleg_verstoss:
                meldungen.append(beleg_verstoss)
                break
    if im_wiki and not meldungen:
        meldungen.extend(_wiki_externe_verstoesse(vault, rel, neu_a, alt_text=alt_a))
    return meldungen


def status_verstoss(alt, neu):
    """Den Status bestätigt oder verworfen setzt oder entfernt nur das Team; liefert eine Meldung oder None."""
    alt_status, neu_status = seitenstatus(alt), seitenstatus(neu)
    if alt_status != neu_status and {alt_status, neu_status} & NUR_MENSCHEN_STATUS:
        return (f"Status „{alt_status or 'leer'}“ → „{neu_status or 'leer'}“: "
                "bestätigt und verworfen setzt oder entfernt nur das Team")
    return None


def schreibrecht(rel, vault=None, alt_text="", neu_text=""):
    """Grund, warum die KI hier nicht schreiben darf; None heißt erlaubt (mit den Regeln der Zone).
    Im Eingang lässt befehl_schreiben die Ausnahmen aus eingang_ausnahme zu."""
    if versteckt(rel):
        return "versteckte Pfade schreibt die KI nicht"
    if ist_archivpfad(rel):
        return "das Archiv (8 📂 Archiv) ist gesperrt – nur nach Rückfrage und Bestätigung durch den Nutzer"
    if vault is not None and ist_geschuetzter_ordner(vault, rel):
        return "geschützter Pfad laut brain.json (geschuetzte_ordner/geschuetzte_marker) – nur nach ausdrücklicher Bestätigung durch den Nutzer"
    if vault is not None:
        for text in (alt_text, neu_text):
            if text and ist_geschuetzter_typ(vault, typ(text)):
                return f"geschützter Notiztyp (`type: {typ(text)}`) laut brain.json – nur nach ausdrücklicher Bestätigung durch den Nutzer"
    if rel.startswith(EINGANG_ORDNER):
        return EINGANG_GRUND
    if rel.startswith(IMPORTE_ORDNER):
        return IMPORTE_GRUND
    if rel.startswith(TEAMWISSEN_BEREICHE + (OUTPUTS_ORDNER,)):
        return None
    if rel.startswith(GETEILT_ORDNER):
        return "6 🤝 Geteilte Ergebnisse ist die externe Freigabe-Schleuse – nur auf ausdrücklichen Auftrag und nach Bestätigung durch den Nutzer"
    if rel.startswith(ZETTELKASTEN_ORDNER):
        return "7 🗃️ Zettelkasten ist der persönliche Bereich von Alex – nur nach Rückfrage und Bestätigung"
    if rel.startswith(SYSTEM_ORDNER):
        return "9 ⚙️ System – nur nach Rückfrage und Bestätigung durch den Nutzer"
    return ("außerhalb der Schreibzonen der KI (1 📥 Eingang neu/Notizkarte, 3 📖 Wiki, 4 🛠️ Arbeitsraum, "
            "5 📤 KI-Outputs, in Importen nur Notizkarte) – "
            "nur nach Rückfrage und Bestätigung durch den Nutzer")


# Abschnitte, deren Links Wegweiser sind, keine Belege (in Insights auch „Verlauf“).
WEGWEISER = re.compile(r"verbindung|was dazugehört|wie es zusammenhängt|siehe auch|wie es sich entwickelt hat|verlauf",
                       re.IGNORECASE)
WIKI_WEGWEISER = re.compile(r"verbindung|was dazugehört|wie es zusammenhängt|siehe auch|weiterführend",
                            re.IGNORECASE)
WIKI_EXTERNE_IMPULSE = re.compile(r"externe\s+impulse|externe\s+perspektiven|externe\s+forschung",
                                  re.IGNORECASE)
INSIGHT_EXTERNE_ABSCHNITTE = re.compile(
    r"🌐|externe[rn]?\s+(?:spiegel|impulse|belege|quellen|perspektive)", re.IGNORECASE
)


def abschnitte_ohne(text, muster):
    """Text ohne die Abschnitte, deren Überschrift auf das Muster passt (bis zur nächsten
    Überschrift gleicher oder höherer Ebene)."""
    ausgabe, ebene = [], None
    for zeile in text.split("\n"):
        kopf = re.match(r"^(#{1,6})\s+(.*)$", zeile)
        if kopf and ebene is not None and len(kopf.group(1)) <= ebene:
            ebene = None
        if kopf and ebene is None and muster.search(kopf.group(2)):
            ebene = len(kopf.group(1))
            continue
        if ebene is None:
            ausgabe.append(zeile)
    return "\n".join(ausgabe)


def externe_belege_im_haupttext(text, rel, ziele, ist_extern):
    """Externe Quellen-Links im internen Haupttext einer Wiki-Fachseite (außerhalb `💎 Fundstücke/`,
    `## 🌐 Externe Impulse` und Wegweiser-Abschnitten wie `## Siehe auch`)."""
    if not rel.startswith(WIKI_ORDNER) or rel.startswith(FUNDSTUECKE_ORDNER):
        return []
    haupttext = abschnitte_ohne(abschnitte_ohne(koerper(text), WIKI_WEGWEISER), WIKI_EXTERNE_IMPULSE)
    gefunden = []
    for ziel, _ in links_mit_anker(haupttext):
        pfad, kandidaten = ziele.aufloesen(ziel, rel)
        if len(kandidaten) == 1 and pfad and ist_extern(pfad) and ziel not in gefunden:
            gefunden.append(ziel)
    return gefunden


def _wiki_externe_verstoesse(vault, rel, neu_text, *, alt_text="", zusammen="", ist_neu=False):
    """Prüft auf Wiki-Fachseiten (außerhalb `💎 Fundstücke/`), dass externe Quellen ausschließlich unter
    `## 🌐 Externe Impulse` stehen und keine neue Fachseite allein aus externen Quellen entsteht."""
    if rel.startswith(FUNDSTUECKE_ORDNER):
        return []
    dateien = dateien_in_bereichen(vault, TEAMWISSEN_BEREICHE + (EINGANG_ORDNER, IMPORTE_ORDNER))
    ziele = Linkziele(dateien)
    cache = {}

    def ist_extern(pfad):
        if pfad not in cache:
            quelltext = lies(dateien[pfad]) if pfad in dateien and pfad.endswith(".md") else ""
            cache[pfad] = ist_externe_quelle(pfad, quelltext)
        return cache[pfad]

    vorher = set(externe_belege_im_haupttext(alt_text, rel, ziele, ist_extern)) if alt_text else set()
    neu_im_haupttext = [z for z in externe_belege_im_haupttext(neu_text, rel, ziele, ist_extern) if z not in vorher]
    if neu_im_haupttext:
        return [(f"Externe Quelle ([[{neu_im_haupttext[0]}]]) im Wiki-Haupttext – externe Webartikel gehören "
                 "auf Fachseiten in den eigenen Abschnitt „## 🌐 Externe Impulse“ am Seitenende.")]
    if ist_neu and zusammen and not belegte_neuergaenzung(vault, rel, zusammen, nur_intern=True):
        return [("Neue Fachseite im Wiki braucht mindestens ein internes Original – externe Webartikel allein "
                 "lösen keine neuen Fachseiten außerhalb von 💎 Fundstücke aus.")]
    return []


def unmarkierte_belege(text, zeichen="🤖"):
    """Links ohne `zeichen` (Standard `🤖`, für externe Quellen `🌐`) in derselben Zeile bzw. Tabellenzelle."""
    unmarkiert = set()
    zeilen = ohne_code(text).split("\n")
    tabelle = False
    for index, zeile in enumerate(zeilen):
        if not zeile.strip() or zeile.lstrip().startswith(("#", ">")) or LISTENZEILE.match(zeile):
            tabelle = False
        if index + 1 < len(zeilen):
            naechste = zeilen[index + 1].strip()
            felder = naechste.strip("|").split("|")
            if "|" in naechste and all(re.fullmatch(r"\s*:?-+:?\s*", feld) for feld in felder):
                tabelle = True
        # Links positionstreu verdecken: ihre Pipes und Emojis sind keine Trenner oder Markierungen.
        verdeckt = WIKILINK.sub(lambda m: " " * len(m.group()), zeile)
        verdeckt = MARKDOWN_LINK.sub(lambda m: " " * len(m.group()), verdeckt)
        trenner = ([m.start(1) for m in re.finditer(r"(?<!\\)(?:\\\\)*(\|)", verdeckt)]
                   if tabelle or zeile.lstrip().startswith("|") else [])
        grenzen = [-1, *trenner, len(zeile)]
        for start, ende in zip(grenzen, grenzen[1:]):
            if zeichen not in verdeckt[start + 1:ende]:
                unmarkiert.update(links_mit_anker(zeile[start + 1:ende]))
    return unmarkiert


def analysiere_seite(text, rel, ziele):
    """Liefert (Quellen, mehrdeutige Links, nicht auflösbare Links) einer Seite. Quellen sind Links
    auf Eingang und Importe.

    Links im Frontmatter (etwa Tageslinks in updated) zählen nicht als Quellen, ebenso Links in
    nicht angenommenen Vorschlägen (`{++…++}`, neue Seite von `{~~…~~}`, Begründung `{>>…<<}`).
    Gleichnamige Dateien im Hauptarchiv oder abgeleitete Ausgaben/Exporte in `5 📤 KI-Outputs/`
    und `6 🤝 Geteilte Ergebnisse/` machen einen eindeutigen Quellen-/Teamwissen-Link nicht mehrdeutig.
    Bereits per CriticMarkup (`{--…--}`) zur Löschung vorgeschlagene tote Links gelten nicht mehr als offen.
    """
    quellen, mehrdeutig, offen = [], [], []
    rumpf = koerper(text)
    nach_annahme = set(links(annehmen(rumpf)))
    primaer_praefixe = (EINGANG_ORDNER, IMPORTE_ORDNER) + TEAMWISSEN_BEREICHE
    for ziel in links(ablehnen(rumpf)):
        pfad, kandidaten = ziele.aufloesen(ziel, rel)
        if pfad is None:
            if ziel in nach_annahme:
                offen.append(ziel)
            continue
        aktiv = [k for k in kandidaten if not ist_archivpfad(k)]
        primaer = [k for k in aktiv if k.startswith(primaer_praefixe)]
        kollision = primaer if primaer else aktiv
        if len(kollision) > 1:
            mehrdeutig.append({"link": ziel, "gewaehlt": pfad, "kandidaten": kollision})
        if zone(pfad) is not None and pfad not in quellen:
            quellen.append(pfad)
    return quellen, mehrdeutig, offen
