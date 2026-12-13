# 128bit.io task runner

default:
    @just --list

# Run Pelican dev server with autoreload
dev:
    uv run pelican --autoreload --listen

# Build development site
build:
    uv run pelican content -s pelicanconf.py

# Build production site and search index
prod:
    CONTEXT=production uv run pelican content -s publishconf.py
    npx --yes pagefind@1.6.0 --site output

# Rebuild the searchable site
search: prod

# Run linters and production build checks
check:
    uv run ruff check pelicanconf.py publishconf.py plugins scripts
    uv run djlint --lint theme/minimal128/templates/
    node --check theme/minimal128/static/js/terminal.js
    uv run python scripts/test_publication.py
    uv run python scripts/check_links.py --self-test
    just prod
    uv run python scripts/check_links.py

# Scaffold a new blog post (e.g. just new "My Post Title" --tags "Python, Systems")
[positional-arguments]
new title *args:
    uv run python scripts/new_post.py "$@"

# Build Docker image locally
docker:
    docker build -t 128bit .
