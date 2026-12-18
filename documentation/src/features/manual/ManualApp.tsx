import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import type {CSSProperties,MouseEvent as ReactMouseEvent} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import {ReadingWorkspace,ReadingSheet,ReadingField,ReadingIconButton} from '../../components/reading/ReadingWorkspace';
import {useReadingPreferences} from '../../components/reading/useReadingPreferences';
import {DEFAULT_PAGE,fetchCatalog,fetchPage,initialManualTarget,normalizeManualPath,rawHref,readerHref,searchPages,type ManualCatalog,type ManualPage,type ManualResult} from './manual-api';
import {parseManual,type ParsedManual} from './manual-document';
import './manual-react.css';
import './manual-agda.css';
import './manual-editorial.css';
import './manual-rich.css';
import './manual-crossrefs.css';
import './manual-parity.css';
import './manual-atlas.css';
import './manual-code-37.css';
import {ManualAtlas} from './ManualAtlas';
import {ManualThemePicker} from './ManualThemePicker';
import {manualPageIcon,manualGroupIcon,manualPageTone} from './manual-semantics';
import {ManualRelated} from './ManualRelated';
import {readManualShelf,writeManualShelf,toggleSaved,visitManual,updateManualProgress} from './manual-shelf';
import type {ManualShelf} from './manual-shelf';

type Panel='search'|'library'|'atlas'|'outline'|'shelf'|'settings'|'help'|null;
function isEditable(target:EventTarget|null):boolean{
 return target instanceof Element&&!!target.closest('input,textarea,select,[contenteditable],[role="textbox"]');
}
function reduceMotion():boolean{return window.matchMedia('(prefers-reduced-motion: reduce)').matches;}
function grouped(pages:ManualPage[]):[string,ManualPage[]][]{
 const groups=new Map<string,ManualPage[]>();
 pages.forEach(page=>{const key=page.group||'Other';const list=groups.get(key)||[];list.push(page);groups.set(key,list);});
 return Array.from(groups);
}
function HighlightSnippet({text,query}:{text:string;query:string}){
 const terms=query.trim().split(/\s+/u).filter(Boolean).sort((a,b)=>b.length-a.length).slice(0,8);
 if(!terms.length)return <>{text}</>;
 const re=new RegExp('('+terms.map(term=>term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|')+')','giu');
 return <>{text.split(re).map((part,index)=>terms.some(term=>term.toLocaleLowerCase()===part.toLocaleLowerCase())
  ?<mark key={index}>{part}</mark>:<span key={index}>{part}</span>)}</>;
}
function sourceHref(path:string):string{
 const source=path.startsWith('generated/')?`mark/build/html/${path.slice(10)}`:`documentation/manual/${path}`;
 return `source.html?path=${encodeURIComponent(source)}&line=1`;
}
function BookList({pages,current,onChoose,query='',setQuery,compact=false,onShelf,savedCount=0,bookmarks=[]}:{
 pages:ManualPage[];current:string;onChoose:(path:string)=>void;query?:string;setQuery?:(value:string)=>void;compact?:boolean;
 onShelf?:()=>void;savedCount?:number;bookmarks?:string[];
}){
 const filter=query.trim().toLocaleLowerCase();const groups=grouped(pages.filter(page=>page.path!=='index.html').filter(page=>
 (page.title+' '+page.group+' '+page.path).toLocaleLowerCase().includes(filter)));
 const [collapsed,setCollapsed]=useState<Set<string>>(()=>new Set());
 return <div className={`manual-library ${compact?'is-compact':''}`}>
  {!compact&&<div className="manual-library__masthead"><span className="manual-library__symbol"><NytrixIcon name="book"/></span>
   <span><strong>Monad</strong><small>LANGUAGE REFERENCE</small></span></div>}
  {!compact&&<button className={`manual-library__home ${current==='index.html'?'is-active':''}`} type="button" onClick={()=>onChoose('index.html')}>
   <NytrixIcon name="home"/><span>Documentation home</span><NytrixIcon name="chevron"/></button>}
  {!compact&&onShelf&&<button className="manual-library__saved" type="button" onClick={onShelf}>
   <NytrixIcon name="history"/><span>Reading desk<small>{savedCount?`${savedCount} saved chapter${savedCount===1?'':'s'}`:'Bookmarks and reading history'}</small></span><NytrixIcon name="chevron"/>
  </button>}
  {setQuery&&<ReadingField id={compact?'manual-book-search-panel':'manual-book-search'} value={query} onChange={setQuery}
   placeholder="Find a chapter…" label="Find manual chapter"/>}
  <nav aria-label="Manual chapters" className="manual-library__groups">
  {groups.map(([group,items])=><section key={group} className={`manual-library__group ${group==='Compiler-Generated'?'manual-library__group--generated':''}`}>
   <button className="manual-library__group-header" type="button" aria-expanded={!collapsed.has(group)}
    onClick={()=>setCollapsed(prev=>{const next=new Set(prev);if(next.has(group))next.delete(group);else next.add(group);return next;})}>
    <NytrixIcon name={manualGroupIcon(group)}/><span>{group}</span><small>{items.length}</small><NytrixIcon name="chevron"/></button>
   {!collapsed.has(group)&&<ul>{items.map((page,index)=><li key={page.path}>
    <button type="button" aria-current={page.path===current?'page':undefined}
     className={`manual-library__page ${page.path===current?'is-active':''}`}
     onClick={()=>onChoose(page.path)}><NytrixIcon name={manualPageIcon(page)} className={`manual-library__chapter-icon manual-library__chapter-icon--${manualPageTone(page)}`}/><span>{page.title}</span>{bookmarks.includes(page.path)&&<NytrixIcon name="check"/>}</button>
   </li>)}</ul>}
  </section>)}
  {!groups.length&&<p className="manual-no-results">No chapters match this filter.</p>}
  </nav>
  {!compact&&<div className="manual-library__colophon"><NytrixIcon name="checklist"/><span>Agda 2.9 reference map<br/><small>{pages.filter(p=>p.group!=='Compiler-Generated').length} reference · {pages.filter(p=>p.group==='Compiler-Generated').length} generated</small></span></div>}
 </div>;
}
function Outline({doc,active,onJump}:{doc:ParsedManual|null;active:string;onJump:(id:string)=>void}){
 return <div className="manual-outline"><div className="manual-outline__header"><span>ON THIS PAGE</span><strong>Contents</strong>
  <small>{doc?.headings.length||0} sections</small></div>
  <nav aria-label="Page contents">{doc?.headings.map((heading,i)=><button type="button" key={heading.id}
   className={`manual-outline__item manual-outline__level-${heading.level} ${active===heading.id?'is-current':''}`}
   onClick={()=>onJump(heading.id)} aria-current={active===heading.id?'location':undefined}>
    <NytrixIcon name={heading.level<=2?'hash':'link'} className="manual-outline__section-icon"/><span>{heading.text}</span></button>)}</nav>
  {!doc&&<p className="manual-outline__empty">Open a chapter to see its sections.</p>}
  <div className="manual-outline__tip"><NytrixIcon name="key"/><span><kbd>j</kbd>/<kbd>k</kbd> scroll · <kbd>n</kbd>/<kbd>p</kbd> sections<br/><kbd>[</kbd>/<kbd>]</kbd> pages · <kbd>/</kbd> search</span></div>
 </div>;
}
export function ManualApp(){
 const initial=useMemo(initialManualTarget,[]);
 const [path,setPath]=useState(initial.path);const [pendingAnchor,setPendingAnchor]=useState(initial.anchor);
 const [catalog,setCatalog]=useState<ManualCatalog|null>(null);
 const [doc,setDoc]=useState<ParsedManual|null>(null);const [busy,setBusy]=useState(true);
 const [error,setError]=useState('');const [panel,setPanel]=useState<Panel>(null);
 const [filter,setFilter]=useState('');const [query,setQuery]=useState('');const [scope,setScope]=useState<'all'|'page'>('all');
 const [hits,setHits]=useState<ManualResult[]>([]);const [searching,setSearching]=useState(false);
 const [searchError,setSearchError]=useState('');const [active,setActive]=useState('');const [progress,setProgress]=useState(0);
 const [lightbox,setLightbox]=useState<string|null>(null);const [toast,setToast]=useState('');
 const [focused,setFocused]=useState(false);
 const [shelf,setShelf]=useState<ManualShelf>(readManualShelf);
 const loadedPathRef=useRef('');
 const progressSavedRef=useRef<{path:string;value:number}>({path:'',value:0});
 const restoreRef=useRef<{path:string;percent:number}|null>(null);
 const shelfRef=useRef(shelf);shelfRef.current=shelf;
 const {preferences,update,reset}=useReadingPreferences();
 const scrollRef=useRef<HTMLElement>(null);const articleRef=useRef<HTMLElement>(null);
 const searchInputRef=useRef<HTMLInputElement>(null);const panelRef=useRef(panel);panelRef.current=panel;
 const pathRef=useRef(path);pathRef.current=path;const docRef=useRef(doc);docRef.current=doc;
 const catalogRef=useRef(catalog);catalogRef.current=catalog;
 useEffect(()=>{writeManualShelf(shelf);},[shelf]);
 useEffect(()=>{setShelf(prev=>visitManual(prev,path));},[path]);
 const isSaved=shelf.saved.includes(path);
 const toggleCurrent=useCallback(()=>setShelf(prev=>toggleSaved(prev,pathRef.current)),[]);
 useEffect(()=>{const controller=new AbortController();fetchCatalog(controller.signal).then(setCatalog).catch(err=>{if(!controller.signal.aborted)setError(String(err));});return()=>controller.abort();},[]);
 useEffect(()=>{const controller=new AbortController();setBusy(true);setError('');setDoc(null);
  loadedPathRef.current='';
  fetchPage(path,controller.signal).then(html=>{
   if(controller.signal.aborted)return;
   const result=parseManual(html,path);loadedPathRef.current=path;setDoc(result);document.title=`${result.title} · Monad`;
   requestAnimationFrame(()=>{requestAnimationFrame(()=>{
    if(pendingAnchor)jump(pendingAnchor,false);
    else if(restoreRef.current?.path===path){const percent=restoreRef.current.percent;const target=scrollRef.current;
     if(target){const max=Math.max(0,target.scrollHeight-target.clientHeight);target.scrollTo({top:max*percent/100,behavior:'instant'});}
    }else scrollRef.current?.scrollTo({top:0,behavior:'instant'});
    restoreRef.current=null;
   });});
  }).catch(err=>{if(!controller.signal.aborted)setError(String(err));}).finally(()=>{if(!controller.signal.aborted)setBusy(false);});
  return()=>controller.abort();
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[path]);
 useEffect(()=>{if(!doc)return;const id=pendingAnchor;
  if(id){requestAnimationFrame(()=>jump(id,false));setPendingAnchor('');}
  else{setActive(doc.headings[0]?.id||'');setProgress(0);}
 // eslint-disable-next-line react-hooks/exhaustive-deps
 },[doc]);
 useEffect(()=>{
  if(!doc)return;
  const localKatex=(window as Window & {katex?:{render:(tex:string,element:HTMLElement,options:object)=>void}}).katex;
  if(!localKatex)return;
  articleRef.current?.querySelectorAll<HTMLElement>('.math').forEach(element=>{
   if(element.querySelector('math,.katex,mjx-container'))return;
   let tex=(element.textContent||'').trim();
   if(tex.startsWith('\\(')&&tex.endsWith('\\)'))tex=tex.slice(2,-2);
   if(tex.startsWith('\\[')&&tex.endsWith('\\]'))tex=tex.slice(2,-2);
   if(!tex)return;
   try{localKatex.render(tex,element,{throwOnError:false,trust:false,displayMode:element.classList.contains('display')});}
   catch{/* An unsupported macro must never prevent reading the page. */}
  });
 },[doc]);
 const navigate=useCallback((next:string,anchor='',replace=false,restore=false)=>{
  const clean=normalizeManualPath(next);if(!clean)return;
  if(clean===pathRef.current){
   history.replaceState(null,'',readerHref(clean,anchor));
   if(anchor)jump(anchor,false);
   else if(restore){
    const percent=shelfRef.current.recent.find(v=>v.path===clean)?.progress||0;
    const target=scrollRef.current;
    if(target)target.scrollTo({top:Math.max(0,target.scrollHeight-target.clientHeight)*percent/100});
   }else scrollRef.current?.scrollTo({top:0,behavior:reduceMotion()?'instant':'smooth'});
   setPanel(null);return;
  }
  const href=readerHref(clean,anchor);
  if(replace)history.replaceState(null,'',href);else history.pushState(null,'',href);
  restoreRef.current=restore?{path:clean,percent:shelfRef.current.recent.find(v=>v.path===clean)?.progress||0}:null;
  setPendingAnchor(anchor);setPath(clean);setPanel(null);setLightbox(null);
 },[]);
 useEffect(()=>{const onPop=()=>{const target=initialManualTarget();setPendingAnchor(target.anchor);if(target.path===pathRef.current){jump(target.anchor,false);}else setPath(target.path);};
  window.addEventListener('popstate',onPop);return()=>window.removeEventListener('popstate',onPop);},[]);
 const pages=catalog?.pages||[];const currentIndex=pages.findIndex(page=>page.path===path);
 const before=currentIndex>0?pages[currentIndex-1]:undefined;
 const after=currentIndex>=0?pages[currentIndex+1]:undefined;
 const copy=useCallback(async(value:string)=>{try{await navigator.clipboard.writeText(value);setToast('Copied to clipboard');}
  catch{setToast('Clipboard permission denied');}window.setTimeout(()=>setToast(''),2200);},[]);
 const jump=useCallback((id:string,historyChange=true)=>{
  if(!id){scrollRef.current?.scrollTo({top:0,behavior:'smooth'});return;}
  const element=Array.from(articleRef.current?.querySelectorAll<HTMLElement>('[id]')||[]).find(item=>item.id===id);
  if(!element)return;
  element.scrollIntoView({block:'start',behavior:reduceMotion()?'instant':'smooth'});
  setActive(id);
  if(historyChange)history.replaceState(null,'',readerHref(pathRef.current,id));
 },[]);
 const updateScroll=useCallback(()=>{const target=scrollRef.current;if(!target)return;
  const max=target.scrollHeight-target.clientHeight;
  const nextProgress=max>0?Math.min(100,Math.round(100*target.scrollTop/max)):100;
  setProgress(nextProgress);
  const prior=progressSavedRef.current;
  if(loadedPathRef.current===pathRef.current&&(prior.path!==pathRef.current||Math.abs(prior.value-nextProgress)>=5||nextProgress===100&&prior.value!==100)){
   progressSavedRef.current={path:pathRef.current,value:nextProgress};
   setShelf(prev=>updateManualProgress(prev,pathRef.current,nextProgress));
  }
  const headings=docRef.current?.headings||[];let selected=headings[0]?.id||'';
  for(const item of headings){const el=Array.from(articleRef.current?.querySelectorAll<HTMLElement>('[id]')||[]).find(node=>node.id===item.id);
   if(el&&el.getBoundingClientRect().top<170)selected=item.id;}
  setActive(selected);},[]);
 const moveSection=useCallback((direction:number)=>{
  const headings=docRef.current?.headings||[];if(!headings.length)return;
  const index=headings.findIndex(h=>h.id===active);
  const next=Math.min(headings.length-1,Math.max(0,(index<0?0:index)+direction));
  jump(headings[next]?.id||'');},[active,jump]);
 const openSearch=useCallback(()=>{setPanel('search');setQuery('');setScope('all');},[]);
 useEffect(()=>{if(path==='search.html')openSearch();},[path,openSearch]);
 useEffect(()=>{if(panel!=='search'||!query.trim()){setHits([]);setSearching(false);setSearchError('');return;}
  const controller=new AbortController();setSearching(true);setSearchError('');
  const task=window.setTimeout(()=>searchPages(query,scope==='page'?path:'',controller.signal)
   .then(result=>{if(!controller.signal.aborted)setHits(result.results);})
   .catch(err=>{if(!controller.signal.aborted)setSearchError(String(err));})
   .finally(()=>{if(!controller.signal.aborted)setSearching(false);}),210);
  return()=>{controller.abort();clearTimeout(task);};},[query,panel,scope,path]);
 useEffect(()=>{
  if(!lightbox)return;
  const closeImage=(event:KeyboardEvent)=>{if(event.key==='Escape'){event.preventDefault();setLightbox(null);}};
  document.addEventListener('keydown',closeImage,true);
  return()=>document.removeEventListener('keydown',closeImage,true);
 },[lightbox]);
 useEffect(()=>{const onKey=(event:KeyboardEvent)=>{
  if(event.defaultPrevented||event.isComposing||event.ctrlKey||event.metaKey||event.altKey||isEditable(event.target)||panelRef.current||lightbox)return;
  if(document.querySelector('dialog[open],[role="dialog"][aria-modal="true"]'))return;
  let handled=true;const scroll=scrollRef.current;
  switch(event.key){
   case '/':openSearch();break;
   case 'j':scroll?.scrollBy({top:112,behavior:reduceMotion()?'instant':'smooth'});break;
   case 'k':scroll?.scrollBy({top:-112,behavior:reduceMotion()?'instant':'smooth'});break;
   case 'n':moveSection(1);break;case 'p':moveSection(-1);break;
   case '[':{const i=catalogRef.current?.pages.findIndex(x=>x.path===pathRef.current)||0;
    const prev=catalogRef.current?.pages[i-1];if(prev)navigate(prev.path);break;}
   case ']':{const i=catalogRef.current?.pages.findIndex(x=>x.path===pathRef.current)||0;
    const next=catalogRef.current?.pages[i+1];if(next)navigate(next.path);break;}
   case 'f':setFocused(value=>!value);break;
   case 'b':toggleCurrent();break;
   case 'r':setPanel('shelf');break;
   case 't':setPanel('outline');break;
   case 'a':setPanel('atlas');break;
   case 'g':case 'Home':scroll?.scrollTo({top:0,behavior:'smooth'});break;
   case 'End':scroll?.scrollTo({top:scroll.scrollHeight,behavior:'smooth'});break;
   case '?':setPanel('help');break;
   default:handled=false;
  }if(handled)event.preventDefault();};
  document.addEventListener('keydown',onKey,true);return()=>document.removeEventListener('keydown',onKey,true);
 },[openSearch,moveSection,navigate,lightbox,toggleCurrent]);
 const onContentClick=useCallback((event:ReactMouseEvent)=>{
  const target=event.target as HTMLElement;
  const permalinker=target.closest<HTMLAnchorElement>('.manual-heading-link');
  if(permalinker){event.preventDefault();const id=decodeURIComponent(permalinker.hash.slice(1));jump(id);
   void copy(new URL(readerHref(pathRef.current,id),location.href).href);return;}
  const foldButton=target.closest<HTMLButtonElement>('.manual-code-fold');
  if(foldButton){event.preventDefault();const pre=foldButton.closest('pre');if(pre){const collapsed=pre.classList.toggle('is-collapsed');foldButton.setAttribute('aria-expanded',String(!collapsed));foldButton.title=collapsed?'Expand this code example':'Collapse this code example';}return;}
  const wrapButton=target.closest<HTMLButtonElement>('.manual-code-wrap');
  if(wrapButton){event.preventDefault();const pre=wrapButton.closest('pre');if(pre){
   const wrapped=pre.classList.toggle('is-wrapped');wrapButton.setAttribute('aria-pressed',String(wrapped));
   wrapButton.title=wrapped?'Disable soft wrapping':'Wrap long code lines';}return;}
  const copyButton=target.closest<HTMLButtonElement>('.manual-copy');
  if(copyButton){event.preventDefault();const pre=copyButton.closest('pre');
   const original=pre?.querySelector('code');const copyRoot=original||pre?.cloneNode(true) as HTMLElement|undefined;
   if(!original&&copyRoot){copyRoot.querySelectorAll('.manual-code-label,.manual-copy,.manual-code-fold,.manual-code-wrap,.manual-code-gutter').forEach(el=>el.remove());}
   const code=copyRoot?.textContent||'';
   void copy(code);return;}
  const image=target.closest('img');if(image&&!image.closest('a')){setLightbox(image.src);return;}
  const link=target.closest<HTMLAnchorElement>('a[href]');if(!link||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  const url=new URL(link.href,location.href);
  if(url.pathname===location.pathname&&url.searchParams.has('manual')){
   const dest=normalizeManualPath(url.searchParams.get('manual'));if(!dest)return;
   event.preventDefault();navigate(dest,url.hash?decodeURIComponent(url.hash.slice(1)):'');
  }else if(url.pathname===location.pathname&&url.search===location.search&&url.hash){event.preventDefault();jump(decodeURIComponent(url.hash.slice(1)));}
 },[navigate,copy,jump]);
 const currentTitle=doc?.title||pages.find(page=>page.path===path)?.title||'Monad manual';
 const onResult=(result:ManualResult)=>{navigate(result.path,result.anchor);setPanel(null);};
 return <div className="manual-react-app manual-agda-app" id="monad-manual-app">
  <ReadingWorkspace className={`manual-reading-workspace ${focused?'manual-reading-workspace--focus':''}`}
   left={<BookList pages={pages} current={path} query={filter} setQuery={setFilter} onChoose={value=>navigate(value)}
    onShelf={()=>setPanel('shelf')} savedCount={shelf.saved.length} bookmarks={shelf.saved}/>}
   right={<div className="manual-aside"><Outline doc={doc} active={active} onJump={jump}/><ManualRelated pages={pages} doc={doc} current={path} onNavigate={navigate}/></div>}>
   <main className={`manual-paper ${preferences.measure==='wide'?'manual-paper--wide':''} ${preferences.font==='sans'?'manual-paper--sans':''}`}
    style={{'--manual-font-size':`${preferences.size}px`} as CSSProperties} ref={scrollRef} onScroll={updateScroll} id="manual-reader-main" tabIndex={-1}>
    <div className="manual-paper__progress" role="progressbar" aria-label="Reading progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress}>
     <span style={{width:`${progress}%`}}/></div>
    <div className="manual-paper__inner">
     <div className="manual-paper__utility"><div className="manual-paper__location"><NytrixIcon name="book"/>
       <button type="button" onClick={()=>navigate(DEFAULT_PAGE)}>Manual</button><NytrixIcon name="chevron"/>
       <span>{pages.find(page=>page.path===path)?.group||'Reference'}</span></div>
      <div className="manual-paper__actions">
       <ReadingIconButton icon="library" label="Browse chapters" onClick={()=>setPanel('library')}/>
       <ReadingIconButton icon="layers" label="Reference Atlas — all local chapters" onClick={()=>setPanel('atlas')} shortcut="a"/>
       <ReadingIconButton icon="search" label="Search the manual" onClick={openSearch} shortcut="/"/>
       <ReadingIconButton icon="list" label="Page outline" onClick={()=>setPanel('outline')} shortcut="t"/>
       <ReadingIconButton icon={isSaved?'check':'checklist'} label={isSaved?'Remove saved chapter':'Save chapter'}
        pressed={isSaved} onClick={toggleCurrent} shortcut="b"/>
       <ReadingIconButton icon="history" label="Reading desk and bookmarks" onClick={()=>setPanel('shelf')} shortcut="r"/>
       <ReadingIconButton icon="window" label={focused?'Restore side navigation':'Focus reading: hide sidebars'} onClick={()=>setFocused(value=>!value)}/>
       <ReadingIconButton icon="gear" label="Reading settings" onClick={()=>setPanel('settings')}/>
       <ReadingIconButton icon="copy" label="Copy link to chapter" onClick={()=>void copy(location.href)}/>
       <a className="manual-paper__upstream" href="https://agda.readthedocs.io/en/v2.9.0-rc3/"
        target="_blank" rel="noopener noreferrer" title="Open the original Agda 2.9.0-rc3 documentation"><NytrixIcon name="external"/><span>Agda</span></a>
       <a className="manual-paper__source" href={sourceHref(path)} title="Open the source page in Source Desk"><NytrixIcon name="code"/><span>Source</span></a>
      </div></div>
     <header className="manual-paper__heading"><p className="manual-paper__eyebrow"><span className="manual-paper__dot"/> MONAD / {path.startsWith('generated/')?'GENERATED MARK':'LANGUAGE REFERENCE'}
       {currentIndex>=0&&<span className="manual-paper__chapter-count">{String(currentIndex+1).padStart(2,'0')} <small>/ {String(pages.length).padStart(2,'0')}</small></span>}</p>
      <h1>{currentTitle}</h1><p className="manual-paper__subtitle">{pages.find(page=>page.path===path)?.group||'Documentation'} <span>·</span>
        {path.startsWith('generated/')?'Compiler-generated Mark reference':pages.find(page=>page.path===path)?.origin==='agda-draft'?'Agda-derived source draft · verify for Monad':pages.find(page=>page.path===path)?.origin==='monad-native'?'Monad-specific documentation':'Agda-aligned chapter · original prose not imported'}
        {shelf.recent.find(v=>v.path===path)?.progress!>0&&<><span>·</span>{shelf.recent.find(v=>v.path===path)?.progress}% read</>}
       </p>
     </header>
     {busy?<div className="manual-paper__message" role="status"><NytrixIcon name="book"/><h2>Opening chapter</h2><p>Reading the local manual…</p></div>:
     error?<div className="manual-paper__message" role="alert"><NytrixIcon name="alert"/><h2>Documentation unavailable</h2><p>{error}</p>
      <button type="button" onClick={()=>navigate(DEFAULT_PAGE)}>Return to manual home</button></div>:
     <article ref={articleRef} className="manual-paper__document" aria-label={currentTitle} onClick={onContentClick}
      dangerouslySetInnerHTML={{__html:doc?.html||''}}/>}
     {!busy&&!error&&<footer className="manual-paper__footer">
      <p className="manual-paper__footer-title">Continue reading</p>
      <div className="manual-paper__continuations">
       {before?<button type="button" onClick={()=>navigate(before.path)}><span>PREVIOUS CHAPTER</span><strong>{before.title}</strong><NytrixIcon name="chevron"/></button>:<div/>}
       {after?<button type="button" onClick={()=>navigate(after.path)}><span>NEXT CHAPTER</span><strong>{after.title}</strong><NytrixIcon name="chevron"/></button>:<div/>}
      </div><div className="manual-paper__colophon"><span>M</span><span>Monad documentation · local reference</span></div>
     </footer>}
    </div>
   </main>
   {panel==='library'&&<ReadingSheet title="Manual library" eyebrow="MONAD REFERENCE" onClose={()=>setPanel(null)}>
    <BookList compact pages={pages} current={path} query={filter} setQuery={setFilter} bookmarks={shelf.saved}
     onChoose={value=>navigate(value)}/></ReadingSheet>}
   {panel==='atlas'&&<ReadingSheet className="manual-atlas-sheet" title="Reference Atlas" eyebrow="COMPLETE LOCAL CHAPTER MAP" onClose={()=>setPanel(null)}>
    <ManualAtlas pages={pages} current={path} saved={shelf.saved} onChoose={value=>navigate(value)}/></ReadingSheet>}
   {panel==='outline'&&<ReadingSheet title="In this chapter" eyebrow="SECTION NAVIGATION" onClose={()=>setPanel(null)}>
    <Outline doc={doc} active={active} onJump={id=>{jump(id);setPanel(null);}}/></ReadingSheet>}
   {panel==='shelf'&&<ReadingSheet title="Reading desk" eyebrow="LOCAL · PRIVATE · ON THIS DEVICE" onClose={()=>setPanel(null)}>
    <div className="manual-shelf">
     <div className="manual-shelf__heading"><NytrixIcon name="checklist"/><h3>Saved chapters</h3><small>{shelf.saved.length}</small></div>
     {shelf.saved.length?<div className="manual-shelf__entries">{shelf.saved.map(savedPath=>{const entry=pages.find(p=>p.path===savedPath);
      return entry?<div className="manual-shelf__entry" key={savedPath}>
       <button type="button" onClick={()=>navigate(savedPath)}><strong>{entry.title}</strong><small>{entry.group}</small></button>
       <button type="button" className="manual-shelf__remove" title={`Remove ${entry.title} from saved chapters`}
        aria-label={`Remove ${entry.title} from saved chapters`} onClick={()=>setShelf(prev=>toggleSaved(prev,savedPath))}><NytrixIcon name="check"/></button>
      </div>:null;})}</div>:<p className="manual-shelf__empty">Save a chapter with <kbd>b</kbd> or the checkmark control to keep it here.</p>}
     <div className="manual-shelf__heading"><NytrixIcon name="history"/><h3>Recently read</h3>
      <button type="button" onClick={()=>setShelf(prev=>({...prev,recent:[]}))}>Clear history</button></div>
     {shelf.recent.length?<div className="manual-shelf__entries">{shelf.recent.map(visit=>{const entry=pages.find(p=>p.path===visit.path);
      return entry?<button className="manual-shelf__recent" type="button" key={visit.path} onClick={()=>navigate(visit.path,'',false,true)}>
       <span><strong>{entry.title}</strong><small>{entry.group}</small></span><span className="manual-shelf__percent">{visit.progress}%</span>
       <span className="manual-shelf__bar"><span style={{width:`${visit.progress}%`}}/></span></button>:null;})}</div>:<p className="manual-shelf__empty">Your reading history appears here as you open chapters.</p>}
    </div></ReadingSheet>}
   {panel==='search'&&<ReadingSheet title="Find in the manual" eyebrow="LOCAL FULL-TEXT SEARCH" onClose={()=>setPanel(null)}>
    <div className="manual-search"><div className="manual-search__query"><ReadingField id="manual-search-input" value={query} onChange={setQuery}
     label="Search full text" placeholder="Definitions, concepts, examples…" inputRef={searchInputRef}/></div>
     <div className="manual-search__suggestions" aria-label="Example searches">
      {['Cubical','Universe','Type checking','Rewriting'].map(term=><button type="button" key={term} onClick={()=>{setQuery(term);setScope('all');}}><NytrixIcon name="search"/>{term}</button>)}
     </div><div className="manual-search__scope"><label><input type="radio" checked={scope==='all'} onChange={()=>setScope('all')}/> Entire manual</label>
      <label><input type="radio" checked={scope==='page'} onChange={()=>setScope('page')}/> This page</label></div>
     <div className="manual-search__results" aria-live="polite">{searchError?<p role="alert">{searchError}</p>:
      searching?<p>Searching local chapters…</p>:!query.trim()?<p>Search within real, local documentation pages. Results open the exact section.</p>:
      !hits.length?<p>No passages matched “{query}”.</p>:hits.map((hit,index)=><button key={`${hit.path}:${hit.anchor}:${index}`}
       type="button" onClick={()=>onResult(hit)}><small><NytrixIcon name="file"/>{hit.title} / {hit.section}</small><strong>{hit.section||hit.title}</strong>
       <span><HighlightSnippet text={hit.snippet} query={query}/></span><NytrixIcon name="chevron"/></button>)}</div></div></ReadingSheet>}
   {panel==='settings'&&<ReadingSheet title="Reading preferences" eyebrow="MAKE SPACE FOR THE TEXT" onClose={()=>setPanel(null)}>
    <div className="manual-preferences"><ManualThemePicker/><fieldset><legend>Typography</legend>
      <button type="button" aria-pressed={preferences.font==='serif'} onClick={()=>update({font:'serif'})}>Serif</button>
      <button type="button" aria-pressed={preferences.font==='sans'} onClick={()=>update({font:'sans'})}>Sans serif</button></fieldset>
     <fieldset><legend>Text size</legend><button type="button" onClick={()=>update({size:preferences.size-1})} aria-label="Decrease text size">A−</button>
      <output>{preferences.size}px</output><button type="button" onClick={()=>update({size:preferences.size+1})} aria-label="Increase text size">A+</button></fieldset>
     <fieldset><legend>Reading measure</legend><button type="button" aria-pressed={preferences.measure==='comfortable'}
      onClick={()=>update({measure:'comfortable'})}>Comfortable</button><button type="button" aria-pressed={preferences.measure==='wide'}
      onClick={()=>update({measure:'wide'})}>Wide</button></fieldset>
     <button className="manual-preferences__reset" type="button" onClick={reset}>Restore defaults</button></div></ReadingSheet>}
   {panel==='help'&&<ReadingSheet title="Reader shortcuts" eyebrow="KEYBOARD REFERENCE" onClose={()=>setPanel(null)}>
    <dl className="manual-keymap">{[['j / k','Scroll down / up'],['n / p','Next / previous section'],['[ / ]','Previous / next page'],
     ['/','Search the local manual'],['b','Save or unsave chapter'],['r','Open reading desk'],['t','Open chapter outline'],['a','Open reference atlas'],['f','Toggle focus reading'],['g','Top of page'],['Home / End','Start / end of page'],['?','This keymap']].map(([key,value])=><div key={key}>
      <dt><kbd>{key}</kbd></dt><dd>{value}</dd></div>)}</dl></ReadingSheet>}
  </ReadingWorkspace>
  {lightbox&&<div className="manual-image-overlay" role="dialog" aria-modal="true" aria-label="Expanded manual image"
   onClick={()=>setLightbox(null)} onKeyDown={event=>{if(event.key==='Escape')setLightbox(null);}}>
   <button type="button" aria-label="Close image" onClick={()=>setLightbox(null)}>×</button><img src={lightbox} alt="Expanded documentation illustration"/></div>}
  {toast&&<div className="manual-toast" role="status">{toast}</div>}
  <div className="reading-sr-only" role="status" aria-live="polite">{busy?'Loading manual':error||`${currentTitle} ready`}</div>
 </div>;
}
