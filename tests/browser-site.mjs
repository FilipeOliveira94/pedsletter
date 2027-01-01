// The built sites as the browser tests see them (calculator.browser.mjs,
// theme.browser.mjs, share.browser.mjs, filter.browser.mjs, search.browser.mjs and
// edition-list.browser.mjs): a local server that sends, for each path, the
// Content-Security-Policy the built _headers gives it as Cloudflare applies it
// (scripts/site_check.py --csp-for, PDL-57), and axe-core.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { extname, join, normalize, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
export const site = join(root, "dist-fixtures");
export const prod = join(root, "dist");
const axeSource = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const cspCache = new Map();

/** The CSP the built _headers gives `path` (site_check.py emulates Cloudflare's rules). */
export function cspFor(path) {
  if (!cspCache.has(path)) {
    const r = spawnSync("python3", [join(root, "scripts/site_check.py"), "--csp-for", path, join(site, "_headers")], {
      cwd: root,
      encoding: "utf8",
    });
    assert.equal(r.status, 0, `--csp-for ${path}: ${r.stderr}`);
    cspCache.set(path, r.stdout.trim());
  }
  return cspCache.get(path);
}

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".xml": "application/xml",
  ".json": "application/json; charset=utf-8",
};

export function serve(dir) {
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url ?? "/", "http://x").pathname);
    let file = normalize(join(dir, path));
    if (file !== dir && !file.startsWith(dir + sep)) {
      res.writeHead(403).end();
      return;
    }
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, "index.html");
    if (!existsSync(file)) {
      // As Cloudflare answers a missing address: the 404 page, with the policy of that address (PDL-229).
      res.writeHead(404, { "Content-Type": TYPES[".html"], "Content-Security-Policy": cspFor(path) });
      res.end(readFileSync(join(dir, "404.html")));
      return;
    }
    res.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream", "Content-Security-Policy": cspFor(path) });
    res.end(readFileSync(file));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

/** Every page of a build, relative to it. */
export const pagesOf = (dir) => readdirSync(dir, { recursive: true }).filter((f) => f.endsWith(".html"));

/** The `<script>` elements of a page, as [attributes, body]. */
export const scriptsOf = (html) => [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)].map((m) => [m[1], m[2]]);

export async function axe(page) {
  await page.evaluate(axeSource);
  const { violations } = await page.evaluate(() => window.axe.run(document));
  return violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
}
