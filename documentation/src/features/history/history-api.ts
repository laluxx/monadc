/** Read-only Git history transport. All repository access stays in serve.py.
 * No client-side Git invocation and no repository-mutating API surface. */
export interface Commit {
  hash: string;
  short: string;
  date: string;
  author: string;
  subject: string;
}
export interface CommitPage {
  commits: Commit[];
  offset: number;
  limit: number;
  total: number;
  hasMore: boolean;
}
export interface CommitFilters { query: string; path: string }
export const GIT_HASH = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/i;

async function errorMessage(response: Response): Promise<string> {
  const text = await response.text();
  try { const result = JSON.parse(text) as {error?:string};return result.error || text; }
  catch { return text || `Git service returned HTTP ${response.status}`; }
}
export async function listCommits(filters: CommitFilters, offset=0, signal?:AbortSignal):Promise<CommitPage> {
  const query = filters.query.trim().slice(0,120);
  const path = filters.path.trim().slice(0,300);
  if (path.startsWith('/') || path.includes('\\') || path.split('/').includes('..') || path.includes('\0'))
    throw new Error('Enter a repository-relative path without parent directories.');
  const params=new URLSearchParams({offset:String(offset),limit:'32'});
  if(query)params.set('q',query);
  if(path)params.set('path',path);
  const response=await fetch(`/__api/commits?${params}`,{signal,cache:'no-store'});
  if(!response.ok)throw new Error(await errorMessage(response));
  const payload=await response.json() as CommitPage;
  if(!Array.isArray(payload.commits)||!Number.isSafeInteger(payload.total) || typeof payload.hasMore!=='boolean')
    throw new Error('The Git history response is malformed.');
  return {...payload,commits:payload.commits.filter(item=>item&&GIT_HASH.test(item.hash))};
}
export async function readPatch(hash:string,signal?:AbortSignal):Promise<string> {
  if(!GIT_HASH.test(hash))throw new Error('A full Git commit hash is required.');
  const response=await fetch(`/__api/commit-diff?id=${encodeURIComponent(hash)}`,
    {signal,cache:'no-store',headers:{Accept:'text/plain'}});
  if(!response.ok)throw new Error(await errorMessage(response));
  return response.text();
}
export function historyHref(hash:string, file?:string, hunk?:number):string {
  const params=new URLSearchParams();
  if(GIT_HASH.test(hash))params.set('commit',hash);
  if(file)params.set('file',file);
  if(hunk!==undefined && hunk>=0)params.set('hunk',String(hunk));
  if(typeof location!=='undefined'&&new URLSearchParams(location.search).get('monad_pane')==='1')
    params.set('monad_pane','1');
  return `history.html${params.size?'?'+params:''}`;
}
export function currentSourceHref(path:string,line=1):string|null {
  if(!path || path.startsWith('/') || path.includes('\\') || path.split('/').includes('..') || path.includes('\0'))return null;
  const params=new URLSearchParams({path,line:String(Math.max(1,line)),mode:'read'});
  if(typeof location!=='undefined'&&new URLSearchParams(location.search).get('monad_pane')==='1')
    params.set('monad_pane','1');
  return `source.html?${params}`;
}
