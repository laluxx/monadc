export type NytrixName =
  | 'home' | 'math' | 'library' | 'book' | 'search' | 'terminal' | 'cpu'
  | 'key' | 'checklist' | 'check' | 'dots' | 'chevron' | 'code'
  | 'info' | 'globe' | 'history' | 'list' | 'package' | 'gear'
  | 'layers' | 'file' | 'folder' | 'window' | 'wrench' | 'alert' | 'external'
  | 'git-branch' | 'zap' | 'link' | 'route' | 'workflow' | 'copy'
  | 'tag' | 'hash' | 'shield' | 'atom' | 'image' | 'new' | 'timer' | 'bug' | 'database' | 'network' | 'lock' | 'box' | 'cloud' | 'rss';

export interface Destination {
  readonly id: string;
  readonly label: string;
  readonly href: string;
  readonly icon: NytrixName;
  readonly keywords: string;
  readonly primary?: boolean;
}

// One canonical routing table for the progressively migrated React shell.
// All hrefs remain real website URLs; source links remain distinct by design.
export const destinations: readonly Destination[] = [
  { id: 'overview', label: 'Guide', href: 'index.html#overview', icon: 'home', keywords: 'home guide language', primary: true },
  { id: 'core', label: 'Core', href: 'core.html#builtins', icon: 'math', keywords: 'types definitions functions', primary: true },
  { id: 'documentation', label: 'Docs', href: 'reader.html', icon: 'library', keywords: 'reference manual', primary: true },
  { id: 'blog', label: 'Discussions', href: 'blog.html#blog', icon: 'book', keywords: 'posts community comments', primary: true },
  { id: 'source-desk', label: 'Source Desk', href: 'source.html', icon: 'code', keywords: 'files editor source' },
  { id: 'info', label: 'GNU Info', href: 'info.html', icon: 'info', keywords: 'emacs info docs' },
  { id: 'wikipedia', label: 'Wikipedia', href: 'wiki.html', icon: 'globe', keywords: 'encyclopedia reader' },
  { id: 'history', label: 'History', href: 'history.html', icon: 'history', keywords: 'commits diffs git' },
  { id: 'changelog', label: 'Changelog', href: 'changelog.html#changelog', icon: 'list', keywords: 'release notes' },
  { id: 'downloads', label: 'Downloads', href: 'downloads.html#releases', icon: 'package', keywords: 'binaries source' },
  { id: 'settings', label: 'Settings', href: 'settings.html#display', icon: 'gear', keywords: 'display personalization' },
  { id: 'shortcuts', label: 'Keyboard reference', href: 'shortcuts.html', icon: 'key', keywords: 'keymap help commands' },
];

export const primaryDestinations = destinations.filter((entry) => entry.primary);
export const secondaryDestinations = destinations.filter((entry) => !entry.primary);

export function currentDestination(pathname: string, dataPage?: string): string {
  if (dataPage && destinations.some((entry) => entry.id === dataPage)) return dataPage;
  const filename = pathname.split('/').filter(Boolean).at(-1) || 'index.html';
  return destinations.find((entry) => entry.href.split(/[?#]/)[0] === filename)?.id || dataPage || '';
}
