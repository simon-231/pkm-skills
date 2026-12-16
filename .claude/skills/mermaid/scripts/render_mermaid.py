#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zlib
from pathlib import Path
from struct import pack


MERMAID_STARTERS = {
    "flowchart",
    "graph",
    "sequencediagram",
    "classdiagram",
    "statediagram",
    "statediagram-v2",
    "erdiagram",
    "gantt",
    "journey",
    "mindmap",
    "timeline",
    "gitgraph",
    "pie",
    "quadrantchart",
    "requirementdiagram",
    "c4context",
    "c4container",
    "c4component",
    "c4dynamic",
    "c4deployment",
}

MARKDOWN_FENCE_RE = re.compile(r"^\s*```(?:mermaid|mmd)?\s*\n(?P<body>.*?)\n\s*```\s*$", flags=re.IGNORECASE | re.DOTALL)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
DEFAULT_RENDER_TIMEOUT_SECONDS = 600


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render Mermaid (.mmd) to SVG or PNG via mermaid-cli")
    parser.add_argument("--input", help="Path to Mermaid source file (.mmd)")
    parser.add_argument("--output", required=True, help="Output file path")
    parser.add_argument("--format", default="svg", choices=["svg", "png"], help="Output format")
    parser.add_argument("--stdin", action="store_true", help="Read Mermaid source from stdin")
    parser.add_argument("--render-timeout", type=int, default=DEFAULT_RENDER_TIMEOUT_SECONDS, help="Maximum seconds for each mermaid-cli render attempt before falling back (default: 600)")
    return parser.parse_args(argv)


def ensure_npx() -> str:
    npx = shutil.which("npx")
    if npx:
        return npx
    raise FileNotFoundError("npx not found. Please install Node.js (includes npm/npx).")


def extract_background_color(source: str) -> str | None:
    match = re.search(r'"background"\s*:\s*"([^"]+)"', source)
    if match:
        return match.group(1)
    return None


def normalize_source(source: str) -> str:
    text = source.replace("\r\n", "\n").replace("\r", "\n")
    text = text.lstrip("\ufeff")
    fence_match = MARKDOWN_FENCE_RE.match(text.strip())
    if fence_match:
        text = fence_match.group("body")
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u00a0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    return text.strip() + "\n"


def _escape_label_text(value: str) -> str:
    escaped = html.escape(value, quote=True)
    return escaped.replace("[", "(").replace("]", ")")


def sanitize_html_and_unicode(source: str) -> str:
    sanitized_lines: list[str] = []
    for line in source.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("%%", "---")) or "init:" in stripped:
            sanitized_lines.append(line)
            continue

        working = re.sub(r"<!--.*?-->", "", line)
        working = re.sub(r"\s+[→⇒]\s+", " --> ", working)
        working = re.sub(r"\s+[←⇐]\s+", " <-- ", working)
        working = re.sub(r"\s+[↔⇔]\s+", " <--> ", working)
        working = re.sub(r"([\[\(\{\|])([^\]\)\}\|\n]*<[A-Za-z/!][^\]\)\}\|\n]*>[^\]\)\}\|\n]*)([\]\)\}\|])", lambda match: f"{match.group(1)}{_escape_label_text(match.group(2))}{match.group(3)}", working)
        working = re.sub(r"(:\s*)(.*<[A-Za-z/!][^\n]*>.*)$", lambda match: f"{match.group(1)}{_escape_label_text(match.group(2))}", working)
        sanitized_lines.append(working)
    return "\n".join(sanitized_lines).strip() + "\n"


def looks_like_mermaid(source: str) -> bool:
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(("---", "%%{")):
            return True
        first_word = stripped.split(maxsplit=1)[0].lower()
        if first_word in MERMAID_STARTERS:
            return True
    return False


def _is_npm_config_warning(line: str) -> bool:
    lowered = line.strip().lower()
    if not lowered.startswith("npm warn unknown user config"):
        return False
    return "this will stop working in the next major version of npm" in lowered or "unknown user config" in lowered


def filter_nonfatal_cli_output(value: str) -> str:
    lines = value.splitlines()
    filtered = [line for line in lines if not _is_npm_config_warning(line)]
    return "\n".join(filtered).strip()


def _split_svg_lines(value: str, width: int = 100, limit: int = 28) -> list[str]:
    words = value.replace("\t", " ").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
        if len(lines) >= limit:
            break
    if current and len(lines) < limit:
        lines.append(current)
    if len(lines) == limit and len(words) > sum(len(line.split()) for line in lines):
        lines[-1] = lines[-1][: max(0, width - 4)] + " ..."
    return lines or ["No Mermaid source available."]


def build_fallback_mermaid_source(source: str, reason: str) -> str:
    reason_text = _escape_label_text(reason.splitlines()[0][:120] or "Mermaid render failed")
    source_lines = [line.strip() for line in source.splitlines() if line.strip()][:6]
    nodes = [
        "%% Auto-generated fallback. The original Mermaid source did not render cleanly.",
        "flowchart TD",
        "  fallback[\"Mermaid render fallback\"]",
        f"  reason[\"{reason_text}\"]",
        "  fallback --> reason",
    ]
    previous = "reason"
    for index, line in enumerate(source_lines, start=1):
        node = f"line{index}"
        label = _escape_label_text(line[:120])
        nodes.append(f"  {node}[\"{label}\"]")
        nodes.append(f"  {previous} --> {node}")
        previous = node
    nodes.extend(
        [
            "  classDef fallback fill:#FFF4CC,stroke:#FFB300,color:#123E54,stroke-width:2px;",
            "  classDef issue fill:#FDE9E6,stroke:#E01B06,color:#123E54;",
            "  class fallback fallback;",
            "  class reason issue;",
        ]
    )
    return "\n".join(nodes) + "\n"


def write_svg_fallback(output: Path, source: str, reason: str) -> None:
    lines = _split_svg_lines(f"Reason: {reason}\n\nSource: {source}")
    line_height = 24
    height = 160 + len(lines) * line_height
    text_nodes = "\n".join(
        f'<text x="48" y="{144 + index * line_height}" class="body">{html.escape(line)}</text>'
        for index, line in enumerate(lines)
    )
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" viewBox="0 0 1200 {height}">
  <rect width="1200" height="{height}" fill="#F6F7F9"/>
  <rect x="32" y="32" width="1136" height="{height - 64}" rx="8" fill="#FFFFFF" stroke="#B7CBD2"/>
  <rect x="32" y="32" width="1136" height="64" rx="8" fill="#123E54"/>
  <style>
    .title {{ font: 700 24px Arial, sans-serif; fill: #FFFFFF; }}
    .body {{ font: 16px Arial, sans-serif; fill: #123E54; }}
    .warn {{ font: 700 16px Arial, sans-serif; fill: #E01B06; }}
  </style>
  <text x="56" y="72" class="title">Mermaid render fallback</text>
  <text x="48" y="120" class="warn">The diagram source was caught and converted into a safe fallback image.</text>
{text_nodes}
</svg>
'''
    output.write_text(svg, encoding="utf-8")


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    return pack("!I", len(data)) + chunk_type + data + pack("!I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)


def write_png_fallback(output: Path, reason: str) -> None:
    width, height = 1200, 630
    background = bytes((246, 247, 249))
    header = bytes((18, 62, 84))
    warning = bytes((224, 27, 6))
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            if 32 <= x < width - 32 and 32 <= y < 96:
                raw.extend(header)
            elif 48 <= x < width - 48 and 128 <= y < 132:
                raw.extend(warning)
            else:
                raw.extend(background)
    text_chunk = _png_chunk(b"tEXt", f"Mermaid render fallback\x00{reason[:500]}".encode("latin-1", errors="replace"))
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)) + text_chunk + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _png_chunk(b"IEND", b"")
    output.write_bytes(png)


def render_candidate(npx: str, source: str, output: Path, timeout_seconds: int) -> tuple[bool, str]:
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mmd", mode="w", encoding="utf-8") as tmp:
        tmp.write(source)
        input_path = Path(tmp.name)
    puppeteer_config_path: Path | None = None
    try:
        cmd = [npx, "-y", "@mermaid-js/mermaid-cli@11.6.0", "-i", str(input_path), "-o", str(output)]
        with tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="w", encoding="utf-8") as puppeteer_config:
            puppeteer_config.write('{"args":["--no-sandbox","--disable-setuid-sandbox"]}')
            puppeteer_config_path = Path(puppeteer_config.name)
        cmd.extend(["-p", str(puppeteer_config_path)])
        background_color = extract_background_color(source)
        if background_color:
            cmd.extend(["-b", background_color])
        env = os.environ.copy()
        with tempfile.TemporaryDirectory(prefix="mermaid-npm-cache-") as npm_cache:
            env["npm_config_cache"] = npm_cache
            process = subprocess.Popen(cmd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                stdout, stderr = process.communicate(timeout=timeout_seconds)
            except subprocess.TimeoutExpired as error:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    process.kill()
                try:
                    stdout, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    stdout = error.stdout or ""
                    stderr = error.stderr or ""
                output.unlink(missing_ok=True)
                timeout_output = filter_nonfatal_cli_output("\n".join(str(part).strip() for part in (stdout, stderr) if str(part).strip()))
                return False, timeout_output or f"Mermaid CLI timed out after {timeout_seconds} seconds"
        if process.returncode == 0 and output.exists() and output.stat().st_size > 0:
            return True, ""
        message = filter_nonfatal_cli_output("\n".join(part.strip() for part in (stdout, stderr) if part.strip()))
        return False, message or f"Mermaid CLI exited with code {process.returncode}"
    finally:
        input_path.unlink(missing_ok=True)
        if puppeteer_config_path:
            puppeteer_config_path.unlink(missing_ok=True)


def write_direct_fallback(output: Path, output_format: str, source: str, reason: str) -> None:
    if output_format == "png":
        write_png_fallback(output, reason)
    else:
        write_svg_fallback(output, source, reason)


def read_source(args: argparse.Namespace) -> str:
    if args.stdin:
        payload = sys.stdin.read()
        if not payload.strip():
            raise SystemExit("No Mermaid content provided on stdin")
        return payload

    input_path = Path(args.input)
    if not input_path.is_file():
        raise SystemExit(f"Input file not found: {input_path}")
    return input_path.read_text(encoding="utf-8-sig", errors="replace")


def build_render_candidates(normalized_source: str) -> list[tuple[str, str]]:
    sanitized_source = sanitize_html_and_unicode(normalized_source)
    if not looks_like_mermaid(normalized_source):
        return [("fallback-source", build_fallback_mermaid_source(normalized_source, "Input does not start with a recognized Mermaid diagram declaration."))]

    candidates = [("original", normalized_source)]
    if sanitized_source != normalized_source:
        candidates.append(("sanitized", sanitized_source))
    return candidates


def resolve_npx() -> tuple[str, list[str]]:
    try:
        return ensure_npx(), []
    except FileNotFoundError as error:
        return "", [str(error)]


def render_with_cli(candidates: list[tuple[str, str]], npx: str, output: Path, timeout_seconds: int, errors: list[str], normalized_source: str) -> bool:
    saw_timeout = False
    for label, candidate_source in candidates:
        ok, message = render_candidate(npx, candidate_source, output, timeout_seconds)
        if ok:
            if label != "original":
                print(f"Mermaid rendered via {label} fallback", file=sys.stderr)
            print(output)
            return True
        if "timed out" in message.lower():
            saw_timeout = True
        errors.append(f"{label}: {message}")

    if saw_timeout:
        return False

    fallback_source = build_fallback_mermaid_source(normalized_source, errors[-1] if errors else "Mermaid render failed")
    ok, message = render_candidate(npx, fallback_source, output, timeout_seconds)
    if ok:
        print("Mermaid rendered as safe fallback diagram", file=sys.stderr)
        print(output)
        return True
    errors.append(f"safe-fallback: {message}")
    return False


def main() -> None:
    args = parse_args()

    if args.stdin and args.input:
        raise SystemExit("Use either --stdin or --input, not both")
    if not args.stdin and not args.input:
        raise SystemExit("Either --stdin or --input is required")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    source_text = read_source(args)
    normalized_source = normalize_source(source_text)
    candidates = build_render_candidates(normalized_source)
    npx, errors = resolve_npx()
    if npx and render_with_cli(candidates, npx, output, args.render_timeout, errors, normalized_source):
        return

    reason = errors[-1] if errors else "Mermaid render failed before producing an artifact."
    write_direct_fallback(output, args.format, normalized_source, reason)
    print("Mermaid rendered as direct fallback image", file=sys.stderr)

    print(output)


if __name__ == "__main__":
    main()
