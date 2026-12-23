// Sätteri hast plugin (PDL-162): each item of an edition body gets a row of
// small share icons after its text and before its source block: the phone's
// share sheet (the only way from a page to Instagram), WhatsApp and "Copiar
// link". They share that item: its title and the edition's address with its
// anchor. public/compartilhar.js unhides the two buttons the browser supports;
// without JavaScript the WhatsApp link and the written address remain. Runs
// after categorizeItems, whose sections and `itensCorpo` it reads, and before
// feedbackLinks. The title is AI-written: it only ever becomes an attribute or
// an encoded query value, with each dose marked by `marcar`. Local types only.
import type { ItemCorpo } from "../lib/categorias.ts";
import { linkWhatsApp } from "../lib/compartilhar.ts";
import { enderecoEdicao } from "../lib/feedback.ts";
import { el, text, type HastNode } from "./categorize-items.ts";

interface HastContext {
  readonly data: Record<string, unknown>;
  readonly fileURL: URL | undefined;
  setField(node: HastNode, key: "children", value: readonly HastNode[]): void;
}

export interface OpcoesCompartilhar {
  siteUrl: string;
  marcar: (texto: string) => string;
}

// Share and copy are line drawings on a 24 px grid. WhatsApp's glyph is its
// logo in one colour, from Simple Icons (CC0).
const GLIFOS = {
  compartilhar: "M8.6 10.6l6.8-3.9M8.6 13.4l6.8 3.9M9 12a3 3 0 1 1-6 0a3 3 0 0 1 6 0zM21 5a3 3 0 1 1-6 0a3 3 0 0 1 6 0zM21 19a3 3 0 1 1-6 0a3 3 0 0 1 6 0z",
  whatsapp:
    "M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z",
  copiar: "M10 8h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2zM16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3",
} as const;

const glifo = (nome: keyof typeof GLIFOS): HastNode =>
  el("svg", { viewBox: "0 0 24 24", className: [`glifo-${nome}`], ariaHidden: "true", focusable: "false" }, [
    el("path", { d: GLIFOS[nome] }),
  ]);

const botao = (acao: "compartilhar" | "copiar", rotulo: string): HastNode =>
  el("button", { type: "button", "data-acao": acao, ariaLabel: rotulo, title: rotulo, hidden: true }, [glifo(acao)]);

function linha(n: number, titulo: string, endereco: string): HastNode {
  const noWhatsApp = "Compartilhar no WhatsApp";
  return el(
    "div",
    {
      className: ["compartilhar"],
      role: "group",
      ariaLabel: `Compartilhar o item ${n}`,
      "data-titulo": titulo,
      "data-endereco": endereco,
    },
    [
      botao("compartilhar", "Compartilhar"),
      el("a", { href: linkWhatsApp(titulo, endereco), ariaLabel: noWhatsApp, title: noWhatsApp }, [glifo("whatsapp")]),
      botao("copiar", "Copiar link"),
      el("span", { role: "status" }),
      el("noscript", {}, [el("span", { className: ["compartilhar-endereco"] }, [text(endereco)])]),
    ],
  );
}

const temClasse = (node: HastNode, classe: string): boolean => {
  const c = node.properties?.["className"];
  return Array.isArray(c) && c.includes(classe);
};

export function shareButtons(o: OpcoesCompartilhar) {
  return {
    name: "pedsletter-share-buttons",
    after(root: HastNode, ctx: HastContext): void {
      const astro = ctx.data["astro"] as { frontmatter?: { itensCorpo?: ItemCorpo[] } } | undefined;
      const itens = astro?.frontmatter?.itensCorpo ?? [];
      if (itens.length === 0) return;
      // The page's id is its file name (src/content.config.ts, glob loader).
      const id = ctx.fileURL?.pathname.split("/").pop()?.replace(/\.md$/, "");
      if (!id) throw new Error("share-buttons: no file name to build the item's address");
      for (const node of root.children ?? []) {
        const n = itens.findIndex((i) => node.tagName === "section" && node.properties?.["id"] === i.id);
        const item = itens[n];
        if (!item) continue;
        const nova = linha(n + 1, o.marcar(item.titulo), `${enderecoEdicao(o.siteUrl, id)}#${item.id}`);
        const filhos = node.children ?? [];
        const fonte = filhos.findIndex((f) => temClasse(f, "item-fonte"));
        const fim = fonte === -1 ? filhos.length : fonte;
        ctx.setField(node, "children", [...filhos.slice(0, fim), nova, ...filhos.slice(fim)]);
      }
    },
  };
}
