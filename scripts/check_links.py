"""Fail when a built page has a broken internal link or a missing local file.

Local files are images, stylesheets (including fingerprinted theme CSS and
feed.css referenced from a built XSL file), and scripts (including
fingerprinted theme JS). Does not request external URLs.

    CONTEXT=production uv run pelican content -s publishconf.py
    uv run python scripts/check_links.py
"""

from __future__ import annotations

import argparse
import sys
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = frozenset({'pagefind'})
SKIP_SCHEMES = frozenset({'about', 'blob', 'data', 'javascript', 'mailto', 'sms', 'tel'})
HTML_SUFFIXES = frozenset({'.html', '.htm'})
ICON_RELS = frozenset({
    'apple-touch-icon',
    'apple-touch-icon-precomposed',
    'icon',
    'image_src',
    'mask-icon',
})
META_IMAGES = frozenset({
    'og:image',
    'og:image:url',
    'twitter:image',
    'twitter:image:src',
})


@dataclass(frozen=True)
class Issue:
    source: Path
    line: int | None
    message: str

    def format(self, root: Path) -> str:
        try:
            location = self.source.relative_to(root).as_posix()
        except ValueError:
            location = self.source.as_posix()
        if self.line:
            return f'{location}:{self.line}: {self.message}'
        return f'{location}: {self.message}'


@dataclass(frozen=True)
class Report:
    issues: tuple[Issue, ...]
    pages: int
    links: int
    images: int
    stylesheets: int
    scripts: int


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            'Fail if built HTML has a broken internal link or a missing local image, '
            'stylesheet, or script.'
        ),
        epilog=(
            'Local run: CONTEXT=production uv run pelican content -s publishconf.py && '
            'uv run python scripts/check_links.py'
        ),
    )
    parser.add_argument(
        'output',
        nargs='?',
        type=Path,
        help='Pelican output directory (default: ./output)',
    )
    parser.add_argument(
        '--self-test',
        action='store_true',
        help='Run fixture checks that must pass and fail, then exit',
    )
    args = parser.parse_args(argv)
    if args.self_test:
        return run_self_test()

    output = (args.output or (ROOT / 'output')).resolve()
    if not output.is_dir():
        print(f'Build output not found: {output}', file=sys.stderr)
        print(
            'Build first: CONTEXT=production uv run pelican content -s publishconf.py',
            file=sys.stderr,
        )
        return 1

    report = scan(output)
    for issue in report.issues:
        print(issue.format(ROOT))
    print(
        f'Checked {report.pages} pages, {report.links} internal links, '
        f'{report.images} local images, {report.stylesheets} stylesheets, '
        f'{report.scripts} scripts.'
    )
    if report.issues:
        print(f'{len(report.issues)} problem(s).')
        return 1
    return 0


def scan(output: Path) -> Report:
    pages = _html_files(output)
    origin = _discover_origin(output, pages)
    rules = _load_redirects(output)
    issues: list[Issue] = []
    seen: set[tuple[Path, int | None, str]] = set()
    anchors: dict[Path, set[str]] = {}
    link_count = 0
    image_count = 0
    stylesheet_count = 0
    script_count = 0

    for page in pages:
        try:
            text = page.read_text(encoding='utf-8')
        except UnicodeError as exc:
            _add(issues, seen, page, None, f'could not read page as UTF-8: {exc}')
            continue
        soup = _parse(text, xml=page.suffix.lower() == '.xsl')
        anchors[page.resolve()] = _anchors(soup)
        base = _page_base(output, page, origin)
        is_html = page.suffix.lower() in HTML_SUFFIXES
        references = _references(soup) if is_html else _asset_references(soup)
        for kind, tag, url in references:
            target = _internal_target(url, base, origin)
            if target is None:
                continue
            path, fragment = target
            if kind == 'link':
                link_count += 1
                _check_link(
                    output, rules, origin, anchors, issues, seen, page, tag, url, path, fragment
                )
            elif kind == 'image':
                image_count += 1
                _check_file(
                    output, rules, origin, issues, seen, page, tag, url, path, 'missing local image'
                )
            elif kind == 'stylesheet':
                stylesheet_count += 1
                _check_file(
                    output,
                    rules,
                    origin,
                    issues,
                    seen,
                    page,
                    tag,
                    url,
                    path,
                    'missing local stylesheet',
                )
            else:
                script_count += 1
                _check_file(
                    output,
                    rules,
                    origin,
                    issues,
                    seen,
                    page,
                    tag,
                    url,
                    path,
                    'missing local script',
                )

    return Report(
        tuple(issues), len(pages), link_count, image_count, stylesheet_count, script_count
    )


def _html_files(output: Path) -> list[Path]:
    files: list[Path] = []
    for pattern in ('*.html', '*.htm', '*.xsl'):
        for path in output.rglob(pattern):
            if not path.is_file():
                continue
            if SKIP_DIRS.intersection(path.relative_to(output).parts):
                continue
            files.append(path)
    return sorted(set(files))


def _discover_origin(output: Path, pages: list[Path]) -> str:
    ordered = sorted(pages, key=lambda path: (path != output / 'index.html', path.as_posix()))
    for page in ordered:
        try:
            soup = BeautifulSoup(page.read_text(encoding='utf-8'), 'html.parser')
        except UnicodeError:
            continue
        origin = _origin_from(soup)
        if origin:
            return origin
    return ''


def _parse(text: str, *, xml: bool) -> BeautifulSoup:
    if not xml:
        return BeautifulSoup(text, 'html.parser')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', XMLParsedAsHTMLWarning)
        return BeautifulSoup(text, 'html.parser')


def _origin_from(soup: BeautifulSoup) -> str:
    link = soup.find('link', rel='canonical')
    if not isinstance(link, Tag):
        return ''
    href = link.get('href')
    if not href:
        return ''
    parsed = urlparse(str(href).strip())
    if parsed.scheme in ('http', 'https') and parsed.netloc:
        return f'{parsed.scheme}://{parsed.netloc}'
    return ''


def _load_redirects(output: Path) -> dict[str, str]:
    path = output / '_redirects'
    if not path.is_file():
        return {}
    rules: dict[str, str] = {}
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        status = parts[2].rstrip('!') if len(parts) > 2 else '301'
        if status in {'404', '410'}:
            continue
        source = unquote(parts[0])
        if not source.startswith('/'):
            source = f'/{source}'
        rules[source] = parts[1]
    return rules


def _page_base(output: Path, page: Path, origin: str) -> str:
    rel = page.resolve().relative_to(output.resolve()).as_posix()
    return f'{origin.rstrip("/")}/{rel}'


def _asset_references(soup: BeautifulSoup) -> Iterator[tuple[str, Tag, str]]:
    for tag in soup.find_all('link', href=True):
        if 'stylesheet' in _rel_values(tag):
            yield 'stylesheet', tag, str(tag['href'])
    for tag in soup.find_all('script', src=True):
        yield 'script', tag, str(tag['src'])


def _references(soup: BeautifulSoup) -> Iterator[tuple[str, Tag, str]]:
    for tag in soup.find_all('a', href=True):
        yield 'link', tag, str(tag['href'])
    for tag in soup.find_all('area', href=True):
        yield 'link', tag, str(tag['href'])
    for tag in soup.find_all('img'):
        yield from _image_attrs(tag, 'src', 'srcset')
    for tag in soup.find_all('source'):
        if _is_image_source(tag):
            yield from _image_attrs(tag, 'src', 'srcset')
    for tag in soup.find_all('input'):
        if str(tag.get('type', '')).lower() == 'image':
            yield from _image_attrs(tag, 'src')
    for tag in soup.find_all(poster=True):
        yield 'image', tag, str(tag['poster'])
    for tag in soup.find_all('link', href=True):
        rels = _rel_values(tag)
        if 'stylesheet' in rels:
            yield 'stylesheet', tag, str(tag['href'])
        elif ICON_RELS.intersection(rels):
            yield 'image', tag, str(tag['href'])
    for tag in soup.find_all('script', src=True):
        yield 'script', tag, str(tag['src'])
    for tag in soup.find_all('meta'):
        key = str(tag.get('property') or tag.get('name') or '').lower()
        content = tag.get('content')
        if key in META_IMAGES and content:
            yield 'image', tag, str(content)


def _image_attrs(tag: Tag, *names: str) -> Iterator[tuple[str, Tag, str]]:
    for name in names:
        value = tag.get(name)
        if not value:
            continue
        if name == 'srcset':
            for url in _srcset_urls(str(value)):
                yield 'image', tag, url
        else:
            yield 'image', tag, str(value)


def _srcset_urls(value: str) -> list[str]:
    urls: list[str] = []
    for part in value.split(','):
        piece = part.strip()
        if piece:
            urls.append(piece.split()[0])
    return urls


def _is_image_source(tag: Tag) -> bool:
    parent = tag.parent
    if isinstance(parent, Tag) and parent.name == 'picture':
        return True
    media_type = str(tag.get('type') or '').lower()
    return media_type.startswith('image/')


def _rel_values(tag: Tag) -> set[str]:
    rel = tag.get('rel') or []
    if isinstance(rel, str):
        rel = rel.split()
    return {str(item).lower() for item in rel}


def _internal_target(url: str, base: str, origin: str) -> tuple[str, str] | None:
    raw = url.strip()
    parsed = urlparse(urljoin(base, raw))
    scheme = parsed.scheme.lower()
    if scheme in SKIP_SCHEMES:
        return None
    if scheme in ('http', 'https'):
        if not origin or parsed.netloc.lower() != urlparse(origin).netloc.lower():
            return None
    elif scheme:
        return None
    path = unquote(parsed.path or '/')
    if not path.startswith('/'):
        path = f'/{path}'
    return path, unquote(parsed.fragment)


def _check_link(
    output: Path,
    rules: dict[str, str],
    origin: str,
    anchors: dict[Path, set[str]],
    issues: list[Issue],
    seen: set[tuple[Path, int | None, str]],
    page: Path,
    tag: Tag,
    url: str,
    path: str,
    fragment: str,
) -> None:
    found = _follow(output, rules, origin, path, allow_index=True)
    if found is None:
        _add(issues, seen, page, _line(tag), f'broken internal link: {url.strip()}')
        return
    if found is EXTERNAL or not fragment:
        return
    if found.suffix.lower() not in HTML_SUFFIXES:
        return
    if fragment not in _anchors_for(found, anchors):
        _add(issues, seen, page, _line(tag), f'broken internal link: {url.strip()}')


def _check_file(
    output: Path,
    rules: dict[str, str],
    origin: str,
    issues: list[Issue],
    seen: set[tuple[Path, int | None, str]],
    page: Path,
    tag: Tag,
    url: str,
    path: str,
    label: str,
) -> None:
    if not url.strip():
        _add(issues, seen, page, _line(tag), f'{label}: (empty path)')
        return
    found = _follow(output, rules, origin, path, allow_index=False)
    if found is None or found is EXTERNAL:
        _add(issues, seen, page, _line(tag), f'{label}: {url.strip()}')


def _follow(
    output: Path,
    rules: dict[str, str],
    origin: str,
    path: str,
    *,
    allow_index: bool,
):
    origin_host = urlparse(origin).netloc.lower() if origin else ''
    seen: set[str] = set()
    current = path
    for _ in range(10):
        if current in seen:
            return None
        seen.add(current)
        found = _locate(output, current, allow_index=allow_index)
        if found is not None:
            return found
        target = rules.get(current)
        if target is None:
            return None
        parsed = urlparse(target)
        if parsed.scheme in ('http', 'https'):
            if origin_host and parsed.netloc.lower() == origin_host:
                current = unquote(parsed.path or '/')
                if not current.startswith('/'):
                    current = f'/{current}'
                continue
            return EXTERNAL
        if parsed.scheme:
            return None
        current = unquote(parsed.path or '/')
        if not current.startswith('/'):
            current = f'/{current}'
    return None


EXTERNAL = object()


def _locate(output: Path, url_path: str, *, allow_index: bool) -> Path | None:
    rel = unquote(url_path).lstrip('/')
    root = output.resolve()
    candidate = (root / rel).resolve()
    if not _is_inside(root, candidate):
        return None
    if candidate.is_file():
        return candidate
    if not allow_index:
        return None
    index = candidate / 'index.html'
    if index.is_file() and _is_inside(root, index.resolve()):
        return index
    return None


def _is_inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    return True


def _anchors(soup: BeautifulSoup) -> set[str]:
    found: set[str] = set()
    for tag in soup.find_all(True):
        if not isinstance(tag, Tag):
            continue
        tag_id = tag.get('id')
        if tag_id:
            found.add(str(tag_id))
        if tag.name == 'a' and tag.get('name'):
            found.add(str(tag.get('name')))
    return found


def _anchors_for(path: Path, cache: dict[Path, set[str]]) -> set[str]:
    resolved = path.resolve()
    cached = cache.get(resolved)
    if cached is not None:
        return cached
    soup = BeautifulSoup(path.read_text(encoding='utf-8'), 'html.parser')
    found = _anchors(soup)
    cache[resolved] = found
    return found


def _line(tag: Tag) -> int | None:
    line = getattr(tag, 'sourceline', None)
    return line if isinstance(line, int) else None


def _add(
    issues: list[Issue],
    seen: set[tuple[Path, int | None, str]],
    source: Path,
    line: int | None,
    message: str,
) -> None:
    key = (source.resolve(), line, message)
    if key in seen:
        return
    seen.add(key)
    issues.append(Issue(source, line, message))


def run_self_test() -> int:
    failures: list[str] = []

    def case(name: str, build, expected: list[str]) -> None:
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            build(output)
            messages = [issue.message for issue in scan(output).issues]
            if sorted(messages) != sorted(expected):
                failures.append(f'{name}: got {messages!r}')

    def good(output: Path) -> None:
        posts = output / 'posts' / 'ok'
        posts.mkdir(parents=True)
        (posts / 'index.html').write_text(
            '<!DOCTYPE html><html><body><h2 id="here">Here</h2></body></html>',
            encoding='utf-8',
        )
        images = output / 'images'
        images.mkdir()
        (images / 'pic.png').write_bytes(b'png')
        css_dir = output / 'theme' / 'css'
        js_dir = output / 'theme' / 'js'
        css_dir.mkdir(parents=True)
        js_dir.mkdir(parents=True)
        (css_dir / 'main.abc12345.css').write_text('body{}', encoding='utf-8')
        (js_dir / 'terminal.abc12345.js').write_text('// ok', encoding='utf-8')
        (output / 'feed.css').write_text('body{}', encoding='utf-8')
        (output / 'feed.xsl').write_text(
            """<?xml version="1.0" encoding="utf-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:template match="/">
    <html><head><link rel="stylesheet" href="/feed.css"/></head></html>
  </xsl:template>
</xsl:stylesheet>
""",
            encoding='utf-8',
        )
        (output / '_redirects').write_text(
            '/images/old.png /images/pic.png 301\n',
            encoding='utf-8',
        )
        (output / 'index.html').write_text(
            """<!DOCTYPE html>
<html><head>
<link rel="canonical" href="https://128bit.io/">
<meta property="og:image" content="https://128bit.io/images/pic.png">
<link rel="icon" href="/images/pic.png">
<link rel="stylesheet" href="/theme/css/main.abc12345.css">
<link rel="stylesheet" href="https://cdn.example/remote.css">
<script src="/theme/js/terminal.abc12345.js" defer></script>
<script src="https://cdn.example/remote.js"></script>
</head><body>
<a href="/">home</a>
<a href="/posts/ok/">ok</a>
<a href="posts/ok/#here">rel</a>
<a href="https://128bit.io/posts/ok/">abs</a>
<a href="https://example.com/missing">ext</a>
<a href="mailto:a@b.c">mail</a>
<img src="/images/pic.png" srcset="/images/pic.png 1x, https://cdn.example/a.png 2x">
<img src="/images/old.png" alt="redirected">
<img src="https://cdn.example/ext.png" alt="external">
<picture><source srcset="/images/pic.png"></picture>
</body></html>
""",
            encoding='utf-8',
        )

    def bad(output: Path) -> None:
        posts = output / 'posts' / 'ok'
        posts.mkdir(parents=True)
        (posts / 'index.html').write_text(
            '<!DOCTYPE html><html><body><h2 id="here">Here</h2></body></html>',
            encoding='utf-8',
        )
        (output / 'index.html').write_text(
            """<!DOCTYPE html>
<html><head>
<link rel="canonical" href="https://128bit.io/">
<meta property="og:image" content="/images/og-missing.png">
<link rel="stylesheet" href="/theme/css/missing.css">
<script src="/theme/js/missing.js"></script>
</head><body>
<a href="/missing/">missing page</a>
<a href="/posts/ok/#gone">missing fragment</a>
<a href="https://example.com/also-missing">external</a>
<img src="/images/nope.png" alt="missing">
<img src="/posts/ok/" alt="not a file">
<img src="https://cdn.example/ext.png" alt="external">
</body></html>
""",
            encoding='utf-8',
        )
        (output / 'feed.xsl').write_text(
            """<?xml version="1.0" encoding="utf-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:template match="/">
    <html><head><link rel="stylesheet" href="/feed.css"/></head></html>
  </xsl:template>
</xsl:stylesheet>
""",
            encoding='utf-8',
        )

    case('valid site', good, [])
    case(
        'broken site',
        bad,
        [
            'broken internal link: /missing/',
            'broken internal link: /posts/ok/#gone',
            'missing local image: /images/nope.png',
            'missing local image: /images/og-missing.png',
            'missing local image: /posts/ok/',
            'missing local script: /theme/js/missing.js',
            'missing local stylesheet: /feed.css',
            'missing local stylesheet: /theme/css/missing.css',
        ],
    )
    if failures:
        print('\n'.join(failures), file=sys.stderr)
        return 1
    print('Self-test passed (2 cases).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
