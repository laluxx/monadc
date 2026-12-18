import {useEffect,useRef,useState,type RefObject} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';
import {ReadingField} from '../../components/reading/ReadingWorkspace';
import type {Commit,CommitFilters} from './history-api';

function CommitRow({commit,selected,onSelect}:{commit:Commit;selected:boolean;onSelect:(id:string)=>void}){
  return <li><button type="button" id={`git-commit-${commit.hash}`} className={`history-commit ${selected?'is-current':''}`}
    data-commit={commit.hash} aria-current={selected?'true':undefined}
    onClick={()=>onSelect(commit.hash)}>
    <span className="history-commit__marker" aria-hidden="true"/>
    <span className="history-commit__body"><strong>{commit.subject}</strong>
      <small><span>{commit.author}</span><time dateTime={commit.date}>{commit.date}</time></small></span>
    <code>{commit.short}</code>
  </button></li>;
}

export function HistoryLog({entries,total,hasMore,busy,error,selected,filters,onFilter,onSelect,onMore,
  searchRef,scrollRef,onEnter,embedded=false}:{
  entries:Commit[];total:number;hasMore:boolean;busy:boolean;error:string;selected:string|null;
  filters:CommitFilters;onFilter:(next:CommitFilters)=>void;onSelect:(hash:string)=>void;
  onMore:()=>void;searchRef:RefObject<HTMLInputElement|null>;scrollRef:RefObject<HTMLElement|null>;
  onEnter:()=>void;embedded?:boolean;
}){
  const [query,setQuery]=useState(filters.query);
  const [path,setPath]=useState(filters.path);
  const pathRef=useRef<HTMLInputElement|null>(null);
  useEffect(()=>{setQuery(filters.query);setPath(filters.path);},[filters.query,filters.path]);
  return <aside className="history-log" aria-label="Commit history" onFocusCapture={onEnter} onPointerDown={onEnter}>
    <div className="history-log__heading">
      <div className="history-kicker"><NytrixIcon name="git-branch"/> LOCAL GIT REPOSITORY</div>
      <h2>Commit log<span className="history-log__count">{total.toLocaleString()}</span></h2>
      <p>Inspect repository history, every patch and its source location.</p>
    </div>
    <form className="history-filters" role="search" onSubmit={event=>{event.preventDefault();onFilter({query:query.trim(),path:path.trim()});}}>
      <ReadingField id="history-search" inputRef={searchRef} value={query} onChange={setQuery}
        label="Search commit messages" placeholder="Search commits…"/>
      <div className="history-path-field"><NytrixIcon name="folder"/><label className="reading-sr-only" htmlFor="history-path">Filter commits by changed path</label>
        <input id="history-path" ref={pathRef} type="search" value={path} maxLength={300}
          placeholder="Filter source path…" onChange={event=>setPath(event.target.value)}/>
      </div>
      <div className="history-filters__actions"><button type="submit" className="history-apply">Apply filters <NytrixIcon name="search"/></button>
        {(filters.query||filters.path)&&<button type="button" onClick={()=>{setQuery('');setPath('');onFilter({query:'',path:''});}}>Reset</button>}</div>
    </form>
    <div className="history-log__subhead"><span>COMMITS</span><span>{busy?'LOADING':`${entries.length} OF ${total}`}</span></div>
    <div className="history-log__scroll" ref={scrollRef as RefObject<HTMLDivElement|null>} tabIndex={0} aria-label="Scrollable commit list">
      {error&&<div className="history-inline-error" role="alert"><NytrixIcon name="alert"/>{error}</div>}
      {!entries.length&&!busy&&!error&&<div className="history-log__empty"><NytrixIcon name="history"/>No matching commits. Try another query.</div>}
      <ol className="history-commit-list">{entries.map(commit=><CommitRow key={commit.hash} commit={commit}
        selected={commit.hash===selected} onSelect={onSelect}/>)}</ol>
      {hasMore&&<button className="history-load-more" type="button" onClick={onMore} disabled={busy}>
        {busy?'Loading history…':'Load more commits'}<NytrixIcon name="chevron"/></button>}
      {busy&&!entries.length&&<div className="history-skeleton" role="status">Reading local history…</div>}
    </div>
    {!embedded&&<div className="history-log__foot"><span><kbd>n</kbd><kbd>p</kbd> navigate</span><span><kbd>↵</kbd> inspect</span></div>}
  </aside>;
}
