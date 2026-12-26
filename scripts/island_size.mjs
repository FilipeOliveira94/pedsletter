// Island size check (PDL-53, AGENTS.md §5: at most 30 kB gzip per island).
// Bundles each calculator island the way Astro's production build does (Vite,
// minified ES module, in memory, nothing written) and gzips it with Node's
// zlib at its default level. Each island is the page script of PDL-54 (the
// DOM layer, src/calc/mount.ts, mounting one definition) plus every runtime
// export: every src/calc/<id>/definition.ts, plus the fixture under tests/ so
// the check never runs empty. The search popup (PDL-93), which every other page
// loads, is held to the same budget.
//   node scripts/island_size.mjs [--budget BYTES]    (make island-size)
// Prints one line per island; exits 1 when any island is over the budget.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { gzipSync } from "node:zlib";
import { build } from "vite";

const RUNTIME = "src/calc/runtime.ts";
const MOUNT = "src/calc/mount.ts";
/** Where calculators live; the case runner (PDL-55) scans the same folders. */
export const SOURCES = [
  { dir: "src/calc", fixture: false },
  { dir: "tests/fixtures/calc", fixture: true },
];
/** The page scripts that are no calculator: the module and the function its page calls. */
export const SCRIPTS = [{ id: "busca", file: "src/lib/busca-caixa.ts", mount: "montarBusca" }];
const ENTRY = "\0pedsletter-island";

/** Every <dir>/<id>/definition.ts, real calculators first. */
export function findDefinitions(root) {
  const found = [];
  for (const { dir, fixture } of SOURCES) {
    const base = join(root, dir);
    if (!existsSync(base)) continue;
    for (const entry of readdirSync(base, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const file = join(base, entry.name, "definition.ts");
      if (entry.isDirectory() && existsSync(file)) found.push({ id: entry.name, file, fixture });
    }
  }
  return found;
}

// The entry is a calculator page's script (Calculator.astro) and also keeps
// every runtime export alive through a global, so the measure never shrinks
// because the bundler dropped something the page does not call yet.
function entrySource(root, { file, mount: call }) {
  if (call) return `import { ${call} } from ${JSON.stringify(resolve(root, file))};\n${call}();`;
  const runtime = JSON.stringify(resolve(root, RUNTIME));
  const mount = JSON.stringify(resolve(root, MOUNT));
  return [
    `import * as runtime from ${runtime};`,
    `import { mountCalculator } from ${mount};`,
    `import definition from ${JSON.stringify(file)};`,
    `mountCalculator(definition);`,
    `globalThis.__island = { runtime, definition };`,
  ].join("\n");
}

async function bundle(root, island) {
  const result = await build({
    configFile: false,
    logLevel: "silent",
    root,
    plugins: [
      {
        name: "island-entry",
        resolveId: (id) => (id === ENTRY ? ENTRY : null),
        load: (id) => (id === ENTRY ? entrySource(root, island) : null),
      },
    ],
    build: {
      write: false,
      minify: true,
      modulePreload: false,
      rolldownOptions: { input: ENTRY },
    },
  });
  const outputs = [result].flat().flatMap((r) => r.output);
  return outputs.filter((o) => o.type === "chunk").map((o) => o.code).join("\n");
}

/** Bundles and measures each definition or script; returns [{ id, fixture, code, gzipBytes }]. */
export async function measure(root, definitions) {
  const sizes = [];
  for (const def of definitions) {
    const code = await bundle(root, def);
    sizes.push({ ...def, code, gzipBytes: gzipSync(code).length });
  }
  return sizes;
}

async function main(argv) {
  const root = fileURLToPath(new URL("..", import.meta.url));
  const config = JSON.parse(readFileSync(join(root, "src/config/calculators.json"), "utf8"));
  const i = argv.indexOf("--budget");
  const budget = i >= 0 ? Number(argv[i + 1]) : config.islandBudgetGzipBytes;
  if (!Number.isInteger(budget) || budget <= 0) throw new Error("the budget must be a positive integer of bytes");
  const definitions = findDefinitions(root);
  if (definitions.length === 0) throw new Error("no definition found, not even the fixture");
  let over = 0;
  for (const s of await measure(root, [...definitions, ...SCRIPTS])) {
    const name = `${s.id}${s.fixture ? " (fixture)" : ""}`;
    if (s.gzipBytes > budget) {
      over += 1;
      console.error(`${name}: ${s.gzipBytes} B gzip, over the ${budget} B gzip budget`);
    } else {
      console.log(`${name}: ${s.gzipBytes} B gzip of ${budget} B`);
    }
  }
  return over === 0 ? 0 : 1;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  main(process.argv.slice(2)).then(
    (code) => process.exit(code),
    (err) => {
      console.error(`island-size: ${err.message}`);
      process.exit(2);
    },
  );
}
