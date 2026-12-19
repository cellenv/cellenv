# Build from the repo root: docker build -f deploy/compose/Dockerfile .
# One image = API + console. Data lives in the /data volume; the container itself is disposable.

# ---- 1. console (static files) ----
FROM node:24-slim AS console
WORKDIR /src
COPY package.json package-lock.json ./
COPY web/console/package.json web/console/
RUN npm ci
COPY web/console web/console
COPY scripts/console_licenses.mjs scripts/
RUN npm run build && node scripts/console_licenses.mjs

# ---- 2. python wheels ----
FROM python:3.12-slim AS build
# The CL1 adapter is left out of published images until Cortical Labs confirms (docs/release/open-source.md).
ARG WITH_CL=0
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /src
COPY packages packages
COPY agents agents
COPY services/server services/server
COPY --from=console /src/web/console/dist services/server/src/cellenv_server/static
RUN uv build --wheel --out-dir /wheels packages/cellenv-envelope \
 && uv build --wheel --out-dir /wheels packages/cellenv-core \
 && uv build --wheel --out-dir /wheels packages/cellenv-protocol \
 && if [ "$WITH_CL" = 1 ]; then uv build --wheel --out-dir /wheels agents/cellenv-agent-cl; fi \
 && uv build --wheel --out-dir /wheels services/server

# ---- 3. runtime ----
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN useradd --create-home --uid 10001 cellenv && mkdir /data && chown cellenv:cellenv /data
COPY --from=build /wheels /wheels
RUN uv pip install --system --no-cache /wheels/*.whl && rm -rf /wheels
USER cellenv
WORKDIR /home/cellenv
ENV CELLENV_HOST=0.0.0.0 CELLENV_PORT=8700 CELLENV_DATA_DIR=/data CELLENV_LOG_FORMAT=json
VOLUME ["/data"]
EXPOSE 8700
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8700/api/v1/ready').status!=200)"
CMD ["cellenv-server"]
