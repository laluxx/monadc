import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { isSafeGlobalShortcut } from '../keybindings/input-policy';
import './link-hints.css';

type HintTarget = {
  element: HTMLElement;
  label: string;
  name: string;
  top: number;
  left: number;
};

type HintView = {
  active: boolean;
  query: string;
  targets: HintTarget[];
};

const INTERACTIVE = [
  'a[href]', 'area[href]', 'button', 'input:not([type="hidden"])', 'select',
  'textarea', 'summary', 'label[for]', 'iframe', 'audio[controls]', 'video[controls]',
  '[contenteditable="true"]', '[role="button"]', '[role="link"]', '[role="menuitem"]',
  '[role="tab"]', '[role="checkbox"]', '[role="radio"]', '[role="switch"]', '[onclick]',
  '[tabindex]:not([tabindex="-1"])',
].join(',');

function labelForIndex(index: number): string {
  let value = index;
  let label = '';
  do {
    label = String.fromCharCode(97 + value % 26) + label;
    value = Math.floor(value / 26) - 1;
  } while (value >= 0);
  return label;
}

function accessibleName(element: HTMLElement, doc: Document): string {
  const labelledBy = element.getAttribute('aria-labelledby')
    ?.split(/\s+/)
    .map((id) => doc.getElementById(id)?.textContent?.trim() || '')
    .filter(Boolean)
    .join(' ');
  const value = 'value' in element ? String((element as HTMLInputElement).value) : '';
  return (
    element.getAttribute('aria-label')
    || labelledBy
    || element.getAttribute('title')
    || value
    || element.innerText
    || element.textContent
    || element.tagName.toLowerCase()
  ).replace(/\s+/g, ' ').trim().slice(0, 80);
}

function visibleTargets(doc: Document): HintTarget[] {
  const win = doc.defaultView;
  if (!win) return [];

  const targets: HintTarget[] = [];
  for (const element of doc.querySelectorAll<HTMLElement>(INTERACTIVE)) {
    if (
      !element.isConnected
      || element.closest('.monad-link-hints,[hidden],[inert],[aria-hidden="true"]')
      || element.matches(':disabled,[aria-disabled="true"]')
    ) continue;

    const style = win.getComputedStyle(element);
    if (
      style.display === 'none'
      || style.visibility === 'hidden'
      || style.visibility === 'collapse'
      || style.opacity === '0'
      || style.pointerEvents === 'none'
    ) continue;

    const rect = element.getBoundingClientRect();
    if (
      rect.width <= 0
      || rect.height <= 0
      || rect.right <= 0
      || rect.bottom <= 0
      || rect.left >= win.innerWidth
      || rect.top >= win.innerHeight
    ) continue;

    targets.push({
      element,
      label: labelForIndex(targets.length),
      name: accessibleName(element, doc) || 'unnamed control',
      top: Math.max(3, Math.min(rect.top, win.innerHeight - 24)),
      left: Math.max(3, Math.min(rect.left, win.innerWidth - 36)),
    });
  }
  return targets;
}

export function LinkHints() {
  const [view, setView] = useState<HintView>({ active: false, query: '', targets: [] });

  useEffect(() => {
    const doc = document;
    const win = window;
    let active = false;
    let query = '';
    let targets: HintTarget[] = [];
    let exactTimer = 0;
    let refreshFrame = 0;

    const publish = () => setView({ active, query, targets: active ? targets : [] });
    const clearExactTimer = () => {
      if (exactTimer) win.clearTimeout(exactTimer);
      exactTimer = 0;
    };
    const close = () => {
      clearExactTimer();
      active = false;
      query = '';
      targets = [];
      publish();
    };
    const open = () => {
      active = true;
      query = '';
      targets = visibleTargets(doc);
      publish();
    };
    const activate = (target: HintTarget) => {
      close();
      if (!target.element.isConnected) return;
      target.element.focus({ preventScroll: true });
      target.element.click();
    };
    const consume = (event: KeyboardEvent) => {
      event.preventDefault();
      event.stopImmediatePropagation();
    };
    const refresh = () => {
      refreshFrame = 0;
      if (!active) return;
      clearExactTimer();
      query = '';
      targets = visibleTargets(doc);
      publish();
    };
    const scheduleRefresh = () => {
      if (active && !refreshFrame) refreshFrame = win.requestAnimationFrame(refresh);
    };

    const onKeyDown = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      if (active) {
        if (event.key === 'Escape') {
          consume(event);
          close();
          return;
        }
        if (event.key === 'Tab') {
          close();
          return;
        }
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        if (event.key === 'Backspace') {
          consume(event);
          clearExactTimer();
          query = query.slice(0, -1);
          publish();
          return;
        }
        if (event.key === 'Enter') {
          consume(event);
          const exact = targets.find((target) => target.label === query);
          if (exact) activate(exact);
          return;
        }
        if (/^[a-z]$/.test(key)) {
          consume(event);
          clearExactTimer();
          query += key;
          const matches = targets.filter((target) => target.label.startsWith(query));
          publish();
          if (!matches.length) return;
          const exact = matches.find((target) => target.label === query);
          const longerMatch = matches.some((target) => target.label.length > query.length);
          if (exact && !longerMatch) activate(exact);
          else if (exact) {
            const currentQuery = query;
            exactTimer = win.setTimeout(() => {
              if (active && query === currentQuery) activate(exact);
            }, 420);
          }
        }
        return;
      }

      if (
        key !== 'f'
        || event.shiftKey
        || event.ctrlKey
        || event.metaKey
        || event.altKey
        || !isSafeGlobalShortcut(event)
      ) return;
      consume(event);
      open();
    };

    const onClick = (event: MouseEvent) => {
      if (active && !(event.target instanceof Element && event.target.closest('.monad-link-hints'))) close();
    };

    win.addEventListener('keydown', onKeyDown, true);
    win.addEventListener('resize', scheduleRefresh);
    win.addEventListener('scroll', scheduleRefresh, true);
    doc.addEventListener('click', onClick, true);
    return () => {
      clearExactTimer();
      if (refreshFrame) win.cancelAnimationFrame(refreshFrame);
      win.removeEventListener('keydown', onKeyDown, true);
      win.removeEventListener('resize', scheduleRefresh);
      win.removeEventListener('scroll', scheduleRefresh, true);
      doc.removeEventListener('click', onClick, true);
    };
  }, []);

  if (!view.active) return null;
  const matches = view.targets.filter((target) => target.label.startsWith(view.query));
  const status = view.query
    ? matches.length
      ? `${matches.length} actions match “${view.query}”. Enter activates an exact match; Esc closes.`
      : `No action starts with “${view.query}”. Backspace edits; Esc closes.`
    : `${view.targets.length} visible actions. Type a–z to activate; Esc closes.`;

  return createPortal(
    <div className="monad-link-hints" data-link-hints-active="true">
      <div className="monad-link-hints__status" role="status" aria-live="polite">{status}</div>
      {matches.map((target) => (
        <span
          className={`monad-link-hint${view.query ? ' monad-link-hint--matching' : ''}`}
          key={`${target.label}:${target.name}`}
          style={{ left: target.left, top: target.top }}
          role="note"
          aria-label={`Hint ${target.label} to activate ${target.name}`}
          title={`Type ${target.label} to activate ${target.name}`}
        >
          {target.label}
        </span>
      ))}
    </div>,
    document.body,
  );
}
