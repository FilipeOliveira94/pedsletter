// Sätteri hast plugin (F1-04, F0-11): each dose in an edition body gets a
// dotted underline, the hover text and a visible "confira no artigo" mark
// beside it. The model writes no markup; this build step adds it from the
// pattern list that F2-13's dose screen reuses. escape-html runs first, in the
// mdast phase, so escaped text is never turned back into markup; a `raw` node
// that still reaches this phase is turned into text too. Local types only.
// src/components/ComDoses.astro renders the same markup for titles and
// summaries (PDL-107), from the same split.
import { DOSE, doseAviso } from "../config/site";
import { partirDoses } from "../lib/dose";

interface TextNode {
  type: "text" | "raw";
  value: string;
}

interface HastContext {
  replaceNode(node: TextNode, newNode: unknown): void;
}

function span(className: string, value: string, title?: string) {
  const properties: Record<string, unknown> = { className: [className] };
  if (title) properties["title"] = title;
  return { type: "element", tagName: "span", properties, children: [{ type: "text", value }] };
}

// The text split around each dose, or undefined when it has none.
export function splitDoses(value: string): unknown[] | undefined {
  const partes = partirDoses(value, DOSE);
  if (!partes.some((p) => p.dose)) return undefined;
  return partes.flatMap((p) =>
    p.dose
      ? [span("dose", p.texto, doseAviso), { type: "text", value: " " }, span("dose-aviso", doseAviso)]
      : [{ type: "text", value: p.texto }],
  );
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
