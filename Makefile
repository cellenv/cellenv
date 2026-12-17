.PHONY: verify ui-smoke setup test test-py test-web lint license proto proto-check e2e e2e-cl server agent console build start package image up mockups

POLICY ?= examples/policies/lab-policy.example.json

setup:     ## install everything: Python workspace (uv) + console (npm)
	uv sync --all-packages --all-extras
	npm install

# ---------- quality ----------
test: test-py test-web
verify: test license license-report proto-check e2e  ## V&V gate (docs/vnv.md): unit + API + agent tests, types, license boundary, proto, end to end
	@echo "verify: all checks passed"
ui-smoke:  ## every console screen in Chrome against a running server: make ui-smoke URL=http://127.0.0.1:8700
	node tests/ui/smoke.mjs $(or $(URL),http://127.0.0.1:8700)

test-py:   ## Python tests, one package/app at a time (each must pass on its own)
	for p in packages/mosa-envelope packages/mosa-core packages/mosa-protocol agents/mosa-agent-cl services/server; do uv run pytest -q $$p || exit 1; done

test-web:  ## console type check
	npm run typecheck

lint:
	uv run ruff check packages agents/mosa-agent-cl services/server

license:   ## `cl` may only be imported in agents/mosa-agent-cl
	python3 scripts/license_check.py

license-report:  ## runtime dependency licenses vs the allowlist in THIRD_PARTY_NOTICES.md
	uv run python scripts/license_report.py --check

proto:     ## regenerate proto/v1 from the code
	uv run python scripts/gen_proto.py

proto-check:
	uv run python scripts/gen_proto.py --check

# ---------- research runs ----------
e2e:       ## end-to-end on the built-in simulator, then verify the audit chain
	uv run mosa run stim_response -p '{"channels":[27,28],"trials":20}' --seed 1
	uv run mosa-envelope verify $$(ls -td mosa-runs/*/ | head -1)audit.jsonl

e2e-cl:    ## same template through the CL adapter on Cortical Labs' cl-sdk simulator
	CL_SDK_ACCELERATED_TIME=1 CL_SDK_VISUALISATION=0 uv run mosa run stim_response -p '{"channels":[27,28],"trials":10}' --backend cl
	uv run mosa-envelope verify $$(ls -td mosa-runs/*/ | head -1)audit.jsonl

# ---------- app ----------
server:    ## backend API on :8700 (dev)
	MOSA_POLICY_FILE=$(POLICY) uv run mosa-server

agent:     ## a simulated device agent: make agent TOKEN=<device token from `mosa-server device add`>
	MOSA_AGENT_TOKEN=$(TOKEN) uv run mosa-agent --backend sim --device-kind sim --work-dir agent-data

console:   ## frontend dev server on :5173, proxies /api to :8700
	npm run dev

build:     ## build the console into web/console/dist (with its third-party license texts)
	npm run build
	node scripts/console_licenses.mjs

start: build  ## installed-style run: one process serves API + console on :8700
	MOSA_CONSOLE_DIST=web/console/dist MOSA_POLICY_FILE=$(POLICY) uv run mosa-server

# ---------- release ----------
package: build  ## wheels in dist/: mosa-server wheel carries the built console
	find services/server/src/mosa_server/static -mindepth 1 ! -name .gitkeep -delete
	cp -R web/console/dist/. services/server/src/mosa_server/static/
	for p in packages/mosa-envelope packages/mosa-core packages/mosa-protocol agents/mosa-agent-cl services/server; do uv build --out-dir dist $$p || exit 1; done
	find services/server/src/mosa_server/static -mindepth 1 ! -name .gitkeep -delete   # keep dev runs from serving a stale copy

image:     ## container image mosa-server:local (API + console)
	docker build -f deploy/compose/Dockerfile -t mosa-server:local .

up:        ## run the image with compose (needs .env with MOSA_API_TOKEN)
	docker compose -f deploy/compose/compose.yaml up -d

mockups:   ## design mockups at http://localhost:8765/Main.dc.html
	cd web/console/design/mockups && python3 -m http.server 8765
