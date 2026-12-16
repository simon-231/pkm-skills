import fs from "node:fs";
import path from "node:path";

const workspaceRoot = process.cwd();
const readmePath = path.join(workspaceRoot, "README.md");
const outputBase = path.join(workspaceRoot, "skills-health-overview");

const README = fs.readFileSync(readmePath, "utf8");

function extractSection(markdown, heading) {
  const lines = markdown.split(/\r?\n/);
  const header = `## ${heading}`;
  const start = lines.findIndex((line) => line.trim() === header);
  if (start === -1) {
    throw new Error(`Section not found: ${heading}`);
  }
  const collected = [];
  for (let index = start + 1; index < lines.length; index += 1) {
    if (lines[index].trim().startsWith("## ")) {
      break;
    }
    collected.push(lines[index]);
  }
  return collected.join("\n");
}

function parseAvailableSkills(markdown) {
  const section = extractSection(markdown, "Verfügbare Skills");
  const skills = [];
  for (const rawLine of section.split(/\r?\n/)) {
    const line = rawLine.trim();
    const m = line.match(/^-\s+`([^`]+)`\s*$/);
    if (m) skills.push(m[1]);
  }
  return skills;
}

function parseHealthStatuses(markdown) {
  const section = extractSection(markdown, "Skill Health Status (Smoke Tests)");
  const statuses = new Map();
  for (const rawLine of section.split(/\r?\n/)) {
    const line = rawLine.trim();
    const m = line.match(/^-\s+`([^`]+)`:\s+.*?\b(Usable|Unusable|Not tested)\b/i);
    if (m) {
      statuses.set(m[1], m[2].toLowerCase());
    }
  }
  return statuses;
}

const allSkills = parseAvailableSkills(README);
const statusMap = parseHealthStatuses(README);

const groups = {
  usable: [],
  unusable: [],
  notTestedOrNotListed: [],
};

for (const skill of allSkills) {
  const s = statusMap.get(skill);
  if (s === "usable") {
    groups.usable.push(skill);
  } else if (s === "unusable") {
    groups.unusable.push(skill);
  } else {
    groups.notTestedOrNotListed.push(skill);
  }
}

const nowIso = new Date().toISOString();
const updatedTs = Date.now();

function estimateTextSize(text, fontSize = 18, lineHeight = 1.25) {
  const lines = text.split("\n");
  const maxLen = Math.max(...lines.map((l) => l.length), 0);
  return {
    width: Math.max(120, Math.ceil(maxLen * fontSize * 0.58)),
    height: Math.max(fontSize * lineHeight, Math.ceil(lines.length * fontSize * lineHeight)),
  };
}

let idCounter = 1;
function makeId(prefix) {
  idCounter += 1;
  return `${prefix}-${idCounter.toString(36)}`;
}

function randInt() {
  return Math.floor(Math.random() * 1_000_000_000);
}

const canvas = {
  width: 1680,
  padding: 28,
  gap: 26,
  top: 100,
  headerHeight: 68,
  sectionHeaderFont: 26,
  itemFont: 20,
  itemLineHeight: 1.25,
  sectionPadding: 16,
};

const colWidth = Math.floor((canvas.width - canvas.padding * 2 - canvas.gap * 2) / 3);

const columns = [
  {
    key: "usable",
    title: `Usable (${groups.usable.length})`,
    items: groups.usable,
    bg: "#e8f5e9",
    border: "#2e7d32",
  },
  {
    key: "unusable",
    title: `Unusable (${groups.unusable.length})`,
    items: groups.unusable,
    bg: "#ffebee",
    border: "#c62828",
  },
  {
    key: "not-tested",
    title: `Not tested or not listed (${groups.notTestedOrNotListed.length})`,
    items: groups.notTestedOrNotListed,
    bg: "#fff8e1",
    border: "#ef6c00",
  },
];

for (const col of columns) {
  col.lines = [`${col.title}`, "", ...col.items.map((s) => `• ${s}`)];
  const text = col.lines.join("\n");
  const textSize = estimateTextSize(text, canvas.itemFont, canvas.itemLineHeight);
  col.text = text;
  col.textSize = textSize;
  col.height = Math.max(
    260,
    textSize.height + canvas.sectionPadding * 2 + 20
  );
}

const contentHeight = Math.max(...columns.map((c) => c.height));
const totalHeight = canvas.top + contentHeight + 70;

const elements = [];

function addRectangle({ x, y, width, height, strokeColor, backgroundColor, roundnessType = 3 }) {
  const id = makeId("rect");
  const element = {
    id,
    type: "rectangle",
    x,
    y,
    width,
    height,
    angle: 0,
    strokeColor,
    backgroundColor,
    fillStyle: "solid",
    strokeWidth: 2,
    strokeStyle: "solid",
    roughness: 0,
    opacity: 100,
    groupIds: [],
    frameId: null,
    roundness: { type: roundnessType },
    seed: randInt(),
    version: 1,
    versionNonce: randInt(),
    isDeleted: false,
    boundElements: [],
    updated: updatedTs,
    link: null,
    locked: false,
  };
  elements.push(element);
  return element;
}

function addText({ text, x, y, fontSize = 20, textAlign = "left", verticalAlign = "top", containerId = null, strokeColor = "#1f1f1f", width = 200, height = 80 }) {
  const id = makeId("text");
  const element = {
    id,
    type: "text",
    x,
    y,
    width,
    height,
    angle: 0,
    strokeColor,
    backgroundColor: "transparent",
    fillStyle: "hachure",
    strokeWidth: 1,
    strokeStyle: "solid",
    roughness: 0,
    opacity: 100,
    groupIds: [],
    frameId: null,
    roundness: null,
    seed: randInt(),
    version: 1,
    versionNonce: randInt(),
    isDeleted: false,
    boundElements: null,
    updated: updatedTs,
    link: null,
    locked: false,
    fontSize,
    fontFamily: 1,
    text,
    rawText: text,
    textAlign,
    verticalAlign,
    containerId,
    originalText: text,
    lineHeight: 1.25,
    autoResize: false,
  };
  elements.push(element);
  return element;
}

const titleRect = addRectangle({
  x: canvas.padding,
  y: 20,
  width: canvas.width - canvas.padding * 2,
  height: 62,
  strokeColor: "#1e3a8a",
  backgroundColor: "#e0ecff",
});

const titleTextContent = `Copilot Skills Health Overview • ${nowIso.slice(0, 10)}\nSource: README sections Verfügbare Skills + Skill Health Status (Smoke Tests)`;
const titleTextSize = estimateTextSize(titleTextContent, 20, 1.25);
const titleText = addText({
  text: titleTextContent,
  x: titleRect.x + 16,
  y: titleRect.y + 10,
  fontSize: 20,
  textAlign: "left",
  verticalAlign: "top",
  containerId: titleRect.id,
  strokeColor: "#0f172a",
  width: Math.min(titleRect.width - 32, titleTextSize.width + 10),
  height: Math.min(titleRect.height - 20, titleTextSize.height),
});
titleRect.boundElements.push({ id: titleText.id, type: "text" });

columns.forEach((col, idx) => {
  const x = canvas.padding + idx * (colWidth + canvas.gap);
  const y = canvas.top;
  const rect = addRectangle({
    x,
    y,
    width: colWidth,
    height: col.height,
    strokeColor: col.border,
    backgroundColor: col.bg,
  });

  const textPadding = 16;
  const txt = addText({
    text: col.text,
    x: x + textPadding,
    y: y + textPadding,
    fontSize: canvas.itemFont,
    textAlign: "left",
    verticalAlign: "top",
    containerId: rect.id,
    strokeColor: "#1f2937",
    width: colWidth - textPadding * 2,
    height: col.height - textPadding * 2,
  });
  rect.boundElements.push({ id: txt.id, type: "text" });
});

const excalidrawDoc = {
  type: "excalidraw",
  version: 2,
  source: "https://excalidraw.com",
  elements,
  appState: {
    gridSize: null,
    viewBackgroundColor: "#ffffff",
    currentItemStrokeColor: "#1f2937",
    currentItemBackgroundColor: "transparent",
    currentItemFillStyle: "solid",
    currentItemStrokeWidth: 2,
    currentItemStrokeStyle: "solid",
    currentItemRoughness: 0,
    currentItemOpacity: 100,
    currentItemFontFamily: 1,
    currentItemFontSize: 20,
    currentItemTextAlign: "left",
    currentItemRoundness: "round",
    currentItemStartArrowhead: null,
    currentItemEndArrowhead: "arrow",
    zoom: {
      value: 0.82,
    },
    scrollX: 0,
    scrollY: 0,
  },
  files: {},
};

fs.writeFileSync(`${outputBase}.excalidraw.json`, `${JSON.stringify(excalidrawDoc, null, 2)}\n`, "utf8");

function esc(s) {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderMultilineText(text, x, y, fontSize, fill, lineHeight = 1.25, fontWeight = 400) {
  const lines = text.split("\n");
  const tspans = lines
    .map((line, index) => {
      const dy = index === 0 ? 0 : fontSize * lineHeight;
      return `<tspan x="${x}" dy="${dy}">${esc(line)}</tspan>`;
    })
    .join("");
  return `<text x="${x}" y="${y}" fill="${fill}" font-family="Segoe UI, Arial, sans-serif" font-size="${fontSize}" font-weight="${fontWeight}">${tspans}</text>`;
}

const svgParts = [];
svgParts.push(`<?xml version="1.0" encoding="UTF-8"?>`);
svgParts.push(`<svg xmlns="http://www.w3.org/2000/svg" width="${canvas.width}" height="${totalHeight}" viewBox="0 0 ${canvas.width} ${totalHeight}">`);
svgParts.push(`<rect x="0" y="0" width="${canvas.width}" height="${totalHeight}" fill="#ffffff"/>`);

svgParts.push(`<rect x="${titleRect.x}" y="${titleRect.y}" width="${titleRect.width}" height="${titleRect.height}" rx="10" ry="10" fill="#e0ecff" stroke="#1e3a8a" stroke-width="2"/>`);
svgParts.push(renderMultilineText(titleTextContent, titleRect.x + 16, titleRect.y + 28, 20, "#0f172a", 1.2, 600));

columns.forEach((col, idx) => {
  const x = canvas.padding + idx * (colWidth + canvas.gap);
  const y = canvas.top;
  svgParts.push(`<rect x="${x}" y="${y}" width="${colWidth}" height="${col.height}" rx="12" ry="12" fill="${col.bg}" stroke="${col.border}" stroke-width="2"/>`);
  svgParts.push(renderMultilineText(col.text, x + 16, y + 34, canvas.itemFont, "#1f2937", canvas.itemLineHeight, 500));
});

svgParts.push(`</svg>`);

fs.writeFileSync(`${outputBase}.svg`, `${svgParts.join("\n")}\n`, "utf8");

console.log(JSON.stringify({
  counts: {
    usable: groups.usable.length,
    unusable: groups.unusable.length,
    notTestedOrNotListed: groups.notTestedOrNotListed.length,
    total: allSkills.length,
  },
  output: [
    "skills-health-overview.excalidraw.json",
    "skills-health-overview.svg",
  ],
}, null, 2));
