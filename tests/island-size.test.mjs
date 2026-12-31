// Tests for the island size check (PDL-53, AGENTS.md §5: 30 kB gzip per
// island), run by `make test`. They bundle the fixture calculator for real
// with Vite, in memory, and check both the pass and the over-budget path.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { findDefinitions, measure, SCRIPTS } from "../scripts/island_size.mjs";

const root = fileURLToPath(new URL("..", import.meta.url));
const script = fileURLToPath(new URL("../scripts/island_size.mjs", import.meta.url));
const config = JSON.parse(readFileSync(new URL("../src/config/calculators.json", import.meta.url), "utf8"));

test("the budget is 30 000 bytes of gzip", () => {
  assert.equal(config.islandBudgetGzipBytes, 30000);
});

test("the fixture is always measured, so the check is never empty", () => {
  const defs = findDefinitions(root);
  assert.ok(defs.some((d) => d.id === "demo" && d.fixture));
});

test("the fixture island bundles the runtime and measures under the budget", async () => {
  const [demo] = await measure(root, findDefinitions(root).filter((d) => d.id === "demo"));
  assert.ok(demo.gzipBytes > 0);
  assert.ok(demo.gzipBytes < config.islandBudgetGzipBytes);
  // The runtime, the DOM layer (PDL-54) and the definition are all in the bundle, minified.
  assert.match(demo.code, /suspended/);
  assert.match(demo.code, /Confirmar e calcular/);
  assert.match(demo.code, /data-calculator/);
  assert.match(demo.code, /Comprimento A/);
  assert.doesNotMatch(demo.code, /\n\s+/);
});

test("the search popup is measured with its matching, under the budget (PDL-93)", async () => {
  const [busca] = await measure(root, SCRIPTS);
  assert.equal(busca.id, "busca");
  assert.match(busca.code, /showModal/);
  assert.match(busca.code, /not a search index/);
  // Safari before 16.4 cannot parse a lookbehind, and the whole script would not run.
  assert.doesNotMatch(busca.code, /\(\?<[!=]/);
  assert.ok(busca.gzipBytes > 1000 && busca.gzipBytes < config.islandBudgetGzipBytes, String(busca.gzipBytes));
});

test("the CLI passes under the budget and prints each calculator", () => {
  const r = spawnSync(process.execPath, [script], { cwd: root, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /demo \(fixture\): \d+ B gzip/);
  assert.match(r.stdout, /^busca: \d+ B gzip/m);
});

test("the CLI fails over the budget", () => {
  const r = spawnSync(process.execPath, [script, "--budget", "1"], { cwd: root, encoding: "utf8" });
  assert.equal(r.status, 1);
  assert.match(r.stderr, /demo.*over the 1 B gzip budget/);
  assert.match(r.stderr, /busca.*over the 1 B gzip budget/);
});
