// Sätteri hast plugin (F1-04, F0-11): each dose in an edition body gets a
// dotted underline, the hover text and a visible "confira no artigo" mark
// beside it. The model writes no markup; this build step adds it from the
// pattern list that F2-13's dose screen reuses. escape-html runs first, in the
// mdast phase, so escaped text is never turned back into markup; a `raw` node
// that still reaches this phase is turned into text too. Local types only.
import dosePatterns from "../config/dose-patterns.json";
import { doseAviso } from "../config/site";

interface TextNode {
  type: "text" | "raw";
  value: string;
}

interface HastContext {
  replaceNode(node: TextNode, newNode: unknown): void;
}

const DOSE = new RegExp(dosePatterns.patterns.map((p) => `(?:${p})`).join("|"), `g${dosePatterns.flags}`);

function span(className: string, value: string, title?: string) {
  const properties: Record<string, unknown> = { className: [className] };
  if (title) properties["title"] = title;
  return { type: "element", tagName: "span", properties, children: [{ type: "text", value }] };
}

// The text split around each dose, or undefined when it has none.
export function splitDoses(value: string): unknown[] | undefined {
  const out: unknown[] = [];
  let last = 0;
  for (const m of value.matchAll(DOSE)) {
    const start = m.index;
    if (start > last) out.push({ type: "text", value: value.slice(last, start) });
    out.push(span("dose", m[0], doseAviso), { type: "text", value: " " }, span("dose-aviso", doseAviso));
    last = start + m[0].length;
  }
  if (!out.length) return undefined;
  if (last < value.length) out.push({ type: "text", value: value.slice(last) });
  return out;
}

export const markDoses = {
  name: "pedsletter-mark-doses",
  text(node: TextNode, ctx: HastContext): void {
    const parts = splitDoses(node.value);
    if (parts) ctx.replaceNode(node, parts);
  },
  raw(node: TextNode, ctx: HastContext): void {
    ctx.replaceNode(node, splitDoses(node.value) ?? { type: "text", value: node.value });
  },
};
