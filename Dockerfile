# One image = API + console. Data lives in the /data volume; the container itself is disposable.

# ---- 1. console (static files) ----
FROM node:24-slim AS console
WORKDIR /src
COPY package.json package-lock.json ./
COPY apps/console/package.json apps/console/
RUN npm ci
COPY apps/console apps/console
RUN npm run build

# ---- 2. python wheels ----
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /src
COPY packages packages
COPY apps/server apps/server
COPY --from=console /src/apps/console/dist apps/server/src/mosa_server/static
RUN uv build --wheel --out-dir /wheels packages/mosa-envelope \
 && uv build --wheel --out-dir /wheels packages/mosa-core \
 && uv build --wheel --out-dir /wheels packages/mosa-backend-cl \
 && uv build --wheel --out-dir /wheels apps/server

# ---- 3. runtime ----
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN useradd --create-home --uid 10001 mosa && mkdir /data && chown mosa:mosa /data
COPY --from=build /wheels /wheels
RUN uv pip install --system --no-cache /wheels/*.whl && rm -rf /wheels
USER mosa
WORKDIR /home/mosa
ENV MOSA_HOST=0.0.0.0 MOSA_PORT=8700 MOSA_DATA_DIR=/data MOSA_LOG_FORMAT=json
VOLUME ["/data"]
EXPOSE 8700
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8700/api/v1/ready').status!=200)"
CMD ["mosa-server"]
