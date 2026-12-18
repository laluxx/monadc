import { layout, prepare } from "./vendor/pretext/pretext.js";

const PREPARED_LIMIT = 512;
const preparedText = new Map();
let textObserver = null;

function preparedFor(text, font, letterSpacing) {
  const key = `${font}\u0000${letterSpacing}\u0000${text}`;
  const cached = preparedText.get(key);
  if (cached) {
    preparedText.delete(key);
    preparedText.set(key, cached);
    return cached;
  }

  const prepared = prepare(text, font, { letterSpacing });
  preparedText.set(key, prepared);
  if (preparedText.size > PREPARED_LIMIT) {
    preparedText.delete(preparedText.keys().next().value);
  }
  return prepared;
}

function readMetrics(element, width) {
  const style = window.getComputedStyle(element);
  const font = [
    style.fontStyle,
    style.fontVariant,
    style.fontWeight,
    style.fontSize,
    style.fontFamily,
  ].join(" ");
  const fontSize = Number.parseFloat(style.fontSize) || 12;
  const lineHeight = Number.parseFloat(style.lineHeight) || fontSize * 1.5;
  const letterSpacing = style.letterSpacing === "normal"
    ? 0
    : Number.parseFloat(style.letterSpacing) || 0;
  return { font, lineHeight, letterSpacing, width };
}

function measureEntries(entries) {
  const results = [];
  for (const entry of entries) {
    const element = entry.target;
    if (!element.isConnected) {
      textObserver.unobserve(element);
      continue;
    }
    const text = element.textContent || "";
    const width = entry.contentRect.width;
    if (!text.trim() || width <= 0) continue;

    try {
      const metrics = readMetrics(element, width);
      const prepared = preparedFor(text, metrics.font, metrics.letterSpacing);
      const result = layout(prepared, metrics.width, metrics.lineHeight);
      results.push({ element, lineHeight: metrics.lineHeight, ...result });
    } catch {
      element.removeAttribute("data-pretext-lines");
      element.style.removeProperty("--pretext-height");
    }
  }

  for (const result of results) {
    result.element.style.setProperty(
      "--pretext-height",
      `${Math.max(result.lineHeight, Math.ceil(result.height))}px`,
    );
    result.element.dataset.pretextLines = String(result.lineCount);
  }
}

function observeTextBlocks(elements) {
  if (!("ResizeObserver" in window)) return;
  if (!textObserver) textObserver = new ResizeObserver(measureEntries);
  const targets = elements instanceof Element ? [elements] : Array.from(elements || []);
  for (const element of targets) {
    if (!(element instanceof Element) || element.dataset.pretextObserved === "true") continue;
    element.dataset.pretextObserved = "true";
    textObserver.observe(element);
  }
}

function clearTextBlocks(root) {
  if (!(root instanceof Element)) return;
  const targets = [];
  if (root.dataset.pretextObserved === "true") targets.push(root);
  targets.push(...root.querySelectorAll('[data-pretext-observed="true"]'));
  for (const element of targets) {
    textObserver?.unobserve(element);
    delete element.dataset.pretextObserved;
    delete element.dataset.pretextLines;
    element.style.removeProperty("--pretext-height");
  }
}

const api = { clearTextBlocks, observeTextBlocks };
window.MonadTextLayout = api;

export { clearTextBlocks, observeTextBlocks };
