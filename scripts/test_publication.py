"""Exercise the real post scaffold and both builds without touching the blog."""

import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]


class PublicationTest(unittest.TestCase):
    def test_preview_and_publish(self):
        with TemporaryDirectory() as tmp:
            site = Path(tmp)
            scaffold = site / 'scripts/new_post.py'
            scaffold.parent.mkdir()
            shutil.copyfile(ROOT / 'scripts/new_post.py', scaffold)
            content = site / 'content'
            output = site / 'output'
            title = 'A "quoted" title'
            for args in ([title, '--tags', 'Solo'], ['Preview only', '--draft']):
                subprocess.run([sys.executable, scaffold, *args], check=True)

            post = content / 'posts/a-quoted-title.md'
            with post.open('a') as body:
                body.write('\n![Example]({static}/images/example.png)\n\n')
                body.write('{% youtube abc12345678 %}\n\n')
                body.write('```text\n{% youtube abc12345678 %}\n```\n')
            (content / 'images').mkdir()
            shutil.copy(ROOT / 'content/extra/favicon-16x16.png', content / 'images/example.png')

            def build(config):
                subprocess.run(
                    [sys.executable, '-m', 'pelican', content, '-s', config, '-o', output],
                    cwd=ROOT,
                    env={**os.environ, 'CONTEXT': 'production', 'SITEURL': 'https://example.org'},
                    check=True,
                )

            build('pelicanconf.py')
            draft = output / 'drafts/preview-only.html'
            preview = BeautifulSoup(draft.read_text(), 'html.parser')
            self.assertIsNone(preview.select_one('[data-pagefind-body], .md-raw-link'))
            self.assertIsNone(preview.select_one('[data-search-open], a[href$="index.xml"]'))

            build('publishconf.py')
            self.assertFalse(draft.exists())
            self.assertFalse((output / 'og/preview-only.png').exists())
            for path in ('index.xml', 'sitemap.xml', 'llms.txt', 'index.html'):
                self.assertNotIn('preview-only', (output / path).read_text())
            page = output / 'posts/a-quoted-title'
            article = BeautifulSoup((page / 'index.html').read_text(), 'html.parser')
            self.assertIsNotNone(article.select_one('.video-embed iframe'))
            sample = article.select_one('code').get_text().strip()
            self.assertEqual(sample, '{% youtube abc12345678 %}')
            self.assertIsNotNone(article.select_one('[data-pagefind-body]'))
            self.assertEqual(article.select_one('[property="og:title"]')['content'], title)
            self.assertIn(title, article.select_one('[name="description"]')['content'])
            mirror = (page / 'index.md').read_text()
            self.assertIn('https://example.org/images/example.png', mirror)
            self.assertIn('https://www.youtube.com/watch?v=abc12345678', mirror)
            sitemap = ElementTree.parse(output / 'sitemap.xml')
            urls = [loc.text for loc in sitemap.findall('.//{*}loc')]
            self.assertIn('https://example.org/posts/a-quoted-title/', urls)
            self.assertNotIn('https://example.org/tags/solo/', urls)


if __name__ == '__main__':
    unittest.main()
