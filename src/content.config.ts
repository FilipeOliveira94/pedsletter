import { defineCollection } from "astro:content";
import { glob } from "astro/loaders";
import { z } from "astro/zod";
import { comentarios, fixtureMode, fixturePostsDir, postsDir } from "./config/site";

// Editions (ADR-003). This schema only types the fields the pages render. The
// rules and their messages live in scripts/validate_posts.py (F2-01), which CI
// runs on every PR outside the build (make validate-posts).
const artigo = z.object({
  titulo: z.string(),
  fonte: z.string(),
  url: z.string(),
  publicadoEm: z.coerce.date().nullish(),
  tipo: z.string(),
  categoria: z.string(),
  acesso: z.string(),
  assuntos: z.array(z.string()).default([]),
  // Reader comments Filipe approved (PDL-160); src/markdown/reader-comments.ts shows them.
  comentarios: z.array(z.strictObject({ texto: z.string().trim().min(1), uf: z.enum(comentarios.ufs).optional() })).optional(),
});

const posts = defineCollection({
  loader: glob({ pattern: "*.md", base: import.meta.env.MODE === fixtureMode ? fixturePostsDir : postsDir }),
  schema: z.object({
    titulo: z.string(),
    data: z.coerce.date(),
    resumo: z.string(),
    status: z.enum(["publicado", "retirado"]),
    motivoRetirada: z.string().nullish(),
    // Corrections made after publication, for the log (PDL-163). Written by hand
    // (docs/operations.md, "Correct an edition"); a bad entry stops the build.
    correcoes: z.array(z.strictObject({ data: z.date(), motivo: z.string().trim().min(1) })).default([]),
    artigos: z.array(artigo),
  }),
});

export const collections = { posts };
