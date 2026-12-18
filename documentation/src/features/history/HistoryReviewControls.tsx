import {useEffect,useRef,type RefObject} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import type {DiffFile,PatchDocument} from './diff-model';
import type {DiffSettings,PatchMatch} from './diff-presentation';

export function HistoryDiffControls({settings,onChange}:{settings:DiffSettings;onChange:(next:DiffSettings)=>void}){
  const change=<K extends keyof DiffSettings>(key:K,value:DiffSettings[K])=>onChange({...settings,[key]:value});
  return <div className="history-review-controls" role="group" aria-label="Diff presentation">
    <div className="history-view-switch" role="group" aria-label="Patch layout">
      <button className={settings.layout==='unified'?'is-selected':''} type="button" onClick={()=>change('layout','unified')}
        aria-pressed={settings.layout==='unified'} title="Unified diff (u)"><NytrixIcon name="list"/> Unified</button>
      <button className={settings.layout==='split'?'is-selected':''} type="button" onClick={()=>change('layout','split')}
        aria-pressed={settings.layout==='split'} title="Side by side (s)"><NytrixIcon name="window"/> Split</button>
    </div>
    <button type="button" className={settings.intraline?'is-on':''} aria-pressed={settings.intraline}
      onClick={()=>change('intraline',!settings.intraline)} title="Highlight changed words (i)">Words</button>
    <button type="button" className={settings.wrap?'is-on':''} aria-pressed={settings.wrap}
      onClick={()=>change('wrap',!settings.wrap)} title="Wrap long lines (w)">Wrap</button>
    <button type="button" className={settings.whitespace?'is-on':''} aria-pressed={settings.whitespace}
      onClick={()=>change('whitespace',!settings.whitespace)} title="Show whitespace characters (v)">Whitespace</button>
    <button type="button" className={settings.compact?'is-on':''} aria-pressed={settings.compact}
      onClick={()=>change('compact',!settings.compact)} title="Compact diff lines (z)">Dense</button>
  </div>;
}

/** File-level navigator keeps diff navigation useful in large commits. The
 * selected file is reflected in the logical section focus and URL. */
export function HistoryFileIndex({patch,activeId,onJump}:{patch:PatchDocument;activeId:string|null;onJump:(id:string)=>void}){
  const [activeFile]=activeId?.split(':')||[];
  return <div className="history-file-index" aria-label="Changed file index">
    <div className="history-file-index__title"><NytrixIcon name="folder"/><span>Changed files</span><small>{patch.files.length}</small></div>
    <div className="history-file-index__scroll">
      {patch.files.map((file:DiffFile)=>{
        const total=file.additions+file.deletions;
        const weight=total?Math.max(8,Math.round(file.additions/total*100)):50;
        return <button key={file.id} type="button" className={activeFile===file.id?'is-selected':''}
          onClick={()=>onJump(file.id)} title={file.path} aria-label={`Jump to ${file.path}, ${file.additions} additions and ${file.deletions} deletions`}>
          <span className="history-file-index__file"><NytrixIcon name="file"/><span>{file.path}</span></span>
          <span className="history-file-index__meter" aria-hidden="true"><i style={{width:`${weight}%`}}/></span>
          <span className="history-file-index__numbers"><b>+{file.additions}</b><em>−{file.deletions}</em></span>
        </button>;
      })}
    </div>
  </div>;
}

export function HistoryPatchFind({open,query,onQuery,matches,current,onNext,onClose,inputRef}:{
  open:boolean;query:string;onQuery:(q:string)=>void;matches:readonly PatchMatch[];current:number;
  onNext:(direction:number)=>void;onClose:()=>void;inputRef:RefObject<HTMLInputElement|null>;
}){
  useEffect(()=>{if(open)requestAnimationFrame(()=>inputRef.current?.focus());},[open,inputRef]);
  if(!open)return null;
  return <form className="history-patch-find" role="search" aria-label="Find in patch" onSubmit={event=>{event.preventDefault();onNext(1);}}>
    <NytrixIcon name="search"/>
    <input type="search" ref={inputRef} value={query} onChange={event=>onQuery(event.target.value)}
      placeholder="Find in changed lines…" aria-label="Find text in patch" onKeyDown={event=>{
        if(event.key==='Escape'){event.preventDefault();onClose();}
        if(event.key==='Enter'&&event.shiftKey){event.preventDefault();onNext(-1);}
      }}/>
    <span className="history-patch-find__count" role="status" aria-live="polite">
      {!query?'Find':`${matches.length?(current+1):0} / ${matches.length}${matches.length>=1000?'+':''}`}
    </span>
    <button type="button" onClick={()=>onNext(-1)} aria-label="Previous result (Shift+Enter)"><NytrixIcon name="chevron"/></button>
    <button type="button" onClick={()=>onNext(1)} aria-label="Next result (Enter)"><NytrixIcon name="chevron"/></button>
    <button type="button" onClick={onClose} aria-label="Close patch search"><NytrixIcon name="check"/></button>
  </form>;
}

/** Accessible pane separator, reusable independently of the global C-x dock.
 * It only changes the commit-list width; it is not a second window manager. */
export function HistoryPaneResize({width,onWidth,layoutRef}:{width:number;onWidth:(px:number)=>void;layoutRef:RefObject<HTMLElement|null>}){
  const current=useRef(width);current.current=width;
  const clamp=(value:number)=>Math.max(250,Math.min(Math.min(650,(layoutRef.current?.clientWidth||1500)-320),value));
  return <div className="history-pane-resize" role="separator" aria-label="Resize commit log"
    aria-orientation="vertical" aria-valuemin={250} aria-valuemax={650} aria-valuenow={width} tabIndex={0}
    title="Drag to resize the commit log; double-click to reset"
    onDoubleClick={()=>onWidth(336)} onKeyDown={event=>{
      const delta=event.key==='ArrowLeft'?-24:event.key==='ArrowRight'?24:0;
      if(delta){event.preventDefault();onWidth(clamp(current.current+delta));}
      if(event.key==='Home'){event.preventDefault();onWidth(250);}
      if(event.key==='End'){event.preventDefault();onWidth(clamp(650));}
    }} onPointerDown={event=>{
      if(event.button!==0)return;
      event.preventDefault();event.currentTarget.setPointerCapture(event.pointerId);
      const start=event.clientX,initial=current.current;
      const element=event.currentTarget;
      const move=(next:PointerEvent)=>onWidth(clamp(initial+next.clientX-start));
      const finish=()=>{element.removeEventListener('pointermove',move);element.removeEventListener('pointerup',finish);
        element.removeEventListener('pointercancel',finish);};
      element.addEventListener('pointermove',move);element.addEventListener('pointerup',finish);
      element.addEventListener('pointercancel',finish);
    }}><span aria-hidden="true"/></div>;
}
