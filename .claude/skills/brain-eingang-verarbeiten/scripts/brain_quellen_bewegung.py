"""Quellenbewegungen im Eingang (`1 📥 Eingang/`): Umbenennungen, Verschiebungen und entfernte Quellen.

Speichert nach jedem abgeschlossenen Lauf ein schlankes Register der verarbeiteten Eingangs-Quellen
(`9 ⚙️ System/Verarbeitung/quellenregister.json`) und gleicht verschwundene Pfade über Hash-Fingerabdrücke
(`verarbeitet_hash`, `source_hash` bzw. Datei-SHA-256) gegen den aktuellen Bestand im Eingang ab.
"""

from collections import defaultdict
import json
import posixpath
import re
from urllib.parse import quote, unquote

from brain_grundlagen import (
    ANHANG_STATUS_TEXT, ARBEITSRAUM_ORDNER, BILD_FORMATE, DOKUMENT_FORMATE, EINGANG_ORDNER,
    INLINE_CODE, MARKDOWN_LINK, QUELLENREGISTER, RUHEZEIT_SEKUNDEN, SCHEMA, WIKILINK, WIKI_ORDNER,
    ablehnen, annehmen, atomar_schreiben, auf_platte, datei_sha256, im_filter, ist_frisch_geaendert,
    ist_geheime_datei, jetzt, lies, links, links_mit_anker, nfc, versteckt,
)
from brain_konfig import ist_geschuetzter_ordner, ist_geschuetzter_typ, wiki_als_vorschlag
from brain_seiten import dateien_in_bereichen, feld_roh, koerper, quellen_hash, typ, verarbeitet_hash_lesen

BEGLEITNOTIZ_ENDUNG = " (Inhalt).md"
UNTERSTUETZTE_ANHAENGE = DOKUMENT_FORMATE | BILD_FORMATE


def _anhang_hash_index_aus_begleitnotizen(vault, eingang_dateien, ziele):
    """Mappt Anhang-Pfade im Eingang über verknüpfte Begleitnotizen auf deren gespeicherten `source_hash`."""
    mapping = {}
    for rel, pfad in eingang_dateien.items():
        if not rel.endswith(BEGLEITNOTIZ_ENDUNG) or versteckt(rel):
            continue
        text = lies(pfad)
        gespeichert = feld_roh(text, "source_hash").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", gespeichert):
            continue
        verweise = links_mit_anker(feld_roh(text, "original"))
        if len(verweise) != 1:
            continue
        ziel, kandidaten = ziele.aufloesen(verweise[0][0], rel)
        if len(kandidaten) == 1 and ziel and ziel in eingang_dateien:
            mapping[ziel] = gespeichert
    return mapping


def baue_quellenregister_daten(vault, bestand=None):
    """Erstellt die Register-Struktur `{version, zeit, quellen}` für alle verarbeiteten Eingangs-Quellen."""
    from brain_seiten import Bestand

    aktuell = bestand if bestand is not None else Bestand(vault)
    ziele = aktuell.linkziele()
    eingang = {
        rel: pfad for rel, pfad in aktuell.dateien.items()
        if rel.startswith(EINGANG_ORDNER) and not versteckt(rel) and not ist_geheime_datei(rel)
    }
    bekannte_anhang_hashes = _anhang_hash_index_aus_begleitnotizen(vault, eingang, ziele)
    vorher = lies_quellenregister(vault).get("quellen") or {}
    quellen = {}

    for rel, pfad in sorted(eingang.items()):
        endung = posixpath.splitext(rel)[1].lower()
        if endung == ".md":
            v_hash = aktuell.verarbeitet.get(rel) or ""
            if not v_hash:
                continue
            text = lies(pfad)
            s_hash = feld_roh(text, "source_hash").lower()
            eintrag = {"art": "notiz", "hash": v_hash}
            if re.fullmatch(r"[0-9a-f]{64}", s_hash):
                eintrag["source_hash"] = s_hash
            quellen[rel] = eintrag
        elif endung in UNTERSTUETZTE_ANHAENGE:
            stat = pfad.stat()
            alt = vorher.get(rel) or {}
            if (
                alt.get("art") == "anhang"
                and alt.get("groesse") == stat.st_size
                and alt.get("mtime_ns") == stat.st_mtime_ns
                and re.fullmatch(r"[0-9a-f]{64}", str(alt.get("sha256") or ""))
            ):
                sha = alt["sha256"]
            else:
                sha = bekannte_anhang_hashes.get(rel) or datei_sha256(pfad)
            quellen[rel] = {
                "art": "anhang",
                "sha256": sha,
                "groesse": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
    return {"version": 1, "zeit": jetzt(), "quellen": quellen}


def schreibe_quellenregister(vault, bestand=None, bewahre_entfernte=()):
    """Schreibt `9 ⚙️ System/Verarbeitung/quellenregister.json` atomar und liefert `(ziel, anzahl)`."""
    vorher = lies_quellenregister(vault).get("quellen") or {}
    daten = baue_quellenregister_daten(vault, bestand=bestand)
    for pfad in bewahre_entfernte or ():
        if pfad in vorher and pfad not in daten["quellen"]:
            daten["quellen"][pfad] = vorher[pfad]
    daten["quellen"] = dict(sorted(daten["quellen"].items()))
    ziel = auf_platte(vault, QUELLENREGISTER)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    atomar_schreiben(ziel, (json.dumps(daten, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return ziel, len(daten["quellen"])


def aktualisiere_quellenregister_bewahrend(vault, bestand=None):
    """Aktualisiert `quellenregister.json` und behält noch verlinkte entfernte Pfade bis zur Klärung."""
    from brain_seiten import Bestand

    aktuell = bestand if bestand is not None else Bestand(vault)
    offene_entf = [
        e["pfad"] for e in erkenne_quellen_bewegungen(vault, aktuell, aktuell.linkziele(), ruhezeit_sekunden=0)["entfernt"]
        if e["verlinkt_in"]
    ]
    return schreibe_quellenregister(vault, bestand=aktuell, bewahre_entfernte=offene_entf)



def lies_quellenregister(vault):
    """Liest `quellenregister.json`; liefert `{}` ohne Datei oder bei ungültigem JSON."""
    pfad = auf_platte(vault, QUELLENREGISTER)
    if not pfad.is_file():
        return {}
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return daten if isinstance(daten, dict) and isinstance(daten.get("quellen"), dict) else {}


def _aktuelle_eingang_hashes(vault, bestand, fehlende_groessen):
    """Indiziert neue/unbekannte Eingangs-Dateien nach Hash, um Verschobenes 1:1 zuzuordnen."""
    nach_notiz_hash = defaultdict(list)
    nach_source_hash = defaultdict(list)
    nach_anhang_sha = defaultdict(list)

    for rel, pfad in sorted(bestand.dateien.items()):
        if not rel.startswith(EINGANG_ORDNER) or versteckt(rel) or ist_geheime_datei(rel):
            continue
        endung = posixpath.splitext(rel)[1].lower()
        if endung == ".md":
            text = lies(pfad)
            for h in {bestand.erfasst.get(rel) or quellen_hash(text, vault=vault), verarbeitet_hash_lesen(text)}:
                if h:
                    nach_notiz_hash[h].append(rel)
            s_hash = feld_roh(text, "source_hash").lower()
            if re.fullmatch(r"[0-9a-f]{64}", s_hash) and rel.endswith(BEGLEITNOTIZ_ENDUNG):
                nach_source_hash[s_hash].append(rel)
        elif endung in UNTERSTUETZTE_ANHAENGE:
            try:
                groesse = pfad.stat().st_size
            except OSError:
                continue
            if groesse in fehlende_groessen:
                nach_anhang_sha[datei_sha256(pfad)].append(rel)
    return nach_notiz_hash, nach_source_hash, nach_anhang_sha


def _link_trifft_alten_pfad(ziel, von_seite, alt_pfad):
    """Prüft, ob ein heute nicht mehr auflösbares Linkziel `ziel` auf `alt_pfad` gezeigt hat."""
    bereinigt = nfc(ziel).strip().lstrip("/")
    if not bereinigt:
        return False
    alt_ohne_md = alt_pfad[:-3] if alt_pfad.lower().endswith(".md") else alt_pfad
    varianten = [bereinigt] if bereinigt.lower().endswith(".md") else [bereinigt + ".md", bereinigt]
    kandidaten = set()
    for var in varianten:
        norm = posixpath.normpath(var).lower()
        if norm not in ("", ".", "..") and not norm.startswith("../"):
            kandidaten.add(norm)
        relativ = posixpath.normpath(posixpath.join(posixpath.dirname(von_seite), var)).lower()
        if relativ not in ("", ".", "..") and not relativ.startswith("../"):
            kandidaten.add(relativ)
    alt_low, alt_stamm_low = alt_pfad.lower(), alt_ohne_md.lower()
    for kand in kandidaten:
        if kand in (alt_low, alt_stamm_low):
            return True
        if alt_low.endswith("/" + kand) or alt_stamm_low.endswith("/" + kand):
            return True
    return False


def _betroffene_verweise_sammeln(bestand, ziele, fehlende_pfade):
    """Sammelt je fehlendem Eingangspfad alle Seiten (Teamwissen/Insights) und Begleitnotizen, die ihn verlinken."""
    verweise = defaultdict(list)
    if not fehlende_pfade:
        return verweise
    offene_links_je_seite = {}
    for seite, text in sorted(bestand.texte.items()):
        rumpf = koerper(text)
        kandidaten_links = set(links(ablehnen(rumpf))) | set(links(annehmen(rumpf, kommentare_behalten=True)))
        unaufgeloest = [z for z in kandidaten_links if ziele.aufloesen(z, seite)[0] is None]
        if unaufgeloest:
            offene_links_je_seite[seite] = unaufgeloest

    begleit_original = {}
    for rel, pfad in sorted(bestand.dateien.items()):
        if not rel.endswith(BEGLEITNOTIZ_ENDUNG) or versteckt(rel):
            continue
        orig = links_mit_anker(feld_roh(lies(pfad), "original"))
        if orig and ziele.aufloesen(orig[0][0], rel)[0] is None:
            begleit_original[rel] = orig[0][0]

    for alt in fehlende_pfade:
        for seite, unaufgeloest in offene_links_je_seite.items():
            if any(_link_trifft_alten_pfad(z, seite, alt) for z in unaufgeloest):
                verweise[alt].append(seite)
        for begleit, orig_ziel in begleit_original.items():
            if _link_trifft_alten_pfad(orig_ziel, begleit, alt) and begleit not in verweise[alt]:
                verweise[alt].append(begleit)
    return verweise


def _ordne_nachfolger_zu(alt_pfad, meta, vorhanden, nach_notiz, nach_source, nach_anhang):
    """Findet einen eindeutigen neuen Pfad (`1:1`-Hash-Match unter den neu aufgetauchten Pfaden) oder `None`."""
    if meta.get("art") == "notiz":
        s_hash = meta.get("source_hash")
        if s_hash and alt_pfad.endswith(BEGLEITNOTIZ_ENDUNG):
            kandidaten = [p for p in nach_source.get(s_hash, ()) if p not in vorhanden]
            if len(kandidaten) == 1:
                return kandidaten[0]
        kandidaten = [p for p in nach_notiz.get(meta.get("hash") or "", ()) if p not in vorhanden]
        return kandidaten[0] if len(kandidaten) == 1 else None
    if meta.get("art") == "anhang":
        kandidaten = [p for p in nach_anhang.get(meta.get("sha256") or "", ()) if p not in vorhanden]
        return kandidaten[0] if len(kandidaten) == 1 else None
    return None


def erkenne_quellen_bewegungen(vault, bestand, ziele, ordner=None, von=None, bis=None,
                               ruhezeit_sekunden=RUHEZEIT_SEKUNDEN, frische_pfade=None):
    """Erkennt verschobene/umbenannte und entfernte Quellen aus `quellenregister.json`."""
    reg = lies_quellenregister(vault).get("quellen") or {}
    if not reg:
        return {"verschoben": [], "entfernt": []}
    vorhanden_reg = {p for p in reg if p in bestand.dateien}
    fehlend = {
        pfad: meta for pfad, meta in reg.items()
        if pfad not in bestand.dateien and not ist_geschuetzter_ordner(vault, pfad)
    }
    if not fehlend:
        return {"verschoben": [], "entfernt": []}

    fehlende_groessen = {
        meta["groesse"] for meta in fehlend.values()
        if meta.get("art") == "anhang" and isinstance(meta.get("groesse"), int)
    }
    nach_notiz, nach_source, nach_anhang = _aktuelle_eingang_hashes(vault, bestand, fehlende_groessen)
    verweise = _betroffene_verweise_sammeln(bestand, ziele, sorted(fehlend))

    vorlaeufig = {}
    ziel_zaehler = defaultdict(int)
    for alt_pfad, meta in sorted(fehlend.items()):
        kandidat = _ordne_nachfolger_zu(
            alt_pfad, meta, vorhanden_reg, nach_notiz, nach_source, nach_anhang
        )
        if kandidat:
            vorlaeufig[alt_pfad] = kandidat
            ziel_zaehler[kandidat] += 1

    verschoben, entfernt = [], []
    for alt_pfad, meta in sorted(fehlend.items()):
        kandidat = vorlaeufig.get(alt_pfad)
        neu_pfad = kandidat if kandidat and ziel_zaehler[kandidat] == 1 else None
        # Filter gilt, wenn alter oder neuer Pfad im angefragten Bereich/Zeitraum liegt.
        im_bereich = im_filter(alt_pfad, ordner, von, bis) or (
            bool(neu_pfad) and im_filter(neu_pfad, ordner, von, bis)
        )
        if not im_bereich:
            continue
        if neu_pfad and ruhezeit_sekunden and ist_frisch_geaendert(bestand.dateien[neu_pfad], ruhezeit_sekunden):
            if frische_pfade is not None:
                frische_pfade.append(neu_pfad)
            continue
        seiten = verweise.get(alt_pfad, [])
        if neu_pfad:
            verschoben.append({
                "von": alt_pfad,
                "nach": neu_pfad,
                "art": meta.get("art", "notiz"),
                "verlinkt_in": seiten,
            })
        else:
            entfernt.append({
                "pfad": alt_pfad,
                "art": meta.get("art", "notiz"),
                "verlinkt_in": seiten,
            })
    return {"verschoben": verschoben, "entfernt": entfernt}


def neues_wikilink_ziel(altes_ziel, von_seite, neu_pfad, ziele):
    """Bestimmt das minimale saubere Wikilink-Ziel für `neu_pfad` (Dateiname, falls eindeutig, sonst Vault-Pfad)."""
    neu_ohne_md = neu_pfad[:-3] if neu_pfad.lower().endswith(".md") else neu_pfad
    kurz = posixpath.basename(neu_ohne_md)
    hatte_pfad = "/" in altes_ziel.strip().lstrip("/")
    aufgeloest, kandidaten = ziele.aufloesen(kurz, von_seite)
    if not hatte_pfad and aufgeloest == neu_pfad and len(kandidaten) == 1:
        return kurz
    return neu_ohne_md


def _ersetze_wikilink_treffer(treffer, von_seite, alt_pfad, neu_pfad, ziele, *, als_vorschlag=False):
    ganz = treffer.group(0)
    praefix = "!" if ganz.startswith("!") else ""
    innen = treffer.group(1)
    unescaped = innen.replace("\\|", "|")
    vor_pipe, pipe, alias = unescaped.partition("|")
    ziel_roh, doppelkreuz, anker = vor_pipe.partition("#")
    if ziele.aufloesen(ziel_roh.strip(), von_seite)[0] is not None:
        return ganz
    if not _link_trifft_alten_pfad(ziel_roh, von_seite, alt_pfad):
        return ganz
    neues_ziel = neues_wikilink_ziel(ziel_roh, von_seite, neu_pfad, ziele)
    esc_pipe = "\\|" if "\\|" in innen and pipe else pipe
    alias_teil = f"{esc_pipe}{alias}" if pipe else ""
    anker_teil = f"#{anker}" if doppelkreuz else ""
    neu_link = f"{praefix}[[{neues_ziel}{anker_teil}{alias_teil}]]"
    if als_vorschlag:
        return f"{{~~{ganz}~>{neu_link}~~}}{{>>Quelle umbenannt/verschoben: [[{neues_ziel}]]<<}}"
    return neu_link


def _ersetze_markdown_link_treffer(treffer, von_seite, alt_pfad, neu_pfad, ziele, *, als_vorschlag=False):
    ganz = treffer.group(0)
    roh = treffer.group(1).strip()
    spitz = roh.startswith("<") and roh.endswith(">")
    kern = roh[1:-1].strip() if spitz else roh
    if not kern or SCHEMA.match(kern):
        return ganz
    pfad_teil, doppelkreuz, anker = kern.partition("#")
    dekodiert = nfc(unquote(pfad_teil).strip())
    if ziele.aufloesen(dekodiert, von_seite)[0] is not None:
        return ganz
    if not _link_trifft_alten_pfad(dekodiert, von_seite, alt_pfad):
        return ganz
    rel_ziel = posixpath.relpath(neu_pfad, posixpath.dirname(von_seite) or ".")
    kodiert = quote(rel_ziel, safe="/:@!$&'()*+,;=-._~")
    anker_teil = f"#{anker}" if doppelkreuz else ""
    neu_ziel = f"<{rel_ziel}{anker_teil}>" if spitz else f"{kodiert}{anker_teil}"
    start, ende = treffer.span(1)
    basis = treffer.start(0)
    neu_link = ganz[: start - basis] + neu_ziel + ganz[ende - basis:]
    if als_vorschlag:
        grund = neues_wikilink_ziel("", von_seite, neu_pfad, ziele)
        return f"{{~~{ganz}~>{neu_link}~~}}{{>>Quelle umbenannt/verschoben: [[{grund}]]<<}}"
    return neu_link


def _zeile_links_umschreiben(zeile, von_seite, paare, ziele, *, als_vorschlag=False):
    """Schreibt gebrochene Links außerhalb von Inline-Code und bestehenden CriticMarkup-Blöcken um."""
    geschuetzte_teile = []

    def schuetze(m):
        geschuetzte_teile.append(m.group(0))
        return f"\x00SKIP{len(geschuetzte_teile) - 1}\x00"

    from brain_grundlagen import KRITIK

    geschuetzt = INLINE_CODE.sub(schuetze, zeile)
    if als_vorschlag:
        geschuetzt = KRITIK.sub(schuetze, geschuetzt)
    aktuell = geschuetzt
    for alt_pfad, neu_pfad in paare:
        aktuell = WIKILINK.sub(
            lambda m, a=alt_pfad, n=neu_pfad: _ersetze_wikilink_treffer(
                m, von_seite, a, n, ziele, als_vorschlag=als_vorschlag
            ),
            aktuell,
        )
        aktuell = MARKDOWN_LINK.sub(
            lambda m, a=alt_pfad, n=neu_pfad: _ersetze_markdown_link_treffer(
                m, von_seite, a, n, ziele, als_vorschlag=als_vorschlag
            ),
            aktuell,
        )
    return re.sub(r"\x00SKIP(\d+)\x00", lambda m: geschuetzte_teile[int(m.group(1))], aktuell)


def vorschlags_bereiche(vault):
    """Ordner, in denen bestehender Text nur als CriticMarkup geändert wird (Wiki nur mit `wiki_modus: vorschlag`)."""
    return (ARBEITSRAUM_ORDNER, WIKI_ORDNER) if wiki_als_vorschlag(vault) else (ARBEITSRAUM_ORDNER,)


def schreibe_verschobene_links_um(text, von_seite, paare, ziele, vault=None):
    """Aktualisiert Links auf verschobene Quellen zonenkonform:
    - `3 📖 Wiki/` & Begleitnotizen `… (Inhalt).md` (`original` im YAML): direkt
    - `4 🛠️ Arbeitsraum/`: als CriticMarkup-Vorschlag `{~~alt~>neu~~}{>>Quelle verschoben: [[neu]]<<}`
      (unbestätigte KI-Entwürfe mit `seitenstatus: vorschlag` direkt); mit `wiki_modus: vorschlag` ebenso im Wiki."""
    from brain_grundlagen import VORSCHLAG_STATUS, ZAUN, ZAUN_ENDE
    from brain_seiten import FRONTMATTER, seitenstatus

    ist_begleit = von_seite.endswith(BEGLEITNOTIZ_ENDUNG)
    als_vorschlag = (
        von_seite.startswith(vorschlags_bereiche(vault))
        and not ist_begleit
        and seitenstatus(text) != VORSCHLAG_STATUS
    )
    fm_match = FRONTMATTER.match(text)
    kopf = fm_match.group(0) if fm_match else ""
    rumpf = text[fm_match.end():] if fm_match else text

    if ist_begleit and kopf:
        kopf_zeilen = []
        for z in kopf.splitlines(keepends=True):
            if z.lstrip().startswith("original:"):
                kern = z.rstrip("\r\n")
                endung = z[len(kern):]
                kopf_zeilen.append(_zeile_links_umschreiben(kern, von_seite, paare, ziele) + endung)
            else:
                kopf_zeilen.append(z)
        kopf = "".join(kopf_zeilen)

    zaun = None
    neue_zeilen = []
    for roh_zeile in rumpf.splitlines(keepends=True):
        zeile = roh_zeile.rstrip("\r\n")
        umbruch = roh_zeile[len(zeile):]
        oeffnung = ZAUN.match(zeile)
        if zaun is None and oeffnung:
            zaun = oeffnung.group(1)
            neue_zeilen.append(roh_zeile)
            continue
        if zaun is not None:
            ende = ZAUN_ENDE.match(zeile)
            if ende and ende.group(1)[0] == zaun[0] and len(ende.group(1)) >= len(zaun):
                zaun = None
            neue_zeilen.append(roh_zeile)
            continue
        if zeile.lstrip().startswith(">"):
            neue_zeilen.append(roh_zeile)
            continue
        umgeschrieben = _zeile_links_umschreiben(zeile, von_seite, paare, ziele, als_vorschlag=als_vorschlag)
        neue_zeilen.append(umgeschrieben + umbruch)
    return kopf + "".join(neue_zeilen)


def passende_begleitnotiz_fuer_anhang(bestand, ziele, alt_anhang, neu_anhang):
    """Findet eine verwaiste Begleitnotiz zu `alt_anhang` und berechnet ihren neuen Zielpfad neben `neu_anhang`."""
    alt_stamm = posixpath.splitext(alt_anhang)[0]
    kandidaten = (alt_stamm + BEGLEITNOTIZ_ENDUNG, alt_anhang + BEGLEITNOTIZ_ENDUNG)
    vorhanden_low = {r.lower(): r for r in bestand.dateien}
    gefunden = None
    mit_endung = False
    for idx, kand in enumerate(kandidaten):
        real = vorhanden_low.get(kand.lower())
        if not real:
            continue
        orig = links_mit_anker(feld_roh(lies(bestand.dateien[real]), "original"))
        if orig and _link_trifft_alten_pfad(orig[0][0], real, alt_anhang):
            gefunden = real
            mit_endung = idx == 1
            break
    if not gefunden:
        return None, None
    neu_stamm = posixpath.splitext(neu_anhang)[0]
    standard_ziel = neu_stamm + BEGLEITNOTIZ_ENDUNG
    kollidiert = standard_ziel.lower() in vorhanden_low and vorhanden_low[standard_ziel.lower()] != gefunden
    ziel_sidecar = (neu_anhang + BEGLEITNOTIZ_ENDUNG) if (mit_endung or kollidiert) else standard_ziel
    if ziel_sidecar.lower() in vorhanden_low and vorhanden_low[ziel_sidecar.lower()] != gefunden:
        return gefunden, None
    return gefunden, ziel_sidecar


def _plane_sidecar_mitumzuege(bestand, ziele, verschoben):
    """Plant Mitumzüge von Begleitnotizen verschobener Anhänge (inkl. kaskadierter Link-Paare)."""
    sidecar_updates, zusatz_paare = [], []
    for e in verschoben:
        if e.get("art") != "anhang":
            continue
        alt_sc, neu_sc = passende_begleitnotiz_fuer_anhang(bestand, ziele, e["von"], e["nach"])
        if not alt_sc or not neu_sc or alt_sc == neu_sc:
            continue
        alt_text = lies(bestand.dateien[alt_sc])
        lokal_name = posixpath.basename(e["nach"])
        neu_text = re.sub(
            r'^(original:\s*)["\']?\[\[[^\]\n]+\]\]\s*["\']?\s*$',
            rf'\1"[[{lokal_name}]]"',
            alt_text,
            count=1,
            flags=re.MULTILINE,
        )
        sidecar_updates.append({"von": alt_sc, "nach": neu_sc, "neu_text": neu_text})
        zusatz_paare.append((alt_sc, neu_sc))
    return sidecar_updates, zusatz_paare


def plane_quellen_nachziehen(vault, inklusive_insights=False):
    """Plant Begleitnotiz-Mitumzüge und zonenkonforme Link-Aktualisierungen für verschobene Eingangs-Quellen."""
    from brain_grundlagen import Linkziele
    from brain_seiten import Bestand

    bestand = Bestand(vault, inklusive_insights=inklusive_insights)
    ziele = bestand.linkziele()
    bewegungen = erkenne_quellen_bewegungen(vault, bestand, ziele, ruhezeit_sekunden=0)
    verschoben = bewegungen["verschoben"]
    sidecar_umzuege, zusatz_paare = _plane_sidecar_mitumzuege(bestand, ziele, verschoben)
    paare = [(e["von"], e["nach"]) for e in verschoben] + zusatz_paare

    virtuelle_pfade = set(bestand.dateien)
    for umzug in sidecar_umzuege:
        virtuelle_pfade.discard(umzug["von"])
        virtuelle_pfade.add(umzug["nach"])
    ziel_aufloeser = Linkziele(virtuelle_pfade)

    zusaetzliche_verweise = _betroffene_verweise_sammeln(bestand, ziele, [p[0] for p in zusatz_paare])
    umzuziehende_sidecars = {u["von"] for u in sidecar_umzuege}
    kandidaten_seiten = sorted(
        ({s for e in verschoben for s in e["verlinkt_in"]}
         | {s for seiten in zusaetzliche_verweise.values() for s in seiten})
        - umzuziehende_sidecars
    )
    updates = []
    for seite in kandidaten_seiten:
        pfad = bestand.dateien.get(seite)
        if pfad is None or not seite.lower().endswith(".md"):
            continue
        alt_text = lies(pfad)
        neu_text = schreibe_verschobene_links_um(alt_text, seite, paare, ziel_aufloeser, vault)
        if neu_text != alt_text:
            modus = (
                "vorschlag"
                if seite.startswith(vorschlags_bereiche(vault)) and not seite.endswith(BEGLEITNOTIZ_ENDUNG)
                else "direkt"
            )
            updates.append({"seite": seite, "modus": modus, "neu_text": neu_text})
    return {
        "verschoben": verschoben,
        "entfernt": bewegungen["entfernt"],
        "sidecar_umzuege": sidecar_umzuege,
        "updates": updates,
    }


def fuehre_quellen_nachzug_aus(vault, plan, schreibe_seite_fn):
    """Schreibt geplante Begleitnotiz-Mitumzüge und Seiten-Linkupdates atomar in den Vault."""
    from brain_lauf import aktualisiere_sperrstand, entferne_aus_sperrstand, pruefe_fremde_sperre, pruefe_sperrstand

    pruefe_fremde_sperre(vault)
    geschrieben = []
    for umzug in plan["sidecar_umzuege"]:
        alt_pfad = auf_platte(vault, umzug["von"])
        pruefe_sperrstand(vault, umzug["von"], alt_pfad)
        daten = umzug["neu_text"].encode("utf-8")
        ziel = auf_platte(vault, umzug["nach"])
        ziel.parent.mkdir(parents=True, exist_ok=True)
        atomar_schreiben(ziel, daten, nur_neu=True)
        aktualisiere_sperrstand(vault, umzug["nach"], daten, alt_bytes=None)
        alt_pfad.unlink(missing_ok=True)
        entferne_aus_sperrstand(vault, umzug["von"])
        geschrieben.append({"seite": umzug["nach"], "modus": "begleitnotiz_umgezogen", "von": umzug["von"]})
    for upd in plan["updates"]:
        schreibe_seite_fn(upd["seite"], upd["neu_text"])
        geschrieben.append({"seite": upd["seite"], "modus": upd["modus"]})
    if plan["verschoben"] or not auf_platte(vault, QUELLENREGISTER).is_file():
        aktualisiere_quellenregister_bewahrend(vault)
    return geschrieben


def quellen_nachziehen_bericht(vault, apply=False, inklusive_insights=False, schreibe_seite_fn=None):
    """Erstellt den Vorschau-/Ausführungsbericht für `quellen-nachziehen`."""
    plan = plane_quellen_nachziehen(vault, inklusive_insights=inklusive_insights)
    geschrieben = fuehre_quellen_nachzug_aus(vault, plan, schreibe_seite_fn) if apply else []
    geplant = (
        [{"seite": u["nach"], "modus": "begleitnotiz_umgezogen", "von": u["von"]} for u in plan["sidecar_umzuege"]]
        + [{"seite": u["seite"], "modus": u["modus"]} for u in plan["updates"]]
    )
    return {
        "apply": apply,
        "verschoben": plan["verschoben"],
        "entfernt": plan["entfernt"],
        "geplant": geplant,
        "geschrieben": geschrieben,
    }


def quellen_nachziehen_text(ausgabe):
    """Formatiert die Konsolenausgabe von `quellen-nachziehen`."""
    apply = ausgabe["apply"]
    zeilen = [
        f"Quellen-Nachzug ({'ausgeführt' if apply else 'Vorschau'}): "
        f"{len(ausgabe['verschoben'])} verschoben, {len(ausgabe['entfernt'])} entfernt, "
        f"{len(ausgabe['geplant'])} Datei(en) betroffen"
    ]
    for e in ausgabe["verschoben"]:
        zeilen.append(f"  verschoben: {e['von']} → {e['nach']}")
    for u in ausgabe["geplant"]:
        verb = "aktualisiert" if apply else "würde aktualisieren"
        zusatz = f" (aus {u['von']})" if u.get("von") else ""
        zeilen.append(f"  {verb} ({u['modus']}): {u['seite']}{zusatz}")
    for e in ausgabe["entfernt"]:
        hinweis = f" (verlinkt in: {', '.join(e['verlinkt_in'])})" if e["verlinkt_in"] else ""
        zeilen.append(f"  entfernt (nicht automatisch gelöscht): {e['pfad']}{hinweis}")
    return "\n".join(zeilen)


