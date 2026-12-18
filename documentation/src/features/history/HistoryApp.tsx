import {useCallback,useEffect,useMemo,useRef,useState,type CSSProperties} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import {ReadingIconButton,ReadingSheet} from '../../components/reading/ReadingWorkspace';
import {currentSourceHref,historyHref,type Commit} from './history-api';
import {nextSection,visibleSections,type DiffSection} from './diff-model';
import {DEFAULT_DIFF_SETTINGS,findPatchMatches,lineId,safeDiffSettings,type DiffSettings} from './diff-presentation';
import {HistoryPaneResize} from './HistoryReviewControls';
import {HistoryLog} from './HistoryLog';
import {HistoryPatch} from './HistoryPatch';
import {useHistory} from './useHistory';
import './history-react.css';

type Area='log'|'patch';
const KEYMAP:[string,string][]=[
  ['n / p','Next / previous visible Git section, or commit in log'],
  ['j / k','Scroll the active buffer down / up'],
  ['Alt+n / Alt+p','Next / previous sibling file or hunk'],
  ['[ / ]','Previous / next commit'],
  ['Tab','Expand or collapse the focused section'],
  ['1 / 2 / 3','Fold all / show file headings / expand every hunk'],
  ['^','Jump to parent file section'],
  ['u / s','Unified / side-by-side diff presentation'],
  ['i / w / v / z','Changed words / wrap / whitespace / dense lines'],
  ['F','Find inside the patch (Enter cycles; Shift+Enter reverses)'],
  ['Shift+Tab','Fold all file and hunk sections (when patch buffer is focused)'],
  ['d / l','Focus the diff / log buffer'],
  ['f','Toggle folding of all sections'],
  ['Home / End','First / last logical patch section'],
  ['/','Search commit subjects and source paths'],
  ['Enter','Inspect selection or expand section'],
  ['o','Open source in the current tree (not the historical revision)'],
  ['g','Refresh local Git history and current patch'],
  ['y / c','Copy commit hash / copy permalink'],
  ['q','Close the selected patch'],
  ['?','Display this keymap'],
  ['C-x 2 / C-x 3','Split window horizontally / vertically'],
  ['C-x o / C-x 1','Select other window / keep only selected window'],
];
function isEditable(target:EventTarget|null):boolean {
  return target instanceof Element&&Boolean(target.closest(
    'input,textarea,select,[contenteditable],[role="textbox"],.cm-editor,.monaco-editor'));
}
function reduceMotion():boolean{return matchMedia('(prefers-reduced-motion: reduce)').matches;}
function scrollSection(section:string):void {
  const element=[...document.querySelectorAll<HTMLElement>('[data-history-section]')]
    .find(node=>node.dataset.historySection===section);
  element?.scrollIntoView({block:'nearest',behavior:reduceMotion()?'instant':'smooth'});
}
function split(axis:'split-horizontal'|'split-vertical'){
  document.dispatchEvent(new CustomEvent('monad:workspace-command',{detail:{operation:axis}}));
}

/** The React Git workbench owns no global toolbar and no window manager.
 * Reusable GitSection components expose logical navigation. PaneWorkspace
 * remains the sole owner of C-x 2/3/o/1, including embedded history panes. */
export function HistoryApp(){
  const history=useHistory();
  const {entries,selected,patch,select,refresh}=history;
  const [activeArea,setActiveArea]=useState<Area>('log');
  const [activeSection,setActiveSection]=useState<string|null>(null);
  const [closedSections,setClosedSections]=useState<ReadonlySet<string>>(new Set());
  const [showKeys,setShowKeys]=useState(false);
  const [logOpen,setLogOpen]=useState(false);
  const [toast,setToast]=useState('');
  const [settings,setSettings]=useState<DiffSettings>(()=>{
    try{return safeDiffSettings(JSON.parse(localStorage.getItem('monad-history-view-v1')||'null'));}
    catch{return {...DEFAULT_DIFF_SETTINGS};}
  });
  const [sidebarWidth,setSidebarWidth]=useState(()=>{
    try{const stored=Number(localStorage.getItem('monad-history-log-width'));return Number.isFinite(stored)&&stored>=250&&stored<=650?stored:336;}
    catch{return 336;}
  });
  const layoutRef=useRef<HTMLDivElement|null>(null);
  const [finding,setFinding]=useState(false);
  const [findQuery,setFindQuery]=useState('');
  const [findIndex,setFindIndex]=useState(0);
  const findRef=useRef<HTMLInputElement|null>(null);
  const findMatches=useMemo(()=>findPatchMatches(patch,findQuery),[patch,findQuery]);
  useEffect(()=>{setFindIndex(0);},[findQuery,selected]);
  useEffect(()=>{try{localStorage.setItem('monad-history-view-v1',JSON.stringify(settings));}catch{}},[settings]);
  useEffect(()=>{try{localStorage.setItem('monad-history-log-width',String(sidebarWidth));}catch{}},[sidebarWidth]);

  const logRef=useRef<HTMLElement|null>(null);
  const patchRef=useRef<HTMLElement|null>(null);
  const searchRef=useRef<HTMLInputElement|null>(null);
  const selectedRef=useRef(selected);selectedRef.current=selected;
  const areaRef=useRef(activeArea);areaRef.current=activeArea;
  const sectionRef=useRef(activeSection);sectionRef.current=activeSection;
  const closedRef=useRef(closedSections);closedRef.current=closedSections;
  const entriesRef=useRef(entries);entriesRef.current=entries;
  const patchRefData=useRef(patch);patchRefData.current=patch;
  const keysRef=useRef(showKeys);keysRef.current=showKeys;
  const sections=useMemo(()=>patch?visibleSections(patch,closedSections):[],[patch,closedSections]);
  const sectionsRef=useRef(sections);sectionsRef.current=sections;
  const commit=entries.find(item=>item.hash===selected)||null;
  useEffect(()=>{setActiveSection(null);setClosedSections(new Set());},[selected]);

  const choose=useCallback((hash:string,focus:Area='log')=>{
    select(hash);setActiveArea(focus);setLogOpen(false);
    if(focus==='patch')requestAnimationFrame(()=>patchRef.current?.focus({preventScroll:true}));
  },[select]);
  const navigateCommit=useCallback((direction:number,focus:Area)=>{
    const current=entriesRef.current;
    if(!current.length)return;
    const index=current.findIndex(item=>item.hash===selectedRef.current);
    const next=index<0?(direction>0?0:current.length-1):Math.max(0,Math.min(current.length-1,index+direction));
    const target=current[next];if(target)choose(target.hash,focus);
    if(direction>0&&next===current.length-1&&history.hasMore&&!history.busy)void history.loadMore();
    requestAnimationFrame(()=>document.getElementById(`git-commit-${target?.hash}`)?.scrollIntoView({block:'nearest'}));
  },[choose,history.hasMore,history.busy,history.loadMore]);
  const navigateSection=useCallback((direction:number,siblingsOnly=false)=>{
    const next=nextSection(sectionsRef.current,sectionRef.current,direction,siblingsOnly);
    if(next){setActiveSection(next.id);scrollSection(next.id);}
  },[]);
  const toggle=useCallback((id:string)=>{
    setClosedSections(previous=>{const result=new Set(previous);if(result.has(id))result.delete(id);else result.add(id);return result;});
  },[]);
  const foldAll=useCallback(()=>{
    const doc=patchRefData.current;if(!doc)return;
    setClosedSections(new Set(doc.files.flatMap(file=>[file.id,...file.hunks.map(hunk=>hunk.id)])));
  },[]);
  const expandAll=useCallback(()=>setClosedSections(new Set()),[]);
  const toggleAll=useCallback(()=>{
    const doc=patchRefData.current;if(!doc)return;
    if(closedRef.current.size)expandAll();else foldAll();
  },[expandAll,foldAll]);
  const jumpTo=useCallback((id:string)=>{
    const fileId=id.split(':')[0]!;
    setClosedSections(previous=>{const next=new Set(previous);next.delete(fileId);next.delete(id);return next;});
    setActiveArea('patch');setActiveSection(id);
    const doc=patchRefData.current,entry=doc?.files.find(file=>file.id===fileId);
    if(selectedRef.current&&entry){
      const hunk=id.includes(':h')?entry.hunks.findIndex(hunk=>hunk.id===id):-1;
      select(selectedRef.current,{replace:true,file:entry.path,hunk:hunk<0?undefined:hunk});
    }
    requestAnimationFrame(()=>requestAnimationFrame(()=>scrollSection(id)));
  },[select]);
  const openFind=useCallback(()=>{
    setFinding(true);setActiveArea('patch');
    requestAnimationFrame(()=>findRef.current?.focus());
  },[]);
  const closeFind=useCallback(()=>{
    setFinding(false);requestAnimationFrame(()=>patchRef.current?.focus({preventScroll:true}));
  },[]);
  const nextFind=useCallback((direction:number)=>{
    const matches=findMatches;if(!matches.length)return;
    const next=(findIndex+direction+matches.length)%matches.length;
    setFindIndex(next);
    const match=matches[next]!;
    const doc=patchRefData.current;
    const file=doc?.files[match.fileIndex],hunk=file?.hunks[match.hunkIndex];
    if(!file||!hunk)return;
    setClosedSections(previous=>{const result=new Set(previous);result.delete(file.id);result.delete(hunk.id);return result;});
    setActiveSection(hunk.id);setActiveArea('patch');
    requestAnimationFrame(()=>requestAnimationFrame(()=>{
      const row=document.getElementById(lineId(file.id,hunk.id,match.rowIndex));
      (row||document.querySelector(`[data-history-section="${hunk.id}"]`))?.scrollIntoView({block:'center',behavior:reduceMotion()?'instant':'smooth'});
    }));
  },[findMatches,findIndex]);
  const updateSettings=useCallback((next:DiffSettings)=>setSettings(safeDiffSettings(next)),[]);
  const copy=useCallback(async(value:string,label:string)=>{
    try{await navigator.clipboard.writeText(value);setToast(`${label} copied to clipboard`);}
    catch{setToast('Clipboard permission denied. Select and copy the address manually.');}
  },[]);
  const copyHash=useCallback(()=>{if(selectedRef.current)void copy(selectedRef.current,'Commit hash');},[copy]);
  const copyLink=useCallback(()=>{
    if(!selectedRef.current)return;
    const section=sectionsRef.current.find(item=>item.id===sectionRef.current);
    const file=section&&patchRefData.current?.files[section.fileIndex];
    void copy(new URL(historyHref(selectedRef.current,file?.path,section?.hunkIndex??undefined),document.baseURI).href,'History link');
  },[copy]);
  const focusLog=useCallback(()=>{setActiveArea('log');setLogOpen(true);
    requestAnimationFrame(()=>logRef.current?.focus({preventScroll:true}));},[]);
  const focusPatch=useCallback(()=>{setActiveArea('patch');setLogOpen(false);
    requestAnimationFrame(()=>patchRef.current?.focus({preventScroll:true}));},[]);
  const openCurrentSource=useCallback(()=>{
    const section=sectionsRef.current.find(item=>item.id===sectionRef.current);
    const file=section&&patchRefData.current?.files[section.fileIndex];
    if(!file)return;
    const hunk=section?.hunkIndex!==null&&section?.hunkIndex!==undefined
      ?file.hunks[section.hunkIndex]:null;
    const href=currentSourceHref(file.path,hunk?.newStart||1);
    if(href)location.assign(href);
  },[]);
  const closePatch=useCallback(()=>{select(null);setActiveArea('log');setLogOpen(true);},[select]);
  const refreshRef=useRef(refresh);refreshRef.current=refresh;
  const navigateRef=useRef({navigateCommit,navigateSection,toggle,foldAll,toggleAll,jumpTo,openFind,closeFind,
    focusLog,focusPatch,copyHash,copyLink,closePatch,openCurrentSource});
  navigateRef.current={navigateCommit,navigateSection,toggle,foldAll,toggleAll,jumpTo,openFind,closeFind,
    focusLog,focusPatch,copyHash,copyLink,closePatch,openCurrentSource};
  useEffect(()=>{
    const onKey=(event:KeyboardEvent)=>{
      if(event.defaultPrevented||event.isComposing||event.ctrlKey||event.metaKey||isEditable(event.target))return;
      if(keysRef.current||document.querySelector('dialog[open],[role="dialog"][aria-modal="true"]'))return;
      const tools=navigateRef.current;
      const key=event.key;
      const area=areaRef.current;
      let handled=true;
      if(event.altKey){
        if(key==='n')tools.navigateSection(1,true);
        else if(key==='p')tools.navigateSection(-1,true);
        else return;
      }else{
        switch(key){
          case 'j':case 'k':{
            const target=area==='patch'?patchRef.current:logRef.current;
            target?.scrollBy({top:key==='j'?74:-74,behavior:reduceMotion()?'instant':'smooth'});
            break;
          }
          case 'n':case 'p':
            if(area==='patch'&&patchRefData.current?.files.length)tools.navigateSection(key==='n'?1:-1);
            else tools.navigateCommit(key==='n'?1:-1,'log');
            break;
          case 'ArrowDown':case 'ArrowUp':
            if(area==='log')tools.navigateCommit(key==='ArrowDown'?1:-1,'log');
            else handled=false;
            break;
          case '[':case ']':tools.navigateCommit(key===']'?1:-1,area);break;
          case '/':searchRef.current?.focus();break;
          case 'd':tools.focusPatch();break;
          case 'l':tools.focusLog();break;
          case 'g':refreshRef.current();break;
          case 'f':tools.toggleAll();break;
          case 'o':tools.openCurrentSource();break;
          case 'u':setSettings(previous=>({...previous,layout:'unified'}));break;
          case 's':setSettings(previous=>({...previous,layout:'split'}));break;
          case 'w':setSettings(previous=>({...previous,wrap:!previous.wrap}));break;
          case 'i':setSettings(previous=>({...previous,intraline:!previous.intraline}));break;
          case 'v':setSettings(previous=>({...previous,whitespace:!previous.whitespace}));break;
          case 'z':setSettings(previous=>({...previous,compact:!previous.compact}));break;
          case 'F':tools.openFind();break;
          case '^':{
            const id=sectionRef.current;
            if(id?.includes(':'))tools.jumpTo(id.split(':')[0]!);else handled=false;
            break;
          }
          case '1':tools.foldAll();break;
          case '2':{
            const doc=patchRefData.current;
            if(doc)setClosedSections(new Set(doc.files.flatMap(file=>file.hunks.map(hunk=>hunk.id))));
            else handled=false;
            break;
          }
          case '3':setClosedSections(new Set());break;
          case 'Home':case 'End':{
            if(area!=='patch'||!sectionsRef.current.length){handled=false;break;}
            tools.jumpTo((key==='Home'?sectionsRef.current[0]:sectionsRef.current[sectionsRef.current.length-1])!.id);
            break;
          }
          case ' ': {
            const target=area==='patch'?patchRef.current:logRef.current;
            target?.scrollBy({top:event.shiftKey?-380:380,behavior:reduceMotion()?'instant':'smooth'});
            break;
          }
          case 'y':tools.copyHash();break;
          case 'c':tools.copyLink();break;
          case 'q':tools.closePatch();break;
          case '?':setShowKeys(true);break;
          case 'Enter':
            if(area==='log')tools.focusPatch();
            else if(sectionRef.current)tools.toggle(sectionRef.current);
            else handled=false;
            break;
          case 'Tab':
            // Do not steal normal keyboard focus navigation from controls.
            if(!(event.target instanceof Element)||
              (!event.target.closest('.git-section__toggle')&&event.target!==patchRef.current)){
              handled=false;break;
            }
            if(event.shiftKey)tools.foldAll();
            else if(sectionRef.current)tools.toggle(sectionRef.current);
            else handled=false;
            break;
          default:handled=false;
        }
      }
      if(handled){event.preventDefault();event.stopImmediatePropagation();}
    };
    document.addEventListener('keydown',onKey,true);
    return()=>document.removeEventListener('keydown',onKey,true);
  },[]);

  const changeSection=useCallback((id:string)=>{
    setActiveArea('patch');setActiveSection(id);
    const found=sectionsRef.current.find(item=>item.id===id);
    const file=found&&patchRefData.current?.files[found.fileIndex];
    if(selectedRef.current&&file)
      select(selectedRef.current,{replace:true,file:file.path,hunk:found?.hunkIndex??undefined});
  },[select]);
  useEffect(()=>{
    // Deep-linked commit/file/hunk references move to a stable section after loading.
    if(!patch)return;
    const params=new URLSearchParams(location.search);
    const requestedFile=params.get('file'),requestedHunk=params.get('hunk');
    if(!requestedFile)return;
    const file=patch.files.find(item=>item.path===requestedFile);
    if(!file)return;
    const id=requestedHunk!==null&&/^\d+$/.test(requestedHunk)
      ?file.hunks[Number(requestedHunk)]?.id||file.id:file.id;
    setActiveSection(id);setActiveArea('patch');requestAnimationFrame(()=>scrollSection(id));
  },[patch]);

  const mobileToggle=useCallback(()=>{setLogOpen(value=>!value);setActiveArea('log');},[]);
  return <div className="history-app" aria-label="Monad Git history workbench">
    <div className="history-workbar">
      <div className="history-workbar__brand"><span className="history-workbar__icon"><NytrixIcon name="git-branch"/></span>
        <div><strong>History</strong><small>LOCAL GIT / REVISION EXPLORER</small></div></div>
      <span className="history-workbar__separator" aria-hidden="true"/>
      <div className="history-workbar__location"><NytrixIcon name="folder"/><span>Repository</span><NytrixIcon name="chevron"/><strong>{selected?selected.slice(0,12):'All revisions'}</strong></div>
      <div className="history-workbar__actions">
        <button type="button" className="history-log-switch" onClick={mobileToggle} aria-expanded={logOpen}><NytrixIcon name="list"/>Log</button>
        <ReadingIconButton icon="search" label="Search history (/)" onClick={()=>{setLogOpen(true);searchRef.current?.focus();}}/>
        <ReadingIconButton icon="history" label="Refresh (g)" onClick={refresh}/>
        <ReadingIconButton icon="layers" label="Split below (C-x 2)" onClick={()=>split('split-horizontal')}/>
        <ReadingIconButton icon="window" label="Split right (C-x 3)" onClick={()=>split('split-vertical')}/>
        <ReadingIconButton icon="key" label="History key bindings (?)" onClick={()=>setShowKeys(true)}/>
      </div>
    </div>
    <div className={`history-layout ${logOpen?'history-layout--log-open':''}`} ref={layoutRef}
      style={{'--history-log-size':`${sidebarWidth}px`} as CSSProperties}>
      <HistoryLog entries={entries} total={history.total} busy={history.busy} hasMore={history.hasMore}
        error={history.pageError} selected={history.selected} filters={history.filters}
        onFilter={history.applyFilters} onSelect={hash=>choose(hash,'log')}
        onMore={()=>{void history.loadMore();}} searchRef={searchRef} scrollRef={logRef}
        onEnter={()=>setActiveArea('log')} embedded={new URLSearchParams(location.search).get('monad_pane')==='1'}/>
      <HistoryPaneResize width={sidebarWidth} onWidth={setSidebarWidth} layoutRef={layoutRef}/>
      <HistoryPatch commit={commit} selected={selected} patch={patch} busy={history.patchBusy} error={history.patchError}
        closedSections={closedSections} activeSection={activeSection} onSelectSection={changeSection}
        onToggle={toggle} scrollRef={patchRef} onCopyHash={copyHash} onCopyLink={copyLink}
        onRefresh={refresh} onClose={closePatch} onToggleLog={mobileToggle} onShowHelp={()=>setShowKeys(true)}
        onCollapseAll={foldAll} onExpandAll={expandAll} onActivate={()=>setActiveArea('patch')}
        settings={settings} onSettings={updateSettings} onJump={jumpTo}
        finding={finding} findQuery={findQuery} onFindQuery={setFindQuery}
        onFindNext={nextFind} onFindClose={closeFind} onFindOpen={openFind}
        findMatches={findMatches} findIndex={findIndex} findInput={findRef}/>
    </div>
    {toast&&<div className="history-toast" role="status" onClick={()=>setToast('')}>
      <NytrixIcon name="check"/>{toast}<button type="button" onClick={()=>setToast('')} aria-label="Dismiss notice">×</button>
    </div>}
    {showKeys&&<ReadingSheet title="Git history keymap" eyebrow="MAGIT-INSPIRED NAVIGATION" onClose={()=>setShowKeys(false)}>
      <p className="history-help-intro">Navigate the selected buffer. Source history is read-only; the current source tree is separate from a historical revision.</p>
      <div className="history-keymap">{KEYMAP.map(([key,label])=><div key={key}><kbd>{key}</kbd><span>{label}</span></div>)}</div>
    </ReadingSheet>}
  </div>;
}
