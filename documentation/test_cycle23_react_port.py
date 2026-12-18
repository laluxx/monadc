"""Cycle 23 regression contracts for the progressive React/TypeScript port.

These run without npm install. The production React bundle must still be built
and browser-tested in an environment with the declared dependencies available.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TS = ROOT / "src"


class ReactMigrationContracts(unittest.TestCase):
    def test_all_pages_have_single_versioned_react_entry(self):
        pages = sorted(ROOT.glob("*.html"))
        self.assertEqual(len(pages), 16)
        for path in pages:
            source = path.read_text()
            self.assertEqual(len(re.findall(r'assets/react-shell\.js\?v=\d+', source)), 1, path.name)
            self.assertRegex(source, r'assets/react-shell\.css\?v=\d+')
            self.assertEqual(source.count('src/styles/monad-shell.css'), 1, path.name)

    def test_react_palette_is_a_single_portal(self):
        component = (TS / "features/commands/CommandPalette.tsx").read_text()
        shell = (TS / "app/shell/MonadShell.tsx").read_text()
        self.assertIn('createPortal(', component)
        self.assertIn('<CommandPalette />', shell)
        self.assertIn('role="combobox"', component)
        self.assertIn('aria-activedescendant', component)
        self.assertIn('onCancel=', component)
        self.assertIn('restoreFocus.current.focus', component)
        self.assertNotIn('dangerouslySetInnerHTML', component)

    def test_react_consumes_actual_legacy_command_registry(self):
        source = (ROOT / "site.js").read_text()
        bridge = (TS / "features/commands/command-model.ts").read_text()
        self.assertIn('window.MonadGuidePaletteBridge = Object.freeze(', source)
        self.assertIn('return guidePaletteCommands(', source)
        self.assertIn('runGuidePaletteItem(item)', source)
        self.assertIn('readonly run: (item: CommandItem)', bridge)
        self.assertIn('window.MonadReactShell?.active', source)
        self.assertIn('legacyPalette?.remove()', (TS / 'main.tsx').read_text())

    def test_compiled_react_bundle_replaces_the_unbuilt_placeholder(self):
        bundle = ROOT / 'assets/react-shell.js'
        self.assertTrue(bundle.is_file())
        self.assertGreater(bundle.stat().st_size, 50000)
        source = bundle.read_text()
        self.assertIn('MonadReactShell', source)
        self.assertNotIn('process.env.NODE_ENV', source)
        self.assertTrue((ROOT / 'assets/react-shell.css').is_file())
        self.assertIn('legacyPalette?.remove()', (TS / 'main.tsx').read_text())

    def test_browser_keyboard_safety_and_context_navigation(self):
        code = (TS / 'systems/keybindings/input-policy.ts').read_text()
        self.assertIn('isEditableTarget(event.target)', code)
        self.assertIn('event.isComposing', code)
        navigation = (TS / 'systems/navigation/keyboard-navigation.ts').read_text()
        for key in ("'j'", "'k'", "'n'", "'p'"):
            self.assertIn(key, navigation)
        self.assertIn("event.key === '/'", navigation)
        self.assertIn('isSafeGlobalShortcut(event)', navigation)
        self.assertIn('!infoRoot && !sourceRoot', (TS / 'main.tsx').read_text())
        for page in ROOT.glob('*.html'):
            self.assertNotIn('src="navigation-keys.js',page.read_text())

    def test_vite_development_compiles_react_entry_and_proxies_api(self):
        config = (ROOT / 'vite.config.mts').read_text()
        self.assertIn('transformIndexHtml', config)
        self.assertIn('src/main.tsx', config)
        self.assertIn("'/__api'", config)
        self.assertIn("'/__live'", config)
        self.assertIn("fileName: () => 'react-shell.js'", config)
        package = json.loads((ROOT / 'package.json').read_text())
        self.assertIn('vite build', package['scripts']['build'])
        self.assertIn('react', package['dependencies'])
        self.assertIn('react-dom', package['dependencies'])

    def test_every_nytrix_icon_used_by_react_has_local_svg(self):
        names = re.findall(r"'([a-z][\w-]+)'", (TS / 'systems/navigation/destinations.ts').read_text().split('export interface')[0])
        root = ROOT / 'vendor/nytrix-assets/assets/website/svg'
        for name in names:
            self.assertTrue((root / f'{name}.svg').is_file(), name)

    @unittest.skipUnless(shutil.which('node'), 'Node needed for offline TypeScript syntax checking')
    def test_all_typescript_modules_transpile_without_syntax_errors(self):
        # TypeScript ships with the Node toolchain in the development environment.
        # If not installed, keep this test informative rather than blocking Python.
        compiler = Path(shutil.which('tsc')).resolve().parent.parent / 'lib/node_modules/typescript'
        if not compiler.exists():
            compiler = Path('/opt/nvm/versions/node/v22.16.0/lib/node_modules/typescript')
        if not compiler.exists():
            self.skipTest('typescript module not installed')
        program = r'''
const ts=require(process.argv[1]),fs=require('fs'),path=require('path');
let total=0, failures=0;
function walk(directory){for(const entry of fs.readdirSync(directory,{withFileTypes:true})){
 const file=path.join(directory,entry.name);if(entry.isDirectory())walk(file);
 else if(/\.(tsx?|mts)$/.test(entry.name)){
  total++;
  const result=ts.transpileModule(fs.readFileSync(file,'utf8'),{
   fileName:file,reportDiagnostics:true,compilerOptions:{
   target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext,jsx:ts.JsxEmit.ReactJSX}});
  for(const diagnostic of result.diagnostics||[]){
   failures++;process.stderr.write(`${file}: ${ts.flattenDiagnosticMessageText(diagnostic.messageText,' ')}\n`);
  }
 }}}
walk(process.argv[2]); process.stdout.write(`${total} TypeScript modules parsed\n`); process.exit(failures?1:0);
'''
        result = subprocess.run(['node', '-e', program, str(compiler), str(TS)],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TypeScript modules parsed', result.stdout)


if __name__ == '__main__':
    unittest.main()
