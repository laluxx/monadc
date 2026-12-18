import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { fetchCoreSymbols, searchCoreTypes, type CoreSymbol } from './core-api';

const DEFAULT_SEARCH_STATUS = 'Search a name, type expression, or source path. Use ↑/↓ to select and Enter to open a result.';
const MAX_RESULTS = 80;

interface DirectoryFile {
  readonly path: string;
  readonly symbols: readonly CoreSymbol[];
}

function isTypeQuery(query: string): boolean {
  return /(?:::|->|→|⟶|⇒|=>)/u.test(query);
}

function sourceLink(symbol: CoreSymbol): string {
  const query = new URLSearchParams({
    path: symbol.path,
    line: String(symbol.line || 1),
    mode: 'read',
  });
  return `editor.html?${query.toString()}#source`;
}

function searchNames(query: string, symbols: readonly CoreSymbol[]) {
  const folded = query.trim().toLocaleLowerCase();
  const matches = symbols.flatMap(symbol => {
    const name = symbol.name.toLocaleLowerCase();
    const signature = `${symbol.signature || ''} ${symbol.kind || ''}`.toLocaleLowerCase();
    const path = symbol.path.toLocaleLowerCase();
    const text = `${name} ${path} ${signature}`;
    if (!text.includes(folded)) return [];
    const rank = name === folded
      ? 0
      : name.startsWith(folded)
        ? 1
        : name.includes(folded)
          ? 2
          : signature.includes(folded)
            ? 3
            : 4;
    return [{ symbol, rank }];
  });
  matches.sort((left, right) =>
    left.rank - right.rank
    || left.symbol.name.localeCompare(right.symbol.name)
    || left.symbol.path.localeCompare(right.symbol.path)
    || left.symbol.line - right.symbol.line,
  );
  return { count: matches.length, results: matches.slice(0, MAX_RESULTS).map(match => match.symbol) };
}

export function CoreExplorer() {
  const [query, setQuery] = useState(() => new URLSearchParams(window.location.search).get('q') || '');
  const [submittedVersion, setSubmittedVersion] = useState(() => query.trim() ? 1 : 0);
  const lastSubmittedVersion = useRef(0);
  const [symbols, setSymbols] = useState<readonly CoreSymbol[] | null>(null);
  const [symbolError, setSymbolError] = useState('');
  const [results, setResults] = useState<readonly CoreSymbol[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [searchStatus, setSearchStatus] = useState(DEFAULT_SEARCH_STATUS);
  const [openedFiles, setOpenedFiles] = useState<ReadonlySet<string>>(() => new Set());

  useEffect(() => {
    const controller = new AbortController();
    fetchCoreSymbols(controller.signal).then(setSymbols).catch(error => {
      if (controller.signal.aborted) return;
      setSymbolError(error instanceof Error ? error.message : 'Core declarations could not be loaded.');
      setSymbols([]);
    });
    return () => controller.abort();
  }, []);

  const directoryFiles = useMemo<readonly DirectoryFile[]>(() => {
    if (!symbols) return [];
    const groups = new Map<string, CoreSymbol[]>();
    for (const symbol of symbols) {
      const entries = groups.get(symbol.path);
      if (entries) entries.push(symbol);
      else groups.set(symbol.path, [symbol]);
    }
    return [...groups.entries()]
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([path, entries]) => ({
        path,
        symbols: entries.sort((left, right) =>
          left.name.localeCompare(right.name) || left.line - right.line,
        ),
      }));
  }, [symbols]);

  useEffect(() => {
    const normalized = query.trim();
    const submitted = submittedVersion !== lastSubmittedVersion.current;
    if (submitted) lastSubmittedVersion.current = submittedVersion;

    if (!normalized) {
      setResults([]);
      setSelectedIndex(0);
      setSearchStatus(DEFAULT_SEARCH_STATUS);
      return;
    }

    if (symbols === null) {
      setSearchStatus(symbolError || 'Indexing Core declarations…');
      return;
    }
    if (symbolError) {
      setResults([]);
      setSearchStatus(symbolError);
      return;
    }

    setResults([]);
    setSelectedIndex(0);
    setSearchStatus('Narrowing Core declarations…');
    const controller = new AbortController();
    const generation = window.setTimeout(() => {
      setSelectedIndex(0);
      setSearchStatus(isTypeQuery(normalized)
        ? 'Matching declared type signatures…'
        : 'Searching Core names, signatures, and paths…');

      if (!isTypeQuery(normalized)) {
        const response = searchNames(normalized, symbols);
        setResults(response.results);
        setSearchStatus(response.count
          ? `${response.count} matching Core declaration${response.count === 1 ? '' : 's'} · showing ${response.results.length}.`
          : 'No Core declarations match that name, type text, or source path.');
        return;
      }

      void searchCoreTypes(normalized, controller.signal).then(response => {
        if (controller.signal.aborted) return;
        setResults(response.results.slice(0, MAX_RESULTS));
        setSearchStatus(response.count
          ? `${response.count} matching source signature${response.count === 1 ? '' : 's'} · showing ${Math.min(response.results.length, MAX_RESULTS)}.`
          : 'No annotated Core signatures match this type expression.');
      }).catch(error => {
        if (controller.signal.aborted) return;
        setResults([]);
        setSearchStatus(submitted
          ? error instanceof Error ? error.message : 'Type search failed. Check the signature syntax.'
          : 'Keep typing a complete type expression; press Enter to inspect syntax errors.');
      });
    }, submitted ? 0 : 120);

    return () => {
      window.clearTimeout(generation);
      controller.abort();
    };
  }, [query, submittedVersion, symbols, symbolError]);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmittedVersion(version => version + 1);
  }

  function handleSearchKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (!results.length) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      setSelectedIndex(index => (index + (event.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length);
      return;
    }
    if (event.key === 'Enter') {
      event.preventDefault();
      document.getElementById(`core-search-results-option-${selectedIndex}`)?.click();
    }
  }

  function chooseExample(value: string) {
    setQuery(value);
    setResults([]);
    setSelectedIndex(0);
    setSubmittedVersion(version => version + 1);
  }

  function markFileOpened(path: string, isOpen: boolean) {
    if (!isOpen) return;
    setOpenedFiles(current => {
      if (current.has(path)) return current;
      const next = new Set(current);
      next.add(path);
      return next;
    });
  }

  const directoryStatus = symbols === null
    ? 'Indexing Core declarations…'
    : symbolError
      ? symbolError
      : symbols.length
        ? `${symbols.length} indexed Core declaration${symbols.length === 1 ? '' : 's'} across ${directoryFiles.length} source files. Definitions load when a file is expanded.`
        : 'No indexed Core definitions are available.';

  return <>
    <section className="core-search" id="core-search" aria-label="Search Core declarations">
      <form className="core-search-form" id="core-search-form" role="search" onSubmit={submitSearch}>
        <label htmlFor="core-search-query">Search names, signatures, or source paths</label>
        <div className="core-search-input-row">
          <input
            id="core-search-query"
            name="q"
            type="search"
            autoComplete="off"
            spellCheck={false}
            data-unicode-input="core"
            placeholder="map · (a → b) → List a → List b · core/…"
            aria-describedby="core-search-examples core-search-note"
            aria-haspopup="listbox"
            aria-expanded={results.length > 0}
            aria-activedescendant={results.length ? `core-search-results-option-${selectedIndex}` : undefined}
            value={query}
            onChange={event => {
              setQuery(event.currentTarget.value);
              setResults([]);
              setSelectedIndex(0);
            }}
            onKeyDown={handleSearchKeyDown}
          />
          <button
            className="unicode-open-button"
            type="button"
            aria-keyshortcuts="Alt+K"
            data-unicode-open="core-search-query"
          >Glyphs <kbd>Alt</kbd>+<kbd>K</kbd></button>
          <button className="button button-primary" type="submit">Search <span aria-hidden="true">→</span></button>
        </div>
      </form>
      <div className="core-search-examples" id="core-search-examples" aria-label="Example Core searches">
        <button type="button" data-core-query="map" onClick={() => chooseExample('map')}><code>map</code><span>declaration name</span></button>
        <button type="button" data-core-query="(a → b) → List a → List b" onClick={() => chooseExample('(a → b) → List a → List b')}><code>(a → b) → List a → List b</code><span>structural type</span></button>
        <button type="button" data-core-query="core/Control/Arrow.mon" onClick={() => chooseExample('core/Control/Arrow.mon')}><code>core/Control/Arrow.mon</code><span>source path</span></button>
      </div>
      <p className="core-search-status" id="core-search-status" role="status" aria-live="polite">{searchStatus}</p>
      <div
        className="core-search-results"
        id="core-search-results"
        role="listbox"
        aria-label="Core declaration results"
        hidden={results.length === 0}
      >
        {results.map((symbol, index) => {
          const line = symbol.line || 1;
          const signature = symbol.signature || symbol.kind || 'Core declaration';
          return <a
            className="core-search-result"
            id={`core-search-results-option-${index}`}
            key={`${symbol.path}:${line}:${symbol.name}`}
            role="option"
            aria-selected={index === selectedIndex}
            href={sourceLink(symbol)}
            onMouseEnter={() => setSelectedIndex(index)}
          >
            <span className="core-search-result-name">{symbol.name}</span>
            <code className="core-search-result-signature">{signature}</code>
            <span className="core-search-result-location">{symbol.path}:{line}</span>
          </a>;
        })}
      </div>
      <p className="core-search-note" id="core-search-note">
        Type expressions match declared signatures, preserving repeated variables.
        Add <code>name :: type</code> to constrain a signature query.
        {' '}<a href="editor.html?path=documentation%2Ftype-search.org&amp;mode=read#workspace">How matching works</a> ·{' '}
        <a href="editor.html?path=core%2FSyntax%2FAgda%2FBuiltin%2FList.mon&amp;line=1&amp;mode=read#source">Browse Core source</a>
      </p>
    </section>

    <section className="core-directory" aria-labelledby="core-directory-title" hidden={Boolean(query.trim())}>
      <div className="core-directory-toolbar">
        <h3 id="core-directory-title">Browse every indexed Core definition</h3>
        <span>Clear the search above to return here</span>
      </div>
      <p className="core-directory-status" id="core-directory-status" role="status" aria-live="polite">{directoryStatus}</p>
      <div className="core-directory-files" id="core-directory-list">
        {directoryFiles.map(({ path, symbols: fileSymbols }) => <details
          className="core-directory-file"
          key={path}
          onToggle={event => markFileOpened(path, event.currentTarget.open)}
        >
          <summary>
            {path}<small>{fileSymbols.length} definition{fileSymbols.length === 1 ? '' : 's'}</small>
          </summary>
          {openedFiles.has(path) && <div className="core-directory-symbols">
            {fileSymbols.map(symbol => <a
              href={sourceLink(symbol)}
              key={`${symbol.path}:${symbol.line}:${symbol.name}`}
            >
              <strong>{symbol.name}</strong>
              <code>{symbol.signature || symbol.kind || 'Core declaration'}</code>
              <small>{symbol.path}:{symbol.line || 1}</small>
            </a>)}
          </div>}
        </details>)}
      </div>
    </section>
  </>;
}
