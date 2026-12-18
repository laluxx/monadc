import type { SourcePayload } from './source-api';

export interface SourceBuffer {path:string;kind:SourcePayload['kind'];text:string;initial:string;hash:string|null;
  url?:string;mime?:string;line:number;column:number;lastSaved:number;conflict:boolean;editable:boolean}
export interface SourceSession {tabs:string[];active:string|null;buffers:Record<string,SourceBuffer>}
export const emptySession:SourceSession={tabs:[],active:null,buffers:{}};
export const dirty=(buf:SourceBuffer)=>buf.kind==='text'&&buf.text!==buf.initial;
export function toBuffer(payload:SourcePayload):SourceBuffer{
 return {path:payload.path,kind:payload.kind,text:payload.content||'',initial:payload.content||'',hash:payload.sha256||null,
   url:payload.url,mime:payload.mime,line:1,column:1,lastSaved:payload.modified||0,conflict:false,editable:payload.editable};
}
export function openBuffer(state:SourceSession,buffer:SourceBuffer):SourceSession{
 return {...state,tabs:state.tabs.includes(buffer.path)?state.tabs:[...state.tabs,buffer.path],active:buffer.path,
   buffers:{...state.buffers,[buffer.path]:state.buffers[buffer.path]||buffer}};
}
export function updateBuffer(state:SourceSession,path:string,patch:Partial<SourceBuffer>):SourceSession{
 const old=state.buffers[path];if(!old)return state;
 return {...state,buffers:{...state.buffers,[path]:{...old,...patch}}};
}
export function closeBuffer(state:SourceSession,path:string):SourceSession{
 const tabs=state.tabs.filter(tab=>tab!==path), buffers={...state.buffers};delete buffers[path];
 const position=state.tabs.indexOf(path);
 return {tabs,buffers,active:state.active===path?(tabs[Math.min(position,tabs.length-1)]||null):state.active};
}
export function searchLines(text:string,query:string,caseSensitive=false):number[]{
 const needle=caseSensitive?query:query.toLocaleLowerCase();
 if(!needle)return [];
 const lines=text.split('\n'),result:number[]=[];
 for(let i=0;i<lines.length;i++)if((caseSensitive?lines[i]:lines[i]?.toLocaleLowerCase())?.includes(needle))result.push(i+1);
 return result;
}
export interface SymbolLocation {line:number;name:string;kind:string}
export function outlineFor(path:string,text:string):SymbolLocation[]{
 const result:SymbolLocation[]=[];
 const lines=text.split('\n');
 const monad=/^\s*(?:module|type|record|data|pattern|trait|effect|interface|namespace|def)\s+([^\s=:({]+)/;
 const fn=/^\s*([^\s|=]+(?:\s+[^=]+)?)\s*:\s*[^=]/;
 const heading=/^\s*(?:#{1,4}\s+|;{3}\s+|\*+\s+)(.+)$/;
 const js=/^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const)\s+([\w$]+)/;
 lines.forEach((line,index)=>{
   let match=path.endsWith('.mon')?line.match(monad):line.match(js);
   if(match){result.push({line:index+1,name:match[1]!.trim().slice(0,100),kind:'definition'});return;}
   match=line.match(heading);
   if(match){result.push({line:index+1,name:match[1]!.trim().slice(0,100),kind:'section'});return;}
   if(path.endsWith('.mon') && index>0 && line.includes(':') && !line.includes('=') && result.length<300){
     match=line.match(fn);if(match)result.push({line:index+1,name:match[1]!.trim().slice(0,100),kind:'signature'});
   }
 });
 return result.slice(0,350);
}
export function cursorPosition(text:string,index:number){
 const before=text.slice(0,index),line=before.split('\n');return {line:line.length,column:line[line.length-1]!.length+1};
}
export function locationFromSearch(search:string):{path:string|null;line:number;mode:'read'|'edit'}{
 const params=new URLSearchParams(search),path=projectPathOrNull(params.get('path'));
 const number=Number(params.get('line'));return {path,line:Number.isInteger(number)&&number>=1&&number<=1e7?number:1,
 mode:params.get('mode')==='edit'?'edit':'read'};
}
function projectPathOrNull(value:string|null){
 if(!value||value.length>1024||value.includes('..')||value.startsWith('/')||/[\\\x00-\x1f]/.test(value))return null;
 return value;
}
