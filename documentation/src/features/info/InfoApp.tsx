import { useCallback,useEffect,useRef,useState } from 'react';
import { ReadingWorkspace,ReadingSheet } from '../../components/reading/ReadingWorkspace';
import { useReadingPreferences } from '../../components/reading/useReadingPreferences';
import { InfoLibrary,InfoOutline } from './InfoSidebar';
import { InfoSearchPanel,InfoPreferencesPanel } from './InfoPanels';
import { InfoArticle } from './InfoArticle';
import { useInfoReader } from './useInfoReader';
import type { InfoTarget } from './info-api';
import './info-react.css';

type Panel='library'|'contents'|'search'|'preferences'|null;
type Scope='manual'|'all'|'index';
function editable(target:EventTarget|null){return target instanceof Element&&Boolean(target.closest(
  'input,textarea,select,[contenteditable],[role="textbox"],.cm-editor,.monaco-editor'));}

/** The Info page is composed from reusable reading primitives. Its only
 * responsibilities are coordinating the reader model, active surface and
 * contextual Info key bindings. Pane splitting belongs to PaneWorkspace. */
export function InfoApp(){
  const reader=useInfoReader();
  const {preferences,update,reset}=useReadingPreferences();
  const [panel,setPanel]=useState<Panel>(null);
  const [scope,setScope]=useState<Scope>('manual');
  const scrollRef=useRef<HTMLElement|null>(null);
  const panelRef=useRef(panel);panelRef.current=panel;
  const open=useCallback((next:Panel)=>setPanel(previous=>previous===next?null:next),[]);
  const close=useCallback(()=>setPanel(null),[]);
  const navigate=useCallback((target:InfoTarget)=>{reader.navigate(target);close();},[reader.navigate,close]);
  const indexSearch=useCallback(()=>{setScope('index');setPanel('search');},[]);
  const search=useCallback(()=>{setScope('manual');setPanel('search');},[]);
  const {follow,step,back,ahead}=reader;
  const hasDir=reader.catalog?.has_dir??false;
  const hasNode=reader.data!==null;
  useEffect(()=>{
    const scroll=(direction:number)=>{const target=scrollRef.current;if(!target)return;
      target.scrollBy({top:direction,behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});};
    const moveListFocus=(element:Element,direction:number)=>{
      const group=element.closest('.info-library__list,.info-outline__nodes');
      if(!group)return false;
      const buttons=[...group.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')];
      const position=buttons.indexOf(element as HTMLButtonElement);
      if(position<0)return false;
      buttons[Math.max(0,Math.min(buttons.length-1,position+direction))]?.focus();return true;
    };
    const commands:Record<string,()=>void>={
      n:()=>hasNode&&(reader.data?.node.next?follow('next'):step(1)),
      p:()=>hasNode&&(reader.data?.node.prev?follow('prev'):step(-1)),
      u:()=>follow('up'),t:()=>follow('top'),
      l:back,r:ahead,d:()=>hasDir?navigate({manual:'dir',node:'Top'}):open('library'),
      g:()=>open('contents'),m:()=>open('contents'),i:indexSearch,s:search,'/':search,
      '?':()=>location.assign('shortcuts.html'),
      j:()=>scroll(115),k:()=>scroll(-115),
      ' ':()=>scroll((scrollRef.current?.clientHeight||480)*.72),
      ']':()=>step(1),'[':()=>step(-1),
    };
    const onKey=(event:KeyboardEvent)=>{
      if(event.defaultPrevented||event.isComposing||event.ctrlKey||event.altKey||event.metaKey)return;
      if(editable(event.target)||document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]'))return;
      if(panelRef.current)return;
      if((event.key==='j'||event.key==='k')&&event.target instanceof Element&&
        moveListFocus(event.target,event.key==='j'?1:-1)){event.preventDefault();return;}
      const command=commands[event.key];if(!command)return;
      event.preventDefault();command();
    };
    document.addEventListener('keydown',onKey);
    return()=>document.removeEventListener('keydown',onKey);
  },[back,ahead,follow,step,hasDir,hasNode,reader.data?.node.next,reader.data?.node.prev,
    navigate,open,search,indexSearch]);
  useEffect(()=>{
    const actions:Record<string,()=>void>={
      'Info-next':()=>follow('next'),'Info-prev':()=>follow('prev'),'Info-up':()=>follow('up'),
      'Info-top-node':()=>follow('top'),'Info-history-back':back,'Info-history-forward':ahead,
      'Info-directory':()=>open('library'),'Info-list-manuals':()=>open('library'),
      'Info-menu':()=>open('contents'),'Info-goto-node':()=>open('contents'),
      'Info-search':search,'Info-index':indexSearch,
    };
    const onCommand=(event:Event)=>{
      const name=(event as CustomEvent<{name?:string}>).detail?.name;
      if(name)actions[name]?.();
    };
    document.addEventListener('monad:info-command',onCommand);
    return()=>document.removeEventListener('monad:info-command',onCommand);
  },[follow,back,ahead,open,search,indexSearch]);

  return <div className="info-react-app" id="info-react-app">
    <a className="info-react-skip" href="#info-react-article">Skip to GNU Info text</a>
    <ReadingWorkspace className="info-reading-workspace"
      left={<InfoLibrary catalog={reader.catalog} target={reader.target} navigate={navigate}
        bookmarks={reader.bookmarks} onSearch={search}/>}
      right={<InfoOutline data={reader.data} target={reader.target} navigate={navigate} onSearch={search}/>}
    >
      <InfoArticle target={reader.target} data={reader.data} busy={reader.busy} error={reader.error}
        navigate={navigate} follow={follow} back={back} canBack={reader.history.length>0}
        bookmarked={reader.bookmarked} toggleBookmark={reader.toggleBookmark}
        openLibrary={()=>open('library')} openContents={()=>open('contents')}
        openSearch={search} openPreferences={()=>open('preferences')}
        preferences={preferences} scrollRef={scrollRef}/>
      {panel==='library'&&<ReadingSheet title="Your manual library" eyebrow="INSTALLED REFERENCES" onClose={close}>
        <InfoLibrary catalog={reader.catalog} target={reader.target} navigate={navigate}
          bookmarks={reader.bookmarks} onSearch={search} compact/></ReadingSheet>}
      {panel==='contents'&&<ReadingSheet title="Manual contents" eyebrow="NODE EXPLORER" onClose={close}>
        <InfoOutline data={reader.data} target={reader.target} navigate={navigate} onSearch={search} compact/></ReadingSheet>}
      {panel==='search'&&<InfoSearchPanel manual={reader.target.manual} navigate={navigate} onClose={close} initialScope={scope}/>}
      {panel==='preferences'&&<InfoPreferencesPanel value={preferences} update={update} reset={reset} onClose={close}/>}
    </ReadingWorkspace>
    <div className="reading-sr-only" role="status" aria-live="polite">
      {reader.busy?'Loading GNU Info':reader.error||`${reader.target.node} in ${reader.target.manual}`}
    </div>
  </div>;
}
