export interface BlogCommunity {
  readonly upvotes: number;
  readonly downvotes: number;
  readonly score: number;
  readonly myVote: -1 | 0 | 1;
  readonly commentCount: number;
}

export interface BlogPost {
  readonly slug: string;
  readonly path: string;
  readonly title: string;
  readonly date: string;
  readonly description: string;
  readonly community: BlogCommunity;
}

export interface BlogComment {
  readonly id?: string;
  readonly author?: string;
  readonly body: string;
  readonly createdAt?: string;
}

export type BlogVote = -1 | 0 | 1;
export type BlogCommunityAction =
  | { readonly action: 'vote'; readonly vote: BlogVote }
  | { readonly action: 'comment'; readonly author: string; readonly body: string };

export class BlogApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = 'BlogApiError';
  }
}

interface BlogListPayload {
  readonly posts?: BlogPost[];
}

interface CommunityPayload {
  readonly community: BlogCommunity;
  readonly comments?: BlogComment[];
  readonly comment?: BlogComment;
}

interface PublishedPost {
  readonly slug: string;
  readonly path: string;
  readonly title: string;
  readonly date: string;
  readonly description: string;
}

let cachedReaderId = '';

export function localBlogReaderId(): string {
  if (cachedReaderId) return cachedReaderId;
  const storageKey = 'monad-local-reader-id';
  try {
    const stored = window.localStorage.getItem(storageKey);
    if (stored && /^[a-zA-Z0-9_-]{16,80}$/.test(stored)) {
      cachedReaderId = stored;
      return cachedReaderId;
    }
  } catch {
    // A session-only identity still permits local discussion when storage is blocked.
  }

  if (window.crypto?.randomUUID) {
    cachedReaderId = window.crypto.randomUUID().replaceAll('-', '');
  } else if (window.crypto?.getRandomValues) {
    const bytes = window.crypto.getRandomValues(new Uint8Array(16));
    cachedReaderId = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
  } else {
    cachedReaderId = `${Date.now()}${Math.random().toString(36).slice(2)}`;
  }
  try {
    window.localStorage.setItem(storageKey, cachedReaderId);
  } catch {
    // Keep the generated identity for this page only.
  }
  return cachedReaderId;
}

function errorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === 'object' && 'error' in payload && typeof payload.error === 'string') {
    return payload.error;
  }
  return fallback;
}

async function requestJson<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, {
    cache: 'no-store',
    credentials: 'same-origin',
    ...options,
  });
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new BlogApiError(`Invalid server response (${response.status}).`, response.status);
  }
  if (!response.ok) {
    throw new BlogApiError(errorMessage(payload, `Request failed (${response.status}).`), response.status);
  }
  return payload as T;
}

export function fetchBlogPosts(user: string, signal?: AbortSignal): Promise<BlogListPayload> {
  const query = new URLSearchParams({ user });
  return requestJson<BlogListPayload>(`/__api/blog?${query}`, { signal });
}

export function fetchBlogCommunity(slug: string, user: string, signal?: AbortSignal): Promise<CommunityPayload> {
  const query = new URLSearchParams({ slug, user });
  return requestJson<CommunityPayload>(`/__api/community?${query}`, { signal });
}

export function saveBlogCommunity(
  slug: string,
  user: string,
  action: BlogCommunityAction,
): Promise<CommunityPayload> {
  return requestJson<CommunityPayload>('/__api/community', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slug, user, ...action }),
  });
}

export function publishBlogPost(title: string, description: string, body: string): Promise<{ readonly post: PublishedPost }> {
  return requestJson<{ readonly post: PublishedPost }>('/__api/blog', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, description, body }),
  });
}
