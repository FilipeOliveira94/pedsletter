// Sätteri hast plugin (F3-10): each level-2 section of an edition body becomes
// an item, `<section class="item" id="Item-n">`, that the edition page shows
// one at a time through `:target` (no JavaScript). Each item starts with a
// "Voltar para a lista" link to the list (`#Lista`) and a header holding the
// heading. When the heading text equals an item's `titulo` in the frontmatter,
// the header gets that item's category badge (glyph and label) and the
// section its class. A heading that matches no item, or an item whose
// `categoria` is not one of the four, gets no badge: the raw value never
// reaches a class or a label. "Brasil" comes after the badge of an item whose
// study was done there (`brasil: true`, PDL-154). The item's subjects (PDL-180) come next,
// by the name the list gives them, each linking its page (PDL-181); a value
// outside the list is left out.
// Inside an item, a paragraph whose every line opens with a bold label (the
// generator's "Por que importa:", "O que foi feito:", "Resultado:",
// "Limitações:") becomes a list, one field per bullet.
// A matched item ends with its source block (PDL-156), built from the
// frontmatter: the source's name as the link, then type, access and date. It
// replaces the generator's "Fonte: <url>" line when that line's address is the
// item's own; a line with another address stays, so a mismatch is visible.
// The list of items goes back to the page as `itensCorpo` in the frontmatter
// Astro returns (`remarkPluginFrontmatter`), for the contents list and to tie
// each source to its item. Runs before markDoses, so heading text is compared
// before the dose mark is added. Local types only: the project imports
// nothing from satteri itself.
import { enderecoAssunto } from "../lib/assuntos.ts";
import { CATEGORIAS, categoriaValida,itemId, normalizarTitulo, type ItemCorpo } from "../lib/categorias.ts";
import { formatarData, linkSeguro } from "../lib/format.ts";

export interface HastNode {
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

export const el = (tagName: string, properties: Record<string, unknown>, children: HastNode[] = []): HastNode => ({
  type: "element",
  tagName,
  properties,
  children,
});
export const text = (value: string): HastNode => ({ type: "text", value });

function badge(categoria: keyof typeof CATEGORIAS): HastNode {
  const m = CATEGORIAS[categoria];
  return el("span", { className: ["cat", `cat-${categoria}`] }, [
    el("svg", { viewBox: "0 0 16 16", ariaHidden: "true", focusable: "false" }, [el("path", { d: m.glifo })]),
    el("span", { className: ["cat-rotulo"] }, [text(m.rotulo)]),
  ]);
}

interface Assunto {
  id: string;
  nome: string;
}

// The item's subjects found in the list the site config gives. Only a value that
// is a key of that list reaches a link.
function assuntosDoItem(valor: unknown, lista: ReadonlyMap<unknown, string>): Assunto[] {
  if (!Array.isArray(valor)) return [];
  return [...new Set<unknown>(valor)].flatMap((v) => {
    const nome = lista.get(v);
    return typeof v === "string" && nome ? [{ id: v, nome }] : [];
  });
}

const listaDeAssuntos = (assuntos: readonly Assunto[]): HastNode =>
  el(
    "ul",
    { className: ["assuntos"], ariaLabel: "Assuntos" },
    assuntos.map((a) => el("li", {}, [el("a", { href: enderecoAssunto(a.id) }, [text(a.nome)])])),
  );

// The mark of a study done in Brazil: text, not a link.
const origem = (): HastNode => el("span", { className: ["origem"] }, [text("Brasil")]);

interface Fonte {
  nome: string;
  url: string | undefined;
  meta: string;
}

// The source fields of a frontmatter item, or undefined when it has no source
// name. They are AI-written: they only ever become text, and an https link.
function fonteDoItem(a: Record<string, unknown>): Fonte | undefined {
  const txt = (v: unknown) => (typeof v === "string" ? v.trim() : "");
  const nome = txt(a["fonte"]);
  if (!nome) return undefined;
  // YAML gives a Date; a quoted day stays a string, which the schema also takes.
  const p = a["publicadoEm"];
  const d = typeof p === "string" ? new Date(p) : p;
  const data = d instanceof Date && !Number.isNaN(d.getTime()) ? `publicado em ${formatarData(d)}` : "";
  return {
    nome,
    url: linkSeguro(txt(a["url"])),
    meta: [txt(a["tipo"]), txt(a["acesso"]), data].filter(Boolean).join(" · "),
  };
}

// An arrow leaving a box: the link opens another site.
const SETA = "M6 3H3v10h10v-3M9 2.5h4.5V7M13 3 7.5 8.5";

function blocoFonte(f: Fonte): HastNode {
  const nome = el("span", { className: ["item-fonte-nome"] }, [text(f.nome)]);
  const seta = el("svg", { viewBox: "0 0 16 16", ariaHidden: "true", focusable: "false" }, [el("path", { d: SETA })]);
  return el("div", { className: ["item-fonte"] }, [
    el("span", { className: ["item-fonte-rotulo"] }, [text("Fonte")]),
    f.url ? el("a", { href: f.url }, [nome, seta]) : nome,
    ...(f.meta ? [el("span", { className: ["meta"] }, [text(f.meta)])] : []),
  ]);
}

// Whether a rendered href is this address: Markdown percent-encodes accents and
// some punctuation, and the frontmatter keeps them as written.
function mesmoEndereco(href: unknown, url: string): boolean {
  if (href === url) return true;
  if (typeof href !== "string") return false;
  try {
    return decodeURI(href) === decodeURI(url);
  } catch {
    return false;
  }
}

// Whether a node is exactly the generator's "Fonte: <url>" line for this address.
function linhaDaFonte(node: HastNode, url: string): boolean {
  if (node.type !== "element" || node.tagName !== "p") return false;
  const [rotulo, link, ...resto] = node.children ?? [];
  return (
    resto.length === 0 &&
    rotulo?.type === "text" &&
    rotulo.value?.trim() === "Fonte:" &&
    link?.tagName === "a" &&
    mesmoEndereco(link.properties?.["href"], url)
  );
}

// Frontmatter items as index, normalized title, title, category, Brasil mark, subjects and source, ignoring anything malformed.
function itensDoFrontmatter(frontmatter: Record<string, unknown> | undefined, lista: ReadonlyMap<unknown, string>) {
  const artigos = frontmatter?.["artigos"];
  if (!Array.isArray(artigos)) return [];
  return artigos.flatMap((a: unknown, indice: number) => {
    const t = (a as { titulo?: unknown } | null)?.titulo;
    if (typeof t !== "string") return [];
    const categoria = categoriaValida((a as { categoria?: unknown }).categoria);
    const assuntos = assuntosDoItem((a as { assuntos?: unknown }).assuntos, lista);
    const brasil = (a as { brasil?: unknown }).brasil === true;
    const fonte = fonteDoItem(a as Record<string, unknown>);
    return [{ indice, chave: normalizarTitulo(t), titulo: t, categoria, brasil, assuntos, fonte }];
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

export const categorizeItems = (assuntos: ReadonlyMap<unknown, string> = new Map()) => ({
  name: "pedsletter-categorize-items",
  after(root: HastNode, ctx: HastContext): void {
    const astro = (ctx.data["astro"] ?? {}) as Astro;
    const livres = itensDoFrontmatter(astro.frontmatter, assuntos);
    const itens: ItemCorpo[] = [];
    const out: HastNode[] = [];
    let atual: HastNode | undefined;
    let fonte: Fonte | undefined;
    const fecharItem = () => {
      if (atual && fonte) atual.children?.push(blocoFonte(fonte));
    };
    for (const node of root.children ?? []) {
      if (node.type === "element" && node.tagName === "h2") {
        fecharItem();
        const texto = ctx.textContent(node);
        const i = livres.findIndex((l) => l.chave === normalizarTitulo(texto));
        const achado = i === -1 ? undefined : livres.splice(i, 1)[0];
        const categoria = achado?.categoria ?? null;
        fonte = achado?.fonte;
        const id = itemId(itens.length + 1);
        itens.push({ id, titulo: achado?.titulo ?? texto, categoria, artigo: achado?.indice ?? null });
        const voltar = el("a", { className: ["voltar-lista"], href: `#${LISTA_ID}` }, [text("Voltar para a lista")]);
        const cabecalho = el("header", { className: ["item-cab"] }, [
          ...(categoria ? [badge(categoria)] : []),
          ...(achado?.brasil ? [origem()] : []),
          ...(achado?.assuntos.length ? [listaDeAssuntos(achado.assuntos)] : []),
          node,
        ]);
        atual = el("section", { className: categoria ? ["item", `cat-${categoria}`] : ["item"], id }, [voltar, cabecalho]);
        out.push(atual);
      } else if (atual) {
        if (!(fonte?.url && linhaDaFonte(node, fonte.url))) atual.children?.push(campos(node) ?? node);
      } else {
        out.push(node);
      }
    }
    fecharItem();
    if (itens.length) ctx.setField(root, "children", out);
    ctx.data["astro"] = { ...astro, frontmatter: { ...astro.frontmatter, itensCorpo: itens } };
  },
});
