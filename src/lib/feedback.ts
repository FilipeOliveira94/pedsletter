// Links to the reader feedback form (PDL-158). Pure: no Astro or JSON imports,
// so tests/feedback.test.mjs runs it under plain Node. The callers pass
// src/config/feedback.json in.

export interface OpcoesFeedback {
  formUrl: string;
  campos: { assunto: string; pagina: string; referencia: string };
  assuntos: Readonly<Record<string, string>>;
}

export interface PedidoFeedback {
  // The page the reader comes from, as an absolute address.
  pagina: string;
  // An item, a source or an article. Plain text: mark its doses first (§4).
  referencia?: string;
  // A key of assuntos. Without it the reader picks the topic.
  assunto?: string;
}

// The edition link and each item link share this text; only the label differs.
export const TEXTO_FEEDBACK = "Encontrou um erro? Comente ou sugira";

// A plain link to the form with the page, and the item or topic, filled in.
// It never fills in the message, the publication answer or the state.
export function linkFeedback(o: OpcoesFeedback, pedido: PedidoFeedback): string {
  const busca = new URLSearchParams({ usp: "pp_url" });
  if (pedido.assunto !== undefined) {
    if (!Object.hasOwn(o.assuntos, pedido.assunto)) throw new Error(`unknown feedback topic: ${pedido.assunto}`);
    busca.set(o.campos.assunto, o.assuntos[pedido.assunto] as string);
  }
  busca.set(o.campos.pagina, pedido.pagina);
  if (pedido.referencia) busca.set(o.campos.referencia, pedido.referencia);
  return `${o.formUrl}?${busca.toString()}`;
}

export function enderecoEdicao(siteUrl: string, id: string): string {
  return `${siteUrl.replace(/\/+$/, "")}/edicoes/${id}/`;
}
