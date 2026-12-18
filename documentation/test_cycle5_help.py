"""Cycle 5: executable Emacs help and Org's native internal hyperlinks.

No client package installation, Wikimedia network, or compiler Core required.
"""
from __future__ import annotations

import json
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
import shutil
import subprocess
import unittest
from pathlib import Path

from documentation import org_contract, org_link_integrity, serve

ROOT = Path(__file__).resolve().parent


class OrgInternalReferenceTests(unittest.TestCase):
    def test_internal_headline_and_dedicated_targets(self):
        text = '''#+TITLE: Proofs
* First proof
:PROPERTIES:
:CUSTOM_ID: my-proof
:END:
See [[#my-proof][proof]], [[*First proof]], and <<lemma-target>> [[lemma-target][lemma]].
* Second
<<lemma-target>> and [[wiki:Dependent_type][Σ]].
'''
        model = org_contract.parse_org(text, 'documentation/proofs.org')
        self.assertEqual(model['headings'][0]['id'], 'my-proof')
        links = [unit['target'] for block in model['blocks'] for unit in block.get('inlines',[]) if unit['type']=='link']
        self.assertEqual(links,['#my-proof','*First proof','lemma-target','wiki:Dependent_type'])
        targets=[unit for block in model['blocks'] for unit in block.get('inlines',[]) if unit['type']=='target']
        self.assertEqual(len(targets),2)
        self.assertEqual(len({t['id'] for t in targets}),2)

    def test_markup_in_targets_remains_text_and_cannot_execute(self):
        parsed=org_contract.parse_org('* Safety\nText <<safe-target>> <script>alert(1)</script> [[javascript:alert(1)][unsafe]]')
        spans=parsed['blocks'][1]['inlines']
        self.assertEqual(spans[1]['type'],'target')
        self.assertTrue(spans[1]['id'].startswith('target-'))
        self.assertEqual(spans[-1]['target'],'javascript:alert(1)')


class OrgLinkAuditTests(unittest.TestCase):
    def test_audit_of_real_authored_docs(self):
        report=org_link_integrity.audit(ROOT)
        self.assertTrue(report['ok'],report['issues'])
        self.assertGreaterEqual(report['pages'],8)
        self.assertGreater(report['checked'],40)
        self.assertGreater(report['deferred'],10)

    def test_missing_internal_targets_and_bad_file_links_reported(self):
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch)
            (root/'sample.org').write_text('* Good\n[[#missing]] [[file:gone.org]] [[file:other.org::#absent]]')
            (root/'other.org').write_text('* Actual\n')
            result=org_link_integrity.audit(root)
            self.assertFalse(result['ok'])
            self.assertEqual({issue['kind'] for issue in result['issues']},
                {'missing-internal-target','missing-local-file','missing-org-anchor'})

    def test_live_read_only_http_audit_endpoint(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),serve.DocumentationHandler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/__api/org/audit',timeout=6) as result:
                body=json.load(result)
            self.assertTrue(body['ok'],body['issues'])
            self.assertGreaterEqual(body['pages'],8)
        finally:
            server.shutdown();server.server_close();thread.join(timeout=2)


@unittest.skipUnless(shutil.which('node'),'JavaScript tests need Node.js')
class EmacsRuntimeTests(unittest.TestCase):
    def run_node(self,script):
        result=subprocess.run(['node','-e',script],cwd=ROOT,capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        return result.stdout

    def test_prefix_keys_never_timeout_and_describe_key_is_non_destructive(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const keys=require('./emacs-keymap.js');
let count=0, result=null;
keys.registerMap('demo',[{key:'C-x 2',command:'split-window-below',description:'Split below.',run:()=>count++},
 {key:'C-x 3',command:'split-window-right',description:'Split right.',run:()=>count++}],{active:true});
function e(key,mod={}) {return {key,ctrlKey:!!mod.ctrl,altKey:!!mod.alt,metaKey:false,shiftKey:false,
 preventDefault(){this.defaultPrevented=true;},stopImmediatePropagation(){},target:{closest(){return false;}}};}
assert.equal(keys.handleKey(e('x',{ctrl:true})),true);
assert.equal(keys.handleKey(e('Control')),false);
assert.equal(keys.pendingSequence(),'C-x');
assert.equal(keys.prefixBindings('C-x').length,2);
assert.equal(keys.handleKey(e('2')),true);
assert.equal(count,1);
keys.captureSequence((key,entry)=>result=[key,entry.command]);
assert.equal(keys.handleKey(e('x',{ctrl:true})),true);
assert.equal(keys.handleKey(e('3')),true);
assert.deepEqual(result,['C-x 3','split-window-right']);
assert.equal(count,1,'describing a key must not execute the command');
assert.deepEqual(keys.whereIs('split-window-below'),['C-x 2']);
assert.equal(keys.recentKeys().at(-1).command,'describe-key');
keys.captureSequence(()=>{throw Error('cancelled capture invoked');});
assert.equal(keys.handleKey(e('g',{ctrl:true})),true);
assert.equal(keys.handleKey(e('2')),false);
''')

    def test_effective_keymap_shadowing_and_command_registry(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const keys=require('./emacs-keymap.js');
let result=[];
keys.registerMap('global',[{key:'C-v',command:'scroll-up-command',description:'global',run:()=>result.push('global')}],{extend:true});
keys.registerMap('info',[{key:'C-v',command:'Info-scroll-up',description:'info',run:()=>result.push('info')}],{active:true});
assert.equal(keys.describe('C-v').command,'Info-scroll-up');
assert.deepEqual(keys.whereIs('scroll-up-command'),[]);
assert.deepEqual(keys.whereIs('Info-scroll-up'),['C-v']);
assert.ok(keys.effectiveBindings().every(x=>typeof x.run==='function'));
assert.equal(keys.execute('C-v'),true);
keys.setActive('global');
assert.equal(keys.execute('C-v'),true);
assert.deepEqual(result,['info','global']);
''')

    def test_help_commands_registered_as_executable_not_fake_entries(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const keys=require('./emacs-keymap.js');
global.MonadEmacsKeys=keys;
const help=require('./emacs-help.js');help.install();
for(const command of ['describe-key','describe-key-briefly','describe-bindings','describe-mode',
  'where-is','apropos-command','describe-function','describe-command','view-lossage','help-for-help','info']) {
 const item=keys.commandInfo(command);assert.ok(item,command);assert.equal(typeof item.run,'function',command);
 assert.ok(item.keys.length,command);
}
assert.equal(keys.describe('C-h k').command,'describe-key');
assert.equal(keys.describe('C-h b').command,'describe-bindings');
assert.equal(keys.describe('C-h w').command,'where-is');
''')


    def test_complete_browser_javascript_syntax_including_theme_engine(self):
        for path in ROOT.glob('*.js'):
            with self.subTest(file=path.name):
                result=subprocess.run(['node','--check',str(path)],capture_output=True,text=True,timeout=6)
                self.assertEqual(result.returncode,0,result.stderr)

    def test_relative_org_source_references_remain_clickable(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const org=require('./org-surface.js');
assert.deepEqual(org.resolveLink('file:vendor/katex/LICENSE','documentation/type-notation.org'),
  {type:'source',value:'documentation/vendor/katex/LICENSE'});
assert.deepEqual(org.resolveLink('../core/Syntax/Agda/Builtin/List.mon','documentation/type-notation.org'),
  {type:'source',value:'core/Syntax/Agda/Builtin/List.mon'});
assert.deepEqual(org.resolveLink('file:org-web-contract.org::*Dedicated targets, heading links, and command inspection','documentation/README.org'),
  {type:'org',value:'documentation/org-web-contract.org',fragment:'*Dedicated targets, heading links, and command inspection'});
''')

    def test_org_internal_links_are_structured_not_executable(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const org=require('./org-surface.js');
assert.deepEqual(org.resolveLink('*A heading'),{type:'internal',value:'*A heading'});
assert.deepEqual(org.resolveLink('a target'),{type:'internal',value:'a target'});
assert.deepEqual(org.resolveLink('#my-id'),{type:'fragment',value:'#my-id'});
assert.equal(org.resolveLink('#</script>'),null);
assert.equal(org.resolveLink('javascript:alert(1)'),null);
assert.equal(org.resolveLink('file:../../../../etc/passwd','documentation/README.org'),null);
''')


if __name__ == '__main__':
    unittest.main()
