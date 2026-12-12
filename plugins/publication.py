"""Keep draft previews local and align the sitemap with the tag template."""

import re

from pelican import signals
from pelican.urlwrappers import Category


def prepare_drafts(generator):
    settings = generator.settings
    for drafts in (generator.drafts, generator.drafts_translations):
        if not settings['PREVIEW_DRAFTS']:
            # Also omit legacy drafts with explicit Save_as metadata.
            drafts.clear()
            continue
        for draft in drafts:
            # Pelican 4.12 reads draft.category even with category pages disabled.
            if not hasattr(draft, 'category'):
                draft.category = Category(settings['DEFAULT_CATEGORY'], settings)


def exclude_thin_tags(generator):
    settings = generator.settings
    sitemap = settings['SITEMAP']
    thin_tags = [
        re.escape(tag.url) for tag, articles in generator.tags.items()
        if len(articles) < settings['MIN_INDEXED_TAG_POSTS']
    ]
    if thin_tags:
        pattern = '^(' + '|'.join(thin_tags) + ')$'
        settings['SITEMAP'] = {**sitemap, 'exclude': [*sitemap['exclude'], pattern]}


def register():
    signals.article_generator_pretaxonomy.connect(prepare_drafts)
    signals.article_generator_finalized.connect(exclude_thin_tags)
