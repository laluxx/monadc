"""Landing regression: Cycle 15 destinations persist after the Cycle 16 refactor."""
import unittest
from pathlib import Path

DOC = Path(__file__).resolve().parent


class LandingContinuityTests(unittest.TestCase):
    def test_capabilities_remain_in_the_landing_document(self):
        html = (DOC / 'index.html').read_text(encoding='utf-8')
        for text in ('dashboard-constellation', 'build-kickers',
                     'syntax-ribbon', 'surface-lede',
                     'data-repl-launch="host"', 'data-repl-launch="core"',
                     'data-repl-launch="wisp"'):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_legacy_cards_are_replaced_with_a_scoped_layout(self):
        html = (DOC / 'index.html').read_text(encoding='utf-8')
        css = (DOC / 'landing-fluid.css').read_text(encoding='utf-8')
        self.assertIn('landing-paths', html)
        self.assertIn('landing-syntax-stream', html)
        for unused in ('dashboard-card', 'surface-card', 'syntax-card', 'portal-command-card'):
            self.assertNotIn(f'class="{unused}', html)
        self.assertIn('.landing-deep-links', css)
        self.assertIn('.landing-command-stream', css)
        self.assertNotIn('Cycle 15 — typographic, low-rectangle homepage', (DOC / 'portal.css').read_text())


if __name__ == '__main__':
    unittest.main()
