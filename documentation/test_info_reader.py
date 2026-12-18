"""GNU Info format contracts and loopback HTTP integration tests.

All fixture manuals are local. GNU Info and network services aren't invoked
while testing malformed, compressed, split, or linked manual behavior.
"""
from __future__ import annotations

import bz2
import gzip
import json
import lzma
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from documentation import info_backend, serve


FIRST = """This is the test document.\n\x1f\nFile: proof.info,  Node: Top,  Next: 𝒫roofs,  Up: (dir)\n\nA small manual with Σ and λ.\n\n* Menu:\n\n* 𝒫roofs::   Read the proofs.\n* Other: (external)Top. Go outside.\n\n\x1f\nFile: proof.info,  Node: 𝒫roofs,  Prev: Top,  Up: Top\n\nDependent proofs.\n\n*Note Home: Top.\n\n\x1f\nTag Table:\nNode: Top\x7f42\n\x1f\nEnd Tag Table\n"""
EXTERNAL = "\x1f\nFile: external.info, Node: Top, Up: (dir)\n\nExternal manual node.\n"
SPLIT_HEAD = "\x1f\nIndirect:\nsections.info-1: 0\nsections.info-2: 260\n\x1f\nTag Table:\n(Indirect)\nNode: Top\x7f0\n\x1f\nEnd Tag Table\n"
SPLIT_ONE = "\x1f\nFile: sections.info, Node: Top, Next: Section, Up: (dir)\n\n* Menu:\n* Section::\n"
SPLIT_TWO = "\x1f\nFile: sections.info, Node: Section, Prev: Top, Up: Top\n\nUnicode: ∀ x → Σ y.\n"


class InfoFormatTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "proof.info").write_text(FIRST, encoding="utf-8")
        (self.root / "external.info").write_text(EXTERNAL, encoding="utf-8")
        self.manuals = info_backend.catalog((self.root,))

    def test_discovers_manuals_not_arbitrary_files(self):
        (self.root / "not-a-manual.py").write_text("unused")
        self.assertEqual(set(info_backend.catalog((self.root,))), {"proof", "external"})

    def test_parse_real_node_headers_unicode_and_no_tag_noise(self):
        manual = info_backend.load("proof", self.manuals)
        self.assertEqual([n.name for n in manual.nodes], ["Top", "𝒫roofs"])
        self.assertEqual(manual.nodes[0].next, "𝒫roofs")
        self.assertEqual(manual.nodes[0].up, "(dir)")
        self.assertEqual(manual.nodes[1].body.splitlines()[1], "Dependent proofs.")
        self.assertEqual(manual.find("𝒫roofs")[1], 1)

    def test_menu_edges_and_cross_manual_target(self):
        top = info_backend.load("proof", self.manuals).nodes[0]
        self.assertEqual(top.menu[0]["target"], {"manual": "proof", "node": "𝒫roofs"})
        self.assertEqual(top.menu[1]["target"], {"manual": "external", "node": "Top"})
        for link in top.links:
            self.assertEqual(top.body[link["start"]:link["end"]].strip() != "", True)

    def test_reference_and_casefold_fallback(self):
        manual = info_backend.load("proof", self.manuals)
        self.assertEqual(manual.find("𝒫ROOFS")[0].name, "𝒫roofs")
        self.assertEqual(manual.nodes[1].links[0]["target"]["node"], "Top")
        with self.assertRaises(info_backend.InfoError):
            manual.find("not a node")

    def test_invalid_manual_ids_are_rejected(self):
        for manual in ("../proof", "etc/passwd", "", "/etc/hosts", "proof%00", "proof\\other"):
            with self.subTest(manual=manual), self.assertRaises(info_backend.InfoError):
                info_backend.load(manual, self.manuals)

    def test_symlink_escape_never_appears_in_catalog(self):
        outside = self.root.parent / "secret-sample.info"
        with tempfile.TemporaryDirectory() as external:
            outside = Path(external) / "secret.info"
            outside.write_text(FIRST)
            (self.root / "secret.info").symlink_to(outside)
            self.assertNotIn("secret", info_backend.catalog((self.root,)))

    def test_gzip_xz_and_bzip2_decode(self):
        for suffix, compressor in (("gz", gzip.compress), ("xz", lzma.compress), ("bz2", bz2.compress)):
            path = self.root / f"compressed-{suffix}.info.{suffix}"
            path.write_bytes(compressor(FIRST.replace("proof.info", f"compressed-{suffix}.info").encode()))
        manuals = info_backend.catalog((self.root,))
        for suffix in ("gz", "xz", "bz2"):
            with self.subTest(suffix=suffix):
                self.assertEqual(len(info_backend.load(f"compressed-{suffix}", manuals).nodes), 2)

    def test_split_info_file_parsed_across_numbered_segments(self):
        (self.root / "sections.info").write_text(SPLIT_HEAD)
        (self.root / "sections.info-1").write_text(SPLIT_ONE)
        (self.root / "sections.info-2").write_text(SPLIT_TWO)
        manual = info_backend.load("sections", info_backend.catalog((self.root,)))
        self.assertEqual([node.name for node in manual.nodes], ["Top", "Section"])
        self.assertIn("Σ", manual.nodes[1].body)
        self.assertEqual(len(manual.nodes[0].menu), 1)

    def test_search_scopes_and_bounded_results(self):
        self.assertEqual(info_backend.search(self.manuals, "dependent", "proof")["results"][0]["node"], "𝒫roofs")
        self.assertEqual(len(info_backend.search(self.manuals, "node", "proof", "manual")["results"]), 0)
        self.assertEqual(len(info_backend.search(self.manuals, "manual", scope="all")["results"]), 2)
        self.assertFalse(info_backend.search(self.manuals, "Dependent", "proof", "index")["results"])
        for query in ("", "x"*181, "a\0b"):
            with self.subTest(query=query), self.assertRaises(info_backend.InfoError):
                info_backend.search(self.manuals, query, "proof")

    def test_validation_distinguishes_external_missing_manual(self):
        report = info_backend.audit_manual("proof", self.manuals)
        self.assertTrue(report["ok"], report)
        self.assertIn("dir", report["unavailable_manuals"])
        (self.root / "external.info").unlink()
        report = info_backend.audit_manual("proof", info_backend.catalog((self.root,)))
        self.assertTrue(report["ok"])
        self.assertIn("external", report["unavailable_manuals"])

    def test_validation_identifies_broken_local_pointer(self):
        original = (self.root / "proof.info").read_text()
        (self.root / "proof.info").write_text(original.replace("Next: 𝒫roofs", "Next: Missing"))
        report = info_backend.audit_manual("proof", info_backend.catalog((self.root,)))
        self.assertFalse(report["ok"])
        self.assertEqual(report["missing_nodes"][0]["target"]["node"], "Missing")

    def test_expansion_limit_for_compressed_bomb(self):
        payload = b"x" * (info_backend.MAX_FILE_BYTES + 10)
        (self.root / "oversized.info.gz").write_bytes(gzip.compress(payload))
        with self.assertRaises(info_backend.InfoError):
            info_backend.load("oversized", info_backend.catalog((self.root,)))

    def test_bundled_real_makeinfo_manual(self):
        doc_root = Path(__file__).resolve().parent
        manual = info_backend.load("monad-reader", info_backend.catalog((doc_root / "info",)))
        self.assertGreaterEqual(len(manual.nodes), 7)
        self.assertEqual(manual.find("Top")[0].menu[0]["target"]["node"], "Reading Nodes")
        self.assertEqual(manual.find("Reader Index")[0].name, "Reader Index")


class InfoHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        (cls.root / "proof.info").write_text(FIRST, encoding="utf-8")
        (cls.root / "external.info").write_text(EXTERNAL, encoding="utf-8")
        cls.previous = os.environ.get("MONAD_INFO_PATH")
        cls.previous_infopath = os.environ.get("INFOPATH")
        os.environ["MONAD_INFO_PATH"] = str(cls.root)
        os.environ["INFOPATH"] = str(cls.root)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.folder.cleanup()
        if cls.previous is None:
            os.environ.pop("MONAD_INFO_PATH", None)
        else:
            os.environ["MONAD_INFO_PATH"] = cls.previous
        if cls.previous_infopath is None:
            os.environ.pop("INFOPATH", None)
        else:
            os.environ["INFOPATH"] = cls.previous_infopath

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=5) as response:
                content = response.read()
                return response.status, response.headers.get_content_type(), content
        except urllib.error.HTTPError as error:
            return error.code, error.headers.get_content_type(), error.read()

    def json(self, path):
        status, content_type, content = self.get(path)
        self.assertEqual(content_type, "application/json")
        return status, json.loads(content)

    def test_list_and_real_node(self):
        status, payload = self.json("/__api/info/manuals")
        self.assertEqual(status, 200)
        self.assertIn("proof", [entry["id"] for entry in payload["manuals"]])
        status, payload = self.json("/__api/info/node?manual=proof&node=Top")
        self.assertEqual(status, 200)
        self.assertEqual(payload["node"]["next"]["node"], "𝒫roofs")
        self.assertEqual(payload["node"]["position"], 0)
        self.assertEqual(len(payload["toc"]), 2)

    def test_http_utf8_node_and_search(self):
        name = urllib.parse.quote("𝒫roofs")
        status, payload = self.json(f"/__api/info/node?manual=proof&node={name}")
        self.assertEqual(status, 200)
        self.assertEqual(payload["node"]["name"], "𝒫roofs")
        status, payload = self.json("/__api/info/search?manual=proof&scope=manual&q=dependent")
        self.assertEqual(status, 200)
        self.assertEqual(payload["results"][0]["node"], "𝒫roofs")

    def test_http_errors_and_path_security(self):
        for url, code in (("/__api/info/node?manual=..%2Fetc%2Fpasswd&node=Top", 404),
                          ("/__api/info/node?manual=proof&node=missing", 404),
                          ("/__api/info/search?manual=proof&q=", 400),
                          ("/__api/info/search?manual=proof&q=a&limit=900", 400)):
            with self.subTest(url=url):
                status, body = self.json(url)
                self.assertEqual(status, code)
                self.assertIn("error", body)

    def test_http_graph_audit(self):
        status, result = self.json("/__api/info/audit?manual=proof")
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"], result)
        self.assertGreaterEqual(result["checked"], 4)

    def test_static_html_and_js_delivered(self):
        for path, type_ in (("/documentation/info.html", "text/html"),
                            ("/documentation/assets/react-shell.js", "text/javascript"),
                            ("/documentation/src/features/info/info-react.css", "text/css")):
            with self.subTest(path=path):
                status, content_type, content = self.get(path)
                self.assertEqual(status, 200)
                self.assertEqual(content_type, type_)
                self.assertGreater(len(content), 200)

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_global_mx_info_command_and_destination_key(self):
        script = r"""
global.window = {};
require('./palette-ui.js');
const assert = require('node:assert/strict');
const api = window.MonadPaletteUI;
assert.equal(api.isDestinationQuery('M-x info'), true);
assert.equal(api.destinationItems('M-x info').length, 1);
assert.equal(api.destinationItems('M-x info')[0].id, 'info');
assert.equal(api.navigationCommand('i').item.id, 'info');
assert.equal(api.destinationItems('/page info')[0].id, 'info');
"""
        subprocess.run(["node", "-e", script], cwd=Path(__file__).parent,
                       check=True, capture_output=True, text=True)

    def test_docs_integrity_endpoint(self):
        status, result = self.json("/__api/documentation-links")
        self.assertEqual(status, 200)
        self.assertIn("deferred", result)
        self.assertTrue(result["ok"], result["issues"][:5])

    def test_info_shell_is_single_header_with_floating_minibuffer(self):
        html=(Path(__file__).resolve().parent / 'info.html').read_text('utf8')
        self.assertIn('class="portal-header monad-shell-header"',html)
        self.assertIn('id="info-react-root"',html)
        self.assertNotIn('id="info-minibuffer"',html)

    def test_info_reader_styles_hide_caption_and_modeline(self):
        css=(Path(__file__).resolve().parent / 'src/features/info/info-react.css').read_text('utf8')
        self.assertIn('.info-react-app', css)
        self.assertIn('.info-article', css)
        self.assertIn('.info-content', css)
        self.assertIn('.info-reference', css)
        self.assertNotIn('.info-react-modeline', css)


if __name__ == "__main__":
    unittest.main()
