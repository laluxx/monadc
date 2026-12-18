import { isSafeGlobalShortcut } from '../keybindings/input-policy';

declare global {
  interface Window {
    MonadNavigationKeys?: Readonly<{ attachDocument(doc: Document): void }>;
    MonadPaletteUI?: {
      navigationCommand(key: string): unknown;
    };
  }
}

function motion(win: Window): ScrollBehavior {
  return win.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
}

function hasOpenDialog(doc: Document): boolean {
  return Boolean(doc.querySelector('dialog[open]'));
}

function activeDiffScroller(doc: Document): HTMLElement | null {
  return doc.querySelector<HTMLElement>('.commit-diff-viewer:not([hidden]) .commit-diff-content');
}

function activeHistoryScroller(doc: Document): HTMLElement | null {
  if (doc.body?.dataset.page !== 'history') return null;
  const list = doc.querySelector<HTMLElement>('.commit-history-list');
  return list && list.clientHeight > 0 && list.scrollHeight > list.clientHeight ? list : null;
}

function scrollBy(doc: Document, direction: number): void {
  const win = doc.defaultView;
  if (!win) return;
  const diff = activeDiffScroller(doc);
  const history = activeHistoryScroller(doc);
  const options = { top: direction * 52, behavior: motion(win) };
  if (diff) diff.scrollBy(options);
  else if (history) history.scrollBy(options);
  else win.scrollBy(options);
}

function scrollToTop(doc: Document, target: EventTarget | null): void {
  const win = doc.defaultView;
  if (!win) return;
  const element = target as Element | null;
  const diff = element?.closest('.commit-diff-content');
  if (diff) (diff as HTMLElement).scrollTo({ top: 0, behavior: motion(win) });
  else win.scrollTo({ top: 0, behavior: motion(win) });
}

function prefixStatus(doc: Document): HTMLElement {
  let status = doc.querySelector<HTMLElement>('.navigation-prefix-status');
  if (!status) {
    status = doc.createElement('div');
    status.className = 'navigation-prefix-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');
    status.hidden = true;
    doc.body?.append(status);
  }
  return status;
}

function dispatchCustomEvent(
  doc: Document,
  name: string,
  detail: unknown,
  cancelable = false,
): CustomEvent<unknown> | null {
  const win = doc.defaultView;
  if (!win) return null;
  const event = new win.CustomEvent(name, { detail, cancelable });
  doc.dispatchEvent(event);
  return event;
}

export function installNavigationKeys(hostWindow: Window): void {
  const attachedDocuments = new WeakSet<Document>();
  const prefixTimers = new WeakMap<Document, number>();

  function clearPrefix(doc: Document): void {
    const timer = prefixTimers.get(doc);
    if (timer) doc.defaultView?.clearTimeout(timer);
    prefixTimers.delete(doc);
    const status = doc.querySelector<HTMLElement>('.navigation-prefix-status');
    if (status) {
      status.hidden = true;
      status.textContent = '';
    }
  }

  function beginPrefix(doc: Document): void {
    clearPrefix(doc);
    const status = prefixStatus(doc);
    status.textContent = 'Shift+G · choose a destination: H Guide, T Core, C History, B Blog, L Changelog, D Documentation, E Source Desk, K key map, Q Core search, M Monad manual, I GNU Info, R Downloads, S Settings';
    status.hidden = false;
    const timer = doc.defaultView?.setTimeout(() => clearPrefix(doc), 1600);
    if (timer !== undefined) prefixTimers.set(doc, timer);
  }

  function dispatchPageNavigation(doc: Document, key: string): boolean {
    return dispatchCustomEvent(doc, 'monad-page-navigation', { key }, true)?.defaultPrevented || false;
  }

  function dispatchNavigationCommand(doc: Document, key: string): boolean {
    const command = hostWindow.MonadPaletteUI?.navigationCommand(key);
    return command
      ? Boolean(dispatchCustomEvent(doc, 'monad-navigation-command', command))
      : false;
  }

  function pageHeadings(doc: Document): Element[] {
    return [...doc.querySelectorAll(
      'main h1, main h2, main h3, .document h1, .document h2, .document h3',
    )].filter((heading) => !heading.closest('dialog, [hidden]'));
  }

  function moveSection(doc: Document, direction: number): boolean {
    const win = doc.defaultView;
    if (!win) return false;
    const current = win.scrollY + 18;
    const positions = pageHeadings(doc).map((heading) => ({
      heading,
      top: heading.getBoundingClientRect().top + win.scrollY,
    }));
    const next = direction > 0
      ? positions.find((item) => item.top > current + 8)
      : positions.filter((item) => item.top < current - 8).at(-1);

    if (next) {
      next.heading.scrollIntoView({ behavior: motion(win), block: 'start' });
      return true;
    }
    if (direction > 0) {
      win.scrollTo({ top: doc.documentElement.scrollHeight, behavior: motion(win) });
    } else {
      scrollToTop(doc, null);
    }
    return false;
  }

  function attachDocument(doc: Document): void {
    if (attachedDocuments.has(doc)) return;
    attachedDocuments.add(doc);

    doc.addEventListener('keydown', (event) => {
      const key = event.key.toLowerCase();
      if (!isSafeGlobalShortcut(event) || hasOpenDialog(doc)) return;

      if (event.altKey && !event.ctrlKey && !event.metaKey && key === 'x') {
        event.preventDefault();
        dispatchCustomEvent(doc, 'monad-navigation-command', { type: 'palette', query: 'M-x ' });
        return;
      }

      if (event.key === 'G' && event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        beginPrefix(doc);
        return;
      }

      if (prefixTimers.has(doc)) {
        clearPrefix(doc);
        if (!event.ctrlKey && !event.metaKey && !event.altKey && /^[a-z]$/i.test(event.key)) {
          event.preventDefault();
          dispatchNavigationCommand(doc, key);
          return;
        }
      }

      if (
        event.ctrlKey
        || event.metaKey
        || event.altKey
        || (event.shiftKey && event.key !== '/')
      ) return;

      if (event.key === '/') {
        event.preventDefault();
        dispatchCustomEvent(doc, 'monad-context-search', { page: doc.body?.dataset.page || '' });
      } else if (key === 'g') {
        event.preventDefault();
        if (!dispatchPageNavigation(doc, key)) scrollToTop(doc, event.target);
      } else if (key === 'j' || key === 'k') {
        event.preventDefault();
        if (!dispatchPageNavigation(doc, key)) scrollBy(doc, key === 'j' ? 1 : -1);
      } else if (key === 'n' || key === 'p') {
        if (dispatchPageNavigation(doc, key)) {
          event.preventDefault();
          return;
        }
        event.preventDefault();
        moveSection(doc, key === 'n' ? 1 : -1);
      }
    }, true);
  }

  hostWindow.MonadNavigationKeys = Object.freeze({ attachDocument });
  attachDocument(hostWindow.document);
}
