import { useMemo } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { EmptyState } from '../../components/primitives/Action';
import { dirty,outlineFor, type SourceBuffer } from './source-model';
import type { DiffReceipt } from './source-api';

export function SourceInspector({buffer,onJump,diff,loadingDiff}: {
 buffer:SourceBuffer|null;onJump:(line:number)=>void;diff:DiffReceipt|null;loadingDiff:boolean;
}){
 const symbols=useMemo(()=>buffer?.kind==='text'?outlineFor(buffer.path,buffer.text):[],[buffer?.path,buffer?.text,buffer?.kind]);
 const lines=buffer?.kind==='text'?buffer.text.split('\n').length:0;
 return <aside className="source-inspector" aria-label="Source inspector">
   <div className="source-panel-heading"><span className="source-label"><NytrixIcon name="layers"/> INSPECTOR</span><NytrixIcon name="info"/></div>
   {!buffer?<EmptyState icon="file" title="Nothing selected" description="Open a file to inspect its symbols, details, and revision."/>:<>
     <div className="source-inspector-summary">
       <span className="source-inspector-icon"><NytrixIcon name="file"/></span>
       <strong>{buffer.path.split('/').at(-1)}</strong>
       <small title={buffer.path}>{buffer.path}</small>
       <span className={`source-inspector-state ${dirty(buffer)?'is-dirty':''}`}><i/>{buffer.conflict?'External change detected':dirty(buffer)?'Unsaved changes':'Up to date'}</span>
     </div>
     <div className="source-inspector-section"><h3><NytrixIcon name="info"/> Details</h3>
       <dl><div><dt>Format</dt><dd>{buffer.path.split('.').at(-1)?.toUpperCase()||'TEXT'}</dd></div>
         <div><dt>Lines</dt><dd>{lines.toLocaleString()}</dd></div>
         <div><dt>Characters</dt><dd>{buffer.text.length.toLocaleString()}</dd></div>
         <div><dt>Mode</dt><dd>{buffer.editable?'Editable':'Read only'}</dd></div>
         <div><dt>SHA-256</dt><dd title={buffer.hash||''}>{buffer.hash?`${buffer.hash.slice(0,10)}…`:'—'}</dd></div>
       </dl></div>
     <div className="source-inspector-section"><h3><NytrixIcon name="git-branch"/> Local revision</h3>
       {loadingDiff?<p>Checking diff…</p>:diff?<div className="source-inspector-diff"><span>+{diff.added??'?'}</span><span>−{diff.removed??'?'}</span><small>{diff.baseline}</small></div>:<p>No diff requested yet.</p>}
     </div>
     <div className="source-inspector-section source-outline-section"><h3><NytrixIcon name="list"/> Outline <span>{symbols.length}</span></h3>
       {symbols.length===0?<p>No symbols detected in this file.</p>:<nav className="source-outline" aria-label="Definitions in file">
         {symbols.map((symbol,index)=><button type="button" key={`${symbol.line}-${index}`} onClick={()=>onJump(symbol.line)} title={`Line ${symbol.line}`}>
           <NytrixIcon name={symbol.kind==='section'?'book':'code'}/>
           <span>{symbol.name}</span><small>{symbol.line}</small>
         </button>)}
       </nav>}
     </div>
   </>}
 </aside>;
}
