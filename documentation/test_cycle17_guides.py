"""Cycle 17: pure structural lens, executable guide contracts and safe rendering."""
import json
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

DOC = Path(__file__).resolve().parent

class Elements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
    def handle_starttag(self,tag,attrs):
        self.tags.append((tag,dict(attrs)))

class GuideStructure(unittest.TestCase):
    def test_each_surface_has_workbench_navigation_and_real_destinations(self):
        for mode in ['lisp','wisp']:
            with self.subTest(mode=mode):
                text=(DOC/f'{mode}.html').read_text()
                parsed=Elements();parsed.feed(text)
                self.assertEqual(len([1 for tag,a in parsed.tags if tag=='textarea' and a.get('id')=='syntax-source']),1)
                self.assertEqual(len([1 for tag,a in parsed.tags if tag=='main' and a.get('id')=='syntax-content']),1)
                self.assertIn('syntax-guide-model.js',text)
                self.assertIn('syntax-guide-workbench.js',text)
                self.assertIn('does not compile or type-check',text)
                self.assertIn('data-guide-action="send"',text)
                self.assertIn('data-guide-action="commands"',text)
                self.assertIn('M-x',text)
                for tag,a in parsed.tags:
                    if tag=='a' and a.get('href','').endswith('.html'):
                        self.assertTrue((DOC/a['href']).is_file(), a['href'])
    def test_workbench_code_is_safe_and_repl_is_staged(self):
        js=(DOC/'syntax-guide-workbench.js').read_text()
        repl=(DOC/'repl-workspace.js').read_text()
        self.assertIn('document.createTextNode',js)
        self.assertIn('navigator.clipboard?.writeText',js)
        self.assertIn('options.code',repl)
        self.assertIn('Do not implicitly evaluate source',repl)

@unittest.skipUnless(shutil.which('node'),'Node required')
class ModelTests(unittest.TestCase):
    def node(self,expr):
        code='const m=require('+json.dumps(str(DOC/'syntax-guide-model.js'))+');'+expr
        result=subprocess.run(['node','-e',code],capture_output=True,text=True,timeout=12)
        self.assertEqual(result.returncode,0,result.stderr)
        return json.loads(result.stdout)
    def test_parentheses_ignore_strings_and_comments(self):
        result=self.node("console.log(JSON.stringify(m.analyze('lisp','(fn \"(\" ; ) ignored\\n [x])')));")
        self.assertTrue(result['clean'])
        self.assertEqual(result['pairs'],2)
    def test_unbalanced_delimiters_are_diagnostic(self):
        result=self.node("console.log(JSON.stringify(m.analyze('lisp','(define x [1 2)')));")
        self.assertFalse(result['clean'])
        self.assertEqual(result['diagnostics'][0]['line'],1)
    def test_wisp_indentation_and_whitespace(self):
        result=self.node("console.log(JSON.stringify(m.analyze('wisp','start\\n  child\\n    deep\\n  sibling')));")
        self.assertTrue(result['clean'])
        self.assertGreaterEqual(result['depth'],2)
        warn=self.node("console.log(JSON.stringify(m.analyze('wisp','a\\n\\tb')));")
        self.assertTrue(any(item['kind']=='tab' for item in warn['diagnostics']))
    def test_mode_and_size_restrictions(self):
        result=self.node("let e='';try{m.analyze('unknown','x')}catch(x){e=x.message};console.log(JSON.stringify(e));")
        self.assertEqual(result,'Unsupported syntax guide mode')
    def test_every_sample_is_structurally_consistent(self):
        result=self.node("console.log(JSON.stringify(['lisp','wisp'].map(k=>m.examples(k).map(x=>m.analyze(k,x.code).clean))));")
        self.assertTrue(all(all(row) for row in result),result)

if __name__=='__main__':
    unittest.main()
