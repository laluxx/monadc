import {useCallback,useEffect,useRef,useState} from 'react';
import {GIT_HASH,historyHref,listCommits,readPatch,type Commit,type CommitFilters} from './history-api';
import {parsePatch,type PatchDocument} from './diff-model';

const CACHE_LIMIT=14;
function initialCommit():string|null {
  const id=new URLSearchParams(location.search).get('commit');
  return id&&GIT_HASH.test(id)?id:null;
}
function initialFilters():CommitFilters {
  const params=new URLSearchParams(location.search);
  return {query:(params.get('q')||'').slice(0,120),path:(params.get('path')||'').slice(0,300)};
}
/** Controller owns asynchronous I/O, URL history, request cancellation and
 * cache lifetimes; presentation components never fetch or mutate Git state. */
export function useHistory(){
  const [filters,setFilters]=useState<CommitFilters>(initialFilters);
  const [entries,setEntries]=useState<Commit[]>([]);
  const [total,setTotal]=useState(0);
  const [hasMore,setHasMore]=useState(false);
  const [busy,setBusy]=useState(true);
  const [pageError,setPageError]=useState('');
  const [selected,setSelected]=useState<string|null>(initialCommit);
  const [patch,setPatch]=useState<PatchDocument|null>(null);
  const [patchBusy,setPatchBusy]=useState(false);
  const [patchError,setPatchError]=useState('');
  const [revision,setRevision]=useState(0);
  const listAbort=useRef<AbortController|null>(null);
  const patchAbort=useRef<AbortController|null>(null);
  const patchCache=useRef(new Map<string,PatchDocument>());
  const pageIndex=useRef(0);
  const currentFilter=useRef(filters);currentFilter.current=filters;

  useEffect(()=>{
    const controller=new AbortController();listAbort.current?.abort();listAbort.current=controller;
    setBusy(true);setPageError('');setEntries([]);setTotal(0);setHasMore(false);pageIndex.current=0;
    listCommits(filters,0,controller.signal).then(page=>{
      if(controller.signal.aborted)return;
      setEntries(page.commits);setTotal(page.total);setHasMore(page.hasMore);pageIndex.current=page.offset+page.commits.length;
    }).catch(error=>{if(!controller.signal.aborted)setPageError(error instanceof Error?error.message:String(error));})
      .finally(()=>{if(!controller.signal.aborted)setBusy(false);});
    return()=>controller.abort();
  },[filters.query,filters.path,revision]);

  useEffect(()=>{
    patchAbort.current?.abort();
    if(!selected){setPatch(null);setPatchError('');setPatchBusy(false);return;}
    const cached=patchCache.current.get(selected);
    if(cached){setPatch(cached);setPatchBusy(false);setPatchError('');return;}
    const controller=new AbortController();patchAbort.current=controller;
    setPatch(null);setPatchError('');setPatchBusy(true);
    readPatch(selected,controller.signal).then(text=>{
      if(controller.signal.aborted)return;
      const parsed=parsePatch(text);
      const cache=patchCache.current;
      cache.delete(selected);cache.set(selected,parsed);
      if(cache.size>CACHE_LIMIT)cache.delete(cache.keys().next().value!);
      setPatch(parsed);
    }).catch(error=>{if(!controller.signal.aborted)setPatchError(error instanceof Error?error.message:String(error));})
      .finally(()=>{if(!controller.signal.aborted)setPatchBusy(false);});
    return()=>controller.abort();
  },[selected,revision]);

  const loadMore=useCallback(async()=>{
    if(busy||!hasMore)return;
    const controller=new AbortController();listAbort.current=controller;
    setBusy(true);setPageError('');
    try{
      const page=await listCommits(currentFilter.current,pageIndex.current,controller.signal);
      if(controller.signal.aborted)return;
      setEntries(previous=>{
        const seen=new Set(previous.map(commit=>commit.hash));
        return [...previous,...page.commits.filter(commit=>!seen.has(commit.hash))];
      });
      setTotal(page.total);setHasMore(page.hasMore);pageIndex.current=page.offset+page.commits.length;
    }catch(error){if(!controller.signal.aborted)setPageError(error instanceof Error?error.message:String(error));}
    finally{if(!controller.signal.aborted)setBusy(false);}
  },[busy,hasMore]);

  const select=useCallback((hash:string|null,options:{replace?:boolean;file?:string;hunk?:number}={})=>{
    if(hash&&!GIT_HASH.test(hash))return;
    setSelected(hash);
    const url=hash?historyHref(hash,options.file,options.hunk):'history.html';
    const next= new URL(url,document.baseURI);
    const filter=currentFilter.current;
    if(filter.query)next.searchParams.set('q',filter.query);
    if(filter.path)next.searchParams.set('path',filter.path);
    const method=options.replace?'replaceState':'pushState';
    if(location.protocol==='http:'||location.protocol==='https:')
      history[method]({commit:hash},'',next.pathname+next.search);
    window.dispatchEvent(new Event('monad:location'));
  },[]);

  const applyFilters=useCallback((value:CommitFilters)=>{
    setFilters(value);setSelected(null);setPatch(null);
    const next=new URL('history.html',document.baseURI);
    if(value.query)next.searchParams.set('q',value.query);
    if(value.path)next.searchParams.set('path',value.path);
    if(new URLSearchParams(location.search).get('monad_pane')==='1')next.searchParams.set('monad_pane','1');
    if(location.protocol==='http:'||location.protocol==='https:')history.pushState(null,'',next.pathname+next.search);
    window.dispatchEvent(new Event('monad:location'));
  },[]);
  const refresh=useCallback(()=>{patchCache.current.clear();setRevision(value=>value+1);},[]);
  useEffect(()=>{
    const onPop=()=>{
      const params=new URLSearchParams(location.search);
      setSelected(initialCommit());
      setFilters({query:(params.get('q')||'').slice(0,120),path:(params.get('path')||'').slice(0,300)});
    };
    window.addEventListener('popstate',onPop);return()=>window.removeEventListener('popstate',onPop);
  },[]);
  return {entries,total,hasMore,busy,pageError,filters,selected,patch,patchBusy,patchError,
    select,applyFilters,loadMore,refresh};
}
