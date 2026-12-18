import unittest
from pathlib import Path

DOC = Path(__file__).resolve().parent

class Cycle13DashboardUiTests(unittest.TestCase):
    def test_homepage_contains_dashboard_and_syntax_guides(self):
        index = (DOC / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="dashboard"', index)
        self.assertIn('Open GNU Info', index)
        self.assertIn('lisp.html', index)
        self.assertIn('wisp.html', index)
        self.assertIn('Host REPL', index)

    def test_lisp_and_wisp_pages_exist(self):
        for name in ['lisp.html', 'wisp.html']:
            text = (DOC / name).read_text(encoding='utf-8')
            self.assertIn('href="index.html"', text)
            self.assertIn('data-guide-action="send"', text)

if __name__ == '__main__':
    unittest.main()
