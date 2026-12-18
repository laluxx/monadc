"""Scriptable HTTP API contracts exercised against the real repository."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from documentation import serve


class PublicApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request_json(self, path):
        request = urllib.request.Request(f"{self.base_url}{path}")
        try:
            response = urllib.request.urlopen(request, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            body = response.read()
            self.assertEqual(response.headers.get_content_type(), "application/json")
            return response.status, json.loads(body)

    def test_api_index_is_machine_readable_and_discloses_real_capabilities(self):
        status, catalog = self.request_json("/__api")
        self.assertEqual(status, 200)
        self.assertEqual(catalog["contract"], "monad.docs-api.v1")
        endpoints = catalog["endpoints"]
        keys = [(item["method"], item["path"]) for item in endpoints]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(item.get("summary") for item in endpoints))
        self.assertIn(("GET", "/__api/type-search"), keys)
        self.assertIn(("GET", "/__api/archive-member"), keys)
        self.assertIn(("POST", "/__api/save"), keys)
        save = next(item for item in endpoints if item["path"] == "/__api/save")
        self.assertTrue(save["requires_origin"])
        self.assertEqual(save["json"], ["path", "sha256", "content"])
        self.assertTrue(any("type-search" in item["curl"] for item in catalog["examples"]))

        status, capabilities = self.request_json("/__api/repl/capabilities")
        self.assertEqual(status, 200)
        self.assertFalse(capabilities["available"])
        self.assertEqual(capabilities["contract"], "monad.repl.v1")

    def test_real_type_search_resolves_map_to_its_exact_source_line(self):
        query = urllib.parse.urlencode({"q": "(a -> b) -> List a -> List b"})
        status, result = self.request_json(f"/__api/type-search?{query}")
        self.assertEqual(status, 200)
        match = next(item for item in result["results"] if item["name"] == "map")
        self.assertGreaterEqual(match["line"], 1)

        source_query = urllib.parse.urlencode({"path": match["path"]})
        source_status, source = self.request_json(f"/__api/source?{source_query}")
        self.assertEqual(source_status, 200)
        self.assertEqual(source["path"], match["path"])
        source_lines = source["content"].splitlines()
        self.assertLessEqual(match["line"], len(source_lines))
        self.assertTrue(source_lines[match["line"] - 1].startswith("map :"))

    def test_repeated_type_variables_match_real_binary_core_declarations(self):
        query = urllib.parse.urlencode({"q": "a -> a -> a"})
        status, result = self.request_json(f"/__api/type-search?{query}")
        self.assertEqual(status, 200)
        matches = {
            item["name"]: item
            for item in result["results"]
            if item["name"] in {"min", "max", "map"}
        }
        self.assertEqual(set(matches), {"min", "max"})
        self.assertEqual(matches["min"]["signature"], "a -> a -> a")
        self.assertEqual(matches["max"]["signature"], "a -> a -> a")

        source_query = urllib.parse.urlencode({"path": matches["min"]["path"]})
        source_status, source = self.request_json(f"/__api/source?{source_query}")
        self.assertEqual(source_status, 200)
        declaration = source["content"].splitlines()[matches["min"]["line"] - 1]
        self.assertTrue(declaration.strip().startswith("min"))

    def test_unicode_name_and_type_queries_return_real_core_results(self):
        unicode_query = urllib.parse.urlencode({"q": "U+03BB"})
        status, unicode_result = self.request_json(f"/__api/unicode-search?{unicode_query}")
        self.assertEqual(status, 200)
        self.assertEqual(unicode_result["results"][0]["character"], "λ")
        self.assertEqual(unicode_result["results"][0]["codepoint"], "U+03BB")

        symbol_query = urllib.parse.urlencode({"q": "map"})
        status, symbols = self.request_json(f"/__api/core-symbol-search?{symbol_query}")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["name"] == "map" for item in symbols["results"]))

        type_query = urllib.parse.urlencode({"q": "(α → β) → List α → List β"})
        status, typed = self.request_json(f"/__api/type-search?{type_query}")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["name"] == "map" for item in typed["results"]))

    def test_unicode_name_search_resolves_lambda_and_rejects_surrogates(self):
        name_query = urllib.parse.urlencode({"q": "Greek small letter lambda"})
        status, named = self.request_json(f"/__api/unicode-search?{name_query}")
        self.assertEqual(status, 200)
        lambda_record = next(
            item for item in named["results"] if item["character"] == "λ"
        )
        self.assertEqual(lambda_record["codepoint"], "U+03BB")

        scalar_query = urllib.parse.urlencode({"q": "U+D800"})
        status, invalid = self.request_json(f"/__api/unicode-search?{scalar_query}")
        self.assertEqual(status, 400)
        self.assertIn("scalar value", invalid["error"])

    def test_type_search_empty_and_maximum_query_boundaries(self):
        empty_query = urllib.parse.urlencode({"q": "  "})
        status, empty = self.request_json(f"/__api/type-search?{empty_query}")
        self.assertEqual(status, 200)
        self.assertEqual(empty["query"], "")
        self.assertEqual(empty["count"], 0)
        self.assertEqual(empty["results"], [])

        maximum = "x" * 240
        accepted_query = urllib.parse.urlencode({"q": maximum})
        status, accepted = self.request_json(f"/__api/type-search?{accepted_query}")
        self.assertEqual(status, 200)
        self.assertEqual(accepted["query"], maximum)
        self.assertEqual(accepted["count"], 0)

        oversized_query = urllib.parse.urlencode({"q": maximum + "x"})
        status, rejected = self.request_json(f"/__api/type-search?{oversized_query}")
        self.assertEqual(status, 400)
        self.assertIn("240 characters", rejected["error"])

    def test_incomplete_type_query_is_a_json_client_error(self):
        query = urllib.parse.urlencode({"q": "map ::"})
        status, response = self.request_json(f"/__api/type-search?{query}")
        self.assertEqual(status, 400)
        self.assertIn("type after", response["error"])


if __name__ == "__main__":
    unittest.main()
