export interface ApiEndpoint {
  readonly method: string;
  readonly path: string;
  readonly summary: string;
  readonly query?: readonly string[];
  readonly json?: readonly string[];
  readonly requires_origin?: boolean;
}

export interface ApiExample {
  readonly name: string;
  readonly curl: string;
}

export interface ApiCatalog {
  readonly contract: string;
  readonly base_path: string;
  readonly description: string;
  readonly endpoints: readonly ApiEndpoint[];
  readonly examples: readonly ApiExample[];
}

interface SearchableRecord {
  readonly id: string;
  readonly tokens: readonly string[];
  readonly curl: string;
}

export interface EndpointRecord extends SearchableRecord {
  readonly kind: 'endpoint';
  readonly method: string;
  readonly path: string;
  readonly summary: string;
  readonly query: readonly string[];
  readonly json: readonly string[];
  readonly requiresOrigin: boolean;
  readonly operation: string;
}

export interface ExampleRecord extends SearchableRecord {
  readonly kind: 'example';
  readonly name: string;
}

export type ApiRecord = EndpointRecord | ExampleRecord;
export type ApiFilter = 'all' | 'read' | 'write' | 'examples';

const NORMALIZE_MARKS = /[\u0300-\u036f]/g;
const TOKEN_PATTERN = /[\p{L}\p{N}]+/gu;

export async function fetchApiCatalog(signal?: AbortSignal): Promise<ApiCatalog> {
  const response = await fetch('/__api', { signal, cache: 'no-store' });
  if (!response.ok) throw new Error(`API catalog unavailable (HTTP ${response.status})`);
  const payload: unknown = await response.json();
  if (!isApiCatalog(payload)) throw new Error('Invalid local API catalog');
  return payload;
}

export function indexApiCatalog(catalog: ApiCatalog, baseUrl: string): readonly ApiRecord[] {
  const endpoints: EndpointRecord[] = catalog.endpoints.map((endpoint, index) => {
    const method = endpoint.method.toUpperCase();
    const query = endpoint.query || [];
    const json = endpoint.json || [];
    const curl = curlTemplate({ ...endpoint, method }, baseUrl);
    const operation = operationLabel(method, endpoint.path);
    const operationTerms = method === 'GET' ? ['crud', 'read'] : ['crud', 'write', 'action'];
    const tokens = tokenize([
      method, operation, ...operationTerms, endpoint.path, endpoint.summary, ...query, ...json, curl,
    ].join(' '));
    return {
      kind: 'endpoint',
      id: `endpoint:${index}:${method}:${endpoint.path}`,
      method,
      path: endpoint.path,
      summary: endpoint.summary,
      query,
      json,
      requiresOrigin: endpoint.requires_origin === true,
      operation,
      curl,
      tokens,
    };
  });
  const examples: ExampleRecord[] = catalog.examples.map((example, index) => ({
    kind: 'example',
    id: `example:${index}:${example.name}`,
    name: example.name,
    curl: example.curl,
    tokens: tokenize(`cURL example ${example.name} ${example.curl}`),
  }));
  return [...endpoints, ...examples];
}

export function searchApiRecords(
  records: readonly ApiRecord[],
  query: string,
  filter: ApiFilter,
): readonly ApiRecord[] {
  const candidates = records.filter(record =>
    filter === 'all'
    || (filter === 'examples' && record.kind === 'example')
    || (filter === 'read' && record.kind === 'endpoint' && record.method === 'GET')
    || (filter === 'write' && record.kind === 'endpoint' && record.method === 'POST'));
  const terms = tokenize(query);
  if (!terms.length) return candidates;

  return candidates
    .map(record => ({ record, score: scoreRecord(terms, record.tokens) }))
    .filter(result => result.score > 0)
    .sort((left, right) =>
      right.score - left.score || left.record.id.localeCompare(right.record.id))
    .map(result => result.record);
}

function curlTemplate(endpoint: ApiEndpoint, baseUrl: string): string {
  const lines = [`BASE=${baseUrl}`];
  if (endpoint.method.toUpperCase() === 'GET') {
    const query = endpoint.query || [];
    const request = [`curl -fsSG "$BASE${endpoint.path}"`];
    for (const field of query) request.push(`--data-urlencode '${field}={${field}}'`);
    lines.push(request.join(' \\\n  '));
    return lines.join('\n');
  }

  const fields = endpoint.json || [];
  const alternatives = fields.filter(field => field.includes('|'));
  for (const field of alternatives) {
    lines.push(`# Choose one body field: ${field.split('|').join(' | ')}`);
  }
  const body = Object.fromEntries(fields.map(field => {
    const key = field.split('|')[0]!.trim();
    return [key, `{${field}}`];
  }));
  const request = [`curl -fsS -X POST "$BASE${endpoint.path}"`];
  if (endpoint.requires_origin) request.push('-H "Origin: $BASE"');
  request.push("-H 'Content-Type: application/json'");
  request.push(`--data '${JSON.stringify(body)}'`);
  lines.push(request.join(' \\\n  '));
  return lines.join('\n');
}

function operationLabel(method: string, path: string): string {
  if (method === 'GET') return 'read';
  if (path === '/__api/blog') return 'create';
  if (path === '/__api/save') return 'update';
  if (path === '/__api/community') return 'create update vote';
  return 'action';
}

function scoreRecord(query: readonly string[], candidates: readonly string[]): number {
  let score = 0;
  for (const term of query) {
    let best = 0;
    for (const candidate of candidates) best = Math.max(best, scoreToken(term, candidate));
    if (best === 0) return 0;
    score += best;
  }
  return score / query.length;
}

function scoreToken(query: string, candidate: string): number {
  if (query === candidate) return 140 + query.length;
  if (candidate.startsWith(query)) return 118 + query.length;
  const position = candidate.indexOf(query);
  if (position >= 0) return 100 + query.length - position;
  if (query.length < 3) return 0;

  const editLimit = query.length <= 4 ? 1 : query.length <= 8 ? 2 : 3;
  const distance = damerauDistance(query, candidate, editLimit);
  if (distance <= editLimit) return 78 - distance * 18;

  let cursor = 0;
  let gaps = 0;
  for (const character of query) {
    const found = candidate.indexOf(character, cursor);
    if (found < 0) return 0;
    gaps += found - cursor;
    cursor = found + 1;
  }
  return Math.max(1, 48 - gaps * 2);
}

function damerauDistance(left: string, right: string, limit: number): number {
  if (Math.abs(left.length - right.length) > limit) return limit + 1;
  let twoBack: number[] | undefined;
  let previous = Array.from({ length: right.length + 1 }, (_, index) => index);

  for (let row = 1; row <= left.length; row += 1) {
    const current = new Array<number>(right.length + 1);
    current[0] = row;
    let rowMinimum = current[0]!;
    for (let column = 1; column <= right.length; column += 1) {
      const substitution = previous[column - 1]! + (left[row - 1] === right[column - 1] ? 0 : 1);
      let value = Math.min(previous[column]! + 1, current[column - 1]! + 1, substitution);
      if (row > 1 && column > 1
        && left[row - 1] === right[column - 2]
        && left[row - 2] === right[column - 1]) {
        value = Math.min(value, (twoBack?.[column - 2] ?? limit + 1) + 1);
      }
      current[column] = value;
      rowMinimum = Math.min(rowMinimum, value);
    }
    if (rowMinimum > limit) return limit + 1;
    twoBack = previous;
    previous = current;
  }
  return previous[right.length]!;
}

function tokenize(value: string): string[] {
  return value.normalize('NFKD').replace(NORMALIZE_MARKS, '').toLowerCase().match(TOKEN_PATTERN) || [];
}

function isApiCatalog(value: unknown): value is ApiCatalog {
  if (!value || typeof value !== 'object') return false;
  const payload = value as Partial<ApiCatalog>;
  return typeof payload.contract === 'string'
    && typeof payload.base_path === 'string'
    && typeof payload.description === 'string'
    && Array.isArray(payload.endpoints)
    && payload.endpoints.every(endpoint =>
      endpoint && typeof endpoint.method === 'string'
      && typeof endpoint.path === 'string' && typeof endpoint.summary === 'string'
      && (endpoint.query === undefined || isStringArray(endpoint.query))
      && (endpoint.json === undefined || isStringArray(endpoint.json))
      && (endpoint.requires_origin === undefined || typeof endpoint.requires_origin === 'boolean'))
    && Array.isArray(payload.examples)
    && payload.examples.every(example =>
      example && typeof example.name === 'string' && typeof example.curl === 'string');
}

function isStringArray(value: unknown): value is readonly string[] {
  return Array.isArray(value) && value.every(item => typeof item === 'string');
}
