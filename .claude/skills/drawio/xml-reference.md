# draw.io XML reference (manual editing)

> This palette and shape reference applies to the **manual-XML editing branch only** --
> when you hand-edit a raw `mxfile`. Diagrams produced by the generator
> (`scripts/create_drawio.py`) use that script's own `THEME` palette instead, which
> intentionally differs from the classic palette below. Do not attempt to reconcile the two.

## Supported diagram types

| Type | Description | Typical use |
|------|-------------|-------------|
| **Flowchart** | Process flows with decisions | Workflows, algorithms |
| **Sequence diagram** | Interactions over time | API calls, message flows |
| **Component diagram** | System building blocks and connections | Architecture overviews |
| **Context map** | Bounded contexts and relationships | DDD context boundaries |
| **Whitebox view** | Internal structure with zones | System decomposition |
| **C4 diagram** | Context, Container, Component, Code | Software architecture |
| **State diagram** | States and transitions | Circuit breaker, lifecycles |
| **Deployment diagram** | Infrastructure and distribution | Cloud, Kubernetes |

## Standard color palette

### Shape colors

| Color | Fill | Stroke | Use |
|-------|------|--------|-----|
| Green | `#d5e8d4` | `#82b366` | Success, start, OK state, own context |
| Blue | `#dae8fc` | `#6c8ebf` | Standard components, services, foreign context |
| Yellow | `#fff2cc` | `#d6b656` | Decisions, warning |
| Red | `#f8cecc` | `#b85450` | Error, stop, critical |
| Purple | `#e1d5e7` | `#9673a6` | External systems |
| Orange | `#ffe6cc` | `#d79b00` | Asynchronous processes |
| Gray | `#f5f5f5` | `#666666` | Container, grouping, legacy |

### Connections (edges)

| Type | Style |
|------|-------|
| Standard arrow | `edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=classic;endFill=1` |
| Dashed | `edgeStyle=orthogonalEdgeStyle;dashed=1;html=1` |
| Bidirectional | `edgeStyle=orthogonalEdgeStyle;html=1;startArrow=classic;endArrow=classic` |

## XML base structure

Every `.drawio` file follows this layout:

```xml
<mxfile host="draw.io" modified="2026-02-25T12:00:00.000Z">
  <diagram id="diagram-id" name="Diagram name">
    <mxGraphModel dx="800" dy="600" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="827" pageHeight="1169">
      <root>
        <mxCell id="0"/>
        <mxCell id="1" parent="0"/>
        <!-- Shapes and edges here -->
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
```

## Shape reference

### Rectangle (standard component)
```xml
<mxCell id="2" value="Service A" style="rounded=1;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;fontSize=12" vertex="1" parent="1">
  <mxGeometry x="100" y="100" width="120" height="60" as="geometry"/>
</mxCell>
```

### Decision (rhombus)
```xml
<mxCell id="3" value="Condition?" style="rhombus;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;fontSize=12" vertex="1" parent="1">
  <mxGeometry x="100" y="200" width="80" height="80" as="geometry"/>
</mxCell>
```

### Database (cylinder)
```xml
<mxCell id="4" value="MongoDB" style="shape=cylinder3;whiteSpace=wrap;html=1;boundedLbl=1;backgroundOutline=1;size=15;fillColor=#dae8fc;strokeColor=#6c8ebf" vertex="1" parent="1">
  <mxGeometry x="100" y="300" width="60" height="80" as="geometry"/>
</mxCell>
```

### External system (cloud)
```xml
<mxCell id="5" value="Kafka" style="ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6" vertex="1" parent="1">
  <mxGeometry x="100" y="400" width="120" height="80" as="geometry"/>
</mxCell>
```

### Ellipse (bounded context)
```xml
<mxCell id="6" value="My BC" style="ellipse;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;fontSize=12" vertex="1" parent="1">
  <mxGeometry x="100" y="500" width="140" height="80" as="geometry"/>
</mxCell>
```

### Arrow (connection)
```xml
<mxCell id="7" value="API Call" style="edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;endArrow=classic;endFill=1" edge="1" parent="1" source="2" target="4">
  <mxGeometry relative="1" as="geometry"/>
</mxCell>
```

### Container (grouping)
```xml
<mxCell id="8" value="Zone" style="rounded=0;whiteSpace=wrap;html=1;fontSize=14;verticalAlign=top;fontStyle=1;fillColor=#f5f5f5;strokeColor=#666666;dashed=1" vertex="1" parent="1">
  <mxGeometry x="50" y="50" width="300" height="400" as="geometry"/>
</mxCell>
```

## Layout best practices

- **Flow direction**: left → right or top → bottom.
- **Spacing**: at least 20px between shapes.
- **Alignment**: snap shapes to the grid (`gridSize=10`).
- **Grouping**: frame related elements with a container.
- **Labels**: short shape labels (max. 3–4 words); label arrows only when useful (e.g. "HTTP", "async", "U", "D").
- **Font size**: 11–12px for shapes, 10px for arrow labels.
- **Complexity**: keep it simple — max. 15–20 shapes per diagram; one aspect per diagram.
- **IDs**: use descriptive IDs where useful (e.g. `legend-container`, `zone-external`); numeric IDs are fine for simple diagrams; IDs must be unique within a diagram.
