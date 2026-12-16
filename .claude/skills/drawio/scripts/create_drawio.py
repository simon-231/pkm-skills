#!/usr/bin/env python3
"""Erzeugt aus einer kompakten JSON-Spec ein editierbares draw.io-Diagramm (.drawio / mxfile).

Aufruf: python3 create_drawio.py <spec.json> <ausgabe.drawio>

Portierung des PowerShell-Generators aus orgscm/awesome-copilot-at-org (skills/drawio).
Die Spec-Felder sind identisch: nodes, edges, direction, nodes_per_row, gap_x, gap_y,
start_x, start_y, page_width, page_height, overlap_padding.
"""
import argparse
import json
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

THEME = {
    "fill": "#e0f2fe",
    "stroke": "#0284c7",
    "text": "#1f2937",
    "accent_fill": "#dcfce7",
    "accent_stroke": "#16a34a",
    "warn_fill": "#fef3c7",
    "warn_stroke": "#d97706",
    "note_fill": "#fee2e2",
    "note_stroke": "#dc2626",
    "service_fill": "#ede9fe",
    "service_stroke": "#7c3aed",
    "storage_fill": "#dbeafe",
    "storage_stroke": "#2563eb",
    "external_fill": "#fce7f3",
    "external_stroke": "#db2777",
    "control_fill": "#cffafe",
    "control_stroke": "#0891b2",
    "output_fill": "#ecfccb",
    "output_stroke": "#65a30d",
}

CATEGORY_GROUPS = [
    ({"service", "api", "worker", "compute"}, "service"),
    ({"storage", "database", "bucket", "cache"}, "storage"),
    ({"external", "user", "client", "third-party"}, "external"),
    ({"control", "router", "decision", "workflow"}, "control"),
    ({"output", "artifact", "delivery"}, "output"),
]
SHAPE_PALETTE = {
    "terminator": "accent",
    "decision": "warn",
    "note": "note",
    "database": "storage",
}

COMMON_STYLE = "{extra}whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};strokeWidth=2;fontColor={text};fontSize=15;spacing=12;"
SHAPE_STYLES = {
    "process": "rounded=1;arcSize=18;",
    "terminator": "rounded=1;arcSize=50;",
    "decision": "rhombus;",
    "database": "shape=cylinder;boundedLbl=1;",
    "note": "shape=note;",
    "actor": "shape=umlActor;",
    "input": "shape=parallelogram;perimeter=parallelogramPerimeter;",
    "document": "shape=document;boundedLbl=1;",
}
SHAPE_SIZES = {
    "actor": (90, 140),
    "decision": (180, 100),
    "database": (160, 90),
    "note": (180, 110),
    "document": (170, 100),
}
DEFAULT_SIZE = (160, 70)


def palette(shape: str, category: str) -> tuple[str, str]:
    cat = (category or "").strip().lower()
    for names, key in CATEGORY_GROUPS:
        if cat in names:
            return THEME[f"{key}_fill"], THEME[f"{key}_stroke"]
    key = SHAPE_PALETTE.get(shape)
    if key:
        return THEME[f"{key}_fill"], THEME[f"{key}_stroke"]
    return THEME["fill"], THEME["stroke"]


def node_style(shape: str, category: str) -> str:
    fill, stroke = palette(shape, category)
    extra = SHAPE_STYLES.get(shape, SHAPE_STYLES["process"])
    return COMMON_STYLE.format(extra=extra, fill=fill, stroke=stroke, text=THEME["text"])


def edge_style(edge: dict) -> str:
    mode = str(edge.get("edge_style") or edge.get("style") or "orthogonal").strip().lower()
    color = str(edge.get("color") or "#64748b")
    style = f"html=1;strokeColor={color};strokeWidth=2;endArrow=block;endFill=1;"
    if mode == "curved":
        style += "curved=1;rounded=1;orthogonalLoop=1;jettySize=auto;"
    elif mode == "straight":
        style += "edgeStyle=none;rounded=0;"
    else:
        style += "edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;jettySize=auto;"
    if edge.get("dashed") or mode == "dashed":
        style += "dashed=1;"
    return style


def grid_position(index, direction, per_row, gap_x, gap_y, start_x, start_y):
    if direction == "vertical":
        col, row = index // per_row, index % per_row
    else:
        row, col = index // per_row, index % per_row
    return start_x + col * gap_x, start_y + row * gap_y


def overlaps(existing, x, y, w, h, padding):
    for ex, ey, ew, eh in existing:
        if x + w + padding <= ex or ex + ew + padding <= x:
            continue
        if y + h + padding <= ey or ey + eh + padding <= y:
            continue
        return True
    return False


def resolve_position(x, y, w, h, existing, gap_x, gap_y, start_x, page_width, padding):
    for _ in range(512):
        if not overlaps(existing, x, y, w, h, padding):
            return x, y
        x += gap_x
        if x + w > page_width - start_x:
            x = start_x
            y += gap_y
    raise ValueError("Knoten lassen sich nicht überlappungsfrei platzieren; weniger Knoten oder lockereres Layout wählen")


def read_spec(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Ungültige JSON-Spec: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Die JSON-Spec muss ein Objekt sein")
    if not data.get("nodes"):
        raise ValueError("Die Spec braucht ein nicht leeres Feld 'nodes'")
    return data


def build_document(spec: dict) -> ET.Element:
    page_name = str(spec.get("page", "Page-1"))
    direction = str(spec.get("direction", "horizontal")).lower()
    per_row = int(spec.get("nodes_per_row", 6))
    gap_x = int(spec.get("gap_x", 280))
    gap_y = int(spec.get("gap_y", 180))
    start_x = int(spec.get("start_x", 80))
    start_y = int(spec.get("start_y", 80))
    page_width = int(spec.get("page_width", 2200))
    page_height = int(spec.get("page_height", 1600))
    padding = int(spec.get("overlap_padding", 32))

    mxfile = ET.Element("mxfile", {
        "host": "app.diagrams.net",
        "modified": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": "24.7.17",
        "type": "device",
        "compressed": "false",
    })
    diagram = ET.SubElement(mxfile, "diagram", {"id": uuid.uuid4().hex[:12], "name": page_name})
    model = ET.SubElement(diagram, "mxGraphModel", {
        "dx": str(page_width), "dy": str(page_height), "grid": "1", "gridSize": "10",
        "guides": "1", "tooltips": "1", "connect": "1", "arrows": "1", "fold": "1",
        "page": "1", "pageScale": "1", "pageWidth": str(page_width),
        "pageHeight": str(page_height), "math": "0", "shadow": "0",
    })
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})

    cell_ids: dict[str, str] = {}
    occupied: list[tuple[int, int, int, int]] = []

    for index, node in enumerate(spec["nodes"]):
        if not isinstance(node, dict):
            raise ValueError("Jeder Knoten muss ein Objekt sein")
        node_id = str(node.get("id") or f"node_{index + 1}")
        label = str(node.get("label") or node_id)
        shape = str(node.get("shape", "process")).lower()
        width, height = SHAPE_SIZES.get(shape, DEFAULT_SIZE)
        px, py = grid_position(index, direction, per_row, gap_x, gap_y, start_x, start_y)
        x, y = int(node.get("x", px)), int(node.get("y", py))
        width, height = int(node.get("width", width)), int(node.get("height", height))
        x, y = resolve_position(x, y, width, height, occupied, gap_x, gap_y, start_x, page_width, padding)

        cell_id = f"node-{node_id}"
        cell_ids[node_id] = cell_id
        cell = ET.SubElement(root, "mxCell", {
            "id": cell_id, "value": label, "vertex": "1", "parent": "1",
            "style": node_style(shape, str(node.get("category", ""))),
        })
        ET.SubElement(cell, "mxGeometry", {
            "x": str(x), "y": str(y), "width": str(width), "height": str(height), "as": "geometry",
        })
        occupied.append((x, y, width, height))

    for index, edge in enumerate(spec.get("edges") or []):
        if not isinstance(edge, dict):
            raise ValueError("Jede Kante muss ein Objekt sein")
        source, target = str(edge.get("from", "")), str(edge.get("to", ""))
        if source not in cell_ids or target not in cell_ids:
            raise ValueError(f"Kante verweist auf unbekannten Knoten: '{source}' -> '{target}'")
        cell = ET.SubElement(root, "mxCell", {
            "id": f"edge-{index + 1}", "value": str(edge.get("label", "")),
            "style": edge_style(edge), "edge": "1", "parent": "1",
            "source": cell_ids[source], "target": cell_ids[target],
        })
        ET.SubElement(cell, "mxGeometry", {"relative": "1", "as": "geometry"})

    return mxfile


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", type=Path, help="JSON-Spec (UTF-8)")
    parser.add_argument("output", type=Path, help="Ziel-Datei .drawio")
    args = parser.parse_args()

    try:
        tree = ET.ElementTree(build_document(read_spec(args.spec)))
    except (OSError, ValueError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    ET.indent(tree, space="  ")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tree.write(args.output, encoding="utf-8", xml_declaration=True)
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
