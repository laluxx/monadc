import { useEffect, useState } from 'react';
import {
  fetchGitHubReleases,
  isGitHubRecord,
  sourceArchiveUrl,
  trustedRepositoryUrl,
  type GitHubRecord,
} from './downloads-api';

const REPOSITORY_RELEASES = 'https://github.com/laluxx/monadc/releases';
const BUILD_COMMANDS = './make deps\n./make all';

interface ReleaseState {
  readonly busy: boolean;
  readonly count: string;
  readonly status: string;
  readonly releases: readonly GitHubRecord[];
  readonly error: boolean;
}

function repositoryLink(value: unknown, label: string, className = 'downloads-asset-link') {
  const href = trustedRepositoryUrl(value);
  return href
    ? <a className={className} href={href} rel="nofollow noreferrer">{label}</a>
    : null;
}

function displayText(value: unknown, fallback: string): string {
  return typeof value === 'string' && value ? value : fallback;
}

function formatSize(value: unknown): string {
  const bytes = Number(value);
  if (!Number.isFinite(bytes) || bytes < 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  const kibibytes = bytes / 1024;
  if (kibibytes < 1024) return `${kibibytes.toFixed(1)} KiB`;
  return `${(kibibytes / 1024).toFixed(1)} MiB`;
}

function SourceArchives({ release }: { readonly release: GitHubRecord }) {
  const zip = repositoryLink(release.zipball_url, 'Source ZIP ↓');
  const tar = repositoryLink(release.tarball_url, 'Source tar.gz ↓');
  if (!zip && !tar) return <span className="downloads-no-assets">No source archive links were attached to this release.</span>;
  return <>{zip}{tar}</>;
}

function ReleaseCard({ release }: { readonly release: GitHubRecord }) {
  const title = displayText(release.name, displayText(release.tag_name, 'Untitled release'));
  const dateValue = release.published_at || release.created_at;
  const date = typeof dateValue === 'string' ? new Date(dateValue) : null;
  const assets = Array.isArray(release.assets) ? release.assets.filter(isGitHubRecord) : [];
  const visibleAssets = assets.slice(0, 12);
  const summary = typeof release.body === 'string' ? release.body.trim() : '';
  const releaseUrl = release.html_url;
  const dateIsValid = date !== null && Number.isFinite(date.getTime());

  return <article className="downloads-release">
    <div className="downloads-release-main">
      <div className="downloads-release-title-row">
        <h3>{repositoryLink(releaseUrl, title) ?? title}</h3>
        {release.prerelease === true && <span className="downloads-prerelease">Pre-release</span>}
      </div>
      {dateIsValid && <time className="downloads-release-date" dateTime={date!.toISOString()}>
        {new Intl.DateTimeFormat(undefined, { dateStyle: 'long' }).format(date!)}
      </time>}
    </div>
    <div className="downloads-release-assets">
      {visibleAssets.map((asset, assetIndex) => {
        const label = displayText(asset.name, 'Download asset');
        const href = trustedRepositoryUrl(asset.browser_download_url);
        if (!href) return null;
        const size = formatSize(asset.size);
        return <a
          className="downloads-asset-link"
          href={href}
          rel="nofollow noreferrer"
          key={String(asset.id ?? asset.browser_download_url ?? assetIndex)}
        >
          {label}{size && <span className="downloads-asset-size">{size}</span>}
        </a>;
      })}
      {assets.length > visibleAssets.length && repositoryLink(releaseUrl, 'All release files ↗')}
      {assets.length === 0 && <>
        <span className="downloads-no-assets">No binaries attached · source archives:</span>
        <SourceArchives release={release}/>
      </>}
    </div>
    {summary && <p className="downloads-release-summary">
      {summary.length > 480 ? `${summary.slice(0, 477).trimEnd()}…` : summary}
    </p>}
  </article>;
}

function EmptyReleases() {
  return <article className="downloads-empty">
    <span className="distribution-icon distribution-icon--package" aria-hidden="true"/>
    <div>
      <h3>No published releases yet.</h3>
      <p>This repository has no GitHub release artifacts to download yet. Use a source snapshot or build the current checkout; this page will list real release files when they are published.</p>
      <div className="downloads-archive-links">
        {repositoryLink(sourceArchiveUrl('zip'), 'Download main ZIP ↓')}
        {repositoryLink(sourceArchiveUrl('tar.gz'), 'Download main tar.gz ↓')}
      </div>
    </div>
  </article>;
}

export function DownloadsReleases() {
  const [state, setState] = useState<ReleaseState>({
    busy: true,
    count: 'Checking releases',
    status: 'Checking published releases…',
    releases: [],
    error: false,
  });

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    let timedOut = false;
    const timeout = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 8000);

    fetchGitHubReleases(controller.signal).then(releases => {
      if (!active || controller.signal.aborted) return;
      if (!releases.length) {
        setState({
          busy: false,
          count: '0 published releases',
          status: 'No published releases are available right now.',
          releases: [],
          error: false,
        });
        return;
      }
      setState({
        busy: false,
        count: `${releases.length} release${releases.length === 1 ? '' : 's'}`,
        status: `${releases.length} published release${releases.length === 1 ? '' : 's'} loaded from GitHub.`,
        releases,
        error: false,
      });
    }).catch(error => {
      if (!active || (controller.signal.aborted && !timedOut)) return;
      const unreadable = error instanceof Error && error.message === 'GitHub returned an unreadable release list.';
      setState({
        busy: false,
        count: 'Release feed unavailable',
        status: unreadable ? error.message : 'GitHub release information could not be loaded.',
        releases: [],
        error: true,
      });
    });

    return () => {
      active = false;
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  return <>
    <div className="downloads-section-heading">
      <div>
        <p className="eyebrow">PUBLISHED / GITHUB RELEASES</p>
        <h2 id="releases-title">Release builds</h2>
      </div>
      <span className="downloads-release-count">{state.count}</span>
    </div>
    <p className="downloads-section-intro">
      Release notes and attached files are read from the project’s public GitHub release feed. No installers or binaries are invented when a release has not published them.
    </p>
    <p className="downloads-release-status" role="status" aria-live="polite">{state.status}
      {state.error && <> {repositoryLink(REPOSITORY_RELEASES, 'Open GitHub releases ↗', 'downloads-status-link')}</>}
    </p>
    <div className="downloads-release-list" aria-busy={state.busy}>
      {state.releases.length
        ? state.releases.map((release, index) => <ReleaseCard key={String(release.id ?? release.tag_name ?? index)} release={release}/>)
        : !state.busy && !state.error && <EmptyReleases/>}
    </div>
  </>;
}

export function DownloadsBuildCommand() {
  const [status, setStatus] = useState('');

  async function copyCommands() {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(BUILD_COMMANDS);
      setStatus('Build commands copied.');
    } catch {
      setStatus('Clipboard unavailable; select the commands to copy them.');
    }
  }

  return <>
    <div className="downloads-command-heading">
      <span>FROM THE REPOSITORY ROOT</span>
      <button className="downloads-copy-command" type="button" onClick={() => void copyCommands()}>Copy commands</button>
    </div>
    <pre><code>{BUILD_COMMANDS}</code></pre>
    <p className="downloads-copy-status" role="status" aria-live="polite">{status}</p>
  </>;
}
