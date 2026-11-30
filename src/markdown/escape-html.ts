// Sätteri mdast plugin (F1-04): an edition body is AI text, so nothing in it
// may become live markup or an unsafe link.
// - Each raw `html` node (block, inline or a comment) becomes a `text` node;
//   at block level it is wrapped in a paragraph.
// - A link or link definition whose URL is not https:// is dropped: the link
//   text stays as plain text, the same rule as the sources list (linkSeguro).
//   Images load from their host, as Filipe decided on 2026-11-28.
// Local types only: the project imports nothing from satteri itself.
import { linkSeguro } from "../lib/format.ts";

interface MdNode {
  type: string;
  value?: string;
  url?: string;
}

interface MdastContext {
  parent(node: MdNode): MdNode | undefined;
  replaceNode(node: MdNode, newNode: unknown): void;
  removeNode(node: MdNode): void;
  textContent(node: MdNode): string;
}

// Parents whose children are blocks (flow content) in mdast.
const BLOCK_PARENTS = new Set(["root", "blockquote", "listItem", "footnoteDefinition"]);

export const escapeHtml = {
  name: "pedsletter-escape-html",
  html(node: MdNode, ctx: MdastContext): void {
    const text = { type: "text", value: node.value ?? "" };
    const block = BLOCK_PARENTS.has(ctx.parent(node)?.type ?? "root");
    ctx.replaceNode(node, block ? { type: "paragraph", children: [text] } : text);
  },
  link(node: MdNode, ctx: MdastContext): void {
    if (!linkSeguro(node.url ?? "")) ctx.replaceNode(node, { type: "text", value: ctx.textContent(node) });
  },
  definition(node: MdNode, ctx: MdastContext): void {
    if (!linkSeguro(node.url ?? "")) ctx.removeNode(node);
  },
};
