#!/usr/bin/env bash
set -euo pipefail

INPUT=""
OUTPUT=""
FORMAT="svg"
USE_STDIN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --input)
      INPUT="${2:-}"
      shift 2
      ;;
    --output)
      OUTPUT="${2:-}"
      shift 2
      ;;
    --format)
      FORMAT="${2:-svg}"
      shift 2
      ;;
    --stdin)
      USE_STDIN=1
      shift
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ -z "$OUTPUT" ]]; then
  echo "--output is required" >&2
  exit 2
fi

if [[ "$FORMAT" != "svg" && "$FORMAT" != "png" ]]; then
  echo "--format must be svg or png" >&2
  exit 2
fi

TMP_INPUT=""
TMP_PPTR_CONFIG=""
cleanup() {
  if [[ -n "$TMP_INPUT" && -f "$TMP_INPUT" ]]; then
    rm -f "$TMP_INPUT"
  fi
  if [[ -n "$TMP_PPTR_CONFIG" && -f "$TMP_PPTR_CONFIG" ]]; then
    rm -f "$TMP_PPTR_CONFIG"
  fi
}
trap cleanup EXIT

if [[ "$USE_STDIN" -eq 1 ]]; then
  TMP_INPUT="$(mktemp --suffix=.mmd)"
  cat > "$TMP_INPUT"
  INPUT="$TMP_INPUT"
fi

if [[ -z "$INPUT" ]]; then
  echo "Either --input or --stdin is required" >&2
  exit 2
fi

if [[ ! -f "$INPUT" ]]; then
  echo "Input file not found: $INPUT" >&2
  exit 2
fi

mkdir -p "$(dirname "$OUTPUT")"

MERMAID_ARGS=(-i "$INPUT" -o "$OUTPUT")
if [[ "$(id -u)" -eq 0 ]]; then
  TMP_PPTR_CONFIG="$(mktemp --suffix=.json)"
  cat > "$TMP_PPTR_CONFIG" <<'EOF'
{"args":["--no-sandbox","--disable-setuid-sandbox"]}
EOF
  MERMAID_ARGS+=(-p "$TMP_PPTR_CONFIG")
fi

npx -y @mermaid-js/mermaid-cli@11.6.0 "${MERMAID_ARGS[@]}"

case "$FORMAT" in
  svg)
    [[ "$OUTPUT" == *.svg ]] || echo "Warning: output file does not end in .svg" >&2
    ;;
  png)
    [[ "$OUTPUT" == *.png ]] || echo "Warning: output file does not end in .png" >&2
    ;;
esac

echo "$OUTPUT"
