// Links to the reader feedback form (PDL-158). Pure: no Astro or JSON imports,
// so tests/feedback.test.mjs runs it under plain Node. The callers pass
// src/config/feedback.json in.

export interface OpcoesFeedback {
  formUrl: string;
  // The form asks for the page and the item once per topic, so one value goes
  // to every field of its list: the reader sees it whatever topic they pick.
  campos: { assunto: string; paginas: readonly string[]; itens: readonly string[]; fonte: string };
  assuntos: Readonly<Record<string, string>>;
}

export interface PedidoFeedback {
  // The page the reader comes from, as an absolute address.
  pagina: string;
  // An edition's item. Plain text: mark its doses first (§4).
  item?: string;
  // An article or a source, for the topics "artigo" and "fonte". Same rule.
  fonte?: string;
  // A key of assuntos. Without it the reader picks the topic.
  assunto?: string;
}

// The page shows one item at a time, right above the edition link, so each text
// says what it is about (PDL-190).
export const TEXTO_FEEDBACK_ITEM = "Encontrou um erro neste item? Comente ou sugira";
export const TEXTO_FEEDBACK_EDICAO = "Comente ou sugira sobre a edição inteira";

// A plain link to the form with the page, and the item, source or topic, filled
// in. It never fills in a message, the publication answer or the state.
export function linkFeedback(o: OpcoesFeedback, pedido: PedidoFeedback): string {
  const busca = new URLSearchParams({ usp: "pp_url" });
  if (pedido.assunto !== undefined) {
    if (!Object.hasOwn(o.assuntos, pedido.assunto)) throw new Error(`unknown feedback topic: ${pedido.assunto}`);
    busca.set(o.campos.assunto, o.assuntos[pedido.assunto] as string);
  }
  for (const campo of o.campos.paginas) busca.set(campo, pedido.pagina);
  if (pedido.item) for (const campo of o.campos.itens) busca.set(campo, pedido.item);
  if (pedido.fonte) busca.set(o.campos.fonte, pedido.fonte);
  return `${o.formUrl}?${busca.toString()}`;
}

export function enderecoEdicao(siteUrl: string, id: string): string {
  return `${siteUrl.replace(/\/+$/, "")}/edicoes/${id}/`;
}
