"""Search Unicode character names and source-backed Core declarations."""

from __future__ import annotations

import heapq
import re
import threading
import unicodedata
from pathlib import Path

if __package__:
    from .type_search import core_symbols
else:
    from type_search import core_symbols


MAX_QUERY_LENGTH = 120
MAX_UNICODE_RESULTS = 48
MAX_CORE_RESULTS = 32
_CODEPOINT_QUERY = re.compile(r"U\+([0-9A-F]{1,6})\Z", re.IGNORECASE)
_TOKEN = re.compile(r"[^\W_]+|->|=>|[→⟶⇒−≤≥≠]", re.UNICODE)
_UNICODE_INDEX_LOCK = threading.Lock()
_UNICODE_INDEX: tuple[tuple[str, int], ...] | None = None
_CORE_GLYPH_ALIASES = {
    "→": "->",
    "⟶": "->",
    "⇒": "=>",
    "−": "-",
    "≤": "<=",
    "≥": ">=",
    "≠": "!=",
}
_UNICODE_NAME_ALIASES = {"LAMBDA": "LAMDA"}


def _unicode_index() -> tuple[tuple[str, int], ...]:
    global _UNICODE_INDEX
    if _UNICODE_INDEX is not None:
        return _UNICODE_INDEX

    with _UNICODE_INDEX_LOCK:
        if _UNICODE_INDEX is None:
            names = []
            for codepoint in range(0x110000):
                if 0xD800 <= codepoint <= 0xDFFF:
                    continue
                name = unicodedata.name(chr(codepoint), None)
                if name:
                    names.append((name, codepoint))
            _UNICODE_INDEX = tuple(sorted(names))
    return _UNICODE_INDEX


def _character_record(codepoint: int) -> dict[str, object]:
    character = chr(codepoint)
    name = unicodedata.name(character, None)
    return {
        "character": character,
        "name": name or f"UNASSIGNED CODE POINT U+{codepoint:04X}",
        "codepoint": f"U+{codepoint:04X}",
        "category": unicodedata.category(character),
        "assigned": name is not None,
    }


def search_unicode(query: str, limit: int = MAX_UNICODE_RESULTS) -> dict[str, object]:
    query = query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(f"Search query must be at most {MAX_QUERY_LENGTH} characters.")
    if not query:
        return {"query": "", "version": unicodedata.unidata_version, "results": []}

    codepoint_match = _CODEPOINT_QUERY.fullmatch(query)
    if codepoint_match:
        codepoint = int(codepoint_match.group(1), 16)
        if codepoint > 0x10FFFF or 0xD800 <= codepoint <= 0xDFFF:
            raise ValueError("Enter a Unicode scalar value from U+0000 to U+10FFFF.")
        results = [_character_record(codepoint)]
    elif len(query) == 1:
        codepoint = ord(query)
        if 0xD800 <= codepoint <= 0xDFFF:
            raise ValueError("Surrogate code points are not Unicode scalar values.")
        results = [_character_record(codepoint)]
    else:
        folded = " ".join(query.upper().split())
        for alias, canonical in _UNICODE_NAME_ALIASES.items():
            folded = folded.replace(alias, canonical)
        terms = _TOKEN.findall(folded)
        if not terms:
            terms = [folded]

        def ranked_names():
            for name, codepoint in _unicode_index():
                if not all(term in name for term in terms):
                    continue
                score = 100 if name == folded else 70 if name.startswith(folded) else 40
                yield (-score, name, codepoint)

        matches = heapq.nsmallest(limit, ranked_names())
        results = [_character_record(codepoint) for _, _, codepoint in matches]

    return {
        "query": query,
        "version": unicodedata.unidata_version,
        "results": results,
    }


def search_core_symbols(
    core_root: Path,
    query: str,
    limit: int = MAX_CORE_RESULTS,
) -> dict[str, object]:
    query = query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(f"Search query must be at most {MAX_QUERY_LENGTH} characters.")
    if not query:
        return {"query": "", "count": 0, "results": []}

    normalized = query.casefold()
    query_variants = [normalized]
    for glyph, source_form in _CORE_GLYPH_ALIASES.items():
        if glyph in normalized:
            query_variants.append(normalized.replace(glyph, source_form))
    variants = []
    for candidate in dict.fromkeys(query_variants):
        terms = _TOKEN.findall(candidate)
        if not terms:
            terms = [candidate]
        variants.append((candidate, terms))

    matching_count = 0

    def ranked_symbols():
        nonlocal matching_count
        for ordinal, symbol in enumerate(core_symbols(core_root)):
            searchable = " ".join(
                (symbol.name, symbol.signature, symbol.kind, symbol.path)
            ).casefold()
            matched_variants = [
                candidate
                for candidate, terms in variants
                if all(term in searchable for term in terms)
            ]
            if not matched_variants:
                continue
            matching_count += 1

            score = max(
                100 * (symbol.name.casefold() == candidate)
                + 50 * symbol.name.casefold().startswith(candidate)
                + 30 * (candidate in symbol.name.casefold())
                + 20 * (candidate in (symbol.signature or "").casefold())
                for candidate in matched_variants
            )
            yield (
                -score,
                symbol.name.casefold(),
                symbol.path,
                symbol.line,
                ordinal,
                symbol,
            )

    matches = heapq.nsmallest(limit, ranked_symbols())
    return {
        "query": query,
        "count": matching_count,
        "results": [symbol.public() for *_, symbol in matches],
    }
