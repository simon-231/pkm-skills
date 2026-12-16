#!/usr/bin/env python3
"""Kopiert die Eigenbau-Obsidian-Plugins (`plugins/`) in `<vault>/.obsidian/plugins/`.

Bestehende `data.json`-Dateien im Vault bleiben unangetastet, damit persönliche
Button-Konfigurationen und Plugin-Einstellungen erhalten bleiben.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS_SRC = ROOT / "plugins"
PLUGIN_FILES = ("manifest.json", "main.js", "styles.css")


def resolve_vault(explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit.expanduser().resolve()
    vp = ROOT / ".vault-path"
    if vp.is_file():
        raw = vp.read_text(encoding="utf-8").strip()
        if raw:
            return Path(raw).expanduser().resolve()
    raise SystemExit("Kein Vault-Pfad gefunden. Bitte --vault <Pfad> angeben oder .vault-path anlegen.")


def sync_plugins(vault: Path) -> list[str]:
    target_root = vault / ".obsidian" / "plugins"
    target_root.mkdir(parents=True, exist_ok=True)
    synced: list[str] = []
    for plugin_dir in sorted(PLUGINS_SRC.iterdir()):
        if not plugin_dir.is_dir() or plugin_dir.name.startswith("."):
            continue
        dst = target_root / plugin_dir.name
        dst.mkdir(parents=True, exist_ok=True)
        for fname in PLUGIN_FILES:
            src_file = plugin_dir / fname
            if src_file.is_file():
                shutil.copy2(src_file, dst / fname)
        synced.append(plugin_dir.name)
    return synced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vault", type=Path, default=None, help="Pfad zum Obsidian-Vault")
    args = parser.parse_args(argv)
    vault = resolve_vault(args.vault)
    if not vault.is_dir():
        print(f"FEHLER: Vault nicht gefunden: {vault}", file=sys.stderr)
        return 2
    synced = sync_plugins(vault)
    print(f"Plugins synchronisiert nach {vault / '.obsidian' / 'plugins'}: {', '.join(synced)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
