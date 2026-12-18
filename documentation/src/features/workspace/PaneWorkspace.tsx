import { useCallback, useEffect, useRef, useState } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import {
  cleanPaneHref, embeddedHref, otherWorkspacePane, onlyWorkspacePane,
  splitWorkspace, validateWorkspaceState, type WorkspaceState, type SplitAxis,
} from '../../systems/workspace/pane-model';
import './pane-workspace.css';

const STORAGE = 'monad.workspaces.two-pane.v1';
const CHANNEL = 'monad:workspace';
type Operation = 'split-horizontal' | 'split-vertical' | 'other' | 'only';
interface PaneMessage { channel: string; operation?: Operation; href?: string; kind: 'operation' | 'location'; }

function readState(): WorkspaceState {
  try { return validateWorkspaceState(JSON.parse(sessionStorage.getItem(STORAGE) || 'null')); }
  catch { return {axis:null,active:0,secondaryHref:null}; }
}
function editable(target: EventTarget | null): boolean {
  return target instanceof Element && Boolean(target.closest(
    'input,textarea,select,[contenteditable],[role="textbox"],.cm-editor,.monaco-editor'));
}
function commandAllowed(event: KeyboardEvent): boolean {
  return !event.isComposing && !event.defaultPrevented && !editable(event.target) &&
    !document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]');
}

/** Keyboard dispatcher is mounted on ALL pages, including secondary iframes.
 * Capture is on window (before per-reader document keymaps). Text editing and
 * modal dialogs remain sovereign. C-x prefixes never leak into inputs.
 */
export function useWorkspaceKeyboard(run: (operation: Operation) => void) {
  const command = useRef(run);
  command.current = run;
  useEffect(() => {
    let prefixAt = 0;
    const onKey = (event: KeyboardEvent) => {
      if (!commandAllowed(event)) { prefixAt = 0; return; }
      const key = event.key.toLowerCase();
      if (event.ctrlKey && !event.altKey && !event.metaKey && key === 'x') {
        prefixAt = Date.now();
        event.preventDefault(); event.stopImmediatePropagation();
        return;
      }
      if (!prefixAt || Date.now() - prefixAt > 1400) { prefixAt = 0; return; }
      prefixAt = 0;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const operations: Record<string,Operation> = {
        '2':'split-horizontal', '3':'split-vertical', o:'other', '1':'only',
      };
      const operation = operations[key];
      if (!operation) return;
      event.preventDefault(); event.stopImmediatePropagation();
      command.current(operation);
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, []);
}

/** The secondary pane is another real same-origin document. That is
 * intentional: source editors, Wiki, Org and Info retain independent state,
 * DOM focus, URLs and navigation. Re-mounting their content into a cloned
 * DOM would silently detach live listeners and editor cursor state.
 */
export function PaneWorkspace() {
  const embedded = new URLSearchParams(location.search).get('monad_pane') === '1';
  const [state, setState] = useState<WorkspaceState>(readState);
  const iframe = useRef<HTMLIFrameElement>(null);
  const stateRef = useRef(state);
  const initialSource = useRef<string|null>(null);
  if(!state.secondaryHref)initialSource.current=null;
  else if(!initialSource.current)initialSource.current=state.secondaryHref;
  stateRef.current = state;

  const run = useCallback((operation: Operation) => {
    if (embedded) {
      const message: PaneMessage = {channel: CHANNEL, operation, kind:'operation',
        href: cleanPaneHref(location.href)};
      window.parent.postMessage(message, location.origin);
      return;
    }
    const old = stateRef.current;
    if (operation === 'only') {
      if (old.active === 1 && old.secondaryHref) {
        sessionStorage.removeItem(STORAGE);
        location.assign(old.secondaryHref);
        return;
      }
      setState(onlyWorkspacePane(old));
    } else if (operation === 'other') {
      if (old.secondaryHref) {
        const next = otherWorkspacePane(old);
        setState(next);
        if (next.active === 1) iframe.current?.contentWindow?.focus();
        else { window.focus(); document.querySelector<HTMLElement>(
          '.info-article,[data-workspace-focus],main,[tabindex="0"]')?.focus({preventScroll:true}); }
      }
    } else {
      const axis: SplitAxis = operation === 'split-horizontal' ? 'horizontal' : 'vertical';
      setState(splitWorkspace(old, axis, location.href));
    }
  }, [embedded]);
  useWorkspaceKeyboard(run);
  // Expose precisely the same commands to M-x, key inspectors and shortcuts
  // on legacy pages until those views are progressively ported to React.
  useEffect(()=>{
    const keymap=(window as Window & {MonadEmacsKeys?:{
      registerMap?:(scope:string,rows:Array<{key:string;command:string;description:string;run:()=>void}>,options:{extend:boolean})=>void;
    }}).MonadEmacsKeys;
    keymap?.registerMap?.('global',[
      {key:'C-x 2',command:'split-window-below',description:'Split workspace horizontally',run:()=>run('split-horizontal')},
      {key:'C-x 3',command:'split-window-right',description:'Split workspace vertically',run:()=>run('split-vertical')},
      {key:'C-x o',command:'other-window',description:'Focus other workspace pane',run:()=>run('other')},
      {key:'C-x 1',command:'delete-other-windows',description:'Keep selected workspace pane',run:()=>run('only')},
    ],{extend:true});
  },[run]);
  useEffect(() => {
    const onCommand=(event:Event)=>{
      const operation=(event as CustomEvent<{operation?:Operation}>).detail?.operation;
      if(operation)run(operation);
    };
    document.addEventListener('monad:workspace-command',onCommand);
    return()=>document.removeEventListener('monad:workspace-command',onCommand);
  },[run]);

  useEffect(() => {
    if (embedded) {
      document.documentElement.classList.add('monad-embedded-pane');
      const notify = () => window.parent.postMessage({channel: CHANNEL,kind:'location',
        href: cleanPaneHref(location.href)} satisfies PaneMessage, location.origin);
      const preserveEmbeddedNavigation=(event:MouseEvent)=>{
        if(event.defaultPrevented||event.button!==0||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
        if(!(event.target instanceof Element))return;
        const anchor=event.target.closest<HTMLAnchorElement>('a[href]');
        if(!anchor || anchor.hasAttribute('download') || (anchor.target && anchor.target!=='_self'))return;
        const url=new URL(anchor.href,location.href);
        if(url.origin!==location.origin || !url.pathname.startsWith('/documentation/'))return;
        // Preserve the embedded role when following a real page link. Without
        // it, navigating from Info into Source Desk could recursively create
        // an application shell inside the second pane.
        url.searchParams.set('monad_pane','1');
        anchor.href=url.href;
      };
      document.addEventListener('click',preserveEmbeddedNavigation,true);
      window.addEventListener('monad:location', notify);
      window.addEventListener('popstate', notify);
      window.addEventListener('hashchange', notify);
      window.addEventListener('load', notify);
      notify();
      return () => {
        document.removeEventListener('click',preserveEmbeddedNavigation,true);
        window.removeEventListener('monad:location', notify);
        window.removeEventListener('popstate', notify);
        window.removeEventListener('hashchange', notify);
        window.removeEventListener('load', notify);
        document.documentElement.classList.remove('monad-embedded-pane');
      };
    }
    return;
  }, [embedded]);

  useEffect(() => {
    if (embedded) return;
    document.body.dataset.monadWorkspace = state.axis || 'single';
    document.body.dataset.monadActivePane = String(state.active);
    try { sessionStorage.setItem(STORAGE, JSON.stringify(state)); } catch { /* storage disabled */ }
    return () => {
      document.body.removeAttribute('data-monad-workspace');
      document.body.removeAttribute('data-monad-active-pane');
    };
  }, [embedded,state]);

  useEffect(() => {
    if (embedded) return;
    const onMessage = (event: MessageEvent<PaneMessage>) => {
      if (event.origin !== location.origin || event.source !== iframe.current?.contentWindow ||
          event.data?.channel !== CHANNEL) return;
      if (event.data.kind === 'operation' && event.data.operation) {
        if (event.data.operation === 'only') {
          sessionStorage.removeItem(STORAGE);
          location.assign(event.data.href && event.data.href.startsWith('/documentation/')
            ? event.data.href : stateRef.current.secondaryHref || location.href);
        } else if (event.data.operation === 'other') {
          setState(old=>({...old,active:0}));
          window.focus();
          document.querySelector<HTMLElement>('.info-article,[data-workspace-focus],main,[tabindex="0"]')?.focus({preventScroll:true});
        } else {
          setState(old=>splitWorkspace({...old,active:1},
            event.data.operation === 'split-horizontal'?'horizontal':'vertical',location.href));
        }
      } else if (event.data.kind === 'location' && event.data.href) {
        const updated = cleanPaneHref(event.data.href);
        if (updated.startsWith('/documentation/')) setState(old =>
          old.secondaryHref === updated ? old : {...old,secondaryHref:updated});
      }
    };
    const onFocus=(event:FocusEvent)=>{
      if (event.target instanceof Element && !event.target.closest('#monad-workspace-root'))
        setState(old=>old.active===0?old:{...old,active:0});
    };
    window.addEventListener('message', onMessage);
    document.addEventListener('focusin',onFocus,true);
    return () => {window.removeEventListener('message', onMessage);
      document.removeEventListener('focusin',onFocus,true);};
  }, [embedded,run]);

  if (embedded || !state.axis || !state.secondaryHref) return null;
  return <div className={`monad-pane-dock monad-pane-dock--${state.axis}`}
    role="region" aria-label="Second Monad workspace window">
    <div className="monad-pane-dock-toolbar">
      <span><NytrixIcon name="layers" /> WINDOW 2</span>
      <div className="monad-pane-dock-actions">
        <button type="button" onClick={() => run('other')} title="Select other window (C-x o)" aria-label="Switch focused window">
          <NytrixIcon name="route" /> <kbd>C-x o</kbd>
        </button>
        <button type="button" onClick={() => run('split-vertical')} title="Split right (C-x 3)" aria-label="Split vertically">
          <span aria-hidden="true">◫</span>
        </button>
        <button type="button" onClick={() => run('split-horizontal')} title="Split below (C-x 2)" aria-label="Split horizontally">
          <span aria-hidden="true">⬓</span>
        </button>
        <button type="button" onClick={() => run('only')} title="Keep active window (C-x 1)" aria-label="Keep only selected window">
          <span aria-hidden="true">×</span>
        </button>
      </div>
    </div>
    <iframe ref={iframe} src={embeddedHref(initialSource.current || state.secondaryHref)} title="Second Monad workspace"
      data-monad-secondary="true" onFocus={() => setState(old=>({...old,active:1}))}
      onLoad={() => {
        try { const url = iframe.current?.contentWindow?.location.href;
          if (url) setState(old => ({...old,secondaryHref:cleanPaneHref(url)}));
        } catch { /* same-origin policy retains safety */ }
      }}/>
  </div>;
}
