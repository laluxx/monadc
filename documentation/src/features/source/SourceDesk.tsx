import { useCallback,useEffect,useMemo,useRef,useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { Action,EmptyState,IconAction } from '../../components/primitives/Action';
import { SourceTree } from './SourceTree';
import { SourceCode } from './SourceCode';
import { SourceInspector } from './SourceInspector';
import { diffSource,formatSource,saveSource,sourceCatalog,sourceFile,SourceApiError,
  type SourceEntry,type DiffReceipt } from './source-api';
import { closeBuffer,cursorPosition,dirty,emptySession,locationFromSearch,openBuffer,outlineFor,
  searchLines,toBuffer,updateBuffer,type SourceSession } from './source-model';
import './source-desk.css';

function editable(target:EventTarget|null){return target instanceof Element&&!!target.closest('input,textarea,select,[contenteditable],[role="textbox"]');}
function sourceUrl(path:string,line:number,mode:'read'|'edit'){
  const parameters=new URLSearchParams(location.search);
  parameters.set('path',path);parameters.set('line',String(line));parameters.set('mode',mode);
  return `${location.pathname}?${parameters}${location.hash}`;
}
function downloadDraft(path:string,content:string){
  const blob=new Blob([content],{type:'text/plain;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;a.download=path.split('/').at(-1)||'source.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function fileName(path:string){return path.split('/').at(-1)||path;}

/** React Source Desk: one session owns tabs and immutable buffers, and one API
 * performs all reads/writes. The previous imperative editor is not imported.
 * Existing editor.html deep links remain supported during feature migration.
 */
export function SourceDesk(){
  const initial=useRef(locationFromSearch(location.search));
  const [entries,setEntries]=useState<SourceEntry[]>([]);
  const [catalogPending,setCatalogPending]=useState(true);
  const [catalogError,setCatalogError]=useState('');
  const [session,setSession]=useState<SourceSession>(emptySession);
  const [mode,setMode]=useState<'read'|'edit'>(initial.current.mode);
  const [busy,setBusy]=useState(false);
  const [saving,setSaving]=useState(false);
  const [formatting,setFormatting]=useState(false);
  const [notice,setNotice]=useState('Ready · C-x 2 / C-x 3 split anywhere');
  const [problem,setProblem]=useState('');
  const [inspector,setInspector]=useState(()=>window.innerWidth>1150);
  const [explorer,setExplorer]=useState(()=>window.innerWidth>740);
  const lastLayoutWidth=useRef<number|null>(null);
  const [findOpen,setFindOpen]=useState(false);
  const [findQuery,setFindQuery]=useState('');
  const [matchIndex,setMatchIndex]=useState(-1);
  const [diff,setDiff]=useState<DiffReceipt|null>(null);
  const [diffBusy,setDiffBusy]=useState(false);
  const editorRef=useRef<HTMLTextAreaElement|null>(null);
  const readingRef=useRef<HTMLDivElement|null>(null);
  const findRef=useRef<HTMLInputElement|null>(null);
  const loadController=useRef<AbortController|null>(null);
  const loadNumber=useRef(0);
  const sessionRef=useRef(session);sessionRef.current=session;
  const active=session.active?session.buffers[session.active]||null:null;
  const activeRef=useRef(active);activeRef.current=active;
  const modeRef=useRef(mode);modeRef.current=mode;
  const matches=useMemo(()=>active?.kind==='text'?searchLines(active.text,findQuery):[],[active?.text,active?.kind,findQuery]);
  const outline=useMemo(()=>active?.kind==='text'?outlineFor(active.path,active.text):[],[active?.path,active?.text,active?.kind]);
  const isDirty=!!active&&dirty(active);
  const totalDirty=session.tabs.filter(path=>session.buffers[path]&&dirty(session.buffers[path]!)).length;

  // The same Source Desk may be hosted inside a narrow universal split pane.
  // Collapse secondary surfaces only when crossing a size threshold, never on
  // every resize notification (that would defeat a user's explicit toggle).
  useEffect(()=>{
    const host=document.getElementById('source-react-root');
    if(!host||typeof ResizeObserver==='undefined')return;
    const observer=new ResizeObserver(entries=>{
      const width=entries[0]?.contentRect.width??host.clientWidth;
      const category=width<=740?0:width<=1150?1:2;
      if(lastLayoutWidth.current===category)return;
      const previous=lastLayoutWidth.current;lastLayoutWidth.current=category;
      if(category===0){setExplorer(false);setInspector(false);}
      else if(category===1){setInspector(false);if(previous===0)setExplorer(true);}
      else if(previous!==null){setExplorer(true);setInspector(true);}
    });
    observer.observe(host);
    return()=>observer.disconnect();
  },[]);

  useEffect(()=>{
    const abort=new AbortController();
    sourceCatalog(abort.signal).then(data=>{setEntries(data.entries);setCatalogPending(false);}).catch(err=>{
      if(!abort.signal.aborted){setCatalogError(String(err instanceof Error?err.message:err));setCatalogPending(false);}
    });
    return()=>abort.abort();
  },[]);

  const open=useCallback(async(path:string,options:{line?:number;mode?:'read'|'edit';history?:boolean}={})=>{
    if(!path)return;
    setProblem('');
    if(sessionRef.current.buffers[path]){
      setSession(old=>({...old,active:path}));
      if(options.mode)setMode(options.mode);
      if(options.line)setSession(old=>updateBuffer(old,path,{line:options.line}));
      if(options.history!==false)history.pushState({path},'',sourceUrl(path,options.line||1,options.mode||modeRef.current));
      document.dispatchEvent(new Event('monad:location'));
      return;
    }
    loadController.current?.abort();
    const controller=new AbortController();loadController.current=controller;
    const request=++loadNumber.current;
    setBusy(true);setNotice(`Opening ${path}…`);
    try{
      const result=await sourceFile(path,controller.signal);
      if(controller.signal.aborted||request!==loadNumber.current)return;
      const buffer={...toBuffer(result),line:options.line||1};
      setSession(old=>openBuffer(old,buffer));
      setMode(options.mode==='edit'&&result.editable?'edit':'read');
      setNotice(`${path} · ${result.kind==='text'?'Ready':'Read-only preview'}`);
      if(options.history!==false)history.pushState({path},'',sourceUrl(path,buffer.line,options.mode||'read'));
      document.dispatchEvent(new Event('monad:location'));
    }catch(error){if(!controller.signal.aborted)setProblem(error instanceof Error?error.message:String(error));}
    finally{if(!controller.signal.aborted&&request===loadNumber.current)setBusy(false);}
  },[]);
  useEffect(()=>{
    if(initial.current.path)void open(initial.current.path,{line:initial.current.line,mode:initial.current.mode,history:false});
    const onPop=()=>{
      const state=locationFromSearch(location.search);
      if(state.path)void open(state.path,{line:state.line,mode:state.mode,history:false});
      else setSession(old=>({...old,active:null}));
    };
    window.addEventListener('popstate',onPop);return()=>{window.removeEventListener('popstate',onPop);loadController.current?.abort();};
  },[open]);
  useEffect(()=>{const block=(event:BeforeUnloadEvent)=>{
    if(sessionRef.current.tabs.some(path=>{const b=sessionRef.current.buffers[path];return b&&dirty(b);})){
      event.preventDefault();event.returnValue='';
    }
  };window.addEventListener('beforeunload',block);return()=>window.removeEventListener('beforeunload',block);},[]);

  const jump=useCallback((line:number)=>{
    const buffer=activeRef.current;if(!buffer||buffer.kind!=='text')return;
    const total=buffer.text.split('\n').length,normalized=Math.max(1,Math.min(total,line));
    setSession(state=>updateBuffer(state,buffer.path,{line:normalized,column:1}));
    history.replaceState({path:buffer.path},'',sourceUrl(buffer.path,normalized,modeRef.current));
    document.dispatchEvent(new Event('monad:location'));
    if(modeRef.current==='edit'){
      requestAnimationFrame(()=>{
        const textarea=editorRef.current;if(!textarea)return;
        const pieces=textarea.value.split('\n');
        const offset=pieces.slice(0,normalized-1).reduce((sum,item)=>sum+item.length+1,0);
        textarea.focus({preventScroll:true});textarea.setSelectionRange(offset,offset);
        textarea.scrollTop=Math.max(0,(normalized-8)*22);
      });
    }else requestAnimationFrame(()=>{
      document.getElementById(`src-line-${normalized}`)?.scrollIntoView({block:'center',behavior:'instant'});
    });
  },[]);
  const setText=useCallback((value:string)=>{
    const buffer=activeRef.current;if(!buffer||!buffer.editable)return;
    setSession(old=>updateBuffer(old,buffer.path,{text:value,conflict:false}));
  },[]);
  const save=useCallback(async()=>{
    const buffer=activeRef.current;if(!buffer||!buffer.editable||buffer.kind!=='text'||!dirty(buffer)||saving)return;
    if(!buffer.hash){setProblem('Missing original checksum. Reload before saving.');return;}
    setSaving(true);setProblem('');
    const text=buffer.text,sha=buffer.hash,path=buffer.path;
    try{
      const receipt=await saveSource(path,text,sha);
      setSession(old=>updateBuffer(old,path,{initial:text,hash:receipt.sha256,conflict:false,lastSaved:Date.now()/1000}));
      setNotice(`Saved ${path} · SHA-256 verified`);
    }catch(error){
      if(error instanceof SourceApiError&&error.status===409){
        setSession(old=>updateBuffer(old,path,{conflict:true}));
        setProblem('This file changed on disk. Your draft is intact. Export it or review changes before reloading.');
      }else setProblem(error instanceof Error?error.message:String(error));
    }finally{setSaving(false);}
  },[saving]);
  const format=useCallback(async()=>{
    const buffer=activeRef.current;if(!buffer||!buffer.editable||!buffer.path.endsWith('.mon')||formatting)return;
    setFormatting(true);setProblem('');
    try{const result=await formatSource(buffer.path,buffer.text);
      setSession(old=>updateBuffer(old,buffer.path,{text:result.content}));
      setNotice(result.changed?'Formatted · save to write the result':'Source already formatted');
    }catch(error){setProblem(error instanceof Error?error.message:String(error));}
    finally{setFormatting(false);}
  },[formatting]);
  const refreshDiff=useCallback(async()=>{
    const buffer=activeRef.current;if(!buffer||buffer.kind!=='text')return;
    setDiffBusy(true);try{setDiff(await diffSource(buffer.path,buffer.initial,buffer.text));}
    catch(error){setProblem(error instanceof Error?error.message:String(error));}
    finally{setDiffBusy(false);}
  },[]);
  const close=useCallback((path:string)=>{
    const buffer=sessionRef.current.buffers[path];
    if(buffer&&dirty(buffer)&&!window.confirm(`Discard unsaved changes in ${fileName(path)}?`))return;
    const next=closeBuffer(sessionRef.current,path);
    setSession(next);
    if(next.active)history.replaceState({path:next.active},'',sourceUrl(next.active,next.buffers[next.active]?.line||1,modeRef.current));
    else history.replaceState(null,'',location.pathname);
  },[]);
  const changeMode=useCallback((value:'read'|'edit')=>{
    if(value==='edit'&&!activeRef.current?.editable)return;
    setMode(value);
    if(activeRef.current)history.replaceState({path:activeRef.current.path},'',sourceUrl(activeRef.current.path,activeRef.current.line,value));
  },[]);
  const startFind=useCallback(()=>{setFindOpen(true);requestAnimationFrame(()=>findRef.current?.focus());},[]);
  const focusExplorer=useCallback(()=>{setExplorer(true);requestAnimationFrame(()=>document.querySelector<HTMLInputElement>("[data-source-filter]")?.focus());},[]);
  const runSearch=useCallback((delta:number)=>{
    const buffer=activeRef.current;if(!buffer)return;
    const results=searchLines(buffer.text,findQuery);
    if(!results.length)return;
    const index=delta<0&&matchIndex<0?results.length-1:(matchIndex+delta+results.length)%results.length;
    setMatchIndex(index);jump(results[index]!);
  },[findQuery,matchIndex,jump]);

  const command=useCallback((name:string)=>{
    switch(name){
      case 'source.open':focusExplorer();break;
      case 'source.find':startFind();break;
      case 'source.save':void save();break;
      case 'source.outline':setInspector(true);break;
      case 'source.format':void format();break;
      case 'source.inspector':setInspector(x=>!x);break;
    }
  },[save,format,startFind,focusExplorer]);
  const commandRef=useRef(command);commandRef.current=command;
  useEffect(()=>{
    const onCommand=(event:Event)=>commandRef.current((event as CustomEvent<{name:string}>).detail?.name);
    const onKey=(event:KeyboardEvent)=>{
      if(event.defaultPrevented||event.isComposing)return;
      const key=event.key.toLowerCase();
      if((event.ctrlKey||event.metaKey)&&!event.altKey&&key==='s'){
        event.preventDefault();event.stopPropagation();commandRef.current('source.save');return;
      }
      if((event.ctrlKey||event.metaKey)&&!event.altKey&&key==='p'){
        event.preventDefault();event.stopPropagation();commandRef.current('source.open');return;
      }
      if((event.ctrlKey||event.metaKey)&&!event.altKey&&key==='f'){
        event.preventDefault();event.stopPropagation();commandRef.current('source.find');return;
      }
      if(editable(event.target)||event.ctrlKey||event.metaKey||event.altKey||document.querySelector('dialog[open]'))return;
      if(key==='/'){event.preventDefault();commandRef.current('source.find');return;}
      if(key==='n'||key==='p'){
        const buffer=activeRef.current;if(!buffer)return;
        const symbols=outlineFor(buffer.path,buffer.text);
        const next=key==='n'?symbols.find(s=>s.line>buffer.line):[...symbols].reverse().find(s=>s.line<buffer.line);
        if(next){event.preventDefault();jump(next.line);}return;
      }
      if(key==='j'||key==='k'){
        const scroll=readingRef.current;
        if(scroll){event.preventDefault();scroll.scrollBy({top:key==='j'?75:-75,behavior:'smooth'});}
      }
    };
    document.addEventListener('monad:source-command',onCommand);
    window.addEventListener('keydown',onKey);
    return()=>{document.removeEventListener('monad:source-command',onCommand);window.removeEventListener('keydown',onKey);};
  },[jump]);
  useEffect(()=>{if(active?.path)document.title=`${fileName(active.path)} · Source Desk · Monad`;else document.title='Source Desk · Monad';},[active?.path]);
  useEffect(()=>{setDiff(null);},[active?.path]);
  useEffect(()=>{if(!active||mode!=='read')return;
    const element=document.getElementById(`src-line-${active.line}`);
    if(element&&active.line>1)element.scrollIntoView({block:'center'});
  },[active?.path,active?.line,mode]);
  const onEditorKeyDown=(event:ReactKeyboardEvent<HTMLTextAreaElement>)=>{
    if(event.key==='Tab'&&!event.shiftKey){event.preventDefault();
      const element=event.currentTarget,start=element.selectionStart,end=element.selectionEnd;
      setText(element.value.slice(0,start)+'  '+element.value.slice(end));
      requestAnimationFrame(()=>element.setSelectionRange(start+2,start+2));
    }
  };
  return <div className={`source-app ${!explorer?'source-app--no-explorer':''} ${!inspector?'source-app--no-inspector':''}`} id="source-workspace" data-workspace-focus tabIndex={-1}>
    <section className="source-workbar" aria-label="Source Desk navigation">
      <div className="source-workbar-identity"><span className="source-workbar-mark"><NytrixIcon name="code"/></span>
        <div><strong>Source Desk</strong><small>LOCAL CODE WORKSPACE</small></div></div>
      <div className="source-workbar-divider"/>
      <div className="source-workbar-project"><NytrixIcon name="folder"/><span>monad</span><span className="source-workbar-slash">/</span>
        <strong title={active?.path}>{active?fileName(active.path):'workspace'}</strong></div>
      <div className="source-workbar-actions">
        <IconAction icon="search" label="Find a file (Ctrl+P)" onClick={focusExplorer}/>
        <IconAction icon="list" label="Toggle file explorer" aria-pressed={explorer} onClick={()=>{setExplorer(v=>!v);if(lastLayoutWidth.current===0)setInspector(false);}}/>
        <IconAction icon="layers" label="Toggle source inspector" aria-pressed={inspector} onClick={()=>{setInspector(v=>!v);if(lastLayoutWidth.current===0)setExplorer(false);}}/>
        <button className="source-workbar-split" type="button" onClick={()=>document.dispatchEvent(new CustomEvent('monad:workspace-command',{detail:{operation:'split-vertical'}}))} title="Split workspace (C-x 3)"><NytrixIcon name="window"/> <kbd>C-x 3</kbd></button>
      </div>
    </section>
    <div className="source-columns">
      {explorer&&<SourceTree entries={entries} loading={catalogPending} error={catalogError} active={session.active} onOpen={path=>{void open(path);if(lastLayoutWidth.current===0)setExplorer(false);}} />}
      <main className="source-main" aria-label="Source editor">
        <div className="source-tabs" role="tablist" aria-label="Open buffers">
          {session.tabs.map(path=>{
            const buffer=session.buffers[path]!;
            return <div key={path} className={`source-tab ${session.active===path?'is-active':''}`}>
              <button role="tab" aria-selected={session.active===path} title={path} onClick={()=>void open(path)}>
                <NytrixIcon name="file"/><span>{fileName(path)}</span>{dirty(buffer)&&<span className="source-unsaved-dot" aria-label="Unsaved changes"/>}
              </button>
              <IconAction icon="dots" label={`Close ${fileName(path)}`} onClick={()=>close(path)}/>
            </div>;
          })}
          {!session.tabs.length&&<span className="source-tabs-empty">No files open</span>}
        </div>
        {problem&&<div className="source-alert" role="alert"><NytrixIcon name="alert"/><p>{problem}</p><button type="button" onClick={()=>setProblem('')}>Dismiss</button></div>}
        {!active?<div className="source-welcome">
          <div className="source-welcome-orbit"><div className="source-welcome-glyph">M</div><span className="source-orbit-dot source-orbit-dot--a"/><span className="source-orbit-dot source-orbit-dot--b"/></div>
          <span className="source-kicker">THE MONAD ENVIRONMENT</span>
          <h1>Make room to <em>think.</em></h1>
          <p>A quieter place to explore source, follow definitions and develop the language. Your project files are one command away.</p>
          <div className="source-welcome-cta"><Action tone="primary" icon="search" onClick={focusExplorer}>Explore files</Action>
            <a href="info.html" className="source-welcome-link"><NytrixIcon name="book"/> Read GNU Info</a></div>
          <div className="source-welcome-keys"><span><kbd>Ctrl</kbd> + <kbd>P</kbd> Open file</span><span><kbd>C-x 3</kbd> Split right</span><span><kbd>M-x</kbd> Commands</span></div>
        </div>:<>
          <div className="source-file-toolbar">
            <div className="source-file-title" title={active.path}>
              <NytrixIcon name="file"/><div><strong>{fileName(active.path)}</strong><small>{active.path}</small></div>
              {isDirty&&<span className="source-badge source-badge--warning">MODIFIED</span>}
              {active.conflict&&<span className="source-badge source-badge--danger">CONFLICT</span>}
            </div>
            <div className="source-file-tools">
              {active.kind==='text'&&<>
                <div className="source-mode" role="group" aria-label="Source mode"><button aria-pressed={mode==='read'} onClick={()=>changeMode('read')} type="button">Read</button>
                  <button aria-pressed={mode==='edit'} disabled={!active.editable} onClick={()=>changeMode('edit')} type="button">Edit</button></div>
                <IconAction icon="search" label="Find in file (Ctrl+F)" onClick={startFind}/>
                <IconAction icon="git-branch" label="Compare with opened revision" onClick={()=>void refreshDiff()}/>
                <IconAction icon="copy" label="Copy source text" onClick={()=>{void navigator.clipboard?.writeText(active.text).then(()=>setNotice('Source copied to clipboard')).catch(()=>setProblem('Clipboard access unavailable'));}}/>
                {active.path.endsWith('.mon')&&<Action icon="wrench" onClick={()=>void format()} disabled={formatting}>{formatting?'Formatting…':'Format'}</Action>}
                <Action tone="primary" icon="check" disabled={!isDirty||saving||!active.editable} onClick={()=>void save()}>{saving?'Saving…':'Save'}</Action>
              </>}
              {active.kind!=='text'&&<span className="source-badge">{active.kind.toUpperCase()}</span>}
            </div>
          </div>
          {findOpen&&<div className="source-find-row"><NytrixIcon name="search"/>
            <input ref={findRef} type="search" placeholder="Find in current file…" aria-label="Find in source" value={findQuery}
              onChange={e=>{setFindQuery(e.target.value);setMatchIndex(-1);}} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();runSearch(e.shiftKey?-1:1);}else if(e.key==='Escape'){setFindOpen(false);}}}/>
            <span>{findQuery?`${matches.length} matches`:'Type to search'}</span>
            <IconAction icon="chevron" label="Next result" onClick={()=>runSearch(1)}/>
            <button type="button" onClick={()=>setFindOpen(false)} aria-label="Close search">×</button>
          </div>}
          <div className="source-content" ref={readingRef}>
            {busy&&<div className="source-loading">Loading source…</div>}
            {active.kind==='text'&&mode==='read'&&<SourceCode text={active.text} line={active.line} onLine={jump}/>}
            {active.kind==='text'&&mode==='edit'&&<div className="source-editor-wrap">
              <textarea ref={editorRef} spellCheck={false} value={active.text} autoCapitalize="off" autoCorrect="off"
                aria-label={`Edit ${active.path}`} onChange={e=>setText(e.target.value)} onKeyDown={onEditorKeyDown}
                onClick={e=>{const result=cursorPosition(active.text,e.currentTarget.selectionStart);setSession(old=>updateBuffer(old,active.path,result));}}
                onKeyUp={e=>{const result=cursorPosition(active.text,e.currentTarget.selectionStart);setSession(old=>updateBuffer(old,active.path,result));}}/>
            </div>}
            {active.kind!=='text'&&<EmptyState icon="file" title={`${active.kind[0]?.toUpperCase()}${active.kind.slice(1)} file`} description="This file is not editable as UTF-8 source.">
              {active.url&&<a href={active.url} target="_blank" rel="noopener noreferrer" className="source-media-link"><NytrixIcon name="external"/> Open original file</a>}
            </EmptyState>}
          </div>
          <div className="source-editor-footer"><span><NytrixIcon name="check"/> {notice}</span><div>
            {active.conflict&&<button type="button" onClick={()=>downloadDraft(active.path,active.text)}>Export draft</button>}
            {active.kind==='text'&&<span>Ln {active.line}, Col {active.column}</span>}
            <span>{active.kind==='text'?`${active.text.split('\n').length.toLocaleString()} lines`:'Read only'}</span>
            <span>UTF-8</span>
          </div></div>
        </>}
      </main>
      {inspector&&<SourceInspector buffer={active} onJump={jump} diff={diff} loadingDiff={diffBusy}/>} 
    </div>

  </div>;
}
