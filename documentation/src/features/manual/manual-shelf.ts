import {normalizeManualPath} from './manual-api';

export interface ManualVisit {path:string;date:number;progress:number}
export interface ManualShelf {version:1;saved:string[];recent:ManualVisit[]}
const STORAGE_KEY='monad:manual:shelf:v1';
const EMPTY:ManualShelf={version:1,saved:[],recent:[]};
const RECENT_LIMIT=24;
export function normalizeShelf(raw:unknown):ManualShelf {
 if(!raw||typeof raw!=='object')return {...EMPTY,saved:[],recent:[]};
 const item=raw as Record<string,unknown>;
 const saved=Array.isArray(item.saved)?item.saved.filter((value):value is string=>
  typeof value==='string'&&normalizeManualPath(value)===value).slice(0,100):[];
 const recent=Array.isArray(item.recent)?item.recent.filter((value):value is ManualVisit=>{
  if(!value||typeof value!=='object')return false;
  const visit=value as Record<string,unknown>;
  return typeof visit.path==='string'&&normalizeManualPath(visit.path)===visit.path;
 }).slice(0,RECENT_LIMIT).map(v=>({path:v.path,date:Number.isFinite(v.date)?v.date:0,
  progress:Number.isFinite(v.progress)?Math.max(0,Math.min(100,v.progress)):0})):[];
 return {version:1,saved:Array.from(new Set(saved)),recent};
}
export function readManualShelf():ManualShelf {
 try{return normalizeShelf(JSON.parse(localStorage.getItem(STORAGE_KEY)||'null'));}
 catch{return normalizeShelf(null);}
}
export function writeManualShelf(shelf:ManualShelf):void {
 try{localStorage.setItem(STORAGE_KEY,JSON.stringify(shelf));}catch{/* Optional local storage. */}
}
export function toggleSaved(shelf:ManualShelf,path:string):ManualShelf {
 if(!normalizeManualPath(path))return shelf;
 const exists=shelf.saved.includes(path);
 return {...shelf,saved:exists?shelf.saved.filter(v=>v!==path):[path,...shelf.saved]};
}
export function visitManual(shelf:ManualShelf,path:string,date=Date.now()):ManualShelf {
 if(!normalizeManualPath(path))return shelf;
 const previous=shelf.recent.find(v=>v.path===path);
 const visit:ManualVisit={path,date,progress:previous?.progress??0};
 return {...shelf,recent:[visit,...shelf.recent.filter(v=>v.path!==path)].slice(0,RECENT_LIMIT)};
}
export function updateManualProgress(shelf:ManualShelf,path:string,progress:number):ManualShelf {
 if(!normalizeManualPath(path)||!Number.isFinite(progress))return shelf;
 const rounded=Math.max(0,Math.min(100,Math.round(progress)));
 const current=shelf.recent.find(v=>v.path===path);
 if(!current||current.progress===rounded)return shelf;
 return {...shelf,recent:shelf.recent.map(v=>v.path===path?{...v,progress:rounded}:v)};
}
