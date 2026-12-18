import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { NytrixIcon } from '../../components/icons/NytrixIcon';

type DashboardKey = 'compiler' | 'info' | 'wikipedia' | 'repl';
type DashboardState = 'checking' | 'available' | 'unavailable' | 'error';

interface DashboardStatus {
  readonly state: DashboardState;
  readonly label: string;
  readonly detail: string;
}

interface DashboardResponse {
  readonly available?: boolean;
  readonly locations?: readonly unknown[];
  readonly manuals?: readonly unknown[];
  readonly ready?: boolean;
  readonly articles?: number;
}

interface DashboardCommand {
  readonly command: string;
  readonly description: string;
  readonly run: () => void;
}

declare global {
  interface Window {
    MonadEmacsKeys?: {
      registerCommands(scope: string, commands: readonly DashboardCommand[]): void;
    };
  }
}

const CARDS: readonly {
  readonly id: DashboardKey;
  readonly label: string;
  readonly icon: 'cpu' | 'book' | 'globe' | 'terminal';
  readonly href: string;
}[] = [
  { id: 'compiler', label: 'Compiler', icon: 'cpu', href: 'downloads.html' },
  { id: 'info', label: 'GNU Info', icon: 'book', href: 'info.html' },
  { id: 'wikipedia', label: 'Wikipedia', icon: 'globe', href: 'wiki.html' },
  {
    id: 'repl', label: 'REPL', icon: 'terminal',
    href: 'org.html?path=documentation%2Frepl-contract.org',
  },
];

const ENDPOINTS: Readonly<Record<DashboardKey, string>> = {
  compiler: '/__api/compiler-status',
  info: '/__api/info/manuals',
  wikipedia: '/__api/wiki/status',
  repl: '/__api/repl/capabilities',
};

const INITIAL_STATUSES: Readonly<Record<DashboardKey, DashboardStatus>> = {
  compiler: { state: 'checking', label: 'Checking', detail: 'Checking local binary' },
  info: { state: 'checking', label: 'Checking', detail: 'Checking installed manuals' },
  wikipedia: { state: 'checking', label: 'Checking', detail: 'Checking offline index' },
  repl: { state: 'checking', label: 'Checking', detail: 'Checking evaluator contract' },
};

function initialStatuses(): Record<DashboardKey, DashboardStatus> {
  return { ...INITIAL_STATUSES };
}

function getStatus(
  key: DashboardKey,
  data: DashboardResponse,
): Omit<DashboardStatus, 'state'> & { state: 'available' | 'unavailable' } {
  switch (key) {
    case 'compiler': {
      const available = Boolean(data.available);
      return {
        state: available ? 'available' : 'unavailable',
        label: available ? 'Available' : 'Not connected',
        detail: available
          ? `${data.locations?.length || 1} compiler location(s)`
          : 'Build the compiler to enable tool actions',
      };
    }
    case 'info': {
      const count = data.manuals?.length || 0;
      return {
        state: count ? 'available' : 'unavailable',
        label: count ? 'Available' : 'Not connected',
        detail: `${count} locally available manuals`,
      };
    }
    case 'wikipedia': {
      const available = Boolean(data.ready || data.articles);
      return {
        state: available ? 'available' : 'unavailable',
        label: available ? 'Available' : 'Not connected',
        detail: available
          ? `${data.articles || 0} indexed offline articles`
          : 'Import a Wikipedia dump to enable articles',
      };
    }
    case 'repl': {
      const available = Boolean(data.available);
      return {
        state: available ? 'available' : 'unavailable',
        label: available ? 'Available' : 'Not connected',
        detail: available ? 'Runtime connected' : 'REPL contract ready · executor not connected',
      };
    }
  }
}

function CopyCommandButton({ command }: { readonly command: string }) {
  const [feedback, setFeedback] = useState('');
  const [disabled, setDisabled] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => {
    if (timer.current !== undefined) window.clearTimeout(timer.current);
  }, []);

  const copy = async () => {
    if (disabled) return;
    setDisabled(true);
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard API unavailable');
      await navigator.clipboard.writeText(command);
      setFeedback('Copied');
    } catch {
      setFeedback('Copy unavailable');
    } finally {
      timer.current = window.setTimeout(() => {
        setFeedback('');
        setDisabled(false);
        timer.current = undefined;
      }, 1400);
    }
  };

  return (
    <button className="dashboard-copy" type="button" data-copy-command={command}
      disabled={disabled} onClick={() => void copy()}>
      <NytrixIcon name="copy" /><span>{feedback || 'Copy'}</span>
    </button>
  );
}

export function DashboardControls() {
  const [statuses, setStatuses] = useState(initialStatuses);
  const copyHosts = useMemo(
    () => Array.from(document.querySelectorAll<HTMLElement>('[data-dashboard-copy-root]')),
    [],
  );

  const refresh = useCallback(async () => {
    await Promise.all(CARDS.map(async ({ id }) => {
      setStatuses((current) => ({
        ...current,
        [id]: { ...current[id], state: 'checking', label: 'Checking' },
      }));
      try {
        const response = await fetch(ENDPOINTS[id], {
          headers: { Accept: 'application/json' },
          cache: 'no-store',
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const result = getStatus(id, await response.json() as DashboardResponse);
        setStatuses((current) => ({ ...current, [id]: result }));
      } catch {
        setStatuses((current) => ({
          ...current,
          [id]: {
            state: 'error',
            label: 'Unavailable',
            detail: 'Start the local documentation server to check this surface.',
          },
        }));
      }
    }));
  }, []);

  useEffect(() => {
    void refresh();
    window.MonadEmacsKeys?.registerCommands('dashboard', [
      {
        command: 'monad-dashboard-refresh',
        description: 'Refresh local compiler, Info, Wikipedia, and REPL status.',
        run: () => void refresh(),
      },
      {
        command: 'monad-dashboard-focus',
        description: 'Focus the first dashboard interactive control.',
        run: () => document.querySelector<HTMLElement>('.portal-page--dashboard a, .portal-page--dashboard button')?.focus(),
      },
    ]);
  }, [refresh]);

  return <>
    <ul className="dashboard-status-grid" aria-label="Live local infrastructure status">
      {CARDS.map(({ id, label, icon, href }) => {
        const status = statuses[id];
        return (
          <li key={id} className="dashboard-status-card" data-dashboard-status={id} data-state={status.state}>
            <span className="landing-status-icon"><NytrixIcon name={icon} /></span>
            <span className="landing-status-text">
              <a className="landing-status-link" href={href}><strong>{label}</strong> ↗</a>
              {' '}<span data-dashboard-state role="status" aria-live="polite">{status.label}</span>
              <small data-dashboard-detail>{status.detail}</small>
            </span>
          </li>
        );
      })}
    </ul>
    <button className="landing-refresh" type="button" onClick={() => void refresh()}>
      <NytrixIcon name="history" /> Refresh status
    </button>
    {copyHosts.map((host) => {
      const command = host.dataset.copyCommand;
      return command
        ? createPortal(<CopyCommandButton command={command} />, host, command)
        : null;
    })}
  </>;
}
