# syntax=docker/dockerfile:1

FROM docker.io/library/python:3.14-alpine3.24 AS builder

# Monospace font for Pillow OG image rendering
RUN apk add --no-cache font-dejavu

# Copy pinned uv binary from official distroless image
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /site

# Install locked production dependencies in a cached layer before copying site content
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-dev --no-install-project

# Copy build sources and generate production site
COPY pelicanconf.py publishconf.py ./
COPY plugins/ ./plugins/
COPY theme/ ./theme/
COPY content/ ./content/

ARG SITEURL=https://128bit.io
RUN RELATIVE_URLS=1 SITEURL="$SITEURL" .venv/bin/pelican content -s publishconf.py

FROM docker.io/library/node:24-bookworm-slim AS search
WORKDIR /site
COPY --from=builder /site/output ./output
RUN npx --yes pagefind@1.6.0 --site output && test -s output/pagefind/pagefind.js

# Reuse the exact Netlify image redirects for Apache.
RUN awk '$3 == 301 {print "Redirect permanent", $1, $2}' output/_redirects > images.conf \
    && test -s images.conf && rm output/_redirects

# Runtime image
FROM docker.io/library/httpd:2.4-alpine3.24

# Enable required modules and copy Apache config
RUN sed -i \
    -e 's/^#LoadModule headers_module/LoadModule headers_module/' \
    -e 's/^#LoadModule deflate_module/LoadModule deflate_module/' \
    -e 's/^#LoadModule expires_module/LoadModule expires_module/' \
    /usr/local/apache2/conf/httpd.conf

COPY httpd-custom.conf /usr/local/apache2/conf/extra/
RUN echo "Include conf/extra/httpd-custom.conf" >> /usr/local/apache2/conf/httpd.conf

COPY --from=search /site/images.conf /usr/local/apache2/conf/extra/
COPY --from=search /site/output /usr/local/apache2/htdocs/

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
