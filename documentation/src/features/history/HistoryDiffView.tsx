import {useMemo} from 'react';
import type {DiffFile,DiffHunk,DiffRow} from './diff-model';
import {alignDiffRows,lineId,type ChangeSpan,type DiffSettings} from './diff-presentation';

/** The rendering surface is independent of commit navigation and transport.
 * It supports both faithful unified patches and aligned comparative rails. */
function Whitespace({text,enabled}:{text:string;enabled:boolean}){
  if(!enabled)return <>{text}</>;
  return <>{[...text].map((ch,i)=>ch===' '?<span className="git-space" key={i}>·</span>
    :ch==='\t'?<span className="git-space" key={i}>→</span>:ch==='\r'?<span className="git-space" key={i}>↵</span>:ch)}</>;
}
function Spans({pieces,raw,whitespace}:{pieces?:ChangeSpan[];raw:string;whitespace:boolean}){
  if(!pieces)return <Whitespace text={raw} enabled={whitespace}/>;
  return <>{pieces.map((piece,index)=><span key={index} className={piece.changed?'history-intraline':''}>
    <Whitespace text={piece.text} enabled={whitespace}/></span>)}</>;
}
function DiffCell({row,side,spans,settings,id}:{row:DiffRow|null;side:'before'|'after';spans?:ChangeSpan[];settings:DiffSettings;id?:string}){
  if(!row)return <div className="git-split-cell git-split-cell--blank" aria-hidden="true"/>;
  const text=row.kind==='meta'?row.text:row.text.slice(1);
  const sign=row.kind==='addition'?'+':row.kind==='deletion'?'−':' ';
  return <div id={id} className={`git-split-cell git-split-cell--${row.kind}`}>
    <span className="git-split-num" aria-hidden="true">{side==='before'?row.oldLine??'':row.newLine??''}</span>
    <span className="git-split-sign" aria-hidden="true">{sign}</span>
    <code className="git-split-text"><Spans raw={text} pieces={spans} whitespace={settings.whitespace}/></code>
  </div>;
}
function UnifiedRow({row,index,hunk,file,settings,matched,selected,inline}:{row:DiffRow;index:number;hunk:DiffHunk;file:DiffFile;settings:DiffSettings;matched:boolean;selected:boolean;inline?:ChangeSpan[]}){
  return <div id={lineId(file.id,hunk.id,index)} className={`history-diff-line history-diff-line--${row.kind} ${selected?'is-active-match':matched?'is-find-match':''}`}>
    <span className="history-diff-line__number" aria-hidden="true">{row.oldLine??''}</span>
    <span className="history-diff-line__number" aria-hidden="true">{row.newLine??''}</span>
    <span className="history-diff-line__sign" aria-hidden="true">{row.kind==='addition'?'+':row.kind==='deletion'?'−':' '}</span>
    <code className="history-diff-line__text"><Spans raw={row.kind==='meta'?row.text:row.text.slice(1)} pieces={inline} whitespace={settings.whitespace}/></code>
  </div>;
}
export function HistoryDiffView({file,hunk,settings,matchRows,activeMatch}:{
  file:DiffFile;hunk:DiffHunk;settings:DiffSettings;matchRows:ReadonlySet<number>;activeMatch:number|null;
}){
  const aligned=useMemo(()=>alignDiffRows(hunk.rows,settings.intraline),[hunk.rows,settings.intraline]);
  const highlight=useMemo(()=>{
    const result=new Map<number,ChangeSpan[]>();
    if(settings.intraline)aligned.forEach(pair=>{
      if(pair.beforeIndex!==null&&pair.beforeSpans)result.set(pair.beforeIndex,pair.beforeSpans);
      if(pair.afterIndex!==null&&pair.afterSpans)result.set(pair.afterIndex,pair.afterSpans);
    });
    return result;
  },[aligned,settings.intraline]);
  const className=`history-diff-code ${settings.wrap?'history-diff-code--wrap':''} ${settings.compact?'history-diff-code--compact':''}`;
  if(settings.layout==='split'){
    // Match IDs map to semantic original rows, preserving source deep links.
    return <div className={`${className} history-diff-code--split`} role="region" aria-label={`Side-by-side patch in ${file.path} at line ${hunk.newStart}`}>
      <div className="git-split-head"><span>BEFORE · {file.previousPath}</span><span>AFTER · {file.path}</span></div>
      {aligned.map(pair=>{
        const indices=[pair.beforeIndex??-1,pair.afterIndex??-1];
        const match=indices.some(value=>matchRows.has(value));const selected=indices.includes(activeMatch??-1)&&activeMatch!==null;
        return <div key={pair.index} className={`git-split-pair ${selected?'is-active-match':match?'is-find-match':''}`}>
          <DiffCell row={pair.before} side="before" spans={pair.beforeSpans} settings={settings}
            id={pair.beforeIndex===null?undefined:lineId(file.id,hunk.id,pair.beforeIndex)}/>
          <DiffCell row={pair.after} side="after" spans={pair.afterSpans} settings={settings}
            id={pair.afterIndex===null||pair.afterIndex===pair.beforeIndex?undefined:lineId(file.id,hunk.id,pair.afterIndex)}/>
        </div>;
      })}
    </div>;
  }
  return <div className={className} role="region" aria-label={`Unified patch in ${file.path} at line ${hunk.newStart}`}>
    {hunk.rows.map((row,index)=><UnifiedRow key={index} row={row} index={index} file={file} hunk={hunk}
      settings={settings} matched={matchRows.has(index)} selected={activeMatch===index} inline={highlight.get(index)}/>)}
  </div>;
}
