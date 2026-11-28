import { defineCollection } from "astro:content";
import { glob } from "astro/loaders";
import { z } from "astro/zod";
import { fixtureMode, fixturePostsDir, postsDir } from "./config/site";

// Editions (ADR-003). This schema only types the fields the pages render; the
// validation rules and their messages belong to F2-01.
const artigo = z.object({
  titulo: z.string(),
  fonte: z.string(),
  url: z.string(),
  publicadoEm: z.coerce.date().nullish(),
  tipo: z.string(),
  categoria: z.string(),
  acesso: z.string(),
});

const posts = defineCollection({
  loader: glob({ pattern: "*.md", base: import.meta.env.MODE === fixtureMode ? fixturePostsDir : postsDir }),
  schema: z.object({
    titulo: z.string(),
    data: z.coerce.date(),
    resumo: z.string(),
    tags: z.array(z.string()).default([]),
    status: z.enum(["publicado", "retirado"]),
    motivoRetirada: z.string().nullish(),
    artigos: z.array(artigo),
  }),
});

export const collections = { posts };
