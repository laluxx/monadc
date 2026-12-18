import { useCallback, useEffect, useRef, useState } from 'react';
import { infoHref, loadInfoCatalog, loadInfoNode, parseInfoLocation, validTarget,
  type InfoCatalog,type InfoDocument,type InfoTarget } from './info-api';

const BOOKMARK_KEY='monad:info:bookmarks:v2';
const MAX_HISTORY=120,MAX_BOOKMARKS=120;
function same(a:InfoTarget,b:InfoTarget){return a.manual===b.manual&&a.node===b.node;}
export function keyFor(target:InfoTarget){return `${target.manual}\u0000${target.node}`;}
export function parseBookmarkKey(key:string):InfoTarget|null{
  const position=key.indexOf('\u0000');
  if(position<1)return null;
  const target={manual:key.slice(0,position),node:key.slice(position+1)};
  return validTarget(target)?target:null;
}
function loadBookmarks():string[]{
  try {
    const data:unknown=JSON.parse(localStorage.getItem(BOOKMARK_KEY)||'[]');
    return Array.isArray(data)?data.filter((entry):entry is string=>typeof entry==='string'&&
      parseBookmarkKey(entry)!==null).slice(-MAX_BOOKMARKS):[];
  }catch{return [];}
}

/** Data/model controller only. No layout, DOM creation, direct text rendering
 * or duplicated pane/window management belongs here. */
export function useInfoReader(){
  const [target,setTarget]=useState<InfoTarget>(()=>parseInfoLocation(window.location.search));
  const [data,setData]=useState<InfoDocument|null>(null);
  const [catalog,setCatalog]=useState<InfoCatalog|null>(null);
  const [busy,setBusy]=useState(true);
  const [error,setError]=useState('');
  const [history,setHistory]=useState<InfoTarget[]>([]);
  const [forward,setForward]=useState<InfoTarget[]>([]);
  const [bookmarks,setBookmarks]=useState<string[]>(loadBookmarks);
  const currentRef=useRef(target);currentRef.current=target;
  const documentRef=useRef(data);documentRef.current=data;
  const historyRef=useRef(history);historyRef.current=history;
  const forwardRef=useRef(forward);forwardRef.current=forward;

  useEffect(()=>{
    const controller=new AbortController();
    loadInfoCatalog(controller.signal).then(payload=>{if(!controller.signal.aborted)setCatalog(payload);})
      .catch(exc=>{if(!controller.signal.aborted)setError(String(exc));});
    return()=>controller.abort();
  },[]);
  useEffect(()=>{
    const controller=new AbortController();setBusy(true);setError('');
    loadInfoNode(target,controller.signal).then(payload=>{
      if(controller.signal.aborted)return;
      setData(payload);setBusy(false);document.title=`${payload.node.name} · ${target.manual} · Monad`;
    }).catch(exc=>{
      if(controller.signal.aborted)return;
      setError(exc instanceof Error?exc.message:String(exc));setBusy(false);setData(null);
    });
    return()=>controller.abort();
  },[target.manual,target.node]);

  const navigate=useCallback((next:InfoTarget,options:{replace?:boolean;record?:boolean}={})=>{
    if(!validTarget(next))return;
    const current=currentRef.current;
    if(same(current,next))return;
    if(options.record!==false){setHistory(items=>[...items.slice(-(MAX_HISTORY-1)),current]);setForward([]);}
    if(options.replace)window.history.replaceState({info:next},'',infoHref(next));
    else window.history.pushState({info:next},'',infoHref(next));
    currentRef.current=next;setTarget(next);
    window.dispatchEvent(new Event('monad:location'));
  },[]);
  const back=useCallback(()=>{
    const items=historyRef.current;if(!items.length)return;
    const previous=items[items.length-1]!;
    setHistory(items.slice(0,-1));setForward(entries=>[currentRef.current,...entries]);
    window.history.pushState({info:previous},'',infoHref(previous));
    currentRef.current=previous;setTarget(previous);
    window.dispatchEvent(new Event('monad:location'));
  },[]);
  const ahead=useCallback(()=>{
    const items=forwardRef.current;if(!items.length)return;
    const next=items[0]!;
    setForward(items.slice(1));setHistory(entries=>[...entries,currentRef.current]);
    window.history.pushState({info:next},'',infoHref(next));
    currentRef.current=next;setTarget(next);
    window.dispatchEvent(new Event('monad:location'));
  },[]);
  const follow=useCallback((key:'next'|'prev'|'up'|'top')=>{
    const next=key==='top'?{manual:currentRef.current.manual,node:'Top'}:documentRef.current?.node[key];
    if(next)navigate(next);
  },[navigate]);
  const step=useCallback((direction:-1|1)=>{
    const name=direction===1?documentRef.current?.order_next:documentRef.current?.order_prev;
    if(name)navigate({manual:currentRef.current.manual,node:name});
  },[navigate]);
  useEffect(()=>{
    const onPop=()=>{const next=parseInfoLocation(window.location.search);currentRef.current=next;setTarget(next);};
    window.addEventListener('popstate',onPop);
    return()=>window.removeEventListener('popstate',onPop);
  },[]);
  useEffect(()=>{
    if(catalog?.has_dir===false&&target.manual==='dir'){
      const first=catalog.manuals.find(item=>item.id!=='dir');
      if(first)navigate({manual:first.id,node:'Top'},{replace:true,record:false});
    }
  },[catalog,target.manual,navigate]);
  useEffect(()=>{try{localStorage.setItem(BOOKMARK_KEY,JSON.stringify(bookmarks));}catch{/* optional */}},[bookmarks]);
  const bookmarked=bookmarks.includes(keyFor(target));
  const toggleBookmark=useCallback(()=>{
    const key=keyFor(currentRef.current);
    setBookmarks(items=>items.includes(key)?items.filter(item=>item!==key):[...items,key].slice(-MAX_BOOKMARKS));
  },[]);
  return {target,data,catalog,busy,error,history,forward,navigate,back,ahead,follow,step,
    bookmarks,bookmarked,toggleBookmark};
}
