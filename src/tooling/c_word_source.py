"""Experimental pure signed-word program and function importer. Requires clang.cindex.

Only defined signed arithmetic is comparable. The entry's result is observed
through the process exit byte. No general C ABI or overflow equivalence claim.
"""
from dataclasses import dataclass
import re

from clang import cindex as cx


@dataclass(frozen=True)
class Expr:
    op: str
    value: str = ""
    args: tuple["Expr", ...] = ()


@dataclass(frozen=True)
class Function:
    name: str
    params: tuple[str, ...]
    body: Expr


def word(typ):
    return typ.get_canonical().kind in (cx.TypeKind.LONG, cx.TypeKind.LONGLONG) and typ.get_size() == 8


def require(condition, node):
    if not condition:
        raise ValueError(f"unsupported C at {node.location.line}:{node.location.column}: "
                         f"{node.kind.name} {node.spelling}")


def expression(node, parameters, functions):
    kind = node.kind.name
    children = list(node.get_children())
    if kind == "INTEGER_LITERAL":
        tokens = list(node.get_tokens())
        require(len(tokens) == 1 and re.fullmatch(r"0|[1-9][0-9]*", tokens[0].spelling)
                and node.type.kind == cx.TypeKind.INT, node)
        return Expr("literal", tokens[0].spelling)
    require(word(node.type), node)
    if kind in ("UNEXPOSED_EXPR", "PAREN_EXPR") and len(children) == 1:
        return expression(children[0], parameters, functions)
    if kind == "DECL_REF_EXPR":
        require(node.spelling in parameters and node.referenced.kind.name == "PARM_DECL", node)
        return Expr("name", node.spelling)
    if kind == "CALL_EXPR":
        require(node.referenced and node.referenced.kind.name == "FUNCTION_DECL"
                and node.spelling in functions, node)
        return Expr("call", node.spelling, tuple(expression(x, parameters, functions)
                                                 for x in node.get_arguments()))
    if kind == "BINARY_OPERATOR":
        op = {"Add": "+", "Sub": "-", "Mul": "*"}.get(node.binary_operator.name)
        require(op, node)
        return Expr(op, args=tuple(expression(x, parameters, functions) for x in children))
    if kind == "CONDITIONAL_OPERATOR":
        cond, yes, no = children
        require(cond.kind.name == "BINARY_OPERATOR" and cond.binary_operator.name == "LT", cond)
        return Expr("if", args=tuple(expression(x, parameters, functions)
                                     for x in (*cond.get_children(), yes, no)))
    raise ValueError(f"unsupported C expression: {kind}")


def parse(source, filename="input.c", *, library=False):
    unit = cx.Index.create().parse(filename, args=["-x", "c", "-std=c11", "-Werror"],
                                   unsaved_files=[(filename, source)])
    for diagnostic in unit.diagnostics:
        if diagnostic.severity >= cx.Diagnostic.Error:
            raise ValueError(str(diagnostic))
    program = []
    functions = set()
    for node in unit.cursor.get_children():
        if not node.location.file or node.location.file.name != filename:
            continue
        require(node.kind.name == "FUNCTION_DECL" and node.is_definition()
                and not node.type.is_function_variadic(), node)
        name = node.spelling
        if library:
            require(name != "main" and node.linkage == cx.LinkageKind.EXTERNAL, node)
        args = tuple(node.get_arguments())
        params = tuple(a.spelling for a in args)
        require(all(re.fullmatch("[a-z][A-Za-z0-9]*", s) for s in (name, *params)), node)
        require(all(word(a.type) and not a.type.is_volatile_qualified() for a in args), node)
        body = list(node.get_children())[-1]
        statements = list(body.get_children())
        require(body.kind.name == "COMPOUND_STMT" and len(statements) == 1
                and statements[0].kind.name == "RETURN_STMT", body)
        result = next(statements[0].get_children())
        if name == "main":
            require(not args and node.result_type.kind == cx.TypeKind.INT, node)
            if result.kind.name in ("CSTYLE_CAST_EXPR", "UNEXPOSED_EXPR"):
                require(result.type.kind == cx.TypeKind.INT, result)
                result = list(result.get_children())[-1]
        else:
            require(word(node.result_type) and args, node)
            functions.add(name)
        program.append(Function(name, params, expression(result, params, functions)))
    if library:
        if len(program) != 1:
            raise ValueError("expected exactly one exported word function")
    elif not program or program[-1].name != "main":
        raise ValueError("expected a final main definition")
    return tuple(program)


def render(expr, c):
    args = [render(x, c) for x in expr.args]
    if expr.op in ("name", "literal"):
        return expr.value
    if expr.op == "call":
        if c:
            return f"{expr.value}({', '.join(args)})"
        return f"({expr.value} {' '.join(args)})"
    if expr.op == "if":
        a, b, yes, no = args
        if c:
            return f"({a} < {b} ? {yes} : {no})"
        return f"(if {a} < {b} then {yes} else {no})"
    return f"({args[0]} {expr.op} {args[1]})"


def emit(program, language):
    if language not in ("c", "monad"):
        raise ValueError(language)
    c = language == "c"
    lines = ["#include <stdint.h>" if c else "module Example where"]
    for function in program:
        name, params = function.name, function.params
        body = render(function.body, c)
        if not c:
            lines.append(f"{name} : " + "Int -> " * len(params) + "Int")
            lines.append(" ".join((name, *params)) + " = " + body)
        elif name == "main":
            lines.append(f"int main(void) {{ return (int){body}; }}")
        else:
            inputs = ", ".join("int64_t " + p for p in params)
            storage = "static " if program[-1].name == "main" else ""
            lines.append(f"{storage}int64_t {name}({inputs}) {{ return {body}; }}")
    return "\n".join(lines) + "\n"


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--emit", choices=("monad", "c"), required=True)
    parser.add_argument("--library", action="store_true",
                        help="translate one externally linked word function without main")
    args = parser.parse_args()
    try:
        program = parse(args.source.read_text(encoding="utf-8"), str(args.source.resolve()),
                        library=args.library)
        text = emit(program, args.emit)
        if args.emit == "c" and parse(text, library=args.library) != program:
            parser.error("generated C failed to round-trip")
        print(text, end="")
    except (OSError, ValueError, cx.TranslationUnitLoadError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
