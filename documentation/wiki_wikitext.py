"""Conservative, non-HTML wikitext projection for a local encyclopedia reader.

The importer never trusts a dump to contain safe HTML.  Its article view is
plain text with semantic headings; templates and media are intentionally not
expanded.  Install ``mwparserfromhell`` for more faithful wikicode stripping.
Raw revision text is retained separately for audit/re-import, not served as HTML.
"""

from __future__ import annotations

import html
import re

HEADING = re.compile(r"^\s*(={2,6})\s*(.*?)\s*\1\s*$")
WIKILINK = re.compile(r"\[\[([^\]\n]{1,400})\]\]")
EXTERNAL_LINK = re.compile(r"\[(https?://[^\s\]]+)(?:\s+([^\]]+))?\]")
COMMENT = re.compile(r"<!--.*?-->", re.S)
REF = re.compile(r"<ref\b[^>]*>.*?</ref\s*>|<ref\b[^>]*/\s*>", re.I | re.S)
HTML_TAG = re.compile(r"</?(?:span|div|small|big|br|p|b|i|em|strong|sup|sub|nowiki|code|blockquote|center|math|source|syntaxhighlight|gallery|references|includeonly|noinclude|onlyinclude)\b[^>]*>", re.I)
MAGIC = re.compile(r"__\w+__|\{\|.*?\|\}", re.S)


def _remove_nested_templates(text: str) -> str:
    """Remove MediaWiki template calls, including nested braces, in one pass."""
    result: list[str] = []
    depth = 0
    index = 0
    while index < len(text):
        pair = text[index:index + 2]
        if pair == "{{":
            depth += 1
            index += 2
            continue
        if depth and pair == "}}":
            depth -= 1
            index += 2
            continue
        if not depth:
            result.append(text[index])
        index += 1
    return "".join(result)


def _plain(line: str) -> str:
    line = WIKILINK.sub(_replace_wikilink, line)
    line = EXTERNAL_LINK.sub(lambda match: match.group(2) or "", line)
    line = HTML_TAG.sub("", line)
    line = re.sub(r"'{2,5}", "", line)
    line = re.sub(r"\[\[|\]\]", "", line)
    return html.unescape(line)


def _replace_wikilink(match: re.Match[str]) -> str:
    parts = match.group(1).split("|")
    target = parts[0].lstrip(":")
    if ":" in target and target.split(":", 1)[0].casefold() in {"file", "image", "category", "media"}:
        return ""
    return (parts[-1] if len(parts) > 1 else target.split("#")[0]).replace("_", " ")


def project(wikitext: str, *, max_chars: int = 260_000) -> tuple[str, list[dict], list[dict], bool]:
    """Return text, heading outline, related wikilinks and truncation flag.

    Offsets in sections refer to unicode-character offsets in the returned text.
    The projection does not claim MediaWiki/PARSOID rendering equivalence.
    """
    original_length = len(wikitext)
    truncated = original_length > max_chars
    wikitext = wikitext[:max_chars]
    related: list[dict] = []
    seen: set[str] = set()
    for match in WIKILINK.finditer(wikitext):
        content = match.group(1).split("|")
        target = content[0].strip().lstrip(":").split("#")[0].replace("_", " ")
        if not target or ":" in target or target.casefold() in seen:
            continue
        seen.add(target.casefold())
        related.append({"title": target, "label": (content[-1] or target).strip()})
        if len(related) >= 80:
            break
    # mwparserfromhell handles complex nested wikicode if installed.  Keep
    # headings before stripping so the reader's table of contents remains real.
    without_markup = _remove_nested_templates(MAGIC.sub("", REF.sub("", COMMENT.sub("", wikitext))))
    sections: list[dict] = []
    pieces: list[str] = []
    position = 0
    for raw in without_markup.splitlines():
        heading = HEADING.match(raw)
        if heading:
            title = _plain(heading.group(2)).strip()
            if not title:
                continue
            level = len(heading.group(1))
            line = title
            sections.append({"title": title, "level": level, "offset": position})
        else:
            line = _plain(raw).strip()
            if line.startswith(('* ', '# ', '; ', ': ')):
                line = '• ' + line[2:]
        if line or (pieces and pieces[-1]):
            pieces.append(line)
            position += len(line) + 1
    return "\n".join(pieces).strip(), sections, related, truncated
