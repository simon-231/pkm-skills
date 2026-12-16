#!/usr/bin/env python3
"""Isoliert lokale Datei- und WebImport-Konvertierungen mit macOS sandbox-exec."""

import argparse
import json
import mimetypes
import os
from pathlib import Path
import signal
import subprocess
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
WEBIMPORT_SCRIPTS = SCRIPT_DIR.parents[1] / "brain-webimport-import" / "scripts"
WEB_IMPORT_SCRIPTS = SCRIPT_DIR.parents[1] / "brain-fundstueck" / "scripts"
SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")
TIMEOUT_SECONDS = 120


def _venv_site_packages(repo_root=REPO_ROOT):
    venv_root = repo_root / ".venv"
    candidates = (
        venv_root / "Lib" / "site-packages"
        if sys.platform == "win32"
        else venv_root / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages",
    )
    return [path.resolve() for path in candidates if path.is_dir()]


for _site_dir in _venv_site_packages():
    if str(_site_dir) not in sys.path:
        sys.path.append(str(_site_dir))


def _worker_python():
    """Nutzt das Projekt-.venv für den Konverter-Worker, falls vorhanden."""
    venv_root = REPO_ROOT / ".venv"
    venv_python = venv_root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if venv_python.is_file() or venv_python.is_symlink():
        return venv_python.absolute(), venv_root.resolve()
    return Path(sys.executable).absolute(), Path(sys.prefix).resolve()


LOKAL_OPTION = "--lokal-erlauben"
# None: noch nicht entschieden; True/False: Zustimmung bzw. Ablehnung für diesen Prozess.
_lokal_erlaubt = None


class SandboxError(Exception):
    pass


class SandboxUnavailable(SandboxError):
    """Die Sandbox selbst startet nicht; nur dann ist ein lokaler Rückfall möglich."""


def lokal_erlauben(erlaubt=True):
    global _lokal_erlaubt
    _lokal_erlaubt = erlaubt


def _lokaler_rueckfall(fehler):
    """Fragt im Terminal einmal nach; ohne Terminal nur mit ausdrücklicher Option."""
    global _lokal_erlaubt
    if _lokal_erlaubt is None and sys.stdin.isatty() and sys.stderr.isatty():
        sys.stderr.write(
            f"{fehler}\nOhne Sandbox lokal umwandeln? Die Konverter laufen dann mit deinen vollen "
            "Rechten (Dateien, Netzwerk). [j/N] "
        )
        sys.stderr.flush()
        _lokal_erlaubt = sys.stdin.readline().strip().casefold() in {"j", "ja", "y", "yes"}
    if not _lokal_erlaubt:
        raise SandboxUnavailable(
            f"{fehler} Keine ungeschützte Konvertierung ohne Zustimmung; nach ausdrücklicher "
            f"Bestätigung erneut mit {LOKAL_OPTION} starten."
        ) from fehler
    sys.stderr.write(f"WARNUNG: {fehler} Konvertierung läuft freigegeben lokal ohne Sandbox.\n")


def _pruefe_schreibordner(write_dirs):
    tmp_root = (REPO_ROOT / "tmp").resolve()
    aufgeloest = []
    for ordner in write_dirs:
        pfad = Path(ordner).resolve()
        if pfad == tmp_root or not pfad.is_relative_to(tmp_root):
            raise SandboxError(f"Sandbox-Schreibordner muss unter tmp/ liegen: {ordner}")
        pfad.mkdir(parents=True, exist_ok=True)
        aufgeloest.append(pfad)
    return aufgeloest


def sandbox_command(input_path=None, *, read_dirs=(), write_dirs=(), extra_files=()):
    if sys.platform != "darwin" or not SANDBOX_EXEC.is_file():
        raise SandboxUnavailable("Die macOS-Sandbox ist nicht verfügbar.")

    executable, prefix = _worker_python()
    runtime = executable.resolve().parents[1]
    schreib_ordner = _pruefe_schreibordner(write_dirs)
    directories = {
        prefix, Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve(), runtime, SCRIPT_DIR,
        *(Path(directory).resolve(strict=True) for directory in read_dirs),
        *schreib_ordner,
        Path("/System/Library"), Path("/usr/lib"),
    }
    files = {
        Path("/dev/null"), Path("/dev/random"), Path("/dev/urandom"),
        *(Path(name).resolve() for name in mimetypes.knownfiles),
        *(Path(datei).resolve(strict=True) for datei in extra_files),
    }
    if input_path is not None:
        files.add(Path(input_path).resolve(strict=True))
    executables = {executable.resolve()}
    app_python = runtime / "Resources/Python.app/Contents/MacOS/Python"
    if app_python.is_file():
        executables.add(app_python.resolve())
    # Der macOS-Python-Launcher braucht Verzeichniszugriffe entlang seiner Laufzeitpfade.
    ancestors = {
        parent for path in directories | files | executables for parent in path.parents
    }
    rules = [
        "(version 1)",
        "(deny default)",
        "(allow file-read-metadata)",
        "(allow process-fork)",
        "(allow process-info* (target self))",
        '(allow sysctl-read (sysctl-name "hw.ncpu") (sysctl-name "hw.activecpu")'
        ' (sysctl-name "hw.logicalcpu") (sysctl-name "hw.physicalcpu")'
        ' (sysctl-name "hw.logicalcpu_max") (sysctl-name "hw.physicalcpu_max")'
        ' (sysctl-name "hw.packages") (sysctl-name "hw.cacheconfig")'
        ' (sysctl-name "hw.memsize") (sysctl-name "hw.pagesize")'
        ' (sysctl-name "hw.cpufamily") (sysctl-name "hw.cputype")'
        ' (sysctl-name "hw.cpusubtype") (sysctl-name "hw.machine")'
        ' (sysctl-name "kern.hostname") (sysctl-name "kern.version")'
        ' (sysctl-name "kern.osrelease")'
        ' (sysctl-name "kern.osversion") (sysctl-name "kern.ostype"))',
    ]
    parameters = []
    for kind, paths, operation in (
        ("subpath", directories, "file-read*"),
        ("subpath", set(schreib_ordner), "file-write*"),
        ("literal", files | ancestors | executables, "file-read*"),
        ("literal", executables, "process-exec"),
    ):
        for path in sorted(paths):
            name = f"PATH_{len(parameters)}"
            rules.append(f'(allow {operation} ({kind} (param "{name}")))')
            parameters.append((name, path))
    command = [str(SANDBOX_EXEC), "-p", "\n".join(rules)]
    for name, path in parameters:
        command.extend(["-D", f"{name}={path}"])
    return command + ["--", str(executable), "-I", "-B", "-X", "utf8"]


def convert_file(path, *, xlsx_data_only=None):
    path = Path(path).expanduser()
    if path.is_symlink() or not path.is_file():
        raise SandboxError("Die Konvertierungsquelle muss eine reguläre Datei ohne symbolischen Link sein.")
    path = path.resolve(strict=True)
    arguments = ["--worker", str(path)]
    if xlsx_data_only is not None:
        arguments.append("--xlsx-values" if xlsx_data_only else "--xlsx-formulas")
    try:
        return _run_worker(arguments, input_path=path)
    except SandboxUnavailable as error:
        _lokaler_rueckfall(error)
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    from import_sync import ImportErrorMessage, _convert_local, _convert_xlsx_local

    try:
        return (
            _convert_local(path) if xlsx_data_only is None
            else _convert_xlsx_local(path, data_only=xlsx_data_only)
        )
    except ImportErrorMessage as error:
        raise SandboxError(str(error)) from error


def convert_webimport_html(html, basis_url=None, *, roh_ordner=None, visuell_out=None, bekannte_img=()):
    """Liefert `(Titel, Markdown)` bzw. mit `roh_ordner` `(Titel, Markdown, Einheiten)` aus der Sandbox."""
    arguments = ["--webimport-html"]
    if basis_url:
        arguments.append(f"--basis-url={basis_url}")
    read_dirs = [WEBIMPORT_SCRIPTS]
    write_dirs = ()
    eingabe = html
    if roh_ordner is not None:
        roh_pfad = Path(roh_ordner).resolve(strict=True)
        arguments.append(f"--roh-ordner={roh_pfad}")
        read_dirs.append(roh_pfad)
        if visuell_out is not None:
            ziel_pfad = Path(visuell_out).resolve()
            arguments.append(f"--visuell-out={ziel_pfad}")
            write_dirs = (ziel_pfad,)
        eingabe = json.dumps({"html": html, "bekannte_img": sorted(bekannte_img)}, ensure_ascii=False)
    try:
        body = _run_worker(arguments, input_text=eingabe, read_dirs=tuple(read_dirs), write_dirs=write_dirs)
    except SandboxUnavailable as error:
        _lokaler_rueckfall(error)
        if str(WEBIMPORT_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(WEBIMPORT_SCRIPTS))
        from webimport_import import ImportErrorMessage, _inhalt_extrahieren_lokal

        try:
            if roh_ordner is None:
                return _inhalt_extrahieren_lokal(html, basis_url)
            return _inhalt_extrahieren_lokal(
                html, basis_url, roh_ordner=roh_ordner, visuell_out=visuell_out, bekannte_img=bekannte_img
            )
        except ImportErrorMessage as lokal_fehler:
            raise SandboxError(str(lokal_fehler)) from lokal_fehler
    try:
        result = json.loads(body)
    except ValueError as error:
        raise SandboxError("Sandbox-Konverter lieferte kein gültiges Ergebnis.") from error
    if not isinstance(result, dict) or not all(isinstance(result.get(key), str) for key in ("titel", "text")):
        raise SandboxError("Sandbox-Konverter lieferte kein gültiges Ergebnis.")
    if roh_ordner is not None:
        if not isinstance(result.get("einheiten"), list):
            raise SandboxError("Sandbox-Konverter lieferte keine gültige Bildliste.")
        return result["titel"], result["text"], result["einheiten"]
    return result["titel"], result["text"]


def convert_web_html(html, basis_url=None):
    """Liefert {"titel", "autor", "text"} einer öffentlichen Webseite aus dem abgeschotteten Prozess."""
    arguments = ["--web-html"]
    if basis_url:
        arguments.append(f"--basis-url={basis_url}")
    try:
        body = _run_worker(arguments, input_text=html, read_dirs=(WEB_IMPORT_SCRIPTS,))
    except SandboxUnavailable as error:
        _lokaler_rueckfall(error)
        if str(WEB_IMPORT_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(WEB_IMPORT_SCRIPTS))
        from web_import import ImportErrorMessage, _inhalt_extrahieren_lokal

        try:
            return _inhalt_extrahieren_lokal(html, basis_url)
        except ImportErrorMessage as lokal_fehler:
            raise SandboxError(str(lokal_fehler)) from lokal_fehler
    try:
        result = json.loads(body)
    except ValueError as error:
        raise SandboxError("Sandbox-Konverter lieferte kein gültiges Ergebnis.") from error
    if not isinstance(result, dict) or not all(isinstance(result.get(k), str) for k in ("titel", "autor", "text")):
        raise SandboxError("Sandbox-Konverter lieferte kein gültiges Ergebnis.")
    return result


def run_visuell_worker(path, *, out_dir=None, bekannte_json="", zwischen_datei=None):
    """Führt PDF-/Bild-/PPTX-Analyse und PNG-Rendering in der macOS-Sandbox aus."""
    path = Path(path).expanduser()
    if path.is_symlink() or not path.is_file():
        raise SandboxError("Die Konvertierungsquelle muss eine reguläre Datei ohne symbolischen Link sein.")
    path = path.resolve(strict=True)
    arguments = ["--visuell-worker", str(path)]
    write_dirs = ()
    if out_dir is not None:
        ziel = Path(out_dir).resolve()
        arguments.append(f"--visuell-out={ziel}")
        write_dirs = (ziel,)
    extra_files = ()
    if zwischen_datei is not None:
        zw = Path(zwischen_datei).resolve(strict=True)
        arguments.append(f"--zwischen-datei={zw}")
        extra_files = (zw,)
    try:
        body = _run_worker(
            arguments, input_path=path, input_text=bekannte_json or "{}",
            write_dirs=write_dirs, extra_files=extra_files,
        )
    except SandboxUnavailable as error:
        _lokaler_rueckfall(error)
        if str(SCRIPT_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPT_DIR))
        from brain_visuell import VisuellFehler, worker_analyse_und_render

        try:
            return worker_analyse_und_render(path, out_dir=out_dir, bekannte_json=bekannte_json,
                                             zwischen_pdf=zwischen_datei)
        except VisuellFehler as lokal_fehler:
            raise SandboxError(str(lokal_fehler)) from lokal_fehler
    try:
        ergebnis = json.loads(body)
    except ValueError as error:
        raise SandboxError("Sandbox-Konverter lieferte kein gültiges JSON-Ergebnis.") from error
    if not isinstance(ergebnis, dict) or not isinstance(ergebnis.get("einheiten"), list):
        raise SandboxError("Sandbox-Konverter lieferte kein gültiges Einheiten-Ergebnis.")
    return ergebnis


def _run_worker(arguments, *, input_path=None, input_text=None, read_dirs=(),
                write_dirs=(), extra_files=()):
    zusatz = {}
    if write_dirs:
        zusatz["write_dirs"] = write_dirs
    if extra_files:
        zusatz["extra_files"] = extra_files
    command = sandbox_command(input_path, read_dirs=read_dirs, **zusatz) + [
        str(Path(__file__).resolve()), *arguments,
    ]
    environment = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(SCRIPT_DIR),
        "TMPDIR": str(SCRIPT_DIR),
        "LANG": "en_US.UTF-8",
    }
    try:
        with subprocess.Popen(
            command, stdin=subprocess.DEVNULL if input_text is None else subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
            cwd="/", env=environment, start_new_session=True,
        ) as process:
            try:
                body, diagnostics = process.communicate(input_text, timeout=TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired as error:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
                raise SandboxError(
                    f"Konvertierung nach {TIMEOUT_SECONDS} Sekunden abgebrochen."
                ) from error
    except (OSError, UnicodeError) as error:
        raise SandboxError(f"Sandbox-Konvertierung fehlgeschlagen: {error}") from error
    # sandbox-exec meldet ein nicht anwendbares Profil (z. B. verschachtelte Sandbox) mit Exit 71.
    if process.returncode == 71 and "sandbox_apply" in diagnostics:
        raise SandboxUnavailable(f"Die macOS-Sandbox ließ sich nicht starten: {diagnostics.strip()}")
    if process.returncode:
        raise SandboxError(
            f"Sandbox-Konvertierung fehlgeschlagen (Exit {process.returncode}): "
            f"{diagnostics.strip() or 'Worker ohne Fehlermeldung beendet.'}"
        )
    if diagnostics:
        sys.stderr.write(diagnostics)
    if not body.strip():
        raise SandboxError("Sandbox-Konverter hat keinen Text erzeugt.")
    return body


def worker(path, xlsx_data_only=None):
    sys.path.insert(0, str(SCRIPT_DIR))
    from import_sync import ImportErrorMessage, _convert_local, _convert_xlsx_local

    try:
        body = (
            _convert_local(path) if xlsx_data_only is None
            else _convert_xlsx_local(path, data_only=xlsx_data_only)
        )
        sys.stdout.write(body)
        return 0
    except (ImportErrorMessage, OSError, UnicodeError, ValueError) as error:
        print(f"Konvertierungsfehler: {error}", file=sys.stderr)
        return 2


def webimport_worker(basis_url=None, roh_ordner=None, visuell_out=None):
    sys.path.insert(0, str(WEBIMPORT_SCRIPTS))
    from webimport_import import ImportErrorMessage, _inhalt_extrahieren_lokal

    try:
        # Binär lesen, damit Zeilenenden unverändert bleiben (source_hash).
        roh_stdin = sys.stdin.buffer.read().decode("utf-8")
        if roh_ordner is None:
            titel, text = _inhalt_extrahieren_lokal(roh_stdin, basis_url)
            ergebnis = {"titel": titel, "text": text}
        else:
            payload = json.loads(roh_stdin)
            titel, text, einheiten = _inhalt_extrahieren_lokal(
                payload["html"], basis_url,
                roh_ordner=roh_ordner, visuell_out=visuell_out,
                bekannte_img=payload.get("bekannte_img", ()),
            )
            ergebnis = {"titel": titel, "text": text, "einheiten": einheiten}
    except (ImportErrorMessage, OSError, UnicodeError, ValueError, KeyError) as error:
        print(f"Konvertierungsfehler: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(ergebnis, ensure_ascii=False))
    return 0


def web_worker(basis_url=None):
    sys.path.insert(0, str(WEB_IMPORT_SCRIPTS))
    from web_import import ImportErrorMessage, _inhalt_extrahieren_lokal

    try:
        html = sys.stdin.buffer.read().decode("utf-8")
        ergebnis = _inhalt_extrahieren_lokal(html, basis_url)
    except (ImportErrorMessage, OSError, UnicodeError, ValueError) as error:
        print(f"Konvertierungsfehler: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(ergebnis, ensure_ascii=False))
    return 0


def visuell_worker(path, out_dir=None, zwischen_datei=None):
    sys.path.insert(0, str(SCRIPT_DIR))
    from brain_visuell import VisuellFehler, worker_analyse_und_render

    try:
        bekannte_json = sys.stdin.buffer.read().decode("utf-8")
        ergebnis = worker_analyse_und_render(
            path, out_dir=out_dir, bekannte_json=bekannte_json, zwischen_pdf=zwischen_datei
        )
    except (VisuellFehler, OSError, UnicodeError, ValueError) as error:
        print(f"Konvertierungsfehler: {error}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(ergebnis, ensure_ascii=False))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    source.add_argument("--webimport-html", action="store_true", help=argparse.SUPPRESS)
    source.add_argument("--web-html", action="store_true", help=argparse.SUPPRESS)
    source.add_argument("--visuell-worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--basis-url", help=argparse.SUPPRESS)
    parser.add_argument("--roh-ordner", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--visuell-out", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--zwischen-datei", type=Path, help=argparse.SUPPRESS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--xlsx-values", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--xlsx-formulas", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.webimport_html:
        return webimport_worker(args.basis_url, args.roh_ordner, args.visuell_out)
    if args.web_html:
        return web_worker(args.basis_url)
    if args.visuell_worker is not None:
        return visuell_worker(args.visuell_worker, args.visuell_out, args.zwischen_datei)
    data_only = True if args.xlsx_values else False if args.xlsx_formulas else None
    return worker(args.worker, data_only)


if __name__ == "__main__":
    sys.exit(main())
