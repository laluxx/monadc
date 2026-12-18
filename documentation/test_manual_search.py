import tempfile
import unittest
from pathlib import Path

from documentation.manual_search import search_manual


class ManualSearchTests(unittest.TestCase):
    def test_heading_permalink_glyph_is_not_indexed_as_title(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "page.html").write_text(
                '<div class="document"><section id="sigma">'
                '<h1>The Σ-type<a class="headerlink" href="#sigma">\uf0c1</a></h1>'
                '<p>Dependent pairs and projections.</p></section></div>',
                encoding="utf-8",
            )
            results = search_manual(root, "dependent pairs")
            self.assertEqual(results["results"][0]["section"], "The Σ-type")
            self.assertNotIn("\uf0c1", results["results"][0]["snippet"])

    def test_scope_limits_results_to_one_local_chapter(self):
        with tempfile.TemporaryDirectory() as temporary:
            manual_root = Path(temporary)
            chapters = {
                "language/first.html": "A shared phrase appears in the first chapter.",
                "language/second.html": "A shared phrase appears in the second chapter.",
            }
            for relative_path, body in chapters.items():
                chapter = manual_root / relative_path
                chapter.parent.mkdir(parents=True, exist_ok=True)
                chapter.write_text(
                    '<div class="document"><section id="shared">'
                    f"<h1>Chapter</h1><p>{body}</p></section></div>",
                    encoding="utf-8",
                )

            result = search_manual(
                manual_root,
                "shared phrase",
                scope="language/first.html",
            )

            self.assertEqual(result["scope"], "language/first.html")
            self.assertEqual(result["matched_pages"], 1)
            self.assertEqual([item["path"] for item in result["results"]], ["language/first.html"])

    def test_scope_must_resolve_to_a_mirrored_html_page(self):
        with tempfile.TemporaryDirectory() as temporary:
            manual_root = Path(temporary)
            chapter = manual_root / "language" / "chapter.html"
            chapter.parent.mkdir()
            chapter.write_text('<div class="document"><p>text</p></div>', encoding="utf-8")

            for scope in ("../outside.html", "/index.html", "language/missing.html", "language/chapter.txt"):
                with self.subTest(scope=scope):
                    with self.assertRaisesRegex(ValueError, "mirrored HTML"):
                        search_manual(manual_root, "text", scope=scope)

    def test_search_uses_document_body_and_requires_every_query_term(self):
        with tempfile.TemporaryDirectory() as temporary:
            manual_root = Path(temporary)
            chapter = manual_root / "language" / "chapter.html"
            chapter.parent.mkdir()
            chapter.write_text(
                '<nav>hidden sidebar decoy</nav><div class="document">'
                '<section id="useful-pair"><h2>Useful Pairing</h2>'
                '<p>These constructors form a dependent pair.</p>'
                '<script>hidden script decoy</script></section></div>',
                encoding="utf-8",
            )

            result = search_manual(manual_root, "dependent pair")

            self.assertEqual(len(result["results"]), 1)
            match = result["results"][0]
            self.assertEqual(match["path"], "language/chapter.html")
            self.assertEqual(match["anchor"], "useful-pair")
            self.assertNotIn("hidden", match["snippet"])
            self.assertEqual(search_manual(manual_root, "dependent nowhere")["results"], [])

    def test_search_rejects_unbounded_queries(self):
        with self.assertRaisesRegex(ValueError, "at most"):
            search_manual(Path("."), "x" * 181)


if __name__ == "__main__":
    unittest.main()
