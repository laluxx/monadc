import { useEffect, useMemo, useState } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import {
  fetchApiCatalog, indexApiCatalog, searchApiRecords,
  type ApiCatalog, type ApiFilter, type ApiRecord,
} from './api-search';
import './api-explorer.css';

const FILTERS: readonly { readonly id: ApiFilter; readonly label: string }[] = [
  { id: 'all', label: 'All requests' },
  { id: 'read', label: 'GET · Read' },
  { id: 'write', label: 'POST · Write / action' },
  { id: 'examples', label: 'cURL examples' },
];

function FieldList({ label, values }: { label: string; values: readonly string[] }) {
  if (!values.length) return null;
  return <div className="api-request-fields">
    <span>{label}</span>
    <div>{values.map(value => <code key={value}>{value.split('|').join(' | ')}</code>)}</div>
  </div>;
}

function RecordCard({
  record,
  copied,
  onCopy,
}: {
  record: ApiRecord;
  copied: boolean;
  onCopy: (record: ApiRecord) => void;
}) {
  const endpoint = record.kind === 'endpoint';
  const title = endpoint ? `${record.method} ${record.path}` : record.name;
  return <article className={`api-request-card ${endpoint ? `api-request-card--${record.method.toLowerCase()}` : 'api-request-card--example'}`}>
    <div className="api-request-heading">
      <div>
        <p className="api-request-kind">{endpoint ? record.operation : 'cURL example'}</p>
        <h2>{endpoint
          ? <><span className="api-method">{record.method}</span><code>{record.path}</code></>
          : <><NytrixIcon name="terminal"/><span>{record.name}</span></>}
        </h2>
      </div>
      {endpoint && <span className="api-request-type">{record.method === 'GET' ? 'READ' : 'WRITE / ACTION'}</span>}
    </div>

    {endpoint ? <>
      <p className="api-request-summary">{record.summary}</p>
      <div className="api-request-metadata">
        <FieldList label="Query" values={record.query}/>
        <FieldList label="JSON body" values={record.json}/>
        {record.requiresOrigin && <p className="api-origin-note"><NytrixIcon name="shield"/> Requires same-origin <code>Origin</code> header.</p>}
      </div>
    </> : <p className="api-request-summary">Runnable example from the local API catalog.</p>}

    <details className="api-request-curl">
      <summary>{endpoint ? 'cURL template' : 'cURL command'}</summary>
      <pre><code>{record.curl}</code></pre>
      <button type="button" className="api-copy-button" onClick={() => onCopy(record)}>
        <NytrixIcon name={copied ? 'check' : 'copy'}/>{copied ? 'Copied' : 'Copy cURL'}
      </button>
    </details>
  </article>;
}

export function ApiExplorer() {
  const [catalog, setCatalog] = useState<ApiCatalog | null>(null);
  const [loadError, setLoadError] = useState('');
  const [reload, setReload] = useState(0);
  const [query, setQuery] = useState(() => new URLSearchParams(window.location.search).get('q') || '');
  const [filter, setFilter] = useState<ApiFilter>('all');
  const [copiedId, setCopiedId] = useState('');
  const [copyStatus, setCopyStatus] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setCatalog(null);
    setLoadError('');
    fetchApiCatalog(controller.signal).then(setCatalog).catch(error => {
      if (!controller.signal.aborted) setLoadError(error instanceof Error ? error.message : String(error));
    });
    return () => controller.abort();
  }, [reload]);

  const records = useMemo(() =>
    catalog ? indexApiCatalog(catalog, window.location.origin) : [],
  [catalog]);
  const results = useMemo(() => searchApiRecords(records, query, filter), [records, query, filter]);
  const endpointCount = catalog?.endpoints.length || 0;
  const readCount = catalog?.endpoints.filter(endpoint => endpoint.method.toUpperCase() === 'GET').length || 0;
  const writeCount = catalog?.endpoints.filter(endpoint => endpoint.method.toUpperCase() === 'POST').length || 0;
  const hasOtherCrudMethods = catalog?.endpoints.some(endpoint =>
    ['PUT', 'PATCH', 'DELETE'].includes(endpoint.method.toUpperCase())) || false;

  async function copyRequest(record: ApiRecord) {
    try {
      await navigator.clipboard.writeText(record.curl);
      setCopiedId(record.id);
      setCopyStatus(`Copied ${record.kind === 'endpoint' ? `${record.method} ${record.path}` : record.name}.`);
    } catch {
      setCopiedId('');
      setCopyStatus('Clipboard unavailable. Select the cURL text to copy it.');
    }
  }

  return <main className="api-explorer-page" tabIndex={-1}>
    <header className="api-explorer-intro">
      <p className="api-eyebrow">LOCAL API / ROUTES & cURL</p>
      <h1>Find a request.</h1>
      <p>Fuzzy-search every local endpoint, query field, JSON body field, and cURL example.</p>
      <p className="api-crud-note">
        <strong>CRUD coverage:</strong> GET routes read data; POST routes create, update, or perform actions.
        {hasOtherCrudMethods
          ? ' Additional PUT, PATCH, or DELETE routes are listed below.'
          : ' No PUT, PATCH, or DELETE routes are currently registered.'}
      </p>
    </header>

    <section className="api-explorer" aria-label="Search API requests">
      <label className="api-search-label" htmlFor="api-request-search">Search routes and request examples</label>
      <div className="api-search-row">
        <NytrixIcon name="search"/>
        <input id="api-request-search" type="search" autoComplete="off" spellCheck={false}
          value={query} onChange={event => setQuery(event.currentTarget.value)}
          placeholder="save, POST, archive member, curl…"/>
        {query && <button type="button" className="api-clear-search" onClick={() => setQuery('')}>Clear</button>}
      </div>
      <div className="api-filter-row" role="group" aria-label="Filter API requests">
        {FILTERS.map(option => <button type="button" key={option.id}
          aria-pressed={filter === option.id} onClick={() => setFilter(option.id)}>
          {option.label}
        </button>)}
      </div>
      <div className="api-results-status" role="status" aria-live="polite">
        {loadError ? loadError
          : !catalog ? 'Loading the local API catalog…'
          : `${results.length} matching records · ${endpointCount} endpoints · ${readCount} GET reads · ${writeCount} POST writes/actions · ${catalog.examples.length} cURL examples.`}
      </div>
      {loadError && <button type="button" className="api-retry-button" onClick={() => setReload(value => value + 1)}>
        Retry catalog load
      </button>}
      {copyStatus && <p className="api-copy-status" role="status" aria-live="polite">{copyStatus}</p>}

      <div className="api-request-list">
        {results.map(record => <RecordCard key={record.id} record={record}
          copied={copiedId === record.id} onCopy={copyRequest}/>)}
        {catalog && results.length === 0 && <p className="api-empty">No API requests match this search. Try fewer characters or a route field name.</p>}
      </div>
      {catalog && <footer className="api-catalog-footnote">
        Catalog contract <code>{catalog.contract}</code> · base path <code>{catalog.base_path}</code>.
        Request templates use <code>{'{' }field{'}'}</code> placeholders; replace them before sending.
      </footer>}
    </section>
  </main>;
}
