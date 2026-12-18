import {useMemo} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import {manualPageIcon} from './manual-semantics';
import {normalizeManualPath,type ManualPage,readerHref} from './manual-api';
import type {ParsedManual} from './manual-document';

/** Only verified, navigable local chapter targets are offered. No fake links. */
export function linkedChapters(doc:ParsedManual|null,pages:ManualPage[],current:string):ManualPage[]{
 if(!doc)return [];
 const known=new Map(pages.map(page=>[page.path,page]));const found:ManualPage[]=[];const seen=new Set<string>();
 const parser=new DOMParser().parseFromString(doc.html,'text/html');
 for(const a of parser.querySelectorAll('a[href]')){
  try{
   const url=new URL(a.getAttribute('href')||'',location.href);
   const path=normalizeManualPath(url.searchParams.get('manual')||'');
   if(!path||path===current||seen.has(path)||!known.has(path))continue;
   seen.add(path);found.push(known.get(path)!);
  }catch{ /* ignore malformed upstream references */ }
  if(found.length>=6)break;
 }
 if(found.length)return found;
 const currentPage=known.get(current);return pages.filter(p=>p.path!==current&&p.group===currentPage?.group).slice(0,4);
}
export function ManualRelated({pages,doc,current,onNavigate}:{pages:ManualPage[];doc:ParsedManual|null;current:string;onNavigate:(path:string)=>void}){
 const related=useMemo(()=>linkedChapters(doc,pages,current),[pages,doc,current]);
 if(!related.length)return null;
 return <section className="manual-related" aria-label="Related reading">
  <header><NytrixIcon name="route"/><span>CONNECTED READING</span></header>
  <div className="manual-related__items">{related.map(page=><button type="button" key={page.path}
   title={`Read ${page.title} · ${readerHref(page.path)}`} onClick={()=>onNavigate(page.path)}>
   <NytrixIcon name={manualPageIcon(page)}/><span>{page.title}</span><NytrixIcon name="chevron"/>
  </button>)}</div>
  <a href="reader.html?manual=mark%2Findex.html"><NytrixIcon name="library"/>Browse complete manual<NytrixIcon name="external"/></a>
 </section>;
}
