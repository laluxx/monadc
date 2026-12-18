"""Source-backed Core declaration and Hoogle-style type search index."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import threading
from typing import Iterable


@dataclass(frozen=True)
class TypeExpr:
    kind: str
    name: str = ""
    children: tuple[TypeExpr, ...] = ()


@dataclass(frozen=True)
class Signature:
    context: tuple[TypeExpr, ...]
    body: TypeExpr


@dataclass(frozen=True)
class CoreSymbol:
    name: str
    path: str
    line: int
    kind: str
    signature: str = ""
    parsed_signature: Signature | None = None

    def public(self) -> dict[str, object]:
        return {
            "name": self.name,
            "path": self.path,
            "line": self.line,
            "kind": self.kind,
            "signature": self.signature,
        }


_TOKEN = re.compile(
    r"(?P<space>\s+)"
    r"|(?P<effect>-[A-Za-z][A-Za-z0-9_'-]*->)"
    r"|(?P<arrow>->|→|⟶|⇒)"
    r"|(?P<punct>[()\[\]{},.?*])"
    r"|(?P<identifier>(?:[^\W\d]|_)[\w'.#-]*)"
    r"|(?P<number>\d+)",
    re.UNICODE,
)
_DEFINE = re.compile(r"^\s*define\s+([^\s(]+)(?:\s*::\s*(.*))?$")
_PRIMITIVE = re.compile(r"^\s*primitive\s+([^\s:]+)\s*::?\s*(.*)$")
_AGDA_SIGNATURE = re.compile(r"^(\s*)([^\s:]+)\s*(?:::|:)\s*(.+?)\s*$")
_CORE_TYPE_DECL = re.compile(r"^\s*(type|data|record|layout|class|pattern)\s+(.+?)\s*$")
_TYPE_PREFIX = re.compile(r"^\s*(?:forall\b|∀)\s+.*?\.\s*", re.DOTALL)
_QUERY_LIMIT = 240
_RESULT_LIMIT = 80
_BUILTIN_NAMES = {
    "Bool", "Byte", "Char", "Float", "Int", "String", "Symbol", "Unit",
    "Nat", "Type", "Set", "Prop", "Level", "IO", "Either", "List",
    "Maybe", "Option", "Pair", "Tuple", "Map", "Array", "Ptr", "Pointer",
    "Result", "Error", "Ordering", "Word", "Word64", "Int8", "Int16",
    "Int32", "Int64", "U8", "U16", "U32", "U64", "F32", "F64",
}
_SYMBOLS_CACHE_LOCK = threading.RLock()
_SYMBOLS_CACHE_ROOT: Path | None = None
_SYMBOLS_CACHE_MANIFEST: tuple[tuple[str, int, int], ...] | None = None
_SYMBOLS_CACHE: tuple[CoreSymbol, ...] = ()
_SIGNATURES_BY_ROOT: dict[tuple[str, str], tuple[CoreSymbol, ...]] = {}


class TypeSyntaxError(ValueError):
    """A source or query type cannot be represented by this search grammar."""


class _Parser:
    def __init__(self, source: str):
        self.tokens: list[tuple[str, str]] = []
        offset = 0
        while offset < len(source):
            match = _TOKEN.match(source, offset)
            if not match:
                raise TypeSyntaxError(f"Unsupported type syntax near {source[offset:offset + 16]!r}.")
            offset = match.end()
            kind = match.lastgroup
            if kind == "space":
                continue
            self.tokens.append((kind or "", match.group(kind or "")))
        self.position = 0

    def _peek(self, *kinds: str) -> bool:
        return self.position < len(self.tokens) and self.tokens[self.position][0] in kinds

    def _take(self, kind: str | None = None) -> tuple[str, str]:
        if self.position >= len(self.tokens):
            raise TypeSyntaxError("Type signature ends before the expression is complete.")
        token = self.tokens[self.position]
        if kind is not None and token[0] != kind:
            raise TypeSyntaxError(f"Expected {kind}, found {token[1]!r}.")
        self.position += 1
        return token

    def _take_punct(self, value: str) -> None:
        if not self._peek("punct") or self.tokens[self.position][1] != value:
            raise TypeSyntaxError(f"Expected {value!r} to close the type expression.")
        self.position += 1

    def parse(self) -> TypeExpr:
        if not self.tokens:
            raise TypeSyntaxError("Enter a type signature.")
        result = self._arrow()
        if self.position != len(self.tokens):
            raise TypeSyntaxError(f"Unexpected token {self.tokens[self.position][1]!r}.")
        return result

    def _arrow(self) -> TypeExpr:
        left = self._application()
        if self._peek("arrow", "effect"):
            kind, operator = self._take()
            effect = operator[1:-2] if kind == "effect" else ""
            return TypeExpr("arrow", effect, (left, self._arrow()))
        return left

    def _application(self) -> TypeExpr:
        head = self._atom()
        arguments: list[TypeExpr] = []
        while self._peek("identifier", "number", "punct") and (
            self.tokens[self.position][1] not in {")", "]", "}", ",", "?", "*"}
        ):
            arguments.append(self._atom())
        if arguments:
            if head.kind == "application":
                return TypeExpr("application", children=(*head.children, *arguments))
            return TypeExpr("application", children=(head, *arguments))
        return head

    def _atom(self) -> TypeExpr:
        if self._peek("number"):
            _, number = self._take("number")
            return TypeExpr("constructor", number)

        if self._peek("identifier"):
            _, name = self._take("identifier")
            if name == "_":
                return TypeExpr("wildcard")
            if name.startswith("'") or name[0].islower() or (
                len(name) == 1 and name.isupper() and name not in _BUILTIN_NAMES
            ):
                return TypeExpr("variable", name)
            return TypeExpr("constructor", name)

        if self._peek("punct") and self.tokens[self.position][1] == "*":
            self._take("punct")
            return TypeExpr("application", children=(TypeExpr("constructor", "Ptr"), self._atom()))

        if self._peek("punct") and self.tokens[self.position][1] == "?":
            self._take("punct")
            return TypeExpr("wildcard")

        if self._peek("punct") and self.tokens[self.position][1] == "[":
            self._take("punct")
            element = self._arrow()
            self._take_punct("]")
            return TypeExpr("application", children=(TypeExpr("constructor", "List"), element))

        if self._peek("punct") and self.tokens[self.position][1] == "(":
            self._take("punct")
            if self._peek("punct") and self.tokens[self.position][1] == ")":
                self._take_punct(")")
                return TypeExpr("constructor", "Unit")
            first = self._arrow()
            if self._peek("punct") and self.tokens[self.position][1] == ",":
                values = [first]
                while self._peek("punct") and self.tokens[self.position][1] == ",":
                    self._take_punct(",")
                    values.append(self._arrow())
                self._take_punct(")")
                return TypeExpr("tuple", children=tuple(values))
            self._take_punct(")")
            return first

        raise TypeSyntaxError("Expected a type name, type application, or parenthesized type.")


def _split_context(source: str) -> tuple[str, str]:
    depth = 0
    index = 0
    while index < len(source):
        char = source[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            for separator in ("=>", "⇒"):
                if source.startswith(separator, index):
                    return source[:index].strip(), source[index + len(separator):].strip()
        index += 1
    return "", source.strip()


def parse_signature(source: str) -> Signature:
    text = _TYPE_PREFIX.sub("", source.strip(), count=1)
    context_text, body_text = _split_context(text)
    context: list[TypeExpr] = []
    if context_text:
        context_text = context_text.strip()
        if context_text.startswith("(") and context_text.endswith(")"):
            context_text = context_text[1:-1]
        for item in _split_top_level(context_text, ","):
            context.append(_Parser(item).parse())
    return Signature(tuple(context), _Parser(body_text).parse())


def _split_top_level(source: str, separator: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    for index, char in enumerate(source):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        elif char == separator and depth == 0:
            parts.append(source[start:index].strip())
            start = index + 1
    parts.append(source[start:].strip())
    return [part for part in parts if part]


def _walk(expr: TypeExpr) -> Iterable[TypeExpr]:
    yield expr
    for child in expr.children:
        yield from _walk(child)


def _type_root_key(expr: TypeExpr) -> tuple[str, str]:
    if expr.kind == "application" and expr.children:
        head = expr.children[0]
        return ("application", head.name if head.kind == "constructor" else f"${head.kind}")
    return expr.kind, expr.name


def _canonical(expr: TypeExpr, variables: dict[str, int] | None = None) -> tuple:
    variables = variables if variables is not None else {}
    if expr.kind == "variable":
        return ("var", variables.setdefault(expr.name, len(variables)))
    return (expr.kind, expr.name, tuple(_canonical(child, variables) for child in expr.children))


def _match(query: TypeExpr, candidate: TypeExpr, substitutions: dict[str, TypeExpr]) -> bool:
    if query.kind == "wildcard":
        return True
    if candidate.kind == "variable":
        existing = substitutions.get(candidate.name)
        if existing is not None:
            return _match_rigid(query, existing)
        # Candidate variables are flexible; query variables are rigid. Since
        # substitutions contain query-side trees only, a finite source type
        # cannot create a recursive candidate binding here.
        substitutions[candidate.name] = query
        return True
    if query.kind != candidate.kind or query.name != candidate.name:
        return False
    if len(query.children) != len(candidate.children):
        return False
    return all(
        _match(query_child, candidate_child, substitutions)
        for query_child, candidate_child in zip(query.children, candidate.children)
    )


def _match_rigid(query: TypeExpr, instantiated: TypeExpr) -> bool:
    if query.kind == "wildcard":
        return True
    if query.kind != instantiated.kind or query.name != instantiated.name:
        return False
    if len(query.children) != len(instantiated.children):
        return False
    return all(
        _match_rigid(query_child, instantiated_child)
        for query_child, instantiated_child in zip(query.children, instantiated.children)
    )


def _signature_match(query: Signature, candidate: Signature) -> tuple[bool, int]:
    substitutions: dict[str, TypeExpr] = {}
    if not _match(query.body, candidate.body, substitutions):
        return False, 0
    remaining = list(candidate.context)
    for query_constraint in query.context:
        matched = False
        for index, candidate_constraint in enumerate(remaining):
            trial = dict(substitutions)
            if _match(query_constraint, candidate_constraint, trial):
                substitutions = trial
                remaining.pop(index)
                matched = True
                break
        if not matched:
            return False, 0
    return True, len(remaining)


def _type_score(query: Signature, candidate: Signature, extra_context: int) -> int:
    query_nodes = [node for node in _walk(query.body) if node.kind != "wildcard"]
    candidate_nodes = [node for node in _walk(candidate.body) if node.kind != "wildcard"]
    query_constructors = {
        node.name for node in query_nodes if node.kind == "constructor"
    }
    candidate_constructors = {
        node.name for node in candidate_nodes if node.kind == "constructor"
    }
    query_arrows = sum(node.kind == "arrow" for node in query_nodes)
    candidate_arrows = sum(node.kind == "arrow" for node in candidate_nodes)
    exact = _canonical(query.body) == _canonical(candidate.body)
    return (
        100
        + 28 * len(query_constructors & candidate_constructors)
        + 12 * min(query_arrows, candidate_arrows)
        + 3 * len(query_nodes)
        - 2 * max(0, len(candidate_nodes) - len(query_nodes))
        - 9 * extra_context
        + (100 if exact else 0)
    )


def _declaration_from_line(
    line: str,
) -> tuple[str, str, str] | None:
    match = _DEFINE.match(line)
    if match:
        return match.group(1), "function", (match.group(2) or "").strip()

    match = _PRIMITIVE.match(line)
    if match:
        return match.group(1), "primitive", match.group(2).strip()

    match = _CORE_TYPE_DECL.match(line)
    if match:
        kind, body = match.groups()
        name = ""
        if kind == "class":
            parts = re.split(r"\s+=>\s+", body, maxsplit=1)
            name = (parts[-1].strip().split() or [""])[0]
        else:
            name = re.split(r"[=\s{(]", body, maxsplit=1)[0]
        if not name:
            return None
        return name, "type" if kind in {"type", "data", "record", "layout", "class"} else kind, ""

    match = _AGDA_SIGNATURE.match(line)
    if match and not match.group(2).startswith(":"):
        return match.group(2), "function", match.group(3).strip()
    return None


def _signature_needs_continuation(signature: str) -> bool:
    depth = 0
    for character in signature:
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth -= 1
    return depth > 0 or bool(
        re.search(r"(?:-[A-Za-z][A-Za-z0-9_'-]*->|->|→|⟶|⇒|,)\s*$", signature)
    )


def _parse_declarations(core_root: Path) -> tuple[CoreSymbol, ...]:
    declarations: list[CoreSymbol] = []
    for source_path in sorted(core_root.rglob("*.mon")):
        if not source_path.is_file():
            continue
        try:
            path = source_path.resolve(strict=True).relative_to(core_root.resolve()).as_posix()
            lines = source_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError, ValueError):
            continue

        line_index = 0
        while line_index < len(lines):
            line_number = line_index + 1
            line = lines[line_index]
            parsed = _declaration_from_line(line)
            if not parsed:
                line_index += 1
                continue
            name, kind, signature_text = parsed
            if kind in {"function", "primitive"} and signature_text:
                while _signature_needs_continuation(signature_text) and line_index + 1 < len(lines):
                    continuation = lines[line_index + 1]
                    if (
                        not continuation.strip()
                        or not continuation[:1].isspace()
                        or continuation.lstrip().startswith((";", "--", "||"))
                    ):
                        break
                    signature_text = f"{signature_text} {continuation.strip()}"
                    line_index += 1
            signature = None
            if kind in {"function", "primitive"} and signature_text:
                try:
                    signature = parse_signature(signature_text)
                except TypeSyntaxError:
                    signature = None
            declarations.append(
                CoreSymbol(
                    name=name,
                    path=f"core/{path}",
                    line=line_number,
                    kind=kind,
                    signature=signature_text,
                    parsed_signature=signature,
                )
            )
            line_index += 1
    return tuple(declarations)


def core_symbols(core_root: Path) -> tuple[CoreSymbol, ...]:
    global _SYMBOLS_CACHE_ROOT, _SYMBOLS_CACHE_MANIFEST, _SYMBOLS_CACHE, _SIGNATURES_BY_ROOT
    root = core_root.resolve()
    files = sorted(root.rglob("*.mon"))
    manifest: tuple[tuple[str, int, int], ...] = tuple(
        (path.relative_to(root).as_posix(), path.stat().st_mtime_ns, path.stat().st_size)
        for path in files
        if path.is_file()
    )
    with _SYMBOLS_CACHE_LOCK:
        if root == _SYMBOLS_CACHE_ROOT and manifest == _SYMBOLS_CACHE_MANIFEST:
            return _SYMBOLS_CACHE
        symbols = _parse_declarations(root)
        signatures_by_root: dict[tuple[str, str], list[CoreSymbol]] = {}
        for symbol in symbols:
            if symbol.parsed_signature:
                key = _type_root_key(symbol.parsed_signature.body)
                signatures_by_root.setdefault(key, []).append(symbol)
        _SYMBOLS_CACHE_ROOT = root
        _SYMBOLS_CACHE_MANIFEST = manifest
        _SYMBOLS_CACHE = symbols
        _SIGNATURES_BY_ROOT = {
            key: tuple(candidates) for key, candidates in signatures_by_root.items()
        }
        return symbols


def _query_parts(query: str) -> tuple[str, str]:
    if "::" in query:
        name, signature = query.split("::", 1)
        if not signature.strip():
            raise TypeSyntaxError("Add a type after '::', for example map :: List a -> List b.")
        return name.strip().casefold(), signature.strip()
    if any(operator in query for operator in ("->", "→", "⟶", "⇒", "=>")):
        return "", query.strip()
    return query.strip().casefold(), ""


def search_core(core_root: Path, query: str, limit: int = _RESULT_LIMIT) -> dict[str, object]:
    query = query.strip()
    if not query:
        return {"query": "", "count": 0, "results": []}
    if len(query) > _QUERY_LIMIT:
        raise TypeSyntaxError(f"Search is limited to {_QUERY_LIMIT} characters.")

    name_filter, type_text = _query_parts(query)
    query_signature = None
    if type_text:
        try:
            query_signature = parse_signature(type_text)
        except TypeSyntaxError as error:
            raise TypeSyntaxError(f"Could not parse that type: {error}") from None

    symbols = core_symbols(core_root)
    candidates = symbols
    if query_signature and query_signature.body.kind != "wildcard":
        with _SYMBOLS_CACHE_LOCK:
            if core_root.resolve() == _SYMBOLS_CACHE_ROOT:
                root_key = _type_root_key(query_signature.body)
                variable_key = ("variable", "")
                candidates = _SIGNATURES_BY_ROOT.get(root_key, ())
                if root_key != variable_key:
                    candidates = (*candidates, *_SIGNATURES_BY_ROOT.get(variable_key, ()))

    ranked: list[tuple[int, CoreSymbol]] = []
    for symbol in candidates:
        if symbol.path.startswith("core/tests/"):
            continue
        if name_filter and name_filter not in symbol.name.casefold():
            continue
        if query_signature is None:
            if symbol.kind not in {"function", "primitive"} or not symbol.signature:
                continue
            score = 50 + (100 if symbol.name.casefold() == name_filter else 0)
        else:
            candidate = symbol.parsed_signature
            if candidate is None or symbol.kind not in {"function", "primitive"}:
                continue
            matches, extra_context = _signature_match(query_signature, candidate)
            if not matches:
                continue
            score = _type_score(query_signature, candidate, extra_context)
            if name_filter and symbol.name.casefold() == name_filter:
                score += 400
            elif name_filter:
                score += 12 if name_filter in symbol.name.casefold() else 0
        ranked.append((score, symbol))

    ranked.sort(key=lambda row: (-row[0], row[1].name.casefold(), row[1].path, row[1].line))
    limit = max(1, min(limit, _RESULT_LIMIT))
    results = [
        {**symbol.public(), "score": score}
        for score, symbol in ranked[:limit]
    ]
    return {
        "query": query,
        "count": len(ranked),
        "results": results,
    }
