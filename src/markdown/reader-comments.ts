// Sätteri hast plugin (PDL-160): each item of an edition body shows the reader
// comments of its frontmatter entry (`artigos[n].comentarios`) after its source
// block. Runs after categorizeItems, whose sections and `itensCorpo` it reads,
// and before feedbackLinks, so the form link stays last, and markDoses. A
// comment is untrusted text: it only ever becomes a text node, never Markdown or
// a link. What it may hold is checked before the commit (pipeline/comments.py);
// this stops the build when a comment would be lost or its shape is wrong. The
// config comes in as an argument, so tests/reader-comments.test.mjs runs it
// under plain Node. Local types only.
import type { ItemCorpo } from "../lib/categorias.ts";
import { el, text, type HastNode } from "./categorize-items.ts";

interface HastContext {
  readonly data: Record<string, unknown>;
  setField(node: HastNode, key: "children", value: readonly HastNode[]): void;
}

export interface OpcoesComentarios {
  titulo: string;
  nota: string;
  rotulo: string;
  // With "{uf}" where the state goes.
  rotuloMedico: string;
  ufs: readonly string[];
}

interface Comentario {
  texto: string;
  uf?: string;
}

function ler(valor: unknown, o: OpcoesComentarios): Comentario[] {
  if (valor === undefined) return [];
  // No text in the message: the build log is public.
  if (!Array.isArray(valor) || valor.length === 0) throw new Error("reader-comments: comentarios must be a non-empty list");
  return valor.map((c: unknown) => {
    const { texto, uf, ...resto } = (c ?? {}) as Record<string, unknown>;
    if (typeof texto !== "string" || !texto.trim() || Object.keys(resto).length > 0) {
      throw new Error("reader-comments: a comment holds texto and uf only");
    }
    if (uf === undefined) return { texto: texto.trim() };
    if (typeof uf !== "string" || !o.ufs.includes(uf)) throw new Error("reader-comments: uf is not a state");
    return { texto: texto.trim(), uf };
  });
}

// The form asks the state only of physicians, so only a comment with one says "médico".
export const rotuloComentario = (uf: string | undefined, o: OpcoesComentarios): string =>
  uf === undefined ? o.rotulo : o.rotuloMedico.replace("{uf}", uf);

function bloco(id: string, comentarios: readonly Comentario[], o: OpcoesComentarios): HastNode {
  return el("div", { className: ["comentarios"] }, [
    el("h3", { id: `${id}-comentarios` }, [text(o.titulo)]),
    el("p", { className: ["comentarios-nota"] }, [text(o.nota)]),
    ...comentarios.map((c) =>
      el("figure", { className: ["comentario"] }, [
        el("blockquote", {}, [el("p", {}, [text(c.texto)])]),
        el("figcaption", {}, [text(rotuloComentario(c.uf, o))]),
      ]),
    ),
  ]);
}

export function readerComments(o: OpcoesComentarios) {
  return {
    name: "pedsletter-reader-comments",
    after(root: HastNode, ctx: HastContext): void {
      const fm = (ctx.data["astro"] as { frontmatter?: Record<string, unknown> } | undefined)?.frontmatter ?? {};
      // A withdrawn edition's page shows none of its body (F2-07).
      if (fm["status"] === "retirado" || !Array.isArray(fm["artigos"])) return;
      const itens = (fm["itensCorpo"] ?? []) as ItemCorpo[];
      fm["artigos"].forEach((artigo: unknown, n: number) => {
        const comentarios = ler((artigo as { comentarios?: unknown } | null)?.comentarios, o);
        if (comentarios.length === 0) return;
        const id = itens.find((i) => i.artigo === n)?.id;
        const secao = root.children?.find((f) => f.tagName === "section" && f.properties?.["id"] === id);
        if (!id || !secao) throw new Error(`reader-comments: artigos[${n}] has a comment and no section in the body`);
        ctx.setField(secao, "children", [...(secao.children ?? []), bloco(id, comentarios, o)]);
      });
    },
  };
}
