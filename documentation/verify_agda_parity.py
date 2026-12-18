#!/usr/bin/env python3
"""Audit Monad's pinned Agda 2.9.0-rc3 manual structure and internal hyperlinks.

This distinguishes structural parity (all chapters available locally) from
content parity (actual imported upstream HTML). It never mislabels scaffolds as
imported source. Called from repository root or any directory.

    python3 documentation/verify_agda_parity.py
    python3 documentation/verify_agda_parity.py --json
    python3 documentation/verify_agda_parity.py --require-content
"""
from __future__ import annotations
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

ROOT=Path(__file__).resolve().parent/'manual'
AGDA_GROUPS={'Welcome':1,'Overview':1,'Getting Started':6,'Language Reference':51,
             'Tools':13,'Contribute':1,'About':1,'Indices and tables':2}
EXTRA_GROUPS={'Monad Extensions':5}
UPSTREAM_SOURCE='https://agda.readthedocs.io/en/v2.9.0-rc3/'

class Links(HTMLParser):
 def __init__(self):
  super().__init__();self.hrefs=[];self.images=[];self.ids=set()
 def handle_starttag(self,tag,attrs):
  data=dict(attrs)
  if data.get('id'):self.ids.add(data['id'])
  if tag=='a' and data.get('href'):self.hrefs.append(data['href'])
  if tag=='img' and data.get('src'):self.images.append(data['src'])

def resolve_local(source:str,href:str):
 raw=href.strip()
 if not raw or raw.startswith(('mailto:','javascript:','data:','#')):return None
 parsed=urlsplit(raw)
 if parsed.scheme or parsed.netloc:return None
 if parsed.path.startswith('/documentation/reference/mark/'):
  relative=parsed.path[len('/documentation/reference/mark/'):]
 elif parsed.path.startswith('/'):
  return None
 else:relative=str(PurePosixPath(source).parent/parsed.path)
 path=PurePosixPath(unquote(relative))
 if '..' in path.parts or path.is_absolute():return None
 return str(path)

def audit():
 catalog=json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))
 entries=catalog['pages'];groups=Counter(p['group'] for p in entries)
 missing=[p['path'] for p in entries if not (ROOT/p['path']).is_file()]
 wrong_groups={group:{'expected':count,'found':groups[group]}
               for group,count in {**AGDA_GROUPS,**EXTRA_GROUPS}.items() if groups[group]!=count}
 known={item['path'] for item in entries}
 broken=[];scaffolds=[];checked_links=0;verified_provenance=[]
 for page in entries:
  source=page['path'];file=ROOT/source
  if not file.is_file():continue
  html=file.read_text(encoding='utf-8',errors='replace')
  if page['group']!='Monad Extensions':
   if 'Editorial scaffold.' in html or 'chapter is ready for compiler-checked explanations' in html:scaffolds.append(source)
   if 'class="manual-original-credit"' in html and 'Agda 2.9.0-rc3' in html:verified_provenance.append(source)
  parser=Links();parser.feed(html)
  for href in parser.hrefs+parser.images:
   local=resolve_local(source,href)
   if local is None:continue
   checked_links+=1
   if not (ROOT/local).is_file():broken.append({'from':source,'target':local,'href':href})
 imported=int(catalog.get('upstream',{}).get('imported_pages',0))
 structural=not missing and not wrong_groups and len(entries)>=81
 content=(structural and imported>=sum(AGDA_GROUPS.values())
          and len(verified_provenance)>=sum(AGDA_GROUPS.values()) and not scaffolds and not broken)
 return {'agda_reference':UPSTREAM_SOURCE,'release':'2.9.0-rc3',
         'listed_pages':len(entries),'canonical_agda_chapters':sum(AGDA_GROUPS.values()),
         'local_monad_extensions':groups['Monad Extensions'],'structure_parity':structural,
         'content_parity':content,'imported_pages':imported,'scaffold_pages':len(scaffolds),'credited_agda_pages':len(verified_provenance),
         'missing_pages':missing,'wrong_group_counts':wrong_groups,'checked_internal_links':checked_links,
         'broken_links':broken[:200],'has_agda_license':(ROOT/'AGDA-LICENSE.txt').is_file()}

def main():
 cli=argparse.ArgumentParser(description=__doc__)
 cli.add_argument('--json',action='store_true');cli.add_argument('--require-content',action='store_true')
 args=cli.parse_args();report=audit()
 if args.json:print(json.dumps(report,indent=2,ensure_ascii=False))
 else:
  print(f"Agda 2.9.0-rc3 structural parity: {report['structure_parity']} ({report['listed_pages']} local chapters)")
  print(f"Upstream prose content parity: {report['content_parity']} ({report['imported_pages']} imported, {report['scaffold_pages']} scaffolds)")
  print(f"Internal links: {report['checked_internal_links']} checked, {len(report['broken_links'])} broken")
  for entry in report['broken_links'][:12]:print(f"  {entry['from']} -> {entry['target']}")
  if not report['content_parity']:
   print('To import source prose: python3 documentation/sync_agda_290rc3.py --replace')
 if not report['structure_parity'] or report['broken_links'] or not report['has_agda_license']:return 1
 if args.require_content and not report['content_parity']:return 2
 return 0
if __name__=='__main__':raise SystemExit(main())
