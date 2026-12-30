.PHONY: crate-check terms-check terms-doc docs docs-serve notebooks verify contracts properties sbom lab-up lab-check lab-notebook lab-logs lab-down examples dist-smoke hf versions ui-smoke setup test test-py test-web lint license proto proto-check e2e server agent console build start package image up mockups

POLICY ?= examples/policies/lab-policy.example.json

setup:     ## install everything: Python workspace (uv) + console (npm)
	uv sync --all-packages --all-extras
	npm install

# ---------- quality ----------
test: test-py test-web
verify: lint versions test examples license license-report proto-check contracts e2e  ## V&V gate (docs/vnv.md): unit and API tests, types, license boundary, proto, frozen contracts, end to end
	@echo "verify: all checks passed"
examples:  ## run examples/01-03 (04 needs a server: python examples/04_server_client.py)
	for f in examples/01_quickstart.py examples/02_custom_template.py examples/03_safety_envelope.py; do uv run python $$f > /dev/null || exit 1; done
	@echo "examples: ok"
dist-smoke:  ## build wheels, install them in a fresh venv, run the quickstart, examples and server+client
	uv run python scripts/dist_smoke.py $(if $(PY),--python $(PY))
docs:  ## build the documentation site into site/ (strict: a broken link fails)
	uv sync --all-packages --all-extras --group docs
	uv run --group docs mkdocs build
docs-serve:  ## the documentation site at http://127.0.0.1:8000, reloading as you edit
	uv run --group docs mkdocs serve
notebooks:  ## run examples/notebooks (INPLACE=1 saves the figures back into them)
	uv sync --all-packages --all-extras --group notebooks
	uv run --group notebooks python scripts/run_notebooks.py $(if $(INPLACE),--inplace)
ui-smoke:  ## every console screen in Chrome against a running server: make ui-smoke URL=http://127.0.0.1:8700
	node tests/ui/smoke.mjs $(or $(URL),http://127.0.0.1:8700)

test-py:   ## Python tests, one package/app at a time (each must pass on its own)
	for p in packages/cellenv-envelope packages/cellenv-core packages/cellenv-protocol services/server; do uv run pytest -q $$p || exit 1; done

test-web:  ## console type check, the allowed space, the ontology page data, where an array's sites are drawn, where a film lands and which stage a run is on, and which room a screen is in
	npm run typecheck
	node --test tests/ui/space.test.mjs tests/ui/terms.test.mjs tests/ui/array.test.mjs tests/ui/film.test.mjs tests/ui/stages.test.mjs tests/ui/windows.test.mjs tests/ui/rooms.test.mjs

lint:      ## ruff over all Python packages, apps and scripts
	uv run ruff check packages services/server scripts hf examples

license:   ## no vendor SDK is imported anywhere in this repository
	python3 scripts/license_check.py

license-report:  ## runtime dependency licenses vs the allowlist in THIRD_PARTY_NOTICES.md
	uv run python scripts/license_report.py --check

proto:     ## regenerate proto/v1 from the code
	uv run python scripts/gen_proto.py

proto-check:
	uv run python scripts/gen_proto.py --check

# ---------- research runs ----------
e2e:       ## end-to-end on the built-in simulator, then verify the audit chain
	uv run cellenv run stim_response -p '{"channels":[27,28],"trials":20}' --seed 1
	uv run cellenv-envelope verify $$(ls -td cellenv-runs/*/ | head -1)audit.jsonl

# ---------- app ----------
server:    ## backend API on :8700 (dev)
	CELLENV_POLICY_FILE=$(POLICY) uv run cellenv-server

agent:     ## a simulated device agent: make agent TOKEN=<device token from `cellenv-server device add`>
	CELLENV_AGENT_TOKEN=$(TOKEN) uv run cellenv-agent --backend sim --device-kind sim --work-dir agent-data

console:   ## frontend dev server on :5173, proxies /api to :8700
	npm run dev

build:     ## build the console into web/console/dist (with its third-party license texts)
	npm run build
	node scripts/console_licenses.mjs

start: build  ## installed-style run: one process serves API + console on :8700
	CELLENV_CONSOLE_DIST=web/console/dist CELLENV_POLICY_FILE=$(POLICY) uv run cellenv-server

# ---------- release ----------
package: build  ## wheels in dist/: cellenv-server wheel carries the built console
	rm -rf dist    # a stale file here would be smoke-tested and published alongside the real ones
	find services/server/src/cellenv_server/static -mindepth 1 ! -name .gitkeep -delete
	cp -R web/console/dist/. services/server/src/cellenv_server/static/
	for p in packages/cellenv-envelope packages/cellenv-core packages/cellenv-protocol services/server; do uv build --out-dir dist $$p || exit 1; done
	find services/server/src/cellenv_server/static -mindepth 1 ! -name .gitkeep -delete   # keep dev runs from serving a stale copy

versions:  ## all package versions agree (bump: python3 scripts/check_versions.py --set X.Y.Z)
	python3 scripts/check_versions.py
terms-check: ## every ontology identifier in cellenv/terms.json exists in the release it names (downloads them)
	uv run python scripts/check_terms.py

crate-check: ## what `cellenv export` writes is a valid RO-Crate (fetches the community's validator)
	uv run python scripts/check_crate.py

terms-doc: ## write docs/terms.md from cellenv/terms.json
	uv run python scripts/docs/gen_terms.py

contracts: ## the frozen surface still holds (docs/compatibility.md; --update records an addition)
	uv run python scripts/check_contracts.py
lab-up:    ## bring up the local research stack: gateway + simulated device agent (docs/lab-stack.md)
	docker compose -f deploy/compose/compose.lab.yaml up -d --build --wait
	@echo "lab: gateway on http://127.0.0.1:8700 (token dev-token). Next: make lab-check"
lab-check: ## prove the running stack works end to end and the result holds together
	uv run python scripts/stack_check.py
lab-notebook: ## add JupyterLab on http://127.0.0.1:8888, against the running gateway
	docker compose -f deploy/compose/compose.lab.yaml --profile notebook up -d --build --wait notebook
lab-logs:  ## follow the stack's logs
	docker compose -f deploy/compose/compose.lab.yaml logs -f
lab-down:  ## stop the stack, keeping its data (add CLEAN=1 to delete the volumes too)
	docker compose -f deploy/compose/compose.lab.yaml --profile notebook down $(if $(CLEAN),-v,)
properties: ## the envelope's invariants over thousands of generated policies (docs/vnv.md)
	HYPOTHESIS_PROFILE=thorough uv run pytest -q packages/cellenv-envelope/tests/test_properties.py
sbom:      ## CycloneDX SBOM of the installed runtime, into dist/ (docs/release/verifying.md)
	uv run python scripts/sbom.py

hf:        ## Hugging Face Space, datasets and model into hf/out, checked (upload: uv run --with huggingface_hub python hf/publish.py)
	uv run python hf/build_space.py
	uv run python hf/dataset/generate.py --check
	uv run python hf/conformance/generate.py
	uv run python hf/signing/generate.py
	uv run python hf/evoked/generate.py --check
	uv run --with safetensors python hf/model/train.py
	uv run --with safetensors --with huggingface_hub python hf/check.py

image:     ## container image cellenv-server:local (API + console)
	docker build -f deploy/compose/Dockerfile -t cellenv-server:local .

up:        ## run the image with compose (needs .env with CELLENV_API_TOKEN)
	docker compose -f deploy/compose/compose.yaml up -d

mockups:   ## design mockups at http://localhost:8765/Main.dc.html
	cd web/console/design/mockups && python3 -m http.server 8765
