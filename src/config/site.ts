import { regexDoses } from "../lib/dose";
import avisosJson from "./avisos.json";
import dosePatterns from "./dose-patterns.json";
import feedJson from "./feed.json";
import ogJson from "./og.json";
import postsJson from "./posts.json";

// Site configuration. The single indexing switch lives here (AGENTS.md §5).
// It stays false until phase 9, and only Filipe's decision turns it on.
export const indexavel: boolean = false;

export const site = {
  title: "PedsLetter",
  lang: "pt-BR",
  repositorio: "https://github.com/FilipeOliveira94/pedsletter",
} as const;

// Header navigation, in order.
export const nav = [
  { href: "/sobre/", label: "Sobre" },
  { href: "/aviso/", label: "Aviso" },
  { href: "/privacidade/", label: "Privacidade" },
] as const;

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
