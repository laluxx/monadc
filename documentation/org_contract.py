"""A small, safe JSON contract for authored Org pages in Monad Documentation.

This is deliberately a bounded common subset, *not* an Org exporter. Org source
remains authoritative. No embedded HTML, Elisp, or Babel code is executed.
The browser renders structured nodes with createElement/textContent.
"""
from __future__ import annotations

import re
from pathlib import Path

MAX_SOURCE_BYTES = 1024 * 1024
LINK = re.compile(r'\[\[([^\]\n]{1,512})\](?:\[([^\]\n]{0,512})\])?\]')
INLINE = re.compile(r'(\[\[[^\n]{1,1026}?\]\]|<<([^<>\n]{1,120})>>|(?<!\w)([*~=/+_])([^\n]+?)\3(?!\w))')
HEADING = re.compile(r'^(\*{1,8})\s+(.+?)\s*$')
TITLE = re.compile(r'^#\+(TITLE|AUTHOR|DATE|DESCRIPTION|LANGUAGE):\s*(.*?)\s*$', re.I)
TASK = re.compile(r'^((?:TODO|DONE|WAIT|NEXT|CANCELLED)\s+)?(.+?)(\s+:[-\w:]+:)?$')
CUSTOM_ID = re.compile(r'^:CUSTOM_ID:\s*(\S+)\s*$', re.I)
BEGIN_BLOCK = re.compile(r'^#\+BEGIN_(SRC|EXAMPLE|QUOTE|VERSE)\b\s*(.*)$', re.I)
NAME = re.compile(r'^#\+NAME:\s*([^\s]{1,120})\s*$', re.I)
LIST_LINE = re.compile(r'^(\s*)([-+]\s+|\d+[.)]\s+)(.*)$')


def inlines(text: str) -> list[dict]:
    """Text and styled/link spans, with no scriptable HTML payloads."""
    spans: list[dict] = []
    last = 0
    for match in INLINE.finditer(text):
        if match.start() > last:
            spans.append({'type': 'text', 'value': text[last:match.start()]})
        token = match.group(0)
        link = LINK.fullmatch(token)
        if link:
            spans.append({'type': 'link', 'target': link.group(1),
                          'label': link.group(2) if link.group(2) is not None else link.group(1)})
        elif match.group(2):
            spans.append({'type': 'target', 'value': match.group(2)})
        elif match.group(3):
            styles = {'*': 'strong', '/': 'em', '_': 'underline', '+': 'strike',
                      '=': 'code', '~': 'code'}
            spans.append({'type': styles[match.group(3)], 'value': match.group(4)})
        else:
            spans.append({'type': 'text', 'value': token})
        last = match.end()
    if last < len(text):
        spans.append({'type': 'text', 'value': text[last:]})
    return spans or [{'type': 'text', 'value': ''}]


def parse_org(source: str, path: str = '') -> dict:
    if not isinstance(source, str) or len(source.encode('utf-8')) > MAX_SOURCE_BYTES:
        raise ValueError('Org document exceeds the 1 MiB source limit')
    lines = source.splitlines()
    metadata = {}
    blocks: list[dict] = []
    headings = []
    diagnostics = []
    i = 0
    pending = []
    pending_line = 0
    pending_name = None
    ids = set()
    named = set()
    def allocate(stem: str) -> str:
        identifier = stem
        number = 2
        while identifier in ids:
            identifier = f'{stem}-{number}'
            number += 1
        ids.add(identifier)
        return identifier
    def emit(block: dict):
        nonlocal pending_name
        if pending_name is not None:
            name, line = pending_name
            block['name'] = name
            block['nameId'] = allocate('name-' + (re.sub(r'[^\w-]+','-',name.lower(),flags=re.U).strip('-') or 'target'))
            if name in named:
                diagnostics.append({'kind':'duplicate-name','value':name,'line':line})
            named.add(name)
            pending_name = None
        blocks.append(block)
    def flush():
        nonlocal pending_line
        if pending:
            emit({'type': 'paragraph', 'sourceLine':pending_line, 'inlines': inlines(' '.join(pending))})
            pending.clear()
            pending_line = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            flush(); i += 1; continue
        title = TITLE.match(line)
        if title:
            flush(); metadata[title.group(1).lower()] = title.group(2); i += 1; continue
        name = NAME.match(line)
        if name:
            flush()
            if pending_name is not None:
                diagnostics.append({'kind':'orphan-name','value':pending_name[0],'line':pending_name[1]})
            pending_name = (name.group(1), i + 1)
            i += 1; continue
        if line.startswith('#+') and not BEGIN_BLOCK.match(line):
            flush(); i += 1; continue
        head = HEADING.match(line)
        if head:
            flush()
            heading_line=i+1
            value = head.group(2)
            task = TASK.match(value)
            todo = (task.group(1) or '').strip() if task else ''
            title = task.group(2).strip() if task else value
            tags = task.group(3).strip(' :').split(':') if task and task.group(3) else []
            ident = ''
            if i + 2 < len(lines) and lines[i+1].strip().upper() == ':PROPERTIES:':
                j = i+2
                while j < len(lines) and lines[j].strip().upper() != ':END:':
                    custom = CUSTOM_ID.match(lines[j].strip())
                    if custom: ident = custom.group(1)
                    j += 1
                if j < len(lines): i = j
            if not ident:
                ident = re.sub(r'[^\w-]+', '-', title.lower(), flags=re.U).strip('-') or 'section'
            elif ident in ids:
                diagnostics.append({'kind':'duplicate-custom-id','value':ident,'line':heading_line})
            ident = allocate(ident)
            block = {'type': 'heading', 'sourceLine':heading_line, 'level': len(head.group(1)), 'id': ident,
                     'inlines': inlines(title), 'title': title, 'todo': todo, 'tags': tags}
            emit(block)
            headings.append({'id': ident, 'title': title, 'level': block['level']})
            i += 1; continue
        begin = BEGIN_BLOCK.match(line)
        if begin:
            flush()
            kind, language = begin.group(1).lower(), begin.group(2).strip()
            block_line=i+1
            content = []; i += 1
            while i < len(lines) and not re.match(r'^#\+END_' + kind + r'\s*$', lines[i], re.I):
                content.append(lines[i]); i += 1
            if i >= len(lines):
                diagnostics.append({'kind':'unterminated-block','value':kind.upper(),'line':block_line})
            emit({'type': kind, 'sourceLine':block_line, 'language': language[:60], 'text': '\n'.join(content)})
            i += 1; continue
        bullet = LIST_LINE.match(line)
        if bullet:
            flush(); block_line=i+1; ordered = bullet.group(2)[0].isdigit(); items = []
            while i < len(lines):
                item = LIST_LINE.match(lines[i])
                if not item or item.group(2)[0].isdigit() != ordered: break
                items.append(inlines(item.group(3)))
                i += 1
            emit({'type': 'list', 'sourceLine':block_line, 'ordered': ordered, 'items': items})
            continue
        if line.startswith('|') and line.rstrip().endswith('|'):
            flush(); block_line=i+1; rows = []
            while i < len(lines) and lines[i].startswith('|'):
                cells = [cell.strip() for cell in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r'[-+:]+', cell) for cell in cells):
                    rows.append([inlines(cell) for cell in cells])
                i += 1
            emit({'type': 'table', 'sourceLine':block_line, 'rows': rows[:200]}); continue
        if line.strip() in {'-----', '----- -----'}:
            flush(); emit({'type': 'rule', 'sourceLine':i+1}); i += 1; continue
        if line.lstrip().startswith(': '):
            flush(); block_line=i+1; code = []
            while i < len(lines) and lines[i].lstrip().startswith(': '):
                code.append(lines[i].lstrip()[2:]); i += 1
            emit({'type': 'example', 'sourceLine':block_line, 'language': '', 'text': '\n'.join(code)}); continue
        if line.startswith('# '):
            flush(); i += 1; continue
        if not pending:
            pending_line = i + 1
        pending.append(line.strip())
        i += 1
    flush()
    if pending_name is not None:
        diagnostics.append({'kind':'orphan-name','value':pending_name[0],'line':pending_name[1]})
    # Give dedicated targets stable, collision-free DOM IDs. Both the original
    # plain name and the generated id are carried in the interchange format.
    for block in blocks:
        spans = list(block.get('inlines', []))
        for item in block.get('items', []):
            spans.extend(item)
        for row in block.get('rows', []):
            for cell in row: spans.extend(cell)
        for unit in spans:
            if unit.get('type') != 'target': continue
            raw = unit['value']
            stem = 'target-' + (re.sub(r'[^\w-]+', '-', raw.lower(), flags=re.U).strip('-') or 'anchor')
            unit['id'] = allocate(stem)
    return {'format': 'monad.org.v1', 'path': path, 'metadata': metadata,
            'headings': headings, 'blocks': blocks, 'diagnostics': diagnostics,
            'sourceLength': len(source)}


def document_from_path(path: Path, display: str) -> dict:
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != '.org':
        raise ValueError('Only ordinary .org documents can be rendered')
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError('Org source is too large')
    return parse_org(path.read_text('utf-8'), display)
