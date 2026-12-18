"""Static cross-reference audit for authored Monad Org files.

It validates what can be validated *without* importing Wikipedia or querying
installed Info manuals. Dynamic references are counted as deferred instead of
being falsely reported broken or falsely certified. Pure stdlib; no network.
"""
from __future__ import annotations

import json
from pathlib import Path

try:
    from .org_contract import document_from_path
except ImportError:
    from org_contract import document_from_path

COLOR_NAMES = {'success','danger','warning','info','accent','muted','math','code'}
ICON_NAMES = {'book','info','link','code','wiki','proof','math','source','check','warning','search','terminal','command'}
MAX_ISSUES = 300


def _links(model):
    for block in model.get('blocks', []):
        groups=[block.get('inlines',[])]+block.get('items',[])
        for row in block.get('rows',[]):
            groups.extend(row)
        for spans in groups:
            for unit in spans:
                if unit.get('type')=='link':
                    yield unit.get('target','')


def _anchors(model):
    heads=model.get('headings',[])
    anchors={f'#{head["id"]}' for head in heads}
    anchors.update('*'+h['title'] for h in heads)
    anchors.update(h['title'] for h in heads)
    for block in model.get('blocks',[]):
        if block.get('name'):
            anchors.add(block['name']);anchors.add('#'+block['nameId'])
        groups=[block.get('inlines',[])]+block.get('items',[])
        for row in block.get('rows',[]):groups.extend(row)
        for group in groups:
            for span in group:
                if span.get('type')=='target':
                    anchors.add(span['value']);anchors.add('#'+span['id'])
    return anchors


def audit(root: Path) -> dict:
    root=root.resolve(strict=True)
    docs=sorted(p for p in root.rglob('*.org') if not any(x.startswith('.') or x in {'vendor','node_modules','__pycache__'} for x in p.relative_to(root).parts))
    models={};issues=[];count=0;deferred=0
    def issue(file,link,reason):
        if len(issues)<MAX_ISSUES:issues.append({'file':str(file.relative_to(root)),'link':link,'kind':reason})
    for file in docs:
        try:models[file]=document_from_path(file,file.relative_to(root).as_posix())
        except (OSError,ValueError,UnicodeError) as ex:issue(file,'',f'invalid-org-source: {type(ex).__name__}')
    anchor_cache={file:_anchors(model) for file,model in models.items()}
    for file,model in models.items():
        for diagnostic in model.get('diagnostics',[]):
            issue(file, diagnostic.get('value',''),
                  f"{diagnostic.get('kind','org-diagnostic')}:{diagnostic.get('line','?')}")
        for link in _links(model):
            count+=1
            if link.startswith(('wiki:','info:','command:')):
                deferred+=1  # Their availability depends on local corpus, INFOPATH, active commands.
                continue
            if link.startswith(('https://','http://')):deferred+=1;continue
            if link.startswith('icon:'):
                if link[5:] not in ICON_NAMES:issue(file,link,'unknown-icon')
                continue
            if link.startswith('color:'):
                if link[6:] not in COLOR_NAMES:issue(file,link,'unknown-color')
                continue
            if link.startswith('file:') or link.startswith('../') or link.startswith('./'):
                spec=link[5:] if link.startswith('file:') else link
                name,sep,search=spec.partition('::')
                if not name or name.startswith('/') or '\\' in name or ':' in name:
                    issue(file,link,'unsupported-file-target');continue
                candidate=(file.parent/name).resolve()
                allowed_project_root=root.parent / 'core'
                if candidate.is_relative_to(allowed_project_root):
                    deferred+=1  # Compiler Core is optional in the documentation-only checkout.
                    continue
                if not candidate.is_relative_to(root):
                    issue(file,link,'path-outside-documentation');continue
                if not candidate.is_file() or candidate.is_symlink():
                    issue(file,link,'missing-local-file');continue
                if candidate.suffix=='.org':
                    if search and (candidate not in models or search not in anchor_cache[candidate]):
                        issue(file,link,'missing-org-anchor')
                elif candidate.suffix not in {'.txt','.mon','.md','.texi','.info'} and candidate.name not in {'LICENSE','COPYING','NOTICE'}:
                    issue(file,link,'unsupported-local-source-type')
                elif search: issue(file,link,'unsupported-non-org-anchor')
                continue
            if link.startswith('#') or ':' not in link:
                if link not in anchor_cache[file]:issue(file,link,'missing-internal-target')
                continue
            issue(file,link,'unsupported-scheme')
    return {'ok':not issues,'pages':len(docs),'checked':count,'deferred':deferred,
            'issues':issues,'truncated':len(issues)>=MAX_ISSUES}


if __name__=='__main__':
    print(json.dumps(audit(Path(__file__).resolve().parent),indent=2,ensure_ascii=False))
