/** Source APIs are authoritative: no direct file-system access from the UI.
 * Every write passes the initial SHA-256 so simultaneous external edits
 * produce a visible conflict rather than silently overwriting work.
 */
export type SourceKind='text'|'media'|'binary'|'large';
export interface SourceEntry {path:string;kind:SourceKind;size:number;modified:number;suffix:string}
export interface SourceCatalog { files:string[];entries:SourceEntry[] }
export interface SourcePayload {
 kind:SourceKind;path:string;content?:string;sha256?:string;editable:boolean;lines?:number;
 size:number;modified:number;mime?:string;url?:string;
}
export interface SourceReceipt {path:string;sha256:string;size:number;lines?:number}
export interface FormatReceipt {path:string;content:string;changed:boolean}
export interface DiffReceipt {path:string;added:number|null;removed:number|null;binary:boolean;baseline:string}
export class SourceApiError extends Error {constructor(message:string,readonly status:number){super(message);this.name='SourceApiError';}}
async function json<T>(url:string,options:RequestInit={}):Promise<T>{
 const response=await fetch(url,{cache:'no-store',credentials:'same-origin',...options});
 let body:unknown;
 try {body=await response.json();}catch{throw new SourceApiError(`Invalid server response (${response.status})`,response.status);}
 if(!response.ok){const detail=(body&&typeof body==='object'&&'error'in body)?String(body.error):`HTTP ${response.status}`;
   throw new SourceApiError(detail,response.status);}
 return body as T;
}
export function projectFilePath(path:string):string|null{
 const normal=path.replace(/^\/+/, '').trim();
 if(!normal||normal.length>1024||/[\0-\x1f\\]/.test(normal)||normal.split('/').some(x=>x==='..'||x==='.')||normal.startsWith('~'))return null;
 return normal;
}
export function sourceCatalog(signal?:AbortSignal){return json<SourceCatalog>('/__api/files',{signal});}
export function sourceFile(path:string,signal?:AbortSignal){
 const safe=projectFilePath(path);if(!safe)return Promise.reject(new Error('Invalid source path'));
 return json<SourcePayload>(`/__api/source?${new URLSearchParams({path:safe})}`,{signal});
}
function post<T>(endpoint:string,payload:object,signal?:AbortSignal){
 return json<T>(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal});
}
export function saveSource(path:string,content:string,sha256:string,signal?:AbortSignal){
 return post<SourceReceipt>('/__api/save',{path,content,sha256},signal);
}
export function formatSource(path:string,content:string,signal?:AbortSignal){
 return post<FormatReceipt>('/__api/format',{path,content},signal);
}
export function diffSource(path:string,original:string,current:string,signal?:AbortSignal){
 return post<DiffReceipt>('/__api/diff',{path,original,current},signal);
}
