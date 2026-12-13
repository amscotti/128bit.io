"""Lightweight YouTube embed plugin replacing pelican-liquid-tags."""

import re

from bs4 import BeautifulSoup
from pelican import signals

_RAW_RE = re.compile(
    r'\{%\s*youtube\s+([A-Za-z0-9_-]{6,32})(?:\s+\d+%?\s+\d+%?)?\s*%\}',
    re.IGNORECASE,
)


def _iframe_html(video_id: str) -> str:
    return (
        '<div class="video-embed">'
        f'<iframe src="https://www.youtube-nocookie.com/embed/{video_id}" '
        'title="YouTube video" '
        'loading="lazy" '
        'referrerpolicy="strict-origin-when-cross-origin" '
        'allow="accelerometer; autoplay; clipboard-write; encrypted-media; '
        'gyroscope; picture-in-picture" '
        'allowfullscreen></iframe>'
        '</div>'
    )


def replace_youtube_tags(instance) -> None:
    """Expand {% youtube ID [width height] %} tags into privacy-enhanced iframes."""
    content = getattr(instance, '_content', None)
    if not content or 'youtube' not in content.lower():
        return

    soup = BeautifulSoup(content, 'html.parser')
    changed = False
    for text in list(soup.find_all(string=_RAW_RE)):
        if text.find_parent(['pre', 'code', 'script', 'style']):
            continue
        embed = BeautifulSoup(
            _RAW_RE.sub(lambda match: _iframe_html(match.group(1)), str(text)),
            'html.parser',
        )
        parent = text.parent
        only_tag = parent and parent.name == 'p' and parent.get_text(strip=True) == text.strip()
        if only_tag:
            parent.replace_with(embed)
        else:
            text.replace_with(embed)
        changed = True
    if changed:
        instance._content = str(soup)


def register() -> None:
    signals.content_object_init.connect(replace_youtube_tags)
