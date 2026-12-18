import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  fetchBlogCommunity,
  fetchBlogPosts,
  localBlogReaderId,
  publishBlogPost,
  saveBlogCommunity,
  type BlogComment,
  type BlogCommunity,
  type BlogPost,
  type BlogVote,
} from './blog-api';

interface PostCardProps {
  readonly post: BlogPost;
  readonly readerId: string;
  readonly onCommunityChange: (slug: string, community: BlogCommunity) => void;
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

function PostCard({ post, readerId, onCommunityChange }: PostCardProps) {
  const [actionStatus, setActionStatus] = useState('');
  const [voting, setVoting] = useState(false);
  const [discussionOpen, setDiscussionOpen] = useState(false);
  const [discussionStatus, setDiscussionStatus] = useState('');
  const [comments, setComments] = useState<readonly BlogComment[] | null>(null);
  const [commentsLoading, setCommentsLoading] = useState(false);
  const [commentPending, setCommentPending] = useState(false);
  const commentsLoadingRef = useRef(false);
  const commentsRequest = useRef<AbortController | null>(null);
  const commentTextarea = useRef<HTMLTextAreaElement | null>(null);
  const discussionId = `blog-discussion-${post.slug}`;

  useEffect(() => () => commentsRequest.current?.abort(), []);

  async function vote(value: Exclude<BlogVote, 0>) {
    if (voting) return;
    setVoting(true);
    setActionStatus('');
    try {
      const result = await saveBlogCommunity(post.slug, readerId, {
        action: 'vote',
        vote: post.community.myVote === value ? 0 : value,
      });
      onCommunityChange(post.slug, result.community);
      setActionStatus('Vote saved locally.');
    } catch (error) {
      setActionStatus(errorMessage(error, 'Vote could not be saved.'));
    } finally {
      setVoting(false);
    }
  }

  async function loadComments() {
    if (comments !== null || commentsLoadingRef.current) return;
    const controller = new AbortController();
    commentsRequest.current = controller;
    commentsLoadingRef.current = true;
    setCommentsLoading(true);
    setDiscussionStatus('Loading comments…');
    try {
      const result = await fetchBlogCommunity(post.slug, readerId, controller.signal);
      if (controller.signal.aborted) return;
      setComments(Array.isArray(result.comments) ? result.comments : []);
      onCommunityChange(post.slug, result.community);
      setDiscussionStatus('');
    } catch (error) {
      if (!controller.signal.aborted) {
        setDiscussionStatus(errorMessage(error, 'Comments could not be loaded.'));
      }
    } finally {
      commentsLoadingRef.current = false;
      if (commentsRequest.current === controller) commentsRequest.current = null;
      if (!controller.signal.aborted) setCommentsLoading(false);
    }
  }

  function toggleDiscussion() {
    const opening = !discussionOpen;
    setDiscussionOpen(opening);
    if (!opening) return;
    if (comments === null) void loadComments();
    requestAnimationFrame(() => commentTextarea.current?.focus({ preventScroll: true }));
  }

  async function submitComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (commentPending) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const author = String(values.get('author') ?? '');
    const body = String(values.get('body') ?? '');
    setCommentPending(true);
    setDiscussionStatus('Saving comment locally…');
    try {
      const result = await saveBlogCommunity(post.slug, readerId, {
        action: 'comment',
        author,
        body,
      });
      onCommunityChange(post.slug, result.community);
      if (result.comment) setComments(previous => [result.comment!, ...(previous ?? [])]);
      form.reset();
      setDiscussionStatus('Comment saved in this checkout.');
    } catch (error) {
      setDiscussionStatus(errorMessage(error, 'Comment could not be saved.'));
    } finally {
      setCommentPending(false);
    }
  }

  const query = new URLSearchParams({ path: post.path, mode: 'read' });
  const visibleComments = (comments ?? []).filter(comment =>
    comment && typeof comment.body === 'string' && comment.body.trim(),
  );

  return <article className="blog-post-card" data-slug={post.slug}>
    <header className="blog-post-heading">
      <time className="eyebrow" dateTime={post.date}>{post.date}</time>
      <h3><a href={`editor.html?${query}#workspace`}>{post.title}</a></h3>
    </header>
    {post.description && <p className="blog-post-description">{post.description}</p>}
    <div className="blog-post-actions">
      <div className="post-votes" aria-label="Local post rating">
        {([1, -1] as const).map(value => <button
          className="post-vote-button"
          type="button"
          key={value}
          aria-pressed={post.community.myVote === value}
          aria-label={value === 1 ? 'Upvote this post' : 'Downvote this post'}
          disabled={voting}
          onClick={() => void vote(value)}
        >
          <span aria-hidden="true">{value === 1 ? '↑' : '↓'}</span>
          <span>{new Intl.NumberFormat().format(value === 1 ? post.community.upvotes : post.community.downvotes)}</span>
        </button>)}
        <output className="post-score" aria-label="Net score">
          {post.community.score > 0 ? `+${post.community.score}` : post.community.score}
        </output>
      </div>
      <button
        className="post-comment-toggle"
        type="button"
        aria-expanded={discussionOpen}
        aria-controls={discussionId}
        onClick={toggleDiscussion}
      >
        {discussionOpen
          ? 'Close discussion'
          : post.community.commentCount
            ? `Comments · ${new Intl.NumberFormat().format(post.community.commentCount)}`
            : 'Add a comment'}
      </button>
    </div>
    <p className="post-action-status" role="status" aria-live="polite">{actionStatus}</p>
    <section
      className="post-discussion"
      id={discussionId}
      aria-label={`Discussion on ${post.title}`}
      hidden={!discussionOpen}
      aria-busy={commentsLoading || commentPending}
    >
      <p className="post-discussion-status" role="status" aria-live="polite">{discussionStatus}</p>
      {visibleComments.length > 0 && <ol className="post-comment-list">
        {visibleComments.map((comment, index) => {
          const createdAt = typeof comment.createdAt === 'string' ? comment.createdAt : '';
          const parsedDate = createdAt ? new Date(createdAt) : null;
          const displayDate = parsedDate && !Number.isNaN(parsedDate.valueOf())
            ? parsedDate.toLocaleString()
            : createdAt;
          const author = typeof comment.author === 'string' && comment.author.trim()
            ? comment.author
            : 'Local reader';
          return <li key={comment.id || `${createdAt}:${index}`}>
            <div className="post-comment-meta">
              <strong>{author}</strong>
              {createdAt && <time dateTime={createdAt}>{displayDate}</time>}
            </div>
            <p>{comment.body}</p>
          </li>;
        })}
      </ol>}
      <form className="post-comment-form" onSubmit={event => void submitComment(event)}>
        <label className="visually-hidden">Name (optional)
          <input name="author" maxLength={64} placeholder="Name (optional)"/>
        </label>
        <label className="visually-hidden">Comment
          <textarea
            ref={commentTextarea}
            name="body"
            maxLength={2000}
            rows={3}
            required
            placeholder="Add a thoughtful comment…"
          />
        </label>
        <button className="workspace-action" type="submit" disabled={commentPending}>Post comment</button>
      </form>
    </section>
  </article>;
}

export function BlogPage() {
  const readerId = useMemo(localBlogReaderId, []);
  const [posts, setPosts] = useState<BlogPost[]>([]);
  const [loadMessage, setLoadMessage] = useState('Loading local posts…');
  const [loadError, setLoadError] = useState(false);
  const [reload, setReload] = useState(0);
  const [publishing, setPublishing] = useState(false);
  const [publishStatus, setPublishStatus] = useState('');
  const composeDetails = useRef<HTMLDetailsElement | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoadMessage('Loading local posts…');
    setLoadError(false);
    fetchBlogPosts(readerId, controller.signal).then(payload => {
      if (controller.signal.aborted) return;
      const loadedPosts = Array.isArray(payload.posts) ? payload.posts : [];
      setPosts(loadedPosts);
      setLoadMessage(loadedPosts.length
        ? `${new Intl.NumberFormat().format(loadedPosts.length)} local post${loadedPosts.length === 1 ? '' : 's'} · votes and comments stay in this checkout.`
        : 'No published posts yet.');
    }).catch(error => {
      if (controller.signal.aborted) return;
      setPosts([]);
      setLoadError(true);
      setLoadMessage(errorMessage(error, 'Local posts could not be loaded.'));
    });
    return () => controller.abort();
  }, [readerId, reload]);

  function updateCommunity(slug: string, community: BlogCommunity) {
    setPosts(current => current.map(post => post.slug === slug ? { ...post, community } : post));
  }

  async function submitPost(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (publishing) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    const title = String(values.get('title') ?? '');
    const description = String(values.get('description') ?? '');
    const body = String(values.get('body') ?? '');
    setPublishing(true);
    setPublishStatus('Writing the Org post…');
    try {
      const result = await publishBlogPost(title, description, body);
      form.reset();
      if (composeDetails.current) composeDetails.current.open = false;
      setPublishStatus(`Published “${result.post.title}” in documentation/blog/posts/.`);
      setReload(current => current + 1);
    } catch (error) {
      setPublishStatus(errorMessage(error, 'The post could not be published.'));
    } finally {
      setPublishing(false);
    }
  }

  return <>
    <details className="blog-compose-details" ref={composeDetails}>
      <summary>Write a post</summary>
      <form className="blog-compose-form" onSubmit={event => void submitPost(event)}>
        <label htmlFor="blog-post-title">Title</label>
        <input id="blog-post-title" name="title" maxLength={160} required/>
        <label htmlFor="blog-post-description">Short summary <span>optional · 240 characters</span></label>
        <input id="blog-post-description" name="description" maxLength={240}/>
        <label htmlFor="blog-post-body">Org-mode body</label>
        <textarea id="blog-post-body" name="body" rows={9} required placeholder="Write a compiler note…"/>
        <div className="blog-compose-actions">
          <button className="button button-primary" type="submit" disabled={publishing}>
            Publish in this checkout <span aria-hidden="true">→</span>
          </button>
          <p role="status" aria-live="polite">{publishStatus}</p>
        </div>
      </form>
    </details>
    <p className="blog-status" role="status" aria-live="polite" aria-busy={!loadError && loadMessage === 'Loading local posts…'}>
      {loadMessage}
    </p>
    <div className="blog-post-list">
      {!loadError && posts.length === 0 && loadMessage === 'No published posts yet.'
        ? <p className="blog-empty">No posts yet. Use “Write a post” to publish the first Org note in this checkout.</p>
        : posts.map(post => <PostCard
          key={post.slug}
          post={post}
          readerId={readerId}
          onCommunityChange={updateCommunity}
        />)}
    </div>
  </>;
}
