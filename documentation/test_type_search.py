import tempfile
import unittest
from pathlib import Path

from documentation.type_search import (
    TypeSyntaxError,
    _signature_match,
    core_symbols,
    parse_signature,
    search_core,
)


class TypeSearchMatchingTests(unittest.TestCase):
    def test_parses_curried_unicode_list_tuple_and_effect_arrows(self):
        self.assertEqual(
            parse_signature("(a -> b) -> [a] → (b, a)").body.kind,
            "arrow",
        )
        effect = parse_signature("Int -io-> Either IOError Int").body
        self.assertEqual(effect.kind, "arrow")
        self.assertEqual(effect.name, "io")

    def test_candidate_variables_specialize_but_query_variables_stay_rigid(self):
        generic = parse_signature("x -> x")
        concrete = parse_signature("Int -> Int")
        unrelated = parse_signature("Int -> Bool")
        distinct = parse_signature("a -> b")
        self.assertTrue(_signature_match(concrete, generic)[0])
        self.assertTrue(_signature_match(parse_signature("a -> a"), generic)[0])
        self.assertFalse(_signature_match(distinct, generic)[0])
        self.assertFalse(_signature_match(unrelated, generic)[0])

    def test_effect_arrows_and_class_constraints_are_not_erased(self):
        io_function = parse_signature("Int -io-> Bool")
        pure_function = parse_signature("Int -> Bool")
        constrained = parse_signature("Eq a => a -> Bool")
        unconstrained = parse_signature("a -> Bool")
        self.assertFalse(_signature_match(pure_function, io_function)[0])
        self.assertTrue(_signature_match(constrained, constrained)[0])
        self.assertFalse(_signature_match(constrained, unconstrained)[0])

    def test_rejects_incomplete_or_unsupported_types(self):
        with self.assertRaises(TypeSyntaxError):
            parse_signature("a ->")
        with self.assertRaises(TypeSyntaxError):
            parse_signature("{A : Set} → A")
        with self.assertRaises(TypeSyntaxError):
            parse_signature("(a]")
        with self.assertRaises(TypeSyntaxError):
            parse_signature("[a)")

    def test_repository_index_links_real_definitions_and_matches_core_types(self):
        core_root = Path(__file__).resolve().parent.parent / "core"
        if not core_root.is_dir():
            self.skipTest("Compiler Core sources are not in this documentation-only archive.")
        symbols = core_symbols(core_root)
        names = {(symbol.name, symbol.path) for symbol in symbols}
        map_paths = {symbol.path for symbol in symbols if symbol.name == "map"}
        self.assertTrue(map_paths)
        self.assertTrue(
            any((core_root.parent / path).is_file() for path in map_paths)
        )
        self.assertIn(("arrow-swap", "core/Control/Arrow.mon"), names)

        result = search_core(core_root, "(a -> b) -> List a -> List b")
        self.assertTrue(
            any(
                item["name"] == "map" and item["path"] in map_paths
                for item in result["results"]
            )
        )

        nat_result = search_core(core_root, "Nat → Nat → Nat")
        self.assertTrue(all("/tests/" not in item["path"] for item in nat_result["results"]))
        addition_paths = {
            symbol.path for symbol in symbols if symbol.name == "_+_"
        }
        self.assertTrue(addition_paths)
        self.assertTrue(
            any(
                item["name"] == "_+_" and item["path"] in addition_paths
                for item in nat_result["results"]
            )
        )

    def test_query_errors_are_bounded_and_name_filter_can_narrow(self):
        with tempfile.TemporaryDirectory() as temporary:
            core_root = Path(temporary)
            source = core_root / "Example.mon"
            source.write_text(
                "identity : a -> a\n"
                "identity value = value\n"
                "identity-int : Int -> Int\n"
                "identity-int value = value\n",
                encoding="utf-8",
            )
            results = search_core(core_root, "identity :: Int -> Int")
            self.assertEqual(results["results"][0]["name"], "identity")
            self.assertEqual(results["results"][0]["line"], 1)
            with self.assertRaises(TypeSyntaxError):
                search_core(core_root, "x" * 241)

    def test_multiline_signatures_keep_their_original_source_line(self):
        with tempfile.TemporaryDirectory() as temporary:
            core_root = Path(temporary)
            source = core_root / "Example.mon"
            source.write_text(
                "lift : Nat →\n"
                "  List Nat\n"
                "lift value = [value]\n",
                encoding="utf-8",
            )
            results = search_core(core_root, "Nat -> List Nat")
            self.assertEqual(results["results"][0]["name"], "lift")
            self.assertEqual(results["results"][0]["line"], 1)


if __name__ == "__main__":
    unittest.main()
