# Typesetting Monad signatures

The local documentation reader renders KaTeX equations in Markdown and Org
files. It works offline; math source stays editable as ordinary text.

## Inline signatures

Write math between dollar signs or `\(` and `\)`. For example, the Core
signature of `map` is
$\operatorname{map} : (a \to b) \to \operatorname{List}\,a \to \operatorname{List}\,b$.

The corresponding declaration lives in the [Core List module](../core/Syntax/Agda/Builtin/List.mon).
Use the type-aware Core search on the guide page to find other signatures by
shape.

## Display equations

Use a fenced dollar pair or bracket delimiters on their own lines:

$$
\operatorname{map} :
(a \to b) \to \operatorname{List}\,a \to \operatorname{List}\,b
$$

The reader preserves line breaks in display math and keeps long equations
scrollable on narrow screens.

## Org documents

Org paragraphs use the same inline delimiters. A display equation can use:

\[
\forall x : A,\quad f(x) \in B
\]

Org source/example blocks and Markdown code fences remain literal; math
delimiters inside code are not rendered.

## Supported delimiter forms

- Inline: `$...$` or `\(...\)`
- Display: `$$...$$` or `\[...\]`

The vendored renderer is KaTeX 0.16.22, distributed under the MIT license;
see [`vendor/katex/LICENSE`](vendor/katex/LICENSE).
