import { regexDoses } from "../lib/dose";
import avisosJson from "./avisos.json";
import commentsJson from "./comments.json";
import dosePatterns from "./dose-patterns.json";
import feedJson from "./feed.json";
import feedbackJson from "./feedback.json";
import indexingJson from "./indexing.json";
import ogJson from "./og.json";
import postsJson from "./posts.json";
import questionJson from "./question.json";
import requestsJson from "./requests.json";
import searchJson from "./search.json";

// Site configuration. The single indexing switch is exported here (AGENTS.md §5);
// its value lives in indexing.json so that scripts/site_check.py and
// scripts/domain_check.py check the same state. On since PDL-86 (ADR-0007), by
// Filipe's decision. A page is indexed only when the switch is on and the page
// opts in (Base.astro, indexar); turning it off also needs public/_headers back
// to noindex on /*, which site_check enforces.
export const indexavel: boolean = indexingJson.indexavel;
export const indexacao = {
  sitemap: indexingJson.sitemap,
  paginas: indexingJson.pages,
  robots: indexingJson.robots,
} as const;

// Reader feedback form (PDL-158): a Google Form, linked from each published
// edition and each of its items.
export const feedback = feedbackJson;

// Feature requests and polls form (PDL-164), linked from the footer.
export const pedidos = { formUrl: requestsJson.formUrl, label: "Sugira melhorias" } as const;

// Curated reader comments under an item (PDL-160): the texts and the states.
export const comentarios = commentsJson;

// The discussion question at the end of an edition (PDL-165): its texts.
export const pergunta = {
  titulo: questionJson.titulo,
  sobre: questionJson.sobre,
  responder: questionJson.responder,
  respostas: questionJson.respostas,
} as const;

// Search (PDL-93): the page behind the header icon and the settings of the popup.
export const busca = searchJson;

export const site = {
  title: "PedsLetter",
  lang: "pt-BR",
  repositorio: "https://github.com/FilipeOliveira94/pedsletter",
} as const;

// Header navigation, in order.
export const nav = [
  { href: "/fontes/", label: "Fontes" },
  { href: "/sobre/", label: "Sobre" },
  { href: "/aviso/", label: "Aviso" },
  { href: "/privacidade/", label: "Privacidade" },
] as const;

// Calculators, in the order of the switcher on each calculator page (PDL-61).
// `id` is the page's folder under /calculadoras/. No other page links to them
// until the reference section (PDL-72).
export const calculadoras = [
  { id: "superficie-corporal", label: "Superfície corporal" },
  { id: "imc", label: "IMC" },
  { id: "hidratacao-manutencao", label: "Hidratação de manutenção" },
  { id: "perda-de-peso-rn", label: "Perda de peso do recém-nascido" },
  { id: "idade-corrigida", label: "Idade corrigida" },
  { id: "altura-alvo", label: "Altura-alvo" },
  { id: "tfg-schwartz", label: "TFG estimada (Schwartz)" },
] as const;

// The subjects an item may have (PDL-180): address name to the name on screen.
export const assuntos: ReadonlyMap<string, string> = new Map(postsJson.assuntos.map((a) => [a.id, a.nome]));

// Editions (ADR-003). Only `astro build --mode fixtures` (make fixture-check)
// reads the fixture editions; every other build reads postsDir.
export const postsDir = `./${postsJson.dir}`;
export const fixtureMode = "fixtures";
export const fixturePostsDir = "./tests/fixtures/posts";

// Doses to mark in edition bodies, titles, summaries and the feed, and the mark
// and hover text beside each (F1-04, F0-11, PDL-107).
export const DOSE = regexDoses(dosePatterns);
export const doseAviso = dosePatterns.mark;

// Mandatory notices (AGENTS.md §4). Exact wording; do not edit. The text lives
// in avisos.json so that scripts/site_check.py checks the same copy (F1-03).
export const avisos = avisosJson;

// RSS feed (F1-08): site address, path under dist/ and item limit. The values
// live in feed.json so that scripts/site_check.py checks the same ones.
export const feed = { siteUrl: feedJson.siteUrl, path: feedJson.path, limite: feedJson.limite } as const;

// Link previews (PDL-121): Open Graph and Twitter card tags in Base.astro.
// Absolute URLs, and the canonical link, use feed.siteUrl: the final domain (PDL-81).
// The values live in og.json so that scripts/site_check.py checks the same ones.
export const og = ogJson;
