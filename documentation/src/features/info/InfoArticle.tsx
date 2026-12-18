import { useMemo, useRef, useState, useEffect, type RefObject } from 'react';
import { ReadingIconButton } from '../../components/reading/ReadingWorkspace';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import type { ReadingPreferences } from '../../components/reading/useReadingPreferences';
import { InfoText } from './InfoText';
import { estimateReadingMinutes } from './info-format';
import type { InfoDocument,InfoTarget } from './info-api';

interface InfoArticleProps {
  target:InfoTarget;data:InfoDocument|null;busy:boolean;error:string;
  navigate:(target:InfoTarget)=>void;follow:(key:'next'|'prev'|'up'|'top')=>void;
  back:()=>void;canBack:boolean;bookmarked:boolean;toggleBookmark:()=>void;
  openLibrary:()=>void;openContents:()=>void;openSearch:()=>void;openPreferences:()=>void;
  preferences:ReadingPreferences;scrollRef:RefObject<HTMLElement|null>;
}
function InfoContinuations({data,navigate}:{data:InfoDocument;navigate:(target:InfoTarget)=>void}){
  const entries=[
    {label:'PREVIOUS',title:data.node.prev?.node,target:data.node.prev,icon:'history' as const},
    {label:'CONTINUE',title:data.node.next?.node,target:data.node.next,icon:'chevron' as const},
  ].filter(item=>item.target);
  if(!entries.length)return null;
  return <nav className="info-continuations" aria-label="Continue through the manual">
    <span className="reading-eyebrow">THE READING PATH</span>
    <div>{entries.map(entry=><button type="button" key={entry.label}
      onClick={()=>entry.target&&navigate(entry.target)}><span className="info-continuations__meta">{entry.label}</span>
      <strong>{entry.title}</strong><NytrixIcon name={entry.icon}/></button>)}</div>
  </nav>;
}
function useShareLink(){
  const [copied,setCopied]=useState(false);
  const timer=useRef<number|null>(null);
  useEffect(()=>()=>{if(timer.current!==null)clearTimeout(timer.current);},[]);
  const copy=async()=>{
    try{await navigator.clipboard.writeText(location.href);setCopied(true);
      if(timer.current!==null)clearTimeout(timer.current);
      timer.current=window.setTimeout(()=>setCopied(false),1700);
    }catch{setCopied(false);}
  };
  return {copied,copy};
}
export function InfoArticle({target,data,busy,error,navigate,follow,back,canBack,bookmarked,toggleBookmark,
  openLibrary,openContents,openSearch,openPreferences,preferences,scrollRef}:InfoArticleProps){
  const [progress,setProgress]=useState(0);
  const {copied,copy}=useShareLink();
  const title=data?.node.name==='Top'?data.title:data?.node.name;
  const minutes=useMemo(()=>data?estimateReadingMinutes(data.node.body):0,[data]);
  useEffect(()=>{scrollRef.current?.scrollTo({top:0,behavior:'instant'});setProgress(0);},[target.manual,target.node,scrollRef]);
  const updateProgress=()=>{
    const element=scrollRef.current;if(!element)return;
    const available=element.scrollHeight-element.clientHeight;
    setProgress(available>0?Math.min(100,Math.round(100*element.scrollTop/available)):100);
  };
  const index=data?String(data.node.position+1).padStart(2,'0'):'—';
  const total=data?.node.total??0;
  return <main className={`info-article info-article--${preferences.font} info-article--${preferences.measure}`}
    id="info-react-article" tabIndex={0} ref={scrollRef} onScroll={updateProgress}
    style={{'--info-reading-size':`${preferences.size}px`} as React.CSSProperties}>
    <div className="info-article__progress" role="progressbar" aria-label="Node reading progress"
      aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
      <span style={{width:`${progress}%`}}/></div>
    <div className="info-article__inner">
      <div className="info-article__utility" role="toolbar" aria-label="Reading actions">
        <div className="info-article__breadcrumb">
          <ReadingIconButton icon="library" label="Browse installed manuals" onClick={openLibrary} className="info-article__browse"/>
          <span className="reading-eyebrow">REFERENCE /</span>
          <button type="button" title="Browse manual library" onClick={openLibrary}>{target.manual}</button>
          <NytrixIcon name="chevron"/><strong title={target.node}>{target.node}</strong>
        </div>
        <div className="info-article__actions">
          <ReadingIconButton icon="history" label="Back in reading history" onClick={back} disabled={!canBack} shortcut="l"/>
          <ReadingIconButton icon="search" label="Search GNU Info" onClick={openSearch} shortcut="/"/>
          <ReadingIconButton icon="list" label="Browse contents" onClick={openContents} shortcut="m" className="info-article__contents"/>
          <ReadingIconButton icon="gear" label="Reading appearance" onClick={openPreferences}/>
        </div>
      </div>
      {busy?<div className="info-article__loading" role="status"><span className="info-loading-symbol"/>
        <span className="reading-eyebrow">OPENING REFERENCE</span><p>Preparing the original Info node…</p></div>:
       error?<div className="info-article__error" role="alert"><NytrixIcon name="alert"/>
        <span className="reading-eyebrow">REFERENCE UNAVAILABLE</span><h1>We couldn't open this node.</h1>
        <p>{error}</p><button type="button" onClick={openLibrary}>Browse other manuals</button></div>:
       data?<article className="info-article__document">
        <div className="info-article__masthead">
          <span className="info-article__overline"><span className="info-article__overline-dot"/>{target.manual} / the original manual</span>
          <div className="info-article__chapter-count"><span>{index}</span><span className="info-article__chapter-total">/ {String(total).padStart(2,'0')}</span></div>
          <h1>{title}</h1>
          <p className="info-article__descriptor">{data.node.name==='Top'?'Introduction and manual overview':'A chapter in the local GNU Info reference.'}</p>
          <div className="info-article__metadata"><span><NytrixIcon name="book"/> {data.node.total} nodes in this manual</span>
            <span><NytrixIcon name="history"/> {minutes} min read</span><span className="info-article__metadata-divider"/>
            <button type="button" aria-pressed={bookmarked} onClick={toggleBookmark} title="Bookmark this node">
              <NytrixIcon name={bookmarked?'check':'file'}/>{bookmarked?'Saved':'Save'}</button>
            <button type="button" onClick={()=>void copy()} aria-label="Copy link to current node"><NytrixIcon name="link"/>{copied?'Copied':'Share'}</button>
          </div>
        </div>
        <InfoText node={data.node} onNavigate={navigate} hideTitle={title}/>
        <InfoContinuations data={data} navigate={navigate}/>
        <div className="info-article__end"><span aria-hidden="true">✦</span><span>END OF NODE · {index} / {String(total).padStart(2,'0')}</span></div>
      </article>:null}
      <div className="info-article__footer-nav" role="navigation" aria-label="GNU Info node navigation">
        <button type="button" onClick={()=>follow('prev')} disabled={!data?.node.prev} title="Previous node (p)">
          <NytrixIcon name="history"/> Previous</button>
        <button type="button" onClick={()=>follow('up')} disabled={!data?.node.up} title="Parent node (u)"><NytrixIcon name="layers"/> Up</button>
        <button type="button" onClick={()=>follow('next')} disabled={!data?.node.next} title="Next node (n)">Next <NytrixIcon name="chevron"/></button>
      </div>
    </div>
  </main>;
}
