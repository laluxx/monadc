(() => {
  const REPOSITORY = "https://github.com/laluxx/monadc";
  const API = "https://api.github.com/repos/laluxx/monadc";
  const DEFAULT_BRANCH = "main";
  const releaseStatus = document.querySelector("#downloads-release-status");
  const releaseCount = document.querySelector("#downloads-release-count");
  const releaseList = document.querySelector("#downloads-release-list");
  const sourceZip = document.querySelector("#source-zip-link");
  const sourceTar = document.querySelector("#source-tar-link");

  function trustedRepositoryUrl(value) {
    if (typeof value !== "string") return null;
    try {
      const url = new URL(value);
      const githubPage = url.hostname === "github.com"
        && url.pathname.startsWith("/laluxx/monadc/");
      const githubApi = url.hostname === "api.github.com"
        && url.pathname.startsWith("/repos/laluxx/monadc/");
      return url.protocol === "https:" && (githubPage || githubApi) ? url.href : null;
    } catch {
      return null;
    }
  }

  async function fetchJson(url) {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(url, {
        headers: { Accept: "application/vnd.github+json" },
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(`GitHub returned HTTP ${response.status}.`);
      return await response.json();
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function makeLink(href, label, className = "downloads-asset-link") {
    const safeHref = trustedRepositoryUrl(href);
    if (!safeHref) return null;
    const link = document.createElement("a");
    link.className = className;
    link.href = safeHref;
    link.rel = "nofollow noreferrer";
    link.textContent = label;
    return link;
  }

  function formatSize(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return "";
    if (bytes < 1024) return `${bytes} B`;
    const kibibytes = bytes / 1024;
    if (kibibytes < 1024) return `${kibibytes.toFixed(1)} KiB`;
    return `${(kibibytes / 1024).toFixed(1)} MiB`;
  }

  function updateSourceArchives() {
    const encodedBranch = DEFAULT_BRANCH.split("/").map(encodeURIComponent).join("/");
    if (sourceZip) sourceZip.href = `${REPOSITORY}/archive/refs/heads/${encodedBranch}.zip`;
    if (sourceTar) sourceTar.href = `${REPOSITORY}/archive/refs/heads/${encodedBranch}.tar.gz`;
  }

  function addSourceArchives(target, release) {
    const links = [
      [release.zipball_url, "Source ZIP"],
      [release.tarball_url, "Source tar.gz"],
    ];
    let added = false;
    for (const [href, label] of links) {
      const link = makeLink(href, `${label} ↓`);
      if (!link) continue;
      target.append(link);
      added = true;
    }
    if (!added) {
      const note = document.createElement("span");
      note.className = "downloads-no-assets";
      note.textContent = "No source archive links were attached to this release.";
      target.append(note);
    }
  }

  function renderRelease(release) {
    const article = document.createElement("article");
    article.className = "downloads-release";
    const main = document.createElement("div");
    main.className = "downloads-release-main";
    const titleRow = document.createElement("div");
    titleRow.className = "downloads-release-title-row";
    const heading = document.createElement("h3");
    const titleText = String(release.name || release.tag_name || "Untitled release");
    const releaseLink = makeLink(release.html_url, titleText);
    if (releaseLink) heading.append(releaseLink);
    else heading.textContent = titleText;
    titleRow.append(heading);
    if (release.prerelease) {
      const badge = document.createElement("span");
      badge.className = "downloads-prerelease";
      badge.textContent = "Pre-release";
      titleRow.append(badge);
    }
    main.append(titleRow);

    const dateValue = release.published_at || release.created_at;
    const date = new Date(dateValue);
    if (Number.isFinite(date.getTime())) {
      const time = document.createElement("time");
      time.className = "downloads-release-date";
      time.dateTime = date.toISOString();
      time.textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "long" }).format(date);
      main.append(time);
    }
    article.append(main);

    const assetList = document.createElement("div");
    assetList.className = "downloads-release-assets";
    const assets = Array.isArray(release.assets) ? release.assets : [];
    const visibleAssets = assets.slice(0, 12);
    for (const asset of visibleAssets) {
      const label = String(asset.name || "Download asset");
      const link = makeLink(asset.browser_download_url, label);
      if (!link) continue;
      const size = formatSize(Number(asset.size));
      if (size) {
        const sizeLabel = document.createElement("span");
        sizeLabel.className = "downloads-asset-size";
        sizeLabel.textContent = size;
        link.append(sizeLabel);
      }
      assetList.append(link);
    }
    if (assets.length > visibleAssets.length) {
      const allAssets = makeLink(release.html_url, "All release files ↗");
      if (allAssets) assetList.append(allAssets);
    }
    if (assets.length === 0) {
      const note = document.createElement("span");
      note.className = "downloads-no-assets";
      note.textContent = "No binaries attached · source archives:";
      assetList.append(note);
      addSourceArchives(assetList, release);
    }
    article.append(assetList);

    const summary = String(release.body || "").trim();
    if (summary) {
      const excerpt = document.createElement("p");
      excerpt.className = "downloads-release-summary";
      excerpt.textContent = summary.length > 480 ? `${summary.slice(0, 477).trimEnd()}…` : summary;
      article.append(excerpt);
    }
    return article;
  }

  function renderEmptyReleases() {
    const article = document.createElement("article");
    article.className = "downloads-empty";
    const icon = document.createElement("span");
    icon.className = "distribution-icon distribution-icon--package";
    icon.setAttribute("aria-hidden", "true");
    const content = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = "No published releases yet.";
    const description = document.createElement("p");
    description.textContent = "This repository has no GitHub release artifacts to download yet. Use a source snapshot or build the current checkout; this page will list real release files when they are published.";
    const archives = document.createElement("div");
    archives.className = "downloads-archive-links";
    const encoded = DEFAULT_BRANCH.split("/").map(encodeURIComponent).join("/");
    const zip = makeLink(`${REPOSITORY}/archive/refs/heads/${encoded}.zip`, `Download ${DEFAULT_BRANCH} ZIP ↓`);
    const tar = makeLink(`${REPOSITORY}/archive/refs/heads/${encoded}.tar.gz`, `Download ${DEFAULT_BRANCH} tar.gz ↓`);
    if (zip) archives.append(zip);
    if (tar) archives.append(tar);
    content.append(title, description, archives);
    article.append(icon, content);
    releaseList.replaceChildren(article);
    releaseStatus.textContent = "No published releases are available right now.";
    releaseCount.textContent = "0 published releases";
  }

  function showReleaseError(message) {
    releaseList.replaceChildren();
    releaseStatus.replaceChildren(document.createTextNode(message));
    const link = makeLink(`${REPOSITORY}/releases`, "Open GitHub releases ↗", "downloads-status-link");
    if (link) {
      releaseStatus.append(document.createTextNode(" "), link);
    }
    releaseCount.textContent = "Release feed unavailable";
  }

  async function loadDistribution() {
    updateSourceArchives();
    let releases;
    try {
      releases = await fetchJson(`${API}/releases?per_page=20`);
    } catch {
      showReleaseError("GitHub release information could not be loaded.");
      releaseList.setAttribute("aria-busy", "false");
      return;
    }
    if (!Array.isArray(releases)) {
      showReleaseError("GitHub returned an unreadable release list.");
      releaseList.setAttribute("aria-busy", "false");
      return;
    }
    const availableReleases = releases.filter((item) => item && typeof item === "object").slice(0, 20);
    if (!availableReleases.length) {
      renderEmptyReleases();
    } else {
      releaseList.replaceChildren(...availableReleases.map(renderRelease));
      releaseStatus.textContent = `${availableReleases.length} published release${availableReleases.length === 1 ? "" : "s"} loaded from GitHub.`;
      releaseCount.textContent = `${availableReleases.length} release${availableReleases.length === 1 ? "" : "s"}`;
    }
    releaseList.setAttribute("aria-busy", "false");
  }

  document.querySelector("#copy-build-command")?.addEventListener("click", async () => {
    const status = document.querySelector("#downloads-copy-status");
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(document.querySelector("#build-command").textContent);
      if (status) status.textContent = "Build commands copied.";
    } catch {
      if (status) status.textContent = "Clipboard unavailable; select the commands to copy them.";
    }
  });

  if (releaseList && releaseStatus && releaseCount) {
    void loadDistribution().catch(() => {
      showReleaseError("GitHub release information could not be loaded.");
      releaseList.setAttribute("aria-busy", "false");
    });
  }
})();
