export interface CoreSymbol {
  readonly name: string;
  readonly path: string;
  readonly line: number;
  readonly signature?: string;
  readonly kind?: string;
}

export interface CoreSearchResponse {
  readonly count: number;
  readonly results: readonly CoreSymbol[];
}

interface CoreSymbolPayload {
  readonly name?: unknown;
  readonly path?: unknown;
  readonly line?: unknown;
  readonly signature?: unknown;
  readonly kind?: unknown;
}

interface SearchResponsePayload {
  readonly count?: unknown;
  readonly results?: unknown;
}

interface SymbolsPayload {
  readonly symbols?: unknown;
}

function apiError(payload: unknown, fallback: string): string {
  if (payload !== null && typeof payload === 'object' && !Array.isArray(payload)
    && 'error' in payload && typeof payload.error === 'string') {
    return payload.error;
  }
  return fallback;
}

function parseCoreSymbol(value: unknown): CoreSymbol | null {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return null;
  const symbol = value as CoreSymbolPayload;
  if (typeof symbol.name !== 'string' || typeof symbol.path !== 'string') return null;
  return {
    name: symbol.name,
    path: symbol.path,
    line: typeof symbol.line === 'number' && Number.isFinite(symbol.line) && symbol.line > 0
      ? symbol.line
      : 1,
    ...(typeof symbol.signature === 'string' ? { signature: symbol.signature } : {}),
    ...(typeof symbol.kind === 'string' ? { kind: symbol.kind } : {}),
  };
}

function parseSearchResponse(value: unknown): CoreSearchResponse {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('The Core search service returned invalid data.');
  }
  const payload = value as SearchResponsePayload;
  const results = Array.isArray(payload.results)
    ? payload.results.map(parseCoreSymbol).filter((symbol): symbol is CoreSymbol => symbol !== null)
    : [];
  return {
    count: typeof payload.count === 'number' && Number.isFinite(payload.count)
      ? payload.count
      : results.length,
    results,
  };
}

export async function fetchCoreSymbols(signal: AbortSignal): Promise<readonly CoreSymbol[]> {
  const response = await fetch('/__api/symbols', { cache: 'no-store', signal });
  const payload: unknown = await response.json();
  if (!response.ok) {
    throw new Error(apiError(payload, `Symbol index failed (${response.status}).`));
  }
  if (payload === null || typeof payload !== 'object' || Array.isArray(payload)) {
    throw new Error('The Core symbol index returned invalid data.');
  }
  const symbolPayload = payload as SymbolsPayload;
  if (!Array.isArray(symbolPayload.symbols)) {
    throw new Error('The Core symbol index returned invalid data.');
  }
  return symbolPayload.symbols.map(parseCoreSymbol).filter((symbol): symbol is CoreSymbol => symbol !== null);
}

export async function searchCoreTypes(
  query: string,
  signal: AbortSignal,
): Promise<CoreSearchResponse> {
  const response = await fetch(`/__api/type-search?${new URLSearchParams({ q: query })}`, {
    cache: 'no-store',
    signal,
  });
  const payload: unknown = await response.json();
  if (!response.ok) {
    throw new Error(apiError(payload, `Type search failed (${response.status}).`));
  }
  return parseSearchResponse(payload);
}
