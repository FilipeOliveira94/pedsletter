// Sätteri hast plugin (PDL-93): the text the search may look into, by item, as
// `textosBusca` in the frontmatter Astro returns. Runs right after
// categorizeItems, so an item is still only its back link, its header, the body
// and the source block: share buttons, reader comments and the feedback link
// come later and never reach the search. It leaves out what the template and
// the generator write in every item: the back link, the header (the title comes
// from the frontmatter), the source block, a "Fonte:" line and the bold labels
// such as "Resultado:". It changes nothing on the page. Local types only.
import type { HastNode } from "./categorize-items.ts";

interface HastContext {
  readonly data: Record<string, unknown>;
}

// Elements inside a line: their text joins the words around it.
const EM_LINHA = new Set(["a", "strong", "em", "del", "code", "sub", "sup", "span"]);

const juntar = (nodes: readonly HastNode[] | undefined): string => (nodes ?? []).map(texto).join("");

function texto(node: HastNode): string {
  if (node.type === "text") return node.value ?? "";
  if (EM_LINHA.has(node.tagName ?? "")) return juntar(node.children);
  const filhos = node.children ?? [];
  const i = filhos.findIndex((f) => f.type !== "text" || f.value?.trim());
  // "Resultado:" in bold at the start of a line.
  const rotulo = filhos[i]?.tagName === "strong" && juntar(filhos[i]?.children).trim().endsWith(":");
  return ` ${juntar(rotulo ? filhos.slice(i + 1) : filhos)} `;
}

const doModelo = (n: HastNode): boolean =>
  n.tagName === "header" ||
  ["voltar-lista", "item-fonte"].some((c) => (n.properties?.["className"] as unknown[] | undefined)?.includes?.(c)) ||
  (n.tagName === "p" && texto(n).trimStart().startsWith("Fonte:"));

export const searchText = {
  name: "pedsletter-search-text",
  after(root: HastNode, ctx: HastContext): void {
    const astro = (ctx.data["astro"] ?? {}) as { frontmatter?: Record<string, unknown> };
    const textosBusca: Record<string, string> = {};
    for (const secao of root.children ?? []) {
      const id = secao.tagName === "section" ? secao.properties?.["id"] : undefined;
      if (typeof id !== "string") continue;
      textosBusca[id] = juntar(secao.children?.filter((n) => !doModelo(n))).replace(/\s+/g, " ").trim();
    }
    ctx.data["astro"] = { ...astro, frontmatter: { ...astro.frontmatter, textosBusca } };
  },
};
