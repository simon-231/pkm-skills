#!/usr/bin/env python3
"""Übernimmt öffentliche Webartikel als bereinigtes Markdown nach `2 🔄 Importe/Web/`.

Ohne `--apply` nur Vorschau. Das HTML-Parsing (BeautifulSoup + MarkItDown) läuft unter macOS
abgeschottet in `konvertierung_sandbox.py` (`sandbox-exec`). Web-Importe tragen `herkunft: extern`
und `import_art: web`, damit `verarbeitung.py` sie strikt von internem Org-/Teamwissen trennt.
"""

import argparse
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
IMPORT_SCRIPTS = SCRIPT_DIR.parents[1] / "brain-eingang-verarbeiten" / "scripts"
for _pfad in (str(SCRIPT_DIR), str(IMPORT_SCRIPTS)):
    if _pfad not in sys.path:
        sys.path.insert(0, _pfad)

from import_sync import (  # noqa: E402
    FORBIDDEN_FILENAME_CHARS,
    ImportErrorMessage,
    atomic_write,
    nfc,
    note_metadata,
    replace_image_links,
    safe_relative_path,
    sha256,
    skipped_component,
    standard_vault,
    yaml_string,
)
from konvertierung_sandbox import SandboxError, convert_web_html, lokal_erlauben  # noqa: E402
from verarbeitung import IMPORTE_ORDNER, aktive_sperre_info, frontmatter_bloecke  # noqa: E402

IMPORT_ART = "web"
ZIELORDNER = "Web"
MAX_BYTES = 5 * 1024 * 1024
HTTP_TIMEOUT = 25
USER_AGENT = "PKM-WebImport/1.0"

TRACKING_PARAMETER = re.compile(
    r"^(utm_[a-z0-9_]+|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|igshid|spm|mkt_tok|_hsenc|_hsmi)$",
    re.IGNORECASE,
)
GEHEIME_PARAMETER = re.compile(
    r"(^|_|-)(_oat_|access_token|tempauth|id_token|refresh_token|auth_token|api_key|apikey|token|sig|signature|jwt|session|sessionid|x-amz-signature)($|_|-)",
    re.IGNORECASE,
)
TOKEN_LINK_ZIEL = re.compile(
    r"(?i)[?&](_oat_|access_token|tempauth|token|sig|signature|api_key|apikey|jwt|x-amz-signature)="
)
TOKEN_REST = re.compile(
    r"(?i)[?&](\\?_oat\\?_|access\\?_token|tempauth|api\\?_key|x-amz-signature)="
)
UNSICHTBAR = re.compile("[\ue000-\uf8ff\u200b-\u200d\u2060\ufeff]")
INTERNE_ENDUNGEN = (".local", ".localhost", ".internal", ".intranet", ".lan", ".home", ".example.org", ".org.eg")


def _pruefe_host_oeffentlich(host, *, dns_pruefen=False):
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        raise ImportErrorMessage("URL enthält keinen gültigen Hostnamen.")
    if host == "orgde.webimport.com":
        raise ImportErrorMessage("WebImport-Seiten bitte über `/brain-webimport-import` importieren.")
    if host == "localhost" or host.endswith(INTERNE_ENDUNGEN):
        raise ImportErrorMessage(f"Interne oder lokale Hosts sind im Web-Import nicht erlaubt: {host}")
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        ip_obj = None
    if ip_obj is not None:
        if not ip_obj.is_global:
            raise ImportErrorMessage(f"Nicht-öffentliche IP-Adresse ist nicht erlaubt: {host}")
        return
    if "." not in host:
        raise ImportErrorMessage(f"Host ohne öffentliche Domain ist nicht erlaubt: {host}")
    if dns_pruefen:
        try:
            eintraege = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        except socket.gaierror as fehler:
            raise ImportErrorMessage(f"Hostname ließ sich nicht auflösen ({host}): {fehler}") from fehler
        for familie, _, _, _, sockaddr in eintraege:
            if familie in (socket.AF_INET, socket.AF_INET6):
                adresse = ipaddress.ip_address(sockaddr[0])
                if not adresse.is_global:
                    raise ImportErrorMessage(f"Host {host} löst auf nicht-öffentliche IP ({adresse}) auf.")


def url_bereinigen(url, *, dns_pruefen=False):
    """Prüft auf öffentliches `https://`, entfernt Tracking-Parameter und blockiert Secret-Query-Parameter."""
    teile = urlsplit((url or "").strip())
    if teile.scheme.lower() != "https":
        raise ImportErrorMessage(f"Nur öffentliche https-URLs sind erlaubt: {url}")
    if teile.username or teile.password or teile.port:
        raise ImportErrorMessage(f"URL mit Zugangsdaten oder Port ist nicht erlaubt: {url}")
    host = (teile.hostname or "").lower()
    _pruefe_host_oeffentlich(host, dns_pruefen=dns_pruefen)
    saubere_paare = []
    for schluessel, wert in parse_qsl(teile.query, keep_blank_values=True):
        if GEHEIME_PARAMETER.search(schluessel):
            raise ImportErrorMessage(
                f"URL enthält potenziellen Zugangs-/Signatur-Parameter „{schluessel}“ – nichts übernommen."
            )
        if TRACKING_PARAMETER.match(schluessel):
            continue
        saubere_paare.append((schluessel, wert))
    pfad = teile.path or "/"
    query = urlencode(saubere_paare, doseq=True)
    kanonisch = urlunsplit(("https", host, pfad, query, ""))
    domain = host[4:] if host.startswith("www.") and "." in host[4:] else host
    return kanonisch, domain


class _SichererRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ziel = urljoin(req.full_url, newurl)
        kanonisch, _ = url_bereinigen(ziel, dns_pruefen=True)
        return super().redirect_request(req, fp, code, msg, headers, kanonisch)


def _ssl_kontext():
    kontext = ssl.create_default_context()
    pfade = ssl.get_default_verify_paths()
    if not (os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR") or pfade.cafile or pfade.capath):
        system_bundle = Path("/etc/ssl/cert.pem")
        if system_bundle.is_file():
            kontext.load_verify_locations(cafile=str(system_bundle))
    return kontext


def seite_laden(url):
    """Lädt eine öffentliche Webseite per HTTPS mit Redirect- und Größenprüfung."""
    kanonisch, _ = url_bereinigen(url, dns_pruefen=True)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_ssl_kontext()),
        _SichererRedirectHandler(),
    )
    anfrage = urllib.request.Request(
        kanonisch,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/markdown;q=0.9,*/*;q=0.5",
            "Accept-Language": "de,en;q=0.9",
        },
    )
    try:
        with opener.open(anfrage, timeout=HTTP_TIMEOUT) as antwort:
            end_url, _ = url_bereinigen(antwort.geturl(), dns_pruefen=False)
            content_type = (antwort.headers.get("Content-Type") or "").lower()
            daten = antwort.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as fehler:
        raise ImportErrorMessage(f"Abruf fehlgeschlagen (HTTP {fehler.code}) für {kanonisch} – ggf. per web_fetch/--md-datei übergeben.") from fehler
    except urllib.error.URLError as fehler:
        raise ImportErrorMessage(f"Abruf fehlgeschlagen für {kanonisch}: {fehler.reason}") from fehler
    if len(daten) > MAX_BYTES:
        raise ImportErrorMessage(f"Antwort überschreitet {MAX_BYTES // (1024 * 1024)} MB: {kanonisch}")
    charset_match = re.search(r"charset=([\w-]+)", content_type)
    kodierung = charset_match.group(1) if charset_match else "utf-8"
    try:
        roh = daten.decode(kodierung)
    except (LookupError, UnicodeDecodeError):
        roh = daten.decode("utf-8", errors="replace")
    ist_markdown = "text/markdown" in content_type or end_url.lower().endswith(".md")
    return end_url, roh, ist_markdown


def link_ziel(href, basis_url):
    """Macht Links absolut und verwirft Javascript-, Data- und signierte Token-Links."""
    href = (href or "").strip()
    if not href or href.startswith(("#", "javascript:", "data:", "vbscript:")):
        return ""
    absolut = urljoin(basis_url or "", href)
    teile = urlsplit(absolut)
    if teile.scheme.lower() not in {"https", "http", "mailto"}:
        return ""
    if TOKEN_LINK_ZIEL.search(absolut):
        return ""
    if teile.scheme.lower() in {"https", "http"}:
        sauber = [(k, v) for k, v in parse_qsl(teile.query, keep_blank_values=True) if not TRACKING_PARAMETER.match(k)]
        return urlunsplit((teile.scheme.lower(), (teile.netloc or "").lower(), teile.path, urlencode(sauber, doseq=True), teile.fragment))
    return absolut


def links_bereinigen(text):
    """Entfernt Linkziele mit signierten Parametern und behält den Linktext."""
    def ersetzen(treffer):
        ziel = link_ziel(treffer.group(2), "")
        return f"[{treffer.group(1)}]({ziel})" if ziel else treffer.group(1)

    return re.sub(r"(?<!!)\[([^\]\n]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", ersetzen, text)


def _text_nachbereiten(text, titel):
    text = links_bereinigen(replace_image_links(nfc(text)))
    text = UNSICHTBAR.sub("", text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"(?m)^#{1,6}[ \t]*$", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"(?m)^---\n(?:\s*\n)*(?=---$)", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ImportErrorMessage("Die Seite enthält keinen lesbaren Artikeltext.")
    if TOKEN_REST.search(text):
        raise ImportErrorMessage("Umgewandelter Text enthält noch einen signierten Parameter; nichts übernommen.")
    if titel and not re.match(r"^#\s+\S", text):
        text = f"# {titel}\n\n{text}"
    return text


def _meta_inhalt(suppe, *selektoren):
    for name, wert in selektoren:
        tag = suppe.find("meta", attrs={name: wert})
        inhalt = (tag.get("content") or "").strip() if tag else ""
        if inhalt:
            return nfc(" ".join(inhalt.split()))
    return ""


def _jsonld_autor(suppe):
    for skript in suppe.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            daten = json.loads(skript.get_text() or "")
        except ValueError:
            continue
        kandidaten = daten if isinstance(daten, list) else [daten]
        for eintrag in kandidaten:
            if not isinstance(eintrag, dict):
                continue
            autor = eintrag.get("author") or eintrag.get("publisher")
            if isinstance(autor, list) and autor:
                autor = autor[0]
            name = autor.get("name", "") if isinstance(autor, dict) else (autor if isinstance(autor, str) else "")
            if str(name).strip():
                return nfc(" ".join(str(name).split()))
    return ""


def _titel_bereinigen(roh_titel, h1_text=""):
    kandidat = h1_text or roh_titel
    if roh_titel and not h1_text:
        teile = re.split(r"\s+(?:\||\\|—|–|-)\s+", roh_titel)
        if len(teile) >= 2 and len(teile[0]) >= 8:
            kandidat = " – ".join(teile[:-1])
    return nfc(" ".join((kandidat or "").split())).strip()


def _hauptknoten_waehlen(suppe):
    for selektor in (("article", {}), ("main", {}), (None, {"role": "main"})):
        tag, attrs = selektor
        knoten = suppe.find(tag, attrs=attrs) if tag else suppe.find(attrs=attrs)
        if knoten and len(knoten.get_text(" ", strip=True)) >= 120:
            return knoten, tag == "article"
    return (suppe.body or suppe), False


def _knoten_bereinigen(wurzel, suppe, basis_url, ist_article):
    entfernen = ["script", "style", "noscript", "svg", "button", "iframe", "form", "nav", "aside", "footer"]
    if not ist_article:
        entfernen.append("header")
    for knoten in wurzel.find_all(entfernen):
        knoten.decompose()
    for knoten in list(wurzel.find_all(attrs={"aria-hidden": "true"})) + list(
        wurzel.find_all(attrs={"role": re.compile(r"^(navigation|banner|contentinfo|complementary|dialog)$", re.I)})
    ):
        knoten.decompose()
    for bild in wurzel.find_all("img"):
        alt = " ".join((bild.get("alt") or "").split())
        if not re.search(r"\w", alt):
            alt = "Grafik"
        platzhalter = suppe.new_tag("em")
        platzhalter.string = f"({alt}, Inhalt nicht erfasst)"
        bild.replace_with(platzhalter)
    for link in wurzel.find_all("a"):
        ziel = link_ziel(link.get("href", ""), basis_url)
        linktext = " ".join(link.get_text(" ", strip=True).split())
        link.clear()
        link.string = linktext
        if ziel and linktext:
            link["href"] = ziel
        elif link.has_attr("href"):
            del link["href"]
    for knoten in wurzel.find_all(src=True):
        del knoten["src"]


def _inhalt_extrahieren_lokal(html, basis_url=None):
    """Nur für den Sandbox-Worker: extrahiert Titel, Autor/Site und sauberes Artikel-Markdown."""
    try:
        from bs4 import BeautifulSoup
        from markitdown import MarkItDown, MarkItDownException, StreamInfo
    except ImportError as fehler:
        raise ImportErrorMessage(f"MarkItDown/BeautifulSoup fehlt ({fehler}); nutze `.venv/bin/python`.") from fehler
    suppe = BeautifulSoup(html, "html.parser")
    h1 = suppe.find("h1")
    h1_text = " ".join(h1.get_text(" ", strip=True).split()) if h1 else ""
    roh_titel = _meta_inhalt(suppe, ("property", "og:title"), ("name", "twitter:title")) or (
        suppe.title.get_text(" ", strip=True) if suppe.title else ""
    )
    titel = _titel_bereinigen(roh_titel, h1_text)
    autor = (
        _meta_inhalt(suppe, ("name", "author"), ("property", "article:author"), ("property", "og:site_name"))
        or _jsonld_autor(suppe)
    )
    wurzel, ist_article = _hauptknoten_waehlen(suppe)
    _knoten_bereinigen(wurzel, suppe, basis_url, ist_article)
    try:
        roh_md = MarkItDown(enable_plugins=False).convert_stream(
            io.BytesIO(str(wurzel).encode("utf-8")),
            stream_info=StreamInfo(extension=".html", charset="utf-8"),
        ).text_content
    except MarkItDownException as fehler:
        raise ImportErrorMessage(f"MarkItDown konnte die Webseite nicht umwandeln: {fehler}") from fehler
    text = _text_nachbereiten(roh_md, titel)
    return {"titel": titel, "autor": autor, "text": text}


def inhalt_aus_html(html, basis_url):
    try:
        return convert_web_html(html, basis_url)
    except SandboxError as fehler:
        raise ImportErrorMessage(str(fehler)) from fehler


def _dateiname_bereinigen(text, fallback="Artikel"):
    ersetzt = FORBIDDEN_FILENAME_CHARS.sub(" – ", nfc(text or ""))
    ersetzt = re.sub(r"[\x00-\x1f]+", " ", ersetzt)
    ersetzt = re.sub(r"\s+", " ", ersetzt).strip(" .–-")
    if len(ersetzt) > 95:
        ersetzt = ersetzt[:95].rsplit(" ", 1)[0].strip(" .–-") or ersetzt[:95].strip(" .–-")
    return ersetzt or fallback


def _slug_aus_url(url):
    pfad = unquote(urlsplit(url).path).strip("/")
    letztes = pfad.split("/")[-1] if pfad else "startseite"
    if letztes.lower().endswith((".html", ".htm", ".md", ".php", ".aspx")):
        letztes = letztes.rsplit(".", 1)[0]
    return _dateiname_bereinigen(letztes.replace("-", " ").replace("_", " "), "Artikel")


def feldwert(bloecke, name):
    wert = bloecke.get(name, "").split(":", 1)[-1].strip()
    if wert.startswith('"'):
        try:
            return json.loads(wert)
        except json.JSONDecodeError:
            return ""
    return wert.strip("'")


def ziel_aufloesen(vault, domain, url, titel):
    """Findet einen bestehenden Import zur selben `source_url` oder bildet einen kollisionsfreien Zielpfad."""
    wurzel = (vault / IMPORTE_ORDNER / ZIELORDNER).resolve(strict=False)
    domain_ordner = safe_relative_path(domain)
    domain_pfad = vault / IMPORTE_ORDNER / ZIELORDNER / domain_ordner
    if domain_pfad.is_dir() and not domain_pfad.is_symlink():
        for eintrag in sorted(domain_pfad.iterdir()):
            if eintrag.suffix == ".md" and eintrag.is_file() and not eintrag.is_symlink():
                bloecke = frontmatter_bloecke(eintrag.read_text(encoding="utf-8"))
                if feldwert(bloecke, "import_art") == IMPORT_ART and feldwert(bloecke, "source_url") == url:
                    return eintrag
    basis = _dateiname_bereinigen(titel, _slug_aus_url(url))
    kandidat = domain_pfad / f"{basis}.md"
    if kandidat.exists():
        slug = _slug_aus_url(url)
        kandidat = domain_pfad / f"{basis} ({slug[:32]}).md"
    relativ = safe_relative_path(kandidat.relative_to(vault / IMPORTE_ORDNER / ZIELORDNER))
    ziel = vault / IMPORTE_ORDNER / ZIELORDNER / relativ
    if not ziel.resolve(strict=False).is_relative_to(wurzel):
        raise ImportErrorMessage(f"Zielpfad verlässt den Web-Importordner: {relativ}")
    aktuell = vault
    for teil in ziel.relative_to(vault).parts:
        aktuell = aktuell / teil
        if aktuell.is_symlink():
            raise ImportErrorMessage(f"Zielpfad enthält einen symbolischen Link: {aktuell}")
    return ziel


def vorhandene_notiz(ziel):
    if not ziel.exists():
        return "", None, None
    if not ziel.is_file():
        raise ImportErrorMessage(f"Ziel existiert, ist aber keine Datei: {ziel}")
    daten = ziel.read_bytes()
    text = daten.decode("utf-8")
    bloecke = frontmatter_bloecke(text)
    if feldwert(bloecke, "import_art") != IMPORT_ART:
        raise ImportErrorMessage(f"Vorhandene Zieldatei ist kein Web-Import: {ziel}")
    wert = feldwert(bloecke, "source_hash")
    if not re.fullmatch(r"[0-9a-f]{64}", wert):
        raise ImportErrorMessage(f"Web-Importdatei hat keinen gültigen source_hash: {ziel}")
    return text, daten, wert


def notiz_text(url, domain, titel, autor, inhalt_hash, inhalt, vorhandener_text="", *,
               gefunden_von="", kommentar="", heute=None):
    vorhandene_bloecke = frontmatter_bloecke(vorhandener_text)
    absender = f"{autor} (Web-Import)" if autor else f"{domain} (Web-Import)"
    gefunden = gefunden_von or feldwert(vorhandene_bloecke, "gefunden_von")
    komm = kommentar or feldwert(vorhandene_bloecke, "kommentar")
    felder = [
        "type: resource",
        f"author: {yaml_string(absender)}",
        "herkunft: extern",
        f"import_art: {IMPORT_ART}",
        f"source_url: {yaml_string(url)}",
        f"source_domain: {yaml_string(domain)}",
        f"source_title: {yaml_string(titel)}",
        f"source_hash: {yaml_string(inhalt_hash)}",
        f"abgerufen: {yaml_string((heute or date.today()).isoformat())}",
    ]
    if gefunden:
        felder.append(f"gefunden_von: {yaml_string(gefunden)}")
    if komm:
        felder.append(f"kommentar: {yaml_string(komm)}")
    felder.extend(b for b in note_metadata(vorhandener_text) if not b.startswith("herkunft:"))
    return "---\n" + "\n".join(felder) + "\n---\n\n" + inhalt.rstrip() + "\n"


def _pruefe_tmp_datei(pfad):
    tmp_root = (REPO_ROOT / "tmp").resolve()
    datei = Path(pfad).expanduser()
    if datei.is_symlink() or not datei.is_file():
        raise ImportErrorMessage(f"Zwischendatei existiert nicht oder ist ein Symlink: {pfad}")
    aufgeloest = datei.resolve(strict=True)
    if not aufgeloest.is_relative_to(tmp_root):
        raise ImportErrorMessage(f"Zwischendatei muss unter tmp/ des Repos liegen: {pfad}")
    return aufgeloest


def _quelle_auswerten(url, *, html_datei=None, md_datei=None, titel_override="", autor_override="", fetcher=seite_laden):
    kanonisch, domain = url_bereinigen(url, dns_pruefen=False)
    if html_datei is not None:
        html = _pruefe_tmp_datei(html_datei).read_text(encoding="utf-8")
        daten = inhalt_aus_html(html, kanonisch)
    elif md_datei is not None:
        roh_md = _pruefe_tmp_datei(md_datei).read_text(encoding="utf-8")
        erster_h1 = re.search(r"^#\s+(.+)$", roh_md, re.MULTILINE)
        titel = titel_override or (nfc(erster_h1.group(1).strip()) if erster_h1 else _slug_aus_url(kanonisch))
        daten = {"titel": titel, "autor": autor_override, "text": _text_nachbereiten(roh_md, titel)}
    else:
        kanonisch, roh, ist_markdown = fetcher(kanonisch)
        _, domain = url_bereinigen(kanonisch, dns_pruefen=False)
        if ist_markdown:
            erster_h1 = re.search(r"^#\s+(.+)$", roh, re.MULTILINE)
            titel = titel_override or (nfc(erster_h1.group(1).strip()) if erster_h1 else _slug_aus_url(kanonisch))
            daten = {"titel": titel, "autor": autor_override, "text": _text_nachbereiten(roh, titel)}
        else:
            daten = inhalt_aus_html(roh, kanonisch)
    titel = nfc((titel_override or daten["titel"] or _slug_aus_url(kanonisch)).strip())
    autor = nfc((autor_override or daten["autor"]).strip())
    text = _text_nachbereiten(daten["text"], titel)
    return kanonisch, domain, titel, autor, text


def importierte_urls(vault):
    wurzel = vault / IMPORTE_ORDNER / ZIELORDNER
    if wurzel.is_symlink() or not wurzel.is_dir():
        return []
    urls = []
    for ordner, unterordner, namen in os.walk(wurzel, followlinks=False):
        unterordner[:] = sorted(n for n in unterordner if not skipped_component(n))
        for name in sorted(namen):
            pfad = Path(ordner) / name
            if skipped_component(name) or pfad.is_symlink() or pfad.suffix != ".md":
                continue
            bloecke = frontmatter_bloecke(pfad.read_text(encoding="utf-8"))
            if feldwert(bloecke, "import_art") == IMPORT_ART and feldwert(bloecke, "source_url"):
                urls.append(feldwert(bloecke, "source_url"))
    return urls


def run(urls, vault, *, apply=False, zeigen=False, ueberspringen=False, gefunden_von="", kommentar="",
        html_datei=None, md_datei=None, titel_override="", autor_override="", fetcher=seite_laden, heute=None):
    vault = vault.expanduser().resolve(strict=True)
    if apply and aktive_sperre_info(vault):
        raise ImportErrorMessage("Aktiver Brain-Lauf erkannt (aktiver_lauf.json) – Web-Import schreibt erst danach.")
    if (html_datei or md_datei) and len(urls) != 1:
        raise ImportErrorMessage("--html-datei / --md-datei unterstützt genau eine Ziel-URL pro Aufruf.")
    zaehler = {"neu": 0, "geändert": 0, "unverändert": 0, "übersprungen": 0, "Fehler": 0}
    gesehen = set()
    for url in urls:
        try:
            vorab_url, vorab_domain = url_bereinigen(url, dns_pruefen=False)
            if vorab_url.casefold() in gesehen:
                continue
            gesehen.add(vorab_url.casefold())
            kanonisch, domain, titel, autor, text = _quelle_auswerten(
                url, html_datei=html_datei, md_datei=md_datei,
                titel_override=titel_override, autor_override=autor_override, fetcher=fetcher,
            )
            gesehen.add(kanonisch.casefold())
            ziel = ziel_aufloesen(vault, domain, kanonisch, titel)
            relativ = ziel.relative_to(vault).as_posix()
            if ueberspringen and ziel.exists():
                zaehler["übersprungen"] += 1
                print(f"ÜBERSPRUNGEN  {kanonisch} -> {relativ}")
                continue
            vorhanden, vorhandene_bytes, alter_hash = vorhandene_notiz(ziel)
            inhalt_hash = sha256(text.encode("utf-8"))
            status = "neu" if alter_hash is None else ("unverändert" if alter_hash == inhalt_hash else "geändert")
            zaehler[status] += 1
            print(f"{status.upper():<12} {kanonisch} -> {relativ}")
            ausgabe = notiz_text(
                kanonisch, domain, titel, autor, inhalt_hash, text, vorhanden,
                gefunden_von=gefunden_von, kommentar=kommentar, heute=heute,
            )
            if zeigen:
                print(ausgabe)
            if apply and status != "unverändert":
                erwartet = sha256(vorhandene_bytes) if vorhandene_bytes is not None else None
                atomic_write(ziel, ausgabe.encode("utf-8"), erwartet)
        except ImportErrorMessage as fehler:
            zaehler["Fehler"] += 1
            print(f"FEHLER        {url}: {fehler}", file=sys.stderr)
    modus = "Geschrieben" if apply else "Vorschau"
    teile = ", ".join(f"{zaehler[k]} {k}" for k in ("neu", "geändert", "unverändert", "übersprungen") if zaehler[k] or k != "übersprungen")
    print(f"{modus} ({vault / IMPORTE_ORDNER / ZIELORDNER}): {teile}, {zaehler['Fehler']} Fehler.")
    return 1 if zaehler["Fehler"] else 0


def baue_parser():
    parser = argparse.ArgumentParser(description="Öffentliche Webartikel nach PKM/2 🔄 Importe/Web/ übernehmen.")
    sub = parser.add_subparsers(dest="befehl", required=True)
    abrufen = sub.add_parser("abrufen", help="Webartikel abrufen, als Vorschau prüfen oder im Vault speichern.")
    abrufen.add_argument("urls", nargs="*", help="Öffentliche https-URL(s) des Artikels.")
    abrufen.add_argument("--alle", action="store_true", help="Alle bereits importierten Webartikel erneut abrufen.")
    abrufen.add_argument("--vault", default=None, help="Pfad zum Vault PKM.")
    abrufen.add_argument("--apply", action="store_true", help="Änderungen im Vault schreiben (ohne: Vorschau).")
    abrufen.add_argument("--zeigen", action="store_true", help="Umgewandeltes Markdown in der Vorschau ausgeben.")
    abrufen.add_argument("--ueberspringen", action="store_true", help="Vorhandene Zieldateien nicht erneut verarbeiten.")
    abrufen.add_argument("--gefunden-von", default="", help='Optionaler Akteurslink, z. B. "[[Robin (Robin Muster)|Robin]]".')
    abrufen.add_argument("--kommentar", default="", help="Optionaler Einreich-Kommentar des Teammitglieds.")
    quelle = abrufen.add_mutually_exclusive_group()
    quelle.add_argument("--html-datei", type=Path, default=None, help="Vorab nach tmp/ geladenes HTML statt Direktabruf.")
    quelle.add_argument("--md-datei", type=Path, default=None, help="Vorab nach tmp/ geladenes Markdown (z. B. web_fetch/defuddle).")
    abrufen.add_argument("--titel", default="", help="Optionaler Artikeltitel (überschreibt Auto-Extraktion).")
    abrufen.add_argument("--autor", default="", help="Optionaler Autor/Herausgeber (überschreibt Auto-Extraktion).")
    abrufen.add_argument("--lokal-erlauben", action="store_true", help="Ohne macOS-Sandbox umwandeln (nur nach Zustimmung).")
    return parser


def main(argv=None):
    args = baue_parser().parse_args(argv)
    vault = Path(args.vault) if args.vault else standard_vault()
    lokal_erlauben(args.lokal_erlauben)
    try:
        urls = list(args.urls)
        if args.alle:
            urls.extend(importierte_urls(vault.expanduser().resolve(strict=True)))
        if not urls:
            raise ImportErrorMessage("Mindestens eine URL oder --alle angeben.")
        return run(
            urls, vault, apply=args.apply, zeigen=args.zeigen, ueberspringen=args.ueberspringen,
            gefunden_von=args.gefunden_von, kommentar=args.kommentar,
            html_datei=args.html_datei, md_datei=args.md_datei,
            titel_override=args.titel, autor_override=args.autor,
        )
    except (ImportErrorMessage, FileNotFoundError) as fehler:
        print(f"Fehler: {fehler}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
