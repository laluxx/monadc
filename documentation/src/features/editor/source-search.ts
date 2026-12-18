export interface SourceSearchMatch {
  readonly start: number;
  readonly end: number;
}

export interface SourceSearchAPI {
  readonly occurrences: (
    text: unknown,
    query: unknown,
    options?: { readonly limit?: number },
  ) => SourceSearchMatch[];
  readonly pick: (
    results: unknown,
    point: number,
    direction?: number,
    options?: { readonly include?: boolean },
  ) => SourceSearchMatch | null;
  readonly MAX_QUERY: number;
  readonly MAX_RESULTS: number;
  readonly MAX_TEXT: number;
}

declare global {
  interface Window {
    MonadSourceSearch: SourceSearchAPI;
  }
}

const MAX_QUERY = 256;
const MAX_RESULTS = 5000;
const MAX_TEXT = 4 * 1024 * 1024;

function occurrences(
  text: unknown,
  query: unknown,
  { limit = MAX_RESULTS }: { readonly limit?: number } = {},
): SourceSearchMatch[] {
  if (
    typeof text !== 'string' ||
    typeof query !== 'string' ||
    !query ||
    query.length > MAX_QUERY ||
    text.length > MAX_TEXT
  ) {
    return [];
  }

  const pattern = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const regex = new RegExp(pattern, 'giu');
  const results: SourceSearchMatch[] = [];
  let match: RegExpExecArray | null;

  while (
    (match = regex.exec(text)) &&
    results.length < Math.min(MAX_RESULTS, limit)
  ) {
    results.push({ start: match.index, end: match.index + match[0].length });
    if (match[0].length === 0) regex.lastIndex++;
  }

  return results;
}

function pick(
  results: unknown,
  point: number,
  direction = 1,
  { include = false }: { readonly include?: boolean } = {},
): SourceSearchMatch | null {
  if (!Array.isArray(results) || !results.length) return null;

  const matches = results as SourceSearchMatch[];
  if (direction < 0) {
    for (let index = matches.length - 1; index >= 0; index--) {
      const row = matches[index]!;
      if (include ? row.start <= point : row.start < point) return row;
    }
    return matches[matches.length - 1]!;
  }

  for (const row of matches) {
    if (include ? row.start >= point : row.start > point) return row;
  }
  return matches[0]!;
}

export const MonadSourceSearch: SourceSearchAPI = Object.freeze({
  occurrences,
  pick,
  MAX_QUERY,
  MAX_RESULTS,
  MAX_TEXT,
});
