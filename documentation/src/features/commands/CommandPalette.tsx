import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { createPortal } from 'react-dom';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { clampSelection, isPaletteInvocation } from '../../systems/keybindings/input-policy';
import {
  type CommandItem, iconForCommand, isCommandQuery, manualQuery, safeSnippet,
} from './command-model';

type RemoteState = { readonly query: string; readonly items: CommandItem[]; readonly error: string; readonly pending: boolean };
const emptyRemote: RemoteState = { query: '', items: [], error: '', pending: false };
const MAX_RESULTS = 80;

function commandLabel(item: CommandItem): string {
  if (item.type === 'executable') return 'Command';
  if (item.type === 'manual') return 'Documentation';
  if (item.type === 'source' || item.type === 'file') return 'Source';
  if (item.type === 'destination') return 'Page';
  if (item.type === 'page-match' || item.type === 'section') return 'Here';
  if (item.type === 'theme') return 'Theme';
  return 'Action';
}

/** Runs the browser's real manual-search API; never trusts server snippets as HTML. */
function useDocumentationSearch(open: boolean, query: string): RemoteState {
  const term = manualQuery(query);
  const [state, setState] = useState<RemoteState>(emptyRemote);
  useEffect(() => {
    if (!open || term.length < 2) {
      setState(emptyRemote);
      return;
    }
    const abort = new AbortController();
    setState({ query: term, items: [], error: '', pending: true });
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch(`/__api/manual-search?${new URLSearchParams({ q: term })}`, {
          cache: 'no-store', signal: abort.signal,
        });
        if (!response.ok) throw new Error(`Documentation search: ${response.status}`);
        const payload: { results?: { path: string; anchor?: string; title: string; section?: string; snippet?: string }[] } = await response.json();
        if (abort.signal.aborted) return;
        const items: CommandItem[] = (payload.results || []).slice(0, 24).map((result) => ({
          type: 'manual', id: `documentation-search:${result.path}:${result.anchor || ''}`,
          manual: result.path,
          fragment: result.anchor ? `#${encodeURIComponent(result.anchor)}` : '',
          label: result.section && result.section !== result.title
            ? `${result.title} · ${result.section}` : result.title,
          detail: result.path, snippet: result.snippet,
        }));
        setState({ query: term, items, error: '', pending: false });
      } catch (error) {
        if (!abort.signal.aborted) setState({ query: term, items: [], error: String(error), pending: false });
      }
    }, 180);
    return () => { window.clearTimeout(timer); abort.abort(); };
  }, [open, term]);
  return state;
}

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const [revision, setRevision] = useState(0);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const restoreFocus = useRef<HTMLElement | null>(null);
  const lastQuery = useRef('');
  const remote = useDocumentationSearch(open, query);

  const results = useMemo(() => {
    const local = window.MonadGuidePaletteBridge?.query(query) || [];
    const onlyDocs = /^\/docs(?:\s|$)/i.test(query.trim());
    const all = onlyDocs ? remote.items : [...local, ...remote.items];
    const seen = new Set<string>();
    return all.filter((item) => {
      const key = `${item.type}:${item.id || item.href || item.manual || item.label}:${item.fragment || ''}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    }).slice(0, MAX_RESULTS);
    // Preload causes revision updates so command results refresh when indices arrive.
  }, [query, revision, remote]);

  const dismiss = useCallback(() => {
    setOpen(false);
    requestAnimationFrame(() => restoreFocus.current?.isConnected && restoreFocus.current.focus({ preventScroll: true }));
  }, []);

  const openWith = useCallback((requested = '') => {
    restoreFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setQuery(requested);
    lastQuery.current = requested;
    setSelected(0);
    setOpen(true);
    void window.MonadGuidePaletteBridge?.preload().then(() => setRevision((n) => n + 1));
  }, []);

  useEffect(() => {
    // The same events that power the legacy palette now power the React palette.
    // site.js retains executable commands and source-pane ownership.
    const globalSearch = () => openWith('');
    const contextualSearch = () => {
      const page = document.body.dataset.page || 'overview';
      const context = (window as Window & {
        MonadPaletteUI?: { contextualQuery?: (page: string) => string };
      }).MonadPaletteUI?.contextualQuery?.(page) || '';
      openWith(context);
    };
    const commands = (event: Event) => openWith(`M-x ${(event as CustomEvent<{query?: string}>).detail?.query || ''}`);
    const navigation = (event: Event) => {
      const detail = (event as CustomEvent<{type?: string; query?: string}>).detail;
      if (detail?.type === 'palette') openWith(detail.query || '');
    };
    const direct = (event: Event) => openWith((event as CustomEvent<{query?: string}>).detail?.query || '');
    const keyboard = (event: KeyboardEvent) => {
      if (!isPaletteInvocation(event)) return;
      // Capture before the existing legacy keymap so only one palette opens.
      event.preventDefault();
      event.stopImmediatePropagation();
      if (open) dismiss(); else openWith('M-x ');
    };
    document.addEventListener('monad-global-search', globalSearch);
    document.addEventListener('monad-context-search', contextualSearch);
    document.addEventListener('monad-open-command-palette', commands);
    document.addEventListener('monad-navigation-command', navigation);
    document.addEventListener('monad-react-open-palette', direct);
    document.addEventListener('keydown', keyboard, true);
    return () => {
      document.removeEventListener('monad-global-search', globalSearch);
      document.removeEventListener('monad-context-search', contextualSearch);
      document.removeEventListener('monad-open-command-palette', commands);
      document.removeEventListener('monad-navigation-command', navigation);
      document.removeEventListener('monad-react-open-palette', direct);
      document.removeEventListener('keydown', keyboard, true);
    };
  }, [dismiss, open, openWith]);

  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    if (!open || !dialog) return;
    if (!dialog.open) dialog.showModal();
    inputRef.current?.focus({ preventScroll: true });
  }, [open]);

  useEffect(() => {
    if (!open || query === lastQuery.current) return;
    lastQuery.current = query;
    setSelected(0);
  }, [open, query]);

  useEffect(() => {
    if (!open) return;
    document.getElementById(`monad-result-${selected}`)?.scrollIntoView({ block: 'nearest' });
  }, [open, results.length, selected]);

  const activate = useCallback((item: CommandItem) => {
    // These commands change palette scope without executing any legacy action.
    if (item.type === 'action' && item.id === 'theme') {
      setQuery('/theme'); inputRef.current?.focus(); return;
    }
    if (item.type === 'action' && item.id === 'recent-files') {
      setQuery('/recent'); inputRef.current?.focus(); return;
    }
    dismiss();
    window.MonadGuidePaletteBridge?.run(item);
  }, [dismiss]);

  if (!open) return null;
  const commandMode = isCommandQuery(query);
  const status = commandMode ? `${results.length} executable commands`
    : remote.pending && remote.query === manualQuery(query) ? 'Searching documentation…'
    : remote.error && remote.query === manualQuery(query) ? 'Documentation search temporarily unavailable'
    : `${results.length} results`;

  return createPortal(
    <dialog ref={dialogRef} id="guide-command-palette" className="command-dialog guide-command-dialog monad-unified-palette monad-react-palette"
      aria-labelledby="guide-command-title"
      onCancel={(event) => { event.preventDefault(); dismiss(); }}
      onClick={(event) => { if (event.target === event.currentTarget) dismiss(); }}>
      <div className="monad-palette-topline">
        <span className="monad-palette-identity"><NytrixIcon name="terminal" /> MONAD / COMMAND CENTRE</span>
        <button type="button" className="dialog-close monad-palette-close" onClick={dismiss} aria-label="Close command palette">
          <span aria-hidden="true">✕</span><kbd>Esc</kbd>
        </button>
      </div>
      <h2 id="guide-command-title" className="monad-palette-heading">
        {commandMode ? 'Execute a command' : 'Find your way through Monad.'}
      </h2>
      <div className="monad-palette-field">
        <NytrixIcon name="search" />
        <label className="visually-hidden" htmlFor="guide-palette-input">Search Monad commands and resources</label>
        <input ref={inputRef} className="palette-input" id="guide-palette-input" type="search" autoComplete="off"
          spellCheck={false} value={query} onChange={(event) => setQuery(event.target.value)}
          role="combobox" aria-autocomplete="list" aria-expanded="true" aria-controls="guide-palette-results"
          aria-activedescendant={results.length ? `monad-result-${clampSelection(selected, results.length)}` : undefined}
          placeholder={commandMode ? 'Search executable commands…' : 'Search pages, commands, symbols, source…'}
          onKeyDown={(event) => {
            if (event.key === 'ArrowDown' || (event.ctrlKey && event.key.toLowerCase() === 'n')) {
              event.preventDefault(); setSelected((index) => clampSelection(index + 1, results.length));
            } else if (event.key === 'ArrowUp' || (event.ctrlKey && event.key.toLowerCase() === 'p')) {
              event.preventDefault(); setSelected((index) => clampSelection(index - 1, results.length));
            } else if (event.key === 'Enter' && results.length) {
              event.preventDefault(); activate(results[clampSelection(selected, results.length)]!);
            } else if (event.key === 'Escape') {
              event.preventDefault(); dismiss();
            }
          }} />
        <kbd>⌘ K</kbd>
      </div>
      <div className="monad-react-palette-scopes" aria-label="Search modes">
        <button type="button" onClick={() => { setQuery(''); inputRef.current?.focus(); }} aria-pressed={!commandMode && !query.startsWith('/docs')}>
          <NytrixIcon name="search" /> Everything
        </button>
        <button type="button" onClick={() => { setQuery('M-x '); inputRef.current?.focus(); }} aria-pressed={commandMode}>
          <NytrixIcon name="terminal" /> Commands
        </button>
        <button type="button" onClick={() => { setQuery('/docs '); inputRef.current?.focus(); }} aria-pressed={query.startsWith('/docs')}>
          <NytrixIcon name="book" /> Documentation
        </button>
        <button type="button" onClick={() => { setQuery('/recent '); inputRef.current?.focus(); }} aria-pressed={query.startsWith('/recent')}>
          <NytrixIcon name="history" /> Recent files
        </button>
      </div>
      <div className="monad-palette-results-wrap" aria-live="off">
        <div id="guide-palette-results" className="palette-results" role="listbox" aria-label="Monad command and search results">
          {results.length ? results.map((item, index) => (
            <button key={`${item.type}:${item.id || item.href || item.label}:${index}`} id={`monad-result-${index}`}
              className="palette-result" type="button" role="option" aria-selected={selected === index}
              onMouseEnter={() => setSelected(index)} onClick={() => activate(item)}>
              <span className="palette-result-icon"><NytrixIcon name={iconForCommand(item)} /></span>
              <span className="palette-result-copy">
                <span className="palette-result-name">{item.label}</span>
                <span className="palette-result-kind">
                  <span>{commandLabel(item)}{item.detail ? ` · ${item.detail}` : ''}</span>
                  {item.shortcut ? <kbd>{item.shortcut}</kbd> : null}
                  {item.snippet ? <span className="monad-react-snippet">{safeSnippet(item.snippet)}</span> : null}
                  {item.swatches ? <span className="palette-theme-swatches">{item.swatches.map((color, i) =>
                    <span key={i} className="palette-theme-swatch" style={{ '--swatch-color': color } as CSSProperties} />)}</span> : null}
                </span>
              </span>
              <span className="palette-result-affordance" aria-hidden="true">↵</span>
            </button>
          )) : <p className="palette-empty">{remote.pending ? 'Searching the local documentation…' :
            commandMode ? 'No executable command matches that name.' : 'No matching destinations or source references.'}</p>}
        </div>
      </div>
      <footer className="monad-palette-footer">
        <span className="monad-react-command-status" role="status">{status}</span>
        <span><kbd>↑</kbd><kbd>↓</kbd> select <kbd>↵</kbd> run <kbd>Esc</kbd> close</span>
      </footer>
    </dialog>, document.body,
  );
}
