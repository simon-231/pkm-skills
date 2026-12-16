#!/usr/bin/env python3
"""Einrichtungs-Skript für das private PKM (macOS, Claude Code & Codex, Obsidian Sync).

Führt folgende Schritte aus:
1. Erstellt/aktualisiert `.venv` und installiert die Python-Abhängigkeiten aus `requirements.txt`.
2. Speichert den absoluten Pfad deines Obsidian-Vaults in `.vault-path`.
3. Verdrahtet `.agents/skills` (Codex) und `.github/skills` (Fallback) als Symlink auf `.claude/skills`.
4. Installiert die drei Eigenbau-Obsidian-Plugins (`ki-vorschlaege`, `notiz-starter`, `team-kommentar`)
   in `<vault>/.obsidian/plugins/` (ohne bestehende `data.json` zu überschreiben).

Beispiel:
    python3 setup.py --vault "/Users/deinname/Documents/MeinPKM"
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def ensure_symlink(link_path: Path, target: Path) -> str:
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.is_symlink():
        if link_path.resolve() == target.resolve():
            return "bereits verlinkt"
        link_path.unlink()
    elif link_path.exists():
        shutil.rmtree(link_path)
    rel = os.path.relpath(target, link_path.parent)
    link_path.symlink_to(rel)
    return f"-> {rel}"


def setup_venv(*, skip_pip: bool = False) -> Path:
    venv_dir = ROOT / ".venv"
    python_bin = venv_dir / "bin" / "python"
    if not python_bin.is_file():
        print("Lege Python-venv (.venv) an …")
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
    if not skip_pip:
        print("Installiere Python-Abhängigkeiten aus requirements.txt …")
        subprocess.run(
            [str(python_bin), "-m", "pip", "install", "--upgrade", "pip"],
            check=True,
        )
        subprocess.run(
            [str(python_bin), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")],
            check=True,
        )
    return python_bin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--vault",
        type=Path,
        help="Absoluter Pfad zum privaten Obsidian-Vault (optional: sonst interaktive Abfrage).",
    )
    parser.add_argument(
        "--ohne-pip",
        action="store_true",
        help="Überspringt `pip install -r requirements.txt` (z. B. wenn .venv schon fertig ist).",
    )
    parser.add_argument(
        "--ohne-plugins",
        action="store_true",
        help="Installiert die Obsidian-Plugins noch nicht in `<vault>/.obsidian/plugins/`.",
    )
    args = parser.parse_args(argv)

    vault_path = args.vault
    if vault_path is None:
        raw = input("Absoluter Pfad zu deinem privaten Obsidian-Vault: ").strip()
        if not raw:
            print("Abgebrochen: kein Vault-Pfad angegeben.", file=sys.stderr)
            return 2
        vault_path = Path(raw)

    vault = vault_path.expanduser().resolve()
    if not vault.is_dir():
        print(f"FEHLER: Vault-Ordner existiert nicht: {vault}", file=sys.stderr)
        return 2

    (ROOT / "tmp" / "backups").mkdir(parents=True, exist_ok=True)
    (ROOT / ".vault-path").write_text(f"{vault}\n", encoding="utf-8")

    # Skills für Claude Code (.claude/skills), Codex (.agents/skills) und Fallback (.github/skills)
    claude_skills = ROOT / ".claude" / "skills"
    agents_status = ensure_symlink(ROOT / ".agents" / "skills", claude_skills)
    github_status = ensure_symlink(ROOT / ".github" / "skills", claude_skills)

    python_bin = setup_venv(skip_pip=args.ohne_pip)

    plugin_status = "übersprungen (--ohne-plugins)"
    if not args.ohne_plugins:
        subprocess.run(
            [str(python_bin), str(ROOT / "scripts" / "sync_obsidian_plugins.py"), "--vault", str(vault)],
            check=True,
        )
        plugin_status = "installiert/aktualisiert"

    print(
        "\nEinrichtung abgeschlossen!\n"
        f"  Workspace:       {ROOT}\n"
        f"  .vault-path:     {vault}\n"
        f"  .venv:           {python_bin}\n"
        f"  .agents/skills:  {agents_status}\n"
        f"  .github/skills:  {github_status}\n"
        f"  Plugins:         {plugin_status}\n\n"
        "Nächster Schritt:\n"
        "  1. Öffne diesen Workspace-Ordner in Claude Code oder Codex.\n"
        "  2. Gib dem Agenten den Inhalt von MIGRATION-PROMPT.md für die geführte Umstellung deines Vaults.\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
