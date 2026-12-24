// The corrections log (PDL-163), built from the editions' frontmatter. Pure (no
// Astro or JSON imports), so tests/correcoes.test.mjs runs it under plain Node.
export interface EdicaoRegistravel {
  id: string;
  data: {
    data: Date;
    status: string;
    motivoRetirada?: string | null | undefined;
    correcoes: readonly { data: Date; motivo: string }[];
  };
}

export interface Retirada {
  edicao: Date;
  motivo: string;
}

export interface Correcao {
  id: string;
  edicao: Date;
  data: Date;
  motivo: string;
}

const recente = (a: Date, b: Date) => b.getTime() - a.getTime();

// Withdrawn editions, newest first. No id: the log does not link them, because
// nothing on the site links a withdrawn edition (docs/operations.md).
export function retiradas(edicoes: readonly EdicaoRegistravel[]): Retirada[] {
  return edicoes
    .filter((e) => e.data.status === "retirado")
    .map((e) => ({ edicao: e.data.data, motivo: e.data.motivoRetirada ?? "" }))
    .sort((a, b) => recente(a.edicao, b.edicao));
}

// Corrections of published editions, the latest correction first, then the
// newest edition. A withdrawn edition shows only its withdrawal: an earlier
// correction could describe content that is no longer on the site.
export function correcoes(edicoes: readonly EdicaoRegistravel[]): Correcao[] {
  return edicoes
    .filter((e) => e.data.status === "publicado")
    .flatMap((e) => e.data.correcoes.map((c) => ({ id: e.id, edicao: e.data.data, data: c.data, motivo: c.motivo })))
    .sort((a, b) => recente(a.data, b.data) || recente(a.edicao, b.edicao));
}
