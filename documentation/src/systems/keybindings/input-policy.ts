/** Shared key-event policy for new React surfaces. Native editors always win. */
export function isEditableTarget(target: EventTarget | null): boolean {
  const element = target as Element | null;
  if (!element || typeof element.closest !== 'function') return false;
  return element.matches('input,textarea,select,[contenteditable],[role="textbox"]')
    || Boolean(element.closest('[contenteditable],[role="textbox"]'));
}

export function isSafeGlobalShortcut(event: KeyboardEvent): boolean {
  return !event.defaultPrevented && !event.isComposing && event.keyCode !== 229
    && !isEditableTarget(event.target);
}

export function isPaletteInvocation(event: KeyboardEvent): boolean {
  if (!isSafeGlobalShortcut(event)) return false;
  const key = event.key.toLowerCase();
  return (event.altKey && !event.ctrlKey && !event.metaKey && key === 'x')
    || (event.ctrlKey && !event.altKey && !event.metaKey && key === 'k');
}

export function clampSelection(index: number, length: number): number {
  return length > 0 ? (index + length) % length : 0;
}
