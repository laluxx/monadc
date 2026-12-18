export type PaletteMode = 'search' | 'commands' | 'context';

interface NavigationCommand {
  type: 'palette';
  query: string;
}

// This small adapter is the sole entry point for React controls into the
// existing search/command registry. No second React command registry is made.
export function openPalette(mode: PaletteMode): void {
  if (mode === 'context') {
    document.dispatchEvent(new CustomEvent('monad-context-search'));
  } else if (mode === 'commands') {
    document.dispatchEvent(new CustomEvent('monad-open-command-palette', { detail: { query: '' } }));
  } else {
    document.dispatchEvent(new CustomEvent('monad-global-search'));
  }
}

export function executeCommand(name: string): boolean {
  const bridge = window as Window & {
    MonadEmacsKeys?: { executeCommand?: (name: string) => boolean };
  };
  return Boolean(bridge.MonadEmacsKeys?.executeCommand?.(name));
}

export function dispatchPaletteCommand(command: NavigationCommand): void {
  document.dispatchEvent(new CustomEvent('monad-navigation-command', { detail: command }));
}
