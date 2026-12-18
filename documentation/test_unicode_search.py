import tempfile
import unittest
from pathlib import Path

from documentation.unicode_search import search_core_symbols, search_unicode


class UnicodeSearchTests(unittest.TestCase):
    def test_named_and_codepoint_queries_find_unicode_scalars(self):
        named = search_unicode("Greek small letter lambda")
        self.assertEqual(named["results"][0]["character"], "λ")
        self.assertEqual(named["results"][0]["codepoint"], "U+03BB")

        direct = search_unicode("U+1F642")
        self.assertEqual(direct["results"][0]["character"], "🙂")
        self.assertEqual(direct["results"][0]["codepoint"], "U+1F642")

    def test_unassigned_scalar_remains_insertable_and_surrogates_are_rejected(self):
        unassigned = search_unicode("U+10FFFF")["results"][0]
        self.assertEqual(unassigned["character"], chr(0x10FFFF))
        self.assertFalse(unassigned["assigned"])

        with self.assertRaisesRegex(ValueError, "scalar value"):
            search_unicode("U+D800")
        with self.assertRaisesRegex(ValueError, r"U\+0000"):
            search_unicode("U+110000")

    def test_core_search_matches_names_and_unicode_arrow_signatures(self):
        with tempfile.TemporaryDirectory() as temporary:
            core_root = Path(temporary)
            source = core_root / "List.mon"
            source.write_text(
                "define map :: (a -> b) -> List a -> List b\n"
                "define keep :: a -> a\n",
                encoding="utf-8",
            )

            by_name = search_core_symbols(core_root, "map")
            self.assertEqual(by_name["results"][0]["name"], "map")
            self.assertEqual(by_name["results"][0]["path"], "core/List.mon")

            by_arrow = search_core_symbols(core_root, "→")
            self.assertEqual(
                {item["name"] for item in by_arrow["results"]},
                {"map", "keep"},
            )

    def test_queries_are_bounded(self):
        with self.assertRaisesRegex(ValueError, "at most"):
            search_unicode("x" * 121)
        with self.assertRaisesRegex(ValueError, "at most"):
            search_core_symbols(Path("."), "x" * 121)


if __name__ == "__main__":
    unittest.main()
