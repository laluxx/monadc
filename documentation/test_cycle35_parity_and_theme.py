"""Cycle 35: Agda structure, genuine links, safe content claims, theme contract."""
import importlib.util
import json
from pathlib import Path
import re
import unittest
from documentation.verify_agda_parity import audit,resolve_local,AGDA_GROUPS

DOCS=Path(__file__).resolve().parent

class Cycle35Checks(unittest.TestCase):
 def test_canonical_agda_hierarchy_plus_monad_extensions(self):
  r=audit()
  self.assertTrue(r['structure_parity'])
  self.assertEqual(r['canonical_agda_chapters'],76)
  self.assertEqual(r['listed_pages'],81)
  self.assertEqual(r['local_monad_extensions'],5)
  self.assertEqual(len(r['missing_pages']),0)

 def test_prose_is_not_mislabeled_as_copied_upstream(self):
  r=audit()
  if r['imported_pages']==0:
   self.assertFalse(r['content_parity'])
   self.assertGreater(r['scaffold_pages'],20)
  self.assertTrue(r['has_agda_license'])

 def test_all_internal_hyperlinks_and_crossref_targets_are_real(self):
  r=audit()
  self.assertGreater(r['checked_internal_links'],100)
  self.assertEqual(r['broken_links'],[])
  src=(DOCS/'src/features/manual/manual-crossrefs.ts').read_text()
  targets=re.findall(r"\['[^']+','([^']+\.html)'\]",src)
  self.assertGreaterEqual(len(targets),25)
  for t in targets:
   with self.subTest(target=t):self.assertTrue((DOCS/'manual'/t).is_file())

 def test_unsafe_paths_are_never_accepted_in_audit(self):
  self.assertIsNone(resolve_local('language/abstract-definitions.html','../../secret.txt'))
  self.assertIsNone(resolve_local('index.html','javascript:alert(1)'))
  self.assertIsNone(resolve_local('index.html','https://outside.example/x.html'))
  self.assertIsNone(resolve_local('language/cubical.html','../language/rewriting.html'))

 def test_theme_uses_global_tokens_without_fixed_white_surfaces(self):
  css=(DOCS/'src/features/manual/manual-agda.css').read_text()
  new=(DOCS/'src/features/manual/manual-editorial.css').read_text()
  self.assertNotIn('background:#fff',css)
  self.assertNotIn('background:#f1f3ee',css)
  self.assertIn('--manual-page:var(--ui-paper)',css)
  self.assertIn('background:var(--ui-wash)',new)
  self.assertIn('ManualThemePicker',(DOCS/'src/features/manual/ManualApp.tsx').read_text())
  html=(DOCS/'reader.html').read_text()
  self.assertIn('<script src="themes.js"></script>',html)

 def test_crossrefs_do_not_touch_code_examples(self):
  src=(DOCS/'src/features/manual/manual-crossrefs.ts').read_text()
  self.assertIn("parent.closest('a,pre,code,kbd,samp",src)
  self.assertIn('text.parentNode?.replaceChild(fragment,text)',src)
  self.assertIn('manual-code-fold',(DOCS/'src/features/manual/manual-document.ts').read_text())

if __name__=='__main__':unittest.main()
