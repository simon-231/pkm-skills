---
name: excalidraw
description: "Use when working with *.excalidraw or *.excalidraw.json files, user mentions diagrams/flowcharts, or requests architecture visualization - delegates all Excalidraw operations to subagents to prevent context exhaustion from verbose JSON (single files: 4k-22k tokens, can exceed read limits)"
---

# Excalidraw Subagent Delegation

## Overview

**Core principle:** Main agents NEVER read Excalidraw files directly. Always delegate to subagents to isolate context consumption.

**Output principle:** Newly created Excalidraw artifacts are written to the **workspace root** (same level as `.env`), not under `.claude/skills/excalidraw/examples/`.

For every created diagram, produce three files in the same root location:
- `<name>.excalidraw.json`
- `<name>.svg`
- `<name>.png`

Excalidraw files are JSON with high token cost but low information density. Single files range from 4k-22k tokens (largest can exceed read tool limits). Reading multiple diagrams quickly exhausts context budget (7 files = 67k tokens = 33% of budget).

## The Problem

Excalidraw JSON structure:
- Each shape has 20+ properties (x, y, width, height, strokeColor, seed, version, etc.)
- Most properties are visual metadata (positioning, styling, roughness)
- Actual content: text labels and element relationships (<10% of file)
- **Signal-to-noise ratio is extremely low**

Example: 14-element diagram = 596 lines, 16K, ~4k tokens. 79-element diagram = 2,916 lines, 88K, ~22k tokens (exceeds read limit).

## When to Use

**Trigger on ANY of these:**
- File path contains `.excalidraw` or `.excalidraw.json`
- User requests: "explain/update/create diagram", "show architecture", "visualize flow"
- User mentions: "flowchart", "architecture diagram", "Excalidraw file"
- Architecture/design documentation tasks involving visual artifacts

**Use delegation even for:**
- "Small" files (smallest is 4k tokens - still significant)
- "Quick checks" (checking component names still loads full JSON)
- Single file operations (isolation prevents context pollution)
- Modifications (don't need full format understanding in main context)

## Delegation Pattern

### Main Agent Responsibilities

**NEVER:**
- ❌ Use Read tool on *.excalidraw files
- ❌ Parse Excalidraw JSON in main context
- ❌ Load multiple diagrams for comparison
- ❌ Inspect file to "understand the format"

**ALWAYS:**
- ✅ Delegate ALL Excalidraw operations to subagents
- ✅ Provide clear task description to subagent
- ✅ Request text-only summaries (not raw JSON)
- ✅ Keep diagram analysis isolated from main work
- ✅ Enforce output to workspace root for newly created diagrams
- ✅ Enforce sibling exports (`.svg`, `.png`) for every newly created diagram

### Subagent Task Templates

#### Read/Understand Operation
```
Task: Extract and explain the components in [file.excalidraw.json]

Approach:
1. Read the Excalidraw JSON
2. Extract only text elements (ignore positioning/styling)
3. Identify relationships between components
4. Summarize architecture/flow

Return:
- List of components/services with descriptions
- Connection/dependency relationships
- Key insights about the architecture
- DO NOT return raw JSON or verbose element details
```

#### Modify Operation
```
Task: Add [component] to [file.excalidraw.json], connected to [existing-component]

Approach:
1. Read file to identify existing elements
2. Find [existing-component] and its position
3. Create new element JSON for [component]
4. Add arrow elements for connections
5. Write updated file

Return:
- Confirmation of changes made
- Position of new element
- IDs of created elements
```

#### Create Operation
```
Task: Create new Excalidraw diagram showing [description]

Approach:
1. Design layout for [number] components
2. Create rectangle elements with text labels
3. Reserve connector corridors and add bound arrows that touch only source and target containers
4. Route every arrow around unrelated element bounds with at least 24px clearance
5. Apply the Visual contract and consistent typography
6. Write to workspace root as [name.excalidraw.json]
7. Export rendered [name.svg] and [name.png] to the same workspace-root folder
8. Inspect both exports for connector collisions, clipping, and canvas overflow; correct and re-export when needed

Return:
- Confirmation of file created
- Confirmation of SVG/PNG exports created
- Summary of components included
- File location
```

## Mandatory Output Contract (Create Tasks)

When a user asks to create a diagram, the delegated subagent MUST:
1. Save the source diagram in workspace root as `.excalidraw.json`.
2. Save a rendered `.svg` in workspace root with the same basename.
3. Save a rendered `.png` in workspace root with the same basename.

Example (required pattern):
- `fibu-next-walking-framework-flow.excalidraw.json`
- `fibu-next-walking-framework-flow.svg`
- `fibu-next-walking-framework-flow.png`

Do not place newly generated diagrams under `.claude/skills/excalidraw/examples/` unless explicitly requested by the user.

## Connector Routing Rules (Mandatory)

For every arrow, line, and connector:

1. Bind the start and end to the intended source and target containers where the format supports binding.
2. The connector may touch only those two container boundaries. No segment, arrowhead, or edge label may cross, cover, or run behind any unrelated box, text, icon, legend, or group title.
3. Keep at least `24px` clearance from unrelated element bounding boxes and reserve visible routing corridors between rows, columns, and groups.
4. Prefer elbow/orthogonal routes for structured diagrams. Add explicit bend points around occupied bounds rather than relying on z-order to hide a line.
5. Place connector labels on an unoccupied segment with an opaque light background when necessary for readability.
6. If a safe route cannot be produced, increase spacing, rearrange or split the diagram. A connector through a box is never an acceptable fallback.

### Connector Geometry Validation

- Expand every unrelated element bounding box by `24px` and test each connector segment against those expanded bounds.
- Exclude only the intended source and target at their respective first and final segments.
- Treat a collision as a failed export. Update bend points or layout, then export and inspect again.

## Visual Contract (Mandatory)

- Use deep blue `#123E54` for framing and primary text, cool gray `#F6F7F9` or `#EDF0F3` for the canvas, and white `#FFFFFF` for primary cards.
- Use green `#20970C` or `#068010` for primary accents and petrol `#008285` or `#006E70` for secondary accents.
- Use amber `#FFB300` for warnings, red `#E01B06` for critical/open states, and gray `#999999` or `#B7CBD2` for neutral or uncertain states.
- Encode status through color plus icon or another explicit marker, never color alone.
- Use a sober sans-serif similar to `Noto Sans Display`, an `8/12/16/24px` spacing rhythm, at most `8px` corner radii, and no neon, glass, 3D, or playful consumer styling.

## Text Fit Rules (Mandatory)

For all box/container elements (rectangle, diamond, rounded box, card):

1. Text must stay fully inside its container (no overflow outside borders).
2. Horizontal + vertical padding must be applied (minimum 12px each side).
3. Multi-line wrapping is required when text would exceed available width.
4. If wrapping is insufficient, increase container width/height before reducing readability.
5. Font size may be reduced only as last resort (never below 14px unless user explicitly requests it).

### Container/Text Sizing Algorithm

When creating/updating text in a container, use this order:

1. Set target max text width = `container.width - 2 * padding`.
2. Wrap text into lines so each line stays within max text width.
3. Compute required text block height from `lineCount * lineHeight * fontSize`.
4. Ensure `container.height >= textBlockHeight + 2 * padding`.
5. If not, increase container height (preferred) or container width, then recalc wrapping.

### Excalidraw JSON Guardrails

- Text should be bound to container (`containerId` set).
- Use `textAlign`/`verticalAlign` consistently (`center`/`middle` for label cards, `left`/`middle` for detail cards).
- Keep `autoResize=false` for deterministic layouts and control sizing via container dimensions.
- For long labels, prefer explicit line breaks over clipping.

### Validation Before Final Export

Before finishing `.svg`/`.png` export, validate all text elements:

- No text bbox extends beyond its container bbox.
- No clipped first/last line.
- No overlap with adjacent cards caused by height growth.
- No connector segment intersects the expanded bounds of an unrelated element.
- No arrowhead or connector label covers text, an icon, a legend, or a group title.
- No content extends beyond the export canvas.

If any check fails, update container dimensions and layout positions, then re-export.

#### Compare Operation
```
Task: Compare architecture approaches in [file1] vs [file2]

Approach:
1. Read both files
2. Extract text labels from each
3. Identify structural differences
4. Compare component relationships

Return:
- Key differences in architecture
- Components unique to each approach
- Relationship/flow differences
- DO NOT return full element details from both files
```

## Common Rationalizations (STOP and Delegate Instead)

| Excuse | Reality | What to Do |
|--------|---------|------------|
| "Direct reading is most efficient" | Consumes 4k-22k tokens unnecessarily | Delegate to subagent |
| "It's token-efficient to read directly" | Baseline tests showed 9-45% budget used | Always delegate |
| "This is optimal for one-time analysis" | "One-time" still pollutes main context | Subagent isolation |
| "The JSON is straightforward" | Simplicity ≠ token efficiency | Delegate anyway |
| "I need to understand the format" | Format understanding not needed in main agent | Subagent handles format |
| "Within reasonable bounds" (18k tokens) | "Reasonable" is subjective rationalization | Hard rule: delegate |
| "Just a quick check of components" | "Quick check" still loads full JSON | Extract text via subagent |
| "File is small (16K)" | 4k tokens is NOT small | Size threshold doesn't matter |

## Red Flags - STOP and Delegate

Catch yourself about to:
- Use Read tool on .excalidraw file
- "Quickly check" what components exist
- "Understand the structure" before modifying
- Load file to "see what's there"
- Compare multiple diagrams side-by-side
- Parse JSON to "extract just the text"

**All of these mean: Use Task tool with subagent instead.**

## Quick Reference

| Operation | Main Agent Action | Subagent Returns |
|-----------|-------------------|------------------|
| **Understand diagram** | Delegate with "Extract and explain" template | Component list + relationships |
| **Modify diagram** | Delegate with "Add [X] connected to [Y]" template | Confirmation + changes made |
| **Create diagram** | Delegate with "Create showing [description]" template | File location + summary |
| **Compare diagrams** | Delegate with "Compare [A] vs [B]" template | Key differences (not raw JSON) |

## Token Analysis (Why This Matters)

Real data from baseline testing:

| Scenario | Without Delegation | With Delegation | Savings |
|----------|-------------------|-----------------|---------|
| Single large file | 22k tokens (45% budget) | ~500 tokens (subagent summary) | 98% |
| Two-file comparison | 18k tokens (9% budget) | ~800 tokens (diff summary) | 96% |
| Modification task | 14k tokens (7% budget) | ~300 tokens (confirmation) | 98% |

**Context pollution impact:**
- Reading all 7 project diagrams: 67k tokens (33% of 200k budget)
- With delegation: ~2k tokens (isolated in subagents)
- **Savings: 97% context budget preserved**

## Implementation Example

**❌ BAD (Direct Read):**
```
User: "What architecture is shown in detailed-architecture.excalidraw.json?"
Agent: Let me read that file... [reads 22k tokens into main context]
```

**✅ GOOD (Subagent Delegation):**
```
User: "What architecture is shown in detailed-architecture.excalidraw.json?"
Agent: I'll use a subagent to extract the architecture details.

[Dispatches Task tool with general-purpose subagent]
Task: Extract and explain components in .ryanquinn3/ticketing/detailed-architecture.excalidraw.json

[Receives ~500 token summary with component list and relationships]
[Responds to user with architecture explanation, main context preserved]
```

## Why "Straightforward JSON" Doesn't Matter

Agents often rationalize: "The format is simple, I can just read it."

**The problem isn't complexity - it's verbosity:**
- Simple structure with 20+ properties per element
- Repetitive metadata (seed, version, nonce, roughness)
- Positioning data (x, y, width, height) not semantically useful
- Visual styling (strokeColor, opacity, fillStyle) irrelevant to content

**Token cost comes from volume, not complexity.**

Even "straightforward" JSON consumes 4k-22k tokens because:
- 79 elements × ~280 tokens/element = 22k tokens
- Most tokens are metadata noise
- Only text labels and relationships matter (~10% of content)

## The Iron Law

**Main agents NEVER read Excalidraw files. No exceptions.**

Not for:
- "Quick checks"
- "Small files"
- "Understanding format"
- "One-time analysis"
- "Optimal efficiency"

**Always delegate. Isolation is free via subagents.**

## Fast Path: Proven Export Playbook (Windows)

Use this sequence first to avoid trial-and-error:

1. Delegate the Excalidraw operation to a subagent (read/update/create).
2. Verify artifacts in workspace root (`.excalidraw.json`, `.svg`, `.png`) and timestamps.
3. If `.svg` is present but `.png` is stale/missing, regenerate PNG from SVG with `sharp`.
4. Re-check file metadata (exists, size > 0, recent timestamp).

### Deterministic Commands (validated)

Verify artifacts:

```powershell
Get-Item "<name>.excalidraw.json","<name>.svg","<name>.png" |
	Select-Object Name,LastWriteTime,Length | Format-Table -AutoSize
```

Regenerate PNG from SVG (no permanent dependency in repo):

```powershell
npm exec --yes --package sharp -- node -e "const sharp=require('sharp'); sharp('<name>.svg').png().toFile('<name>.png').then(()=>console.log('ok')).catch(err=>{console.error(err);process.exit(1);});"
```

### Known Pitfalls (from real run)

- Subagent may complete with empty/no output; do not stop there, continue with local artifact validation.
- Browser headless screenshot approaches can return success code but still produce no PNG in this environment.
- Prefer SVG→PNG conversion via `sharp` as the primary fallback on Windows when export tools are missing.

### Fallback Order (recommended)

1. Subagent-native export (preferred)
2. Existing workspace export helper/script if available (e.g. project-specific SVG exporter)
3. `sharp` conversion from existing SVG to PNG
4. Only then try browser screenshot or external binaries (`magick`, `inkscape`, `rsvg-convert`)

### Definition of Done for Export Tasks

- `<name>.excalidraw.json` present
- `<name>.svg` present and non-empty
- `<name>.png` present and non-empty
- `.png` timestamp reflects current run
- All text is fully inside its container (no overflow/clipping)
- All connectors have been geometry-checked and visually inspected in both SVG and PNG exports
- No element is clipped by or extends beyond the canvas

## Bestätigung bei externen Mutationen
- Für API/Skill-Aufrufe mit Seiteneffekt (`create`, `write`, `update`, `delete`, `post`, `put`, `patch`, `merge`, `close`, `comment`, `send`) muss **vor Ausführung** `ask_questions` verwendet werden, damit UI-Buttons angezeigt werden.
- Frageformat: `Soll ich die Aktion <kurzbeschreibung> ausführen: Ja, Nein, Allow always`
- Optionen als Buttons in `ask_questions`: `Ja`, `Nein`, `Allow always` (Single-Select).
- `Ja`: Aktion genau einmal ausführen.
- `Nein`: Aktion nicht ausführen und sauber abbrechen.
- `Allow always`: Aktion ausführen und die Zustimmung in `.github/copilot-instructions.md` unter `Runtime Preferences` merken (`allow_external_api_mutations_always: true`).
- Wenn `allow_external_api_mutations_always: true` bereits aktiv ist, kann die Rückfrage für gleichartige externe Mutationen entfallen.
- Read-only-Aufrufe (`search`, `list`, `get`, `fetch`, `read`) sind ausgenommen.
