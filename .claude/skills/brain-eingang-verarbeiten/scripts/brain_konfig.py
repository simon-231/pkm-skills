"""Optionale Vault-Konfiguration (`9 ⚙️ System/Verarbeitung/brain.json`) für Team- und Solo-Vaults.

Fehlt `brain.json`, gelten die Standardwerte (100 % Abwärtskompatibilität).
"""

import json
import re

from brain_grundlagen import (
    Abbruch, INDEX_BEREICHE, VERARBEITUNG, ZETTELKASTEN_ORDNER, auf_platte, ist_archivpfad, lies, nfc,
)

KONFIG_DATEI = VERARBEITUNG + "/brain.json"
STANDARD_AUTOREN = ("Alex", "Kim", "Robin")
STANDARD_ON_DEMAND_NAMEN = ("📊 Präsentationen", "📚 Material")
STANDARD_KONFIG = {
    "name": "PKM",
    "modus": "team",  # "team" | "solo"
    "autoren": list(STANDARD_AUTOREN),
    "zettelkasten": True,
    "geteilt": True,
    "geschuetzte_typen": [],
    "geschuetzte_ordner": [],
    "geschuetzte_abschnitte": [],
    "on_demand_ordner": [],
    # Zeichen, die einen Datei- oder Ordnernamen privat machen (z. B. "🔒"): wie geschuetzte_ordner behandelt.
    "geschuetzte_marker": [],
    # "direkt": KI schreibt im Wiki direkt mit Beleg (Standard); "vorschlag": Wiki wie Arbeitsraum –
    # bestehender Text nur als CriticMarkup-Vorschlag, neue Seiten mit `seitenstatus: vorschlag`.
    "wiki_modus": "direkt",
}
WIKI_MODI = ("direkt", "vorschlag")

_CACHE = {}


def _norm_liste(werte, *, mit_slash=False, klein=False):
    if not isinstance(werte, list):
        return []
    ausgabe = []
    for eintrag in werte:
        if not isinstance(eintrag, str) or not eintrag.strip():
            continue
        wert = nfc(eintrag.strip().replace("\\", "/"))
        if mit_slash:
            wert = wert.strip("/") + "/"
        if klein:
            wert = wert.casefold()
        if wert not in ausgabe:
            ausgabe.append(wert)
    return ausgabe


def lade_brain_konfig(vault):
    """Lädt `9 ⚙️ System/Verarbeitung/brain.json` (mit mtime-Cache) oder liefert die Team-Standardwerte."""
    if vault is None:
        return dict(STANDARD_KONFIG)
    pfad = auf_platte(vault, KONFIG_DATEI)
    schluessel = str(pfad)
    if not pfad.is_file():
        _CACHE.pop(schluessel, None)
        return dict(STANDARD_KONFIG)
    try:
        st = pfad.stat()
        stempel = (st.st_mtime_ns, st.st_size)
    except OSError:
        return dict(STANDARD_KONFIG)
    vorhanden = _CACHE.get(schluessel)
    if vorhanden and vorhanden[0] == stempel:
        return dict(vorhanden[1])
    try:
        roh = json.loads(lies(pfad))
    except ValueError as fehler:
        raise Abbruch(f"Ungültiges JSON in {KONFIG_DATEI}: {fehler}") from fehler
    if not isinstance(roh, dict):
        raise Abbruch(f"{KONFIG_DATEI} muss ein JSON-Objekt sein.")
    modus = str(roh.get("modus", STANDARD_KONFIG["modus"])).strip().lower()
    if modus not in ("team", "solo"):
        raise Abbruch(f"{KONFIG_DATEI}: ungültiger modus {modus!r} (erlaubt: 'team' oder 'solo').")
    wiki_modus = str(roh.get("wiki_modus", STANDARD_KONFIG["wiki_modus"])).strip().lower()
    if wiki_modus not in WIKI_MODI:
        raise Abbruch(f"{KONFIG_DATEI}: ungültiger wiki_modus {wiki_modus!r} (erlaubt: 'direkt' oder 'vorschlag').")
    autoren = _norm_liste(roh.get("autoren")) if "autoren" in roh else (
        [] if modus == "solo" else list(STANDARD_AUTOREN)
    )
    konfig = {
        "name": nfc(str(roh.get("name") or ("PKM" if modus == "solo" else STANDARD_KONFIG["name"])).strip()),
        "modus": modus,
        "autoren": autoren,
        "zettelkasten": bool(roh.get("zettelkasten", modus != "solo")),
        "geteilt": bool(roh.get("geteilt", True)),
        "geschuetzte_typen": _norm_liste(roh.get("geschuetzte_typen", []), klein=True),
        "geschuetzte_ordner": _norm_liste(roh.get("geschuetzte_ordner", []), mit_slash=True),
        "geschuetzte_abschnitte": _norm_liste(roh.get("geschuetzte_abschnitte", [])),
        "on_demand_ordner": _norm_liste(roh.get("on_demand_ordner", []), mit_slash=True),
        "backup_nur_notizen": bool(roh.get("backup_nur_notizen", False)),
        "geschuetzte_marker": _norm_liste(roh.get("geschuetzte_marker", [])),
        "wiki_modus": wiki_modus,
    }
    _CACHE[schluessel] = (stempel, konfig)
    return dict(konfig)


def ist_on_demand_material(vault, rel):
    """Wahr für Dateien in Sammlungen mit On-Demand-Sidecar-Regel (`📊 Präsentationen/`, `📚 Material/`
    oder in `brain.json` unter `on_demand_ordner` gelistete Pfade)."""
    rel_nfc = nfc(rel).lstrip("/")
    teile = rel_nfc.split("/")
    standard_namen = {nfc(n).casefold() for n in STANDARD_ON_DEMAND_NAMEN}
    if any(teil.casefold() in standard_namen for teil in teile[:-1]):
        return True
    for praefix in lade_brain_konfig(vault)["on_demand_ordner"]:
        ohne = praefix.rstrip("/")
        if rel_nfc == ohne or rel_nfc.startswith(praefix):
            return True
    return False


def aktive_index_bereiche(vault, inklusive_zettelkasten=True):
    """Liefert die im Vault aktiven Index-Bereiche gemäß `brain.json`."""
    konfig = lade_brain_konfig(vault)
    ohne_zk = not inklusive_zettelkasten or not konfig["zettelkasten"]
    bereiche = []
    for bereich in INDEX_BEREICHE:
        if ohne_zk and bereich == ZETTELKASTEN_ORDNER:
            continue
        if not konfig["geteilt"] and bereich.startswith("6 "):
            continue
        bereiche.append(bereich)
    return tuple(bereiche)


def ist_geschuetzter_ordner(vault, rel):
    """Wahr, wenn `rel` unter einem der in `brain.json` konfigurierten `geschuetzte_ordner` liegt
    oder ein Datei- oder Ordnername einen der `geschuetzte_marker` (z. B. „🔒“) enthält."""
    rel_nfc = nfc(rel).lstrip("/")
    konfig = lade_brain_konfig(vault)
    if any(marker in rel_nfc for marker in konfig["geschuetzte_marker"]):
        return True
    for praefix in konfig["geschuetzte_ordner"]:
        ohne = praefix.rstrip("/")
        if rel_nfc == ohne or rel_nfc.startswith(praefix):
            return True
    return False


def wiki_als_vorschlag(vault):
    """Wahr, wenn `brain.json` das Wiki in den Vorschlagsmodus setzt (`wiki_modus: vorschlag`)."""
    return vault is not None and lade_brain_konfig(vault)["wiki_modus"] == "vorschlag"


def ist_gesperrter_pfad(vault, rel):
    """Wahr für `8 📂 Archiv` oder einen in `brain.json` geschützten Ordner."""
    return ist_archivpfad(rel) or ist_geschuetzter_ordner(vault, rel)


def ist_geschuetzter_typ(vault, typ_wert, freigegebene_typen=()):
    """Wahr, wenn der Frontmatter-`type` (z. B. `journal`) laut `brain.json` gesperrt ist."""
    t = (typ_wert or "").strip().casefold()
    if not t:
        return False
    erlaubt = {x.strip().casefold() for x in (freigegebene_typen or ()) if x}
    if t in erlaubt:
        return False
    return t in set(lade_brain_konfig(vault)["geschuetzte_typen"])


def ohne_geschuetzte_abschnitte(vault, text):
    """Blendet konfigurierte `geschuetzte_abschnitte` (z. B. Altbestand `## 📔 Journal`) bis zur nächsten
    gleich- oder höherrangigen Überschrift aus (für Hash und Zitatsuche)."""
    titel_liste = lade_brain_konfig(vault)["geschuetzte_abschnitte"]
    if not titel_liste:
        return text
    norm_ziele = {re.sub(r"^#{1,6}\s+", "", t).strip().casefold() for t in titel_liste if t.strip()}
    if not norm_ziele:
        return text
    ausgabe, sperr_ebene = [], None
    for zeile in text.split("\n"):
        kopf = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", zeile)
        if kopf and sperr_ebene is not None and len(kopf.group(1)) <= sperr_ebene:
            sperr_ebene = None
        if kopf and sperr_ebene is None and kopf.group(2).strip().casefold() in norm_ziele:
            sperr_ebene = len(kopf.group(1))
            continue
        if sperr_ebene is None:
            ausgabe.append(zeile)
    return "\n".join(ausgabe)
