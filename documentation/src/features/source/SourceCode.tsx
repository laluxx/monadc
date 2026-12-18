import { memo, useMemo } from 'react';

// A bounded, no-innerHTML highlighter. React escapes every token, including
// source containing HTML, so previewing files cannot execute arbitrary code.
const TOKEN=/((?:\/\/|\| |# ).*$|\b(?:module|import|where|let|in|type|data|record|pattern|interface|effect|case|of|if|then|else|return|const|function|export|async|await|class|def|for|while|match|with|public|private)\b|\b\d+(?:\.\d+)?\b|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\b[A-Z][\w]*\b|(?:→|⇒|∀|∃|λ|Σ|Π|⊢|≡|≤|≥|∧|∨|¬|:=|->|=>))/gm;
export function highlightLine(line:string){
 const tokens:React.ReactNode[]=[];let start=0;TOKEN.lastIndex=0;let match:RegExpExecArray|null;
 while((match=TOKEN.exec(line))){
   if(match.index>start)tokens.push(line.slice(start,match.index));
   const value=match[0];let kind='operator';
   if(/^(\/\/|\| |# )/.test(value))kind='comment';
   else if(/^["']/.test(value))kind='string';
   else if(/^\d/.test(value))kind='number';
   else if(/^[A-Z]/.test(value))kind='type';
   else if(/^[a-z]/.test(value))kind='keyword';
   tokens.push(<span key={`${match.index}-${tokens.length}`} className={`source-token source-token--${kind}`}>{value}</span>);
   start=match.index+value.length;
 }
 if(start<line.length)tokens.push(line.slice(start));
 return tokens;
}
/** Read mode is selectable, accessible, and line-addressable. Overlong source
 * windows are bounded; navigation moves the visible window instead of mounting
 * thousands of syntax-highlighted DOM rows in a single render. */
export const SourceCode=memo(function SourceCode({text,line,onLine}:{text:string;line:number;onLine:(line:number)=>void}){
 const lines=useMemo(()=>text.split('\n'),[text]);
 const PAGE=900;
 const start=lines.length<=PAGE?0:Math.max(0,Math.min(lines.length-PAGE,line-180));
 const chunk=lines.slice(start,start+PAGE);
 return <div className="source-code-scroll" role="region" aria-label="Source text preview" tabIndex={0}>
   {start>0&&<button className="source-code-more" onClick={()=>onLine(Math.max(1,start-200))}>↑ Earlier lines · {start} hidden</button>}
   <div className="source-code-lines">
     {chunk.map((value,index)=>{const current=start+index+1;return <div key={current} className={`source-code-line ${line===current?'source-code-line--active':''}`} id={`src-line-${current}`}>
       <button type="button" tabIndex={-1} className="source-line-number" title={`Line ${current}`} onClick={()=>onLine(current)} aria-label={`Go to line ${current}`}>{current}</button>
       <code>{highlightLine(value)}{!value&&' '}</code>
     </div>;})}
   </div>
   {start+PAGE<lines.length&&<button className="source-code-more" onClick={()=>onLine(Math.min(lines.length,start+PAGE+100))}>↓ More lines · {lines.length-start-PAGE} hidden</button>}
 </div>;
});
