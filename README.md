# 128bit.io

Source code for [https://128bit.io](https://128bit.io).

## Tech Stack

- **Static Site Generator:** [Pelican](https://getpelican.com/) (Python 3.14)
- **Dependency Management:** [uv](https://github.com/astral-sh/uv)
- **Theme:** Custom "minimal128" terminal aesthetic
- **Search:** Pagefind (Node.js 24 and npm for production builds)
- **Deployment:** Netlify or Docker/Apache

## Local Development

To run the development server with auto-reload and live listening:

```bash
uv sync --locked
uv run pelican --autoreload --listen
```

Open `http://127.0.0.1:8000`. Development builds omit search and the Atom feed.

## Writing a post

```bash
uv run python scripts/new_post.py "My Post" --tags "Python, Systems" --summary "A short description." --draft
```

Edit `content/posts/my-post.md` and preview `/drafts/my-post.html`. Remove
`Status: draft` to publish at `/posts/my-post/`. Production builds exclude
drafts, including from search. Keep existing `URL` and `Save_as` metadata
when updating older articles.

## Building for Production

Generate `output/`, then index it. Rebuild the index after each Pelican build.

```bash
uv run pelican content -s publishconf.py
npx --yes pagefind@1.6.0 --site output
```

Check that built pages do not contain broken internal links or missing local images, stylesheets, or scripts. The checker reads `output/` (including `feed.xsl`) and does not request external URLs:

```bash
CONTEXT=production uv run pelican content -s publishconf.py
uv run python scripts/check_links.py
```

For a local production preview, set `RELATIVE_URLS=1` and
`SITEURL=http://127.0.0.1:8000` on the Pelican command, then run
`uv run python -m http.server 8000 --bind 127.0.0.1 --directory output`.

With [just](https://just.systems/) installed, use `just dev`, `just build`,
`just new "My Post" --draft`, `just prod` (also `just search`), or `just check`.
The last command runs the linters, JavaScript syntax check, publication test,
link check, and full production build. Run the test alone with `uv run python scripts/test_publication.py`.

## Docker

```bash
docker build -t 128bit .
docker run --rm -p 8080:80 128bit
```

Navigation and assets stay on the serving host. Pass `--build-arg SITEURL=https://example.org`
to change the public URL for canonical links, the feed, and sitemap. Netlify
and Apache share the image redirect list in `content/extra/_redirects`.