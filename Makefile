# PedsLetter — common development commands
# Requires: GNU make, Node.js (version in .nvmrc), npm and Python 3 with venv.

.PHONY: authorship batch-windows calc-browser check-sources collect content-check docs-lint domain-check fixture-check generate drop-report generate-dry help hooks install install-python island-size dev build lint pr-paths publish run-guard site-check test validate-posts

# No Astro telemetry, locally or in CI (AGENTS.md §8).
export ASTRO_TELEMETRY_DISABLED := 1

# Python for the scripts that need requirements.txt (make install creates it).
VENV := .venv
PY := $(VENV)/bin/python

help: ## List the available targets
	@awk 'BEGIN {FS = ":.*##"; printf "Targets:\n"} /^[a-zA-Z_-]+:.*?##/ { printf "  %-10s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

install: install-python ## Install dependencies from the lockfiles (npm, and requirements.txt into .venv)
	npm ci

install-python: ## Install requirements.txt into .venv only (the generation job needs no npm)
	@# uv when installed (no python3-venv needed), else the standard venv (CI).
	@if command -v uv >/dev/null 2>&1; then \
		uv venv --quiet --allow-existing $(VENV) && \
		uv pip install --quiet --python $(PY) --require-hashes -r requirements.txt; \
	else \
		python3 -m venv $(VENV) && \
		$(PY) -m pip install --quiet --disable-pip-version-check --require-hashes -r requirements.txt; \
	fi

dev: ## Start the Astro dev server
	npm run dev

build: ## Build the static site into dist/
	npm run build

docs-lint: ## Check Markdown tables (no empty header)
	python3 scripts/check_markdown_tables.py

island-size: ## Bundle each calculator island and the search script and fail above the 30 kB gzip budget (PDL-53; needs make install)
	node scripts/island_size.mjs

calc-browser: ## Drive the calculators, the theme switch, the share icons, the category filter, the edition list and the search in Chromium, keyboard only, with axe and the shipped CSP (PDL-54, PDL-173, PDL-162, PDL-186, PDL-183, PDL-93; needs make build, make fixture-check and npx playwright install chromium)
	node --test tests/calculator.browser.mjs tests/theme.browser.mjs tests/share.browser.mjs tests/filter.browser.mjs tests/edition-list.browser.mjs tests/search.browser.mjs

lint: ## Type-check the project (astro check; a type error fails)
	npm run check

site-check: ## Walk dist/ for indexing by the switch (sitemap, noindex, robots.txt, _headers), notices and scripts (F1-03, PDL-86; needs make build)
	python3 scripts/site_check.py dist

domain-check: ## Probe the live domain: 301s, certificate, HSTS, canonical, feed, and indexing by the switch (PDL-81, PDL-86; network, free)
	python3 scripts/domain_check.py

fixture-check: ## Build tests/fixtures/posts into dist-fixtures/ (no content cache) and check it (F1-04)
	npm run build -- --mode fixtures --outDir dist-fixtures
	python3 scripts/site_check.py dist-fixtures
	python3 tests/check_fixture_site.py dist-fixtures

validate-posts: ## Check the frontmatter of every edition in src/content/posts/ (F2-01; needs make install)
	$(PY) scripts/validate_posts.py

collect: ## Collect the tier 1 candidates of today's windows into pipeline/out/candidates.json (F2-11; network, free; COLLECT_ARGS="--today YYYY-MM-DD")
	$(PY) pipeline/collect.py $(COLLECT_ARGS)

generate: ## Generate an edition from pipeline/out/candidates.json through the Claude API (F2-12; PAID, needs ANTHROPIC_API_KEY; GENERATE_ARGS passes flags)
	$(PY) pipeline/generate.py $(GENERATE_ARGS)

batch-windows: ## Recorded windows through the gate as one Message Batch (F2-17; window and submit are PAID; BATCH_ARGS passes the subcommand)
	$(PY) pipeline/batch_windows.py $(BATCH_ARGS)

generate-dry: ## Run the generator offline on recorded fictional replies into pipeline/out/dry-run (F2-12; free, no API call)
	@# The inputs are fictional, so a fictional name stands in for the blocked-names secret (F2-13).
	AUTHORSHIP_BLOCKED_NAMES=Fulano-Ficticio-Dry-Run $(PY) pipeline/generate.py --replies tests/fixtures/generation --candidates tests/fixtures/generation/candidates.json --posts tests/fixtures/generation --out pipeline/out/dry-run

content-check: ## Run the F2-13 content checks on every edition; CONTENT_ARGS="--online-since REF" adds links and abstracts for editions changed since REF (network)
	$(PY) scripts/check_content.py $(CONTENT_ARGS)

run-guard: ## Set the run date and stop the run when the day's edition, its branch or a scheduled run exists (F2-09; the generate job's first step; needs GITHUB_TOKEN)
	python3 pipeline/run_guard.py

publish: ## Open the edition PR with the GitHub App token and turn on auto-merge (F2-05; the publish job; needs BOT_TOKEN; PUBLISH_ARGS="--run-dir DIR")
	python3 pipeline/publish.py $(PUBLISH_ARGS)

drop-report: ## Open the gate-drop issue for a run that dropped an item or the edition (F2-19; the report job; needs BOT_TOKEN and AUTHORSHIP_BLOCKED_NAMES; DROP_REPORT_ARGS="--run-dir DIR [--dry-run]")
	python3 pipeline/drop_report.py $(DROP_REPORT_ARGS)

pr-paths: ## Fail a GitHub App PR that touches anything outside src/content/posts/ (F2-05; CI content job; needs PR_AUTHOR; PR_PATHS_ARGS="--base REF")
	python3 scripts/check_pr_paths.py $(PR_PATHS_ARGS)

check-sources: ## Check that each ADR-001 journal has PubMed records and each tier 2 domain answers (F2-11; network, free)
	$(PY) pipeline/collect.py --check-sources

test: ## Run the unit tests (Python, and Node's runner for the feed builder)
	$(PY) -m unittest discover -s tests
	node --test tests/*.test.mjs

authorship: ## Check tracked files, dist/ and the PR text for authorship (F1-06; needs make build and AUTHORSHIP_BLOCKED_NAMES)
	python3 scripts/authorship_check.py --repo --html dist --text-env PR_TITLE --text-env PR_BODY

hooks: ## Turn on the repository's git hooks (pre-commit authorship check)
	git config core.hooksPath scripts/hooks
