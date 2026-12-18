import { useEffect, useState } from 'react';

interface ChangelogEntry {
  title: string;
  changes: string[];
}

interface ChangelogPayload {
  kind?: unknown;
  content?: unknown;
  error?: unknown;
}

interface ChangelogState {
  readonly status: 'loading' | 'ready' | 'error';
  readonly entries: readonly ChangelogEntry[];
  readonly message: string;
}

function parseChangelog(source: string): ChangelogEntry[] {
  const entries: ChangelogEntry[] = [];
  let current: ChangelogEntry | null = null;

  for (const line of source.split(/\r?\n/)) {
    const heading = line.match(/^\*{2}\s+(.+?)\s*$/);
    if (heading) {
      current = { title: heading[1]!, changes: [] };
      entries.push(current);
      continue;
    }

    if (current) {
      const change = line.match(/^\s*[-*]\s+(.+?)\s*$/);
      if (change) current.changes.push(change[1]!);
    }
  }

  return entries;
}

function ChangelogText({ value }: { readonly value: string }) {
  const parts = value.split(/(=[^=]+=?)/g);
  return <>{parts.map((part, index) =>
    part.startsWith('=') && part.endsWith('=')
      ? <code key={index}>{part.slice(1, -1)}</code>
      : part
  )}</>;
}

function messageFor(state: ChangelogState): string {
  if (state.status === 'loading') return 'Loading the project log…';
  if (state.status === 'error') return state.message;
  return state.entries.length
    ? `${state.entries.length} changelog entr${state.entries.length === 1 ? 'y' : 'ies'} loaded from the editable source file.`
    : 'No dated entries yet. Add a ** YYYY-MM-DD headline and bullet list to changelog.org.';
}

export function ChangelogPage() {
  const [state, setState] = useState<ChangelogState>({
    status: 'loading',
    entries: [],
    message: '',
  });

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch('/__api/source?path=documentation%2Fchangelog.org', {
          cache: 'no-store',
          signal: controller.signal,
        });
        const payload = await response.json() as ChangelogPayload;
        if (
          !response.ok ||
          payload.kind !== 'text' ||
          typeof payload.content !== 'string'
        ) {
          throw new Error(
            typeof payload.error === 'string' ? payload.error : 'Changelog source is unavailable.',
          );
        }
        setState({ status: 'ready', entries: parseChangelog(payload.content), message: '' });
      } catch (error) {
        if (controller.signal.aborted) return;
        setState({
          status: 'error',
          entries: [],
          message: error instanceof Error ? error.message : 'Could not load the changelog.',
        });
      }
    }

    void load();
    return () => controller.abort();
  }, []);

  return <>
    <p className="changelog-status" role="status" aria-live="polite">{messageFor(state)}</p>
    <div className="changelog-list" aria-busy={state.status === 'loading'}>
      {state.entries.map((entry, index) => {
        const datedTitle = entry.title.match(/^(\d{4}-\d{2}-\d{2})(?:\s*[·—-]\s*(.*))?$/);
        return <article className="changelog-entry" key={`${entry.title}:${index}`}>
          {datedTitle?.[1] && <time className="eyebrow" dateTime={datedTitle[1]}>{datedTitle[1]}</time>}
          <h3>{datedTitle?.[2] || entry.title}</h3>
          {entry.changes.length > 0 && <ul>
            {entry.changes.map((change, changeIndex) =>
              <li key={`${changeIndex}:${change}`}><ChangelogText value={change}/></li>
            )}
          </ul>}
        </article>;
      })}
    </div>
  </>;
}
