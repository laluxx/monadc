"""Core search contracts and Firefox regressions for website navigation."""

from __future__ import annotations

import base64
import io
import json
import os
import socket
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from documentation import serve


server = None
server_thread = None
base_url = ""


def setUpModule():
    global server, server_thread, base_url
    server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"


def tearDownModule():
    if server is None:
        return
    server.shutdown()
    server.server_close()
    server_thread.join(timeout=2)


def get_json(path: str) -> tuple[int, dict[str, object]]:
    request = urllib.request.Request(f"{base_url}{path}")
    try:
        response = urllib.request.urlopen(request, timeout=20)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


class CoreSearchHttpTests(unittest.TestCase):
    def test_structural_search_returns_a_real_source_declaration(self):
        if not serve.CORE_ROOT.is_dir():
            self.skipTest("Compiler Core sources are not in this documentation-only archive.")
        query = urllib.parse.urlencode({"q": "(a -> b) -> List a -> List b"})
        status, payload = get_json(f"/__api/type-search?{query}")
        self.assertEqual(status, 200)

        result = next(
            (
                item
                for item in payload["results"]
                if item["name"] == "map"
            ),
            None,
        )
        self.assertIsNotNone(result)
        source = serve.REPOSITORY_ROOT / result["path"]
        lines = source.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(result["line"], 1)
        self.assertLessEqual(result["line"], len(lines))
        self.assertIn("map", lines[result["line"] - 1])

    def test_name_constrained_type_and_incomplete_type_queries(self):
        if not serve.CORE_ROOT.is_dir():
            self.skipTest("Compiler Core sources are not in this documentation-only archive.")
        named_query = urllib.parse.urlencode(
            {"q": "map :: (a -> b) -> List a -> List b"}
        )
        status, payload = get_json(f"/__api/type-search?{named_query}")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["name"] == "map" for item in payload["results"]))

        incomplete_query = urllib.parse.urlencode({"q": "map ::"})
        status, payload = get_json(f"/__api/type-search?{incomplete_query}")
        self.assertEqual(status, 400)
        self.assertIn("type after", payload["error"])


class _Marionette:
    def __init__(self, port: int):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.socket.settimeout(20)
        self.message_id = 0

    def _receive(self):
        header = bytearray()
        while not header.endswith(b":"):
            chunk = self.socket.recv(1)
            if not chunk:
                raise RuntimeError("Firefox Marionette closed the connection.")
            header.extend(chunk)
        length = int(header[:-1])
        payload = bytearray()
        while len(payload) < length:
            chunk = self.socket.recv(length - len(payload))
            if not chunk:
                raise RuntimeError("Firefox Marionette returned a truncated packet.")
            payload.extend(chunk)
        return json.loads(payload)

    def command(self, name: str, parameters: dict[str, object] | None = None):
        self.message_id += 1
        message_id = self.message_id
        payload = json.dumps([0, message_id, name, parameters or {}]).encode()
        self.socket.sendall(str(len(payload)).encode() + b":" + payload)
        while True:
            response = self._receive()
            if isinstance(response, list) and response[:2] == [1, message_id]:
                if response[2]:
                    raise RuntimeError(f"{name}: {response[2]}")
                return response[3]

    def execute(self, script: str, arguments: list[object] | None = None):
        response = self.command(
            "WebDriver:ExecuteScript",
            {"script": script, "args": arguments or []},
        )
        return response.get("value") if isinstance(response, dict) else response

    def navigate(self, url: str):
        self.command("WebDriver:Navigate", {"url": url})

    def screenshot(self, path: Path):
        response = self.command("WebDriver:TakeScreenshot")
        path.write_bytes(base64.b64decode(response["value"]))

    def close(self):
        try:
            self.command("WebDriver:DeleteSession")
        finally:
            self.socket.close()


class CoreSearchBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        port = int(os.environ.get("MONAD_DOCS_MARIONETTE_PORT", "2828"))
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                pass
        except OSError as error:
            raise unittest.SkipTest(
                f"Firefox Marionette is not listening on 127.0.0.1:{port}."
            ) from error

        cls.browser = _Marionette(port)
        try:
            cls.browser.command(
                "WebDriver:NewSession",
                {"capabilities": {"alwaysMatch": {}}},
            )
        except Exception as error:
            cls.browser.socket.close()
            raise unittest.SkipTest(f"Could not create a Firefox session: {error}") from error

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()

    def setUp(self):
        self.browser.command(
            "WebDriver:SetWindowRect",
            {"width": 1568, "height": 900},
        )
        self.browser.navigate(f"{base_url}/documentation/core.html")
        self.wait_for_script(
            "return document.querySelector('#core-directory-status')?.textContent.includes('indexed Core declaration')",
            "Core declarations did not finish loading.",
        )

    def wait_for_script(
        self,
        script: str,
        message: str,
        timeout: float = 25,
        arguments: list[object] | None = None,
    ):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                result = self.browser.execute(script, arguments)
            except RuntimeError:
                result = None
            if result:
                return result
            time.sleep(0.1)
        state = self.browser.execute(
            """
            return {
              url: location.href,
              query: document.querySelector('#core-search-query')?.value || '',
              status: document.querySelector('#core-search-status')?.textContent || '',
              visibleResults: document.querySelectorAll('#core-search-results .core-search-result').length,
              directory: document.querySelector('#core-directory-status')?.textContent || '',
            };
            """
        )
        self.fail(f"{message} Browser state: {state}")

    def set_query(self, query: str):
        self.browser.execute(
            """
            const input = document.querySelector('#core-search-query');
            input.value = arguments[0];
            input.dispatchEvent(new Event('input', { bubbles: true }));
            return true;
            """,
            [query],
        )

    def wait_for_result_name(self, name: str):
        self.wait_for_script(
            """
            const results = document.querySelector('#core-search-results');
            return Boolean(results && !results.hidden
              && [...results.querySelectorAll('.core-search-result-name')]
                .some((node) => node.textContent === arguments[0]));
            """,
            f"Core search did not return {name!r}.",
            arguments=[name],
        )

    def test_tar_archive_explorer_browses_and_folds_commentary_sections(self):
        temporary = tempfile.TemporaryDirectory(
            prefix="tar-browser-",
            dir=serve.DOCUMENTATION_ROOT / "test",
        )
        self.addCleanup(temporary.cleanup)
        archive_path = Path(temporary.name) / "browser-sample.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            for name, content in (
                ("project/README.md", b"# Archive\nA readable member.\n"),
                ("project/src/main.c", b"int main(void) { return 0; }\n"),
                (
                    "project/manual.el",
                    b";;; Commentary:\nA compact manual section.\n"
                    b";;; Code:\n(message \"ready\")\n",
                ),
            ):
                member = tarfile.TarInfo(name)
                member.size = len(content)
                member.mode = 0o644
                archive.addfile(member, io.BytesIO(content))

        project_path = archive_path.relative_to(serve.REPOSITORY_ROOT).as_posix()
        self.browser.navigate(
            f"{base_url}/documentation/editor.html?path={urllib.parse.quote(project_path)}&mode=read"
        )
        self.wait_for_script(
            """
            const explorer = document.querySelector('#archive-explorer');
            return Boolean(explorer && !explorer.hidden
              && document.querySelector('#archive-status')?.textContent.includes('members'));
            """,
            "Opening a .tar.gz did not render the archive explorer.",
        )
        self.wait_for_script(
            """
            return [...document.querySelectorAll('#archive-entry-list .archive-entry-name')]
              .some((node) => node.textContent === 'project');
            """,
            "The archive root did not list its first directory.",
        )
        self.browser.execute(
            """
            [...document.querySelectorAll('#archive-entry-list .archive-entry-button')]
              .find((button) => button.querySelector('.archive-entry-name')?.textContent === 'project')
              ?.click();
            """
        )
        self.wait_for_script(
            """
            return [...document.querySelectorAll('#archive-entry-list .archive-entry-name')]
              .some((node) => node.textContent === 'src');
            """,
            "The archive explorer did not navigate into a directory.",
        )
        self.browser.execute(
            """
            [...document.querySelectorAll('#archive-entry-list .archive-entry-button')]
              .find((button) => button.querySelector('.archive-entry-name')?.textContent === 'src')
              ?.click();
            """
        )
        self.browser.execute(
            """
            [...document.querySelectorAll('#archive-entry-list .archive-entry-button')]
              .find((button) => button.querySelector('.archive-entry-name')?.textContent === 'main.c')
              ?.click();
            """
        )
        self.wait_for_script(
            """
            return !document.querySelector('#archive-member-text')?.hidden
              && document.querySelector('#archive-member-code')?.textContent.includes('int main');
            """,
            "Selecting a tar member did not preview its text.",
        )
        download = self.browser.execute(
            """
            const link = document.querySelector('#archive-download-member');
            return link && !link.hidden
              ? { href: link.href, name: link.download }
              : null;
            """
        )
        self.assertIn("/__api/archive-member?", download["href"])
        self.assertIn("main.c", download["name"])

        self.browser.execute(
            """
            [...document.querySelectorAll('#archive-breadcrumbs .archive-breadcrumb')]
              .find((button) => button.textContent === 'project')?.click();
            """
        )
        self.wait_for_script(
            """
            return document.querySelector('#archive-listing-heading')?.textContent === 'project'
              && [...document.querySelectorAll('#archive-entry-list .archive-entry-name')]
                .some((node) => node.textContent === 'manual.el');
            """,
            "The archive breadcrumb did not return to the project directory.",
        )
        self.browser.execute(
            """
            [...document.querySelectorAll('#archive-entry-list .archive-entry-button')]
              .find((button) => button.querySelector('.archive-entry-name')?.textContent === 'manual.el')
              ?.click();
            """
        )
        self.wait_for_script(
            """
            return [...document.querySelectorAll('.archive-source-section > summary')]
              .some((summary) => summary.textContent === 'Commentary');
            """,
            "Emacs-style Commentary headings were not rendered as fold controls.",
        )
        self.browser.screenshot(
            serve.REPOSITORY_ROOT / "build" / "test" / "tar-explorer.png"
        )
        fold_state = self.browser.execute(
            """
            const section = [...document.querySelectorAll('.archive-source-section')]
              .find((item) => item.querySelector('summary')?.textContent === 'Commentary');
            const summary = section?.querySelector('summary');
            if (!section || !summary) return null;
            summary.click();
            return !section.open;
            """
        )
        self.assertTrue(fold_state)
        self.wait_for_script(
            """
            const section = [...document.querySelectorAll('.archive-source-section')]
              .find((item) => item.querySelector('summary')?.textContent === 'Commentary');
            const body = section?.querySelector(':scope > .archive-source-section-body');
            return Boolean(section && !section.open && body?.hidden);
            """,
            "Collapsing the Commentary heading did not hide its member text.",
        )
        self.browser.execute(
            """
            [...document.querySelectorAll('.archive-source-section > summary')]
              .find((summary) => summary.textContent === 'Commentary')?.click();
            """
        )
        self.wait_for_script(
            """
            const section = [...document.querySelectorAll('.archive-source-section')]
              .find((item) => item.querySelector('summary')?.textContent === 'Commentary');
            const body = section?.querySelector(':scope > .archive-source-section-body');
            return Boolean(section?.open && body && !body.hidden);
            """,
            "Expanding the Commentary heading did not restore its text.",
        )

    def test_rendered_document_headings_toggle_their_sections(self):
        self.browser.navigate(
            f"{base_url}/documentation/editor.html?path=documentation%2FREADME.md&mode=read"
        )
        self.wait_for_script(
            """
            return !document.querySelector('#reader-pane')?.hidden
              && document.querySelector('.reader-section-fold summary h2');
            """,
            "Rendered source documents did not create section fold controls.",
        )
        state = self.browser.execute(
            """
            const section = [...document.querySelectorAll('.reader-section-fold')]
              .find((item) => item.querySelector(':scope > summary > h2'));
            const summary = section?.querySelector('summary');
            if (!section || !summary) return null;
            summary.click();
            return {
              closed: !section.open,
              label: summary.textContent.trim(),
              id: summary.querySelector('h2')?.id || '',
            };
            """
        )
        self.assertTrue(state["closed"])
        self.assertTrue(state["label"])
        self.wait_for_script(
            """
            const target = document.getElementById(arguments[0]);
            const section = target?.closest('.reader-section-fold');
            const body = section?.querySelector(':scope > .reader-section-body');
            return Boolean(section && !section.open && body?.hidden);
            """,
            "The collapsed document section still displays its following content.",
            arguments=[state["id"]],
        )
        self.browser.execute(
            """
            const link = document.querySelector(`#reader-outline a[href="#${CSS.escape(arguments[0])}"]`);
            link?.click();
            """,
            [state["id"]],
        )
        self.wait_for_script(
            """
            const target = document.getElementById(arguments[0]);
            return Boolean(target && target.closest('.reader-section-fold')?.open);
            """,
            "Following the table of contents did not reopen its collapsed section.",
            arguments=[state["id"]],
        )

    def test_source_directory_opens_selected_file_in_the_companion_pane(self):
        file_path = "core/Syntax/Agda/Builtin/Nat.mon"
        self.browser.execute(
            """
            const link = [...document.querySelectorAll("a.portal-chip")]
              .find((anchor) => anchor.textContent.includes("Browse Core source"));
            if (!link) return false;
            link.click();
            return true;
            """
        )
        self.wait_for_script(
            "return document.querySelector('.site-frame')?.classList.contains('source-pane-open')",
            "Browse Core source did not open the companion Source Desk pane.",
        )
        self.wait_for_script(
            """
            const frame = document.querySelector('#source-editor-frame');
            return Boolean(frame?.contentDocument?.querySelector(
              `.folder-file-link[data-path="${arguments[0]}"]`
            ));
            """,
            "The Core source directory did not load its file listing.",
            arguments=[file_path],
        )
        self.browser.execute(
            """
            const frame = document.querySelector('#source-editor-frame');
            const button = frame?.contentDocument?.querySelector(
              `.folder-file-link[data-path="${arguments[0]}"]`
            );
            if (!button) return false;
            button.click();
            return true;
            """,
            [file_path],
        )
        opened = self.wait_for_script(
            """
            const frame = document.querySelector('#source-editor-frame');
            const content = frame?.contentDocument;
            const path = content?.querySelector('#current-path')?.textContent || '';
            const source = content?.querySelector('#source-text');
            if (!path.endsWith('Nat.mon') || !source?.value.length) return null;
            return {
              path,
              contentLength: source.value.length,
              status: content.querySelector('#dirty-state')?.textContent || '',
            };
            """,
            "Selecting Nat.mon in the Source Desk directory did not open its source.",
        )
        self.assertEqual(opened["path"], file_path)
        self.assertGreater(opened["contentLength"], 0)
        self.assertEqual(opened["status"], "Reading")
        self.browser.screenshot(
            serve.REPOSITORY_ROOT / "build" / "test" / "core-source-directory-open.png"
        )

    def test_source_desk_defaults_to_wide_companion_width(self):
        preference_key = "monad.site-preference.source-pane-width"
        stored_preference = self.browser.execute(
            "return localStorage.getItem(arguments[0]);",
            [preference_key],
        )
        self.addCleanup(
            lambda: self.browser.execute(
                """
                if (arguments[1] === null) localStorage.removeItem(arguments[0]);
                else localStorage.setItem(arguments[0], arguments[1]);
                return true;
                """,
                [preference_key, stored_preference],
            )
        )
        self.browser.execute(
            "localStorage.removeItem(arguments[0]);",
            [preference_key],
        )
        self.browser.command(
            "WebDriver:SetWindowRect",
            {"width": 1920, "height": 1080},
        )
        self.browser.navigate(f"{base_url}/documentation/core.html")
        self.wait_for_script(
            "return document.querySelector('#core-directory-status')?.textContent.includes('indexed Core declaration')",
            "Core declarations did not finish loading.",
        )
        self.browser.execute(
            """
            const link = [...document.querySelectorAll("a.portal-chip")]
              .find((anchor) => anchor.textContent.includes("Browse Core source"));
            if (!link) return false;
            link.click();
            return true;
            """
        )
        geometry = self.wait_for_script(
            """
            const frame = document.querySelector(".site-frame");
            const pane = document.querySelector(".source-split-pane");
            if (!frame?.classList.contains("source-pane-open") || !pane) return null;
            return {
              width: pane.getBoundingClientRect().width,
              preference: getComputedStyle(document.documentElement)
                .getPropertyValue("--preferred-source-pane-width").trim(),
            };
            """,
            "The Source Desk did not open at its default width.",
        )
        self.assertEqual(geometry["preference"], "760px", geometry)
        self.assertEqual(geometry["width"], 760, geometry)
        self.browser.screenshot(
            serve.REPOSITORY_ROOT / "build" / "test" / "source-pane-default-wide.png"
        )

    def test_settings_preferences_are_live_persistent_and_use_full_width_paths(self):
        output_dir = serve.REPOSITORY_ROOT / "build" / "test"
        output_dir.mkdir(parents=True, exist_ok=True)
        self.browser.navigate(f"{base_url}/documentation/settings.html")
        state = self.wait_for_script(
            """
            const controls = [...document.querySelectorAll("select[data-preference]")];
            const pathRows = document.querySelectorAll("#compiler-path-list .settings-path-list > div");
            return controls.length === 30 && pathRows.length
              ? { controls: controls.length, pathRows: pathRows.length }
              : null;
            """,
            "Settings did not render all 30 preferences and executable locations.",
        )
        self.assertEqual(state["controls"], 30)
        original = self.browser.execute(
            """
            return Object.fromEntries(window.MonadSettings.preferences.map(({id}) =>
              [id, window.MonadSettings.getPreference(id)]));
            """
        )
        self.addCleanup(
            lambda: self.browser.execute(
                """
                for (const [id, value] of Object.entries(arguments[0])) {
                  window.MonadSettings.setPreference(id, value);
                }
                """,
                [original],
            )
        )
        mismatches = self.browser.execute(
            """
            const problems = [];
            for (const control of document.querySelectorAll("select[data-preference]")) {
              const id = control.dataset.preference;
              const previous = control.value;
              const next = [...control.options].find((option) => option.value !== previous)?.value;
              if (!next) {
                problems.push(`${id}: no alternate option`);
                continue;
              }
              control.value = next;
              control.dispatchEvent(new Event("change", { bubbles: true }));
              const stored = localStorage.getItem(id === "theme"
                ? "monad-docs-theme"
                : `monad.site-preference.${id}`);
              if (
                window.MonadSettings.getPreference(id) !== next
                || document.documentElement.getAttribute(`data-setting-${id}`) !== next
                || stored !== next
              ) problems.push(`${id}: value did not apply and persist`);
              control.value = previous;
              control.dispatchEvent(new Event("change", { bubbles: true }));
            }
            return problems;
            """
        )
        self.assertEqual(mismatches, [])
        motion_results = self.browser.execute(
            """
            const settings = window.MonadSettings;
            settings.setPreference("motion", "reduced");
            const reduced = settings.prefersReducedMotion();
            settings.setPreference("motion", "full");
            const full = settings.prefersReducedMotion();
            settings.setPreference("motion", "system");
            const system = settings.prefersReducedMotion();
            const operatingSystem = matchMedia("(prefers-reduced-motion: reduce)").matches;
            return { reduced, full, system, operatingSystem };
            """
        )
        self.assertTrue(motion_results["reduced"], motion_results)
        self.assertFalse(motion_results["full"], motion_results)
        self.assertEqual(motion_results["system"], motion_results["operatingSystem"])
        geometry = self.browser.execute(
            """
            const section = document.querySelector("#installation").getBoundingClientRect();
            const list = document.querySelector("#compiler-path-list").getBoundingClientRect();
            const row = document.querySelector(".settings-path-list > div").getBoundingClientRect();
            return {
              sectionWidth: section.width,
              listWidth: list.width,
              rowWidth: row.width,
            };
            """
        )
        self.assertGreater(geometry["listWidth"], geometry["sectionWidth"] * 0.9)
        self.assertGreater(geometry["rowWidth"], geometry["sectionWidth"] * 0.9)
        self.browser.screenshot(output_dir / "website-settings-preferences.png")

        for preference, value in [
            ("reading-size", "large"),
            ("reading-width", "narrow"),
            ("toc-side", "left"),
            ("source-pane-width", "narrow"),
            ("source-open-mode", "split"),
            ("editor-size", "large"),
            ("cursor-shape", "line"),
            ("cursor-position", "hide"),
            ("file-details", "expanded"),
        ]:
            self.browser.execute(
                "window.MonadSettings.setPreference(arguments[0], arguments[1])",
                [preference, value],
            )

        self.browser.navigate(
            f"{base_url}/documentation/reader.html?manual=mark%2Fcompiler.html"
        )
        manual = self.wait_for_script(
            """
            const doc = document.querySelector("#manual-frame")?.contentDocument;
            const paper = doc?.querySelector(".document");
            if (!paper) return null;
            const paperStyle = doc.defaultView.getComputedStyle(paper);
            if (paperStyle.fontSize !== "19px") return null;
            const layout = document.querySelector(".manual-reader-layout");
            const sidebar = document.querySelector(".manual-reader-sidebar").getBoundingClientRect();
            const article = document.querySelector(".manual-reader-document").getBoundingClientRect();
            return {
              fontSize: paperStyle.fontSize,
              measure: paperStyle.maxWidth,
              tocOnLeft: sidebar.left < article.left,
              layoutColumns: getComputedStyle(layout).gridTemplateColumns,
              parentSetting: window.MonadSettings.getPreference("reading-size"),
              frameSetting: doc.documentElement.getAttribute("data-setting-reading-size"),
              frameVariable: doc.documentElement.style.getPropertyValue("--reading-size"),
            };
            """,
            "Reading preferences did not reach the local manual and its contents layout.",
        )
        self.assertEqual(manual["fontSize"], "19px", manual)
        self.assertTrue(manual["tocOnLeft"])

        self.browser.navigate(f"{base_url}/documentation/core.html")
        self.browser.execute(
            """
            [...document.querySelectorAll("a.portal-chip")]
              .find((anchor) => anchor.textContent.includes("Browse Core source"))?.click();
            """
        )
        pane_width = self.wait_for_script(
            """
            const pane = document.querySelector("#source-split-pane");
            return pane?.closest(".site-frame")?.classList.contains("source-pane-open")
              ? Math.round(pane.getBoundingClientRect().width)
              : null;
            """,
            "The preferred Source Desk width did not open with the source pane.",
        )
        self.assertAlmostEqual(pane_width, 520, delta=2)
        self.browser.screenshot(output_dir / "website-settings-source-pane.png")

        self.browser.navigate(f"{base_url}/documentation/editor.html?path=src%2Fmain.c&line=6856&mode=edit")
        editor = self.wait_for_script(
            """
            const source = document.querySelector("#source-text");
            if (!source?.value.length) return null;
            const metadata = document.querySelector("#source-metadata");
            const cursor = document.querySelector("#editor-caret");
            return {
              fontSize: getComputedStyle(source).fontSize,
              metadataOpen: metadata.open,
              cursorPositionDisplay: getComputedStyle(document.querySelector("#cursor-position")).display,
              cursorWidth: getComputedStyle(cursor).width,
            };
            """,
            "Source Desk preferences did not update the loaded editor.",
        )
        self.assertEqual(editor["fontSize"], "20px")
        self.assertTrue(editor["metadataOpen"])
        self.assertEqual(editor["cursorPositionDisplay"], "none")
        self.assertEqual(editor["cursorWidth"], "2px")
        self.browser.execute(
            "window.MonadSettings.setPreference('cursor-position', 'show')"
        )
        self.assertNotEqual(
            self.browser.execute(
                "return getComputedStyle(document.querySelector('#cursor-position')).display"
            ),
            "none",
        )
        self.browser.execute(
            "window.MonadSettings.setPreference('cursor-position', 'hide')"
        )
        self.assertEqual(
            self.browser.execute(
                "return getComputedStyle(document.querySelector('#cursor-position')).display"
            ),
            "none",
        )
        self.browser.execute(
            "window.MonadSettings.setPreference('cursor-shape', 'block')"
        )
        self.assertNotEqual(
            self.browser.execute(
                "return getComputedStyle(document.querySelector('#editor-caret')).width"
            ),
            "2px",
        )
        self.browser.execute(
            "window.MonadSettings.setPreference('cursor-shape', 'line')"
        )
        self.assertEqual(
            self.browser.execute(
                "return getComputedStyle(document.querySelector('#editor-caret')).width"
            ),
            "2px",
        )
        self.browser.execute(
            "window.MonadSettings.setPreference('file-details', 'collapsed')"
        )
        self.assertFalse(
            self.browser.execute(
                "return document.querySelector('#source-metadata').open"
            )
        )
        self.browser.execute(
            "window.MonadSettings.setPreference('file-details', 'expanded')"
        )
        self.assertTrue(
            self.browser.execute(
                "return document.querySelector('#source-metadata').open"
            )
        )

        self.browser.navigate(f"{base_url}/documentation/core.html")
        self.browser.execute(
            "window.MonadSettings.setPreference('source-open-mode', 'page')"
        )
        self.browser.execute(
            """
            [...document.querySelectorAll("a.portal-chip")]
              .find((anchor) => anchor.textContent.includes("Browse Core source"))?.click();
            """
        )
        self.wait_for_script(
            "return location.pathname.endsWith('/documentation/editor.html')",
            "Full-page source-link opening did not navigate out of Core.",
        )

    def test_keyboard_inspector_binds_persists_and_runs_a_command(self):
        storage_key = "monad.keyboard-bindings.v1"
        self.browser.navigate(f"{base_url}/documentation/index.html")
        self.wait_for_script(
            "return document.body?.dataset.page === 'overview' "
            "&& window.MonadKeyboardInspector?.hasContext('overview')",
            "The Guide keyboard command provider did not initialize.",
        )
        previous_bindings = self.browser.execute(
            "return localStorage.getItem(arguments[0]);",
            [storage_key],
        )

        def press_keys(*values):
            actions = [
                {"type": "keyDown", "value": value}
                for value in values
            ]
            actions.extend(
                {"type": "keyUp", "value": value}
                for value in reversed(values)
            )
            self.browser.command(
                "WebDriver:PerformActions",
                {"actions": [{"type": "key", "id": "keyboard", "actions": actions}]},
            )
            self.browser.command("WebDriver:ReleaseActions")

        try:
            self.browser.execute(
                "localStorage.removeItem(arguments[0]);",
                [storage_key],
            )
            self.browser.navigate(f"{base_url}/documentation/index.html")
            self.wait_for_script(
                "return document.body?.dataset.page === 'overview' "
                "&& window.MonadKeyboardInspector?.hasContext('overview')",
                "The Guide did not reload after clearing the test keymap.",
            )
            self.browser.execute(
                "document.querySelector('#keyboard-inspector-button').click();"
            )
            self.wait_for_script(
                """
                const dialog = document.querySelector("dialog.keyboard-inspector");
                return Boolean(dialog?.open && [...dialog.querySelectorAll(
                  ".keyboard-command-run")].some((button) =>
                    button.closest(".keyboard-command-row")?.dataset.commandId === "destination:core"));
                """,
                "The keyboard map did not show the Core explorer command.",
            )
            self.assertTrue(
                self.browser.execute(
                    """
                    const row = document.querySelector(
                      '.keyboard-command-row[data-command-id="destination:history"]');
                    const button = row?.querySelector(".keyboard-command-bind");
                    if (!button) return false;
                    button.click();
                    return true;
                    """
                )
            )
            press_keys("\uE00C")
            self.wait_for_script(
                """
                const status = document.querySelector("#keyboard-inspector-status");
                const row = document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:history"]');
                return Boolean(status?.textContent.includes("cancelled")
                  && row?.querySelector(".keyboard-command-bind")?.textContent === "Bind");
                """,
                "Escape did not cancel shortcut capture.",
            )
            self.assertTrue(
                self.browser.execute(
                    """
                    const row = document.querySelector(
                      '.keyboard-command-row[data-command-id="destination:core"]');
                    const button = row?.querySelector(".keyboard-command-bind");
                    if (!button) return false;
                    button.click();
                    return true;
                    """
                )
            )
            self.wait_for_script(
                """
                const row = document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:core"]');
                const button = row?.querySelector(".keyboard-command-bind");
                return button?.textContent === "Press shortcut…"
                  && button.getAttribute("aria-pressed") === "true"
                  && row.classList.contains("is-binding");
                """,
                "The selected command did not visibly enter shortcut capture mode.",
            )
            press_keys("x")
            self.wait_for_script(
                """
                const status = document.querySelector("#keyboard-inspector-status");
                const button = document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:core"] .keyboard-command-bind');
                return Boolean(status?.textContent.includes("Use Ctrl+Alt+letter")
                  && button?.textContent === "Press shortcut…");
                """,
                "An unsupported bare key did not leave capture active with guidance.",
            )
            press_keys("\uE009", "\uE00A", "q")
            self.wait_for_script(
                """
                const status = document.querySelector("#keyboard-inspector-status");
                const row = document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:core"]');
                return Boolean(status?.textContent.includes("assigned to")
                  && row?.querySelector(".keyboard-command-current-binding")
                    ?.textContent === "Ctrl + Alt + Q");
                """,
                "Binding Ctrl+Alt+Q did not update the command map.",
            )
            saved = self.browser.execute(
                """
                const saved = JSON.parse(localStorage.getItem(arguments[0]) || "{}");
                return Object.values(saved).some((context) =>
                  Object.values(context || {}).some((binding) =>
                    binding?.key === "q" && binding.ctrl && binding.alt));
                """,
                [storage_key],
            )
            self.assertTrue(saved, "The captured shortcut was not persisted locally.")

            self.browser.execute(
                "document.querySelector('.keyboard-inspector-close').click();"
            )
            press_keys("\uE009", "\uE00A", "q")
            self.wait_for_script(
                "return location.pathname.endsWith('/documentation/core.html')",
                "The custom shortcut did not execute its Core explorer command.",
            )

            self.browser.navigate(f"{base_url}/documentation/index.html")
            self.wait_for_script(
                "return document.body?.dataset.page === 'overview' "
                "&& window.MonadKeyboardInspector?.hasContext('overview')",
                "The Guide did not reload for the persistence check.",
            )
            self.browser.execute(
                "document.querySelector('#keyboard-inspector-button').click();"
            )
            persisted_label = self.wait_for_script(
                """
                const row = document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:core"]');
                return row?.querySelector(".keyboard-command-current-binding")
                  ?.textContent === "Ctrl + Alt + Q";
                """,
                "The custom shortcut was lost after reloading the Guide.",
            )
            self.assertTrue(persisted_label)

            self.assertTrue(
                self.browser.execute(
                    """
                    const row = document.querySelector(
                      '.keyboard-command-row[data-command-id="destination:history"]');
                    const button = row?.querySelector(".keyboard-command-bind");
                    if (!button) return false;
                    button.click();
                    return true;
                    """
                )
            )
            press_keys("\uE009", "\uE00A", "q")
            self.wait_for_script(
                """
                const rows = [...document.querySelectorAll(".keyboard-command-row")];
                const bindingFor = (id) => rows.find((row) => row.dataset.commandId === id)
                  ?.querySelector(".keyboard-command-current-binding")?.textContent;
                return bindingFor("destination:core") === "Unbound"
                  && bindingFor("destination:history") === "Ctrl + Alt + Q"
                  && document.querySelector("#keyboard-inspector-status")
                    ?.textContent.includes("reassigned to");
                """,
                "Reusing a chord did not replace its previous command binding.",
            )
            self.browser.execute(
                "document.querySelector('.keyboard-inspector-close').click();"
            )
            press_keys("\uE009", "\uE00A", "q")
            self.wait_for_script(
                "return location.pathname.endsWith('/documentation/history.html')",
                "The reassigned shortcut did not run the History command.",
            )

            self.browser.navigate(f"{base_url}/documentation/index.html")
            self.wait_for_script(
                "return document.body?.dataset.page === 'overview' "
                "&& window.MonadKeyboardInspector?.hasContext('overview')",
                "The Guide did not reload for the reset check.",
            )
            self.browser.execute(
                "document.querySelector('#keyboard-inspector-button').click();"
            )
            self.wait_for_script(
                "return document.querySelector('dialog.keyboard-inspector')?.open",
                "The keyboard map did not reopen for reset.",
            )
            self.browser.execute(
                """
                const row = document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:core"]');
                row?.querySelector(".keyboard-command-bind")?.click();
                """
            )
            self.wait_for_script(
                """
                return document.querySelector(
                  '.keyboard-command-row[data-command-id="destination:core"] .keyboard-command-bind')
                  ?.textContent === "Press shortcut…";
                """,
                "The command did not enter capture mode before reset.",
            )
            self.browser.execute(
                "document.querySelector('#keyboard-inspector-reset').click();"
            )
            reset_state = self.wait_for_script(
                """
                const rows = [...document.querySelectorAll(".keyboard-command-row")];
                const bindingFor = (id) => rows.find((row) => row.dataset.commandId === id)
                  ?.querySelector(".keyboard-command-current-binding")?.textContent;
                return document.querySelector("#keyboard-inspector-status")
                    ?.textContent.includes("reset")
                  && bindingFor("destination:core") === "Unbound"
                  && bindingFor("destination:history") === "Unbound"
                  && !rows.some((row) => row.classList.contains("is-binding"));
                """,
                "Reset did not clear assignments and cancel a pending capture.",
            )
            self.assertTrue(reset_state)
            self.assertTrue(
                self.browser.execute(
                    """
                    const saved = JSON.parse(localStorage.getItem(arguments[0]) || "{}");
                    return !Object.hasOwn(saved, "overview");
                    """,
                    [storage_key],
                ),
                "Reset did not remove the Guide's persisted bindings.",
            )
        finally:
            self.browser.execute(
                """
                if (arguments[1] === null) localStorage.removeItem(arguments[0]);
                else localStorage.setItem(arguments[0], arguments[1]);
                """,
                [storage_key, previous_bindings],
            )

    def test_keyboard_shortcuts_open_the_expected_overlays_and_navigate_results(self):
        self.browser.execute(
            """
            document.body.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              ctrlKey: true,
              bubbles: true,
              cancelable: true,
            }));
            return true;
            """
        )
        overlay = self.wait_for_script(
            """
            const dialog = document.querySelector("dialog.arraybox-keyboard-dialog");
            if (!dialog?.open) return null;
            return {
              modal: dialog.matches(":modal"),
              backdrop: getComputedStyle(dialog, "::backdrop").backdropFilter,
              keyboardLanguage: dialog.querySelector(".array-keyboard-logo")?.alt || "",
            };
            """,
            "Ctrl+K did not open the full-screen ArrayBox keyboard.",
        )
        self.assertTrue(overlay["modal"])
        self.assertIn("blur(", overlay["backdrop"])
        self.assertEqual(overlay["keyboardLanguage"], "APL")
        theme_colors = self.browser.execute(
            """
            const original = window.MonadThemes.current().id;
            const alternate = window.MonadThemes.themes.find(
              (theme) => theme.id !== original);
            window.MonadThemes.apply(alternate.id, {
              persist: false,
              broadcast: false,
            });
            const root = getComputedStyle(document.documentElement);
            const dialogElement = document.querySelector(
              "dialog.arraybox-keyboard-dialog");
            const dialog = getComputedStyle(dialogElement);
            const swatch = document.createElement("span");
            document.body.append(swatch);
            swatch.style.backgroundColor = root.getPropertyValue("--paper-raised");
            const expectedSurface = getComputedStyle(swatch).backgroundColor;
            swatch.style.color = root.getPropertyValue("--ink");
            const expectedForeground = getComputedStyle(swatch).color;
            swatch.remove();
            const colors = {
              surface: getComputedStyle(
                dialogElement.querySelector(".array-keyboard-overlay")).backgroundColor,
              expectedSurface,
              foreground: getComputedStyle(
                dialogElement.querySelector(".array-keyboard-title")).color,
              expectedForeground,
              accent: dialog.getPropertyValue("--syntax-function").trim(),
              expectedAccent: root.getPropertyValue("--pine").trim(),
            };
            window.MonadThemes.apply(original, {
              persist: false,
              broadcast: false,
            });
            return colors;
            """
        )
        self.assertEqual(theme_colors["surface"], theme_colors["expectedSurface"])
        self.assertEqual(theme_colors["foreground"], theme_colors["expectedForeground"])
        self.assertEqual(theme_colors["accent"], theme_colors["expectedAccent"])
        output = serve.REPOSITORY_ROOT / "build" / "test"
        output.mkdir(parents=True, exist_ok=True)
        self.browser.screenshot(output / "arraybox-keyboard-overlay.png")
        reference = self.browser.execute(
            """
            const link = [...document.querySelectorAll(
              "dialog.arraybox-keyboard-dialog a[href]")].find((anchor) => {
                const url = new URL(anchor.href);
                return url.origin === "https://dfns.dyalog.com"
                  && url.pathname === "/n_keyboards.htm";
              });
            if (!link) return null;
            const navigationAllowed = link.dispatchEvent(new MouseEvent("click", {
              bubbles: true,
              cancelable: true,
              view: window,
            }));
            const reader = document.querySelector("dialog.arraybox-reference-dialog");
            return {
              navigationAllowed,
              readerOpen: reader?.open || false,
              modal: reader?.matches(":modal") || false,
              source: reader?.querySelector("iframe")?.src || "",
              target: link.target,
            };
            """
        )
        self.assertIsNotNone(reference)
        self.assertFalse(reference["navigationAllowed"])
        self.assertTrue(reference["readerOpen"])
        self.assertTrue(reference["modal"])
        self.assertEqual(
            reference["source"],
            "https://dfns.dyalog.com/n_keyboards.htm",
        )
        self.assertEqual(reference["target"], "_self")
        self.browser.screenshot(output / "dyalog-reference-reader.png")
        self.browser.execute(
            "document.querySelector('.arraybox-reference-close').click();"
        )
        self.wait_for_script(
            "return !document.querySelector('dialog.arraybox-reference-dialog')?.open",
            "The in-app Dyalog keyboard reference did not close.",
        )
        self.browser.execute(
            """
            const dialog = document.querySelector("dialog.arraybox-keyboard-dialog");
            dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
            """
        )
        self.wait_for_script(
            "return !document.querySelector('dialog.arraybox-keyboard-dialog')?.open",
            "The ArrayBox keyboard did not close through its dialog cancel path.",
        )

        self.browser.execute(
            """
            document.querySelector("#keyboard-inspector-button").click();
            """
        )
        self.wait_for_script(
            "return document.querySelector('dialog.keyboard-inspector')?.open",
            "The existing shortcut inspector is no longer reachable from its header button.",
        )
        self.browser.execute(
            "document.querySelector('.keyboard-inspector-close').click();"
        )
        self.browser.execute(
            """
            document.querySelector('[data-unicode-open="core-search-query"]').click();
            """
        )
        self.wait_for_script(
            "return document.querySelector('dialog.unicode-dialog')?.open",
            "The existing Monad glyph workbench no longer opens from Core search.",
        )
        self.browser.execute(
            "document.querySelector('dialog.unicode-dialog .unicode-dialog-close').click();"
        )

        self.browser.execute(
            """
            document.body.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              metaKey: true,
              bubbles: true,
              cancelable: true,
            }));
            return true;
            """
        )
        self.wait_for_script(
            "return document.querySelector('#guide-command-palette')?.open",
            "Meta+K did not open global search.",
        )
        self.browser.execute(
            """
            const input = document.querySelector("#guide-palette-input");
            input.value = "/page";
            input.dispatchEvent(new Event("input", { bubbles: true }));
            """
        )
        self.wait_for_script(
            "return document.querySelectorAll('#guide-palette-results [role=\"option\"]').length > 2",
            "Global search did not populate full-screen destination results.",
        )

        def selected_result():
            return self.browser.execute(
                """
                const options = [...document.querySelectorAll(
                  '#guide-palette-results [role="option"]')];
                return options.findIndex((option) =>
                  option.getAttribute("aria-selected") === "true");
                """
            )

        self.assertEqual(selected_result(), 0)
        self.browser.execute(
            """
            document.querySelector("#guide-palette-input").dispatchEvent(
              new KeyboardEvent("keydown", {
                key: "n", metaKey: true, bubbles: true, cancelable: true,
              })
            );
            """
        )
        self.assertEqual(selected_result(), 1)
        self.browser.execute(
            """
            document.querySelector("#guide-palette-input").dispatchEvent(
              new KeyboardEvent("keydown", {
                key: "p", metaKey: true, bubbles: true, cancelable: true,
              })
            );
            """
        )
        self.assertEqual(selected_result(), 0)
        self.browser.execute(
            """
            const input = document.querySelector("#guide-palette-input");
            input.dispatchEvent(new KeyboardEvent("keydown", {
              key: "n", metaKey: true, bubbles: true, cancelable: true,
            }));
            input.dispatchEvent(new KeyboardEvent("keydown", {
              key: "j", metaKey: true, bubbles: true, cancelable: true,
            }));
            """
        )
        self.wait_for_script(
            "return location.pathname.endsWith('/documentation/core.html')",
            "Meta+J did not open the selected global-search result.",
        )

    def test_alt_k_promotes_embedded_glyph_workbench_and_restores_source_desk(self):
        self.browser.navigate(f"{base_url}/documentation/index.html")
        self.wait_for_script(
            "return Boolean(document.querySelector('dialog.keyboard-inspector'))",
            "The top-level documentation shell did not load its keyboard overlay.",
        )
        self.browser.execute(
            """
            const sourceDesk = document.createElement("iframe");
            sourceDesk.id = "glyph-workbench-source-desk";
            sourceDesk.title = "Embedded Source Desk regression";
            sourceDesk.style.cssText =
              "position:fixed;left:20px;top:20px;width:900px;height:700px";
            sourceDesk.src =
              "/documentation/editor.html?path=documentation/core.html&line=1&mode=read";
            sourceDesk.dataset.originalStyle = sourceDesk.getAttribute("style");
            document.body.append(sourceDesk);
            return true;
            """
        )
        self.wait_for_script(
            """
            const editor = document.querySelector("#glyph-workbench-source-desk");
            const preview = editor?.contentDocument?.querySelector("#html-page-preview-frame");
            return Boolean(preview?.contentDocument?.querySelector("#core-search-query")
              && typeof preview.contentWindow.MonadUnicode?.attach === "function");
            """,
            "The embedded Source Desk did not render the Core search page.",
        )
        self.browser.execute(
            """
            const editor = document.querySelector("#glyph-workbench-source-desk");
            const preview = editor.contentDocument.querySelector("#html-page-preview-frame");
            const input = preview.contentDocument.querySelector("#core-search-query");
            input.focus();
            input.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              altKey: true,
              bubbles: true,
              cancelable: true,
            }));
            return true;
            """
        )
        workbench = self.wait_for_script(
            """
            const modal = document.querySelector(
              "dialog.unicode-dialog.unicode-dialog--promoted");
            const editor = document.querySelector("#glyph-workbench-source-desk");
            const preview = editor?.contentDocument?.querySelector("#html-page-preview-frame");
            if (!modal?.open) return null;
            return {
              modal: modal.matches(":modal"),
              backdrop: getComputedStyle(modal, "::backdrop").backdropFilter,
              previewLoaded: Boolean(preview?.contentDocument?.querySelector("#core-search-query")),
              modalWidth: modal.getBoundingClientRect().width,
              sourceDeskStayedPut: editor.parentElement === document.body
                && editor.getAttribute("style") === editor.dataset.originalStyle,
            };
            """,
            "Alt+K did not promote the embedded glyph workbench.",
            timeout=10,
        )
        self.assertTrue(workbench["modal"])
        self.assertIn("blur(", workbench["backdrop"])
        self.assertGreater(workbench["modalWidth"], 1260)
        self.assertTrue(workbench["sourceDeskStayedPut"])
        self.browser.screenshot(
            serve.REPOSITORY_ROOT
            / "build"
            / "test"
            / "alt-k-promoted-glyph-workbench.png"
        )
        self.browser.execute(
            """
            const modal = document.querySelector(
              "dialog.unicode-dialog.unicode-dialog--promoted");
            const editor = document.querySelector("#glyph-workbench-source-desk");
            const preview = editor.contentDocument.querySelector("#html-page-preview-frame");
            const page = preview.contentDocument;
            page.querySelector("#core-search-query").value = "";
            modal.querySelector(
              '.unicode-glyph-key[title^="Greek small letter alpha"]'
            ).click();
            """
        )
        restored = self.wait_for_script(
            """
            const editor = document.querySelector("#glyph-workbench-source-desk");
            const preview = editor?.contentDocument?.querySelector("#html-page-preview-frame");
            const input = preview?.contentDocument?.querySelector("#core-search-query");
            return Boolean(editor
              && editor.parentElement === document.body
              && editor.getAttribute("style") === editor.dataset.originalStyle
              && input?.value === "α"
              && !document.querySelector("dialog.unicode-dialog--promoted")
              && !preview.contentDocument.querySelector(
                'dialog.unicode-dialog[data-glyph-workbench-pending="true"]'));
            """,
            "Inserting a glyph did not restore the embedded dialog and preserve insertion.",
        )
        self.assertTrue(restored)
        self.browser.execute(
            'document.querySelector("#glyph-workbench-source-desk").remove();'
        )

    def test_source_desk_shortcuts_open_glyph_workbench_and_commands(self):
        self.browser.navigate(f"{base_url}/documentation/editor.html")
        self.wait_for_script(
            """
            return Boolean(document.querySelector("#source-text")
              && document.querySelector("#command-palette")
              && document.querySelector("#shortcut-dialog")
              && window.MonadUnicode?.open);
            """,
            "The standalone Source Desk did not load its command and glyph workbenches.",
        )
        self.browser.execute(
            """
            document.body.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              ctrlKey: true,
              bubbles: true,
              cancelable: true,
            }));
            """
        )
        keyboard = self.wait_for_script(
            """
            const dialog = document.querySelector("#command-palette");
            if (!dialog?.open) return null;
            return {
              modal: dialog.matches(":modal"),
              input: dialog.querySelector("#palette-input")?.type,
            };
            """,
            "Ctrl+K outside the source buffer did not open the command palette.",
        )
        self.assertTrue(keyboard["modal"])
        self.assertEqual(keyboard["input"], "search")
        self.browser.execute(
            'document.querySelector("#close-palette").click();'
        )
        self.wait_for_script(
            "return !document.querySelector('#command-palette')?.open",
            "The Source Desk command palette did not close.",
        )
        self.browser.execute(
            """
            document.body.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              altKey: true,
              bubbles: true,
              cancelable: true,
            }));
            """
        )
        self.wait_for_script(
            "return document.querySelector('dialog.unicode-dialog')?.open",
            "Alt+K in the Source Desk did not open Unicode input.",
        )
        self.browser.execute(
            'document.querySelector(".unicode-dialog-close").click();'
        )
        self.wait_for_script(
            "return !document.querySelector('dialog.unicode-dialog')?.open",
            "The Source Desk glyph workbench did not close.",
        )
        self.browser.execute(
            """
            document.body.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              metaKey: true,
              bubbles: true,
              cancelable: true,
            }));
            """
        )
        self.wait_for_script(
            "return document.querySelector('#command-palette')?.open",
            "Meta+K in the Source Desk did not open global commands.",
        )

    def test_documentation_meta_k_opens_global_search(self):
        self.browser.navigate(
            f"{base_url}/documentation/reader.html?manual=mark%2Findex.html"
        )
        self.wait_for_script(
            """
            return Boolean(document.querySelector("#manual-command-palette")
              && document.querySelector("#manual-frame")
              && window.MonadPaletteUI);
            """,
            "The Documentation reader did not load its palette controls.",
        )
        self.browser.execute(
            """
            document.body.dispatchEvent(new KeyboardEvent("keydown", {
              key: "k",
              metaKey: true,
              bubbles: true,
              cancelable: true,
            }));
            """
        )
        self.wait_for_script(
            "return document.querySelector('#manual-command-palette')?.open",
            "Meta+K in Documentation did not open global search.",
        )
        self.browser.execute(
            'document.querySelector("#manual-command-close").click();'
        )

    def test_documentation_source_citation_opens_exact_location_in_companion_pane(self):
        previous_open_mode = self.browser.execute(
            "return localStorage.getItem('monad.site-preference.source-open-mode');"
        )
        self.addCleanup(
            lambda: self.browser.execute(
                """
                if (arguments[0] === null) {
                  localStorage.removeItem("monad.site-preference.source-open-mode");
                } else {
                  localStorage.setItem("monad.site-preference.source-open-mode", arguments[0]);
                }
                """,
                [previous_open_mode],
            )
        )
        self.browser.execute(
            "window.MonadSettings.setPreference('source-open-mode', 'split');"
        )
        self.browser.navigate(
            f"{base_url}/documentation/reader.html?manual=mark%2Fcompiler.html"
            f"&source-pane-regression={time.time_ns()}#doc.compiler.entry"
        )
        citation = self.wait_for_script(
            """
            const doc = document.querySelector('#manual-frame')?.contentDocument;
            const link = doc?.querySelector('.source-evidence a.source-location-link');
            const inline = doc?.querySelector(
              '.source-location-inline[data-source-path="src/reader.c"]');
            if (!link) return null;
            const url = new URL(link.href);
            return {
              path: url.searchParams.get('path'),
              line: url.searchParams.get('line'),
              icon: Boolean(link.querySelector('.source-location-icon')),
              inlinePath: inline?.dataset.sourcePath || '',
              inlineLine: inline?.dataset.sourceLine || '',
            };
            """,
            "The source-linked compiler manual did not render.",
        )
        self.assertEqual(citation["path"], "src/main.c")
        self.assertEqual(citation["line"], "6856")
        self.assertTrue(citation["icon"])
        self.assertEqual(citation["inlinePath"], "src/reader.c")
        self.assertEqual(citation["inlineLine"], "18939")
        self.browser.execute(
            """
            document.querySelector('#manual-frame').contentDocument
              .querySelector('.source-evidence a').click();
            """
        )
        opened = self.wait_for_script(
            """
            const host = document.querySelector('.site-frame');
            const frame = document.querySelector('#source-editor-frame');
            if (!host?.classList.contains('source-pane-open') || !frame?.src) return null;
            const url = new URL(frame.src);
            return {
              path: url.searchParams.get('path'),
              line: url.searchParams.get('line'),
              paneOnly: !document.querySelector('.portal-header'),
            };
            """,
            "The source citation did not open inside the companion Source Desk pane.",
        )
        self.assertEqual(
            opened,
            {"path": "src/main.c", "line": "6856", "paneOnly": True},
        )
        source_state = self.wait_for_script(
            """
            const doc = document.querySelector('#source-editor-frame')?.contentDocument;
            const source = doc?.querySelector('.source-text');
            const cursor = doc?.querySelector('#cursor-position')?.textContent || '';
            return source?.value.length && cursor.startsWith('Ln 6856,')
              ? {length: source.value.length, cursor} : null;
            """,
            "Source Desk did not load the cited file at the requested line.",
        )
        self.assertGreater(source_state["length"], 0)
        self.assertEqual(source_state["cursor"], "Ln 6856, Col 1")
        output = serve.REPOSITORY_ROOT / "build" / "test"
        output.mkdir(parents=True, exist_ok=True)
        self.browser.screenshot(output / "documentation-source-pane.png")

    def test_shared_navigation_has_accessible_local_icons(self):
        output = serve.REPOSITORY_ROOT / "build" / "test"
        output.mkdir(parents=True, exist_ok=True)
        pages = {
            "index.html": "overview",
            "core.html": "core",
            "history.html": "history",
            "changelog.html": "changelog",
            "blog.html": "blog",
            "downloads.html": "downloads",
            "settings.html": "settings",
            "shortcuts.html": "shortcuts",
        }
        for page, destination in pages.items():
            with self.subTest(page=page):
                self.browser.navigate(f"{base_url}/documentation/{page}")
                state = self.wait_for_script(
                    """
                    const links = [...document.querySelectorAll(
                      '.portal-nav a[data-destination]')];
                    const actions = [...document.querySelectorAll(
                      '.portal-actions button, .portal-actions a')];
                    if (!links.length) return null;
                    const missingIcons = links
                      .filter((link) => {
                        const icon = link.querySelector('.portal-nav-icon[aria-hidden="true"]');
                        return !icon?.querySelector('svg.monad-icon path[d]');
                      })
                      .map((link) => link.dataset.destination);
                    const iconColors = new Set(links.map((link) =>
                      getComputedStyle(link.querySelector('.portal-nav-icon')).color
                    ));
                    const unnamedActions = actions
                      .filter((action) => !action.getAttribute('aria-label')
                        && !action.textContent.trim())
                      .length;
                    return {
                      links: links.length,
                      missingIcons,
                      iconColors: iconColors.size,
                      active: links.some((link) =>
                        link.dataset.destination === arguments[0]
                          && link.getAttribute('aria-current') === 'page')
                        || Boolean(document.querySelector(
                          `.portal-actions [data-destination="${arguments[0]}"][aria-current="page"]`
                        )),
                      actions: actions.length,
                      actionIcons: [...document.querySelectorAll(
                        '.portal-actions .portal-action-icon')]
                        .filter((icon) => icon.querySelector('svg.monad-icon path[d]')).length,
                      unnamedActions,
                    };
                    """,
                    f"The shared website navigation did not render on {page}.",
                    arguments=[destination],
                )
                self.assertGreater(state["links"], 0)
                self.assertEqual(state["missingIcons"], [], page)
                self.assertGreaterEqual(state["iconColors"], 4, page)
                self.assertTrue(state["active"], page)
                self.assertGreaterEqual(state["actions"], 4)
                self.assertEqual(state["actionIcons"], 4, page)
                self.assertEqual(state["unnamedActions"], 0, page)
        self.browser.navigate(f"{base_url}/documentation/index.html")
        self.browser.screenshot(output / "website-homepage-quality.png")

    def test_info_reader_loads_local_manual_library(self):
        output = serve.REPOSITORY_ROOT / "build" / "test"
        output.mkdir(parents=True, exist_ok=True)
        self.browser.navigate(f"{base_url}/documentation/info.html")
        state = self.wait_for_script(
            """
            const count = Number.parseInt(
              document.querySelector('#info-manual-count')?.textContent || '', 10);
            const manuals = document.querySelectorAll('#info-manual-list > *').length;
            const article = document.querySelector('#info-article');
            return Number.isFinite(count) && count > 0 && manuals > 0 && article
              ? {count, manuals, title: document.title} : null;
            """,
            "The local GNU Info manual library did not render.",
        )
        self.assertGreaterEqual(state["count"], 1)
        self.assertGreaterEqual(state["manuals"], 1)
        self.browser.screenshot(output / "website-info-reader.png")

    def test_one_field_searches_names_types_paths_and_opens_source(self):
        output_dir = serve.REPOSITORY_ROOT / "build" / "test"
        output_dir.mkdir(parents=True, exist_ok=True)

        self.set_query("map")
        self.wait_for_result_name("map")
        self.assertTrue(
            self.browser.execute(
                "return document.querySelector('.core-directory').hidden"
            )
        )
        self.browser.screenshot(output_dir / "core-explorer-name-search.png")
        self.browser.execute(
            "document.querySelector('[data-unicode-open=\"core-search-query\"]').click()"
        )
        self.wait_for_script(
            "return document.querySelector('dialog.unicode-dialog')?.open",
            "The Core search Glyphs control did not open the Unicode workbench.",
        )
        self.browser.execute(
            "document.querySelector('dialog.unicode-dialog .unicode-dialog-close').click()"
        )

        self.set_query("(a → b) → List a → List b")
        self.wait_for_result_name("map")

        self.set_query("core/Control/Arrow.mon")
        self.wait_for_script(
            """
            const locations = [...document.querySelectorAll('.core-search-result-location')];
            return locations.some((node) => node.textContent.includes(arguments[0]));
            """,
            "A source-path query did not narrow to the requested Core file.",
            arguments=["core/Control/Arrow.mon"],
        )

        self.set_query("map :: (a → b) → List a → List b")
        self.wait_for_result_name("map")

        self.set_query("map ::")
        self.wait_for_script(
            "return document.querySelector('#core-search-status')?.textContent.includes('Keep typing')",
            "An incomplete type query did not stay in the live-search state.",
        )

        self.set_query("")
        self.wait_for_script(
            "return !document.querySelector('.core-directory').hidden",
            "Clearing the unified query did not restore the full Core index.",
        )
        self.assertTrue(
            self.browser.execute("return document.querySelector('#core-search-results').hidden")
        )

        self.set_query("map")
        self.wait_for_result_name("map")
        selected_path = self.browser.execute(
            """
            const input = document.querySelector('#core-search-query');
            input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }));
            const option = document.getElementById(input.getAttribute('aria-activedescendant'));
            return option ? new URL(option.href).searchParams.get('path') : null;
            """
        )
        self.assertTrue(selected_path)
        self.browser.execute(
            """
            document.querySelector('#core-search-query').dispatchEvent(
              new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
            );
            """
        )
        self.wait_for_script(
            "return document.querySelector('.site-frame')?.classList.contains('source-pane-open')",
            "Enter did not open the selected Core source result in Source Desk.",
        )
        opened_path = self.wait_for_script(
            """
            const frame = document.querySelector('#source-editor-frame');
            if (!frame?.contentDocument?.querySelector('#current-path')?.textContent) return null;
            return new URL(frame.src).searchParams.get('path');
            """,
            "The selected declaration did not load in Source Desk.",
        )
        self.assertEqual(opened_path, selected_path)

        self.wait_for_script(
            """
            const frame = document.querySelector('#source-editor-frame');
            return Boolean(frame?.contentDocument?.querySelector('.source-text')?.value.length);
            """,
            "The selected source file did not finish loading.",
        )
        toolbar = self.wait_for_script(
            """
            const frame = document.querySelector('#source-editor-frame');
            const bar = frame?.contentDocument?.querySelector('.editor-toolbar');
            if (!bar || !bar.clientWidth) return null;
            const icon = bar.querySelector('.editor-toolbar-icon');
            return {
              width: bar.clientWidth,
              scrollWidth: bar.scrollWidth,
              overflowX: getComputedStyle(bar).overflowX,
              iconColor: icon ? getComputedStyle(icon).color : '',
              path: frame.contentDocument.querySelector('#current-path')?.textContent || '',
            };
            """,
            "The embedded Source Desk toolbar did not become available.",
        )
        self.assertLessEqual(toolbar["scrollWidth"], toolbar["width"])
        self.assertNotEqual(toolbar["overflowX"], "auto")
        self.assertNotEqual(toolbar["iconColor"], "rgb(0, 0, 0)")

        self.browser.screenshot(output_dir / "core-explorer-source-pane.png")

        self.browser.command(
            "WebDriver:SetWindowRect",
            {"width": 1568, "height": 220},
        )
        self.browser.execute(
            """
            document.body.style.margin = '0';
            document.body.style.padding = '0';
            document.body.replaceChildren();
            const frame = document.createElement('iframe');
            frame.id = 'toolbar-regression-frame';
            frame.style.cssText = 'display:block;width:100vw;height:100vh;border:0';
            frame.src = '/documentation/editor.html?path=core%2FSyntax%2FAgda%2FBuiltin%2FNat.mon&line=1&mode=read';
            document.body.append(frame);
            return true;
            """
        )
        toolbar = self.wait_for_script(
            """
            const frame = document.querySelector('#toolbar-regression-frame');
            const bar = frame?.contentDocument?.querySelector('.editor-toolbar');
            if (!bar || !bar.clientWidth
                || !frame.contentDocument.querySelector('#current-path')?.textContent.includes('Nat.mon')) {
              return null;
            }
            const icon = bar.querySelector('.editor-toolbar-icon');
            return {
              width: bar.clientWidth,
              scrollWidth: bar.scrollWidth,
              overflowX: getComputedStyle(bar).overflowX,
              iconColor: icon ? getComputedStyle(icon).color : '',
            };
            """,
            "The full-width embedded toolbar did not load.",
        )
        self.assertLessEqual(toolbar["scrollWidth"], toolbar["width"])
        self.assertNotEqual(toolbar["overflowX"], "auto")
        self.assertNotEqual(toolbar["iconColor"], "rgb(0, 0, 0)")
        self.browser.screenshot(output_dir / "core-editor-toolbar.png")


if __name__ == "__main__":
    unittest.main()
