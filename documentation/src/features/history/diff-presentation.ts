import type {DiffHunk,DiffRow,PatchDocument} from './diff-model';

/** Pure, bounded presentation algorithms; the canonical patch text remains
 * immutable, and none of these representations is used to construct Git commands. */
export type DiffLayout='unified'|'split';
export interface DiffSettings {
  layout:DiffLayout;
  wrap:boolean;
  intraline:boolean;
  whitespace:boolean;
  compact:boolean;
}
export const DEFAULT_DIFF_SETTINGS:DiffSettings={layout:'unified',wrap:false,intraline:true,whitespace:false,compact:false};
export type DiffSettingKey=keyof DiffSettings;
export function safeDiffSettings(input:unknown):DiffSettings {
  if(!input || typeof input!=='object')return {...DEFAULT_DIFF_SETTINGS};
  const value=input as Partial<Record<DiffSettingKey,unknown>>;
  return {
    layout:value.layout==='split'?'split':'unified',
    wrap:typeof value.wrap==='boolean'?value.wrap:false,
    intraline:typeof value.intraline==='boolean'?value.intraline:true,
    whitespace:typeof value.whitespace==='boolean'?value.whitespace:false,
    compact:typeof value.compact==='boolean'?value.compact:false,
  };
}
export interface ChangeSpan {text:string;changed:boolean}
const TOKENS=/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu;
function tokens(value:string):string[]{return value.match(TOKENS)||[];}
/** LCS-based inline word highlighting, capped to protect large generated lines.
 * If the line is extreme, use linear common-prefix/suffix fallback. */
export function changedSpans(before:string,after:string):[ChangeSpan[],ChangeSpan[]]{
  const a=tokens(before),b=tokens(after);
  let matchedA=new Set<number>(),matchedB=new Set<number>();
  if(a.length*b.length<=6000){
    const lcs=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
    for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)
      lcs[i]![j]=a[i]===b[j]?1+lcs[i+1]![j+1]!:Math.max(lcs[i+1]![j]!,lcs[i]![j+1]!);
    let i=0,j=0;
    while(i<a.length&&j<b.length){
      if(a[i]===b[j]){matchedA.add(i++);matchedB.add(j++);}
      else if(lcs[i+1]![j]!>=lcs[i]![j+1]!)i++;else j++;
    }
  }else{
    let start=0;while(start<Math.min(a.length,b.length)&&a[start]===b[start]){
      matchedA.add(start);matchedB.add(start);start++;
    }
    let ia=a.length-1,ib=b.length-1;
    while(ia>=start&&ib>=start&&a[ia]===b[ib]){matchedA.add(ia--);matchedB.add(ib--);}
  }
  const segments=(words:string[],matched:Set<number>):ChangeSpan[]=>{
    const result:ChangeSpan[]=[];
    words.forEach((word,index)=>{
      const changed=!matched.has(index);
      if(result.length&&result[result.length-1]!.changed===changed)result[result.length-1]!.text+=word;
      else result.push({text:word,changed});
    });
    return result;
  };
  return [segments(a,matchedA),segments(b,matchedB)];
}
export interface DiffDisplayLine {
  before:DiffRow|null;
  after:DiffRow|null;
  beforeIndex:number|null;
  afterIndex:number|null;
  beforeSpans?:ChangeSpan[];
  afterSpans?:ChangeSpan[];
  index:number;
}
/** Align contiguous deletion/addition blocks without losing row order or line
 * numbers; unchanged and metadata lines occupy both rails simultaneously. */
export function alignDiffRows(rows:readonly DiffRow[],intraline:boolean):DiffDisplayLine[]{
  const display:DiffDisplayLine[]=[];
  let index=0;
  for(let i=0;i<rows.length;){
    const row=rows[i]!;
    if(row.kind==='context'||row.kind==='meta'){
      display.push({before:row,after:row,beforeIndex:i,afterIndex:i,index:index++});i++;continue;
    }
    const before:{row:DiffRow;index:number}[]=[],after:{row:DiffRow;index:number}[]=[];
    while(i<rows.length&&(rows[i]!.kind==='deletion'||rows[i]!.kind==='addition')){
      const entry={row:rows[i]!,index:i};i++;
      (entry.row.kind==='deletion'?before:after).push(entry);
    }
    for(let j=0;j<Math.max(before.length,after.length);j++){
      const old=before[j]||null,newer=after[j]||null;
      const spans=old&&newer&&intraline?changedSpans(old.row.text.slice(1),newer.row.text.slice(1)):null;
      display.push({before:old?.row||null,after:newer?.row||null,
        beforeIndex:old?.index??null,afterIndex:newer?.index??null,index:index++,
        beforeSpans:spans?.[0],afterSpans:spans?.[1]});
    }
  }
  return display;
}
export interface PatchMatch {fileIndex:number;hunkIndex:number;rowIndex:number;sectionId:string;preview:string}
export function findPatchMatches(patch:PatchDocument|null,query:string,limit=1000):PatchMatch[]{
  if(!patch||!query.trim())return [];
  const needle=query.toLocaleLowerCase();const found:PatchMatch[]=[];
  for(let f=0;f<patch.files.length;f++){
    const file=patch.files[f]!;
    for(let h=0;h<file.hunks.length;h++){
      const hunk:DiffHunk=file.hunks[h]!;
      for(let r=0;r<hunk.rows.length;r++){
        const row=hunk.rows[r]!;
        if(row.text.toLocaleLowerCase().includes(needle)){
          found.push({fileIndex:f,hunkIndex:h,rowIndex:r,sectionId:hunk.id,preview:row.text.slice(0,160)});
          if(found.length>=limit)return found;
        }
      }
    }
  }
  return found;
}
export function lineId(file:string,hunk:string,row:number):string {
  return `history-row-${file.replace(/[^\w-]/g,'_')}-${hunk.replace(/[^\w-]/g,'_')}-${row}`;
}
