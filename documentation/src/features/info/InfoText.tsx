import { Fragment, useMemo } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { infoHref, validTarget, type InfoLink, type InfoNode, type InfoTarget } from './info-api';
import { parseInfoBlocks, splitInfoLines, infoLinkIntervals, type InfoLine, type InfoBlock } from './info-format';
export { parseInfoBlocks, splitInfoLines, infoLinkIntervals } from './info-format';

interface InfoTextProps { node:InfoNode;onNavigate:(target:InfoTarget)=>void;hideTitle?:string }

/** Links remain native anchors: middle-click/new-tab/copy address work.
 * Only unmodified primary clicks are handled by the reader's history model. */
/** Typographic marks are converted into semantic inline nodes without ever
 * using HTML strings. GNU Info's curly quotes conventionally indicate code,
 * while _emphasis_ is used by older makeinfo releases. */
function DecoratedText({text}:{text:string}){
  const expression=/(‘[^’\n]{1,100}’|`[^'\n]{1,100}'|_[^_\s][^_\n]{0,90}_)/g;
  const nodes:React.ReactNode[]=[];
  let cursor=0;let match:RegExpExecArray|null;
  while((match=expression.exec(text))!==null){
    if(match.index>cursor)nodes.push(text.slice(cursor,match.index));
    const value=match[0];
    if(value.startsWith('_'))nodes.push(<em key={match.index}>{value.slice(1,-1)}</em>);
    else nodes.push(<code key={match.index} className="info-inline-code">{value.slice(1,-1)}</code>);
    cursor=match.index+value.length;
  }
  if(cursor<text.length)nodes.push(text.slice(cursor));
  return <>{nodes}</>;
}
function InlineInfo({line,links,onNavigate,decorate=true}:{line:InfoLine;links:readonly InfoLink[];
  onNavigate:(target:InfoTarget)=>void;decorate?:boolean}){
  const intervals=infoLinkIntervals(line,links);
  let cursor=line.start;
  const segments:React.ReactNode[]=[];
  for(const link of intervals){
    if(!validTarget(link.target)||link.start<cursor)continue;
    if(link.start>cursor){const text=line.text.slice(cursor-line.start,link.start-line.start);segments.push(decorate?<DecoratedText text={text}/>:text);}
    const text=line.text.slice(link.start-line.start,link.end-line.start);
    segments.push(<a key={`${link.start}-${link.end}`} className="info-reference" href={infoHref(link.target)}
      title={`(${link.target.manual})${link.target.node}`} onClick={event=>{
        if(event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
        event.preventDefault();onNavigate(link.target);
      }}>{text}<span className="reading-sr-only"> — open {link.target.node}</span></a>);
    cursor=link.end;
  }
  if(cursor<line.end){const text=line.text.slice(cursor-line.start);segments.push(decorate?<DecoratedText text={text}/>:text);}
  return <>{segments}</>;
}

function Lines({lines,links,onNavigate,separator=' ',decorate=true}: {
  lines:InfoLine[];links:readonly InfoLink[];onNavigate:(target:InfoTarget)=>void;separator?:string;decorate?:boolean;
}){
  return <>{lines.map((line,index)=><Fragment key={line.start}>
    {index>0?separator:null}<InlineInfo line={line} links={links} onNavigate={onNavigate} decorate={decorate}/>
  </Fragment>)}</>;
}

function MenuEntry({block,links,onNavigate}:{block:InfoBlock;links:readonly InfoLink[];onNavigate:(target:InfoTarget)=>void}){
  const first=block.lines[0]!;
  const link=infoLinkIntervals(first,links).find(item=>item.kind==='menu'&&validTarget(item.target));
  const description=link?first.text.slice(link.end-first.start).replace(/^\s*::?\s*/,'').trim():'';
  if(!link)return <div className="info-menu-entry info-menu-entry--text"><Lines lines={block.lines} links={links} onNavigate={onNavigate}/></div>;
  return <a className="info-menu-entry" href={infoHref(link.target)} onClick={event=>{
    if(event.button!==0||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
    event.preventDefault();onNavigate(link.target);
  }}>
    <span className="info-menu-entry__icon"><NytrixIcon name="file"/></span>
    <span className="info-menu-entry__content"><strong>{first.text.slice(link.start-first.start,link.end-first.start)}</strong>
      {description&&<small>{description}</small>}
      {block.lines.length>1&&<small>{block.lines.slice(1).map(item=>item.text.trim()).join(' ')}</small>}
    </span><NytrixIcon name="chevron"/>
  </a>;
}
function InfoBlockView({block,links,onNavigate}:{block:InfoBlock;links:readonly InfoLink[];onNavigate:(target:InfoTarget)=>void}){
  const content=<Lines lines={block.lines} links={links} onNavigate={onNavigate}/>;
  switch(block.kind){
    case 'heading':return block.level===2?<h2 id={`info-heading-${block.start}`} className="info-content-heading">{content}</h2>:
      <h3 id={`info-heading-${block.start}`} className="info-content-subheading">{content}</h3>;
    case 'paragraph':return <p className="info-paragraph">{content}</p>;
    case 'rule':return <hr className="info-content-rule"/>;
    case 'code':case 'table':return <div className="info-preformatted" role="region" aria-label={block.kind==='table'?'Preformatted table':'Preformatted source'} tabIndex={0}>
      <div className="info-preformatted__label"><NytrixIcon name={block.kind==='table'?'layers':'code'}/>{block.kind==='table'?'TABLE':'EXAMPLE'}</div>
      <pre><code><Lines lines={block.lines} links={links} onNavigate={onNavigate} separator={'\n'} decorate={false}/></code></pre>
    </div>;
    case 'menu':return <MenuEntry block={block} links={links} onNavigate={onNavigate}/>;
    case 'list':return <div className="info-list-row"><span aria-hidden="true" className="info-list-row__marker">•</span>
      <div><Lines lines={block.lines} links={links} onNavigate={onNavigate}/></div></div>;
    case 'definition':return <div className="info-definition"><strong><InlineInfo line={block.lines[0]!} links={links} onNavigate={onNavigate}/></strong>
      {block.lines.length>1&&<span><Lines lines={block.lines.slice(1)} links={links} onNavigate={onNavigate}/></span>}</div>;
  }
}
/** Structure without markdown conversion, HTML injection or lossy link offsets.
 * Large manuals are parsed once per node; individual blocks use semantic DOM. */
export function InfoText({node,onNavigate,hideTitle}:InfoTextProps){
  const blocks=useMemo(()=>parseInfoBlocks(node.body),[node.body]);
  const blockLinks=useMemo(()=>{
    const sorted=node.links.filter(link=>validTarget(link.target)).sort((a,b)=>a.start-b.start);
    const result=new Map<number,InfoLink[]>();let cursor=0;
    for(const block of blocks){
      const first=block.lines[0]?.start??0,last=block.lines[block.lines.length-1]?.end??first;
      while(cursor<sorted.length&&sorted[cursor]!.start<first)cursor++;
      const matches:InfoLink[]=[];
      while(cursor<sorted.length&&sorted[cursor]!.start<=last){
        const link=sorted[cursor++]!;if(link.end<=last)matches.push(link);
      }
      result.set(block.start,matches);
    }
    return result;
  },[blocks,node.links]);
  const visible=useMemo(()=>{
    if(!hideTitle)return blocks;
    const normalized=(value:string)=>value.trim().replace(/^\d+(?:\.\d+)*\s+/,'').toLocaleLowerCase();
    const first=blocks[0];
    return first?.kind==='heading'&&normalized(first.lines[0]?.text||'')===normalized(hideTitle)?blocks.slice(1):blocks;
  },[blocks,hideTitle]);
  return <div className="info-content" role="document" aria-label={`Text of ${node.name}`}>
    {visible.map(block=><InfoBlockView key={`${block.kind}-${block.start}`} block={block}
      links={blockLinks.get(block.start)||[]} onNavigate={onNavigate}/>)}
  </div>;
}
