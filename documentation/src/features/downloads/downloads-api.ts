const REPOSITORY = 'https://github.com/laluxx/monadc';
const RELEASES_API = 'https://api.github.com/repos/laluxx/monadc/releases?per_page=20';
const DEFAULT_BRANCH = 'main';

export type GitHubRecord = Record<string, unknown>;

export function isGitHubRecord(value: unknown): value is GitHubRecord {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

export function trustedRepositoryUrl(value: unknown): string | null {
  if (typeof value !== 'string') return null;
  try {
    const url = new URL(value);
    const githubPage = url.hostname === 'github.com' && url.pathname.startsWith('/laluxx/monadc/');
    const githubApi = url.hostname === 'api.github.com' && url.pathname.startsWith('/repos/laluxx/monadc/');
    return url.protocol === 'https:' && (githubPage || githubApi) ? url.href : null;
  } catch {
    return null;
  }
}

export async function fetchGitHubReleases(signal: AbortSignal): Promise<GitHubRecord[]> {
  const response = await fetch(RELEASES_API, {
    headers: { Accept: 'application/vnd.github+json' },
    signal,
  });
  if (!response.ok) throw new Error(`GitHub returned HTTP ${response.status}.`);
  const payload: unknown = await response.json();
  if (!Array.isArray(payload)) throw new Error('GitHub returned an unreadable release list.');
  return payload.filter(isGitHubRecord).slice(0, 20);
}

export function sourceArchiveUrl(extension: 'zip' | 'tar.gz'): string {
  const branch = DEFAULT_BRANCH.split('/').map(encodeURIComponent).join('/');
  return `${REPOSITORY}/archive/refs/heads/${branch}.${extension}`;
}
