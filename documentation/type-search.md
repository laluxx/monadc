# Searching Core by type

The Core finder accepts a type signature, a function name, or a name-and-type
query such as `map :: (a -> b) -> List a -> List b`. Results are links to the
source annotation line, not generated or guessed signatures.

## What the matcher does

The index scans `.mon` declarations in `core/` and excludes `core/tests/`
fixtures from search results. It records source names,
declaration kinds, file paths, lines, and explicit `:` / `::` signatures.
Text signatures are parsed into a small type tree: constructors, applications,
tuples, lists, function arrows, effect-labelled arrows, and simple constraints.
The index is cached against each source file's size and modification time.

Type variables in a query are rigid and keep their identity. Variables in a
candidate signature are flexible and may specialize to the query. Thus
`Int -> Int` finds a polymorphic `a -> a`, while `a -> b` does not collapse two
distinct query variables to match `a -> a`. Effect arrows and provided class
constraints are compared rather than erased. The result list ranks structural
matches first and breaks ties by declaration name and source location.

Only signatures that the index can parse are searchable. It does not run
inference over function bodies or pretend that unsupported dependent
annotations are ordinary HM types. Every result exposes its original
signature and exact source location so this limit is visible and verifiable.

## Hoogle design references

This implementation adapts architecture ideas from the actual
[Hoogle source](https://github.com/ndmitchell/hoogle): keep name, type, and
signature query parts distinct; parse signatures into a structural type
representation; use a cached outer-shape index to shortlist compatible
signatures before structural matching; and rank matches separately from
rendering results. Polymorphic candidates whose root can specialize stay in
that shortlist. Hoogle also models scope queries; the local search currently
implements name and type filters only. Hoogle's
[query parser](https://github.com/ndmitchell/hoogle/blob/master/src/Query.hs),
[search dispatcher](https://github.com/ndmitchell/hoogle/blob/master/src/Action/Search.hs),
[signature matcher](https://github.com/ndmitchell/hoogle/blob/master/src/Output/Types.hs),
and [signature model](https://github.com/ndmitchell/hoogle/blob/master/src/Input/Item.hs)
are the primary references.

Monad keeps this local and source-first: a small cached index, direct file/line
links, bounded result pages, and no generated database or external service.
The Hoogle implementation is not copied; only its public design and matching
ideas inform the independent Python and JavaScript implementation.

## Source navigation

The same declaration catalog powers source lookup. In a rendered Markdown or
Org page, a code-formatted symbol links directly when it has one unambiguous
definition; repeated names open a definition picker. In the source editor,
place the caret on a symbol and use **Go to definition**. The command palette
also searches indexed declarations by name or path.
