---
name: mermaid
description: Create Mermaid diagrams from prompts or structured input, including flowcharts, sequence diagrams, state diagrams, class diagrams, ER diagrams, gantt charts, journey diagrams, mindmaps, timelines, and git graphs. Preferred default for diagrams unless another format is explicitly requested or Mermaid cannot satisfy the layout/editing need. Use this when the user wants a diagram, architecture overview, process flow, sequence visualization, dependency map, or Mermaid code/rendered SVG/PNG.
---

# Mermaid

## Pfadauflösung (verbindlich)

Der Skill-Loader nennt zu Beginn `Base directory for this skill: <absoluter Pfad>`.
Setze `SKILL_DIR` auf genau diesen Pfad und rufe alle Skripte darüber auf:

```bash
SKILL_DIR="<base directory for this skill>"
```

Rate niemals repo-relative Pfade wie `.claude/skills/...`. Dieser Skill kann aus einem
installierten Copilot-Plugin unter `~/.copilot/installed-plugins/` geladen sein, wo es
relativ zum aktuellen Arbeitsverzeichnis kein `.claude/skills/` gibt.

Use this skill when the user wants a diagram that should be expressed as Mermaid code or rendered from Mermaid.

Typical triggers:
- `mermaid`
- `diagramm`
- `flowchart`
- `sequence diagram`
- `state diagram`
- `class diagram`
- `er diagram`
- `entity relationship`
- `gantt`
- `journey`
- `mindmap`
- `timeline`
- `git graph`
- architecture/process/data-flow/dependency visualizations

## What this skill does

1. Choose the best Mermaid diagram type for the request.
2. Generate clean Mermaid syntax.
3. If the user wants files or a preview, write a `.mmd` file and optionally render it to `svg` or `png`.
4. Return both the Mermaid source and, when requested, the rendered artifact.

## Default behavior

- Always return a Mermaid code block first unless the user explicitly wants file-only output.
- Treat Mermaid as the preferred default diagram format in this workspace. Use draw.io, Excalidraw, or custom SVG only when the user explicitly requests it, an existing non-Mermaid asset must be edited, or Mermaid cannot meet a hard layout/editability requirement.
- Prefer simple, readable diagrams over over-dense ones.
- Use stable IDs and short labels.
- If the request is ambiguous, choose the most pragmatic Mermaid type and proceed.
- Default to a calm calm, readable category palette with readable typography.

## Diagram design policy

- Avoid node overlap by splitting dense diagrams into subgraphs, extra ranks, or extra rows instead of compressing.
- A connector may touch only its source and target. In the rendered output, no line, arrowhead, or edge label may cross or cover an unrelated node, label, legend, or subgraph title.
- Reserve generous layout corridors through Mermaid configuration, normally with `nodeSpacing` and `rankSpacing` of at least `40` and extra space between subgraphs.
- Choose orientation, subgraph order, and edge declaration order before styling. For dense flowcharts, compare supported renderers such as ELK and Dagre and keep the version with the clearest routes.
- If a rendered connector still crosses a node, rearrange or split the diagram. If exact waypoint control is required, switch to draw.io rather than claiming Mermaid can guarantee the geometry.
- For dashboard-style outputs with tables/widgets, enforce non-overlapping layout blocks (compute section bounds and place next section below previous max Y with safety gap).
- Encode status/messages semantically: success = green with icon (✅), error = red with icon (❌), warning = yellow with icon (⚠️).
- In status columns, prefer icon-only status markers (e.g., only ✅/❌) when requested; avoid redundant words like SUCCESS/ERROR.
- For stage/environment columns, use consistent fixed colors per environment (e.g., dev/qs/prod) across header and cell values.
- For project names, apply a stable category palette and reuse identical category colors in all sections/tables.
- Ensure each project remains visually distinguishable, while preserving consistent project color assignment across all widgets in the same dashboard.
- For ranked finding lists (e.g., top vulnerabilities/issues), support top-to-bottom color fade to indicate descending priority.
- For deployment comparison rows, support rule-based conditional coloring (e.g., equality green, suspicious version ordering red) with explicit precedence rules.
- For project-board overview widgets, prefer pie-chart visualization for lane/category distribution and include absolute counts plus percentages.
- For workflow overview widgets, use three side-by-side tables (fails/success/runs) and apply per-row color fade by rank.
- For Documentation context blocks, provide a short narrative description (short-to-medium length) that explains purpose and scope, not only bullet titles.
- Always render a Mend widget even when no Mend data is available, including a clear unavailable-scope state.
- Use curves only when they improve the rendered route; a decorative curve never overrides node clearance.
- Keep sibling nodes and nested parent/subgraph contents visually separated.
- Use one consistent palette per category and distinct palettes across categories.
- Keep labels short enough to remain readable at normal preview size.
- When Mermaid supports it, prefer explicit theme/init config with extra spacing and category classes.

## Visual contract

- Use deep blue `#123E54` for framing and primary text, cool gray `#F6F7F9` or `#EDF0F3` for canvas regions, and white `#FFFFFF` for primary nodes or panels.
- Use green `#20970C` or `#068010` for primary accents and petrol `#008285` or `#006E70` for secondary accents.
- Use amber `#FFB300` for warnings, red `#E01B06` for critical/open states, and gray `#999999` or `#B7CBD2` for neutral or uncertain states.
- Never encode status with color alone; combine it with an icon or explicit marker.
- Use a sober sans-serif similar to `Noto Sans Display`; avoid neon, glass, 3D, and decorative styling without function.

## Diagram type selection

- **Flowchart**: processes, workflows, decision trees, tool flows
- **Sequence diagram**: actors/services exchanging messages over time
- **State diagram**: lifecycle/state transitions
- **Class diagram**: types, models, interfaces, inheritance
- **ER diagram**: database entities and relationships
- **Gantt**: schedules, timelines, execution plans
- **Journey**: user journeys / step experience maps
- **Mindmap**: topic trees / clustered ideas
- **Timeline**: dated/historical event sequences
- **Git graph**: branching/merge history concepts

## Rendering

Preferred in this VS Code agent context:
- Use the built-in Mermaid renderer tool directly (no local Node/Chromium dependency).
- Use the CLI helper script only when a file artifact is explicitly required.
- The CLI helper normalizes UTF-8 input, removes Markdown fences, strips unsafe control characters, retries with sanitized HTML/Unicode labels, bounds `mmdc` runtime, and writes a deterministic fallback SVG/PNG if Mermaid CLI cannot render the source.
- Each Mermaid CLI render attempt has a default timeout of 600 seconds (10 minutes). Use `--render-timeout` only when a different bound is explicitly needed.
- A render command must leave behind an image artifact at the requested output path. Syntax, HTML, Unicode, `npx`, Chromium, or timeout problems are captured as fallback-image context instead of becoming an unhandled failure.

Canonical render helper:

```bash
python "$SKILL_DIR/scripts/render_mermaid.py" --input "/abs/path/diagram.mmd" --output "/abs/path/diagram.svg" --format svg
```

PNG render:

```bash
python "$SKILL_DIR/scripts/render_mermaid.py" --input "/abs/path/diagram.mmd" --output "/abs/path/diagram.png" --format png
```

Render from stdin:

```bash
printf '%s\n' 'flowchart TD' 'A[Start] --> B[Finish]' | python "$SKILL_DIR/scripts/render_mermaid.py" --stdin --output "/abs/path/diagram.svg" --format svg
```

## Workflow

1. Infer the best Mermaid diagram type from the request.
2. Choose an orientation and grouping that minimizes crossings before writing nodes and edges.
3. Add category-based `classDef` styling for a modern, readable palette.
4. Generate Mermaid code.
5. If the user wants a file, save it as `.mmd`.
6. Render via `render_mermaid.py` whenever the environment permits, even when only source was requested; the helper must produce a rendered artifact or fallback artifact.
7. Inspect the rendered SVG or PNG at the intended display size for connector/node collisions, clipped text, covered labels, canvas overflow, and unreadable density.
8. If a visual check fails, change orientation, renderer, spacing, grouping, or diagram scope and render again. Escalate to draw.io when exact routing remains necessary.
9. Return the Mermaid source, created file path(s), and visual inspection status.

## Notes

- The render helper uses `npx @mermaid-js/mermaid-cli`, so a persistent global install is not required.
- On some Windows setups, `npm/npx` can fail with `EPERM` cleanup errors, hang, or lose Chromium/Puppeteer access; if that happens, the helper writes a safe fallback image and reports the fallback on stderr.
- Do not leave the user with only Mermaid source when an image path was requested. If a true Mermaid render is impossible, return the fallback image plus the `.mmd` source.
- Prefer `svg` as the default render format unless the user explicitly asks for `png`.
- For flowcharts, use an `init` block with explicit spacing and category `classDef`s. Select a curve only after checking its rendered connector geometry.
- If rendering is unavailable, say so explicitly and do not claim that overlap freedom was visually verified.
- Keep paths workspace-relative (`.claude/skills/mermaid/scripts/...`) so the skill works in VS Code across Windows/macOS/Linux.
