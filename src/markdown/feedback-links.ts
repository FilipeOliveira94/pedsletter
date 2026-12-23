// Sätteri hast plugin (PDL-158): each item of an edition body ends with a link
// to the feedback form, with the edition's address and "Item n: title" filled
// in. Runs after categorizeItems, whose sections and `itensCorpo` it reads. The
// title is AI-written: it only ever becomes an encoded query value, with each
// dose marked by `marcar`. The config comes in as an argument, so
// tests/feedback.test.mjs runs it under plain Node. Local types only.
import type { ItemCorpo } from "../lib/categorias.ts";
import { enderecoEdicao, linkFeedback, TEXTO_FEEDBACK_ITEM, type OpcoesFeedback } from "../lib/feedback.ts";

interface HastNode {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
}

interface HastContext {
  readonly data: Record<string, unknown>;
  readonly fileURL: URL | undefined;
  setField(node: HastNode, key: "children", value: readonly HastNode[]): void;
}

export interface OpcoesLinks {
  feedback: OpcoesFeedback;
  siteUrl: string;
  marcar: (texto: string) => string;
}

export function feedbackLinks(o: OpcoesLinks) {
  return {
    name: "pedsletter-feedback-links",
    after(root: HastNode, ctx: HastContext): void {
      const astro = ctx.data["astro"] as { frontmatter?: { itensCorpo?: ItemCorpo[] } } | undefined;
      const itens = astro?.frontmatter?.itensCorpo ?? [];
      if (itens.length === 0) return;
      // The page's id is its file name (src/content.config.ts, glob loader).
      const id = ctx.fileURL?.pathname.split("/").pop()?.replace(/\.md$/, "");
      if (!id) throw new Error("feedback-links: no file name to build the edition's address");
      const pagina = enderecoEdicao(o.siteUrl, id);
      for (const node of root.children ?? []) {
        const n = itens.findIndex((i) => node.tagName === "section" && node.properties?.["id"] === i.id);
        const item = itens[n];
        if (!item) continue;
        const href = linkFeedback(o.feedback, { pagina, item: `Item ${n + 1}: ${o.marcar(item.titulo)}` });
        const link: HastNode = {
          type: "element",
          tagName: "a",
          properties: { href, ariaLabel: `${TEXTO_FEEDBACK_ITEM} (item ${n + 1})` },
          children: [{ type: "text", value: TEXTO_FEEDBACK_ITEM }],
        };
        const p: HastNode = { type: "element", tagName: "p", properties: { className: ["item-feedback"] }, children: [link] };
        ctx.setField(node, "children", [...(node.children ?? []), p]);
      }
    },
  };
}
