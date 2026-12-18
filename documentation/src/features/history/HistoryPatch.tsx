import {useMemo,type ReactNode,type RefObject} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import {ReadingIconButton} from '../../components/reading/ReadingWorkspace';
import {currentSourceHref,type Commit} from './history-api';
import {fileChangeKind,visibleSections,type DiffFile,type DiffHunk,type PatchDocument} from './diff-model';
import {HistoryDiffView} from './HistoryDiffView';
import {HistoryDiffControls,HistoryFileIndex,HistoryPatchFind} from './HistoryReviewControls';
import {type DiffSettings,type PatchMatch} from './diff-presentation';

/** UI primitives for foldable tree sections. Used by both file and hunk rows;
 * callers provide the content so the tree doesn't own Git-specific state. */
export function GitSection({id,title,subtitle,depth,closed,selected,onSelect,onToggle,actions,children}: {
  id:string;title:ReactNode;subtitle?:ReactNode;depth:0|1;closed:boolean;selected:boolean;
  onSelect:(id:string)=>void;onToggle:(id:string)=>void;actions?:ReactNode;children:ReactNode;
}){
  return <section data-history-section={id} data-depth={depth} data-selected={selected?'true':undefined}
    className={`git-section git-section--${depth?'hunk':'file'} ${closed?'is-closed':''}`}>
    <div className="git-section__bar"><button type="button" className="git-section__toggle"
      aria-expanded={!closed} onFocus={()=>onSelect(id)} onClick={()=>{onSelect(id);onToggle(id);}}
      title={closed?'Expand section (Tab)':'Fold section (Tab)'}>
      <NytrixIcon name="chevron"/><span className="git-section__title">{title}</span>
      {subtitle&&<span className="git-section__subtitle">{subtitle}</span>}</button>
      {actions&&<div className="git-section__actions">{actions}</div>}
    </div>
    {!closed&&<div className="git-section__content">{children}</div>}
  </section>;
}

function HunkView({hunk,file,closed,selected,onSelect,onToggle,settings,matchRows,activeMatch}:{
  hunk:DiffHunk;file:DiffFile;closed:boolean;selected:boolean;
  onSelect:(id:string)=>void;onToggle:(id:string)=>void;settings:DiffSettings;
  matchRows:ReadonlySet<number>;activeMatch:number|null;
}){
  const href=currentSourceHref(file.path,hunk.newStart);
  return <GitSection id={hunk.id} depth={1} closed={closed} selected={selected}
    onSelect={onSelect} onToggle={onToggle}
    title={<><code>{hunk.header.split('@@').slice(0,3).join('@@')}</code>{hunk.section&&<span>{hunk.section}</span>}</>}
    subtitle={`${hunk.rows.length} lines`}
    actions={href&&<a className="history-section-link" href={href} title="Open this line in current source (not this historical revision)"
      onClick={event=>event.stopPropagation()}><NytrixIcon name="external"/><span>Current source</span></a>}>
    <HistoryDiffView file={file} hunk={hunk} settings={settings} matchRows={matchRows} activeMatch={activeMatch}/>
  </GitSection>;
}
function FileView({file,closed,selectedId,closedSections,onSelect,onToggle,settings,matches,activeMatch}:{
  file:DiffFile;closed:boolean;selectedId:string|null;closedSections:ReadonlySet<string>;
  onSelect:(id:string)=>void;onToggle:(id:string)=>void;settings:DiffSettings;
  matches:readonly PatchMatch[];activeMatch:PatchMatch|null;
}){
  const link=currentSourceHref(file.path);
  return <GitSection id={file.id} depth={0} closed={closed} selected={file.id===selectedId}
    onSelect={onSelect} onToggle={onToggle}
    title={<><NytrixIcon name="file"/><span className="history-file-name">{file.path}</span>
      {fileChangeKind(file)!=='modified'&&<span className="history-file-status">{fileChangeKind(file)}</span>}</>}
    subtitle={<span className="history-stat"><span className="history-stat__add">+{file.additions}</span>
      <span className="history-stat__remove">−{file.deletions}</span></span>}
    actions={link&&<a href={link} className="history-section-link" onClick={event=>event.stopPropagation()}
      title="Open the current version of this file"><NytrixIcon name="code"/><span>Source</span></a>}>
    {file.metadata.filter(line=>line.trim()).length>0&&<div className="history-file-metadata">
      {file.metadata.filter(line=>line.trim()).map((line,index)=><div key={index}>{line}</div>)}
    </div>}
    {file.hunks.map(hunk=><HunkView key={hunk.id} hunk={hunk} file={file}
      closed={closedSections.has(hunk.id)} selected={selectedId===hunk.id}
      onSelect={onSelect} onToggle={onToggle} settings={settings}
      matchRows={new Set(matches.filter(match=>match.sectionId===hunk.id).map(match=>match.rowIndex))}
      activeMatch={activeMatch?.sectionId===hunk.id?activeMatch.rowIndex:null}/>)}
    {file.binary&&<p className="history-binary">Binary patch: no text hunks available.</p>}
  </GitSection>;
}
export interface HistoryPatchProps {
  commit:Commit|null;selected:string|null;patch:PatchDocument|null;busy:boolean;error:string;
  closedSections:ReadonlySet<string>;activeSection:string|null;
  onSelectSection:(id:string)=>void;onToggle:(id:string)=>void;scrollRef:RefObject<HTMLElement|null>;
  onCopyHash:()=>void;onCopyLink:()=>void;onRefresh:()=>void;onClose:()=>void;onToggleLog:()=>void;
  onShowHelp:()=>void;onCollapseAll:()=>void;onExpandAll:()=>void;onActivate:()=>void;
  settings:DiffSettings;onSettings:(next:DiffSettings)=>void;onJump:(id:string)=>void;
  finding:boolean;findQuery:string;onFindQuery:(text:string)=>void;onFindNext:(direction:number)=>void;
  onFindClose:()=>void;onFindOpen:()=>void;findMatches:readonly PatchMatch[];findIndex:number;
  findInput:RefObject<HTMLInputElement|null>;
}
export function HistoryPatch({commit,selected,patch,busy,error,closedSections,activeSection,onSelectSection,onToggle,
  scrollRef,onCopyHash,onCopyLink,onRefresh,onClose,onToggleLog,onShowHelp,onCollapseAll,onExpandAll,onActivate,
  settings,onSettings,onJump,finding,findQuery,onFindQuery,onFindNext,onFindClose,onFindOpen,findMatches,findIndex,findInput}:HistoryPatchProps){
  const sections=useMemo(()=>patch?visibleSections(patch,closedSections):[],[patch,closedSections]);
  const collapsed=patch?sections.length<=patch.files.length:false;
  const activeMatch=findMatches[findIndex]||null;
  return <main className="history-patch" ref={scrollRef as RefObject<HTMLElement|null>}
    data-workspace-focus tabIndex={0} aria-label="Git commit and patch buffer"
    onPointerDownCapture={onActivate} onFocusCapture={onActivate}>
    {!selected&&<div className="history-welcome"><div className="history-welcome__emblem"><NytrixIcon name="git-branch"/></div>
      <span className="history-kicker">MONAD / LOCAL GIT</span>
      <h1>History you can <em>navigate.</em></h1>
      <p>A dedicated revision workspace: inspect file and line changes, compare before and after, navigate sections, and open another window beside your history.</p>
      <div className="history-welcome__keys"><span><kbd>n</kbd><kbd>p</kbd> sections</span><span><kbd>Tab</kbd> fold</span><span><kbd>u</kbd><kbd>s</kbd> diff layouts</span><span><kbd>C-x 3</kbd> split</span></div>
      <button type="button" onClick={onToggleLog}><NytrixIcon name="list"/> Browse commits</button>
    </div>}
    {selected&&<>
      <div className="history-patch__intro">
        <div className="history-patch__crumb"><button onClick={onToggleLog} type="button"><NytrixIcon name="history"/> Log</button>
          <NytrixIcon name="chevron"/><span>COMMIT</span><NytrixIcon name="chevron"/><code>{selected.slice(0,12)}</code></div>
        <div className="history-patch__heading"><div><div className="history-kicker">COMMITTED REVISION / READ ONLY</div>
          <h1>{commit?.subject||`Revision ${selected.slice(0,12)}`}</h1>
          <div className="history-patch__metadata"><span><NytrixIcon name="history"/> {commit?.date||'Local commit'}</span>
            {commit?.author&&<span><NytrixIcon name="book"/> {commit.author}</span>}
            <button type="button" onClick={onCopyHash} title="Copy full commit hash"><NytrixIcon name="copy"/>
              <code>{selected.slice(0,12)}</code></button></div></div>
          <div className="history-patch__quick-actions">
            <ReadingIconButton icon="link" label="Copy link to commit (c)" onClick={onCopyLink}/>
            <ReadingIconButton icon="search" label="Find inside this patch (F)" onClick={onFindOpen}/>
            <ReadingIconButton icon="history" label="Refresh patch (g)" onClick={onRefresh}/>
            <ReadingIconButton icon="key" label="History keymap (?)" onClick={onShowHelp}/>
            <ReadingIconButton icon="check" label="Close patch (q)" onClick={onClose}/>
          </div></div>
      </div>
      {busy&&<div className="history-patch-state" role="status"><span className="history-spinner"/>Loading committed patch…</div>}
      {error&&<div className="history-patch-state history-patch-state--error" role="alert"><NytrixIcon name="alert"/>{error}<button type="button" onClick={onRefresh}>Retry</button></div>}
      {patch&&<>
        <div className="history-review-strip">
          <div className="history-review-strip__overview"><span><NytrixIcon name="file"/>{patch.files.length} changed</span>
            <strong className="history-stat__add">+{patch.additions}</strong><strong className="history-stat__remove">−{patch.deletions}</strong>
            <span>{patch.hunkCount} hunks</span></div>
          <HistoryDiffControls settings={settings} onChange={onSettings}/>
        </div>
        <HistoryPatchFind open={finding} query={findQuery} onQuery={onFindQuery} matches={findMatches}
          current={findIndex} onNext={onFindNext} onClose={onFindClose} inputRef={findInput}/>
        {patch.truncated&&<div className="history-truncated" role="note"><NytrixIcon name="alert"/> This patch exceeds the server's bounded response. Use local Git for the complete diff.</div>}
        <div className="history-patch__sections">
          <HistoryFileIndex patch={patch} activeId={activeSection} onJump={onJump}/>
          <div className="history-patch__summary"><span>PATCH / {settings.layout.toUpperCase()}</span>
            <div className="history-patch__fold"><button type="button" onClick={onCollapseAll} disabled={collapsed}><NytrixIcon name="chevron"/>Fold all</button>
              <button type="button" onClick={onExpandAll}><NytrixIcon name="layers"/>Expand all</button></div></div>
          {patch.intro.filter(Boolean).length>0&&<details className="history-commit-meta"><summary><NytrixIcon name="list"/> Commit metadata & message</summary>
            <pre>{patch.intro.join('\n').trim()}</pre></details>}
          {patch.files.map(file=><FileView key={file.id} file={file}
            closed={closedSections.has(file.id)} selectedId={activeSection}
            closedSections={closedSections} onSelect={onSelectSection} onToggle={onToggle}
            settings={settings} matches={findMatches.filter(m=>file.hunks.some(h=>h.id===m.sectionId))} activeMatch={activeMatch}/>)}
          {!patch.files.length&&<div className="history-patch-state">No textual patch files in this revision.</div>}
        </div>
        <div className="history-patch__ending"><NytrixIcon name="check"/> End of patch · {patch.files.length} file sections</div>
      </>}
    </>}
  </main>;
}
