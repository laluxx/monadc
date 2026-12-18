import { useDeferredValue, useMemo, useState, type CSSProperties } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { EmptyState } from '../../components/primitives/Action';
import type { SourceEntry } from './source-api';

type Branch={name:string;path:string;depth:number;isFolder:boolean;entry?:SourceEntry;children:number};
function buildTree(entries:readonly SourceEntry[],filter:string,expanded:Set<string>):Branch[]{
 const query=filter.toLocaleLowerCase().trim();
 const filtered=query?entries.filter(x=>x.path.toLocaleLowerCase().includes(query)):entries;
 const tree=new Map<string,Branch>();
 for(const entry of filtered){
   const segments=entry.path.split('/');
   for(let index=0;index<segments.length;index++){
     const path=segments.slice(0,index+1).join('/'),isFolder=index<segments.length-1;
     const known=tree.get(path);
     if(known){if(isFolder)known.children++;continue;}
     tree.set(path,{name:segments[index]!,path,depth:index,isFolder,entry:isFolder?undefined:entry,children:isFolder?1:0});
   }
 }
 return [...tree.values()].filter(branch=>{
   if(query)return true;
   const parts=branch.path.split('/');
   return parts.slice(0,-1).every((_,index)=>expanded.has(parts.slice(0,index+1).join('/')));
 }).sort((a,b)=>{
   // Hierarchical pre-order rather than sorting all folders ahead of all files.
   const ap=a.path.split('/'),bp=b.path.split('/');
   for(let i=0;i<Math.min(ap.length,bp.length);i++){
     if(ap[i]===bp[i])continue;
     const aFolder=tree.has(ap.slice(0,i+1).join('/')) && tree.get(ap.slice(0,i+1).join('/'))?.isFolder;
     const bFolder=tree.has(bp.slice(0,i+1).join('/')) && tree.get(bp.slice(0,i+1).join('/'))?.isFolder;
     if(aFolder!==bFolder)return aFolder?-1:1;
     return ap[i]!.localeCompare(bp[i]!,undefined,{numeric:true});
   }
   return ap.length-bp.length;
 });
}
export function SourceTree({entries,active,onOpen,loading,error}: {
  entries:SourceEntry[];active:string|null;onOpen:(path:string)=>void;loading:boolean;error:string;
}){
 const [filter,setFilter]=useState('');
 const deferred=useDeferredValue(filter);
 const [expanded,setExpanded]=useState<Set<string>>(()=>new Set(['core','src','documentation','compiler','lib','tests']));
 const branches=useMemo(()=>buildTree(entries,deferred,expanded),[entries,deferred,expanded]);
 const visible=branches.slice(0,900);
 return <section className="source-tree" aria-label="Project file explorer">
   <div className="source-panel-heading"><span className="source-label"><NytrixIcon name="folder"/> EXPLORER</span>
     <span className="source-count">{entries.length.toLocaleString()}</span></div>
   <label className="source-tree-filter"><NytrixIcon name="search"/>
      <input type="search" value={filter} onChange={e=>setFilter(e.target.value)}
        placeholder="Find a file or folder…" aria-label="Filter project files" data-source-filter />
      {filter&&<button type="button" aria-label="Clear filter" onClick={()=>setFilter('')}>×</button>}
   </label>
   <div className="source-tree-scroll" role="tree" aria-label="Project files">
     {loading&&<div className="source-tree-placeholder">Indexing local files…</div>}
     {error&&<div className="source-tree-error" role="alert">{error}</div>}
     {!loading&&!error&&!visible.length&&<EmptyState icon="search" title="No matching files" description="Try a shorter path, name, or extension."/>}
     {visible.map(branch=><button key={branch.path} type="button" role="treeitem"
       aria-expanded={branch.isFolder?(deferred?true:expanded.has(branch.path)):undefined}
       aria-selected={!branch.isFolder&&active===branch.path}
       title={branch.path}
       style={{'--source-depth':branch.depth} as CSSProperties}
       className={`source-tree-row ${branch.isFolder?'is-folder':'is-file'}`}
       onClick={()=>{
         if(!branch.isFolder){onOpen(branch.path);return;}
         setExpanded(previous=>{
           const next=new Set(previous);if(next.has(branch.path))next.delete(branch.path);else next.add(branch.path);return next;
         });
       }}>
       <span className="source-tree-indent" aria-hidden="true"/>
       {branch.isFolder?<NytrixIcon name="chevron" className={deferred||expanded.has(branch.path)?'source-expanded':''}/>:<span className="source-tree-file-spacer"/>}
       <NytrixIcon name={branch.isFolder?'folder':branch.entry?.kind==='text'?'code':'file'}/>
       <span className="source-tree-name">{branch.name}</span>
       {branch.isFolder&&<small>{branch.children}</small>}
     </button>)}
     {branches.length>visible.length&&<p className="source-tree-placeholder">Showing {visible.length} of {branches.length} entries. Filter to narrow the tree.</p>}
   </div>
   <div className="source-tree-bottom"><NytrixIcon name="check"/> LOCAL CHECKOUT <span>·</span> {entries.filter(x=>x.kind==='text').length} text files</div>
 </section>;
}
