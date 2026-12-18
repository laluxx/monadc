import type { InfoLink } from './info-api';

/** Conservative structural interpretation of GNU Info's text presentation.
 * The backend remains the source of truth for links and node relationships;
 * neither the parser nor the React renderer constructs HTML from manual text.
 * Absolute offsets are never rewritten, even when prose is reflowed. */
export interface InfoLine { text:string;start:number;end:number;index:number }
export type InfoBlockKind='heading'|'paragraph'|'menu'|'list'|'code'|'table'|'definition'|'rule';
export interface InfoBlock { kind:InfoBlockKind;lines:InfoLine[];start:number;level?:2|3 }
const UNDERLINE=/^\s*([=*-])\1{3,}\s*$/;
const MENU=/^\s*\*\s+(?!Menu\s*:)([^\n]+?)(?:::|:\s+\()/;
const BULLET=/^\s*(?:[-•+]\s+|\d+[.)]\s+)/;
const INDENT=/^(?:\t| {4,})\S/;
const DESCRIPTION=/^\s*(?:[‘'`](?:[^’'`]{1,32})[’'`]|--\s+(?:Function|Variable|Macro|Command|Option):\s*\S+)/;
const COLUMNS=/\S\s{3,}\S\s{3,}\S/;

export function splitInfoLines(body:string):InfoLine[]{
  let start=0;
  return body.split('\n').map((text,index)=>{
    const line={text,start,end:start+text.length,index};start+=text.length+1;return line;
  });
}

/** Keep links bounded to their exact authored characters, never to generated
 * punctuation. Malformed and overlapping offsets are deliberately ignored. */
export function infoLinkIntervals(line:InfoLine,links:readonly InfoLink[]):InfoLink[]{
  let cursor=line.start;
  return links.filter(link=>Number.isSafeInteger(link.start)&&Number.isSafeInteger(link.end)&&
    link.start>=line.start&&link.end<=line.end&&link.end>link.start&&
    link.target&&typeof link.target.manual==='string'&&typeof link.target.node==='string')
    .sort((a,b)=>a.start-b.start||a.end-b.end)
    .filter(link=>{if(link.start<cursor)return false;cursor=link.end;return true;});
}
function kind(line:InfoLine,withinMenu:boolean):InfoBlockKind{
  const text=line.text;
  if(MENU.test(text) && withinMenu)return 'menu';
  if(BULLET.test(text))return 'list';
  if(DESCRIPTION.test(text))return 'definition';
  if(COLUMNS.test(text)||/^\s*\+[-+]{5,}\+/.test(text))return 'table';
  if(INDENT.test(text))return 'code';
  return 'paragraph';
}
function isHeading(lines:InfoLine[],index:number):2|3|undefined{
  const line=lines[index],under=lines[index+1];
  if(!line||!under||!line.text.trim()||line.text.length>120)return undefined;
  const match=UNDERLINE.exec(under.text);
  if(!match)return undefined;
  return match[1]==='='||match[1]==='*'?2:3;
}
/** Group wrapped prose, preserve preformatted text, recognize real underlined
 * Texinfo headings, menus and compact keyboard definition lists. The model is
 * independent of React and is reusable in previews, search snippets and export. */
export function parseInfoBlocks(body:string):InfoBlock[]{
  const lines=splitInfoLines(body);
  const blocks:InfoBlock[]=[];
  let i=0,withinMenu=false;
  const push=(blockKind:InfoBlockKind,bodyLines:InfoLine[],level?:2|3)=>{
    if(bodyLines.length)blocks.push({kind:blockKind,lines:bodyLines,start:bodyLines[0]!.start,level});
  };
  while(i<lines.length){
    const line=lines[i]!;
    if(!line.text.trim()){i++;continue;}
    const heading=isHeading(lines,i);
    if(heading){push('heading',[line],heading);i+=2;withinMenu=false;continue;}
    if(/^\s*\*\s*Menu\s*:\s*$/i.test(line.text)){
      push('heading',[{...line,text:'In this chapter'}],3);i++;withinMenu=true;continue;
    }
    if(UNDERLINE.test(line.text)){push('rule',[line]);i++;continue;}
    const category=kind(line,withinMenu);
    const current:InfoLine[]=[line];i++;
    if(category==='menu' || category==='list'){
      while(i<lines.length){
        const next=lines[i]!;
        if(!next.text.trim()||isHeading(lines,i)||kind(next,withinMenu)===category)break;
        if(/^\s{3,}\S/.test(next.text)){current.push(next);i++;continue;}
        break;
      }
    } else if(category==='definition') {
      // GNU Info often presents command keys and their explanations as a
      // hanging definition pair. Keep the indentation and text association.
      while(i<lines.length && /^\s{4,}\S/.test(lines[i]!.text)){
        current.push(lines[i]!);i++;
      }
    } else if(category==='paragraph'||category==='code'||category==='table') {
      while(i<lines.length && lines[i]!.text.trim() && !isHeading(lines,i) &&
        !/^\s*\*\s*Menu\s*:\s*$/i.test(lines[i]!.text) &&
        kind(lines[i]!,withinMenu)===category){
        current.push(lines[i]!);i++;
      }
    }
    push(category,current);
    if(category!=='menu'&&category!=='code'&&category!=='paragraph')withinMenu=false;
    if(category==='paragraph'&&!/^\s{2,}/.test(line.text))withinMenu=false;
  }
  return blocks;
}
export function estimateReadingMinutes(body:string):number{
  const words=body.trim().split(/\s+/).filter(Boolean).length;
  return Math.max(1,Math.ceil(words/210));
}
