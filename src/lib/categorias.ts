// Category branding of edition items (F3-10): label, plural and glyph for each
// value of `categoria` in src/config/posts.json. Pure (no Astro or JSON
// imports), so tests/categorias.test.mjs runs it under plain Node and checks
// that these keys match posts.json. A category is told apart by its glyph and
// label; its colour (src/styles/site.css) only reinforces them.

export type Categoria = "artigo" | "diretriz" | "alerta" | "noticia";

interface Marca {
  rotulo: string;
  plural: string;
  // SVG path in a 16×16 box: circle, square, triangle, diamond.
  glifo: string;
}

export const CATEGORIAS: Readonly<Record<Categoria, Marca>> = {
  artigo: { rotulo: "Artigo", plural: "artigos", glifo: "M8 2a6 6 0 1 0 0 12A6 6 0 0 0 8 2z" },
  diretriz: { rotulo: "Diretriz", plural: "diretrizes", glifo: "M3.5 2.5h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1z" },
  alerta: { rotulo: "Alerta", plural: "alertas", glifo: "M8 1.5 15 14H1z" },
  noticia: { rotulo: "Notícia", plural: "notícias", glifo: "M8 1l7 7-7 7-7-7z" },
};

const ORDEM = Object.keys(CATEGORIAS) as Categoria[];

// The category when `valor` is exactly one of the four, else undefined. Only
// this result ever reaches a class name or a label: the raw string never does.
export function categoriaValida(valor: unknown): Categoria | undefined {
  return typeof valor === "string" && Object.hasOwn(CATEGORIAS, valor) ? (valor as Categoria) : undefined;
}

// Id of the n-th item section of an edition body (1-based). Heading slugs are
// lower case, so an id with a capital letter never collides with one.
export function itemId(n: number): string {
  return `Item-${n}`;
}

// Title text compared without the changes Markdown makes on the way: smart
// punctuation (quotes, dashes, ellipsis), Unicode form and spacing.
export function normalizarTitulo(texto: string): string {
  return texto
    .normalize("NFC")
    .replace(/[‘’‚‛′]/g, "'")
    .replace(/[“”„‟″]/g, '"')
    .replace(/…/g, "...")
    .replace(/[–—]|-{2,3}/g, "-")
    .replace(/\s+/g, " ")
    .trim();
}

export interface ContagemCategoria {
  categoria: Categoria;
  n: number;
  rotulo: string;
}

// Items per category, in the fixed order above; unknown categories are skipped.
export function contagem(artigos: readonly { categoria: unknown }[]): ContagemCategoria[] {
  const n = new Map<Categoria, number>();
  for (const a of artigos) {
    const c = categoriaValida(a.categoria);
    if (c) n.set(c, (n.get(c) ?? 0) + 1);
  }
  return ORDEM.filter((c) => n.has(c)).map((c) => {
    const total = n.get(c) ?? 0;
    return { categoria: c, n: total, rotulo: `${total} ${total === 1 ? CATEGORIAS[c].rotulo.toLowerCase() : CATEGORIAS[c].plural}` };
  });
}

// One item section of an edition body, as the edition page's index lists it.
export interface ItemCorpo {
  id: string;
  titulo: string;
  categoria: Categoria | null;
  // Index of the frontmatter item it matched, or null.
  artigo: number | null;
}

// The body's items as src/markdown/categorize-items.ts returned them through
// `remarkPluginFrontmatter` (untyped there). A malformed entry is dropped, so
// an id that reaches a link or a style rule is always "Item-<n>".
export function lerItensCorpo(brutos: unknown): ItemCorpo[] {
  if (!Array.isArray(brutos)) return [];
  return brutos.flatMap((i: Partial<ItemCorpo> | null) =>
    typeof i?.id === "string" && /^Item-\d+$/.test(i.id) && typeof i.titulo === "string"
      ? [
          {
            id: i.id,
            titulo: i.titulo,
            categoria: categoriaValida(i.categoria) ?? null,
            artigo: Number.isInteger(i.artigo) && (i.artigo as number) >= 0 ? (i.artigo as number) : null,
          },
        ]
      : [],
  );
}

export interface EdicaoLista<Extra = unknown> {
  id: string;
  data: {
    data: Date;
    status: string;
    artigos: readonly ({ titulo: string; categoria: unknown } & Extra)[];
  };
}

export interface ItemLista<E> {
  edicao: E;
  titulo: string;
  // As the file has it: only Categoria.astro turns it into a badge.
  categoria: unknown;
  // The item in its edition; the edition's page when no body section matched it.
  href: string;
}

// The items `serve` accepts from published editions, newest edition first and in
// edition order (PDL-92, PDL-181). `itens` are the edition's body items.
export function itensPublicados<Extra, E extends EdicaoLista<Extra>>(
  serve: (artigo: { titulo: string; categoria: unknown } & Extra) => boolean,
  edicoes: readonly { edicao: E; itens: readonly ItemCorpo[] }[],
): ItemLista<E>[] {
  return edicoes
    .filter(({ edicao }) => edicao.data.status === "publicado")
    .sort((a, b) => b.edicao.data.data.getTime() - a.edicao.data.data.getTime())
    .flatMap(({ edicao, itens }) =>
      (edicao.data.artigos as EdicaoLista<Extra>["data"]["artigos"]).flatMap((a, n) => {
        if (!serve(a)) return [];
        const id = itens.find((i) => i.artigo === n)?.id;
        return [{ edicao, titulo: a.titulo, categoria: a.categoria, href: `/edicoes/${edicao.id}/${id ? `#${id}` : ""}` }];
      }),
    );
}

export function itensDaCategoria<E extends EdicaoLista>(
  categoria: Categoria,
  edicoes: readonly { edicao: E; itens: readonly ItemCorpo[] }[],
): ItemLista<E>[] {
  return itensPublicados((a) => categoriaValida(a.categoria) === categoria, edicoes);
}
