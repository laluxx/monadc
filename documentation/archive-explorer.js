(() => {
  const root = document.querySelector("#archive-explorer");
  if (!root) return;

  const title = document.querySelector("#archive-title");
  const status = document.querySelector("#archive-status");
  const fileCount = document.querySelector("#archive-file-count");
  const directoryCount = document.querySelector("#archive-directory-count");
  const linkCount = document.querySelector("#archive-link-count");
  const unpackedSize = document.querySelector("#archive-unpacked-size");
  const breadcrumbs = document.querySelector("#archive-breadcrumbs");
  const filter = document.querySelector("#archive-filter");
  const listingHeading = document.querySelector("#archive-listing-heading");
  const visibleCount = document.querySelector("#archive-visible-count");
  const entryList = document.querySelector("#archive-entry-list");
  const emptyList = document.querySelector("#archive-empty");
  const loadMore = document.querySelector("#archive-load-more");
  const memberTitle = document.querySelector("#archive-member-title");
  const memberType = document.querySelector("#archive-member-type");
  const memberDownload = document.querySelector("#archive-download-member");
  const memberMetadata = document.querySelector("#archive-member-metadata");
  const memberSize = document.querySelector("#archive-member-size");
  const memberModified = document.querySelector("#archive-member-modified");
  const memberMode = document.querySelector("#archive-member-mode");
  const memberOwner = document.querySelector("#archive-member-owner");
  const memberEmpty = document.querySelector("#archive-member-empty");
  const memberMessage = document.querySelector("#archive-member-message");
  const foldedSections = document.querySelector("#archive-folded-sections");
  const memberText = document.querySelector("#archive-member-text");
  const memberCode = document.querySelector("#archive-member-code");

  const PAGE_SIZE = 200;
  const MAX_FOLDED_SECTIONS = 300;
  const state = {
    path: "",
    currentDirectory: "",
    entries: [],
    directories: new Map(),
    itemsByKey: new Map(),
    allItems: [],
    allItemKeys: new Set(),
    selectedKey: "",
    renderLimit: PAGE_SIZE,
    catalogRequest: 0,
    memberRequest: 0,
    catalogController: null,
    memberController: null,
  };

  function supports(path) {
    return /\.(?:tar|tar\.gz|tgz|tar\.bz2|tbz|tbz2|tar\.xz|txz)$/i.test(String(path || ""));
  }

  function archiveUrl(path) {
    return `/__api/archive?${new URLSearchParams({ path })}`;
  }

  function memberUrl(path, index, download = false) {
    const query = new URLSearchParams({ path, index: String(index) });
    if (download) query.set("download", "1");
    return `/__api/archive-member?${query}`;
  }

  function formatSize(size) {
    if (!Number.isFinite(size) || size < 0) return "—";
    if (size < 1024) return `${size} B`;
    if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KiB`;
    if (size < 1024 * 1024 * 1024) return `${(size / (1024 * 1024)).toFixed(1)} MiB`;
    return `${(size / (1024 * 1024 * 1024)).toFixed(2)} GiB`;
  }

  function formatDate(timestamp) {
    if (!Number.isFinite(timestamp)) return "Unknown";
    const date = new Date(timestamp * 1000);
    return Number.isNaN(date.getTime())
      ? "Unknown"
      : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
  }

  function folderItem(path, label, entry = null, unsafe = false) {
    return {
      key: `directory:${path}`,
      path,
      label,
      type: "directory",
      entry,
      unsafe,
      isDirectory: true,
    };
  }

  function entryParts(name) {
    const absolute = name.startsWith("/") || name.includes("\\");
    const parts = name.split("/").filter((part) => part && part !== ".");
    return {
      parts,
      unsafe: absolute || parts.includes(".."),
    };
  }

  function addItem(parent, item) {
    const existing = state.itemsByKey.get(item.key);
    if (existing) return existing;
    const children = state.directories.get(parent) || [];
    children.push(item);
    state.itemsByKey.set(item.key, item);
    state.directories.set(parent, children);
    return item;
  }

  function trackItem(item) {
    if (state.allItemKeys.has(item.key)) return;
    state.allItemKeys.add(item.key);
    state.allItems.push(item);
  }

  function buildTree(entries) {
    state.directories = new Map([["", []]]);
    state.itemsByKey = new Map();
    state.allItems = [];
    state.allItemKeys = new Set();
    for (const entry of entries) {
      const name = String(entry.name || "");
      const { parts, unsafe } = entryParts(name);
      if (!parts.length) continue;
      if (unsafe) {
        const item = {
          key: `member:${entry.index}`,
          path: name,
          label: name,
          type: entry.type,
          entry,
          unsafe: true,
          isDirectory: false,
        };
        addItem("", item);
        trackItem(item);
        continue;
      }

      let parent = "";
      for (const part of parts.slice(0, -1)) {
        const directoryPath = parent ? `${parent}/${part}` : part;
        if (!state.directories.has(directoryPath)) state.directories.set(directoryPath, []);
        const child = folderItem(directoryPath, part);
        const indexedChild = addItem(parent, child);
        trackItem(indexedChild);
        parent = directoryPath;
      }

      const label = parts.at(-1);
      if (entry.type === "directory") {
        const directoryPath = parent ? `${parent}/${label}` : label;
        if (!state.directories.has(directoryPath)) state.directories.set(directoryPath, []);
        const item = folderItem(directoryPath, label, entry);
        const indexedItem = addItem(parent, item);
        if (!indexedItem.entry) indexedItem.entry = entry;
        trackItem(indexedItem);
      } else {
        const item = {
          key: `member:${entry.index}`,
          path: name,
          label,
          type: entry.type,
          entry,
          unsafe: false,
          isDirectory: false,
        };
        addItem(parent, item);
        trackItem(item);
      }
    }
  }

  function clearMemberPreview() {
    state.memberRequest += 1;
    state.memberController?.abort();
    state.memberController = null;
    memberMetadata.hidden = true;
    memberDownload.hidden = true;
    memberEmpty.hidden = false;
    memberMessage.hidden = true;
    memberMessage.textContent = "";
    foldedSections.replaceChildren();
    foldedSections.hidden = true;
    memberCode.replaceChildren();
    memberText.hidden = true;
  }

  function renderBreadcrumbs() {
    breadcrumbs.replaceChildren();
    const rootButton = document.createElement("button");
    rootButton.type = "button";
    rootButton.className = "archive-breadcrumb";
    rootButton.textContent = "Archive root";
    rootButton.addEventListener("click", () => navigateDirectory(""));
    breadcrumbs.append(rootButton);

    const parts = state.currentDirectory ? state.currentDirectory.split("/") : [];
    let path = "";
    for (const part of parts) {
      const separator = document.createElement("span");
      separator.className = "archive-breadcrumb-separator";
      separator.setAttribute("aria-hidden", "true");
      separator.textContent = "/";
      breadcrumbs.append(separator);
      path = path ? `${path}/${part}` : part;
      const breadcrumbPath = path;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "archive-breadcrumb";
      button.textContent = part;
      button.addEventListener("click", () => navigateDirectory(breadcrumbPath));
      breadcrumbs.append(button);
    }
  }

  function sortItems(items) {
    return [...items].sort((left, right) => {
      if (left.isDirectory !== right.isDirectory) return left.isDirectory ? -1 : 1;
      return left.label.localeCompare(right.label, undefined, { numeric: true, sensitivity: "base" })
        || left.key.localeCompare(right.key);
    });
  }

  function itemKindLabel(item) {
    if (item.unsafe) return "Unsafe path";
    if (item.type === "directory") return "Folder";
    if (item.type === "symbolic-link") return "Symbolic link";
    if (item.type === "hard-link") return "Hard link";
    if (item.type === "fifo") return "FIFO";
    if (item.type === "character-device") return "Character device";
    if (item.type === "block-device") return "Block device";
    if (item.type === "special") return "Special entry";
    return "File";
  }

  function renderEntry(item) {
    const row = document.createElement("div");
    row.className = "archive-entry-row";
    row.setAttribute("role", "listitem");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "archive-entry-button";
    button.dataset.archiveKey = item.key;
    button.setAttribute("aria-current", state.selectedKey === item.key ? "true" : "false");
    const icon = document.createElement("span");
    icon.className = "archive-entry-icon";
    icon.dataset.kind = item.isDirectory ? "directory" : item.type;
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = item.isDirectory ? "▰" : item.type === "symbolic-link" || item.type === "hard-link" ? "↗" : "·";
    const name = document.createElement("span");
    name.className = "archive-entry-name";
    name.textContent = item.label;
    name.title = item.path;
    const detail = document.createElement("span");
    detail.className = "archive-entry-detail";
    detail.textContent = item.isDirectory ? "Folder" : item.type === "file" ? formatSize(item.entry.size) : itemKindLabel(item);
    button.append(icon, name, detail);
    row.append(button);
    return row;
  }

  function renderList() {
    renderBreadcrumbs();
    const query = filter.value.trim().toLocaleLowerCase();
    listingHeading.textContent = query
      ? "Matching members"
      : state.currentDirectory || "Archive root";
    const source = query
      ? state.allItems.filter((item) => `${item.path} ${item.type}`.toLocaleLowerCase().includes(query))
      : state.directories.get(state.currentDirectory) || [];
    const items = sortItems(source);
    const visible = items.slice(0, state.renderLimit);
    entryList.replaceChildren(...visible.map(renderEntry));
    emptyList.hidden = items.length !== 0;
    visibleCount.textContent = query
      ? `${items.length.toLocaleString()} matches`
      : `${items.length.toLocaleString()} entries`;
    loadMore.hidden = visible.length >= items.length;
    loadMore.textContent = `Load ${Math.min(PAGE_SIZE, items.length - visible.length).toLocaleString()} more`;
  }

  function navigateDirectory(path) {
    if (!state.directories.has(path)) return;
    state.currentDirectory = path;
    state.selectedKey = "";
    state.renderLimit = PAGE_SIZE;
    filter.value = "";
    clearMemberPreview();
    memberTitle.textContent = path ? path.split("/").at(-1) : "Choose a file to inspect";
    memberType.textContent = "READY";
    renderList();
  }

  function setMemberMessage(text) {
    memberEmpty.hidden = true;
    memberMessage.textContent = text;
    memberMessage.hidden = false;
  }

  function renderFoldableText(content, path) {
    const lines = content.split("\n");
    let matches = [];
    if (/\.(?:el|elisp)$/i.test(path)) {
      matches = lines.flatMap((line, index) => {
        const match = line.match(/^;;;\s+([^:\n]{1,80}):\s*$/u);
        return match ? [{ index, level: 1, title: match[1].trim() }] : [];
      });
    } else if (/\.org$/i.test(path)) {
      matches = lines.flatMap((line, index) => {
        const match = line.match(/^(\*{1,6})\s+(.+?)\s*$/u);
        return match ? [{ index, level: match[1].length, title: match[2] }] : [];
      });
    } else if (/\.(?:md|markdown)$/i.test(path)) {
      matches = lines.flatMap((line, index) => {
        const match = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/u);
        return match ? [{ index, level: match[1].length, title: match[2] }] : [];
      });
    }
    if (!matches.length) return false;
    if (matches.length > MAX_FOLDED_SECTIONS) {
      setMemberMessage("This file has too many section markers for a folded preview. Use Download member to read the original safely.");
      return true;
    }

    foldedSections.replaceChildren();
    const first = matches[0];
    if (first.index > 0) {
      foldedSections.append(makeCodeBlock(lines.slice(0, first.index).join("\n"), path));
    }
    for (let index = 0; index < matches.length; index += 1) {
      const heading = matches[index];
      const next = matches[index + 1];
      const section = document.createElement("details");
      section.className = "archive-source-section";
      section.open = true;
      const summary = document.createElement("summary");
      summary.textContent = heading.title;
      summary.setAttribute("aria-label", `Toggle ${heading.title}`);
      const body = document.createElement("div");
      body.className = "archive-source-section-body";
      const sectionText = lines.slice(heading.index + 1, next ? next.index : lines.length).join("\n");
      body.append(makeCodeBlock(sectionText, path));
      section.append(summary, body);
      section.addEventListener("toggle", () => {
        body.hidden = !section.open;
      });
      foldedSections.append(section);
    }
    memberEmpty.hidden = true;
    memberMessage.hidden = true;
    foldedSections.hidden = false;
    memberText.hidden = true;
    return true;
  }

  function makeCodeBlock(content, path) {
    const pre = document.createElement("pre");
    pre.className = "archive-source-code";
    const code = document.createElement("code");
    code.dataset.language = path.split(".").at(-1).toLowerCase();
    code.textContent = content;
    pre.append(code);
    return pre;
  }

  function selectMember(item) {
    state.selectedKey = item.key;
    renderList();
    clearMemberPreview();
    memberTitle.textContent = item.path;
    memberType.textContent = itemKindLabel(item).toUpperCase();
    memberEmpty.hidden = item.type === "file";
    memberMetadata.hidden = false;
    memberSize.textContent = item.type === "file" ? formatSize(item.entry.size) : "—";
    memberModified.textContent = formatDate(item.entry.mtime);
    memberMode.textContent = Number.isInteger(item.entry.mode) ? item.entry.mode.toString(8).padStart(3, "0") : "—";
    const owner = item.entry.user || String(item.entry.uid ?? "unknown");
    const group = item.entry.group || String(item.entry.gid ?? "unknown");
    memberOwner.textContent = `${owner} / ${group}`;

    if (item.type !== "file") {
      if (item.entry.link) {
        memberEmpty.textContent = `${itemKindLabel(item)} · target: ${item.entry.link}. Links are displayed, never followed.`;
      } else if (item.unsafe) {
        memberEmpty.textContent = "This member uses an absolute or parent-relative path. It is shown for inspection and is never extracted.";
      } else {
        memberEmpty.textContent = "This archive entry is metadata only; special files are never opened or extracted.";
      }
      memberEmpty.hidden = false;
      return;
    }

    memberEmpty.hidden = true;
    memberDownload.href = memberUrl(state.path, item.entry.index, true);
    memberDownload.download = item.label.split("/").at(-1) || "archive-member";
    memberDownload.hidden = false;
    memberMessage.textContent = "Opening member preview…";
    memberMessage.hidden = false;
    const requestId = ++state.memberRequest;
    state.memberController = new AbortController();
    void fetch(memberUrl(state.path, item.entry.index), {
      cache: "no-store",
      signal: state.memberController.signal,
    }).then(async (response) => {
      const payload = await response.json();
      if (requestId !== state.memberRequest) return;
      if (!response.ok) {
        setMemberMessage(payload.error || "The member could not be previewed. Use Download member for the original.");
        return;
      }
      if (payload.kind === "binary") {
        setMemberMessage("Binary member · no in-page text preview. Download the original member to open it locally.");
        return;
      }
      if (renderFoldableText(payload.content || "", item.path)) return;
      memberMessage.hidden = true;
      memberEmpty.hidden = true;
      memberText.hidden = false;
      memberCode.textContent = payload.content || "";
      if (/\.(?:mon|wisp)$/i.test(item.path) && payload.content.length <= 192 * 1024 && window.MonadSyntax) {
        window.MonadSyntax.highlight(memberCode, payload.content, {
          glyphs: window.MonadUnicode?.glyphs() || [],
        });
      }
    }).catch((error) => {
      if (error.name === "AbortError" || requestId !== state.memberRequest) return;
      setMemberMessage(error.message || "The member preview request failed.");
    });
  }

  async function open(path) {
    if (!supports(path)) return false;
    state.catalogRequest += 1;
    state.catalogController?.abort();
    state.memberController?.abort();
    state.path = path;
    state.currentDirectory = "";
    state.entries = [];
    state.selectedKey = "";
    state.renderLimit = PAGE_SIZE;
    root.hidden = false;
    title.textContent = path.split("/").at(-1) || path;
    status.textContent = "Indexing archive members…";
    filter.value = "";
    fileCount.textContent = "—";
    directoryCount.textContent = "—";
    linkCount.textContent = "—";
    unpackedSize.textContent = "—";
    clearMemberPreview();
    memberTitle.textContent = "Choose a file to inspect";
    memberType.textContent = "READY";
    renderList();

    const requestId = state.catalogRequest;
    state.catalogController = new AbortController();
    try {
      const response = await fetch(archiveUrl(path), {
        cache: "no-store",
        signal: state.catalogController.signal,
      });
      const payload = await response.json();
      if (requestId !== state.catalogRequest) return false;
      if (!response.ok) throw new Error(payload.error || `Archive request failed (${response.status}).`);
      state.entries = Array.isArray(payload.entries) ? payload.entries : [];
      buildTree(state.entries);
      fileCount.textContent = Number(payload.files || 0).toLocaleString();
      directoryCount.textContent = String(Math.max(0, state.directories.size - 1));
      linkCount.textContent = Number(payload.links || 0).toLocaleString();
      unpackedSize.textContent = formatSize(payload.totalUncompressedSize);
      status.textContent = payload.truncated
        ? `First ${state.entries.length.toLocaleString()} members indexed · narrow by path; later members are beyond the ${Number(payload.memberLimit).toLocaleString()}-entry safety limit.`
        : `${state.entries.length.toLocaleString()} members · read-only · nothing is extracted.`;
      renderList();
      return true;
    } catch (error) {
      if (error.name === "AbortError" || requestId !== state.catalogRequest) return false;
      status.textContent = error.message || "The archive could not be indexed.";
      entryList.replaceChildren();
      emptyList.hidden = false;
      emptyList.textContent = "No archive entries are available.";
      return false;
    }
  }

  function close() {
    state.catalogRequest += 1;
    state.memberRequest += 1;
    state.catalogController?.abort();
    state.memberController?.abort();
    state.catalogController = null;
    state.memberController = null;
    root.hidden = true;
  }

  filter.addEventListener("input", () => {
    state.renderLimit = PAGE_SIZE;
    renderList();
  });
  entryList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-archive-key]");
    if (!button) return;
    const item = state.allItems.find((candidate) => candidate.key === button.dataset.archiveKey);
    if (!item) return;
    if (item.isDirectory) navigateDirectory(item.path);
    else selectMember(item);
  });
  loadMore.addEventListener("click", () => {
    state.renderLimit += PAGE_SIZE;
    renderList();
  });

  window.MonadArchiveExplorer = Object.freeze({
    supports,
    open,
    close,
    element: root,
  });
})();
