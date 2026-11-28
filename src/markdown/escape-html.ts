// Sätteri mdast plugin (F1-04): raw HTML in an edition body is AI text, so it
// is shown as text, never rendered. Each `html` node (block, inline or a
// comment) becomes a `text` node; at block level it is wrapped in a paragraph.
// Local types only: the project imports nothing from satteri itself.

interface HtmlNode {
  type: "html";
  value: string;
}

interface Parent {
  type: string;
}

interface MdastContext {
  parent(node: HtmlNode): Parent | undefined;
  replaceNode(node: HtmlNode, newNode: unknown): void;
}

// Parents whose children are blocks (flow content) in mdast.
const BLOCK_PARENTS = new Set(["root", "blockquote", "listItem", "footnoteDefinition"]);

export const escapeHtml = {
  name: "pedsletter-escape-html",
  html(node: HtmlNode, ctx: MdastContext): void {
    const text = { type: "text", value: node.value };
    const block = BLOCK_PARENTS.has(ctx.parent(node)?.type ?? "root");
    ctx.replaceNode(node, block ? { type: "paragraph", children: [text] } : text);
  },
};
