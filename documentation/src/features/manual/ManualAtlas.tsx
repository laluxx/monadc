import {useDeferredValue,useMemo,useState} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import {manualGroupIcon,manualPageIcon,manualPageTone} from './manual-semantics';
import type {ManualPage} from './manual-api';

type Section='all'|'reference'|'generated'|'extensions'|'bookmarks';
const GROUP_ORDER=['Welcome','Overview','Getting Started','Language Reference','Tools','Contribute','About','Indices and tables','Monad Extensions','Additional Reference','Compiler-Generated'];

/** A chapter explorer, not another toolbar or an external destination.
 * Its only outgoing actions resolve to pages returned by the actual local catalog. */
export function ManualAtlas({pages,current,saved,onChoose}:{
 pages:ManualPage[];current:string;saved:string[];onChoose:(path:string)=>void;
}){
 const [section,setSection]=useState<Section>('all');
 const [query,setQuery]=useState('');
 const deferredQuery=useDeferredValue(query);
 const valid=useMemo(()=>pages.filter(page=>page.path!=='index.html'),[pages]);
 const groups=useMemo(()=>{
  const term=deferredQuery.trim().toLocaleLowerCase();
  const matches=valid.filter(page=>{
   if(section==='reference'&&(page.group==='Compiler-Generated'||page.group==='Monad Extensions'))return false;
   if(section==='generated'&&page.group!=='Compiler-Generated')return false;
   if(section==='extensions'&&page.group!=='Monad Extensions')return false;
   if(section==='bookmarks'&&!saved.includes(page.path))return false;
   return !term||`${page.title} ${page.group} ${page.path}`.toLocaleLowerCase().includes(term);
  });
  return GROUP_ORDER.map(group=>({group,items:matches.filter(page=>page.group===group)})).filter(row=>row.items.length)
   .concat([...new Set(matches.map(page=>page.group))].filter(group=>!GROUP_ORDER.includes(group))
    .map(group=>({group,items:matches.filter(page=>page.group===group)})));
 },[deferredQuery,section,valid,saved]);
 const derived=valid.filter(page=>page.origin==='agda-draft').length;
 const awaiting=valid.filter(page=>page.origin==='local-draft'||!page.origin&&page.group!=='Compiler-Generated'&&page.group!=='Monad Extensions').length;
 const totals={
  all:valid.length,reference:valid.filter(page=>!['Compiler-Generated','Monad Extensions'].includes(page.group)).length,
  generated:valid.filter(page=>page.group==='Compiler-Generated').length,
  extensions:valid.filter(page=>page.group==='Monad Extensions').length,bookmarks:saved.filter(path=>valid.some(page=>page.path===path)).length
 };
 const tabs:readonly {key:Section;label:string;icon:'library'|'book'|'cpu'|'layers'|'checklist'}[]=[
  {key:'all',label:'All chapters',icon:'library'},
  {key:'reference',label:'Agda reference',icon:'book'},
  {key:'generated',label:'Generated Mark',icon:'cpu'},
  {key:'extensions',label:'Monad extensions',icon:'layers'},
  {key:'bookmarks',label:'Saved',icon:'checklist'}
 ];
 return <div className="manual-atlas">
  <header className="manual-atlas__intro">
   <div className="manual-atlas__seal"><NytrixIcon name="library"/></div>
   <div><span className="manual-atlas__eyebrow">MONAD / REFERENCE ATLAS</span>
    <p>Every chapter, one place.</p><small>Explore the local Agda-aligned reference, Monad extensions, and compiler-generated documentation.</small></div>
  </header>
  <div className="manual-atlas__search"><NytrixIcon name="search"/><input
   autoComplete="off" spellCheck={false} aria-label="Filter the chapter atlas" placeholder="Filter by language feature, chapter or path…"
   value={query} onChange={event=>setQuery(event.target.value)}/>
   {query&&<button type="button" onClick={()=>setQuery('')} aria-label="Clear atlas filter">Clear</button>}
  </div>
  <div className="manual-atlas__tabs" role="group" aria-label="Chapter collection">
   {tabs.map(tab=><button key={tab.key} type="button" className={section===tab.key?'is-selected':''} aria-pressed={section===tab.key}
    onClick={()=>setSection(tab.key)}><NytrixIcon name={tab.icon}/>{tab.label}<span>{totals[tab.key]}</span></button>)}
  </div>
  <div className="manual-atlas__summary"><span>{groups.reduce((sum,row)=>sum+row.items.length,0)} matching chapters</span>
   <span>{derived} Agda-derived drafts · {awaiting} chapters awaiting import</span></div>
  {groups.length?<div className="manual-atlas__sections">{groups.map(({group,items})=><section key={group}>
   <h3><NytrixIcon name={manualGroupIcon(group)}/>{group}<small>{items.length}</small></h3>
   <div className="manual-atlas__grid">{items.map((page,index)=><button type="button" key={page.path} onClick={()=>onChoose(page.path)}
    className={`manual-atlas__chapter ${current===page.path?'is-current':''}`} aria-current={current===page.path?'page':undefined}>
    <span className={`manual-atlas__chapter-icon manual-atlas__chapter-icon--${manualPageTone(page)}`}><NytrixIcon name={manualPageIcon(page)}/></span>
    <span className="manual-atlas__chapter-detail"><strong>{page.title}</strong><small>{page.path}</small></span>
    {saved.includes(page.path)?<NytrixIcon name="check" className="manual-atlas__bookmark"/>:<span className="manual-atlas__number">{String(index+1).padStart(2,'0')}</span>}
   </button>)}</div>
  </section>)}</div>:<div className="manual-atlas__empty"><NytrixIcon name="search"/>
   <strong>No matching chapters</strong><p>Try another term or choose a different collection.</p>
   <button type="button" onClick={()=>{setQuery('');setSection('all');}}>Show all chapters</button></div>}
 </div>;
}
