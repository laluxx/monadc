/** Typed, bounded client for the authoritative GNU Info Python API.
 * A visual component never reads arbitrary local paths or parses raw file URLs.
 */
export interface InfoTarget { manual: string; node: string }
export interface InfoLink { start: number; end: number; kind?: string; label?: string; target: InfoTarget }
export interface InfoMenu { label?: string; title?: string; target: InfoTarget }
export interface InfoNode {
  manual: string; name: string; next: InfoTarget | null; prev: InfoTarget | null;
  up: InfoTarget | null; body: string; links: InfoLink[]; menu: InfoMenu[];
  position: number; total: number;
}
export interface InfoTOC { name: string; up: string | null; next: string | null; items: number }
export interface InfoDocument {
  node: InfoNode; title: string; toc: InfoTOC[];
  order_prev: string | null; order_next: string | null;
}
export interface InfoManual { id: string; title: string; nodes: number | null }
export interface InfoCatalog { manuals: InfoManual[]; count: number; has_dir: boolean }
export interface InfoHit { manual: string; node: string; title: string; snippet: string; offset: number }
export interface InfoResults { results: InfoHit[]; truncated: boolean }

export function validTarget(target: InfoTarget): boolean {
  return /^[\p{L}\p{N}_.+\-]{1,128}$/u.test(target.manual) &&
    typeof target.node === 'string' && target.node.length <= 512 && !target.node.includes('\0');
}
export function parseInfoLocation(search: string): InfoTarget {
  const query = new URLSearchParams(search);
  const candidate = {manual:query.get('manual') || 'dir', node:query.get('node') || 'Top'};
  return validTarget(candidate) ? candidate : {manual:'dir',node:'Top'};
}
export function infoHref(target: InfoTarget): string {
  const params = new URLSearchParams({manual:target.manual,node:target.node});
  // Preserve the iframe identity across client-side Info node navigation.
  if (typeof location !== 'undefined' && new URLSearchParams(location.search).get('monad_pane') === '1')
    params.set('monad_pane','1');
  return `info.html?${params}`;
}
async function getJSON<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path,{signal,headers:{Accept:'application/json'},cache:'no-store'});
  const payload = await response.json() as T & {error?:string};
  if (!response.ok) throw new Error(payload.error || `Info service: HTTP ${response.status}`);
  return payload;
}
export function loadInfoCatalog(signal?: AbortSignal): Promise<InfoCatalog> {
  return getJSON('/__api/info/manuals',signal);
}
export function loadInfoNode(target: InfoTarget, signal?: AbortSignal): Promise<InfoDocument> {
  if (!validTarget(target)) return Promise.reject(new Error('Invalid GNU Info location'));
  return getJSON(`/__api/info/node?${new URLSearchParams({manual:target.manual,node:target.node})}`,signal);
}
export function searchInfo(query: string, manual: string, scope: 'all'|'manual'|'index', signal?: AbortSignal): Promise<InfoResults> {
  const term = query.trim().slice(0,180);
  if (!term) return Promise.resolve({results:[],truncated:false});
  return getJSON(`/__api/info/search?${new URLSearchParams({q:term,manual:scope==='all'?'':manual,scope})}`,signal);
}
