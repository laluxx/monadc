import { useMemo, useState } from 'react';
import { ReadingRailHeading,ReadingField,ReadingListButton,ReadingEmpty,ReadingIconButton } from '../../components/reading/ReadingWorkspace';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { parseBookmarkKey } from './useInfoReader';
import type { InfoCatalog,InfoDocument,InfoTarget } from './info-api';

const INITIAL=70;
export function InfoLibrary({catalog,target,navigate,bookmarks,onSearch,compact=false}:{
  catalog:InfoCatalog|null;target:InfoTarget;navigate:(target:InfoTarget)=>void;
  bookmarks:string[];onSearch:()=>void;compact?:boolean;
}){
  const [filter,setFilter]=useState('');
  const [limit,setLimit]=useState(INITIAL);
  const manuals=useMemo(()=>catalog?.manuals.filter(manual=>`${manual.id} ${manual.title}`.toLowerCase().includes(filter.trim().toLowerCase()))||[],[catalog,filter]);
  const found=manuals.slice(0,limit);
  return <div className={`info-library ${compact?'info-library--compact':''}`}>
    <div className="info-library__masthead"><span className="info-library__emblem"><NytrixIcon name="book"/></span>
      <span><strong>GNU Info</strong><small>REFERENCE LIBRARY</small></span></div>
    <ReadingRailHeading eyebrow="Browse" title="Manuals" action={<ReadingIconButton icon="search" label="Search all manuals" onClick={onSearch}/>}/>
    <div className="info-library__filter"><ReadingField id={compact?'info-manual-filter-sheet':'info-react-manual-filter'}
      label="Filter installed manuals" placeholder="Find a manual…" value={filter} onChange={value=>{setFilter(value);setLimit(INITIAL);}}/></div>
    <div className="info-library__section"><span>INSTALLED</span><small>{catalog?.manuals.length??'—'}</small></div>
    {catalog?.has_dir&&<ReadingListButton icon="layers" title="Info directory" active={target.manual==='dir'}
      description="Browse all installed manuals" onClick={()=>navigate({manual:'dir',node:'Top'})}/>}
    <nav aria-label="Installed GNU Info manuals" className="info-library__list">
      {found.map(manual=><ReadingListButton key={manual.id} icon="book" title={manual.title||manual.id}
        description={manual.id!==manual.title?manual.id:undefined} active={target.manual===manual.id}
        onClick={()=>navigate({manual:manual.id,node:'Top'})}/>)}
      {!manuals.length&&<ReadingEmpty icon="search" title="No manuals found" description="Try another name or clear the filter."/>}
      {manuals.length>limit&&<button type="button" className="info-library__more" onClick={()=>setLimit(value=>value+INITIAL)}>
        Show more · {manuals.length-limit} remaining</button>}
    </nav>
    {bookmarks.length>0&&<div className="info-library__bookmarks">
      <div className="info-library__section"><span>SAVED PLACES</span><small>{bookmarks.length}</small></div>
      {[...bookmarks].reverse().slice(0,6).map(key=>{
        const entry=parseBookmarkKey(key);
        return entry?<ReadingListButton key={key} icon="check" title={entry.node} description={entry.manual}
          active={target.manual===entry.manual&&target.node===entry.node} onClick={()=>navigate(entry)}/>:null;
      })}
    </div>}
    <div className="info-library__footer"><NytrixIcon name="info"/> Native Info sources, structured for reading. <span>No generated copies.</span></div>
  </div>;
}

export function InfoOutline({data,target,navigate,onSearch,compact=false}:{
  data:InfoDocument|null;target:InfoTarget;navigate:(target:InfoTarget)=>void;
  onSearch:()=>void;compact?:boolean;
}){
  const [filter,setFilter]=useState('');
  const [limit,setLimit]=useState(90);
  const nodes=useMemo(()=>data?.toc.filter(item=>item.name.toLowerCase().includes(filter.trim().toLowerCase()))||[],[data,filter]);
  return <nav className={`info-outline ${compact?'info-outline--compact':''}`} aria-label="Manual contents">
    <ReadingRailHeading eyebrow="Outline" title="Contents" action={<ReadingIconButton icon="search" label="Search GNU Info" onClick={onSearch}/>}/>
    <div className="info-outline__filter"><ReadingField id={compact?'info-outline-filter-sheet':'info-react-toc-filter'}
      label="Filter nodes" value={filter} onChange={value=>{setFilter(value);setLimit(90);}} placeholder="Find a node…"/></div>
    <div className="info-library__section"><span>{target.manual.toUpperCase()}</span><small>{data?.toc.length??0} NODES</small></div>
    <ol className="info-outline__nodes">
      {nodes.slice(0,limit).map((item,index)=><li key={`${item.name}:${index}`}>
        <button type="button" className={target.node===item.name?'is-current':''}
          aria-current={target.node===item.name?'location':undefined} onClick={()=>navigate({manual:target.manual,node:item.name})}>
          <span className="info-outline__index">{String(index+1).padStart(2,'0')}</span>
          <span>{item.name}</span>{target.node===item.name&&<NytrixIcon name="check"/>}
        </button></li>)}
    </ol>
    {!nodes.length&&<ReadingEmpty icon="layers" title="No matching nodes" description="Try a shorter query to reveal the manual structure."/>}
    {nodes.length>limit&&<button type="button" className="info-library__more" onClick={()=>setLimit(value=>value+90)}>Show more · {nodes.length-limit} remaining</button>}
    <div className="info-outline__hint"><NytrixIcon name="key"/><span><kbd>n</kbd> / <kbd>p</kbd> move through logical nodes<br/><kbd>j</kbd> / <kbd>k</kbd> scroll the page</span></div>
  </nav>;
}
