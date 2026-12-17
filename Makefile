.PHONY: setup test test-py test-web lint e2e e2e-cl server console build start package image up mockups

POLICY ?= examples/policies/lab-policy.example.json

setup:     ## install everything: Python workspace (uv) + console (npm)
	uv sync --all-packages --all-extras
	npm install

# ---------- quality ----------
test: test-py test-web

test-py:   ## Python tests, one package/app at a time (each must pass on its own)
	for p in packages/mosa-envelope packages/mosa-core packages/mosa-backend-cl apps/server; do uv run pytest -q $$p || exit 1; done

test-web:  ## console type check
	npm run typecheck

lint:
	uv run ruff check packages apps/server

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

console:   ## frontend dev server on :5173, proxies /api to :8700
	npm run dev

build:     ## build the console into apps/console/dist
	npm run build

start: build  ## installed-style run: one process serves API + console on :8700
	MOSA_CONSOLE_DIST=apps/console/dist MOSA_POLICY_FILE=$(POLICY) uv run mosa-server

# ---------- release ----------
package: build  ## wheels in dist/: mosa-server wheel carries the built console
	find apps/server/src/mosa_server/static -mindepth 1 ! -name .gitkeep -delete
	cp -R apps/console/dist/. apps/server/src/mosa_server/static/
	for p in packages/mosa-envelope packages/mosa-core packages/mosa-backend-cl apps/server; do uv build --wheel --out-dir dist $$p || exit 1; done

image:     ## container image mosa-server:local (API + console)
	docker build -t mosa-server:local .

up:        ## run the image with compose (needs .env with MOSA_API_TOKEN)
	docker compose up -d

mockups:   ## design mockups at http://localhost:8765/Main.dc.html
	cd apps/console/design/mockups && python3 -m http.server 8765
