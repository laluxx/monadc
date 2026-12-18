import { AppHeader } from './AppHeader';
import { CommandPalette } from '../../features/commands/CommandPalette';

/** Shared React island mounted on every legacy page. The readers and local
 * source editor remain independently mounted until their dedicated ports. */
export function MonadShell() {
  return <><AppHeader /><CommandPalette /></>;
}
