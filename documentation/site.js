const navLinks = [...document.querySelectorAll(".nav-link[data-search]")];
const sidebar = document.querySelector("#sidebar");
const menuToggle = document.querySelector(".menu-toggle");
const coreSearchForm = document.querySelector("#core-search-form");
const coreSearchQuery = document.querySelector("#core-search-query");
const coreSearchStatus = document.querySelector("#core-search-status");
const coreSearchResults = document.querySelector("#core-search-results");
const coreSearchExamples = document.querySelector("#core-search-examples");
const coreDirectorySection = document.querySelector(".core-directory");
const coreDirectory = document.querySelector("#core-directory-list");
const coreDirectoryStatus = document.querySelector("#core-directory-status");
const equationPreview = document.querySelector("#equation-preview");
const projectStatsStatus = document.querySelector("#project-stats-status");
const changelogStatus = document.querySelector("#changelog-status");
const changelogList = document.querySelector("#changelog-list");
const blogStatus = document.querySelector("#blog-status");
const blogPostList = document.querySelector("#blog-post-list");
const blogComposeForm = document.querySelector("#blog-compose-form");
const blogPublishStatus = document.querySelector("#blog-publish-status");
function prefersReducedMotion() {
  return window.MonadSettings?.prefersReducedMotion?.()
    ?? window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

window.MonadMath?.render(equationPreview);

if (menuToggle && sidebar) {
  menuToggle.addEventListener("click", () => {
    const isOpen = sidebar.classList.toggle("open");
    menuToggle.setAttribute("aria-expanded", String(isOpen));
  });

  sidebar.addEventListener("click", (event) => {
    if (event.target.closest("a") && window.matchMedia("(max-width: 820px)").matches) {
      sidebar.classList.remove("open");
      menuToggle.setAttribute("aria-expanded", "false");
    }
  });
}

const sections = [...document.querySelectorAll("main section[id]")];
if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        for (const link of navLinks) {
          link.classList.toggle(
            "active",
            link.hash === `#${entry.target.id}`,
          );
        }
      }
    },
    { rootMargin: "-20% 0px -65% 0px" },
  );

  for (const section of sections) observer.observe(section);
}

const siteFrame = document.querySelector(".site-frame");
const sourcePane = document.querySelector("#source-split-pane");
const sourceFrame = document.querySelector("#source-editor-frame");
const sourcePaneKind = document.querySelector("#source-split-kind");
const sourcePanePath = document.querySelector("#source-split-path");
const sourcePaneClose = document.querySelector("#source-split-close");
const sourcePaneDivider = document.querySelector("#source-split-divider");
const sidebarElement = document.querySelector("#sidebar");
const guidePalette = document.querySelector("#guide-command-palette");
const guidePaletteInput = document.querySelector("#guide-palette-input");
const guidePaletteResults = document.querySelector("#guide-palette-results");
const guidePaletteHint = document.querySelector("#guide-palette-hint");
const guidePaletteButton = document.querySelector("#guide-command-button");
const pageSearchTrigger = document.querySelector("#doc-search-trigger");
const guideManualScopeToggle = document.querySelector("#guide-manual-current-chapter");
const guideManualScopePath = document.querySelector("#guide-manual-scope-path");
let blogPosts = [];
let cachedReaderId = "";
let sourceFrameReady = false;
let queuedSourceRequest = null;
let sourcePaneTrigger = null;
let activeSourceRequest = null;
let dragPointerId = null;
let guidePaletteItems = [];
let guidePaletteIndex = 0;
let projectFiles = null;
let projectFilesPromise = null;
let manualPages = [];
let coreSymbols = null;
let coreSymbolsPromise = null;
let coreDirectoryIndex = null;
let coreDirectoryFiles = null;
let coreSearchController = null;
let coreSearchTimer = 0;
let coreSearchGeneration = 0;
let coreSearchItems = [];
let coreSearchIndex = 0;
let guideManualSearchKey = "";
let guideManualSearchItems = [];
let guideManualSearchError = "";
let guideManualSearchPending = false;
let guideManualSearchTimer = 0;
let guideManualSearchRequest = 0;
let guideManualSearchController = null;
let textLayoutPromise = null;

function loadTextLayout() {
  if (!textLayoutPromise) {
    textLayoutPromise = import("./text-layout.js").catch(() => null);
  }
  return textLayoutPromise;
}

function observePretextBlocks(root, selector) {
  if (!root) return;
  void loadTextLayout().then((module) => {
    if (!module || !root.isConnected) return;
    module.observeTextBlocks(root.querySelectorAll(selector));
  });
}

function clearPretextBlocks(root) {
  window.MonadTextLayout?.clearTextBlocks(root);
}

function isHtmlPagePreviewFrame() {
  return window.parent !== window && window.frameElement?.id === "html-page-preview-frame";
}

function sourceRequestFromUrl(url) {
  if (url.origin !== window.location.origin) return null;
  if (url.pathname === "/documentation/editor.html") {
    const path = url.searchParams.get("path") || "";
    const folder = url.searchParams.get("folder") || "";
    return {
      kind: path || folder ? "source" : "workspace",
      url: url.href,
      path,
      folder,
      line: Number.parseInt(url.searchParams.get("line") || "1", 10) || 1,
      mode: url.searchParams.get("mode") || "",
      fragment: url.hash,
    };
  }
  if (url.pathname === "/documentation/reader.html") {
    return {
      kind: "manual",
      url: url.href,
      manual: url.searchParams.get("manual") || "index.html",
      search: url.searchParams.get("source") || "",
      path: `Documentation · ${url.searchParams.get("manual") || "index.html"}`,
      fragment: url.hash,
    };
  }
  if (
    url.pathname.startsWith("/documentation/reference/mark/")
  ) return null;

  if (url.pathname.endsWith("/") && url.pathname !== "/documentation/") {
    let folder;
    try { folder = decodeURIComponent(url.pathname).replace(/^\/+|\/+$/g, ""); }
    catch { return null; }
    if (folder && !folder.startsWith("documentation/")) {
      const editorUrl = new URL("/documentation/editor.html", window.location.origin);
      editorUrl.searchParams.set("folder", folder);
      return {
        kind: "source",
        url: editorUrl.href,
        path: "",
        folder,
        line: 1,
        mode: "",
        fragment: url.hash,
      };
    }
  }

  let path;
  try { path = decodeURIComponent(url.pathname).replace(/^\/+/, ""); }
  catch { return null; }
  if (!/\.(md|org|rst|txt|mon|c|h|py|js|css|html|json|jsonl|ya?ml|toml|sh|xml|svg|sql|cfg|conf|ini)$/i.test(path)) {
    return null;
  }

  const editorUrl = new URL("/documentation/editor.html", window.location.origin);
  editorUrl.searchParams.set("path", path);
  editorUrl.searchParams.set("mode", "read");
  return {
    kind: "source",
    url: editorUrl.href,
    path,
    folder: "",
    line: 1,
    mode: "read",
    fragment: url.hash,
  };
}

function samePaneRoute(left, right) {
  if (!left || !right || left.kind !== right.kind) return false;
  if (left.kind === "manual") {
    return left.manual === right.manual
      && (left.search || "") === (right.search || "")
      && (left.fragment || "") === (right.fragment || "");
  }
  if (left.kind === "workspace") return true;
  return left.path === right.path
    && left.folder === right.folder
    && (left.line || 1) === (right.line || 1)
    && (left.mode || "") === (right.mode || "")
    && (left.fragment || "") === (right.fragment || "");
}

function pushPaneHistoryRouteIfChanged(request, force = false) {
  if (!request || !siteFrame?.classList.contains("source-pane-open")) return;
  const currentUrl = history.state?.monadDocsPane?.url;
  if (!currentUrl) return;
  let currentRequest = null;
  try {
    currentRequest = sourceRequestFromUrl(new URL(currentUrl, window.location.origin));
  } catch {
    currentRequest = null;
  }
  if (samePaneRoute(currentRequest, request) && !force) return;
  const currentState = history.state && typeof history.state === "object" ? history.state : {};
  history.pushState(
    {
      ...currentState,
      monadDocsPane: {
        url: request.url,
        position: request.position || null,
      },
    },
    "",
    window.location.href,
  );
}

function updatePanePath(path) {
  if (!sourcePanePath) return;
  const value = String(path || "Source browser").replaceAll("\\", "/");
  sourcePanePath.replaceChildren();

  if (
    value === "Source browser"
    || value.startsWith("Documentation ·")
    || value.startsWith("Rendered page ·")
  ) {
    const label = document.createElement("span");
    label.className = "source-split-path-label";
    label.textContent = value;
    sourcePanePath.append(label);
    return;
  }

  const isDirectory = value.endsWith("/");
  const segments = value.split("/").filter(Boolean);
  const addCrumb = (label, { folder = null, file = null, current = false } = {}) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "source-split-breadcrumb";
    button.textContent = label;
    if (folder !== null) {
      button.dataset.folder = folder;
      button.setAttribute("aria-label", `Open ${folder ? `${folder}/` : "repository root"}`);
      button.title = folder ? `Browse ${folder}/` : "Browse repository root";
    }
    if (file) {
      button.dataset.path = file;
      button.setAttribute("aria-label", `Open ${file}`);
      button.title = `Open ${file}`;
    }
    if (current) button.setAttribute("aria-current", "page");
    sourcePanePath.append(button);
  };
  const addSeparator = () => {
    const separator = document.createElement("span");
    separator.className = "source-split-breadcrumb-separator";
    separator.setAttribute("aria-hidden", "true");
    separator.textContent = "/";
    sourcePanePath.append(separator);
  };

  if (!segments.length) {
    addCrumb("Project", { folder: "", current: true });
    return;
  }
  addCrumb("Project", { folder: "" });
  for (let index = 0; index < segments.length; index += 1) {
    const currentPath = segments.slice(0, index + 1).join("/");
    const last = index === segments.length - 1;
    addSeparator();
    if (last && !isDirectory) {
      addCrumb(segments[index], { file: segments.join("/"), current: true });
    } else {
      addCrumb(segments[index], { folder: currentPath, current: last });
    }
  }
}

function refreshGuideManualScope() {
  if (!guideManualScopeToggle) return;
  const manual = activeSourceRequest?.kind === "manual" ? activeSourceRequest.manual : "";
  guideManualScopeToggle.disabled = !manual;
  guideManualScopeToggle.title = manual
    ? `Search only ${manual}`
    : "Open a documentation chapter to use chapter-scoped search";
  if (guideManualScopePath) {
    guideManualScopePath.textContent = manual || "Open a documentation chapter to enable";
  }
}

function updatePaneChrome(request = activeSourceRequest) {
  const kind = request?.kind || "source";
  const isManual = kind === "manual";
  const isWorkspace = kind === "workspace";
  const path = request?.path || "";
  const isRenderedPage = kind === "source" && request?.mode === "read" && /\.html?$/i.test(path);
  const isDocumentReader = kind === "source"
    && request?.mode === "read"
    && /\.(md|org|rst)$/i.test(path);
  if (sourcePaneKind) {
    sourcePaneKind.textContent = isManual
      ? "LOCAL DOCUMENTATION"
      : isWorkspace
        ? "LOCAL PROJECT FILES"
        : isRenderedPage
          ? "RENDERED PROJECT PAGE"
          : isDocumentReader
            ? "DOCUMENT READER"
            : "LOCAL SOURCE";
  }
  sourcePane?.setAttribute(
    "aria-label",
    isManual
      ? "Documentation reader pane"
      : isWorkspace
        ? "Project source browser pane"
        : isRenderedPage
          ? "Rendered project page pane"
          : isDocumentReader
            ? "Document reading pane"
            : "Source browser pane",
  );
  sourceFrame?.setAttribute(
    "title",
    isManual
      ? "Offline documentation reader"
      : isWorkspace
        ? "Monad project source browser"
        : isRenderedPage
          ? `${path} · rendered project page`
          : isDocumentReader
            ? `${path} · document reading view`
            : "Monad source browser",
  );
  const closeLabel = isManual
    ? "Close documentation pane"
    : isRenderedPage
      ? "Close rendered page pane"
      : isDocumentReader
        ? "Close document reader pane"
        : "Close source pane";
  sourcePaneClose?.setAttribute("aria-label", closeLabel);
  sourcePaneClose?.setAttribute("title", closeLabel);
  sourcePaneDivider?.setAttribute(
    "aria-label",
    isManual
      ? "Resize documentation pane"
      : isRenderedPage
        ? "Resize rendered page pane"
        : isDocumentReader
          ? "Resize document reader pane"
          : "Resize source pane",
  );
}

function openSourcePane(anchor, request, options = {}) {
  if (isHtmlPagePreviewFrame()) {
    window.parent.postMessage(requestMessage(request), window.location.origin);
    return;
  }
  if (window.MonadSettings?.getPreference("source-open-mode") === "page") {
    window.location.assign(request.url);
    return;
  }

  if (!siteFrame || !sourcePane || !sourceFrame) {
    window.location.assign(request.url);
    return;
  }

  if (
    window.innerWidth > 820
    && !siteFrame.style.getPropertyValue("--source-pane-width")
  ) {
    setSourcePaneWidth(defaultSourcePaneWidth());
  }
  if (!splitLayoutFits()) {
    window.location.assign(request.url);
    return;
  }

  const paneAlreadyOpen = siteFrame.classList.contains("source-pane-open");
  if (options.history !== false && history.state?.monadDocsPane?.url !== request.url) {
    const currentState = history.state && typeof history.state === "object" ? history.state : {};
    history.pushState(
      {
        ...currentState,
        monadDocsPane: {
          url: request.url,
          position: request.position || null,
        },
      },
      "",
      window.location.href,
    );
  }
  activeSourceRequest = request;
  refreshGuideManualScope();
  updatePaneChrome(request);

  const activeElement = document.activeElement;
  if (!paneAlreadyOpen) {
    sourcePaneTrigger = anchor?.isConnected
      ? anchor
      : activeElement instanceof HTMLElement && activeElement !== document.body
        ? activeElement
        : guidePaletteButton;
  }
  sourcePane.inert = false;
  sourcePane.setAttribute("aria-hidden", "false");
  siteFrame.classList.add("source-pane-open");
  updatePanePath(request.path || (request.folder ? `${request.folder}/` : "Source browser"));

  if (sourceFrame.getAttribute("src") === "about:blank") {
    sourceFrameReady = false;
    sourceFrame.src = request.url;
    focusSourceFrame();
    return;
  }

  if (!sourceFrameReady) {
    queuedSourceRequest = request;
    focusSourceFrame();
    return;
  }

  if (!request.path && !request.folder && request.kind !== "manual" && request.kind !== "workspace") {
    focusSourceFrame();
    return;
  }

  sourceFrame.contentWindow.postMessage(
    requestMessage(request),
    window.location.origin,
  );
  focusSourceFrame();
}

function requestMessage(request) {
  if (request.kind === "workspace") return { type: "monad-docs-open-workspace" };
  if (request.kind === "manual") {
    return {
      type: "monad-docs-open-manual",
      manual: request.manual,
      search: request.search || "",
      fragment: request.fragment || "",
    };
  }
  return {
    type: request.path ? "monad-docs-open-file" : "monad-docs-open-folder",
    path: request.path,
    folder: request.folder,
    line: request.line,
    mode: request.mode,
    fragment: request.fragment,
    position: request.position || null,
  };
}

function closeSourcePane(fromHistory = false) {
  if (!siteFrame || !sourcePane || !siteFrame.classList.contains("source-pane-open")) return;
  if (!fromHistory && history.state?.monadDocsPane?.url) {
    history.back();
    return;
  }
  siteFrame.classList.remove("source-pane-open");
  sourcePane.inert = true;
  sourcePane.setAttribute("aria-hidden", "true");
  activeSourceRequest = null;
  refreshGuideManualScope();
  updatePaneChrome(null);
  const returnFocusTarget = sourcePaneTrigger?.isConnected ? sourcePaneTrigger : guidePaletteButton;
  sourcePaneTrigger = null;
  returnFocusTarget?.focus({ preventScroll: true });
}

function sourcePaneLimits() {
  const mobile = window.matchMedia("(max-width: 820px)").matches;
  const minimum = mobile ? Math.min(320, window.innerWidth) : 360;
  const sidebarWidth = mobile ? 0 : sidebarElement?.getBoundingClientRect().width || 0;
  const roomForGuide = window.innerWidth - sidebarWidth - 680;
  const maximum = mobile
    ? window.innerWidth * 0.9
    : Math.max(minimum, Math.min(900, window.innerWidth * 0.78, roomForGuide));
  return { minimum, maximum };
}

function defaultSourcePaneWidth() {
  const { minimum, maximum } = sourcePaneLimits();
  const preferred = Number.parseFloat(
    window.getComputedStyle(document.documentElement)
      .getPropertyValue("--preferred-source-pane-width"),
  );
  const width = Number.isFinite(preferred)
    ? preferred
    : Math.min(window.innerWidth * 0.52, 760);
  return Math.min(Math.max(width, minimum), maximum);
}

function splitLayoutFits(width = window.innerWidth) {
  if (width <= 820) return false;
  const sidebarWidth = sidebarElement?.getBoundingClientRect().width || 0;
  const styledWidth = Number.parseFloat(siteFrame?.style.getPropertyValue("--source-pane-width") || "");
  const paneWidth = Number.isFinite(styledWidth) && styledWidth > 0
    ? styledWidth
    : defaultSourcePaneWidth();
  return width - sidebarWidth - paneWidth >= 680;
}

function setSourcePaneWidth(width) {
  if (!siteFrame || !sourcePaneDivider) return;
  const { minimum, maximum } = sourcePaneLimits();
  const nextWidth = Math.round(Math.max(minimum, Math.min(maximum, width)));
  siteFrame.style.setProperty("--source-pane-width", `${nextWidth}px`);
  sourcePaneDivider.setAttribute("aria-valuemin", String(minimum));
  sourcePaneDivider.setAttribute("aria-valuemax", String(maximum));
  sourcePaneDivider.setAttribute("aria-valuenow", String(nextWidth));
  sourcePaneDivider.setAttribute("aria-valuetext", `${nextWidth} pixels`);
}

function currentSourcePaneWidth() {
  if (!sourcePane) return 640;
  return sourcePane.getBoundingClientRect().width || Math.min(window.innerWidth * 0.52, 760);
}

function focusSourceFrame() {
  if (!sourceFrame) return;
  sourceFrame.focus({ preventScroll: true });
  sourceFrame.contentWindow?.focus();
}

function sendQueuedSourceRequest(request) {
  if (!request || !sourceFrame?.contentWindow) return;
  if (!request.path && !request.folder && request.kind !== "manual" && request.kind !== "workspace") return;
  sourceFrame.contentWindow.postMessage(requestMessage(request), window.location.origin);
}

if (sourceFrame) {
  sourceFrame.addEventListener("load", () => {
    sourceFrameReady = false;
  });
}

function restoreSourcePaneFromHistory(state) {
  const route = state?.monadDocsPane?.url;
  if (typeof route !== "string") {
    closeSourcePane(true);
    return;
  }
  let request;
  try {
    request = sourceRequestFromUrl(new URL(route, window.location.origin));
  } catch {
    request = null;
  }
  if (request) {
    request.position = state.monadDocsPane.position || null;
    openSourcePane(null, request, { history: false });
  }
  else closeSourcePane(true);
}

window.addEventListener("popstate", (event) => {
  restoreSourcePaneFromHistory(event.state);
});
window.addEventListener("monad-settings-change", (event) => {
  if (
    event.detail?.preference === "source-pane-width"
    && siteFrame?.classList.contains("source-pane-open")
  ) {
    setSourcePaneWidth(defaultSourcePaneWidth());
  }
});
if (history.state?.monadDocsPane?.url) {
  restoreSourcePaneFromHistory(history.state);
}

window.addEventListener("message", (event) => {
  if (event.origin !== window.location.origin || event.source !== sourceFrame?.contentWindow) return;
  if (event.data?.type === "monad-docs-editor-ready") {
    sourceFrameReady = true;
    if (activeSourceRequest?.kind === "manual") {
      updatePanePath(activeSourceRequest.path || `Documentation · ${activeSourceRequest.manual}`);
    } else if (event.data.path) {
      updatePanePath(event.data.path);
    } else if (event.data.folder !== undefined) {
      updatePanePath(event.data.folder ? `${event.data.folder}/` : "Repository root");
    }
    updatePaneChrome(activeSourceRequest);
    const request = queuedSourceRequest;
    queuedSourceRequest = null;
    if (request) sendQueuedSourceRequest(request);
  } else if (event.data?.type === "monad-docs-source-position") {
    const position = event.data.position;
    if (
      !position
      || typeof position !== "object"
      || typeof position.path !== "string"
      || !Number.isFinite(Number(position.selectionStart))
      || !Number.isFinite(Number(position.scrollTop))
    ) return;
    const currentState = history.state && typeof history.state === "object" ? history.state : {};
    const pane = currentState.monadDocsPane;
    if (!pane?.url) return;
    const nextPane = { ...pane, position };
    history.replaceState(
      { ...currentState, monadDocsPane: nextPane },
      "",
      window.location.href,
    );
    if (activeSourceRequest) activeSourceRequest = { ...activeSourceRequest, position };
  } else if (event.data?.type === "monad-docs-file-opened") {
    updatePanePath(event.data.path);
    if (activeSourceRequest && activeSourceRequest.kind !== "manual" && event.data.path) {
      const mode = event.data.mode || activeSourceRequest.mode || "read";
      const url = new URL("/documentation/editor.html", window.location.origin);
      url.searchParams.set("path", event.data.path);
      const line = Math.max(1, Number.parseInt(event.data.line, 10) || activeSourceRequest.line || 1);
      url.searchParams.set("line", String(line));
      url.searchParams.set("mode", mode);
      if (event.data.fragment || activeSourceRequest.fragment) {
        url.hash = event.data.fragment || activeSourceRequest.fragment;
      }
      const nextRequest = {
        ...activeSourceRequest,
        kind: "source",
        path: event.data.path,
        folder: "",
        line,
        mode,
        fragment: url.hash,
        url: url.href,
        position: event.data.position || null,
      };
      pushPaneHistoryRouteIfChanged(nextRequest, event.data.definitionNavigation === true);
      activeSourceRequest = nextRequest;
      updatePaneChrome(activeSourceRequest);
    }
  } else if (event.data?.type === "monad-docs-folder-opened") {
    updatePanePath(event.data.folder ? `${event.data.folder}/` : "Repository root");
    if (activeSourceRequest && activeSourceRequest.kind !== "manual") {
      const url = new URL("/documentation/editor.html", window.location.origin);
      url.searchParams.set("folder", event.data.folder);
      const nextRequest = {
        ...activeSourceRequest,
        kind: "source",
        path: "",
        folder: event.data.folder,
        line: 1,
        fragment: "",
        url: url.href,
      };
      pushPaneHistoryRouteIfChanged(nextRequest);
      activeSourceRequest = nextRequest;
      updatePaneChrome(activeSourceRequest);
    }
  } else if (event.data?.type === "monad-docs-manual-opened") {
    const manual = event.data.manual || "index.html";
    const search = event.data.search || "";
    const path = event.data.path || `Documentation · ${manual}`;
    const url = new URL("/documentation/reader.html", window.location.origin);
    url.searchParams.set("manual", manual);
    if (search) url.searchParams.set("source", search);
    if (event.data.fragment) url.hash = event.data.fragment;
    const nextRequest = { kind: "manual", url: url.href, manual, search, path, fragment: url.hash };
    pushPaneHistoryRouteIfChanged(nextRequest);
    activeSourceRequest = nextRequest;
    updatePanePath(path);
    refreshGuideManualScope();
    updatePaneChrome(activeSourceRequest);
    if (guidePalette?.open) renderGuidePalette();
  } else if (event.data?.type === "monad-docs-workspace-opened") {
    const url = new URL("/documentation/editor.html", window.location.origin);
    const nextRequest = {
      kind: "workspace",
      url: url.href,
      path: "Source browser",
      folder: "",
      mode: "",
    };
    pushPaneHistoryRouteIfChanged(nextRequest);
    activeSourceRequest = nextRequest;
    updatePanePath("Source browser");
    updatePaneChrome(activeSourceRequest);
  } else if (event.data?.type === "monad-docs-manual-catalog" && Array.isArray(event.data.pages)) {
    manualPages = event.data.pages.filter((page) =>
      page && typeof page.path === "string" && typeof page.label === "string");
    if (guidePalette?.open) renderGuidePalette();
  } else if (event.data?.type === "monad-docs-open-palette") {
    openGuidePalette(typeof event.data.query === "string" ? event.data.query : "");
  } else if (event.data?.type === "monad-docs-theme-change") {
    window.MonadThemes?.apply(event.data.theme, { broadcast: false });
  } else if (event.data?.type === "monad-docs-close-pane") {
    closeSourcePane();
  } else if (event.data?.type === "monad-docs-open-shortcuts") {
    window.location.assign("/documentation/shortcuts.html");
  } else if (event.data?.type === "monad-docs-open-full-page" && typeof event.data.href === "string") {
    let url;
    try {
      url = new URL(event.data.href, window.location.origin);
    } catch {
      return;
    }
    if (url.origin !== window.location.origin || !url.pathname.startsWith("/documentation/")) return;
    window.location.assign(`${url.pathname}${url.search}${url.hash}`);
  }
});

document.addEventListener("click", (event) => {
  if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
    return;
  }
  const anchor = event.target.closest("a[href]");
  if (!anchor || anchor.hasAttribute("download") || (anchor.target && anchor.target !== "_self")) return;

  let url;
  try {
    url = new URL(anchor.href, window.location.href);
  } catch {
    return;
  }
  // HTML destinations, including the complete manual and the Source Desk
  // workspace, belong to the browser. Only an explicit source/deep link can
  // open the companion pane. Navigation commands use the same page contract.
  if (!window.MonadNavigationRouting?.shouldOpenPane(url.href, window.location.href, {
    intent: anchor.dataset.monadOpen || "",
    pageDestination: anchor.hasAttribute("data-destination"),
  })) return;
  const request = sourceRequestFromUrl(url);
  if (!request) return;

  event.preventDefault();
  if (window.MonadSettings?.getPreference("source-open-mode") === "page") {
    window.location.assign(request.url);
    return;
  }
  openSourcePane(anchor, request);
});

document.addEventListener("monad-docs-open-source", (event) => {
  if (event.defaultPrevented) return;
  const href = event.detail?.url;
  if (typeof href !== "string") return;

  let url;
  try {
    url = new URL(href, window.location.href);
  } catch {
    return;
  }
  if (url.origin !== window.location.origin) return;
  const request = sourceRequestFromUrl(url);
  if (!request) return;

  event.preventDefault();
  openSourcePane(event.detail.trigger || null, request);
});

if (sourcePanePath) {
  sourcePanePath.addEventListener("click", (event) => {
    const crumb = event.target.closest(".source-split-breadcrumb");
    if (!crumb) return;
    let request;
    if (crumb.dataset.folder !== undefined) {
      const folder = crumb.dataset.folder;
      const url = new URL("/documentation/editor.html", window.location.origin);
      if (folder) {
        url.searchParams.set("folder", folder);
        request = {
          kind: "source",
          url: url.href,
          path: "",
          folder,
          line: 1,
          mode: "",
          fragment: "",
        };
      } else {
        request = {
          kind: "workspace",
          url: url.href,
          path: "Source browser",
          folder: "",
          mode: "",
        };
      }
    } else if (crumb.dataset.path) {
      const path = crumb.dataset.path;
      const url = new URL("/documentation/editor.html", window.location.origin);
      url.searchParams.set("path", path);
      url.searchParams.set("line", "1");
      url.searchParams.set("mode", "read");
      request = {
        kind: "source",
        url: url.href,
        path,
        folder: "",
        line: 1,
        mode: "read",
        fragment: "",
      };
    }
    if (request) openSourcePane(crumb, request);
  });
}

if (sourcePaneClose) sourcePaneClose.addEventListener("click", closeSourcePane);

if (sourcePaneDivider) {
  sourcePaneDivider.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    dragPointerId = event.pointerId;
    sourcePaneDivider.setPointerCapture(event.pointerId);
    document.body.classList.add("source-pane-resizing");
    setSourcePaneWidth(window.innerWidth - event.clientX);
  });

  sourcePaneDivider.addEventListener("pointermove", (event) => {
    if (event.pointerId !== dragPointerId) return;
    setSourcePaneWidth(window.innerWidth - event.clientX);
  });

  const finishResize = (event) => {
    if (event.pointerId !== dragPointerId) return;
    dragPointerId = null;
    document.body.classList.remove("source-pane-resizing");
    if (sourcePaneDivider.hasPointerCapture(event.pointerId)) {
      sourcePaneDivider.releasePointerCapture(event.pointerId);
    }
  };

  sourcePaneDivider.addEventListener("pointerup", finishResize);
  sourcePaneDivider.addEventListener("pointercancel", finishResize);
  sourcePaneDivider.addEventListener("keydown", (event) => {
    const currentWidth = currentSourcePaneWidth();
    const step = event.shiftKey ? 80 : 24;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      setSourcePaneWidth(currentWidth + step);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      setSourcePaneWidth(currentWidth - step);
    } else if (event.key === "Home") {
      event.preventDefault();
      setSourcePaneWidth(sourcePaneLimits().minimum);
    } else if (event.key === "End") {
      event.preventDefault();
      setSourcePaneWidth(sourcePaneLimits().maximum);
    }
  });
}

window.addEventListener("resize", () => {
  if (!siteFrame?.classList.contains("source-pane-open")) return;
  if (!splitLayoutFits()) {
    const currentUrl = activeSourceRequest?.url || sourceFrame?.contentWindow?.location?.href;
    if (currentUrl && currentUrl.startsWith(window.location.origin)) {
      window.location.assign(currentUrl);
    }
    return;
  }
  setSourcePaneWidth(currentSourcePaneWidth());
});

function openGuideShortcuts() {
  if (isHtmlPagePreviewFrame()) {
    window.parent.postMessage({ type: "monad-docs-open-shortcuts" }, window.location.origin);
    return;
  }
  closeGuidePalette();
  window.location.assign("/documentation/shortcuts.html");
}

document.addEventListener("keydown", (event) => {
  if (window.MonadReactShell?.active && (event.key === "Escape" ||
    ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k"))) return;
  if (event.defaultPrevented || event.isComposing || event.keyCode === 229) return;
  const activeDialog = document.querySelector("dialog[open]");
  if (activeDialog && activeDialog !== guidePalette) return;
  const key = event.key.toLowerCase();
  const modifier = event.ctrlKey || event.metaKey;

  if (event.key === "Escape") {
    if (guidePalette?.open) {
      event.preventDefault();
      closeGuidePalette();
    } else {
      const openPageMenu = document.querySelector(
        ".portal-header .portal-more-menu[open], .portal-header .portal-page-menu[open]",
      );
      if (openPageMenu) {
        event.preventDefault();
        openPageMenu.open = false;
        openPageMenu.querySelector("summary")?.focus({ preventScroll: true });
        return;
      }
      if (isHtmlPagePreviewFrame()) {
        event.preventDefault();
        window.parent.postMessage({ type: "monad-docs-close-pane" }, window.location.origin);
      } else if (siteFrame?.classList.contains("source-pane-open")) {
        event.preventDefault();
        closeSourcePane();
      }
    }
    return;
  }

  if (
    (event.ctrlKey && key === "k")
    || (event.ctrlKey && key === ".")
  ) {
    event.preventDefault();
    if (guidePalette?.open) closeGuidePalette();
    else openGuidePalette("");
    return;
  }

  const typingTarget = Boolean(
    event.target?.isContentEditable
    || event.target?.closest?.("[contenteditable='true']")
    || event.target?.matches?.("input, textarea, select, [role='textbox']"),
  );
  if (event.defaultPrevented || modifier || event.altKey || typingTarget) return;
  if (guidePalette?.open) return;

  if (event.key === "?") {
    event.preventDefault();
    openGuideShortcuts();
  }
});

document.addEventListener("monad-context-search", () => {
  if (window.MonadReactShell?.active) return;
  const page = document.body?.dataset.page || "overview";
  openGuidePalette(window.MonadPaletteUI?.contextualQuery(page) || "");
});

document.addEventListener("monad-global-search", () => {
  if (!window.MonadReactShell?.active) openGuidePalette("");
});
document.addEventListener("monad-open-command-palette", (event) => {
  if (window.MonadReactShell?.active) return;
  openGuidePalette(`M-x ${event.detail?.query || ""}`);
});

document.addEventListener("monad-navigation-command", (event) => {
  const command = event.detail;
  if (command?.type === "destination") {
    closeGuidePalette();
    window.MonadPaletteUI?.navigateToDestination(command.item);
  } else if (command?.type === "palette") {
    if (window.MonadReactShell?.active) return;
    openGuidePalette(command.query);
  }
});

async function loadProjectFiles() {
  if (projectFiles) return projectFiles;
  if (!projectFilesPromise) {
    projectFilesPromise = fetch("/__api/files", { cache: "no-store" })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || `Catalog request failed (${response.status}).`);
        projectFiles = Array.isArray(payload.files) ? payload.files : [];
        return projectFiles;
      })
      .catch(() => {
        projectFilesPromise = null;
        projectFiles = [];
        return [];
      });
  }
  return projectFilesPromise;
}

async function loadCoreSymbols() {
  if (coreSymbols) return coreSymbols;
  if (!coreSymbolsPromise) {
    coreSymbolsPromise = fetch("/__api/symbols", { cache: "no-store" })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || `Symbol index failed (${response.status}).`);
        coreSymbols = Array.isArray(payload.symbols) ? payload.symbols : [];
        return coreSymbols;
      })
      .catch(() => {
        coreSymbolsPromise = null;
        coreSymbols = [];
        return [];
      });
  }
  return coreSymbolsPromise;
}

function clearCoreSearchResults() {
  if (!coreSearchResults) return;
  clearPretextBlocks(coreSearchResults);
  coreSearchResults.replaceChildren();
  coreSearchResults.hidden = true;
  coreSearchItems = [];
  coreSearchIndex = 0;
  coreSearchQuery?.setAttribute("aria-expanded", "false");
  coreSearchQuery?.removeAttribute("aria-activedescendant");
}

function syncCoreSearchSelection() {
  if (!coreSearchResults || !coreSearchQuery) return;
  const options = coreSearchResults.querySelectorAll('[role="option"]');
  options.forEach((option, index) => {
    option.setAttribute("aria-selected", String(index === coreSearchIndex));
  });
  coreSearchQuery.setAttribute("aria-expanded", String(!coreSearchResults.hidden));
  window.MonadPaletteUI?.syncActiveResult(coreSearchQuery, coreSearchResults, coreSearchIndex);
}

function renderCoreSearchResults(payload, mode = "type") {
  if (!coreSearchResults || !coreSearchStatus) return;
  clearCoreSearchResults();
  const results = Array.isArray(payload.results) ? payload.results : [];
  if (!results.length) {
    coreSearchStatus.textContent = mode === "type"
      ? "No annotated Core signatures match this type expression."
      : "No Core declarations match that name, type text, or source path.";
    return;
  }

  const fragment = document.createDocumentFragment();
  for (const [index, result] of results.entries()) {
    const params = new URLSearchParams({
      path: result.path,
      line: String(result.line || 1),
      mode: "read",
    });
    const link = document.createElement("a");
    link.className = "core-search-result";
    link.id = `${coreSearchResults.id}-option-${index}`;
    link.setAttribute("role", "option");
    link.setAttribute("aria-selected", String(index === 0));
    link.href = `editor.html?${params.toString()}#source`;

    const heading = document.createElement("span");
    heading.className = "core-search-result-name";
    heading.textContent = result.name;
    const signature = document.createElement("code");
    signature.className = "core-search-result-signature";
    const signatureText = result.signature || result.kind;
    if (window.MonadSyntax) {
      window.MonadSyntax.highlight(signature, signatureText, { typeSignature: true });
    } else {
      signature.textContent = signatureText;
    }
    const location = document.createElement("span");
    location.className = "core-search-result-location";
    location.textContent = `${result.path}:${result.line || 1}`;
    link.append(heading, signature, location);
    fragment.append(link);
    coreSearchItems.push({ link });
  }
  coreSearchResults.append(fragment);
  coreSearchResults.hidden = false;
  if (coreDirectorySection) coreDirectorySection.hidden = true;
  const count = Number.isFinite(payload.count) ? payload.count : results.length;
  coreSearchStatus.textContent = mode === "type"
    ? `${count} matching source signature${count === 1 ? "" : "s"} · showing ${results.length}.`
    : `${count} matching Core declaration${count === 1 ? "" : "s"} · showing ${results.length}.`;
  syncCoreSearchSelection();
  observePretextBlocks(coreSearchResults, ".core-search-result-signature");
}

function searchCoreNames(query) {
  if (!coreDirectoryIndex || !coreSearchStatus) return;
  const folded = query.trim().toLocaleLowerCase();
  const matches = [];
  for (const entry of coreDirectoryIndex) {
    if (!entry.searchText.includes(folded)) continue;
    const rank = entry.nameText === folded
      ? 0
      : entry.nameText.startsWith(folded)
        ? 1
        : entry.nameText.includes(folded)
          ? 2
          : entry.signatureText.includes(folded)
            ? 3
            : 4;
    matches.push({ symbol: entry.symbol, rank });
  }
  matches.sort((left, right) =>
    left.rank - right.rank
    || left.symbol.name.localeCompare(right.symbol.name)
    || left.symbol.path.localeCompare(right.symbol.path)
    || (left.symbol.line || 0) - (right.symbol.line || 0));
  renderCoreSearchResults({
    count: matches.length,
    results: matches.slice(0, 80).map(({ symbol }) => symbol),
  }, "text");
}

function isCoreTypeQuery(query) {
  return /(?:::|->|→|⟶|⇒|=>)/u.test(query);
}

async function searchCoreTypes(query, { submitted = false, generation } = {}) {
  if (!coreSearchStatus || !coreSearchResults) return;
  const normalized = query.trim();
  const controller = new AbortController();
  coreSearchController = controller;
  coreSearchStatus.textContent = "Matching declared type signatures…";
  clearCoreSearchResults();
  try {
    const response = await fetch(`/__api/type-search?q=${encodeURIComponent(normalized)}`, {
      cache: "no-store",
      signal: controller.signal,
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Search failed (${response.status}).`);
    if (generation !== coreSearchGeneration) return;
    renderCoreSearchResults(payload, "type");
  } catch (error) {
    if (error.name === "AbortError" || generation !== coreSearchGeneration) return;
    clearCoreSearchResults();
    coreSearchStatus.textContent = submitted
      ? error.message || "Type search failed. Check the signature syntax."
      : "Keep typing a complete type expression; press Enter to inspect syntax errors.";
  }
}

async function runCoreSearch(query = coreSearchQuery?.value || "", { submitted = false } = {}) {
  if (!coreSearchStatus || !coreSearchQuery || !coreDirectorySection) return;
  const normalized = query.trim();
  const generation = ++coreSearchGeneration;
  coreSearchController?.abort();
  coreSearchController = null;
  if (!normalized) {
    clearCoreSearchResults();
    coreDirectorySection.hidden = false;
    coreSearchStatus.textContent = "Search a name, type expression, or source path. Use ↑/↓ to select and Enter to open a result.";
    return;
  }

  coreDirectorySection.hidden = true;
  clearCoreSearchResults();
  coreSearchStatus.textContent = "Searching Core names, signatures, and paths…";
  await loadCoreSymbols();
  if (generation !== coreSearchGeneration || coreSearchQuery.value.trim() !== normalized) return;
  prepareCoreDirectoryIndex();
  if (isCoreTypeQuery(normalized)) {
    await searchCoreTypes(normalized, { submitted, generation });
  } else {
    searchCoreNames(normalized);
  }
}

function scheduleCoreSearch() {
  window.clearTimeout(coreSearchTimer);
  coreSearchController?.abort();
  coreSearchController = null;
  coreSearchGeneration += 1;
  const query = coreSearchQuery?.value.trim() || "";
  if (!query) {
    clearCoreSearchResults();
    if (coreDirectorySection) coreDirectorySection.hidden = false;
    if (coreSearchStatus) {
      coreSearchStatus.textContent = "Search a name, type expression, or source path. Use ↑/↓ to select and Enter to open a result.";
    }
    return;
  }
  if (coreDirectorySection) coreDirectorySection.hidden = true;
  clearCoreSearchResults();
  if (coreSearchStatus) coreSearchStatus.textContent = "Narrowing Core declarations…";
  coreSearchTimer = window.setTimeout(() => {
    coreSearchTimer = 0;
    void runCoreSearch(query);
  }, 120);
}

if (coreSearchForm && coreSearchQuery) {
  coreSearchForm.addEventListener("submit", (event) => {
    event.preventDefault();
    window.clearTimeout(coreSearchTimer);
    coreSearchTimer = 0;
    void runCoreSearch(coreSearchQuery.value, { submitted: true });
  });
  coreSearchQuery.addEventListener("input", scheduleCoreSearch);
  coreSearchExamples?.addEventListener("click", (event) => {
    const example = event.target.closest("[data-core-query]");
    if (!example) return;
    coreSearchQuery.value = example.dataset.coreQuery || "";
    coreSearchForm.requestSubmit();
  });

  window.MonadPaletteUI?.bindPickerNavigation({
    input: coreSearchQuery,
    results: coreSearchResults,
    getItems: () => coreSearchItems,
    getIndex: () => coreSearchIndex,
    setIndex: (index) => {
      coreSearchIndex = index;
    },
    render: syncCoreSearchSelection,
    activate: (item) => item.link.click(),
  });
}

function prepareCoreDirectoryIndex() {
  if (coreDirectoryIndex) return;
  coreDirectoryIndex = [];
  coreDirectoryFiles = new Map();
  for (const symbol of coreSymbols || []) {
    if (!symbol || typeof symbol.name !== "string" || typeof symbol.path !== "string") continue;
    const entry = {
      symbol,
      searchText: `${symbol.name} ${symbol.path} ${symbol.signature || ""} ${symbol.kind || ""}`
        .toLocaleLowerCase(),
      nameText: symbol.name.toLocaleLowerCase(),
      signatureText: `${symbol.signature || ""} ${symbol.kind || ""}`.toLocaleLowerCase(),
    };
    coreDirectoryIndex.push(entry);
    if (!coreDirectoryFiles.has(symbol.path)) coreDirectoryFiles.set(symbol.path, []);
    coreDirectoryFiles.get(symbol.path).push(entry);
  }
  const byNameAndLine = (left, right) =>
    left.symbol.name.localeCompare(right.symbol.name)
    || (left.symbol.line || 0) - (right.symbol.line || 0);
  for (const entries of coreDirectoryFiles.values()) entries.sort(byNameAndLine);
}

function renderCoreDirectorySymbols(list, entries) {
  const fragment = document.createDocumentFragment();
  for (const { symbol } of entries) {
    const params = new URLSearchParams({
      path: symbol.path,
      line: String(symbol.line || 1),
      mode: "read",
    });
    const link = document.createElement("a");
    link.href = `editor.html?${params.toString()}#source`;
    const name = document.createElement("strong");
    name.textContent = symbol.name;
    const signature = document.createElement("code");
    const signatureText = symbol.signature || symbol.kind || "Core declaration";
    if (window.MonadSyntax) {
      window.MonadSyntax.highlight(signature, signatureText, { typeSignature: true });
    } else {
      signature.textContent = signatureText;
    }
    const location = document.createElement("small");
    location.textContent = `${symbol.path}:${symbol.line || 1}`;
    link.append(name, signature, location);
    fragment.append(link);
  }
  list.append(fragment);
  observePretextBlocks(list, "code");
}

function renderCoreDirectory() {
  if (!coreDirectory || !coreDirectoryStatus || !coreSymbols) return;
  prepareCoreDirectoryIndex();
  clearPretextBlocks(coreDirectory);
  const files = coreDirectoryFiles;
  const matchingCount = coreDirectoryIndex.length;
  coreDirectory.replaceChildren();
  const fragment = document.createDocumentFragment();
  const orderedFiles = [...files.entries()].sort(([left], [right]) => left.localeCompare(right));
  for (const [path, declarations] of orderedFiles) {
    const details = document.createElement("details");
    details.className = "core-directory-file";
    const summary = document.createElement("summary");
    summary.append(document.createTextNode(path));
    const count = document.createElement("small");
    count.textContent = `${declarations.length} definition${declarations.length === 1 ? "" : "s"}`;
    summary.append(count);
    const list = document.createElement("div");
    list.className = "core-directory-symbols";
    details.addEventListener("toggle", () => {
      if (!details.open || list.dataset.rendered === "true") return;
      renderCoreDirectorySymbols(list, declarations);
      list.dataset.rendered = "true";
    });
    details.append(summary, list);
    fragment.append(details);
  }
  coreDirectory.append(fragment);
  coreDirectoryStatus.textContent = `${matchingCount} indexed Core declaration${matchingCount === 1 ? "" : "s"} across ${files.size} source files. Definitions load when a file is expanded.`;
  if (!matchingCount) coreDirectoryStatus.textContent = "No indexed Core definitions are available.";
}

async function loadCoreDirectory() {
  if (!coreDirectory || !coreDirectoryStatus) return;
  coreDirectoryStatus.textContent = "Indexing Core declarations…";
  await loadCoreSymbols();
  renderCoreDirectory();
  coreDirectorySection.hidden = Boolean(coreSearchQuery?.value.trim());
}

void loadCoreDirectory();

if (coreSearchQuery && coreSearchForm) {
  const initialQuery = new URLSearchParams(window.location.search).get("q");
  if (initialQuery) {
    coreSearchQuery.value = initialQuery;
    coreSearchForm.requestSubmit();
  }
}

async function loadProjectStats() {
  if (!projectStatsStatus) return;
  try {
    const response = await fetch("/__api/stats", { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Stats request failed (${response.status}).`);
    const format = (value) => new Intl.NumberFormat().format(value);
    document.querySelector("#core-file-count").textContent = format(payload.coreFiles);
    document.querySelector("#core-line-count").textContent = format(payload.coreLines);
    document.querySelector("#core-definition-count").textContent = format(payload.coreDefinitions);
    projectStatsStatus.textContent = `Counted ${format(payload.coreFiles)} checked-out .mon files.`;
  } catch {
    projectStatsStatus.textContent = "Live Core statistics are unavailable from this server.";
  }
}

function renderChangelog(content) {
  const entries = [];
  let current = null;
  for (const line of content.split(/\r?\n/)) {
    const heading = line.match(/^\*{2}\s+(.+?)\s*$/);
    if (heading) {
      current = { title: heading[1], changes: [] };
      entries.push(current);
    } else if (current) {
      const change = line.match(/^\s*[-*]\s+(.+?)\s*$/);
      if (change) current.changes.push(change[1]);
    }
  }

  changelogList.replaceChildren();
  const fragment = document.createDocumentFragment();
  for (const entry of entries) {
    const article = document.createElement("article");
    article.className = "changelog-entry";
    const title = entry.title.match(/^(\d{4}-\d{2}-\d{2})(?:\s*[·—-]\s*(.*))?$/);
    if (title?.[1]) {
      const date = document.createElement("time");
      date.className = "eyebrow";
      date.dateTime = title[1];
      date.textContent = title[1];
      article.append(date);
    }
    const heading = document.createElement("h3");
    heading.textContent = title?.[2] || entry.title;
    article.append(heading);
    if (entry.changes.length) {
      const list = document.createElement("ul");
      for (const change of entry.changes) {
        const item = document.createElement("li");
        const parts = change.split(/(=[^=]+=?)/g);
        for (const part of parts) {
          if (part.startsWith("=") && part.endsWith("=")) {
            const code = document.createElement("code");
            code.textContent = part.slice(1, -1);
            item.append(code);
          } else if (part) {
            item.append(document.createTextNode(part));
          }
        }
        list.append(item);
      }
      article.append(list);
    }
    fragment.append(article);
  }
  changelogList.append(fragment);
  changelogStatus.textContent = entries.length
    ? `${entries.length} changelog entr${entries.length === 1 ? "y" : "ies"} loaded from the editable source file.`
    : "No dated entries yet. Add a ** YYYY-MM-DD headline and bullet list to changelog.org.";
}

async function loadChangelog() {
  if (!changelogStatus || !changelogList) return;
  try {
    const response = await fetch("/__api/source?path=documentation%2Fchangelog.org", { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok || payload.kind !== "text") throw new Error(payload.error || "Changelog source is unavailable.");
    renderChangelog(payload.content);
  } catch (error) {
    changelogList.replaceChildren();
    changelogStatus.textContent = error.message || "Could not load the changelog.";
  }
}

function localReaderId() {
  if (cachedReaderId) return cachedReaderId;
  const storageKey = "monad-local-reader-id";
  try {
    const stored = window.localStorage.getItem(storageKey);
    if (stored && /^[a-zA-Z0-9_-]{16,80}$/.test(stored)) {
      cachedReaderId = stored;
      return cachedReaderId;
    }
  } catch {
    // A fresh local identity still permits this session when storage is blocked.
  }

  if (window.crypto?.randomUUID) {
    cachedReaderId = window.crypto.randomUUID().replaceAll("-", "");
  } else if (window.crypto?.getRandomValues) {
    const bytes = window.crypto.getRandomValues(new Uint8Array(16));
    cachedReaderId = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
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

async function saveCommunityAction(payload) {
  const response = await fetch("/__api/community", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...payload, user: localReaderId() }),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Discussion request failed (${response.status}).`);
  return result;
}

function updateBlogCommunity(article, community) {
  const upvote = article.querySelector('[data-vote="1"]');
  const downvote = article.querySelector('[data-vote="-1"]');
  const score = article.querySelector(".post-score");
  const commentButton = article.querySelector(".post-comment-toggle");
  upvote?.setAttribute("aria-pressed", String(community.myVote === 1));
  downvote?.setAttribute("aria-pressed", String(community.myVote === -1));
  upvote?.querySelector("[data-count]")?.replaceChildren(
    document.createTextNode(new Intl.NumberFormat().format(community.upvotes)),
  );
  downvote?.querySelector("[data-count]")?.replaceChildren(
    document.createTextNode(new Intl.NumberFormat().format(community.downvotes)),
  );
  if (score) score.textContent = community.score > 0 ? `+${community.score}` : String(community.score);
  if (commentButton) {
    const discussion = article.querySelector(".post-discussion");
    const count = community.commentCount || 0;
    commentButton.textContent = discussion && !discussion.hidden
      ? "Close discussion"
      : count
        ? `Comments · ${new Intl.NumberFormat().format(count)}`
        : "Add a comment";
  }
}

function renderPostComments(article, comments) {
  article.querySelector(".post-comment-list")?.remove();
  const safeComments = comments.filter((comment) =>
    comment && typeof comment.body === "string" && comment.body.trim());
  if (!safeComments.length) return;

  const list = document.createElement("ol");
  list.className = "post-comment-list";
  for (const comment of safeComments) {
    const item = document.createElement("li");
    const meta = document.createElement("div");
    meta.className = "post-comment-meta";
    const author = document.createElement("strong");
    author.textContent = typeof comment.author === "string" && comment.author.trim()
      ? comment.author
      : "Local reader";
    const time = document.createElement("time");
    if (typeof comment.createdAt === "string") {
      time.dateTime = comment.createdAt;
      const parsed = new Date(comment.createdAt);
      time.textContent = Number.isNaN(parsed.valueOf())
        ? comment.createdAt
        : parsed.toLocaleString();
    }
    meta.append(author, time);
    const body = document.createElement("p");
    body.textContent = comment.body;
    item.append(meta, body);
    list.append(item);
  }
  const discussion = article.querySelector(".post-discussion");
  const form = article.querySelector(".post-comment-form");
  discussion.insertBefore(list, form);
}

async function loadPostComments(article, post) {
  if (article.dataset.commentsLoaded === "true" || article.dataset.commentsLoading === "true") return;
  article.dataset.commentsLoading = "true";
  const status = article.querySelector(".post-discussion-status");
  status.textContent = "Loading comments…";
  try {
    const query = new URLSearchParams({ slug: post.slug, user: localReaderId() });
    const response = await fetch(`/__api/community?${query.toString()}`, { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Comments request failed (${response.status}).`);
    article._comments = Array.isArray(payload.comments) ? payload.comments : [];
    article.dataset.commentsLoaded = "true";
    post.community = payload.community;
    renderPostComments(article, article._comments);
    updateBlogCommunity(article, post.community);
    status.textContent = "";
  } catch (error) {
    status.textContent = error.message || "Comments could not be loaded.";
  } finally {
    delete article.dataset.commentsLoading;
  }
}

function createBlogPostCard(post) {
  const article = document.createElement("article");
  article.className = "blog-post-card";
  article.dataset.slug = post.slug;
  const community = post.community || {
    upvotes: 0,
    downvotes: 0,
    score: 0,
    myVote: 0,
    commentCount: 0,
  };

  const header = document.createElement("header");
  header.className = "blog-post-heading";
  const time = document.createElement("time");
  time.className = "eyebrow";
  time.dateTime = post.date;
  time.textContent = post.date;
  const title = document.createElement("h3");
  const titleLink = document.createElement("a");
  const query = new URLSearchParams({ path: post.path, mode: "read" });
  titleLink.href = `editor.html?${query.toString()}#workspace`;
  titleLink.textContent = post.title;
  title.append(titleLink);
  header.append(time, title);
  article.append(header);

  if (post.description) {
    const description = document.createElement("p");
    description.className = "blog-post-description";
    description.textContent = post.description;
    article.append(description);
  }

  const actions = document.createElement("div");
  actions.className = "blog-post-actions";
  const votes = document.createElement("div");
  votes.className = "post-votes";
  votes.setAttribute("aria-label", "Local post rating");

  for (const vote of [1, -1]) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "post-vote-button";
    button.dataset.vote = String(vote);
    button.setAttribute("aria-pressed", String(community.myVote === vote));
    button.setAttribute("aria-label", vote === 1 ? "Upvote this post" : "Downvote this post");
    const arrow = document.createElement("span");
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = vote === 1 ? "↑" : "↓";
    const count = document.createElement("span");
    count.dataset.count = "";
    count.textContent = String(vote === 1 ? community.upvotes : community.downvotes);
    button.append(arrow, count);
    votes.append(button);
  }
  const score = document.createElement("output");
  score.className = "post-score";
  score.setAttribute("aria-label", "Net score");
  score.textContent = community.score > 0 ? `+${community.score}` : String(community.score);
  votes.append(score);

  const commentButton = document.createElement("button");
  commentButton.type = "button";
  commentButton.className = "post-comment-toggle";
  commentButton.setAttribute("aria-expanded", "false");
  commentButton.textContent = community.commentCount
    ? `Comments · ${new Intl.NumberFormat().format(community.commentCount)}`
    : "Add a comment";
  actions.append(votes, commentButton);
  article.append(actions);

  const actionStatus = document.createElement("p");
  actionStatus.className = "post-action-status";
  actionStatus.setAttribute("role", "status");
  actionStatus.setAttribute("aria-live", "polite");
  article.append(actionStatus);

  const discussion = document.createElement("section");
  discussion.className = "post-discussion";
  discussion.setAttribute("aria-label", `Discussion on ${post.title}`);
  discussion.hidden = true;
  const discussionStatus = document.createElement("p");
  discussionStatus.className = "post-discussion-status";
  discussionStatus.setAttribute("role", "status");
  discussionStatus.setAttribute("aria-live", "polite");
  discussion.append(discussionStatus);

  const form = document.createElement("form");
  form.className = "post-comment-form";
  const authorLabel = document.createElement("label");
  authorLabel.className = "visually-hidden";
  authorLabel.textContent = "Name (optional)";
  const author = document.createElement("input");
  author.name = "author";
  author.maxLength = 64;
  author.placeholder = "Name (optional)";
  authorLabel.append(author);
  const bodyLabel = document.createElement("label");
  bodyLabel.className = "visually-hidden";
  bodyLabel.textContent = "Comment";
  const body = document.createElement("textarea");
  body.name = "body";
  body.maxLength = 2000;
  body.rows = 3;
  body.required = true;
  body.placeholder = "Add a thoughtful comment…";
  bodyLabel.append(body);
  const submit = document.createElement("button");
  submit.type = "submit";
  submit.className = "workspace-action";
  submit.textContent = "Post comment";
  form.append(authorLabel, bodyLabel, submit);
  discussion.append(form);
  article.append(discussion);
  updateBlogCommunity(article, community);
  return article;
}

function renderBlogPosts() {
  if (!blogPostList) return;
  blogPostList.replaceChildren();
  if (!blogPosts.length) {
    const empty = document.createElement("p");
    empty.className = "blog-empty";
    empty.textContent = "No posts yet. Use “Write a post” to publish the first Org note in this checkout.";
    blogPostList.append(empty);
    return;
  }
  const fragment = document.createDocumentFragment();
  for (const post of blogPosts) fragment.append(createBlogPostCard(post));
  blogPostList.append(fragment);
}

async function loadBlogPosts() {
  if (!blogStatus || !blogPostList) return;
  blogStatus.textContent = "Loading local posts…";
  try {
    const query = new URLSearchParams({ user: localReaderId() });
    const response = await fetch(`/__api/blog?${query.toString()}`, { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Blog request failed (${response.status}).`);
    blogPosts = Array.isArray(payload.posts) ? payload.posts : [];
    renderBlogPosts();
    blogStatus.textContent = blogPosts.length
      ? `${new Intl.NumberFormat().format(blogPosts.length)} local post${blogPosts.length === 1 ? "" : "s"} · votes and comments stay in this checkout.`
      : "No published posts yet.";
  } catch (error) {
    blogPostList.replaceChildren();
    blogStatus.textContent = error.message || "Local posts could not be loaded.";
  }
}

blogPostList?.addEventListener("click", async (event) => {
  const article = event.target.closest(".blog-post-card");
  if (!article) return;
  const post = blogPosts.find((item) => item.slug === article.dataset.slug);
  if (!post) return;

  const voteButton = event.target.closest("[data-vote]");
  if (voteButton) {
    const vote = Number.parseInt(voteButton.dataset.vote, 10);
    const voteButtons = article.querySelectorAll(".post-vote-button");
    voteButtons.forEach((button) => { button.disabled = true; });
    try {
      const result = await saveCommunityAction({
        slug: post.slug,
        action: "vote",
        vote: post.community?.myVote === vote ? 0 : vote,
      });
      post.community = result.community;
      updateBlogCommunity(article, post.community);
      article.querySelector(".post-action-status").textContent = "Vote saved locally.";
    } catch (error) {
      article.querySelector(".post-action-status").textContent = error.message || "Vote could not be saved.";
    } finally {
      voteButtons.forEach((button) => { button.disabled = false; });
    }
    return;
  }

  const commentButton = event.target.closest(".post-comment-toggle");
  if (!commentButton) return;
  const discussion = article.querySelector(".post-discussion");
  const opening = discussion.hidden;
  discussion.hidden = !opening;
  commentButton.setAttribute("aria-expanded", String(opening));
  updateBlogCommunity(article, post.community);
  if (opening) {
    void loadPostComments(article, post);
    article.querySelector(".post-comment-form textarea")?.focus({ preventScroll: true });
  }
});

blogPostList?.addEventListener("submit", async (event) => {
  const form = event.target.closest(".post-comment-form");
  if (!form) return;
  event.preventDefault();
  const article = form.closest(".blog-post-card");
  const post = blogPosts.find((item) => item.slug === article?.dataset.slug);
  if (!article || !post) return;
  const author = form.elements.namedItem("author").value;
  const body = form.elements.namedItem("body").value;
  const button = form.querySelector('button[type="submit"]');
  const status = article.querySelector(".post-discussion-status");
  button.disabled = true;
  status.textContent = "Saving comment locally…";
  try {
    const result = await saveCommunityAction({
      slug: post.slug,
      action: "comment",
      author,
      body,
    });
    post.community = result.community;
    article._comments = [
      result.comment,
      ...(Array.isArray(article._comments) ? article._comments : []),
    ];
    article.dataset.commentsLoaded = "true";
    renderPostComments(article, article._comments);
    updateBlogCommunity(article, post.community);
    form.reset();
    status.textContent = "Comment saved in this checkout.";
  } catch (error) {
    status.textContent = error.message || "Comment could not be saved.";
  } finally {
    button.disabled = false;
  }
});

blogComposeForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = new FormData(blogComposeForm);
  const submit = blogComposeForm.querySelector('button[type="submit"]');
  submit.disabled = true;
  blogPublishStatus.textContent = "Writing the Markdown post…";
  try {
    const response = await fetch("/__api/blog", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: values.get("title"),
        description: values.get("description"),
        body: values.get("body"),
      }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Publish failed (${response.status}).`);
    blogComposeForm.reset();
    document.querySelector(".blog-compose-details").open = false;
    blogPublishStatus.textContent = `Published “${payload.post.title}” in documentation/blog/posts/.`;
    await loadBlogPosts();
  } catch (error) {
    blogPublishStatus.textContent = error.message || "The post could not be published.";
  } finally {
    submit.disabled = false;
  }
});

function guideContextItems(context) {
  const query = context.query.trim();
  const folded = query.toLocaleLowerCase();
  if (context.page === "documentation") return [];

  if (context.page === "source-desk") {
    return (projectFiles || [])
      .filter((path) => !query
        || (window.MonadFileGlobs?.matches(path, query) ?? path.toLocaleLowerCase().includes(folded)))
      .slice(0, 18)
      .map((path) => ({ type: "file", path, label: path, detail: "Open project file" }));
  }

  if (context.page === "core" && /(?:->|→|⟶)/.test(query)) {
    return [{
      type: "action",
      id: "type-search",
      query,
      label: "Search Core",
      detail: query,
      keywords: "type signature core",
    }];
  }

  const selectors = {
    overview: "main h1, main h2, main h3, .portal-route-card",
    core: ".module-card, .function-group a, .compiler-source-card, .core-search-result",
    changelog: ".changelog-entry",
    blog: ".blog-post-card",
    shortcuts: ".key-reference section, .key-reference dt",
    settings: ".settings-intro, .settings-control, .settings-preview, .settings-installation, .settings-path-list > div",
    downloads: ".downloads-release, .downloads-empty, .downloads-section-heading, .downloads-source-copy",
  };
  const selector = selectors[context.page];
  if (!selector) return [];
  const candidates = [...document.querySelectorAll(selector)];
  const matches = candidates.filter((element) => {
    const text = (element.innerText || element.textContent || "").replace(/\s+/g, " ").trim();
    return text && (!folded || text.toLocaleLowerCase().includes(folded));
  });
  const results = matches.slice(0, 18).map((element) => {
    const text = (element.innerText || element.textContent || "").replace(/\s+/g, " ").trim();
    const title = element.matches("h1, h2, h3, dt")
      ? text
      : element.querySelector("h1, h2, h3, h4, .commit-entry-subject")?.textContent
        ?.replace(/\s+/g, " ").trim() || text;
    const detail = text.length > 150 ? `${text.slice(0, 147)}…` : text;
    return {
      type: "page-match",
      label: title,
      detail: `On this page · ${detail}`,
      target: element,
    };
  });

  if (context.page === "core" && folded) {
    const symbols = (coreSymbols || [])
      .filter((symbol) => `${symbol.name} ${symbol.path} ${symbol.signature || ""}`
        .toLocaleLowerCase().includes(folded))
      .slice(0, 18)
      .map((symbol) => {
        const params = new URLSearchParams({
          path: symbol.path,
          line: String(symbol.line),
          mode: "read",
        });
        return {
          type: "source",
          label: symbol.name,
          detail: `${symbol.path}:${symbol.line}${symbol.signature ? ` · ${symbol.signature}` : ""}`,
          href: `/documentation/editor.html?${params.toString()}#source`,
        };
      });
    results.unshift(...symbols);
  }

  if (context.page === "core" && !query) {
    results.unshift({
      type: "action",
      id: "type-search",
      query: "",
      label: "Search Core",
      detail: "Find declarations by name, source path, or signature",
      keywords: "type signature hoogle",
    });
  }
  return results.slice(0, 18);
}

function guidePaletteCommands(query) {
  const commandSearch = /^(?:m-x|\/commands?|>)(?:\s+|$)(.*)$/i.exec(query.trim());
  if (commandSearch) {
    const needle = commandSearch[1].toLocaleLowerCase().trim();
    const commands = window.MonadEmacsKeys?.availableCommands?.() || [];
    return commands
      .filter((item) => !needle || `${item.command} ${item.description} ${item.context}`.toLocaleLowerCase().includes(needle))
      .sort((a, b) => {
        const rank = (row) => row.command.toLocaleLowerCase() === needle ? 0
          : row.command.toLocaleLowerCase().startsWith(needle) ? 1 : 2;
        return rank(a) - rank(b) || a.command.localeCompare(b.command);
      })
      .slice(0, 70)
      .map((item) => ({
        type: "executable", id: item.command,
        label: item.command, detail: item.description,
        context: item.context, shortcut: item.key || "",
      }));
  }
  const normalized = query.trim().toLocaleLowerCase();
  const context = window.MonadPaletteUI?.contextFromQuery(query);
  if (context) return guideContextItems(context);

  if (normalized === "/theme" || normalized.startsWith("/theme ")) {
    const filter = normalized.slice("/theme".length).trim();
    return (window.MonadThemes?.themes || [])
      .filter((theme) => `${theme.label} ${theme.detail} ${theme.id}`.toLocaleLowerCase().includes(filter))
      .map((theme) => ({
        type: "theme",
        id: theme.id,
        label: theme.label,
        detail: theme.detail,
        swatches: theme.swatches,
      }));
  }

  if (normalized === "/recent" || normalized.startsWith("/recent ")) {
    const filter = normalized.slice("/recent".length).trim();
    return (window.MonadRecentFiles?.list() || [])
      .filter((path) => !filter || path.toLocaleLowerCase().includes(filter))
      .map((path) => ({
        type: "file",
        path,
        label: path,
        detail: "Recently opened",
      }));
  }

  if (normalized === "/type" || normalized.startsWith("/type ")) {
    return [{
      type: "action",
      id: "type-search",
      query: query.trim().slice(5).trim(),
      label: "Search Core",
      detail: query.trim().slice(5).trim() || "Open the structural signature finder",
      keywords: "type signature core hoogle",
    }];
  }
  if (normalized.includes("->") || normalized.includes("→") || normalized.includes("⟶")) {
    return [{
      type: "action",
      id: "type-search",
      query: query.trim(),
      label: "Search Core",
      detail: query.trim(),
      keywords: "type signature core hoogle",
    }];
  }

  const actions = [
    { type: "action", id: "workspace", label: "Open source browser", detail: "Search and read project files", keywords: "files editor workspace source" },
    { type: "action", id: "recent-files", label: "/recent — Reopen a recent file", detail: "Return to one of your last eight files", keywords: "recent last opened history" },
    { type: "action", id: "type-search", label: "Search Core", detail: "Find declarations by name, source path, or signature", keywords: "type signature core hoogle name path" },
    { type: "action", id: "trace", label: "/trace — Inspect this page's performance", detail: "Local LCP, layout shift, input, long tasks, and resources", keywords: "performance web vitals trace measure" },
    { type: "manual", id: "documentation-index", label: "Browse Documentation", detail: "Open the complete local, attributed reference", manual: "index.html", keywords: "documentation docs reference chapters" },
    { type: "manual", id: "documentation-builtins", label: "Documentation · Built-in types", detail: "Open the built-ins chapter", manual: "language/built-ins.html", fragment: "#the-type", keywords: "documentation builtins type reference" },
    { type: "action", id: "theme", label: "/theme — Choose a color palette", detail: "Preview and switch the site colors", keywords: "theme appearance color" },
    { type: "action", id: "close-pane", label: "Close source pane", detail: "Return to the full-width guide", keywords: "close pane editor" },
  ].filter((item) => `${item.label} ${item.detail} ${item.keywords}`.toLocaleLowerCase().includes(normalized));

  const pages = window.MonadPaletteUI?.destinationItems(query) || [];

  const sections = navLinks
    .filter((link) => link.hash && link.hash.startsWith("#"))
    .filter((link) => `${link.textContent} ${link.dataset.search || ""}`.toLocaleLowerCase().includes(normalized))
    .map((link) => ({
      type: "section",
      label: link.textContent.trim(),
      detail: "Guide section",
      hash: link.hash,
      href: link.href,
    }));

  const sourceLinks = [...document.querySelectorAll(".module-card, .function-group a, .compiler-source-card")]
    .filter((link) => `${link.textContent} ${link.href}`.toLocaleLowerCase().includes(normalized))
    .slice(0, 14)
    .map((link) => ({
      type: "source",
      label: link.textContent.trim().replace(/\s+/g, " "),
      detail: link.closest(".function-group")?.querySelector("h4")?.textContent.trim()
        || link.querySelector("small")?.textContent.trim()
        || "Open source",
      href: link.href,
    }));

  const indexedSymbols = normalized ? (coreSymbols || [])
    .filter((symbol) => `${symbol.name} ${symbol.path}`.toLocaleLowerCase().includes(normalized))
    .sort((left, right) => {
      const leftExact = left.name.toLocaleLowerCase() === normalized ? 0 : 1;
      const rightExact = right.name.toLocaleLowerCase() === normalized ? 0 : 1;
      return leftExact - rightExact
        || left.name.localeCompare(right.name)
        || left.path.localeCompare(right.path)
        || left.line - right.line;
    })
    .slice(0, 18)
    .map((symbol) => {
      const params = new URLSearchParams({
        path: symbol.path,
        line: String(symbol.line),
        mode: "read",
      });
      return {
        type: "source",
        label: symbol.name,
        detail: `${symbol.path}:${symbol.line}${symbol.signature ? ` · ${symbol.signature}` : ""}`,
        href: `/documentation/editor.html?${params.toString()}#source`,
      };
    }) : [];

  const manuals = manualPages
    .filter((page) => `${page.label} ${page.path}`.toLocaleLowerCase().includes(normalized))
    .slice(0, 10)
    .map((page) => ({
      type: "manual",
      id: `documentation:${page.path}`,
      manual: page.path,
      label: `Documentation · ${page.label}`,
      detail: page.path,
    }));

  const matchingFiles = normalized ? (projectFiles || [])
    .filter((path) => window.MonadFileGlobs?.matches(path, query) ?? path.toLocaleLowerCase().includes(normalized))
    .slice(0, 10)
    .map((path) => ({
      type: "file",
      path,
      label: path,
      detail: "Open project file",
    })) : [];
  return [...actions, ...pages, ...sections, ...sourceLinks, ...indexedSymbols, ...manuals, ...matchingFiles];
}

function guideManualSearchScope() {
  return guideManualScopeToggle?.checked && activeSourceRequest?.kind === "manual"
    ? activeSourceRequest.manual || ""
    : "";
}

function guideDocumentationQuery(query) {
  const parsed = window.MonadPaletteUI?.commandQuery(query, "docs");
  return parsed?.matched ? parsed.query : query.trim();
}

function guideManualSearchKeyFor(query, scope = guideManualSearchScope()) {
  return `${scope}\u001f${query}`;
}

function scheduleGuideManualSearch(query) {
  const context = window.MonadPaletteUI?.commandQuery(query, "docs");
  const normalized = context?.matched ? context.query : query.trim();
  const lower = normalized.toLocaleLowerCase();
  const scope = guideManualSearchScope();
  const searchKey = guideManualSearchKeyFor(normalized, scope);
  if (
    normalized.length < 2
    || (!context?.matched && (
      lower.startsWith("/")
      || /[*?]/.test(normalized)
      || normalized.includes("->")
      || normalized.includes("→")
      || normalized.includes("⟶")
    ))
  ) {
    window.clearTimeout(guideManualSearchTimer);
    guideManualSearchController?.abort();
    guideManualSearchKey = searchKey;
    guideManualSearchItems = [];
    guideManualSearchError = "";
    guideManualSearchPending = false;
    return;
  }
  if (searchKey === guideManualSearchKey) return;

  window.clearTimeout(guideManualSearchTimer);
  guideManualSearchController?.abort();
  guideManualSearchKey = searchKey;
  guideManualSearchItems = [];
  guideManualSearchError = "";
  guideManualSearchPending = true;
  const request = ++guideManualSearchRequest;
  guideManualSearchTimer = window.setTimeout(async () => {
    const controller = new AbortController();
    guideManualSearchController = controller;
    try {
      const parameters = new URLSearchParams({ q: normalized });
      if (scope) parameters.set("scope", scope);
      const response = await fetch(`/__api/manual-search?${parameters}`, {
        cache: "no-store",
        signal: controller.signal,
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || `Documentation search failed (${response.status}).`);
      if (
        request !== guideManualSearchRequest
        || guideDocumentationQuery(guidePaletteInput.value.trim().slice(0, 180)) !== normalized
        || guideManualSearchScope() !== scope
      ) return;
      guideManualSearchItems = (payload.results || []).map((result) => ({
        type: "manual",
        id: `documentation-search:${result.path}:${result.anchor}`,
        manual: result.path,
        fragment: result.anchor ? `#${encodeURIComponent(result.anchor)}` : "",
        label: `Documentation · ${result.title}${result.section && result.section !== result.title ? ` · ${result.section}` : ""}`,
        detail: result.path,
        snippet: result.snippet || "",
      }));
      guideManualSearchPending = false;
      renderGuidePalette();
    } catch (error) {
      if (error.name === "AbortError" || request !== guideManualSearchRequest) return;
      guideManualSearchError = error.message;
      guideManualSearchPending = false;
      renderGuidePalette();
    }
  }, 140);
}

function appendGuideSearchHighlights(target, text, query) {
  target.replaceChildren();
  const terms = [...new Set((query.match(/[\p{L}\p{N}]+/gu) || [])
    .map((term) => term.toLocaleLowerCase())
    .filter(Boolean))]
    .sort((left, right) => right.length - left.length);
  if (!terms.length) {
    target.append(document.createTextNode(text));
    return;
  }

  const folded = text.toLocaleLowerCase();
  let cursor = 0;
  while (cursor < text.length) {
    let bestIndex = -1;
    let bestTerm = "";
    for (const term of terms) {
      const match = folded.indexOf(term, cursor);
      if (match >= 0 && (bestIndex < 0 || match < bestIndex)) {
        bestIndex = match;
        bestTerm = term;
      }
    }
    if (bestIndex < 0) {
      target.append(document.createTextNode(text.slice(cursor)));
      break;
    }
    if (bestIndex > cursor) target.append(document.createTextNode(text.slice(cursor, bestIndex)));
    const mark = document.createElement("mark");
    mark.className = "manual-search-match";
    mark.textContent = text.slice(bestIndex, bestIndex + bestTerm.length);
    target.append(mark);
    cursor = bestIndex + bestTerm.length;
  }
}

function renderGuidePalette() {
  const query = guidePaletteInput.value.trim().slice(0, 180);
  scheduleGuideManualSearch(query);
  const documentationQuery = guideDocumentationQuery(query);
  const documentationOnly = window.MonadPaletteUI?.commandQuery(query, "docs")?.matched;
  const searchKey = guideManualSearchKeyFor(documentationQuery);
  guidePaletteItems = [
    ...guidePaletteCommands(query),
    ...(guideManualSearchKey === searchKey ? guideManualSearchItems : []),
  ];
  guidePaletteIndex = Math.min(guidePaletteIndex, Math.max(guidePaletteItems.length - 1, 0));
  clearPretextBlocks(guidePaletteResults);
  guidePaletteResults.replaceChildren();
  const pageContext = window.MonadPaletteUI?.contextFromQuery(query);
  const pageLabels = {
    overview: "Guide",
    core: "Core explorer",
    history: "History",
    changelog: "Changelog",
    blog: "Blog",
    "source-desk": "project files",
    shortcuts: "keyboard reference",
    settings: "Settings",
    downloads: "Downloads",
  };
  guidePaletteHint.textContent = /^(?:m-x|\/commands?|>)(?:\s|$)/i.test(query)
    ? `${window.MonadEmacsKeys?.availableCommands?.().length || 0} commands available · ${guidePaletteItems.length} shown · Enter to run`
    : documentationOnly
    ? documentationQuery.length < 2
      ? "Documentation only · enter at least two characters to search the complete local mirror."
      : guideManualSearchPending
        ? "Searching only the complete local Documentation mirror…"
        : guideManualSearchError
          ? `Documentation search unavailable: ${guideManualSearchError}`
          : guideManualSearchItems.length && guideManualSearchKey === searchKey
            ? `Documentation only · ${guideManualSearchItems.length} passages`
            : "Documentation only · no matches yet. Refine the phrase or wait for indexing."
    : pageContext
    ? `${pageLabels[pageContext.page] || "Current page"} only · select a result to open it or jump to its location.`
    : query.toLocaleLowerCase().startsWith("/theme")
    ? "Choose a palette. Swatches show paper, primary ink, and accent colors."
    : query.toLocaleLowerCase().startsWith("/recent")
      ? "Recently opened files are stored only in this browser."
      : /[*?]/.test(query)
      ? `Glob search · ${guidePaletteItems.filter((item) => item.type === "file").length} file results shown (up to 10) · Source Desk has completions.`
      : guideManualSearchPending
        ? guideManualSearchScope()
          ? `Searching ${guideManualSearchScope()}…`
          : "Searching the complete local documentation…"
        : guideManualSearchError
          ? `Documentation search unavailable: ${guideManualSearchError}`
          : guideManualSearchItems.length && guideManualSearchKey === searchKey
            ? `Full-text results · ${guideManualSearchItems.length} passages · ${guideManualSearchScope() || "all documentation"}`
            : "↑ ↓ move · Enter open · Esc close · /page for full-screen destinations · search local documentation";

  if (!guidePaletteItems.length) {
    const empty = document.createElement("p");
    empty.className = "palette-empty";
    empty.textContent = documentationOnly
      ? documentationQuery.length < 2
        ? "Type at least two characters after /docs to search local documentation."
        : guideManualSearchPending
          ? "Searching the local Documentation mirror…"
          : guideManualSearchError
            ? "The local Documentation search could not be completed."
            : "No matching Documentation passages. Try another phrase."
      : query.toLocaleLowerCase().startsWith("/recent")
      ? "No recently opened files yet."
      : guideManualSearchPending
        ? guideManualSearchScope()
          ? `Searching ${guideManualSearchScope()}…`
          : "Searching the complete local documentation…"
        : guideManualSearchError
          ? "The local documentation search could not be completed."
      : pageContext
        ? `No matching results in ${pageLabels[pageContext.page] || "this view"}.`
      : query && !projectFiles
        ? "Loading project files…"
        : "No matching guide sections, files, actions, or documentation passages.";
    guidePaletteResults.append(empty);
    return;
  }

  guidePaletteItems.forEach((item, index) => {
    const button = window.MonadPaletteUI?.createResult(item, index, {
      results: guidePaletteResults,
      selected: index === guidePaletteIndex,
      onSelect: () => runGuidePaletteItem(item),
      decorate: (detail) => {
        if (item.type === "executable") {
          const metadata = document.createElement("span");
          metadata.className = "monad-command-meta";
          metadata.textContent = [item.context, item.shortcut].filter(Boolean).join(" · ");
          detail.append(metadata);
          return;
        }
        if (item.type !== "manual" || !item.snippet) return;
        const snippet = document.createElement("span");
        snippet.className = "palette-result-snippet";
        appendGuideSearchHighlights(snippet, item.snippet, documentationQuery);
        detail.append(snippet);
      },
    });
    if (button) guidePaletteResults.append(button);
  });
  window.MonadPaletteUI?.syncActiveResult(guidePaletteInput, guidePaletteResults, guidePaletteIndex);
  observePretextBlocks(guidePaletteResults, ".palette-result-snippet");
}

function openGuidePalette(query = "") {
  if (window.MonadReactShell?.active) {
    document.dispatchEvent(new CustomEvent("monad-react-open-palette", { detail: { query } }));
    return;
  }
  if (isHtmlPagePreviewFrame()) {
    window.parent.postMessage(
      { type: "monad-docs-open-palette", query },
      window.location.origin,
    );
    return;
  }
  if (!guidePalette || !guidePaletteInput) return;
  const heading = document.querySelector("#guide-command-title");
  if (heading) heading.textContent = /^(?:M-x|\/commands?|>)/i.test(query)
    ? "Execute a command" : "Where would you like to go?";
  guidePaletteInput.placeholder = /^(?:M-x|\/commands?|>)/i.test(query)
    ? "Search executable commands…" : "Search pages, files, definitions…";
  guidePaletteInput.value = query;
  updateLegacyScopes();
  guidePaletteIndex = 0;
  if (!guidePalette.open) guidePalette.showModal();
  renderGuidePalette();
  void loadProjectFiles().then(() => {
    if (guidePalette.open) renderGuidePalette();
  });
  void loadCoreSymbols().then(() => {
    if (guidePalette.open) renderGuidePalette();
  });
  guidePaletteInput.focus();
  if (/^M-x\s/i.test(query)) {
    guidePaletteInput.setSelectionRange(guidePaletteInput.value.length, guidePaletteInput.value.length);
  } else {
    guidePaletteInput.select();
  }
}

function closeGuidePalette() {
  if (window.MonadReactShell?.active) return;
  if (guidePalette?.open) guidePalette.close();
}

function openManualInPane(item) {
  const url = new URL("/documentation/reader.html", window.location.origin);
  url.searchParams.set("manual", item.manual);
  if (item.fragment) url.hash = item.fragment;
  const request = sourceRequestFromUrl(url);
  if (request) {
    request.path = `Documentation · ${item.manual}`;
    openSourcePane(null, request);
  }
}

function runGuidePaletteItem(item) {
  if (item.type === "executable") {
    closeGuidePalette();
    if (!window.MonadEmacsKeys?.executeCommand?.(item.id)) {
      window.MonadCommandHub?.status?.(`Command unavailable: ${item.id}`);
    }
    return;
  }
  if (item.type === "theme") {
    window.MonadThemes?.apply(item.id);
    closeGuidePalette();
    return;
  }
  if (item.type === "manual") {
    closeGuidePalette();
    openManualInPane(item);
    return;
  }
  if (item.type === "destination") {
    closeGuidePalette();
    window.MonadPaletteUI?.navigateToDestination(item);
    return;
  }
  if (item.type === "page-match") {
    closeGuidePalette();
    if (!item.target?.isConnected) return;
    if (item.target.matches("a, button")) item.target.click();
    else item.target.scrollIntoView({ behavior: "smooth", block: "center" });
    return;
  }
  if (item.type === "section") {
    closeGuidePalette();
    const section = document.querySelector(item.hash);
    if (section) {
      history.replaceState(history.state, "", item.hash);
      section.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (item.href) {
      window.location.assign(item.href);
    }
    return;
  }
  if (item.type === "action" && item.id === "type-search") {
    closeGuidePalette();
    const section = document.querySelector("#core-search");
    const input = document.querySelector("#core-search-query");
    const form = document.querySelector("#core-search-form");
    if (section && input) {
      section.scrollIntoView({ behavior: "smooth", block: "center" });
      input.value = item.query || "";
      input.focus({ preventScroll: true });
      if (item.query) form?.requestSubmit();
    } else {
      const url = new URL("/documentation/core.html", window.location.origin);
      if (item.query) url.searchParams.set("q", item.query);
      window.location.assign(url);
    }
    return;
  }
  if (item.type === "file") {
    const url = new URL("/documentation/editor.html", window.location.origin);
    url.searchParams.set("path", item.path);
    url.searchParams.set("line", "1");
    url.searchParams.set("mode", "read");
    const request = sourceRequestFromUrl(url);
    if (request) {
      closeGuidePalette();
      openSourcePane(null, request);
    }
    return;
  }
  if (item.type === "source") {
    let request;
    try {
      request = sourceRequestFromUrl(new URL(item.href, window.location.href));
    } catch {
      return;
    }
    closeGuidePalette();
    if (request) openSourcePane(null, request);
    return;
  }
  if (item.type === "action") {
    if (item.id === "theme") {
      guidePaletteInput.value = "/theme";
      guidePaletteIndex = 0;
      renderGuidePalette();
    } else if (item.id === "recent-files") {
      guidePaletteInput.value = "/recent";
      guidePaletteIndex = 0;
      renderGuidePalette();
    } else if (item.id === "workspace") {
      const url = new URL("/documentation/editor.html", window.location.origin);
      const request = sourceRequestFromUrl(url);
      if (request) request.kind = "workspace";
      closeGuidePalette();
      if (request) openSourcePane(null, request);
    } else if (item.id === "close-pane") {
      closeGuidePalette();
      closeSourcePane();
    } else if (item.id === "trace") {
      closeGuidePalette();
      window.MonadPerformanceTrace?.open();

    }
  }
}

// Cycle 23: read-only React adapter. The legacy runtime continues to own
// executable commands, source-pane history, themes, and API results. The
// interface is consumed by React's CommandPalette and shares its search rules.
window.MonadGuidePaletteBridge = Object.freeze({
  query(query = "") {
    return guidePaletteCommands(String(query).trim().slice(0, 180));
  },
  run(item) {
    if (!item || typeof item !== "object") return;
    runGuidePaletteItem(item);
  },
  async preload() {
    await Promise.allSettled([loadProjectFiles(), loadCoreSymbols()]);
  },
});

function guideKeyboardCommandItems() {
  return [
    ...guidePaletteCommands(""),
    ...guidePaletteCommands("/page"),
    ...guidePaletteCommands("/theme"),
    ...guidePaletteCommands("/history"),
    ...guidePaletteCommands("/type"),
  ];
}

function guideKeyboardCommands() {
  const items = guideKeyboardCommandItems();
  const unique = new Map();
  for (const item of items) {
    if (!["action", "destination", "manual", "theme"].includes(item.type)) continue;
    const id = item.type === "destination"
      ? `destination:${item.id}`
      : item.type === "manual"
        ? `manual:${item.manual}:${item.fragment || ""}`
        : `${item.type}:${item.id}`;
    if (unique.has(id)) continue;
    unique.set(id, {
      id,
      label: item.label,
      detail: item.detail || item.keywords || "",
    });
  }
  return [...unique.values()];
}

window.MonadKeyboardInspector?.register(document.body.dataset.page || "overview", {
  getCommands: guideKeyboardCommands,
  run(commandId) {
    const item = guideKeyboardCommandItems().find((candidate) => {
      const id = candidate.type === "destination"
        ? `destination:${candidate.id}`
        : candidate.type === "manual"
          ? `manual:${candidate.manual}:${candidate.fragment || ""}`
          : ["action", "theme"].includes(candidate.type)
            ? `${candidate.type}:${candidate.id}`
            : "";
      return id === commandId;
    });
    if (!item) return false;
    runGuidePaletteItem(item);
    return true;
  },
  source: {
    path: "documentation/site.js",
    line: 2346,
    label: "guidePaletteCommands()",
  },
  dispatchSource: {
    path: "documentation/site.js",
    line: 2740,
    label: "runGuidePaletteItem()",
  },
});

if (guidePaletteButton) guidePaletteButton.addEventListener("click", () => openGuidePalette("M-x "));
if (pageSearchTrigger) pageSearchTrigger.addEventListener("click", () => openGuidePalette(""));
document.querySelector("#guide-command-close")?.addEventListener("click", closeGuidePalette);
guidePalette?.addEventListener("click", (event) => {
  if (event.target === guidePalette) closeGuidePalette();
});
guidePaletteInput?.addEventListener("input", () => {
  guidePaletteIndex = 0;
  renderGuidePalette();
});

// Keep the no-build fallback palette identical in interaction to the React
// component. Its four scopes are views over the same underlying command model.
const legacyScopePicker = document.querySelector(".monad-legacy-palette-scopes");
function updateLegacyScopes() {
  if (!legacyScopePicker || !guidePaletteInput) return;
  const query = guidePaletteInput.value;
  for (const button of legacyScopePicker.querySelectorAll("button[data-palette-scope]")) {
    const prefix = button.dataset.paletteScope;
    const pressed = prefix === "" ? !/^(?:M-x|\/docs|\/recent)(?:\s|$)/i.test(query)
      : query.toLowerCase().startsWith(prefix.trim().toLowerCase());
    button.setAttribute("aria-pressed", String(pressed));
  }
}
legacyScopePicker?.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-palette-scope]");
  if (!button || !guidePaletteInput) return;
  guidePaletteInput.value = button.dataset.paletteScope || "";
  guidePaletteIndex = 0;
  renderGuidePalette();
  guidePaletteInput.focus();
});
guidePaletteInput?.addEventListener("input", updateLegacyScopes);

guideManualScopeToggle?.addEventListener("change", () => {
  guidePaletteIndex = 0;
  renderGuidePalette();
});
window.MonadPaletteUI?.bindPickerNavigation({
  input: guidePaletteInput,
  results: guidePaletteResults,
  getItems: () => guidePaletteItems,
  getIndex: () => guidePaletteIndex,
  setIndex: (index) => { guidePaletteIndex = index; },
  render: renderGuidePalette,
  activate: runGuidePaletteItem,
});

window.addEventListener("monad-theme-change", (event) => {
  if (guidePalette?.open) renderGuidePalette();
  if (event.detail?.broadcast && sourceFrameReady && sourceFrame?.contentWindow) {
    sourceFrame.contentWindow.postMessage(
      { type: "monad-docs-theme", theme: event.detail.theme },
      window.location.origin,
    );
  }
});

void loadProjectStats();
void loadChangelog();
void loadBlogPosts();

if (window.location.protocol !== "file:") {
  let previousVersion;

  const watchForEdits = async () => {
    try {
      const response = await fetch("/__live", { cache: "no-store" });
      if (!response.ok) throw new Error(`Live endpoint returned ${response.status}`);
      const version = await response.text();

      if (previousVersion !== undefined && previousVersion !== version) {
        window.location.reload();
        return;
      }
      previousVersion = version;
    } catch {
      // The site remains usable when served without the included dev server.
    }

    window.setTimeout(watchForEdits, 1200);
  };

  watchForEdits();
}
