#!/usr/bin/env python3
"""Exportiert eine .drawio-Datei mit der lokalen draw.io-CLI nach SVG, PNG oder PDF.

Aufruf: python3 render_drawio.py <eingabe.drawio> <ausgabe> [--format svg|png|pdf]

Die CLI wird in dieser Reihenfolge gesucht: Umgebungsvariable DRAWIO_CLI, `drawio` /
`draw.io` im PATH, dann die Standard-Installationen von macOS und Windows. Ohne CLI
bleibt die editierbare .drawio-Datei unverändert und das Skript endet mit Exit-Code 2.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_PATHS = [
    "/Applications/draw.io.app/Contents/MacOS/draw.io",
    r"C:\Program Files\draw.io\draw.io.exe",
]


def find_cli() -> str | None:
    env_cli = os.environ.get("DRAWIO_CLI")
    if env_cli and Path(env_cli).is_file():
        return env_cli
    for name in ("drawio", "draw.io", "diagrams.net"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in DEFAULT_PATHS:
        if Path(candidate).is_file():
            return candidate
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, help=".drawio-Datei")
    parser.add_argument("output", type=Path, help="Ausgabedatei")
    parser.add_argument("--format", choices=["svg", "png", "pdf"], default="svg")
    args = parser.parse_args()

    if not args.input.is_file():
        print(f"Eingabe nicht gefunden: {args.input}", file=sys.stderr)
        return 1
    cli = find_cli()
    if cli is None:
        print("Keine draw.io-CLI gefunden (geprüft: DRAWIO_CLI, PATH, Standard-Installationspfade). "
              f"Export übersprungen; die editierbare Datei bleibt: {args.input}", file=sys.stderr)
        return 2

    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [cli, "--export", "--format", args.format, "--output", str(args.output), str(args.input)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0 or not args.output.is_file():
        print(f"draw.io-Export fehlgeschlagen (Exit {result.returncode}): {result.stderr.strip()}", file=sys.stderr)
        return 1
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
