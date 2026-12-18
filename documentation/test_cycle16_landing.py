"""Cycle 16 regression: flat layout, meaningful links, real status and REPL controls."""
import importlib.util
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.all = []

    def handle_starttag(self, tag, attrs):
        self.all.append((tag, dict(attrs)))


class LandingStructureTests(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.tags = Elements()
        self.tags.feed(self.html)

    def nodes(self, name, predicate=lambda a: True):
        return [attrs for tag, attrs in self.tags.all if tag == name and predicate(attrs)]

    def test_original_sigma_hero_remains_present(self):
        self.assertEqual(len(self.nodes('section', lambda a: a.get('id') == 'overview')), 1)
        self.assertIn('Types close to the metal.', self.html)
        self.assertIn('id="sigma-stage"', self.html)
        self.assertIn('id="core-line-count"', self.html)

    def test_destinations_are_real_local_links(self):
        paths = self.nodes('a', lambda a: 'landing-path' in a.get('class', '').split())
        self.assertEqual(len(paths), 6)
        self.assertEqual(len({a['href'] for a in paths}), 6)
        for anchor in paths:
            with self.subTest(destination=anchor['href']):
                self.assertTrue((ROOT / anchor['href']).is_file())
        self.assertEqual(paths[0].get('aria-label'), 'Open GNU Info')

    def test_no_box_components_exist_below_the_hero(self):
        rest = self.html.split('<section class="landing-section landing-orbit"', 1)[1]
        for class_name in ('dashboard-card', 'syntax-card', 'surface-card', 'portal-command-card'):
            self.assertNotIn(f'class="{class_name}', rest)
        self.assertIn('landing-section landing-deep', rest)
        css = (ROOT / 'landing-fluid.css').read_text(encoding='utf-8')
        self.assertIn('border: 0;', css)
        self.assertIn('prefers-reduced-motion', css)

    def test_icons_have_local_vector_definitions(self):
        icons = re.findall(r'data-monad-icon="([\w-]+)"', self.html)
        self.assertGreaterEqual(len(icons), 25)
        js = (ROOT / 'monad-icons.js').read_text(encoding='utf-8')
        for name in set(icons):
            with self.subTest(icon=name):
                self.assertIn(f'    {name}:[', js)


@unittest.skipUnless(shutil.which('node'), 'Node.js needed for standalone JavaScript contracts')
class LandingJavaScriptTests(unittest.TestCase):
    def test_new_modules_have_valid_syntax(self):
        for module in ('landing-interactions.js', 'monad-icons.js'):
            with self.subTest(module=module):
                process = subprocess.run(['node', '--check', str(ROOT / module)],
                                         text=True, capture_output=True, timeout=15)
                self.assertEqual(process.returncode, 0, process.stderr)


if __name__ == '__main__':
    unittest.main()
