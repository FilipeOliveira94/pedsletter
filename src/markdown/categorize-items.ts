// Sätteri hast plugin (F3-10): each level-2 section of an edition body becomes
// an item, `<section class="item" id="Item-n">`, that the edition page shows
// one at a time through `:target` (no JavaScript). Each item starts with a
// "Voltar para a lista" link to the list (`#Lista`) and a header holding the
// heading. When the heading text equals an item's `titulo` in the frontmatter,
// the header gets that item's category badge (glyph and label) and the
// section its class. A heading that matches no item, or an item whose
// `categoria` is not one of the four, gets no badge: the raw value never
// reaches a class or a label.
// Inside an item, a paragraph whose every line opens with a bold label (the
// generator's "Por que importa:", "O que foi feito:", "Resultado:",
// "Limitações:") becomes a list, one field per bullet.
// The list of items goes back to the page as `itensCorpo` in the frontmatter
// Astro returns (`remarkPluginFrontmatter`), for the contents list and to tie
// each source to its item. Runs before markDoses, so heading text is compared
// before the dose mark is added. Local types only: the project imports
// nothing from satteri itself.
import { CATEGORIAS, categoriaValida, itemId, normalizarTitulo, type ItemCorpo } from "../lib/categorias.ts";

interface HastNode {
  type: string;
  tagName?: string;
  value?: string;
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

// The id of the edition page's contents list; a capital letter keeps it apart from heading slugs.
export const LISTA_ID = "Lista";

const el = (tagName: string, properties: Record<string, unknown>, children: HastNode[] = []): HastNode => ({
  type: "element",
  tagName,
  properties,
  children,
});
const text = (value: string): HastNode => ({ type: "text", value });

function badge(categoria: keyof typeof CATEGORIAS): HastNode {
  const m = CATEGORIAS[categoria];
  return el("span", { className: ["cat", `cat-${categoria}`] }, [
    el("svg", { viewBox: "0 0 16 16", ariaHidden: "true", focusable: "false" }, [el("path", { d: m.glifo })]),
    el("span", { className: ["cat-rotulo"] }, [text(m.rotulo)]),
  ]);
}

// Frontmatter items as [index, normalized title, title, category], ignoring anything malformed.
function itensDoFrontmatter(frontmatter: Record<string, unknown> | undefined) {
  const artigos = frontmatter?.["artigos"];
  if (!Array.isArray(artigos)) return [];
  return artigos.flatMap((a: unknown, indice: number) => {
    const t = (a as { titulo?: unknown } | null)?.titulo;
    if (typeof t !== "string") return [];
    const categoria = categoriaValida((a as { categoria?: unknown }).categoria);
    return [{ indice, chave: normalizarTitulo(t), titulo: t, categoria }];
  });
}

const isStrong = (n: HastNode | undefined) => n?.type === "element" && n.tagName === "strong";

// A paragraph of labelled lines as <ul class="campos">, or undefined when any
// line (there must be two or more) does not open with a bold label.
function campos(p: HastNode): HastNode | undefined {
  if (p.type !== "element" || p.tagName !== "p") return undefined;
  const linhas: HastNode[][] = [[]];
  for (const child of p.children ?? []) {
    if (child.type === "text" && child.value?.includes("\n")) {
      const partes = child.value.split("\n");
      partes.forEach((parte, i) => {
        if (i > 0) linhas.push([]);
        if (parte) linhas[linhas.length - 1]?.push(text(parte));
      });
    } else {
      linhas[linhas.length - 1]?.push(child);
    }
  }
  const cheias = linhas
    .map((l) => {
      const primeira = l.findIndex((n) => !(n.type === "text" && !n.value?.trim()));
      return primeira === -1 ? [] : l.slice(primeira);
    })
    .filter((l) => l.length > 0);
  if (cheias.length < 2 || !cheias.every((l) => isStrong(l[0]))) return undefined;
  return el("ul", { className: ["campos"] }, cheias.map((l) => el("li", {}, l)));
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
        itens.push({ id, titulo: achado?.titulo ?? texto, categoria, artigo: achado?.indice ?? null });
        const voltar = el("a", { className: ["voltar-lista"], href: `#${LISTA_ID}` }, [text("Voltar para a lista")]);
        const cabecalho = el("header", { className: ["item-cab"] }, categoria ? [badge(categoria), node] : [node]);
        atual = el("section", { className: categoria ? ["item", `cat-${categoria}`] : ["item"], id }, [voltar, cabecalho]);
        out.push(atual);
      } else if (atual) {
        atual.children?.push(campos(node) ?? node);
      } else {
        out.push(node);
      }
    }
    if (itens.length) ctx.setField(root, "children", out);
    ctx.data["astro"] = { ...astro, frontmatter: { ...astro.frontmatter, itensCorpo: itens } };
  },
};
