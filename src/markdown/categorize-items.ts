// Sätteri hast plugin (F3-10): each level-2 section of an edition body becomes
// an item, `<details class="item" id="Item-n">` with the heading in its
// `<summary>`, so a phone reader opens and closes items with no JavaScript.
// When the heading text equals an item's `titulo` in the frontmatter, the
// section gets that item's category badge (glyph and label) and class. A
// heading that matches no item, or an item whose `categoria` is not one of the
// four, gets no badge: the raw value never reaches a class or a label.
// The list of sections goes back to the page as `itensCorpo` in the
// frontmatter Astro returns (`remarkPluginFrontmatter`), for the index.
// Runs before markDoses, so heading text is compared before the dose mark is
// added. Local types only: the project imports nothing from satteri itself.
import { CATEGORIAS, categoriaValida, itemId, normalizarTitulo, type ItemCorpo } from "../lib/categorias.ts";

interface HastNode {
  type: string;
  tagName?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
}

interface HastContext {
  readonly data: Record<string, unknown>;
  textContent(node: HastNode): string;
  setField(node: HastNode, key: "children", value: readonly HastNode[]): void;
}

interface Astro {
  frontmatter?: Record<string, unknown>;
}

const el = (tagName: string, properties: Record<string, unknown>, children: HastNode[] = []): HastNode => ({
  type: "element",
  tagName,
  properties,
  children,
});

function badge(categoria: keyof typeof CATEGORIAS): HastNode {
  const m = CATEGORIAS[categoria];
  return el("span", { className: ["cat", `cat-${categoria}`] }, [
    el("svg", { viewBox: "0 0 16 16", ariaHidden: "true", focusable: "false" }, [el("path", { d: m.glifo })]),
    el("span", { className: ["cat-rotulo"] }, [{ type: "text", value: m.rotulo } as HastNode]),
  ]);
}

// Frontmatter items as [normalized title, title, category], ignoring anything malformed.
function itensDoFrontmatter(frontmatter: Record<string, unknown> | undefined) {
  const artigos = frontmatter?.["artigos"];
  if (!Array.isArray(artigos)) return [];
  return artigos.flatMap((a: unknown) => {
    const t = (a as { titulo?: unknown } | null)?.titulo;
    if (typeof t !== "string") return [];
    return [{ chave: normalizarTitulo(t), titulo: t, categoria: categoriaValida((a as { categoria?: unknown }).categoria) }];
  });
}

export const categorizeItems = {
  name: "pedsletter-categorize-items",
  after(root: HastNode, ctx: HastContext): void {
    const astro = (ctx.data["astro"] ?? {}) as Astro;
    const livres = itensDoFrontmatter(astro.frontmatter);
    const itens: ItemCorpo[] = [];
    const out: HastNode[] = [];
    let atual: HastNode | undefined;
    for (const node of root.children ?? []) {
      if (node.type === "element" && node.tagName === "h2") {
        const texto = ctx.textContent(node);
        const i = livres.findIndex((l) => l.chave === normalizarTitulo(texto));
        const achado = i === -1 ? undefined : livres.splice(i, 1)[0];
        const categoria = achado?.categoria ?? null;
        const id = itemId(itens.length + 1);
        itens.push({ id, titulo: achado?.titulo ?? texto, categoria });
        const summary = el("summary", {}, categoria ? [badge(categoria), node] : [node]);
        atual = el("details", { className: categoria ? ["item", `cat-${categoria}`] : ["item"], id }, [summary]);
        out.push(atual);
      } else if (atual) {
        atual.children?.push(node);
      } else {
        out.push(node);
      }
    }
    if (itens.length) ctx.setField(root, "children", out);
    ctx.data["astro"] = { ...astro, frontmatter: { ...astro.frontmatter, itensCorpo: itens } };
  },
};
