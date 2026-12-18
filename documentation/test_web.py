"""End-to-end HTTP contracts for the local documentation browser."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from documentation import serve


class _ManualPageProbe(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors = set()
        self.has_document_root = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "document" in (attributes.get("class") or "").split():
            self.has_document_root = True
        for name, value in attrs:
            if name in {"id", "name"} and value:
                self.anchors.add(value)


class _ShortcutActionProbe(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.targets = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "a" and "shortcut-action" in classes and attributes.get("href"):
            self.links.append(attributes["href"])
            self.targets.append(attributes.get("target"))


class DocumentationWebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (serve.REPOSITORY_ROOT / "mark" / "Makefile").is_file():
            raise unittest.SkipTest("Requires optional Mark compiler sources to build the manual")
        subprocess.run(
            ["make", "-C", str(serve.REPOSITORY_ROOT / "mark"), "docs"],
            cwd=serve.REPOSITORY_ROOT,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def get(self, path):
        return urllib.request.urlopen(f"{self.base_url}{path}", timeout=10)

    def get_json(self, path):
        with self.get(path) as response:
            self.assertEqual(response.headers.get_content_type(), "application/json")
            return json.load(response)

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_pipe_characters_inside_comments_have_separate_upright_tokens(self):
        script = r"""
const assert = require("node:assert/strict");

class FakeNode {
  constructor() {
    this.children = [];
    this.className = "";
    this.text = "";
  }
  append(node) {
    this.children.push(node);
  }
  replaceChildren() {
    this.children = [];
    this.text = "";
  }
  set textContent(value) {
    this.text = String(value);
    this.children = [];
  }
  get textContent() {
    return this.text + this.children.map((node) => node.textContent).join("");
  }
}

global.window = {};
global.document = {
  createTextNode: (text) => ({ textContent: text }),
  createElement: () => new FakeNode(),
};
require("./monad-syntax.js");

const source = "define either = a | b\n| pipe | prose\n; semicolon | prose\n-| paragraph |-\n";
const parent = new FakeNode();
window.MonadSyntax.highlight(parent, source);
assert.equal(parent.textContent, source);

const tokens = parent.children.filter((node) => node.className);
const pipeComments = tokens.filter((node) => node.textContent === "|");
assert.equal(pipeComments.length, 6);
assert.ok(pipeComments.slice(1).every((node) => node.className.endsWith("comment-marker")));
assert.ok(tokens.some((node) => node.textContent === "|" && node.className.endsWith("operator")));
assert.ok(tokens.some((node) => node.className.endsWith("comment") && node.textContent.includes("prose")));
"""
        subprocess.run(
            ["node", "-e", script],
            cwd=Path(__file__).parent,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_code_line_spacing_persists_and_syncs_across_tabs(self):
        script = r"""
const assert = require("node:assert/strict");
const storage = new Map();
const documentListeners = new Map();
const windowListeners = new Map();
const rootValues = new Map();
const nodeListeners = new Map();
const slider = {
  value: "-2",
  addEventListener(type, listener) { nodeListeners.set(`slider:${type}`, listener); },
};
const value = { textContent: "" };
const status = { textContent: "" };
const reset = {
  addEventListener(type, listener) { nodeListeners.set(`reset:${type}`, listener); },
};
global.CustomEvent = class CustomEvent {
  constructor(type, options) { this.type = type; this.detail = options.detail; }
};
global.document = {
  attributes: new Map(),
  documentElement: {
    setAttribute(name, next) { document.attributes.set(name, next); },
    style: { setProperty(name, next) { rootValues.set(name, next); } },
  },
  addEventListener(type, listener) { documentListeners.set(type, listener); },
  querySelector(selector) {
    return {
      "#code-line-spacing": slider,
      "#code-line-spacing-value": value,
      "#settings-status": status,
      "#reset-code-line-spacing": reset,
    }[selector] || null;
  },
};
global.window = {
  localStorage: {
    getItem(key) { return storage.has(key) ? storage.get(key) : null; },
    setItem(key, next) { storage.set(key, next); },
  },
  addEventListener(type, listener) { windowListeners.set(type, listener); },
  dispatchEvent() {},
};
require("./settings.js");
assert.equal(window.MonadSettings.getCodeLineSpacingAdjustment(), -2);
assert.equal(rootValues.get("--code-line-height-adjustment"), "-2px");
documentListeners.get("DOMContentLoaded")();

slider.value = "4";
nodeListeners.get("slider:input")();
assert.equal(window.MonadSettings.getCodeLineSpacingAdjustment(), 4);
assert.equal(storage.get("monad.code-line-spacing-adjustment"), "4");
assert.equal(value.textContent, "4 px looser");

windowListeners.get("storage")({
  key: "monad.code-line-spacing-adjustment",
  newValue: "-6",
});
assert.equal(window.MonadSettings.getCodeLineSpacingAdjustment(), -6);
assert.equal(slider.value, "-6");
assert.equal(value.textContent, "6 px tighter");

window.MonadSettings.setCodeLineSpacingAdjustment(99);
assert.equal(window.MonadSettings.getCodeLineSpacingAdjustment(), 8);
assert.equal(storage.get("monad.code-line-spacing-adjustment"), "8");
nodeListeners.get("reset:click")();
assert.equal(window.MonadSettings.getCodeLineSpacingAdjustment(), -2);
assert.equal(storage.get("monad.code-line-spacing-adjustment"), "-2");
"""
        subprocess.run(
            ["node", "-e", script],
            cwd=Path(__file__).parent,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_settings_has_full_page_and_g_s_palette_destinations(self):
        script = r"""
const assert = require("node:assert/strict");
const assigned = [];
global.window = {
  location: {
    origin: "http://127.0.0.1:8000",
    assign: (href) => assigned.push(href),
  },
};
window.parent = window;
require("./palette-ui.js");

const command = window.MonadPaletteUI.navigationCommand("s");
assert.equal(command.type, "destination");
assert.equal(command.item.id, "settings");
assert.equal(command.item.href, "/documentation/settings.html#display");
assert.ok(window.MonadPaletteUI.destinationItems("/page settings")
  .some((item) => item.id === "settings"));
assert.equal(window.MonadPaletteUI.navigateToDestination(command.item), true);
assert.deepEqual(assigned, ["/documentation/settings.html#display"]);
"""
        subprocess.run(
            ["node", "-e", script],
            cwd=Path(__file__).parent,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    @unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
    def test_downloads_has_full_page_and_g_r_palette_destinations(self):
        script = r"""
const assert = require("node:assert/strict");
const assigned = [];
global.window = {
  location: {
    origin: "http://127.0.0.1:8000",
    assign: (href) => assigned.push(href),
  },
};
window.parent = window;
require("./palette-ui.js");

const command = window.MonadPaletteUI.navigationCommand("r");
assert.equal(command.type, "destination");
assert.equal(command.item.id, "downloads");
assert.equal(command.item.href, "/documentation/downloads.html#releases");
assert.ok(window.MonadPaletteUI.destinationItems("/page downloads")
  .some((item) => item.id === "downloads"));
assert.equal(window.MonadPaletteUI.contextualQuery("downloads"), "/downloads");
assert.equal(window.MonadPaletteUI.navigateToDestination(command.item), true);
assert.deepEqual(assigned, ["/documentation/downloads.html#releases"]);
"""
        subprocess.run(
            ["node", "-e", script],
            cwd=Path(__file__).parent,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def test_compiler_discovery_reports_path_and_configured_installations(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            checkout = root / "checkout"
            home = root / "home"
            path_bin = home / ".local" / "bin"
            build_binary = checkout / "build" / "bin" / "monad"
            non_executable = checkout / "local" / "bin" / "monad"
            configured_bin = root / "configured-bin" / "monad"
            prefix_binary = root / "prefix" / "bin" / "monad"

            for executable in (path_bin / "monad", build_binary, configured_bin, prefix_binary):
                executable.parent.mkdir(parents=True, exist_ok=True)
                executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                executable.chmod(0o755)
            non_executable.parent.mkdir(parents=True, exist_ok=True)
            non_executable.write_text("not executable\n", encoding="utf-8")
            non_executable.chmod(0o644)

            with (
                patch.object(serve, "REPOSITORY_ROOT", checkout),
                patch.dict(
                    os.environ,
                    {
                        "PATH": str(path_bin),
                        "HOME": str(home),
                        "BINDIR": str(configured_bin.parent),
                        "PREFIX": str(root / "prefix"),
                    },
                ),
            ):
                locations = serve.discover_monad_locations()

        by_path = {location["path"]: location for location in locations}
        self.assertEqual(
            set(by_path),
            {
                str((path_bin / "monad").resolve()),
                str(build_binary.resolve()),
                str(configured_bin.resolve()),
                str(prefix_binary.resolve()),
            },
        )
        self.assertEqual(
            by_path[str((path_bin / "monad").resolve())]["sources"],
            ["PATH", "User-local install"],
        )
        self.assertNotIn(str(non_executable.resolve()), by_path)

    def test_compiler_discovery_returns_empty_when_no_executable_is_available(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            checkout = root / "checkout"
            home = root / "home"
            empty_path = root / "empty-path"
            empty_path.mkdir()
            home.mkdir()
            with (
                patch.object(serve, "REPOSITORY_ROOT", checkout),
                patch.dict(
                    os.environ,
                    {
                        "PATH": str(empty_path),
                        "HOME": str(home),
                        "BINDIR": "",
                        "PREFIX": "",
                    },
                ),
            ):
                self.assertEqual(serve.discover_monad_locations(), [])

    def test_compiler_status_api_reports_path_availability(self):
        result = self.get_json("/__api/compiler-status")
        self.assertEqual(result["available"], bool(result["locations"]))
        self.assertIn("PATH", result["checked"])
        self.assertIn("PREFIX/bin", result["checked"])
        self.assertTrue(
            all(
                isinstance(location.get("path"), str)
                and location["path"]
                and location.get("sources")
                for location in result["locations"]
            )
        )

    def post_json(self, path, payload):
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Origin": self.base_url,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as response:
            return response.code, json.load(response)

    def test_mark_manual_keeps_checked_source_anchors(self):
        with self.get("/documentation/reference/mark/") as response:
            location = urlsplit(response.geturl())
            self.assertEqual(location.path, "/documentation/reader.html")
            self.assertEqual(
                parse_qs(location.query).get("manual"),
                ["mark/index.html"],
            )

        raw_url = (
            "/documentation/reference/mark/index.html?__manual_raw=1"
        )
        with self.get(raw_url) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "text/html")
            body = response.read().decode("utf-8")

        probe = _ManualPageProbe()
        probe.feed(body)
        self.assertTrue(probe.has_document_root)
        self.assertIn("doc.index.overview", probe.anchors)
        self.assertIn("/documentation/editor.html?path=src%2Fmain.c&line=6856", body)

    def test_upstream_manual_archive_and_search_namespace_are_removed(self):
        for path in (
            "/documentation/reference/agda/latest/index.html",
            "/documentation/reference/agda/latest/index.html?__manual_raw=1",
            "/documentation/reference/agda/LICENSE",
        ):
            with self.subTest(path=path):
                with self.assertRaises(urllib.error.HTTPError) as response:
                    self.get(path)
                self.assertEqual(response.exception.code, 404)
                response.exception.close()

        query = urllib.parse.urlencode({"manual": "agda", "q": "type"})
        with self.assertRaises(urllib.error.HTTPError) as search_error:
            self.get(f"/__api/manual-search?{query}")
        self.assertEqual(search_error.exception.code, 400)
        search_error.exception.close()

    def test_shortcut_explanations_link_to_their_full_screen_destinations(self):
        with self.get("/documentation/shortcuts.html") as response:
            self.assertEqual(response.status, 200)
            body = response.read().decode("utf-8")

        probe = _ShortcutActionProbe()
        probe.feed(body)
        expected = {
            "index.html#overview",
            "core.html#builtins",
            "history.html#project-history",
            "blog.html#blog",
            "changelog.html#changelog",
            "reader.html",
            "editor.html",
            "shortcuts.html#top",
            "core.html#core-search",
            "reader.html?manual=mark/language.html#doc.language.surface",
            "downloads.html#releases",
            "settings.html#display",
            "info.html",
            "wiki.html",
        }
        self.assertEqual(set(probe.links), expected)
        for href in probe.links:
            target = urlsplit(urljoin(f"{self.base_url}/documentation/shortcuts.html", href))
            path = target.path + (f"?{target.query}" if target.query else "")
            with self.get(path) as response:
                self.assertEqual(response.status, 200, href)
                body = response.read().decode("utf-8")
            if target.fragment:
                if target.path.endswith("/reader.html"):
                    manual_path = parse_qs(target.query)["manual"][0]
                    relative_path = manual_path.removeprefix("mark/")
                    raw_path = f"/documentation/reference/mark/{relative_path}?__manual_raw=1"
                    with self.get(raw_path) as response:
                        body = response.read().decode("utf-8")
                page = _ManualPageProbe()
                page.feed(body)
                self.assertIn(unquote(target.fragment), page.anchors, href)

    def test_mark_manual_search_uses_mark_pages_and_record_anchors(self):
        query = urllib.parse.urlencode(
            {
                "manual": "mark",
                "q": "Reader parsing Type inference Dependency checking LLVM expression generation",
            }
        )
        result = self.get_json(f"/__api/manual-search?{query}")
        self.assertEqual(result["manual"], "mark")
        self.assertGreater(result["pages"], 0)
        self.assertTrue(result["results"])
        self.assertTrue(
            all(
                (serve.MARK_MANUAL_ROOT / item["path"]).is_file()
                for item in result["results"]
            )
        )
        self.assertTrue(
            any(item["anchor"] == "compilation-pipeline" for item in result["results"])
        )

    def test_manual_search_scope_returns_local_deep_link(self):
        query = urllib.parse.urlencode(
            {
                "q": "Reader parsing Type inference Dependency checking LLVM expression generation",
                "scope": "compiler.html",
            }
        )
        result = self.get_json(f"/__api/manual-search?{query}")

        self.assertEqual(result["scope"], "compiler.html")
        self.assertGreater(result["pages"], 0)
        self.assertEqual(
            {item["path"] for item in result["results"]},
            {"compiler.html"},
        )
        self.assertTrue(
            any(item["anchor"] == "compilation-pipeline" for item in result["results"])
        )

    def test_core_type_search_result_opens_its_actual_source(self):
        query = urllib.parse.urlencode({"q": "(a -> b) -> List a -> List b"})
        result = self.get_json(f"/__api/type-search?{query}")
        match = next(
            item
            for item in result["results"]
            if item["name"] == "map"
        )

        source_query = urllib.parse.urlencode({"path": match["path"]})
        source = self.get_json(f"/__api/source?{source_query}")
        self.assertEqual(source["kind"], "text")
        self.assertEqual(source["path"], match["path"])
        source_line_count = len(source["content"].splitlines())
        self.assertGreaterEqual(match["line"], 1)
        self.assertLessEqual(match["line"], source_line_count)
        self.assertIn("map", source["content"].splitlines()[match["line"] - 1])

    def test_unicode_picker_searches_codepoints_and_links_core_symbols(self):
        unicode_query = urllib.parse.urlencode({"q": "U+03BB"})
        unicode_result = self.get_json(f"/__api/unicode-search?{unicode_query}")
        self.assertEqual(unicode_result["results"][0]["character"], "λ")
        self.assertEqual(unicode_result["results"][0]["codepoint"], "U+03BB")

        core_query = urllib.parse.urlencode({"q": "map"})
        core_result = self.get_json(f"/__api/core-symbol-search?{core_query}")
        match = next(item for item in core_result["results"] if item["name"] == "map")
        source_query = urllib.parse.urlencode({"path": match["path"]})
        source = self.get_json(f"/__api/source?{source_query}")
        self.assertEqual(source["kind"], "text")
        self.assertIn("map", source["content"])
        self.assertGreaterEqual(match["line"], 1)

        unicode_type_query = urllib.parse.urlencode({"q": "(α → β) → List α → List β"})
        unicode_type_result = self.get_json(f"/__api/type-search?{unicode_type_query}")
        self.assertTrue(any(item["name"] == "map" for item in unicode_type_result["results"]))

    def test_source_catalog_exposes_structured_file_metadata(self):
        catalog = self.get_json("/__api/files")
        self.assertIn("documentation/README.org", catalog["files"])
        entry = next(
            item
            for item in catalog["entries"]
            if item["path"] == "documentation/README.org"
        )
        self.assertEqual(entry["kind"], "text")
        self.assertEqual(entry["suffix"], ".org")
        self.assertGreater(entry["size"], 0)
        self.assertIsInstance(entry["modified"], (int, float))

        source = self.get_json(
            "/__api/source?"
            + urllib.parse.urlencode({"path": "documentation/README.org"})
        )
        self.assertEqual(source["size"], entry["size"])
        self.assertEqual(source["lines"], len(source["content"].splitlines()))

    def test_editor_diff_counts_buffer_changes_against_opened_text(self):
        status, result = self.post_json(
            "/__api/diff",
            {
                "path": "documentation/README.org",
                "original": "alpha\nbeta\n",
                "current": "alpha\nchanged\n",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["baseline"], "opened source")
        self.assertEqual((result["added"], result["removed"]), (1, 1))
        self.assertFalse(result["binary"])

    def test_formatter_is_deterministic_and_does_not_write_the_source(self):
        if not serve.MONAD_BINARY.is_file():
            self.skipTest("the compiler formatter has not been built")
        path = "core/Syntax/Agda/Builtin/Nat.mon"
        source_path = serve.REPOSITORY_ROOT / path
        original_bytes = source_path.read_bytes()
        original = original_bytes.decode("utf-8")

        status, formatted = self.post_json(
            "/__api/format",
            {"path": path, "content": original},
        )
        self.assertEqual(status, 200, formatted)
        self.assertIsInstance(formatted["content"], str)

        second_status, second = self.post_json(
            "/__api/format",
            {"path": path, "content": formatted["content"]},
        )
        self.assertEqual(second_status, 200, second)
        self.assertEqual(second["content"], formatted["content"])
        self.assertFalse(second["changed"])
        self.assertEqual(source_path.read_bytes(), original_bytes)

    def test_working_tree_change_summary_counts_files_recursively(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docs = root / "docs"
            docs.mkdir()
            modified_path = docs / "modified.txt"
            deleted_path = docs / "deleted.txt"
            modified_path.write_text("old\nstable\n", encoding="utf-8")
            deleted_path.write_text("gone\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(
                ["git", "config", "user.email", "docs-test@example.invalid"],
                cwd=root,
                check=True,
            )
            subprocess.run(
                ["git", "config", "user.name", "Documentation contract"],
                cwd=root,
                check=True,
            )
            subprocess.run(["git", "add", "docs"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "baseline"], cwd=root, check=True)

            modified_path.write_text("new\nstable\nadded\n", encoding="utf-8")
            deleted_path.unlink()
            (docs / "nested").mkdir()
            (docs / "nested" / "untracked.txt").write_text(
                "one\ntwo\n",
                encoding="utf-8",
            )
            with patch.object(serve, "REPOSITORY_ROOT", root):
                changes = self.get_json("/__api/changes")

        by_path = {change["path"]: change for change in changes["changes"]}
        self.assertEqual(changes["baseline"], "HEAD")
        self.assertEqual(by_path["docs/modified.txt"]["status"], "modified")
        self.assertEqual(
            (by_path["docs/modified.txt"]["added"], by_path["docs/modified.txt"]["removed"]),
            (2, 1),
        )
        self.assertEqual(by_path["docs/deleted.txt"]["status"], "deleted")
        self.assertEqual(by_path["docs/deleted.txt"]["removed"], 1)
        self.assertEqual(by_path["docs/nested/untracked.txt"]["status"], "untracked")
        self.assertEqual(by_path["docs/nested/untracked.txt"]["added"], 2)

    def test_live_version_changes_when_a_watched_site_file_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            documentation_root = root / "documentation"
            core_root = root / "core"
            documentation_root.mkdir()
            core_root.mkdir()
            watched_file = documentation_root / "watch.js"
            watched_file.write_text("one", encoding="utf-8")
            with (
                patch.object(serve, "REPOSITORY_ROOT", root),
                patch.object(serve, "DOCUMENTATION_ROOT", documentation_root),
                patch.object(serve, "CORE_ROOT", core_root),
                patch.object(serve, "MARK_DOC_ROOT", root / "mark" / "docs"),
            ):
                server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base_url = f"http://127.0.0.1:{server.server_port}"
                try:
                    with urllib.request.urlopen(f"{base_url}/__live", timeout=5) as response:
                        first_version = response.read()
                    watched_file.write_text("changed while serving", encoding="utf-8")
                    with urllib.request.urlopen(f"{base_url}/__live", timeout=5) as response:
                        next_version = response.read()
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

        self.assertNotEqual(first_version, next_version)
        self.assertEqual(len(next_version), 64)


if __name__ == "__main__":
    unittest.main()
