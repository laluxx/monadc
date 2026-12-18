/** Monad workspace model. Exactly two independent browser surfaces.
 * No page owns the C-x commands: readers, editors and community pages use
 * the same controller and the same predictable split/selection semantics.
 */
export type SplitAxis = 'horizontal' | 'vertical';
export type PaneIndex = 0 | 1;
export interface WorkspaceState {
  axis: SplitAxis | null;
  active: PaneIndex;
  secondaryHref: string | null;
}
export const SINGLE_PANE: Readonly<WorkspaceState> = Object.freeze({
  axis: null, active: 0, secondaryHref: null,
});
export const EMBEDDED_FLAG = 'monad_pane';

export function cleanPaneHref(href: string, base = 'http://localhost/documentation/index.html'): string {
  const url = new URL(href, base);
  url.searchParams.delete(EMBEDDED_FLAG);
  return `${url.pathname}${url.search}${url.hash}`;
}
export function embeddedHref(href: string, base = 'http://localhost/documentation/index.html'): string {
  const url = new URL(href, base);
  url.searchParams.set(EMBEDDED_FLAG, '1');
  return `${url.pathname}${url.search}${url.hash}`;
}
export function splitWorkspace(state: WorkspaceState, axis: SplitAxis, currentHref: string): WorkspaceState {
  // Splitting an existing frame changes its direction; it does not create
  // a hidden third pane or destroy the other pane's page and cursor.
  if (state.secondaryHref) return { ...state, axis };
  return { axis, active: 0, secondaryHref: cleanPaneHref(currentHref) };
}
export function otherWorkspacePane(state: WorkspaceState): WorkspaceState {
  return state.secondaryHref ? { ...state, active: state.active === 0 ? 1 : 0 } : state;
}
export function onlyWorkspacePane(state: WorkspaceState): WorkspaceState {
  return { axis: null, active: 0, secondaryHref: null };
}
export function validateWorkspaceState(value: unknown): WorkspaceState {
  if (!value || typeof value !== 'object') return { ...SINGLE_PANE };
  const candidate = value as Partial<WorkspaceState>;
  if (!candidate.secondaryHref || typeof candidate.secondaryHref !== 'string' ||
      !['horizontal','vertical'].includes(candidate.axis || '')) return { ...SINGLE_PANE };
  // Persistent data is untrusted: only same-origin documentation paths may
  // become iframe destinations; never accept script, data or remote URLs.
  if (!/^\/documentation\/(?!\/)[^\u0000-\u001f]*$/i.test(candidate.secondaryHref))
    return { ...SINGLE_PANE };
  return {axis: candidate.axis as SplitAxis, secondaryHref: candidate.secondaryHref,
    active: candidate.active === 1 ? 1 : 0};
}
