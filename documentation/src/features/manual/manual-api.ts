/** The Mark URL remains stable whether pages are compiled or editable starters. */
export const MANUAL_ROOT='/documentation/reference/mark/';
export const DEFAULT_PAGE='index.html';
export type ManualOrigin='agda-draft'|'local-draft'|'monad-native'|'generated';
export interface ManualPage {path:string;title:string;group:string;origin?:ManualOrigin}
export interface ManualCatalog {manual:'mark';source:'mark'|'starter'|'combined';pages:ManualPage[];count:number;editable:boolean;imported_pages?:number;reference_pages?:number;generated_pages?:number;content_parity?:boolean;draft_pages?:number}
export interface ManualResult {path:string;title:string;section:string;anchor:string;snippet:string}
export interface ManualSearch {results:ManualResult[];matched_pages:number;pages:number;scope:string}

export function normalizeManualPath(value:unknown):string|null {
  if(typeof value!=='string'||!value||value.includes('\\')||value.includes('\0'))return null;
  let text=value.trim();
  if(text.startsWith(MANUAL_ROOT))text=text.slice(MANUAL_ROOT.length);
  if(text.startsWith('mark/'))text=text.slice(5);
  if(text==='mark'||text==='')return DEFAULT_PAGE;
  if(text.startsWith('/')||text.includes('?')||text.includes('#'))return null;
  try{text=decodeURIComponent(text);}catch{return null;}
  if(text.split('/').some(segment=>!segment||segment==='.'||segment==='..'||segment.startsWith('.')))return null;
  return /^[\p{L}\p{N}_/-]+\.html$/u.test(text)?text:null;
}
export function initialManualTarget():{path:string;anchor:string} {
  const params=new URLSearchParams(location.search);
  return {path:normalizeManualPath(params.get('manual')||DEFAULT_PAGE)||DEFAULT_PAGE,
    anchor:decodeURIComponent(location.hash.slice(1))};
}
export function readerHref(path:string,anchor=''):string {
  const clean=normalizeManualPath(path)||DEFAULT_PAGE;
  return `reader.html?manual=${encodeURIComponent('mark/'+clean)}${anchor?'#'+encodeURIComponent(anchor):''}`;
}
export function rawHref(path:string):string {
  const normalized=normalizeManualPath(path)||DEFAULT_PAGE;
  return MANUAL_ROOT+normalized.split('/').map(encodeURIComponent).join('/')+'?__manual_raw=1';
}
export async function fetchCatalog(signal?:AbortSignal):Promise<ManualCatalog> {
  const result=await fetch('/__api/manual/catalog',{signal,cache:'no-store'});
  if(!result.ok)throw new Error(`Manual catalog unavailable (HTTP ${result.status})`);
  const payload=await result.json() as ManualCatalog;
  if(!Array.isArray(payload.pages))throw new Error('Invalid manual catalog');
  return {...payload,pages:payload.pages.filter(page=>normalizeManualPath(page.path)===page.path)};
}
export async function fetchPage(path:string,signal?:AbortSignal):Promise<string> {
  if(!normalizeManualPath(path))throw new Error('Invalid manual page');
  const response=await fetch(rawHref(path),{signal,cache:'no-store'});
  if(!response.ok)throw new Error(`Page unavailable (HTTP ${response.status})`);
  return response.text();
}
export async function searchPages(query:string,scope:string,signal?:AbortSignal):Promise<ManualSearch>{
  const params=new URLSearchParams({q:query.slice(0,180),manual:'mark'});
  if(scope)params.set('scope',scope);
  const response=await fetch(`/__api/manual-search?${params}`,{signal,cache:'no-store'});
  if(!response.ok)throw new Error(`Search unavailable (HTTP ${response.status})`);
  return response.json() as Promise<ManualSearch>;
}
