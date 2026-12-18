const DOCUMENT_ROOT = '/documentation/';
const SOURCE_EXTENSION = /\.(?:mon|wisp|lisp|scm|ss|c|cc|cpp|h|hpp|py|js|mjs|cjs|css|md|org|rst|txt|json|jsonl|ya?ml|toml|sh|xml|svg|sql|cfg|conf|ini)$/i;
const PROJECT_HTML = /\.html?$/i;

export type NavigationClassification = 'external' | 'source' | 'page' | 'manual-page' | 'other';

export interface NavigationRoutingOptions {
  readonly pageDestination?: boolean;
  readonly intent?: string;
}

export interface NavigationRoutingAPI {
  classify(href: string, base: string): NavigationClassification;
  shouldOpenPane(href: string, base: string, options?: NavigationRoutingOptions): boolean;
}

declare global {
  interface Window {
    MonadNavigationRouting?: NavigationRoutingAPI;
  }
}

function parse(href: string, base: string): URL | null {
  try {
    const resolved = new URL(href, base);
    const origin = new URL(base).origin;
    if (!/^https?:$/.test(resolved.protocol) || resolved.origin !== origin) return null;
    return resolved;
  } catch {
    return null;
  }
}

function classify(href: string, base: string): NavigationClassification {
  const url = parse(href, base);
  if (!url) return 'external';
  const path = url.pathname;
  if (path === `${DOCUMENT_ROOT}editor.html`) {
    return url.searchParams.has('path') || url.searchParams.has('folder') ? 'source' : 'page';
  }
  if (path === `${DOCUMENT_ROOT}reader.html`) return 'manual-page';
  // Website HTML routes stay in the browser; they are never source files.
  if (path.startsWith(DOCUMENT_ROOT) && PROJECT_HTML.test(path)) return 'page';
  if (SOURCE_EXTENSION.test(path) || (!path.startsWith(DOCUMENT_ROOT) && PROJECT_HTML.test(path))) {
    return 'source';
  }
  return 'other';
}

function shouldOpenPane(
  href: string,
  base: string,
  options: NavigationRoutingOptions = {},
): boolean {
  const url = parse(href, base);
  if (!url) return false;
  const current = parse(base, base);
  if (current && url.pathname === current.pathname && url.search === current.search) return false;
  if (options.pageDestination || options.intent === 'page') return false;
  const kind = classify(url.href, base);
  if (options.intent === 'pane') {
    return kind === 'source' || kind === 'manual-page' || url.pathname === `${DOCUMENT_ROOT}editor.html`;
  }
  return kind === 'source';
}

export const MonadNavigationRouting: NavigationRoutingAPI = Object.freeze({
  classify,
  shouldOpenPane,
});
