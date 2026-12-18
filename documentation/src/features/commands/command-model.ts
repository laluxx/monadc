import type { NytrixName } from '../../systems/navigation/destinations';

/** One read-only view over the existing executable command / source registry.
 * The command execution authority remains with the Python-backed application's
 * MonadEmacsKeys registry, not duplicated in React.
 */
export interface CommandItem {
  readonly type: 'executable' | 'destination' | 'source' | 'file' | 'manual'
    | 'page-match' | 'section' | 'action' | 'theme';
  readonly id?: string;
  readonly label: string;
  readonly detail?: string;
  readonly shortcut?: string;
  readonly context?: string;
  readonly href?: string;
  readonly hash?: string;
  readonly path?: string;
  readonly snippet?: string;
  readonly manual?: string;
  readonly fragment?: string;
  readonly swatches?: readonly string[];
}

export interface LegacyCommandBridge {
  /** Uses the same command matching / ranking logic as legacy M-x. */
  readonly query: (query: string) => CommandItem[];
  /** Execute using the original command runner and source-pane integration. */
  readonly run: (item: CommandItem) => void;
  /** Load optional file/symbol indices without blocking commands. */
  readonly preload: () => Promise<void>;
}

declare global {
  interface Window {
    MonadGuidePaletteBridge?: LegacyCommandBridge;
    MonadReactShell?: { active: boolean; version: string };
  }
}

export type PaletteMode = 'search' | 'commands' | 'context';

export const iconForCommand = (item: CommandItem): NytrixName => {
  const names: Record<CommandItem['type'], NytrixName> = {
    executable: 'terminal', destination: 'route', source: 'code', file: 'file',
    manual: 'book', 'page-match': 'search', section: 'layers', action: 'zap', theme: 'gear',
  };
  return names[item.type] || 'link';
};

export const isCommandQuery = (query: string) => /^(?:m-x|\/commands?|>)(?:\s|$)/i.test(query.trim());

export const withoutCommandPrefix = (query: string) => query.replace(/^(?:m-x|\/commands?|>)\s*/i, '').trim();

export const manualQuery = (query: string) => {
  const term = query.trim();
  if (isCommandQuery(term) || /^\/(?!docs(?:\s|$))/i.test(term)
    || /[*?→⟶]|->/.test(term)) return '';
  return term.replace(/^\/docs(?:\s+|$)/i, '').trim();
};

export const safeSnippet = (value: string | undefined, limit = 220) =>
  (value || '').replace(/\s+/g, ' ').trim().slice(0, limit);
