const sourceText = document.querySelector("#source-text");
const sourceCaret = document.querySelector("#editor-caret");
const multiCursorLayer = document.querySelector("#editor-multicursor-layer");
const sourceTextWrap = document.querySelector(".source-text-wrap");
const sourceHighlight = document.querySelector("#source-highlight");
const sourceLineFlash = document.querySelector("#source-line-flash");
const sourceDefinitionHover = document.querySelector("#source-definition-hover");
const filePathLabel = document.querySelector("#current-path");
const fileTitle = document.querySelector("#editor-panel-title");
const fileMessage = document.querySelector("#file-message");
const dirtyState = document.querySelector("#dirty-state");
const fileState = document.querySelector(".editor-file-state");
const cursorPosition = document.querySelector("#cursor-position");
const saveButton = document.querySelector("#save-file");
const saveLabel = document.querySelector("#save-label");
const openButton = document.querySelector("#open-file");
const reloadButton = document.querySelector("#reload-file");
const reviewConflictButton = document.querySelector("#review-conflict");
const conflictDialog = document.querySelector("#source-conflict-dialog");
const conflictStatus = document.querySelector("#source-conflict-status");
const conflictBase = document.querySelector("#source-conflict-base");
const conflictDisk = document.querySelector("#source-conflict-disk");
const conflictLocal = document.querySelector("#source-conflict-local");
const exportEditsButton = document.querySelector("#export-edits");
const filePathInput = document.querySelector("#file-path");
const fileFilter = document.querySelector("#file-filter");
const fileFilterSuggestions = document.querySelector("#file-filter-suggestions");
const fileList = document.querySelector("#file-list");
const fileCount = document.querySelector("#file-count");
const modeToggle = document.querySelector("#mode-toggle");
const showFileDirectoryButton = document.querySelector("#show-file-directory");
const copyLinkButton = document.querySelector("#copy-link");
const formatSourceButton = document.querySelector("#format-source");
const copySourceImageButton = document.querySelector("#copy-source-image");
const fullscreenToggle = document.querySelector("#fullscreen-toggle");
const editorFont = document.querySelector("#editor-font");
const bufferChangeCount = document.querySelector("#buffer-change-count");
const sourceMetadata = document.querySelector("#source-metadata");
const metadataPath = document.querySelector("#metadata-path");
const metadataKind = document.querySelector("#metadata-kind");
const metadataSize = document.querySelector("#metadata-size");
const metadataLines = document.querySelector("#metadata-lines");
const metadataModified = document.querySelector("#metadata-modified");
const metadataWorkingDiff = document.querySelector("#metadata-working-diff");
const metadataHash = document.querySelector("#metadata-hash");
const definitionPicker = document.querySelector("#definition-picker");
const definitionToggle = document.querySelector("#definition-toggle");
const definitionLinks = document.querySelector("#definition-links");
const codeSurface = document.querySelector("#source");
const readerPane = document.querySelector("#reader-pane");
const htmlPagePreview = document.querySelector("#html-page-preview");
const htmlPagePreviewFrame = document.querySelector("#html-page-preview-frame");
const htmlPagePreviewLocation = document.querySelector("#html-page-preview-location");
const readerContent = document.querySelector("#reader-content");
const readerOutline = document.querySelector("#reader-outline");
const readerFormat = document.querySelector("#reader-format");
const readerLocation = document.querySelector("#reader-location");
const mediaViewer = document.querySelector("#media-viewer");
const mediaViewerContent = document.querySelector("#media-viewer-content");
const mediaDescription = document.querySelector("#media-description");
const mediaDownload = document.querySelector("#media-download");
const archiveExplorer = document.querySelector("#archive-explorer");
const folderView = document.querySelector("#folder-view");
const folderTitle = document.querySelector("#folder-title");
const folderDescription = document.querySelector("#folder-description");
const folderItems = document.querySelector("#folder-items");
const folderUp = document.querySelector("#folder-up");
const folderBreadcrumbs = document.querySelector("#folder-breadcrumbs");
const folderFileCount = document.querySelector("#folder-file-count");
const folderSubfolderCount = document.querySelector("#folder-subfolder-count");
const folderSize = document.querySelector("#folder-size");
const folderChangeCount = document.querySelector("#folder-change-count");
const commandButton = document.querySelector("#command-button");
const shortcutsButton = document.querySelector("#shortcuts-button");
const commandPalette = document.querySelector("#command-palette");
const paletteInput = document.querySelector("#palette-input");
const paletteResults = document.querySelector("#palette-results");
const paletteHint = document.querySelector("#palette-hint");
const shortcutDialog = document.querySelector("#shortcut-dialog");
const editorCanvas = document.createElement("canvas");
const editorContext = editorCanvas.getContext("2d");
const syntaxGlyphs = window.MonadUnicode?.glyphs() || [];

const FILE_RENDER_LIMIT = 100;
const PALETTE_FILE_LIMIT = 12;
const MAX_PALETTE_QUERY_LENGTH = 180;
const MAX_MONAD_HIGHLIGHT_LENGTH = 192 * 1024;
const FILE_GLOB_COMPLETIONS = [
  { value: "*.org", detail: "Every Org filename, in any folder" },
  { value: "**/*.org", detail: "Org files at any directory depth" },
  { value: "**/*.md", detail: "Markdown files at any depth" },
  { value: "**/*.mon", detail: "Monad source files at any depth" },
  { value: "mark/docs/*.mark", detail: "Mark-authored Monad documentation" },
  { value: "src/**/*.c", detail: "C sources under src/" },
  { value: "tests/**/*.mon", detail: "Monad tests at any depth" },
];

let availableFiles = [];
let availableFileMetadata = new Map();
let availableDirectories = new Set([""]);
let workingTreeChanges = new Map();
let workingTreeError = "";
let visibleFileMatches = [];
let fileFilterSuggestionItems = [];
let activeFileFilterSuggestion = -1;
let currentPath = "";
let currentFolder = "";
let savedContent = "";
let savedHash = "";
let currentKind = "";
let canEdit = false;
let viewMode = "read";
let killRing = "";
let blinkTimer = 0;
let blinkTransitions = 0;
let cursorVisible = false;
let conflict = false;
let savePending = false;
let fileLoadRequest = 0;
let fileLoadController = null;
let paletteItems = [];
let activePaletteIndex = 0;
let paletteOpener = null;
let symbolSources = new Map();
let definitionPickerKey = null;
let syntaxFrame = 0;
let hoverFrame = 0;
let hoverHideTimer = 0;
let pendingHoverPoint = null;
let activeHoverDefinition = null;
let activeHoverLexeme = null;
let sourceLexemes = new Map();
let hoverLineNumber = 1;
let hoverLineStart = 0;
let sourceEditor = null;
let pendingPreviewPosition = null;
let definitionFlashTimer = 0;
let bufferDiffTimer = 0;
let bufferDiffController = null;
let bufferDiff = { added: 0, removed: 0, binary: false };
let metadataLineTimer = 0;
let fileHistory = [];
let fileHistoryIndex = -1;
let markPosition = null;
// File buffers are tab-scoped and keep unsaved drafts in memory. They are not
// localStorage: source text must never be persisted silently across sessions.
const sourceBuffers = new window.MonadSourceBuffers.Registry();
function snapshotSourceBuffer() {
  if (!currentPath || !sourceBuffers.get(currentPath) || currentKind !== 'text') return;
  sourceBuffers.record(currentPath, {
    text: sourceText.value, mode: viewMode, mark: markPosition,
    position: captureSourcePosition(), conflict,
  });
}
function sourceBufferEntries() {
  snapshotSourceBuffer();
  return sourceBuffers.entries().map(b => ({path:b.path,kind:b.kind,
    name:b.path.split('/').at(-1), modified:sourceBuffers.dirty(b.path),
    selected:b.path===currentPath,mode:b.mode,conflict:b.conflict}));
}

if (window.parent !== window) {
  document.body.classList.add("is-embedded");
  const initialParams = new URLSearchParams(window.location.search);
  const initialPath = initialParams.get("path") || "";
  if (
    initialParams.get("mode") === "read"
    || (initialParams.get("mode") !== "edit" && initialPath)
  ) {
    document.body.classList.add("is-reading-view");
  }
}

function announce(message) {
  fileMessage.textContent = message;
}

function postToParent(type, details = {}) {
  if (window.parent === window) return;
  window.parent.postMessage({ type, ...details }, window.location.origin);
}

function applyTheme(themeId, notifyParent = true) {
  return window.MonadThemes?.apply(themeId, { broadcast: notifyParent }) || false;
}

function isDirty() {
  return Boolean(currentPath && canEdit && sourceText.value !== savedContent);
}

function updateDirtyState() {
  const dirty = isDirty();
  if (conflict && dirty) dirtyState.textContent = "Save conflict · export edits before reloading";
  else if (dirty) dirtyState.textContent = "Unsaved changes";
  else if (!currentPath) dirtyState.textContent = "No file open";
  else if (!canEdit) dirtyState.textContent = "Read-only file";
  else dirtyState.textContent = viewMode === "read" ? "Reading" : "Saved";
  fileState.classList.toggle("is-dirty", dirty);
  fileState.classList.toggle("is-conflict", conflict && dirty);
  if (exportEditsButton) exportEditsButton.hidden = !dirty;
  saveButton.disabled = savePending || !currentPath || !canEdit || viewMode !== "edit" || !dirty;
}

function lineAt(position) {
  let line = 1;
  let lineStart = 0;
  for (let index = 0; index < position; index += 1) {
    if (sourceText.value.charCodeAt(index) === 10) {
      line += 1;
      lineStart = index + 1;
    }
  }
  return { line, lineStart };
}

function updateCursorPosition() {
  const position = sourceText.selectionStart;
  const { line, lineStart } = lineAt(position);
  cursorPosition.textContent = `Ln ${line}, Col ${position - lineStart + 1}`;
}

function syncSourceHighlightScroll() {
  if (!sourceHighlight || sourceHighlight.hidden) return;
  sourceHighlight.style.transform = `translate(${-sourceText.scrollLeft}px, ${-sourceText.scrollTop}px)`;
}

function markHoverLexeme(range) {
  activeHoverLexeme?.classList.remove("monad-lexeme--definition-target");
  activeHoverLexeme = range ? sourceLexemes.get(`${range.start}:${range.end}`) || null : null;
  activeHoverLexeme?.classList.add("monad-lexeme--definition-target");
}

function refreshSourceSyntax() {
  if (!sourceHighlight || !sourceTextWrap) return;
  const isMonadSource = currentKind === "text" && /\.(mon|wisp)$/i.test(currentPath);
  window.MonadUnicode?.setSourceContext(sourceText, isMonadSource ? "monad" : "other");
  const shouldHighlight = viewMode === "read"
    && isMonadSource
    && sourceText.value.length <= MAX_MONAD_HIGHLIGHT_LENGTH
    && Boolean(window.MonadSyntax);
  if (!shouldHighlight) {
    const hadHighlight = !sourceHighlight.hidden
      || sourceTextWrap.classList.contains("has-monad-syntax")
      || sourceHighlight.childNodes.length > 0;
    sourceTextWrap.classList.remove("has-monad-syntax");
    sourceHighlight.hidden = true;
    if (hadHighlight) sourceHighlight.replaceChildren();
    sourceLexemes = new Map();
    activeHoverLexeme = null;
    return;
  }

  sourceTextWrap.classList.add("has-monad-syntax");
  sourceHighlight.hidden = false;
  sourceLexemes = window.MonadSyntax.highlight(sourceHighlight, sourceText.value, {
    glyphs: syntaxGlyphs,
  });
  activeHoverLexeme = null;
  markHoverLexeme(activeHoverDefinition);
  syncSourceHighlightScroll();
}

function scheduleSourceSyntax() {
  if (viewMode !== "read") return;
  if (syntaxFrame) window.cancelAnimationFrame(syntaxFrame);
  syntaxFrame = window.requestAnimationFrame(() => {
    syntaxFrame = 0;
    refreshSourceSyntax();
  });
}

function updateCaretPosition() {
  if (!sourceText || !sourceCaret || document.activeElement !== sourceText || sourceText.readOnly) return;

  const position = sourceText.selectionStart;
  const { line, lineStart } = lineAt(position);
  const prefix = sourceText.value.slice(lineStart, position);
  let linePrefix = "";
  let displayColumn = 0;
  for (const character of prefix) {
    if (character === "\t") {
      const spaces = 2 - (displayColumn % 2);
      linePrefix += " ".repeat(spaces);
      displayColumn += spaces;
    } else {
      linePrefix += character;
      displayColumn += 1;
    }
  }
  const style = window.getComputedStyle(sourceText);
  editorContext.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  const left = Number.parseFloat(style.paddingLeft) || 0;
  const top = Number.parseFloat(style.paddingTop) || 0;
  const lineHeight = Number.parseFloat(style.lineHeight) || 21;
  const x = left + editorContext.measureText(linePrefix).width - sourceText.scrollLeft;
  const y = top + (line - 1) * lineHeight - sourceText.scrollTop;
  const next = sourceText.value.slice(position, sourceEditor?.nextCharacterOffset?.(sourceText.value, position) || position + 1);
  const glyph = next && next !== "\n" ? next : " ";
  sourceCaret.textContent = glyph;
  sourceCaret.style.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  sourceCaret.style.lineHeight = style.lineHeight;
  sourceCaret.style.width = `${Math.max(1, editorContext.measureText(glyph).width)}px`;
  sourceCaret.style.transform = `translate(${x}px, ${y}px)`;
  sourceCaret.style.height = `${lineHeight}px`;
}

function showCaret() {
  sourceCaret.classList.toggle(
    "is-visible",
    cursorVisible
      && document.activeElement === sourceText
      && viewMode === "edit"
      && !sourceText.readOnly
      && sourceText.selectionStart === sourceText.selectionEnd,
  );
}

function resetCaretBlink() {
  window.clearInterval(blinkTimer);
  blinkTransitions = 0;
  cursorVisible = true;
  updateCaretPosition();
  showCaret();

  if (
    document.activeElement !== sourceText
    || viewMode !== "edit"
    || sourceText.readOnly
    || window.matchMedia("(prefers-reduced-motion: reduce)").matches
  ) return;

  blinkTimer = window.setInterval(() => {
    blinkTransitions += 1;
    if (blinkTransitions >= 20) {
      window.clearInterval(blinkTimer);
      cursorVisible = true;
      showCaret();
      return;
    }

    cursorVisible = !cursorVisible;
    showCaret();
  }, 500);
}

function updateEditorState() {
  updateCursorPosition();
  updateCaretPosition();
  updateDirtyState();
  if (viewMode === "read") updateDefinitionPicker();
}

function scrollToLine(line) {
  const targetLine = Math.max(1, Number.parseInt(line, 10) || 1);
  let position = 0;
  for (let currentLine = 1; currentLine < targetLine; currentLine += 1) {
    const newline = sourceText.value.indexOf("\n", position);
    if (newline < 0) {
      position = sourceText.value.length;
      break;
    }
    position = newline + 1;
  }

  sourceText.setSelectionRange(position, position);
  const lineHeight = Number.parseFloat(window.getComputedStyle(sourceText).lineHeight) || 21;
  const definitionWidgetHeight = Number.parseFloat(
    sourceTextWrap.style.getPropertyValue("--definition-widget-height"),
  ) || 0;
  sourceText.scrollTop = Math.max(0, definitionWidgetHeight + (targetLine - 1) * lineHeight);
  sourceText.focus();
  updateEditorState();
  resetCaretBlink();
}

function flashDefinitionLine(line) {
  if (!sourceLineFlash || sourceText.disabled || viewMode !== "read" || codeSurface.hidden) return;
  const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  const targetLine = Math.max(1, Number.parseInt(line, 10) || 1);
  const style = window.getComputedStyle(sourceText);
  const lineHeight = Number.parseFloat(style.lineHeight) || 21;
  const paddingTop = Number.parseFloat(style.paddingTop) || 0;
  sourceLineFlash.style.top = `${paddingTop + (targetLine - 1) * lineHeight - sourceText.scrollTop}px`;
  sourceLineFlash.style.height = `${lineHeight}px`;
  sourceLineFlash.hidden = false;
  sourceLineFlash.classList.remove("is-active");
  void sourceLineFlash.offsetWidth;
  sourceLineFlash.classList.add("is-active");
  window.clearTimeout(definitionFlashTimer);
  definitionFlashTimer = window.setTimeout(() => {
    sourceLineFlash.classList.remove("is-active");
    sourceLineFlash.hidden = true;
  }, prefersReducedMotion ? 650 : 1450);
}

function captureSourcePosition() {
  const selectionStart = sourceText.selectionStart;
  const inlineChoice = readerContent.querySelector(".definition-choice-panel[data-inline-choice]");
  const position = {
    path: currentPath,
    mode: viewMode,
    line: lineAt(selectionStart).line,
    scrollTop: sourceText.scrollTop,
    scrollLeft: sourceText.scrollLeft,
    selectionStart,
    selectionEnd: sourceText.selectionEnd,
    selectionDirection: sourceText.selectionDirection,
    readerScrollTop: readerPane.scrollTop,
    readerScrollLeft: readerPane.scrollLeft,
    fragment: window.location.hash,
    definitionChoicesOpen: Boolean(definitionLinks && !definitionLinks.hidden),
    definitionToken: definitionLinks?.dataset.token || "",
    inlineChoiceToken: inlineChoice?.dataset.inlineChoice || "",
    inlineChoiceAnchorIndex: inlineChoice?.dataset.anchorIndex || "",
  };
  if (!htmlPagePreview.hidden) {
    try {
      position.previewScrollTop = htmlPagePreviewFrame.contentWindow.scrollY;
      position.previewScrollLeft = htmlPagePreviewFrame.contentWindow.scrollX;
    } catch {}
  }
  return position;
}

function restoreSourcePosition(position) {
  if (!position || position.path !== currentPath || currentKind !== "text") return false;
  const start = Math.max(0, Math.min(sourceText.value.length, Number(position.selectionStart) || 0));
  const end = Math.max(start, Math.min(sourceText.value.length, Number(position.selectionEnd) || start));
  sourceText.setSelectionRange(start, end, position.selectionDirection === 'backward' ? 'backward' : 'forward');
  if (!codeSurface.hidden) sourceText.focus({ preventScroll: true });
  if (!readerPane.hidden) {
    readerPane.scrollTop = Math.max(0, Number(position.readerScrollTop) || 0);
    readerPane.scrollLeft = Math.max(0, Number(position.readerScrollLeft) || 0);
    if (position.inlineChoiceToken && position.inlineChoiceAnchorIndex !== "") {
      requestAnimationFrame(() => restoreInlineDefinitionChoices(position));
    }
  } else if (!htmlPagePreview.hidden) {
    pendingPreviewPosition = {
      top: Math.max(0, Number(position.previewScrollTop) || 0),
      left: Math.max(0, Number(position.previewScrollLeft) || 0),
      fragment: typeof position.fragment === "string" ? position.fragment : "",
    };
    applyPreviewPosition();
  } else {
    const restoreBufferScroll = () => {
      sourceText.scrollTop = Math.max(0, Number(position.scrollTop) || 0);
      sourceText.scrollLeft = Math.max(0, Number(position.scrollLeft) || 0);
    };
    const token = position.definitionToken || sourceText.value.slice(start, end).trim();
    const candidates = position.definitionChoicesOpen ? definitionCandidates(token, currentPath) : [];
    if (candidates.length > 1) {
      renderDefinitionChoices(token, candidates);
      requestAnimationFrame(() => requestAnimationFrame(restoreBufferScroll));
    } else {
      restoreBufferScroll();
    }
  }
  updateEditorState();
  resetCaretBlink();
  return true;
}

function commitStandaloneDefinitionHistory(previousUrl, previousState, previousPosition) {
  if (window.parent !== window) return;
  const targetUrl = window.location.href;
  const targetState = history.state && typeof history.state === "object" ? history.state : {};
  history.replaceState(
    { ...previousState, monadDocsEditor: { position: previousPosition } },
    "",
    previousUrl,
  );
  history.pushState(
    { ...targetState, monadDocsEditor: { position: captureSourcePosition() } },
    "",
    targetUrl,
  );
}

function applyPreviewPosition() {
  if (!pendingPreviewPosition || htmlPagePreview.hidden) return;
  const win = htmlPagePreviewFrame.contentWindow;
  if (!win || win.location.href === "about:blank" || win.document.readyState !== "complete") return;
  const preview = pendingPreviewPosition;
  pendingPreviewPosition = null;
  if (preview.fragment) {
    try {
      const target = win.document.getElementById(decodeURIComponent(preview.fragment.slice(1)));
      target?.scrollIntoView({ block: "start" });
    } catch {}
  }
  win.scrollTo(preview.left, preview.top);
}

function updateUrl(path, line = 1, mode = "edit", fragment = "") {
  if (!path) return;
  const query = new URLSearchParams({ path, line: String(line), mode });
  const hash = fragment || (mode === "read" && isReadPreviewDocument(path) ? "#workspace" : "#source");
  const state = history.state && typeof history.state === "object" ? history.state : {};
  history.replaceState(state, "", `editor.html?${query.toString()}${hash}`);
}

function markCurrentFile(path) {
  for (const button of fileList.querySelectorAll(".source-file-button")) {
    const active = button.dataset.path === path;
    if (active) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
}

function fileSuffix(path) {
  const dot = path.lastIndexOf(".");
  return dot >= 0 ? path.slice(dot).toLowerCase() : "";
}

function isRichDocument(path) {
  return [".md", ".org", ".rst"].includes(fileSuffix(path));
}

function isHtmlPage(path) {
  return fileSuffix(path) === ".html";
}

function isReadPreviewDocument(path) {
  return isRichDocument(path) || isHtmlPage(path);
}

function projectPageUrl(path) {
  return `/${path.split("/").map((part) => encodeURIComponent(part)).join("/")}`;
}

function clearHtmlPagePreview() {
  htmlPagePreview.hidden = true;
  htmlPagePreviewFrame.src = "about:blank";
}

function setMode(nextMode, focusEditor = false, fragment = "") {
  if (!currentPath || currentKind !== "text") return;
  if (nextMode === "edit" && !canEdit) return;
  viewMode = nextMode === "read" ? "read" : "edit";
  resetHoverLineCache();
  document.body.classList.toggle("is-reading-view", viewMode === "read");
  const richDocument = isRichDocument(currentPath);
  const isRenderedDocument = richDocument && viewMode === "read";
  const htmlPage = isHtmlPage(currentPath);
  const isHtmlPagePreview = htmlPage && viewMode === "read";

  readerPane.hidden = !isRenderedDocument;
  htmlPagePreview.hidden = !isHtmlPagePreview;
  archiveExplorer.hidden = true;
  window.MonadArchiveExplorer?.close();
  folderView.hidden = true;
  mediaViewer.hidden = true;
  codeSurface.hidden = isRenderedDocument || isHtmlPagePreview;
  sourceText.disabled = !canEdit;
  sourceText.readOnly = !canEdit || viewMode === "read";
  modeToggle.hidden = !canEdit;
  modeToggle.textContent = viewMode === "read"
    ? (htmlPage ? "Edit source" : "Edit")
    : (richDocument || htmlPage ? "Preview" : "Read");
  cursorPosition.hidden = isRenderedDocument || isHtmlPagePreview;
  sourceText.setAttribute(
    "aria-label",
    sourceText.readOnly
      ? `Read-only source text from ${currentPath}. Use arrow keys to navigate.`
      : `Editable source text from ${currentPath}. Use arrow keys or Emacs key bindings to navigate.`,
  );

  if (isRenderedDocument) {
    readerFormat.textContent = fileSuffix(currentPath).slice(1).toUpperCase() + " · READING VIEW";
    readerLocation.textContent = currentPath;
    renderDocument(sourceText.value, currentPath);
  }
  if (isHtmlPagePreview) {
    htmlPagePreviewLocation.textContent = currentPath;
    htmlPagePreviewFrame.title = `Rendered page preview: ${currentPath}`;
    const previewFragment = fragment === "#workspace" ? "" : fragment;
    htmlPagePreviewFrame.src = `${projectPageUrl(currentPath)}${previewFragment}`;
  } else {
    htmlPagePreviewFrame.src = "about:blank";
  }

  window.MonadCommentHeadings?.sync({
    text: sourceText.value,
    currentPath,
    readMode: sourceText.readOnly,
  });
  refreshSourceSyntax();
  updateDirtyState();
  updateDefinitionPicker();
  showCaret();
  updateUrl(currentPath, lineAt(sourceText.selectionStart).line, viewMode, fragment);
  if (focusEditor && viewMode === "edit") {
    sourceText.focus();
    resetCaretBlink();
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function normalizedProjectPath(rawPath, currentFile) {
  const baseParts = rawPath.startsWith("/") ? [] : currentFile.split("/").slice(0, -1);
  const parts = [...baseParts];
  for (const rawPart of rawPath.replace(/^\//, "").split("/")) {
    let part;
    try {
      part = decodeURIComponent(rawPart);
    } catch {
      return null;
    }
    if (!part || part === ".") continue;
    if (part === "..") {
      if (!parts.length) return null;
      parts.pop();
      continue;
    }
    if (part.includes("\\") || part === ".git" || part === "build") return null;
    parts.push(part);
  }
  const path = parts.join("/");
  if (!path) return null;
  return path;
}

function resolveReaderTarget(target, currentFile) {
  let raw = String(target).trim();
  if (!raw) return null;
  if (/^(https?:|mailto:|tel:)/i.test(raw)) {
    try {
      const externalUrl = new URL(raw);
      if (["http:", "https:", "mailto:", "tel:"].includes(externalUrl.protocol)) {
        return { kind: "external", href: externalUrl.href };
      }
    } catch {
      return null;
    }
    return null;
  }
  if (raw.startsWith("//")) {
    try {
      const externalUrl = new URL(`${window.location.protocol}${raw}`);
      return { kind: "external", href: externalUrl.href };
    } catch {
      return null;
    }
  }
  if (/^[a-z][a-z0-9+.-]*:/i.test(raw) && !raw.startsWith("file:")) return null;
  if (raw.startsWith("file:")) raw = raw.slice(5);

  let line = 0;
  let fragment = "";
  const orgAnchor = raw.indexOf("::");
  if (orgAnchor >= 0) {
    const anchor = raw.slice(orgAnchor + 2);
    raw = raw.slice(0, orgAnchor);
    if (/^\d+$/.test(anchor)) line = Number.parseInt(anchor, 10);
    else if (anchor) fragment = anchor.replace(/^#/, "");
  }
  const hashIndex = raw.indexOf("#");
  if (hashIndex >= 0) {
    fragment = raw.slice(hashIndex + 1) || fragment;
    raw = raw.slice(0, hashIndex);
  }
  const queryIndex = raw.indexOf("?");
  if (queryIndex >= 0) raw = raw.slice(0, queryIndex);

  if (!raw) {
    return { kind: "fragment", href: `#${encodeURIComponent(fragment)}` };
  }
  const hadTrailingSlash = raw.endsWith("/");
  const path = normalizedProjectPath(raw, currentFile);
  if (!path) return null;
  if (hadTrailingSlash) {
    const query = new URLSearchParams({ folder: path });
    return { kind: "local", path, folder: true, href: `editor.html?${query.toString()}` };
  }

  const query = new URLSearchParams({ path });
  const mode = isReadPreviewDocument(path) ? "read" : "edit";
  query.set("mode", mode);
  if (line) query.set("line", String(line));
  const suffix = fragment ? `#${encodeURIComponent(fragment)}` : line ? "#source" : "";
  return { kind: "local", path, line, href: `editor.html?${query.toString()}${suffix}` };
}

function imageFileUrl(path) {
  const safeSuffixes = new Set([".gif", ".jpeg", ".jpg", ".png", ".svg", ".webp"]);
  if (!safeSuffixes.has(fileSuffix(path))) return "";
  return "/" + path.split("/").map((part) => encodeURIComponent(part)).join("/");
}

function renderInline(text, currentFile) {
  const tokenPattern = /!\[([^\]]*)\]\(([^)]+)\)|\[([^\]]+)\]\(([^)]+)\)|\[\[([^\]]+)\](?:\[([^\]]*)\])?\]|`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|~~([^~]+)~~|\*([^*\n]+)\*|\/([^/\n]+)\/|\+([^+\n]+)\+|(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\]|(?<!\$)\$(?!\$)[^$\n]+\$(?!\$))/g;
  let output = "";
  let cursor = 0;
  let match;
  while ((match = tokenPattern.exec(text)) !== null) {
    output += escapeHtml(text.slice(cursor, match.index));
    cursor = tokenPattern.lastIndex;

    if (match[1] !== undefined) {
      const target = resolveReaderTarget(match[2], currentFile);
      const imagePath = target?.kind === "local" && !target.folder ? imageFileUrl(target.path) : "";
      if (imagePath) output += `<img class="reader-inline-image" src="${escapeHtml(imagePath)}" alt="${escapeHtml(match[1])}" loading="lazy" decoding="async">`;
      else output += escapeHtml(match[1] || "Image");
    } else if (match[3] !== undefined) {
      output += renderLink(match[4], match[3], currentFile);
    } else if (match[5] !== undefined) {
      output += renderLink(match[5], match[6] || match[5], currentFile);
    } else if (match[7] !== undefined) {
      const name = match[7].trim();
      const symbol = resolveSymbolSource(name, currentFile);
      const candidates = definitionCandidates(name, currentFile);
      if (symbol) {
        output += `<a class="reader-file-link reader-symbol-link" data-symbol="${escapeHtml(name)}" href="${escapeHtml(symbol.href)}"><code>${escapeHtml(match[7])}</code></a>`;
      } else if (candidates.length) {
        output += `<a class="reader-symbol-search" href="#symbol-search" data-symbol="${escapeHtml(name)}" aria-label="Choose a source definition for ${escapeHtml(name)}"><code>${escapeHtml(match[7])}</code></a>`;
      } else {
        output += `<code>${escapeHtml(match[7])}</code>`;
      }
    } else if (match[8] !== undefined || match[9] !== undefined) {
      output += `<strong>${escapeHtml(match[8] || match[9])}</strong>`;
    } else if (match[10] !== undefined) {
      output += `<del>${escapeHtml(match[10])}</del>`;
    } else if (match[11] !== undefined || match[12] !== undefined) {
      output += `<em>${escapeHtml(match[11] || match[12])}</em>`;
    } else if (match[13] !== undefined) {
      output += `<u>${escapeHtml(match[13])}</u>`;
    } else if (match[14] !== undefined) {
      output += `<span class="reader-math">${escapeHtml(match[14])}</span>`;
    }
  }
  output += escapeHtml(text.slice(cursor));
  return output;
}

function renderLink(target, label, currentFile) {
  const resolved = resolveReaderTarget(target, currentFile);
  const safeLabel = renderInlineLabel(label);
  if (!resolved) return safeLabel;
  if (resolved.kind === "fragment") return `<a href="${escapeHtml(resolved.href)}">${safeLabel}</a>`;
  if (resolved.kind === "external") {
    return `<a href="${escapeHtml(resolved.href)}" target="_blank" rel="noopener noreferrer">${safeLabel}</a>`;
  }
  return `<a class="reader-file-link" href="${escapeHtml(resolved.href)}">${safeLabel}</a>`;
}

function renderInlineLabel(label) {
  return escapeHtml(label).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function plainHeadingText(text) {
  return text
    .replace(/!?\[([^\]]*)\]\([^)]+\)/g, "$1")
    .replace(/\[\[([^\]]+)\](?:\[([^\]]*)\])?\]/g, (_, target, label) => label || target.split("/").pop())
    .replace(/[`~=*+/]/g, "")
    .replace(/\s+#*\s*$/, "")
    .trim();
}

function slugify(text) {
  return plainHeadingText(text)
    .normalize("NFKD")
    .toLocaleLowerCase()
    .replace(/[^\p{Letter}\p{Number}\s-]/gu, "")
    .trim()
    .replace(/[\s-]+/g, "-") || "section";
}

function splitTableRow(line) {
  let row = line.trim();
  if (row.startsWith("|")) row = row.slice(1);
  if (row.endsWith("|")) row = row.slice(0, -1);
  return row.split(/(?<!\\)\|/).map((cell) => cell.replace(/\\\|/g, "|").trim());
}

function isTableSeparator(line) {
  const cells = splitTableRow(line);
  return cells.length > 0 && cells.every((cell) => /^:?-{2,}:?$/.test(cell) || /^[-+]+$/.test(cell));
}

function renderDocument(source, path) {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const headings = [];
  const codeBlocks = [];
  const output = [];
  let paragraph = [];
  let listKind = "";
  let listItems = [];
  let quoteLines = [];
  let title = "";
  let inYamlHeader = false;
  let generatedHeadingIds = new Set();

  if (lines[0]?.trim() === "---") inYamlHeader = true;
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    const trimmed = line.trim();

    if (inYamlHeader) {
      if (index > 0 && trimmed === "---") {
        inYamlHeader = false;
      } else {
        const metadataTitle = trimmed.match(/^title:\s*(.*?)\s*$/i);
        if (metadataTitle) {
          let value = metadataTitle[1];
          if (value.length >= 2 && value[0] === value.at(-1) && value[0] === "'") {
            value = value.slice(1, -1).replaceAll("''", "'");
          } else if (value.length >= 2 && value[0] === value.at(-1) && value[0] === '"') {
            try {
              const decoded = JSON.parse(value);
              if (typeof decoded === "string") value = decoded;
            } catch {
              // Keep editable front matter visible as plain title text.
            }
          }
          title = value;
        }
      }
      index += 1;
      continue;
    }

    if (trimmed === "$$" || trimmed === "\\[") {
      const closing = trimmed === "$$" ? "$$" : "\\]";
      let closingIndex = index + 1;
      while (closingIndex < lines.length && lines[closingIndex].trim() !== closing) closingIndex += 1;
      if (closingIndex < lines.length) {
        flushBlocks();
        const equation = lines.slice(index + 1, closingIndex).join("\n");
        output.push(
          `<div class="reader-math-block">${escapeHtml(`${trimmed}\n${equation}\n${closing}`)}</div>`,
        );
        index = closingIndex + 1;
        continue;
      }
    }

    const metadataTitle = trimmed.match(/^#\+title:\s*(.+)$/i);
    if (metadataTitle) {
      title = metadataTitle[1].trim();
      index += 1;
      continue;
    }
    if (/^#\+(author|date|email|options|startup|property|setupfile|include):/i.test(trimmed)) {
      index += 1;
      continue;
    }
    if (/^#\+(?:begin_export|begin_comment)\b/i.test(trimmed)) {
      const blockName = trimmed.match(/^#\+begin_([\w-]+)/i)?.[1] || "export";
      index += 1;
      while (index < lines.length && !new RegExp(`^\\s*#\\+end_${blockName}\\b`, "i").test(lines[index])) index += 1;
      index += 1;
      continue;
    }
    if (/^:PROPERTIES:\s*$/i.test(trimmed)) {
      index += 1;
      while (index < lines.length && !/^\s*:END:\s*$/i.test(lines[index])) index += 1;
      index += 1;
      continue;
    }
    if (/^#\+begin_(src|example|verse|quote)\b/i.test(trimmed)) {
      flushBlocks();
      const [, blockKind, language = ""] = trimmed.match(/^#\+begin_(src|example|verse|quote)\s*([^\s]*)/i) || [];
      const content = [];
      index += 1;
      while (index < lines.length && !new RegExp(`^\\s*#\\+end_${blockKind}\\b`, "i").test(lines[index])) {
        content.push(lines[index]);
        index += 1;
      }
      if (blockKind.toLowerCase() === "quote" || blockKind.toLowerCase() === "verse") {
        output.push(`<blockquote><p>${renderInline(content.join(" ").trim(), path)}</p></blockquote>`);
      } else {
        output.push(renderCodeBlock(content.join("\n"), language, codeBlocks));
      }
      index += 1;
      continue;
    }

    const markdownFence = trimmed.match(/^(`{3,}|~{3,})\s*([\w.+-]*)\s*$/);
    if (markdownFence) {
      flushBlocks();
      const fence = markdownFence[1];
      const language = markdownFence[2];
      const content = [];
      index += 1;
      while (index < lines.length && !new RegExp(`^\\s*${fence[0]}{${fence.length},}\\s*$`).test(lines[index])) {
        content.push(lines[index]);
        index += 1;
      }
      output.push(renderCodeBlock(content.join("\n"), language, codeBlocks));
      index += 1;
      continue;
    }

    const orgHeading = trimmed.match(/^(\*{1,6})\s+(?:(?:TODO|DONE|WAITING|CANCELLED)\s+)?(.+?)\s*$/i);
    const markdownHeading = trimmed.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/);
    const headingMatch = orgHeading || markdownHeading;
    if (headingMatch) {
      flushBlocks();
      const level = headingMatch[1].length;
      const headingText = headingMatch[2].replace(/\s+:[\w:@#%]+(?::[\w:@#%]+)*:$/, "").trim();
      const label = plainHeadingText(headingText);
      const stem = slugify(headingText);
      let id = stem;
      let suffix = 2;
      while (generatedHeadingIds.has(id)) id = `${stem}-${suffix++}`;
      generatedHeadingIds.add(id);
      headings.push({ id, level, label });
      output.push(`<h${level} id="${escapeHtml(id)}">${renderInline(headingText, path)}</h${level}>`);
      index += 1;
      continue;
    }

    if (/^\s*```/.test(line) || /^\s*~~~/.test(line)) {
      flushBlocks();
      index += 1;
      continue;
    }
    if (/^\s*#\+/.test(line) || /^\s*#\s/.test(line)) {
      flushBlocks();
      index += 1;
      continue;
    }
    if (/^\s*:END:\s*$/i.test(line) || /^\s*:[A-Z][A-Z0-9_-]*:\s*$/i.test(line)) {
      flushBlocks();
      index += 1;
      continue;
    }
    if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      flushBlocks();
      output.push("<hr>");
      index += 1;
      continue;
    }

    if (/^\s*\|.*\|?\s*$/.test(line) && line.includes("|")) {
      flushBlocks();
      const tableLines = [];
      while (index < lines.length && /^\s*\|.*\|?\s*$/.test(lines[index]) && lines[index].includes("|")) {
        tableLines.push(lines[index]);
        index += 1;
      }
      output.push(renderTable(tableLines, path));
      continue;
    }

    const listMatch = line.match(/^\s*(?:([-+*])|(\d+)[.)])\s+(.*)$/);
    if (listMatch) {
      flushParagraphAndQuote();
      const nextKind = listMatch[2] ? "ol" : "ul";
      if (listKind && listKind !== nextKind) flushList();
      listKind = nextKind;
      let itemText = listMatch[3];
      const task = itemText.match(/^\[([ xX])\]\s+(.*)$/);
      if (task) {
        itemText = `<input type="checkbox" disabled${task[1].toLowerCase() === "x" ? " checked" : ""}>${renderInline(task[2], path)}`;
      } else {
        itemText = renderInline(itemText, path);
      }
      listItems.push(itemText);
      index += 1;
      continue;
    }

    const quoteMatch = line.match(/^\s*>\s?(.*)$/);
    if (quoteMatch) {
      flushParagraphAndList();
      quoteLines.push(quoteMatch[1]);
      index += 1;
      continue;
    }

    if (!trimmed) {
      flushBlocks();
      index += 1;
      continue;
    }

    flushListAndQuote();
    paragraph.push(trimmed);
    index += 1;
  }
  flushBlocks();

  if (title) {
    const titleId = slugify(title);
    if (!generatedHeadingIds.has(titleId)) {
      headings.unshift({ id: titleId, level: 1, label: plainHeadingText(title) });
      output.unshift(`<h1 id="${escapeHtml(titleId)}">${renderInline(title, path)}</h1>`);
    }
  }

  readerContent.innerHTML = output.join("\n") || "<p>This file has no readable content.</p>";
  foldRenderedDocumentSections();
  window.MonadMath?.render(readerContent);
  renderOutline(headings);
  readerContent.dataset.codeBlocks = JSON.stringify(codeBlocks);

  function flushParagraph() {
    if (!paragraph.length) return;
    output.push(`<p>${renderInline(paragraph.join(" "), path)}</p>`);
    paragraph = [];
  }

  function flushList() {
    if (!listItems.length) {
      listKind = "";
      return;
    }
    output.push(`<${listKind}>${listItems.map((item) => `<li>${item}</li>`).join("")}</${listKind}>`);
    listItems = [];
    listKind = "";
  }

  function flushQuote() {
    if (!quoteLines.length) return;
    output.push(`<blockquote><p>${renderInline(quoteLines.join(" "), path)}</p></blockquote>`);
    quoteLines = [];
  }

  function flushParagraphAndQuote() {
    flushParagraph();
    flushQuote();
  }

  function flushParagraphAndList() {
    flushParagraph();
    flushList();
  }

  function flushListAndQuote() {
    flushList();
    flushQuote();
  }

  function flushBlocks() {
    flushParagraph();
    flushList();
    flushQuote();
  }
}

function foldRenderedDocumentSections() {
  const root = document.createDocumentFragment();
  const stack = [];
  for (const element of [...readerContent.children]) {
    const headingLevel = /^H([2-6])$/.exec(element.tagName);
    if (!headingLevel) {
      (stack.at(-1)?.body || root).append(element);
      continue;
    }

    const level = Number(headingLevel[1]);
    while (stack.length && stack.at(-1).level >= level) stack.pop();
    const section = document.createElement("details");
    section.className = "reader-section-fold";
    section.open = true;
    section.dataset.level = String(level);
    const summary = document.createElement("summary");
    summary.append(element);
    const body = document.createElement("div");
    body.className = "reader-section-body";
    section.append(summary, body);
    section.addEventListener("toggle", () => {
      body.hidden = !section.open;
    });
    (stack.at(-1)?.body || root).append(section);
    stack.push({ level, section, body });
  }
  readerContent.replaceChildren(root);
}

function renderCodeBlock(code, language, codeBlocks) {
  const index = codeBlocks.push(code) - 1;
  const className = language ? ` class="language-${escapeHtml(language)}"` : "";
  return `<div class="reader-code-block"><button class="copy-code-button" type="button" data-code-index="${index}">Copy</button><pre><code${className}>${escapeHtml(code)}</code></pre></div>`;
}

function renderTable(lines, path) {
  const rows = lines.map(splitTableRow);
  if (!rows.length) return "";
  let headings = rows[0];
  let body = rows.slice(1);
  if (body.length && isTableSeparator(lines[1])) body = body.slice(1);
  if (!body.length && headings.length === 1) {
    return `<p>${renderInline(headings[0], path)}</p>`;
  }
  return `<div class="reader-table-wrap"><table><thead><tr>${headings.map((cell) => `<th scope="col">${renderInline(cell, path)}</th>`).join("")}</tr></thead><tbody>${body.map((row) => `<tr>${headings.map((_, column) => `<td>${renderInline(row[column] || "", path)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function renderOutline(headings) {
  readerOutline.replaceChildren();
  const visibleHeadings = headings.filter((heading) => heading.level <= 4);
  for (const heading of visibleHeadings) {
    const link = document.createElement("a");
    link.href = `#${encodeURIComponent(heading.id)}`;
    link.dataset.level = String(heading.level);
    link.textContent = heading.label;
    readerOutline.append(link);
  }
  readerOutline.hidden = visibleHeadings.length < 3;
}

readerOutline.addEventListener("click", (event) => {
  const link = event.target.closest("a[href^='#']");
  if (!link) return;
  const target = document.getElementById(decodeURIComponent(link.hash.slice(1)));
  let section = target?.closest(".reader-section-fold");
  while (section) {
    section.open = true;
    const body = section.querySelector(":scope > .reader-section-body");
    if (body) body.hidden = false;
    section = section.parentElement.closest(".reader-section-fold");
  }
});

function scrollToReaderFragment(fragment) {
  if (!fragment) return;
  let id;
  try {
    id = decodeURIComponent(fragment.replace(/^#/, ""));
  } catch {
    id = fragment.replace(/^#/, "");
  }
  const target = document.getElementById(id);
  let section = target?.closest(".reader-section-fold");
  while (section) {
    section.open = true;
    const body = section.querySelector(":scope > .reader-section-body");
    if (body) body.hidden = false;
    section = section.parentElement.closest(".reader-section-fold");
  }
  window.requestAnimationFrame(() => {
    target?.scrollIntoView({ block: "start" });
  });
}

function showFolder(folder, force = false) {
  const normalizedFolder = String(folder || "").replace(/^\/+|\/+$/g, "");
  if (normalizedFolder && !availableDirectories.has(normalizedFolder)) {
    announce(`No project directory named ${normalizedFolder}.`);
    return false;
  }
  // Folder navigation is a buffer switch, not a destructive file close.
  // Keep the current source draft, point and revision in memory.
  snapshotSourceBuffer();
  fileLoadRequest += 1;
  fileLoadController?.abort();
  fileLoadController = null;
  window.clearTimeout(bufferDiffTimer);
  bufferDiffController?.abort();
  currentFolder = normalizedFolder;
  currentPath = "";
  savedContent = "";
  savedHash = "";
  bufferDiff = { added: 0, removed: 0, binary: false };
  currentKind = "folder";
  resetHoverLineCache();
  document.body.classList.remove("is-reading-view");
  canEdit = false;
  conflict = false;
  if (reviewConflictButton) reviewConflictButton.hidden = true;
  conflictDialog?.close?.();
  updateDefinitionPicker();
  sourceText.value = "";
  window.MonadCommentHeadings?.sync({ text: "", currentPath: "", readMode: true });
  sourceEditor?.reset();
  refreshSourceSyntax();
  sourceText.disabled = true;
  sourceText.readOnly = true;
  codeSurface.hidden = true;
  readerPane.hidden = true;
  clearHtmlPagePreview();
  archiveExplorer.hidden = true;
  window.MonadArchiveExplorer?.close();
  mediaViewer.hidden = true;
  folderView.hidden = false;
  modeToggle.hidden = true;
  reloadButton.hidden = true;
  copyLinkButton.disabled = true;
  filePathInput.value = "";
  fileFilter.value = normalizedFolder ? `${normalizedFolder}/` : "";
  fileTitle.textContent = normalizedFolder || "Repository root";
  filePathLabel.textContent = normalizedFolder || "Repository root";
  sourceMetadata.hidden = true;
  showFileDirectoryButton.hidden = true;
  formatSourceButton.hidden = true;
  copySourceImageButton.hidden = true;
  bufferChangeCount.hidden = true;
  renderFolderListing(normalizedFolder);
  renderFileList(fileFilter.value);
  updateDirtyState();
  announce(`Browsing ${normalizedFolder ? `${normalizedFolder}/` : "the repository root"}. Select a directory or file.`);
  const query = new URLSearchParams({ folder: normalizedFolder });
  history.replaceState(null, "", `editor.html?${query.toString()}#workspace`);
  postToParent("monad-docs-folder-opened", { folder: normalizedFolder });
  return true;
}

function showMedia(payload) {
  document.body.classList.add("is-reading-view");
  resetHoverLineCache();
  updateDefinitionPicker();
  sourceText.value = "";
  window.MonadCommentHeadings?.sync({ text: "", currentPath: "", readMode: true });
  sourceEditor?.reset();
  refreshSourceSyntax();
  sourceText.disabled = true;
  sourceText.readOnly = true;
  codeSurface.hidden = true;
  readerPane.hidden = true;
  clearHtmlPagePreview();
  archiveExplorer.hidden = true;
  window.MonadArchiveExplorer?.close();
  folderView.hidden = true;
  mediaViewer.hidden = false;
  modeToggle.hidden = true;
  reloadButton.hidden = true;
  copyLinkButton.disabled = false;
  cursorPosition.hidden = true;
  mediaViewerContent.replaceChildren();
  mediaDownload.href = payload.url;
  mediaDownload.textContent = payload.kind === "large" ? "Open original file" : "Download original";
  mediaDescription.textContent = payload.kind === "large"
    ? `File exceeds the 4 MiB text-editor limit · ${formatFileSize(payload.size)}`
    : `${payload.mime || "Binary file"} · Read-only preview`;
  mediaDownload.hidden = false;

  const suffix = fileSuffix(currentPath);
  let preview;
  if (payload.kind === "media" && [".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg"].includes(suffix)) {
    preview = document.createElement("img");
    preview.src = payload.url;
    preview.alt = currentPath;
  } else if (payload.kind === "media" && suffix === ".pdf") {
    preview = document.createElement("iframe");
    preview.src = payload.url;
    preview.title = `PDF preview: ${currentPath}`;
  } else if (payload.kind === "media" && [".mp3", ".wav"].includes(suffix)) {
    preview = document.createElement("audio");
    preview.controls = true;
    preview.src = payload.url;
  } else if (payload.kind === "media" && [".mp4", ".webm", ".mov"].includes(suffix)) {
    preview = document.createElement("video");
    preview.controls = true;
    preview.src = payload.url;
  }

  if (preview) {
    mediaViewerContent.append(preview);
  } else {
    const message = document.createElement("p");
    message.className = "media-viewer-message";
    message.textContent = payload.kind === "large"
      ? "This file is larger than the safe in-browser text limit. Open or download the original file."
      : "This binary file has no in-page preview. It remains available as a read-only download.";
    mediaViewerContent.append(message);
  }
}

function showArchive() {
  document.body.classList.add("is-reading-view");
  resetHoverLineCache();
  updateDefinitionPicker();
  sourceText.value = "";
  window.MonadCommentHeadings?.sync({ text: "", currentPath: "", readMode: true });
  sourceEditor?.reset();
  refreshSourceSyntax();
  sourceText.disabled = true;
  sourceText.readOnly = true;
  codeSurface.hidden = true;
  readerPane.hidden = true;
  clearHtmlPagePreview();
  mediaViewer.hidden = true;
  folderView.hidden = true;
  archiveExplorer.hidden = false;
  modeToggle.hidden = true;
  reloadButton.hidden = true;
  copyLinkButton.disabled = false;
  cursorPosition.hidden = true;
  sourceMetadata.hidden = true;
  showFileDirectoryButton.hidden = true;
  formatSourceButton.hidden = true;
  copySourceImageButton.hidden = true;
  bufferChangeCount.hidden = true;
  window.MonadArchiveExplorer?.open(currentPath);
}

function formatFileSize(size) {
  if (!Number.isFinite(size)) return "unknown size";
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KiB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MiB`;
}

function renderDiffValue(target, stats) {
  if (!target) return;
  target.replaceChildren();
  if (!stats) {
    target.textContent = "unavailable";
    return;
  }
  if (stats.status) {
    const status = document.createElement("span");
    status.className = `change-status change-status--${stats.status}`;
    status.textContent = stats.status;
    target.append(status);
  }
  appendChangePair(target, {
    added: Number.isFinite(stats.added) ? stats.added : 0,
    removed: Number.isFinite(stats.removed) ? stats.removed : 0,
    binaryFiles: stats.binary ? 1 : 0,
    unknownFiles: stats.unknownFiles || 0,
  });
}

function updateBufferDiffDisplay(stats) {
  bufferDiff = stats;
  bufferChangeCount.replaceChildren();
  bufferChangeCount.title = "";
  if (stats) {
    appendChangePair(bufferChangeCount, {
      added: Number.isFinite(stats.added) ? stats.added : 0,
      removed: Number.isFinite(stats.removed) ? stats.removed : 0,
      binaryFiles: stats.binary ? 1 : 0,
    });
  } else {
    bufferChangeCount.textContent = "Δ unavailable";
  }
  bufferChangeCount.hidden = !currentPath || currentKind !== "text";
}

function updateCurrentFileMetadata(payload = {}) {
  const info = availableFileMetadata.get(currentPath) || {};
  metadataPath.textContent = currentPath || "—";
  metadataKind.textContent = payload.kind || info.kind || "—";
  metadataSize.textContent = Number.isFinite(payload.size)
    ? formatFileSize(payload.size)
    : Number.isFinite(info.size) ? formatFileSize(info.size) : "—";
  metadataLines.textContent = Number.isFinite(payload.lines)
    ? payload.lines.toLocaleString()
    : currentKind === "text" ? String(sourceText.value.split("\n").length) : "—";
  const modified = Number.isFinite(payload.modified) ? payload.modified : info.modified;
  metadataModified.textContent = Number.isFinite(modified)
    ? new Date(modified * 1000).toLocaleString()
    : "—";
  metadataHash.textContent = savedHash ? `${savedHash.slice(0, 16)}…` : "—";
  const change = workingTreeChanges.get(currentPath);
  renderDiffValue(
    metadataWorkingDiff,
    currentPath && !workingTreeError
      ? { ...workingTreeTotals(currentPath), status: change?.status || "clean" }
      : null,
  );
  sourceMetadata.hidden = !currentPath;
  showFileDirectoryButton.hidden = !currentPath;
  formatSourceButton.hidden = !currentPath || !canEdit || fileSuffix(currentPath) !== ".mon";
  copySourceImageButton.hidden = !currentPath || currentKind !== "text";
}

function scheduleCurrentFileLineCount() {
  window.clearTimeout(metadataLineTimer);
  metadataLineTimer = window.setTimeout(() => {
    metadataLineTimer = 0;
    if (currentPath && currentKind === "text") {
      metadataLines.textContent = sourceText.value.split("\n").length.toLocaleString();
    }
  }, 180);
}

function scheduleBufferDiff() {
  window.clearTimeout(bufferDiffTimer);
  bufferDiffController?.abort();
  if (!currentPath || currentKind !== "text" || !canEdit || sourceText.value === savedContent) {
    updateBufferDiffDisplay({ added: 0, removed: 0, binary: false });
    return;
  }
  bufferDiffTimer = window.setTimeout(async () => {
    const path = currentPath;
    const content = sourceText.value;
    const controller = new AbortController();
    bufferDiffController = controller;
    try {
      const response = await fetch("/__api/diff", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, original: savedContent, current: content }),
        signal: controller.signal,
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || `Diff request failed (${response.status}).`);
      if (path !== currentPath || content !== sourceText.value) return;
      updateBufferDiffDisplay(payload);
    } catch (error) {
      if (error.name !== "AbortError" && path === currentPath) {
        updateBufferDiffDisplay(null);
        bufferChangeCount.title = error.message;
      }
    }
  }, 240);
}

async function loadWorkingTreeChanges() {
  try {
    const response = await fetch("/__api/changes", { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Git change request failed (${response.status}).`);
    workingTreeChanges = new Map(
      (payload.changes || [])
        .filter((change) => change && typeof change.path === "string")
        .map((change) => [change.path, change]),
    );
    workingTreeError = "";
    const paths = allCatalogPaths();
    availableDirectories = buildDirectoryIndex(paths);
    renderFileList(fileFilter.value);
    if (currentKind === "folder" || folderView.hidden === false) renderFolderListing(currentFolder);
    if (currentPath) updateCurrentFileMetadata();
  } catch (error) {
    workingTreeChanges = new Map();
    workingTreeError = error.message;
    if (metadataWorkingDiff) {
      metadataWorkingDiff.textContent = "unavailable";
      metadataWorkingDiff.title = error.message;
    }
    if (fileMessage) fileMessage.title = error.message;
    renderFileList(fileFilter.value);
    if (currentKind === "folder" || folderView.hidden === false) renderFolderListing(currentFolder);
    if (currentPath) updateCurrentFileMetadata();
  }
}

async function loadFile(
  path,
  line = 1,
  force = false,
  requestedMode = "",
  fragment = "",
  trackHistory = true,
  restorePosition = null,
  definitionNavigation = false,
) {
  const requestedPath = path.trim();
  if (!requestedPath) {
    announce("Enter a project-relative file path.");
    return false;
  }

  // Visiting an already selected buffer must not discard its undo history.
  // A same-file location request still updates the view/line when required.
  if (!force && requestedPath === currentPath && currentKind === 'text') {
    if (requestedMode && requestedMode !== viewMode) setMode(requestedMode, requestedMode === 'edit',fragment);
    if (restorePosition) restoreSourcePosition(restorePosition);
    else if (definitionNavigation || Number.parseInt(line,10)>1) scrollToLine(line);
    return true;
  }
  // Visiting a file must not destroy an unsaved buffer. The disk and draft
  // revisions remain distinct until an explicit successful save or revert.
  snapshotSourceBuffer();
  const cached = force ? null : sourceBuffers.get(requestedPath);
  const requestId = ++fileLoadRequest;
  fileLoadController?.abort();
  fileLoadController = new AbortController();
  resetHoverLineCache();
  announce(`Opening ${requestedPath}…`);
  openButton.disabled = true;
  try {
    let payload;
    if (cached) {
      payload = cached.payload;
    } else {
      const response = await fetch(`/__api/source?path=${encodeURIComponent(requestedPath)}`, {
        cache: "no-store",
        signal: fileLoadController.signal,
      });
      payload = await response.json();
      if (requestId !== fileLoadRequest) return false;
      if (!response.ok) throw new Error(payload.error || `File request failed (${response.status}).`);
    }
    if (requestId !== fileLoadRequest) return false;
    if (force && sourceBuffers.get(payload.path)) {
      // A successful explicit reload is the only destructive replacement.
      sourceBuffers.kill(payload.path,{discard:true});
    }
    const sourceBuffer = sourceBuffers.visit(payload);
    currentPath = payload.path;
    currentFolder = parentDirectory(currentPath);
    markPosition = sourceBuffer.mark;
    currentKind = payload.kind;
    window.MonadUnicode?.setSourceContext(
      sourceText,
      payload.kind === "text" && /\.(mon|wisp)$/i.test(payload.path) ? "monad" : "other",
    );
    savedHash = sourceBuffer.revision;
    savedContent = sourceBuffer.saved;
    canEdit = sourceBuffer.editable;
    conflict = sourceBuffer.conflict;
    reloadButton.hidden = !conflict;
    reviewConflictButton.hidden = !conflict;
    if (conflictDialog?.open) conflictDialog.close();
    filePathInput.value = currentPath;
    filePathLabel.textContent = currentPath;
    fileTitle.textContent = currentPath;
    copyLinkButton.disabled = false;
    markCurrentFile(currentPath);

    if (payload.kind !== "text") {
      viewMode = "read";
      if (window.MonadArchiveExplorer?.supports(currentPath)) showArchive();
      else showMedia(payload);
      updateCurrentFileMetadata(payload);
      updateBufferDiffDisplay({ added: 0, removed: 0, binary: false });
      updateDirtyState();
      updateUrl(currentPath, line, "read", fragment);
      announce(`Opened read-only preview for ${currentPath}.`);
      window.MonadRecentFiles?.remember(currentPath);
      if (trackHistory) rememberFileHistory(currentPath);
      postToParent("monad-docs-file-opened", {
        path: currentPath,
        line: Math.max(1, Number.parseInt(line, 10) || 1),
        fragment: fragment || window.location.hash,
        mode: viewMode,
        position: null,
        definitionNavigation,
      });
      return true;
    }

    sourceText.value = sourceBuffer.text;
    sourceEditor?.reset();
    sourceText.disabled = !canEdit;
    sourceText.readOnly = !canEdit;
    folderView.hidden = true;
    mediaViewer.hidden = true;
    const defaultMode = "read";
    viewMode = requestedMode === "read" ? "read" : requestedMode === "edit" ? "edit"
      : cached ? sourceBuffer.mode : defaultMode;
    if (!canEdit) viewMode = "read";
    setMode(viewMode, viewMode === "edit", fragment);
    updateCurrentFileMetadata(payload);
    updateBufferDiffDisplay({ added: 0, removed: 0, binary: false });
    renderFileList(fileFilter.value);
    const positionToRestore = restorePosition || (cached && sourceBuffer.position);
    const restoredPosition = positionToRestore && restoreSourcePosition(positionToRestore);
    if (!restoredPosition) {
      if (isRichDocument(currentPath) && viewMode === "read") {
        if (fragment) scrollToReaderFragment(fragment);
      } else if (!(isHtmlPage(currentPath) && viewMode === "read")) {
        scrollToLine(line);
      }
    }
    updateUrl(currentPath, line, viewMode, fragment);
    updateDirtyState();
    if (sourceBuffers.dirty(currentPath)) scheduleBufferDiff();
    window.MonadSourceBuffersUI?.updateCount?.();
    announce(sourceBuffers.dirty(currentPath)
      ? `Switched to ${currentPath} · unsaved draft preserved in this tab.`
      : `Opened ${currentPath}${canEdit ? "." : " read-only."}`);
    window.MonadRecentFiles?.remember(currentPath);
    if (trackHistory) rememberFileHistory(currentPath);
    postToParent("monad-docs-file-opened", {
      path: currentPath,
      line: Math.max(1, Number.parseInt(line, 10) || 1),
      fragment: fragment || window.location.hash,
      mode: viewMode,
      position: captureSourcePosition(),
      definitionNavigation,
    });
    return true;
  } catch (error) {
    if (requestId === fileLoadRequest && error.name !== "AbortError") announce(error.message);
    return false;
  } finally {
    if (requestId === fileLoadRequest) {
      openButton.disabled = false;
      fileLoadController = null;
    }
  }
}

async function saveFile({allowInRead=false}={}) {
  // Emacs save-buffer operates on the buffer even when its selected display is
  // a read-only preview. The toolbar remains disabled in preview mode.
  if (!currentPath || !canEdit || !isDirty() || savePending || (!allowInRead && viewMode !== 'edit')) return;

  savePending = true;
  saveButton.disabled = true;
  saveLabel.textContent = "Saving…";
  announce(`Saving ${currentPath}…`);
  const contentBeingSaved = sourceText.value;
  const hashBeingSaved = savedHash;
  const pathBeingSaved = currentPath;

  try {
    const response = await fetch("/__api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        path: pathBeingSaved,
        content: contentBeingSaved,
        sha256: hashBeingSaved,
      }),
    });
    const payload = await response.json();
    const stillVisible = window.MonadSourceState.isCurrentSave(pathBeingSaved, hashBeingSaved, currentPath, savedHash);
    if (response.status === 409) {
      sourceBuffers.setConflict(pathBeingSaved,hashBeingSaved);
      if (!stillVisible) return;
      conflict = true;
      reloadButton.hidden = false;
      reviewConflictButton.hidden = false;
      announce(`${payload.error} Export your unsaved buffer before reloading.`);
      return;
    }
    if (!response.ok) throw new Error(payload.error || `Save failed (${response.status}).`);

    sourceBuffers.saved(pathBeingSaved,hashBeingSaved,contentBeingSaved,payload.sha256);
    window.MonadSourceBuffersUI?.updateCount?.();
    if (!stillVisible) return;
    savedHash = payload.sha256;
    savedContent = contentBeingSaved;
    conflict = false;
    reloadButton.hidden = true;
    reviewConflictButton.hidden = true;
    if (conflictDialog?.open) conflictDialog.close();
    announce(`Saved ${currentPath}.`);
    const size = Number.isFinite(payload.size) ? payload.size : new Blob([savedContent]).size;
    const lines = savedContent.split("\n").length;
    const metadata = availableFileMetadata.get(currentPath) || { path: currentPath };
    availableFileMetadata.set(currentPath, {
      ...metadata,
      kind: "text",
      size,
      modified: Date.now() / 1000,
    });
    updateCurrentFileMetadata({ kind: "text", size, lines });
    updateBufferDiffDisplay({ added: 0, removed: 0, binary: false });
    void loadWorkingTreeChanges();
  } catch (error) {
    announce(error.message);
  } finally {
    savePending = false;
    saveLabel.textContent = "Save";
    updateDirtyState();
  }
}

function conflictPreview(text) {
  // The full UTF-8 content is retained in the editor and can be exported.
  // Limit DOM rendering for large files to keep the modal interactive.
  const limit = 96 * 1024;
  if (text.length <= limit) return text;
  return `${text.slice(0, limit)}\n\n… Preview truncated at ${limit.toLocaleString()} characters. Export for the complete buffer.`;
}

async function reviewSourceConflict() {
  if (!conflict || !currentPath || !isDirty()) return;
  const path = currentPath;
  conflictStatus.textContent = `Loading latest revision of ${path}…`;
  conflictBase.textContent = conflictPreview(savedContent);
  conflictLocal.textContent = conflictPreview(sourceText.value);
  conflictDisk.textContent = "Loading…";
  if (!conflictDialog.open) conflictDialog.showModal();
  try {
    const response = await fetch(`/__api/source?path=${encodeURIComponent(path)}`, { cache: "no-store" });
    const payload = await response.json();
    if (currentPath !== path || !conflictDialog.open) return;
    if (!response.ok) throw new Error(payload.error || `Could not load disk revision (${response.status}).`);
    if (payload.kind !== "text") throw new Error("The disk file is no longer editable UTF-8 source.");
    conflictDisk.textContent = conflictPreview(window.MonadSourceState.normalizeEditorText(payload.content));
    conflictStatus.textContent = `Opened: ${savedHash.slice(0, 12)} · Latest on disk: ${payload.sha256.slice(0, 12)} · Local buffer remains unsaved.`;
  } catch (error) {
    if (currentPath !== path) return;
    conflictDisk.textContent = "Latest disk version unavailable.";
    conflictStatus.textContent = error.message;
  }
}

function exportUnsavedSource() {
  if (!isDirty()) return;
  const filename = window.MonadSourceState.exportName(currentPath);
  const blob = new Blob([sourceText.value], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.hidden = true;
  document.body.append(anchor);
  try {
    anchor.click();
    announce(`Exported ${filename}. Your repository file was not changed.`);
  } finally {
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

function replaceSelection(text) {
  if (sourceEditor) sourceEditor.replace(text);
  else sourceText.setRangeText(text, sourceText.selectionStart, sourceText.selectionEnd, "end");
  resetHoverLineCache();
  scheduleSourceSyntax();
  updateEditorState();
  resetCaretBlink();
}

function moveCursor(position) {
  const next = Math.max(0, Math.min(sourceText.value.length, position));
  sourceText.setSelectionRange(next, next);
  updateEditorState();
  resetCaretBlink();
}

function moveVertical(direction) {
  if (sourceEditor) {
    sourceEditor.move(direction, "line", markPosition !== null);
    updateEditorState();
    resetCaretBlink();
    return;
  }
  const cursor = sourceText.selectionStart;
  const { lineStart } = lineAt(cursor);
  const column = cursor - lineStart;
  const previousLineStart = lineStart > 0 ? sourceText.value.lastIndexOf("\n", lineStart - 2) + 1 : 0;
  const nextLineBreak = sourceText.value.indexOf("\n", cursor);

  if (direction < 0) {
    if (lineStart === 0) return;
    moveCursor(Math.min(lineStart - 1, previousLineStart + column));
    return;
  }

  if (nextLineBreak < 0) return;
  const nextLineStart = nextLineBreak + 1;
  const nextLineEndBreak = sourceText.value.indexOf("\n", nextLineStart);
  const nextLineEnd = nextLineEndBreak < 0 ? sourceText.value.length : nextLineEndBreak;
  moveCursor(Math.min(nextLineEnd, nextLineStart + column));
}

function moveWord(direction) {
  if (sourceEditor) {
    sourceEditor.move(direction, "word", markPosition !== null);
    updateEditorState();
    resetCaretBlink();
    return;
  }
  let position = sourceText.selectionStart;
  const text = sourceText.value;
  if (direction < 0) {
    while (position > 0 && /\s/.test(text[position - 1])) position -= 1;
    while (position > 0 && !/\s/.test(text[position - 1])) position -= 1;
  } else {
    while (position < text.length && !/\s/.test(text[position])) position += 1;
    while (position < text.length && /\s/.test(text[position])) position += 1;
  }
  moveCursor(position);
}

function handleEmacsBinding(event) {
  if (!event.ctrlKey || event.altKey || event.metaKey || (event.shiftKey && event.key !== "/")) return false;
  const key = event.key.toLowerCase();
  if (key === "s") {
    event.preventDefault();
    saveFile();
    return true;
  }
  if (viewMode !== "edit" || sourceText.readOnly || sourceText.disabled) return false;

  const cursor = sourceText.selectionStart;
  const line = lineAt(cursor);

  switch (key) {
    case "f":
      event.preventDefault();
      sourceEditor?.move(1, "character", markPosition !== null);
      updateEditorState();
      resetCaretBlink();
      return true;
    case "b":
      event.preventDefault();
      sourceEditor?.move(-1, "character", markPosition !== null);
      updateEditorState();
      resetCaretBlink();
      return true;
    case "n":
      event.preventDefault();
      moveVertical(1);
      return true;
    case "p":
      event.preventDefault();
      moveVertical(-1);
      return true;
    case "a":
      event.preventDefault();
      sourceEditor?.move(-1, "line-start", markPosition !== null);
      updateEditorState();
      resetCaretBlink();
      return true;
    case "e":
      event.preventDefault();
      sourceEditor?.move(1, "line-end", markPosition !== null);
      updateEditorState();
      resetCaretBlink();
      return true;
    case "k": {
      event.preventDefault();
      const selections = sourceEditor?.selections() || [{
        anchor: sourceText.selectionStart,
        head: sourceText.selectionEnd,
      }];
      const operations = selections.map((selection, owner) => {
        const start = Math.min(selection.anchor, selection.head);
        let end = Math.max(selection.anchor, selection.head);
        if (start === end) {
          const newline = sourceText.value.indexOf("\n", start);
          end = newline < 0 ? sourceText.value.length : newline;
          if (end === start && end < sourceText.value.length) end += 1;
        }
        return { start, end, text: "", owner };
      });
      const first = operations[0];
      killRing = first ? sourceText.value.slice(first.start, first.end) : "";
      sourceEditor?.applyOperations(operations);
      updateEditorState();
      resetCaretBlink();
      return true;
    }
    case "y":
      event.preventDefault();
      if (killRing) replaceSelection(killRing);
      return true;
    case "d":
      event.preventDefault();
      sourceEditor?.deleteSelections(1);
      updateEditorState();
      resetCaretBlink();
      return true;
    case "h":
      event.preventDefault();
      sourceEditor?.deleteSelections(-1);
      updateEditorState();
      resetCaretBlink();
      return true;
    case "w": {
      event.preventDefault();
      const selectionStart = markPosition === null
        ? sourceEditor?.selections()[0]?.head ?? cursor
        : Math.min(markPosition, sourceText.selectionStart);
      const selectionEnd = markPosition === null
        ? cursor
        : Math.max(markPosition, sourceText.selectionEnd);
      if (selectionStart !== selectionEnd) {
        killRing = sourceText.value.slice(selectionStart, selectionEnd);
        sourceEditor?.replace("", selectionStart, selectionEnd);
      } else {
        const start = sourceEditor?.selections()[0]?.head ?? cursor;
        const end = start;
        const previous = sourceText.value.slice(0, start).match(/\S+\s*$/u)?.[0] || "";
        killRing = previous;
        sourceEditor?.replace("", start - previous.length, end);
      }
      markPosition = null;
      updateEditorState();
      resetCaretBlink();
      return true;
    }
    case " ":
    case "spacebar":
      event.preventDefault();
      markPosition = sourceText.selectionStart;
      announce(`Mark set at line ${lineAt(markPosition).line}.`);
      return true;
    case "g":
      event.preventDefault();
      markPosition = null;
      sourceEditor?.clear();
      closeDefinitionChoices();
      announce("Cancelled the current editor operation.");
      updateEditorState();
      return true;
    case "/": {
      event.preventDefault();
      const marker = fileSuffix(currentPath) === ".wisp" ? "|" : ";";
      const result = window.MonadEditorFeatures.toggleLineComments(
        sourceText.value,
        marker,
        sourceText.selectionStart,
        sourceText.selectionEnd,
      );
      sourceEditor?.replaceText(result.text, [{
        anchor: result.selectionStart,
        head: result.selectionEnd,
      }]);
      updateEditorState();
      resetCaretBlink();
      return true;
    }
    case "t": {
      event.preventDefault();
      const start = sourceEditor?.previousCharacterOffset(sourceText.value, cursor) ?? Math.max(0, cursor - 1);
      const end = sourceEditor?.nextCharacterOffset(sourceText.value, cursor) ?? Math.min(sourceText.value.length, cursor + 1);
      if (start < cursor && end > cursor) {
        const previous = sourceText.value.slice(start, cursor);
        const next = sourceText.value.slice(cursor, end);
        sourceEditor?.replace(`${next}${previous}`, start, end);
      }
      updateEditorState();
      return true;
    }
    default:
      return false;
  }
}

function handleEditorKeyDown(event) {
  if (event.isComposing || event.keyCode === 229) return;
  if (event.key === "F11") {
    event.preventDefault();
    void toggleFullscreen();
    return;
  }
  if (event.altKey && !event.ctrlKey && !event.metaKey && event.key === "ArrowLeft") {
    event.preventDefault();
    void navigateFileHistory(-1);
    return;
  }
  if (event.altKey && !event.ctrlKey && !event.metaKey && event.key === "ArrowRight") {
    event.preventDefault();
    void navigateFileHistory(1);
    return;
  }
  if (event.key === "Tab" && document.activeElement === sourceText && viewMode === "edit" && !sourceText.readOnly) {
    event.preventDefault();
    replaceSelection("  ");
    return;
  }
  if (handleEmacsBinding(event)) return;

  if (event.altKey && !event.ctrlKey && !event.metaKey) {
    const key = event.key;
    if (key === "d" || key === "Backspace") {
      event.preventDefault();
      sourceEditor?.deleteSelections(key === "Backspace" ? -1 : 1, "word");
      updateEditorState();
      resetCaretBlink();
      return;
    }
    if (key === "w") {
      event.preventDefault();
      const start = sourceText.selectionStart;
      const end = sourceText.selectionEnd;
      if (start !== end) killRing = sourceText.value.slice(Math.min(start, end), Math.max(start, end));
      return;
    }
    if (key === "v") {
      event.preventDefault();
      sourceText.scrollTop = Math.max(0, sourceText.scrollTop + (event.shiftKey ? -1 : 1) * sourceText.clientHeight * 0.85);
      return;
    }
    if (key === "<" || key === ">") {
      event.preventDefault();
      sourceEditor?.move(key === "<" ? -1 : 1, key === "<" ? "document-start" : "document-end", markPosition !== null);
      updateEditorState();
      resetCaretBlink();
      return;
    }
  }

  if (event.altKey && !event.ctrlKey && !event.metaKey && ["b", "f"].includes(event.key.toLowerCase())) {
    event.preventDefault();
    moveWord(event.key.toLowerCase() === "b" ? -1 : 1);
    return;
  }

  if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"].includes(event.key)) {
    window.requestAnimationFrame(() => {
      updateEditorState();
      resetCaretBlink();
    });
  }
}

function matchesFileFilter(path, filter) {
  return window.MonadFileGlobs.matches(path, filter);
}

function parentDirectory(path) {
  const normalized = String(path || "").replace(/^\/+|\/+$/g, "");
  const separator = normalized.lastIndexOf("/");
  return separator < 0 ? "" : normalized.slice(0, separator);
}

function buildDirectoryIndex(paths) {
  const directories = new Set([""]);
  for (const path of paths) {
    const segments = path.split("/");
    let current = "";
    for (const segment of segments.slice(0, -1)) {
      current = current ? `${current}/${segment}` : segment;
      directories.add(current);
    }
  }
  return directories;
}

function allCatalogPaths() {
  return new Set([...availableFiles, ...workingTreeChanges.keys()]);
}

function workingTreeTotals(path = "", includeDescendants = false) {
  const totals = { added: 0, removed: 0, changedFiles: 0, binaryFiles: 0, unknownFiles: 0 };
  for (const change of workingTreeChanges.values()) {
    const matches = !path
      || (includeDescendants
        ? change.path.startsWith(`${path}/`)
        : change.path === path);
    if (!matches) continue;
    totals.changedFiles += 1;
    if (change.binary) totals.binaryFiles += 1;
    else if (Number.isFinite(change.added) && Number.isFinite(change.removed)) {
      totals.added += change.added;
      totals.removed += change.removed;
    } else totals.unknownFiles += 1;
  }
  return totals;
}

function appendChangePair(parent, totals, includeZero = true) {
  const pair = document.createElement("span");
  pair.className = "change-pair";
  if (includeZero || totals.added) {
    const added = document.createElement("span");
    added.className = "change-added";
    added.textContent = `+${totals.added}`;
    pair.append(added);
  }
  if (includeZero || totals.removed) {
    const removed = document.createElement("span");
    removed.className = "change-removed";
    removed.textContent = `−${totals.removed}`;
    pair.append(removed);
  }
  if (totals.binaryFiles) {
    const binary = document.createElement("span");
    binary.className = "change-binary";
    binary.textContent = `${totals.binaryFiles} binary`;
    pair.append(binary);
  }
  if (totals.unknownFiles) {
    const unknown = document.createElement("span");
    unknown.className = "change-unknown";
    unknown.textContent = `${totals.unknownFiles} large`;
    pair.append(unknown);
  }
  parent.append(pair);
  return pair;
}

function appendWorkingTreeChanges(parent, totals, includeZero = false) {
  if (workingTreeError) {
    parent.textContent = "unavailable";
    parent.title = workingTreeError;
    return null;
  }
  return appendChangePair(parent, totals, includeZero);
}

function fileMetadataFor(path) {
  return availableFileMetadata.get(path) || {
    path,
    kind: workingTreeChanges.get(path)?.status === "deleted" ? "deleted" : "text",
    suffix: path.includes(".") ? `.${path.split(".").at(-1).toLowerCase()}` : "",
    size: null,
    modified: null,
  };
}

function describeFileMetadata(path) {
  const metadata = fileMetadataFor(path);
  const kind = metadata.kind || "text";
  const size = Number.isFinite(metadata.size) ? formatFileSize(metadata.size) : "size unavailable";
  const modified = Number.isFinite(metadata.modified)
    ? new Date(metadata.modified * 1000).toLocaleString()
    : "";
  return [kind, metadata.suffix || "no extension", size, modified].filter(Boolean).join(" · ");
}

function directoryContents(folder) {
  const prefix = folder ? `${folder}/` : "";
  const directories = new Set();
  const files = [];
  for (const path of allCatalogPaths()) {
    if (!path.startsWith(prefix)) continue;
    const remainder = path.slice(prefix.length);
    if (!remainder) continue;
    const separator = remainder.indexOf("/");
    if (separator < 0) files.push(path);
    else directories.add(prefix + remainder.slice(0, separator));
  }
  return {
    directories: [...directories].sort((left, right) => left.localeCompare(right)),
    files: files.sort((left, right) => left.localeCompare(right)),
  };
}

function directorySummary(folder) {
  const prefix = folder ? `${folder}/` : "";
  const paths = [...allCatalogPaths()].filter((path) => path.startsWith(prefix));
  const contents = directoryContents(folder);
  const bytes = paths.reduce((total, path) => total + (availableFileMetadata.get(path)?.size || 0), 0);
  return {
    files: paths.length,
    folders: contents.directories.length,
    bytes,
    changes: workingTreeTotals(folder, true),
  };
}

function renderFolderBreadcrumbs(folder) {
  folderBreadcrumbs.replaceChildren();
  const root = document.createElement("button");
  root.type = "button";
  root.className = "folder-breadcrumb";
  root.dataset.folder = "";
  root.textContent = "Repository root";
  folderBreadcrumbs.append(root);

  let path = "";
  for (const segment of folder.split("/").filter(Boolean)) {
    path = path ? `${path}/${segment}` : segment;
    const separator = document.createElement("span");
    separator.className = "folder-breadcrumb-separator";
    separator.setAttribute("aria-hidden", "true");
    separator.textContent = "/";
    const crumb = document.createElement("button");
    crumb.type = "button";
    crumb.className = "folder-breadcrumb";
    crumb.dataset.folder = path;
    crumb.textContent = segment;
    folderBreadcrumbs.append(separator, crumb);
  }
}

function createDirectoryButton(path) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "folder-file-link folder-directory-link";
  button.dataset.folder = path;
  const name = document.createElement("strong");
  name.textContent = `${path.split("/").at(-1)}/`;
  const summary = directorySummary(path);
  const detail = document.createElement("span");
  detail.className = "folder-entry-detail";
  detail.textContent = `${summary.files} files · ${summary.folders} folders · ${formatFileSize(summary.bytes)}`;
  const changes = document.createElement("span");
  changes.className = "folder-entry-changes";
  appendWorkingTreeChanges(changes, summary.changes);
  button.append(name, detail, changes);
  button.title = workingTreeError
    ? `${path}/ · ${detail.textContent} · working-tree changes unavailable`
    : `${path}/ · ${detail.textContent} · ${summary.changes.added} additions, ${summary.changes.removed} deletions`;
  return button;
}

function createFolderFileButton(path) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "folder-file-link folder-file-entry";
  button.dataset.path = path;
  const change = workingTreeChanges.get(path);
  const name = document.createElement("strong");
  name.textContent = path.split("/").at(-1);
  const detail = document.createElement("span");
  detail.className = "folder-entry-detail";
  detail.textContent = describeFileMetadata(path);
  const changes = document.createElement("span");
  changes.className = "folder-entry-changes";
  appendWorkingTreeChanges(changes, workingTreeTotals(path), true);
  if (change?.status === "deleted") {
    button.disabled = true;
    button.classList.add("is-deleted");
    detail.textContent = `deleted from working tree · ${detail.textContent}`;
  }
  button.append(name, detail, changes);
  button.title = `${path} · ${detail.textContent}`;
  return button;
}

function renderFolderListing(folder) {
  const contents = directoryContents(folder);
  const summary = directorySummary(folder);
  folderFileCount.textContent = String(summary.files);
  folderSubfolderCount.textContent = String(summary.folders);
  folderSize.textContent = formatFileSize(summary.bytes);
  folderChangeCount.replaceChildren();
  appendWorkingTreeChanges(folderChangeCount, summary.changes);
  folderTitle.textContent = folder || "Repository root";
  folderDescription.textContent = workingTreeError
    ? `${summary.files} files and ${summary.folders} direct folders · working-tree changes unavailable.`
    : `${summary.files} files and ${summary.folders} direct folders · ${summary.changes.changedFiles} changed paths against HEAD.`;
  folderUp.hidden = !folder;
  renderFolderBreadcrumbs(folder);
  folderItems.replaceChildren();
  const fragment = document.createDocumentFragment();
  for (const path of contents.directories) fragment.append(createDirectoryButton(path));
  for (const path of contents.files) fragment.append(createFolderFileButton(path));
  if (!contents.directories.length && !contents.files.length) {
    const empty = document.createElement("p");
    empty.className = "folder-empty";
    empty.textContent = "This directory has no indexed files or subdirectories.";
    fragment.append(empty);
  }
  folderItems.append(fragment);
}

function renderFileFilterSuggestions(filter, matchingFiles) {
  const query = filter.trim().replaceAll("\\", "/");
  const normalizedQuery = query.toLocaleLowerCase();
  const suggestions = [];
  const addSuggestion = (value, detail, kind) => {
    if (suggestions.some((item) => item.value === value)) return;
    suggestions.push({ value, detail, kind });
  };

  if (query.length >= 2 && !/[*?]/.test(query)) {
    for (const path of matchingFiles.slice(0, 5)) addSuggestion(path, "Project file", "path");
  } else if (/[*?]/.test(query)) {
    for (const path of matchingFiles.slice(0, 5)) addSuggestion(path, "Matching project file", "path");
  }

  for (const completion of FILE_GLOB_COMPLETIONS) {
    const matchesQuery = !normalizedQuery
      || completion.value.toLocaleLowerCase().includes(normalizedQuery)
      || completion.detail.toLocaleLowerCase().includes(normalizedQuery);
    if (matchesQuery && completion.value.toLocaleLowerCase() !== normalizedQuery) {
      addSuggestion(completion.value, completion.detail, "glob");
    }
  }

  fileFilterSuggestionItems = suggestions.slice(0, 8);
  if (activeFileFilterSuggestion >= fileFilterSuggestionItems.length) activeFileFilterSuggestion = -1;
  fileFilterSuggestions.replaceChildren();

  const fragment = document.createDocumentFragment();
  fileFilterSuggestionItems.forEach((suggestion, index) => {
    const option = document.createElement("button");
    option.type = "button";
    option.id = `file-filter-option-${index}`;
    option.className = "file-filter-suggestion";
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", String(index === activeFileFilterSuggestion));
    option.dataset.index = String(index);

    const value = document.createElement("code");
    value.textContent = suggestion.value;
    const detail = document.createElement("span");
    detail.textContent = suggestion.detail;
    option.append(value, detail);
    fragment.append(option);
  });
  fileFilterSuggestions.append(fragment);

  const shouldShow = document.activeElement === fileFilter && fileFilterSuggestionItems.length > 0;
  fileFilterSuggestions.hidden = !shouldShow;
  fileFilter.setAttribute("aria-expanded", String(shouldShow));
  if (shouldShow && activeFileFilterSuggestion >= 0) {
    fileFilter.setAttribute("aria-activedescendant", `file-filter-option-${activeFileFilterSuggestion}`);
  } else {
    fileFilter.removeAttribute("aria-activedescendant");
  }
}

function acceptFileFilterSuggestion(index) {
  const suggestion = fileFilterSuggestionItems[index];
  if (!suggestion) return;
  fileFilter.value = suggestion.value;
  activeFileFilterSuggestion = -1;
  renderFileList(fileFilter.value);
  fileFilter.focus();
  fileFilter.setSelectionRange(fileFilter.value.length, fileFilter.value.length);
}

function hideFileFilterSuggestions() {
  fileFilterSuggestions.hidden = true;
  fileFilter.setAttribute("aria-expanded", "false");
  fileFilter.removeAttribute("aria-activedescendant");
}

function renderFileList(filter = "") {
  const catalogPaths = [...allCatalogPaths()].sort((left, right) => left.localeCompare(right));
  visibleFileMatches = catalogPaths.filter((path) => matchesFileFilter(path, filter));
  const visibleFiles = visibleFileMatches;
  const displayedFiles = visibleFiles.slice(0, FILE_RENDER_LIMIT);
  fileList.replaceChildren();

  const fragment = document.createDocumentFragment();
  for (const path of displayedFiles) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "source-file-button";
    button.dataset.path = path;
    const name = document.createElement("span");
    name.className = "source-file-path";
    name.textContent = path;
    const detail = document.createElement("span");
    detail.className = "source-file-detail";
    detail.textContent = describeFileMetadata(path);
    const changes = document.createElement("span");
    changes.className = "source-file-changes";
    appendWorkingTreeChanges(changes, workingTreeTotals(path), true);
    if (workingTreeChanges.get(path)?.status === "deleted") {
      button.disabled = true;
      button.classList.add("is-deleted");
      detail.textContent = `deleted · ${detail.textContent}`;
    }
    button.append(name, detail, changes);
    button.title = `${path} · ${detail.textContent}`;
    fragment.append(button);
  }
  fileList.append(fragment);
  markCurrentFile(currentPath);
  fileCount.textContent = visibleFiles.length > FILE_RENDER_LIMIT
    ? `${FILE_RENDER_LIMIT} / ${visibleFiles.length}`
    : `${visibleFiles.length} / ${catalogPaths.length}`;

  if (visibleFiles.length > FILE_RENDER_LIMIT) {
    const note = document.createElement("p");
    note.className = "file-browser-note file-list-note";
    note.textContent = `Showing the first ${FILE_RENDER_LIMIT} matches. Refine the search to see more.`;
    fileList.append(note);
  } else if (!visibleFiles.length) {
    const empty = document.createElement("p");
    empty.className = "file-browser-note file-list-note";
    empty.textContent = "No matching project files.";
    fileList.append(empty);
  }
  renderFileFilterSuggestions(filter, visibleFiles);
}

async function loadSymbolIndex() {
  try {
    const response = await fetch("/__api/symbols", { cache: "no-store" });
    if (!response.ok) return;
    const payload = await response.json();
    const candidates = new Map();

    for (const symbol of payload.symbols || []) {
      if (!symbol || typeof symbol.name !== "string" || typeof symbol.path !== "string") continue;
      const line = Number.parseInt(symbol.line, 10);
      if (!Number.isFinite(line) || line < 1) continue;
      const query = new URLSearchParams({
        path: symbol.path,
        line: String(line),
        mode: "read",
      });
      const source = {
        name: symbol.name,
        path: symbol.path,
        line,
        kind: symbol.kind || "definition",
        signature: symbol.signature || "",
        href: `editor.html?${query.toString()}#source`,
      };
      const existing = candidates.get(symbol.name) || [];
      if (!existing.some((candidate) => candidate.path === source.path && candidate.line === source.line)) {
        existing.push(source);
        candidates.set(symbol.name, existing);
      }
    }

    symbolSources = candidates;
    updateDefinitionPicker();
    if (currentKind === "text" && isRichDocument(currentPath) && viewMode === "read") {
      renderDocument(sourceText.value, currentPath);
    }
    if (commandPalette.open) renderPalette();
  } catch {
    symbolSources = new Map();
  }
}

function definitionCandidates(name, contextPath = currentPath) {
  const normalized = name.trim();
  const base = normalized.split(".").at(-1);
  const isOperator = /^[!#$%&*+./:<=>?@\\^|~_-]+$/u.test(normalized);
  const names = isOperator && !normalized.startsWith("_")
    ? [normalized, `_${normalized}_`, `_${normalized}`, `${normalized}_`]
    : [normalized, base];
  const candidates = [...new Map(
    names.flatMap((candidateName) => symbolSources.get(candidateName) || [])
      .map((candidate) => [`${candidate.path}:${candidate.line}`, candidate]),
  ).values()];
  if (!contextPath || !candidates.length) return candidates;
  const local = candidates.filter((candidate) => candidate.path === contextPath);
  if (local.length) return local;
  const folder = contextPath.slice(0, contextPath.lastIndexOf("/"));
  const nearby = candidates.filter((candidate) => candidate.path.slice(0, candidate.path.lastIndexOf("/")) === folder);
  return nearby.length ? nearby : candidates;
}

function resolveSymbolSource(name, contextPath) {
  const candidates = definitionCandidates(name, contextPath);
  return candidates.length === 1 ? candidates[0] : null;
}

function closeDefinitionChoices(restoreFocus = false) {
  if (!definitionLinks) return;
  definitionLinks.hidden = true;
  delete definitionLinks.dataset.token;
  sourceTextWrap?.style.setProperty("--definition-widget-height", "0px");
  definitionToggle?.setAttribute("aria-expanded", "false");
  if (restoreFocus) definitionToggle?.focus({ preventScroll: true });
}

function renderDefinitionChoices(token, candidates, { focus = false } = {}) {
  if (!definitionLinks || !candidates.length || !window.MonadDefinitionChoices) return;
  const label = `${candidates.length} definitions for ${token}`;
  const panel = window.MonadDefinitionChoices.create({
    label,
    candidates,
    onSelect: (candidate) => navigateToDefinition(candidate),
    onClose: () => closeDefinitionChoices(true),
  });
  definitionLinks.replaceChildren(panel);
  definitionLinks.dataset.token = token;
  definitionLinks.hidden = false;
  definitionToggle?.setAttribute("aria-expanded", "true");
  if (focus) panel.querySelector(".definition-choice-row")?.focus({ preventScroll: true });
  requestAnimationFrame(() => {
    if (definitionLinks.hidden) return;
    const height = Math.ceil(definitionLinks.getBoundingClientRect().height);
    sourceTextWrap?.style.setProperty("--definition-widget-height", `${height}px`);
  });
}

async function navigateToDefinition(candidate, closeInlinePanel = null) {
  if (!candidate) return;
  const previousUrl = window.location.href;
  const previousState = history.state && typeof history.state === "object" ? history.state : {};
  const previousPosition = captureSourcePosition();
  postToParent("monad-docs-source-position", { position: previousPosition });
  closeInlinePanel?.remove();
  closeDefinitionChoices();
  let opened = false;
  if (candidate.path === currentPath) {
    scrollToLine(candidate.line);
    updateUrl(currentPath, candidate.line, viewMode);
    flashDefinitionLine(candidate.line);
    postToParent("monad-docs-file-opened", {
      path: currentPath,
      line: candidate.line,
      fragment: window.location.hash,
      mode: viewMode,
      position: captureSourcePosition(),
      definitionNavigation: true,
    });
    opened = true;
  } else {
    opened = await loadFile(candidate.path, candidate.line, false, viewMode, "", true, null, true);
    if (opened) flashDefinitionLine(candidate.line);
  }
  if (opened && window.parent === window) {
    commitStandaloneDefinitionHistory(previousUrl, previousState, previousPosition);
  }
}

function sourceTokenAtCaret() {
  const start = sourceText.selectionStart;
  const end = sourceText.selectionEnd;
  if (start !== end) return sourceText.value.slice(start, end).trim();

  const value = sourceText.value;
  let left = start;
  let right = start;
  const isSymbolCharacter = (character) => /[\p{L}\p{N}_$?!'’+*/<=>&|%^~.-]/u.test(character);
  while (left > 0 && isSymbolCharacter(value[left - 1])) {
    if (value[left - 1] === "-" && value[left] === ">") break;
    left -= 1;
  }
  while (right < value.length && isSymbolCharacter(value[right])) {
    if (value[right] === "-" && value[right + 1] === ">") break;
    right += 1;
  }
  return value.slice(left, right).trim();
}

function updateDefinitionPicker() {
  if (!definitionPicker || !definitionToggle || !definitionLinks) return;
  if (viewMode !== "read") {
    if (!definitionPicker.hidden || !definitionLinks.hidden || definitionPickerKey !== null) {
      definitionPickerKey = null;
      definitionPicker.hidden = true;
      closeDefinitionChoices();
    }
    return;
  }

  const token = sourceTokenAtCaret();
  const candidates = token ? definitionCandidates(token) : [];
  const shouldShow = Boolean(
    currentPath
      && currentKind === "text"
      && !isReadPreviewDocument(currentPath)
      && candidates.length,
  );
  const key = `${currentPath}\u0000${currentKind}\u0000${token}\u0000${shouldShow
    ? candidates.map((candidate) => `${candidate.path}:${candidate.line}`).join("|")
    : ""}`;
  if (key === definitionPickerKey) return;
  definitionPickerKey = key;
  definitionPicker.hidden = !shouldShow;
  if (definitionPicker.hidden) {
    closeDefinitionChoices();
    return;
  }

  const wasOpen = !definitionLinks.hidden;
  definitionToggle.textContent = candidates.length === 1
    ? `Go to definition · ${token}`
    : `Definitions · ${token} (${candidates.length})`;
  if (wasOpen) renderDefinitionChoices(token, candidates);
  if (candidates.length === 1) {
    definitionToggle.dataset.path = candidates[0].path;
    definitionToggle.dataset.line = String(candidates[0].line);
  } else {
    delete definitionToggle.dataset.path;
    delete definitionToggle.dataset.line;
  }
}

function resetHoverLineCache() {
  if (hoverFrame) window.cancelAnimationFrame(hoverFrame);
  window.clearTimeout(hoverHideTimer);
  hoverFrame = 0;
  hoverHideTimer = 0;
  pendingHoverPoint = null;
  hoverLineNumber = 1;
  hoverLineStart = 0;
  activeHoverDefinition = null;
  markHoverLexeme(null);
  sourceTextWrap?.classList.remove("is-definition-target");
  if (sourceDefinitionHover) sourceDefinitionHover.hidden = true;
}

function startOffsetForLine(targetLine, text) {
  const line = Math.max(1, targetLine);
  while (hoverLineNumber < line) {
    const newline = text.indexOf("\n", hoverLineStart);
    if (newline < 0) {
      hoverLineStart = text.length;
      hoverLineNumber = line;
      break;
    }
    hoverLineStart = newline + 1;
    hoverLineNumber += 1;
  }
  while (hoverLineNumber > line) {
    const newline = text.lastIndexOf("\n", hoverLineStart - 2);
    hoverLineStart = newline < 0 ? 0 : newline + 1;
    hoverLineNumber -= 1;
  }
  return hoverLineStart;
}

function sourceOffsetAtPoint(point) {
  const rect = sourceText.getBoundingClientRect();
  const style = window.getComputedStyle(sourceText);
  const lineHeight = Number.parseFloat(style.lineHeight) || 21;
  const paddingTop = Number.parseFloat(style.paddingTop) || 0;
  const localY = point.y - rect.top - sourceText.clientTop + sourceText.scrollTop - paddingTop;
  const lineNumber = Math.max(1, Math.floor(Math.max(0, localY) / lineHeight) + 1);
  const value = sourceText.value;
  const lineStart = startOffsetForLine(lineNumber, value);
  const newline = value.indexOf("\n", lineStart);
  const lineEnd = newline < 0 ? value.length : newline;
  const lineText = value.slice(lineStart, lineEnd);
  const localX = point.x - rect.left - sourceText.clientLeft
    - (Number.parseFloat(style.paddingLeft) || 0)
    + sourceText.scrollLeft;

  editorContext.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  let low = 0;
  let high = lineText.length;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (editorContext.measureText(lineText.slice(0, middle)).width < localX) low = middle;
    else high = middle - 1;
  }
  const next = Math.min(lineText.length, low + 1);
  if (
    next > low
    && Math.abs(editorContext.measureText(lineText.slice(0, next)).width - localX)
      < Math.abs(editorContext.measureText(lineText.slice(0, low)).width - localX)
  ) low = next;
  return Math.min(lineEnd, lineStart + low);
}

function sourceTokenAtPosition(position) {
  const value = sourceText.value;
  if (!value.length) return null;
  let index = Math.max(0, Math.min(value.length - 1, position));
  const isIdentifier = (character) => /[\p{L}\p{N}_'?!.-]/u.test(character);
  const isOperator = (character) => /[!#$%&*+./:<=>?@\\^|~_-]/u.test(character)
    || "→⟶⇒∷∀λ".includes(character);
  if (!isIdentifier(value[index]) && !isOperator(value[index])) return null;

  const operatorGlyph = /[!#$%&*+/<=>?@\\^|~]/u;
  const symbolicOperator = operatorGlyph.test(value[index])
    || ((value[index] === "_" || value[index] === "-")
      && (operatorGlyph.test(value[index + 1] || "") || operatorGlyph.test(value[index - 1] || "")));
  const matcher = symbolicOperator || !isIdentifier(value[index]) ? isOperator : isIdentifier;
  let start = index;
  let end = index + 1;
  while (start > 0 && matcher(value[start - 1])) start -= 1;
  while (end < value.length && matcher(value[end])) end += 1;
  const token = value.slice(start, end).trim();
  return token ? { token, start, end } : null;
}

function scheduleHoverHide() {
  if (viewMode !== "read") return;
  window.clearTimeout(hoverHideTimer);
  hoverHideTimer = window.setTimeout(() => {
    activeHoverDefinition = null;
    markHoverLexeme(null);
    sourceTextWrap?.classList.remove("is-definition-target");
    if (sourceDefinitionHover) sourceDefinitionHover.hidden = true;
  }, 180);
}

function updateHoverDefinition(point) {
  if (!sourceDefinitionHover) return;
  if (
    viewMode !== "read"
    || sourceText.disabled
    || !currentPath
    || currentKind !== "text"
    || !symbolSources.size
  ) {
    activeHoverDefinition = null;
    markHoverLexeme(null);
    sourceTextWrap.classList.remove("is-definition-target");
    sourceDefinitionHover.hidden = true;
    return;
  }
  const tokenRange = sourceTokenAtPosition(sourceOffsetAtPoint(point));
  const candidates = tokenRange ? definitionCandidates(tokenRange.token) : [];
  if (!tokenRange || !candidates.length) {
    activeHoverDefinition = null;
    markHoverLexeme(null);
    sourceTextWrap.classList.remove("is-definition-target");
    sourceDefinitionHover.hidden = true;
    return;
  }

  const previousRange = activeHoverDefinition;
  activeHoverDefinition = { ...tokenRange, candidates };
  sourceTextWrap.classList.add("is-definition-target");
  if (
    !previousRange
    || previousRange.start !== tokenRange.start
    || previousRange.end !== tokenRange.end
  ) markHoverLexeme(tokenRange);
  sourceDefinitionHover.textContent = candidates.length === 1
    ? `↗ ${tokenRange.token} · ${candidates[0].signature || candidates[0].path}`
    : `${candidates.length} definitions · ${tokenRange.token} · click to choose`;
  sourceDefinitionHover.title = candidates.length === 1
    ? `${candidates[0].name} · ${candidates[0].path}:${candidates[0].line}`
    : `Choose a source definition for ${tokenRange.token}`;
  const bounds = sourceTextWrap.getBoundingClientRect();
  sourceDefinitionHover.style.left = `${Math.max(6, Math.min(bounds.width - 12, point.x - bounds.left + 10))}px`;
  sourceDefinitionHover.style.top = `${Math.max(5, Math.min(bounds.height - 32, point.y - bounds.top - 30))}px`;
  sourceDefinitionHover.hidden = false;
}

function scheduleHoverDefinition(event) {
  if (viewMode !== "read" || event.pointerType === "touch") return;
  pendingHoverPoint = { x: event.clientX, y: event.clientY };
  if (hoverFrame) return;
  hoverFrame = window.requestAnimationFrame(() => {
    hoverFrame = 0;
    if (pendingHoverPoint) updateHoverDefinition(pendingHoverPoint);
  });
}

function openHoverDefinition() {
  if (viewMode !== "read" || !activeHoverDefinition) return;
  const { token, start, end, candidates } = activeHoverDefinition;
  if (candidates.length === 1) {
    sourceDefinitionHover.hidden = true;
    navigateToDefinition(candidates[0]);
    return;
  }
  showDefinitionChoices(token, start, end, candidates);
}

function showDefinitionChoices(token, start, end, candidates) {
  if (!candidates.length) return;
  sourceText.focus();
  sourceText.setSelectionRange(start, end);
  updateEditorState();
  renderDefinitionChoices(token, candidates, { focus: true });
  announce(`${candidates.length} definitions for ${token}; choose a source location.`);
}

function openDefinitionAtPosition(position) {
  if (viewMode !== "read") return false;
  const tokenRange = sourceTokenAtPosition(position);
  if (!tokenRange) return false;
  const candidates = definitionCandidates(tokenRange.token);
  if (!candidates.length) return false;
  if (candidates.length === 1) {
    navigateToDefinition(candidates[0]);
  } else {
    showDefinitionChoices(tokenRange.token, tokenRange.start, tokenRange.end, candidates);
  }
  return true;
}

async function loadCatalog() {
  try {
    const response = await fetch("/__api/files", { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Catalog request failed (${response.status}).`);

    availableFiles = Array.isArray(payload.files) ? payload.files : [];
    availableFileMetadata = new Map(
      (Array.isArray(payload.entries) ? payload.entries : [])
        .filter((entry) => entry && typeof entry.path === "string")
        .map((entry) => [entry.path, entry]),
    );
    availableDirectories = buildDirectoryIndex(availableFiles);
    renderFileList();
    await loadWorkingTreeChanges();
    announce(`${availableFiles.length} project files indexed.`);
    void loadSymbolIndex();

    const params = new URLSearchParams(window.location.search);
    const initialPath = params.get("path");
    const initialFolder = params.get("folder");
    if (params.has("folder") && !initialPath) {
      showFolder(initialFolder || "", true);
    } else if (initialPath) {
      const mode = params.get("mode") || "";
      const line = params.get("line") || "1";
      const initialFragment = window.location.hash;
      await loadFile(initialPath, line, true, mode, initialFragment);
    } else {
      showFolder("", true);
    }
    postToParent("monad-docs-editor-ready", {
      path: currentPath,
      folder: currentPath ? undefined : currentFolder,
    });
  } catch (error) {
    announce(error.message);
    postToParent("monad-docs-editor-ready", { path: currentPath, error: error.message });
  }
}

function openDialog(dialog) {
  if (!dialog) return;
  if (typeof dialog.showModal === "function") {
    if (!dialog.open) dialog.showModal();
  } else {
    dialog.setAttribute("open", "");
  }
}

function closeDialog(dialog) {
  if (!dialog) return;
  if (typeof dialog.close === "function" && dialog.open) dialog.close();
  else dialog.removeAttribute("open");
}

function isTypingTarget(target) {
  return Boolean(
    target?.isContentEditable
    || target?.closest?.("[contenteditable='true']")
    || target?.matches?.("input, textarea, select, [role='textbox']"),
  );
}

function commandDefinitions() {
  return [
    { id: "theme", label: "/theme — Choose a theme", detail: "Switch the guide and editor palette", keywords: "appearance color theme", run: () => openPalette("/theme") },
    { id: "pages", label: "/page — Open a full-screen page", detail: "Choose a top-level project interface", keywords: "navigate destination full screen", run: () => openPalette("/page") },
    { id: "file", label: "Find a project file", detail: "Search READMEs, docs, code, and assets", keywords: "file open find t", run: () => openPalette("") },
    { id: "recent-files", label: "/recent — Reopen a recent file", detail: "Return to one of your last eight files", keywords: "recent last opened history", run: () => openPalette("/recent") },
    { id: "definition", label: "Find a source definition", detail: "Search Core names and exact declaration locations", keywords: "symbol definition source function type", run: () => openPalette("") },
    { id: "type-search", label: "Search Core by type", detail: "Find annotated functions by signature", keywords: "type signature core hoogle", run: () => {
      if (window.parent !== window) postToParent("monad-docs-open-palette", { query: "/type" });
      else window.location.assign("/documentation/core.html#core-search");
    } },
    { id: "mode", label: viewMode === "read" ? "Edit the current file" : "Switch to reading view", detail: "Toggle the focused reader and source editor", keywords: "read edit preview source", run: () => setMode(viewMode === "read" ? "edit" : "read", viewMode === "read") },
    { id: "save", label: "Save current file", detail: "Write UTF-8 text with stale-edit protection", keywords: "save write", run: saveFile },
    { id: "format-source", label: "Format Monad source", detail: "Run the compiler formatter on the current buffer without saving", keywords: "format code style", run: formatSource },
    { id: "copy-image", label: "Copy source as an image", detail: "Copy a bounded PNG snapshot of the current editor buffer", keywords: "copy code image png export", run: copySourceImage },
    { id: "fullscreen", label: "Toggle editor full screen", detail: "Expand the Source Desk to the full display", keywords: "fullscreen expand screen", run: toggleFullscreen },
    { id: "glyphs", label: "Search glyphs and Unicode", detail: "Find math glyphs, keybindings, Unicode values, and Core declarations", keywords: "glyph unicode math keymap symbol", run: () => window.MonadUnicode?.open(sourceText, sourceText) },
    { id: "directory", label: "Open this file's directory", detail: "Browse sibling files and parent directories", keywords: "folder directory parent siblings", run: () => showFolder(parentDirectory(currentPath)) },
    { id: "trace", label: "/trace — Inspect this page's performance", detail: "Local render, layout, input, tasks, and resources", keywords: "performance web vitals trace measure", run: () => window.MonadPerformanceTrace?.open() },
    { id: "wikipedia", label: "M-x wikipedia · Look up a word", detail: "Search the self-hosted offline encyclopedia for the current selection", keywords: "wiki wikipedia word knowledge encyclopedia reference", run: () => window.MonadWiki?.open() },
    { id: "shortcuts", label: "Keyboard shortcuts", detail: "View navigation and editor bindings", keywords: "keys help shortcuts", run: () => openShortcuts() },
    { id: "copy-link", label: "Copy link to current file", detail: "Copy a local path and line link", keywords: "url permalink copy", run: copyCurrentFileLink },
    { id: "guide", label: "Return to the Monad guide", detail: "Go back to the documentation landing page", keywords: "home guide docs", run: () => {
      if (window.parent !== window) postToParent("monad-docs-close-pane");
      else window.location.assign("./");
    } },
  ];
}

function paletteActionItems(query) {
  const normalized = query.toLocaleLowerCase();
  const themesMode = normalized === "/theme" || normalized.startsWith("/theme ");
  if (themesMode) {
    const filter = normalized.slice("/theme".length).trim();
    return window.MonadThemes.themes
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
      .map((path) => ({ type: "file", path, label: path, detail: "Recently opened" }));
  }
  const fileSearch = window.MonadPaletteUI?.commandQuery(query, "file");
  if (fileSearch?.matched) {
    const filter = fileSearch.query.toLocaleLowerCase();
    return availableFiles
      .filter((path) => !filter
        || (window.MonadFileGlobs?.matches(path, fileSearch.query) ?? path.toLocaleLowerCase().includes(filter)))
      .slice(0, PALETTE_FILE_LIMIT)
      .map((path) => ({ type: "file", path, label: path, detail: "Open project file" }));
  }
  if (window.MonadPaletteUI?.isDestinationQuery(query)) {
    return window.MonadPaletteUI.destinationItems(query);
  }

  const actions = commandDefinitions()
    .filter((action) => `${action.label} ${action.detail} ${action.keywords}`.toLocaleLowerCase().includes(normalized))
    .map((action) => ({ type: "action", ...action }));
  const destinations = window.MonadPaletteUI?.destinationItems(query) || [];
  const files = availableFiles
    .filter((path) => path.toLocaleLowerCase().includes(normalized))
    .slice(0, PALETTE_FILE_LIMIT)
    .map((path) => ({ type: "file", path, label: path, detail: "Open project file" }));
  const definitions = normalized ? [...symbolSources.values()]
    .flat()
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
    .map((symbol) => ({
      type: "symbol",
      path: symbol.path,
      line: symbol.line,
      label: symbol.name,
      detail: `${symbol.path}:${symbol.line}${symbol.signature ? ` · ${symbol.signature}` : ""}`,
    })) : [];
  return [...actions, ...destinations, ...files, ...definitions];
}

function renderPalette() {
  const query = paletteInput.value.slice(0, MAX_PALETTE_QUERY_LENGTH).trim();
  const fileSearch = window.MonadPaletteUI?.commandQuery(query, "file");
  paletteItems = paletteActionItems(query);
  activePaletteIndex = Math.min(activePaletteIndex, Math.max(0, paletteItems.length - 1));
  paletteResults.replaceChildren();

  if (fileSearch?.matched) {
    paletteHint.textContent = fileSearch.query.includes("*") || fileSearch.query.includes("?")
      ? "Source Desk only · path glob results · ↑ ↓ select · Enter open"
      : "Source Desk only · matching project paths · ↑ ↓ select · Enter open";
  } else if (query.toLocaleLowerCase().startsWith("/theme")) {
    paletteHint.textContent = "Choose the palette that feels right. Your choice is saved on this device.";
  } else if (query.toLocaleLowerCase().startsWith("/recent")) {
    paletteHint.textContent = "Recent files are stored only in this browser.";
  } else {
    paletteHint.textContent = "↑ ↓ move · Enter open · Esc close · /page full-screen pages · /theme palettes · /recent files";
  }

  if (!paletteItems.length) {
    const empty = document.createElement("p");
    empty.className = "palette-empty";
    empty.textContent = fileSearch?.matched
      ? "No matching project paths."
      : query.toLocaleLowerCase().startsWith("/recent")
      ? "No recently opened files yet."
      : "No matching files or commands.";
    paletteResults.append(empty);
    return;
  }

  const fragment = document.createDocumentFragment();
  paletteItems.forEach((item, index) => {
    const button = window.MonadPaletteUI?.createResult(item, index, {
      results: paletteResults,
      selected: index === activePaletteIndex,
      onSelect: () => runPaletteItem(item),
    });
    if (button) fragment.append(button);
  });
  paletteResults.append(fragment);
  window.MonadPaletteUI?.syncActiveResult(paletteInput, paletteResults, activePaletteIndex);
}

function openPalette(query = "") {
  paletteOpener = document.activeElement;
  paletteInput.value = query;
  activePaletteIndex = 0;
  openDialog(commandPalette);
  renderPalette();
  paletteInput.focus();
  paletteInput.select();
}

function openShortcuts() {
  closeDialog(commandPalette);
  openDialog(shortcutDialog);
  document.querySelector("#close-shortcuts")?.focus();
}

function runPaletteItem(item) {
  if (item.type === "theme") {
    applyTheme(item.id);
    announce(`Theme set to ${item.label}.`);
    closeDialog(commandPalette);
  } else if (item.type === "file") {
    closeDialog(commandPalette);
    loadFile(item.path);
  } else if (item.type === "symbol") {
    closeDialog(commandPalette);
    navigateToDefinition(item);
  } else if (item.type === "destination") {
    // Leaving this browser tab remains destructive to unsaved source drafts.
    snapshotSourceBuffer();
    if (sourceBuffers.modified().length && !window.confirm(`Leave Source Desk with ${sourceBuffers.modified().length} unsaved buffer(s)? Export or save drafts first.`)) return;
    closeDialog(commandPalette);
    window.MonadPaletteUI?.navigateToDestination(item);
  } else if (item.type === "action") {
    closeDialog(commandPalette);
    item.run();
  }
}

async function copyCurrentFileLink() {
  if (!currentPath) {
    announce("Open a file before copying its link.");
    return;
  }
  const params = new URLSearchParams({ path: currentPath, line: String(lineAt(sourceText.selectionStart).line), mode: viewMode });
  const link = new URL(`editor.html?${params.toString()}#${isReadPreviewDocument(currentPath) && viewMode === "read" ? "workspace" : "source"}`, window.location.href);
  try {
    await navigator.clipboard.writeText(link.href);
    announce("Copied a link to the current file.");
  } catch {
    announce("Clipboard access is unavailable in this browser context.");
  }
}

function openProjectPath() {
  const path = filePathInput.value.trim().replace(/^\/+|\/+$/g, "");
  if (!path || (availableDirectories.has(path) && !availableFiles.includes(path))) {
    showFolder(path);
    return;
  }
  void loadFile(path);
}

function rememberFileHistory(path) {
  if (!path || fileHistory[fileHistoryIndex] === path) return;
  fileHistory = fileHistory.slice(0, fileHistoryIndex + 1);
  fileHistory.push(path);
  if (fileHistory.length > 40) fileHistory.shift();
  fileHistoryIndex = fileHistory.length - 1;
}

async function navigateFileHistory(direction) {
  const nextIndex = fileHistoryIndex + direction;
  if (nextIndex < 0 || nextIndex >= fileHistory.length) return;
  const previousIndex = fileHistoryIndex;
  const opened = await loadFile(fileHistory[nextIndex], 1, false, "", "", false);
  fileHistoryIndex = opened ? nextIndex : previousIndex;
}

async function toggleFullscreen() {
  try {
    const frame = window.parent !== window ? window.frameElement : null;
    const parentFullscreen = frame && window.parent.document.fullscreenElement === frame;
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else if (parentFullscreen) {
      await window.parent.document.exitFullscreen();
    } else if (frame?.requestFullscreen) {
      await frame.requestFullscreen();
    } else if (document.documentElement.requestFullscreen) {
      await document.documentElement.requestFullscreen();
    } else {
      announce("Full screen is unavailable in this browser.");
      return;
    }
    updateFullscreenLabel();
  } catch (error) {
    announce(`Could not enter full screen: ${error.message}`);
  }
}

function updateFullscreenLabel() {
  let active = Boolean(document.fullscreenElement);
  try {
    active ||= Boolean(
      window.parent !== window
      && window.parent.document.fullscreenElement === window.frameElement,
    );
  } catch {}
  fullscreenToggle.textContent = active ? "Exit full screen" : "Full screen";
}

function setEditorFont(font) {
  const useMapleFont = font !== "system";
  document.documentElement.style.setProperty(
    "--editor-font-family",
    useMapleFont
      ? '"Maple Mono NF", var(--mono)'
      : '"SFMono-Regular", Consolas, "Liberation Mono", monospace',
  );
  editorFont.value = useMapleFont ? "maple" : "system";
  sourceEditor?.draw();
  updateCaretPosition();
  try {
    localStorage.setItem("monad-editor-font", editorFont.value);
  } catch {}
}

async function formatSource() {
  if (!currentPath || !canEdit || fileSuffix(currentPath) !== ".mon") {
    announce("Open an editable .mon source file before formatting.");
    return;
  }
  formatSourceButton.disabled = true;
  formatSourceButton.textContent = "Formatting…";
  try {
    const response = await fetch("/__api/format", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: currentPath, content: sourceText.value }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Formatter failed (${response.status}).`);
    if (payload.changed) {
      sourceEditor?.replaceText(payload.content);
      updateEditorState();
      resetHoverLineCache();
      scheduleSourceSyntax();
      scheduleBufferDiff();
      announce(`Formatted ${currentPath}; the result remains unsaved.`);
    } else {
      announce(`${currentPath} is already formatted.`);
    }
  } catch (error) {
    announce(error.message);
  } finally {
    formatSourceButton.textContent = "Format";
    formatSourceButton.disabled = false;
  }
}

async function copySourceImage() {
  if (!currentPath || currentKind !== "text" || !sourceText.value) {
    announce("Open a non-empty text file before copying an image.");
    return;
  }
  if (!navigator.clipboard?.write || typeof ClipboardItem !== "function") {
    announce("PNG clipboard access is unavailable in this browser.");
    return;
  }
  const style = window.getComputedStyle(sourceText);
  editorContext.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  const lines = sourceText.value.split("\n");
  let textWidth = 0;
  const expandedLines = lines.map((line) => line.replaceAll("\t", "  "));
  for (const line of expandedLines) textWidth = Math.max(textWidth, editorContext.measureText(line).width);
  const padding = 28;
  const lineHeight = Number.parseFloat(style.lineHeight) || 24;
  const width = Math.ceil(textWidth + padding * 2);
  const height = Math.ceil(lines.length * lineHeight + padding * 2);
  if (width > 10000 || height > 10000 || width * height > 18_000_000) {
    announce("This buffer is too large for a safe clipboard image.");
    return;
  }

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) {
    announce("This browser cannot render a source image.");
    return;
  }
  context.fillStyle = window.getComputedStyle(document.body).getPropertyValue("--paper-raised").trim() || "#faf8f2";
  context.fillRect(0, 0, width, height);
  context.font = editorContext.font;
  context.fillStyle = window.getComputedStyle(sourceHighlight).color;
  context.textBaseline = "top";
  expandedLines.forEach((line, index) => context.fillText(line, padding, padding + index * lineHeight));

  try {
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("PNG encoding failed.");
    await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
    announce(`Copied ${currentPath} as a PNG image.`);
  } catch (error) {
    announce(`Could not copy the source image: ${error.message}`);
  }
}

function showInlineDefinitionChoices(anchor, token, candidates, { focus = true } = {}) {
  if (!anchor || !candidates.length || !window.MonadDefinitionChoices) return null;
  for (const openChoice of readerContent.querySelectorAll(".definition-choice-panel[data-inline-choice]")) {
    openChoice.remove();
  }
  const anchors = [...readerContent.querySelectorAll(".reader-symbol-search")];
  const anchorIndex = anchors.indexOf(anchor);
  const block = anchor.closest("p, li, td, th") || anchor;
  let panel;
  panel = window.MonadDefinitionChoices.create({
    label: `${candidates.length} definitions for ${token}`,
    candidates,
    onSelect: (candidate) => { void navigateToDefinition(candidate, panel); },
    onClose: () => panel.remove(),
  });
  panel.dataset.inlineChoice = token;
  panel.dataset.anchorIndex = String(anchorIndex);
  block.after(panel);
  if (focus) panel.querySelector(".definition-choice-row")?.focus({ preventScroll: true });
  return panel;
}

function restoreInlineDefinitionChoices(position) {
  const index = Number.parseInt(position.inlineChoiceAnchorIndex, 10);
  const anchor = readerContent.querySelectorAll(".reader-symbol-search")[index];
  const token = position.inlineChoiceToken;
  if (!anchor || anchor.dataset.symbol !== token) return;
  showInlineDefinitionChoices(anchor, token, definitionCandidates(token, currentPath), { focus: false });
}

function handleReaderClick(event) {
  const copyButton = event.target.closest(".copy-code-button");
  if (copyButton) {
    const blocks = JSON.parse(readerContent.dataset.codeBlocks || "[]");
    const code = blocks[Number.parseInt(copyButton.dataset.codeIndex, 10)];
    if (typeof code === "string") {
      if (!navigator.clipboard?.writeText) {
        announce("Clipboard access is unavailable in this browser context.");
      } else {
        navigator.clipboard.writeText(code).then(() => announce("Copied code block."))
          .catch(() => announce("Clipboard access is unavailable in this browser context."));
      }
    }
    return;
  }

  const symbolSearch = event.target.closest(".reader-symbol-search");
  if (symbolSearch) {
    event.preventDefault();
    const query = symbolSearch.dataset.symbol || "";
    const candidates = definitionCandidates(query, currentPath);
    if (candidates.length === 1) {
      navigateToDefinition(candidates[0]);
    } else if (candidates.length > 1 && window.MonadDefinitionChoices) {
      showInlineDefinitionChoices(symbolSearch, query, candidates);
    } else if (window.parent !== window) {
      postToParent("monad-docs-open-palette", { query });
    } else {
      openPalette(query);
    }
    return;
  }

  const link = event.target.closest("a.reader-file-link");
  if (!link) return;
  if (link.classList.contains("reader-symbol-link")) {
    const candidate = resolveSymbolSource(link.dataset.symbol || "", currentPath);
    if (candidate) {
      event.preventDefault();
      void navigateToDefinition(candidate);
      return;
    }
  }
  let url;
  try {
    url = new URL(link.href, window.location.href);
  } catch {
    return;
  }
  if (url.origin !== window.location.origin || !url.pathname.endsWith("/documentation/editor.html")) return;
  event.preventDefault();
  const folder = url.searchParams.get("folder");
  const path = url.searchParams.get("path");
  if (url.searchParams.has("folder")) {
    showFolder(folder || "");
    return;
  }
  if (path) loadFile(path, url.searchParams.get("line") || "1", false, url.searchParams.get("mode") || "", url.hash);
}

function handleParentMessage(event) {
  if (event.origin !== window.location.origin) return;
  const message = event.data;
  if (!message || typeof message !== "object") return;
  const fromParent = event.source === window.parent;
  const fromPagePreview = event.source === htmlPagePreviewFrame.contentWindow;
  if (!fromParent && !fromPagePreview) return;
  if (
    fromPagePreview
    && ![
      "monad-docs-open-file",
      "monad-docs-open-folder",
      "monad-docs-open-manual",
      "monad-docs-open-workspace",
      "monad-docs-open-palette",
      "monad-docs-open-shortcuts",
      "monad-docs-close-pane",
    ].includes(message.type)
  ) return;
  if (message.type === "monad-docs-open-file" && typeof message.path === "string") {
    loadFile(
      message.path,
      message.line || 1,
      false,
      message.mode || "",
      message.fragment || "",
      !message.position,
      message.position || null,
    );
  } else if (message.type === "monad-docs-open-folder" && typeof message.folder === "string") {
    showFolder(message.folder);
  } else if (message.type === "monad-docs-open-manual" && typeof message.manual === "string") {
    if (isDirty() && !window.confirm("Discard unsaved changes and open Documentation?")) return;
    const params = new URLSearchParams({ manual: message.manual });
    if (message.search) params.set("source", message.search);
    postToParent("monad-docs-manual-opened", {
      manual: message.manual,
      search: message.search || "",
      path: `Documentation · ${message.manual}`,
      fragment: message.fragment || "",
    });
    window.location.assign(`reader.html?${params.toString()}${message.fragment || ""}`);
  } else if (message.type === "monad-docs-open-workspace") {
    if (isDirty() && !window.confirm("Discard unsaved changes and open the source browser?")) return;
    postToParent("monad-docs-workspace-opened");
    window.location.assign("editor.html");
  } else if (message.type === "monad-docs-open-palette") {
    postToParent("monad-docs-open-palette", {
      query: typeof message.query === "string" ? message.query : "",
    });
  } else if (message.type === "monad-docs-open-shortcuts") {
    postToParent("monad-docs-open-shortcuts");
  } else if (message.type === "monad-docs-close-pane") {
    postToParent("monad-docs-close-pane");
  } else if (message.type === "monad-docs-theme" && typeof message.theme === "string") {
    applyTheme(message.theme, false);
  }
}

function handleGlobalShortcuts(event) {
  if (event.isComposing || event.keyCode === 229) return;
  const key = event.key.toLowerCase();
  const typing = isTypingTarget(event.target);
  const modifier = event.ctrlKey || event.metaKey;

  if (event.key === "Escape" && definitionLinks && !definitionLinks.hidden) {
    event.preventDefault();
    closeDefinitionChoices(true);
    return;
  }
  if (event.key === "F11") {
    event.preventDefault();
    void toggleFullscreen();
    return;
  }
  if (event.altKey && !event.ctrlKey && !event.metaKey && key === "arrowleft") {
    event.preventDefault();
    void navigateFileHistory(-1);
    return;
  }
  if (event.altKey && !event.ctrlKey && !event.metaKey && key === "arrowright") {
    event.preventDefault();
    void navigateFileHistory(1);
    return;
  }

  if (
    (modifier && key === "k" && (event.target !== sourceText || sourceText.readOnly || sourceText.disabled))
    || (event.ctrlKey && key === ".")
  ) {
    event.preventDefault();
    if (window.parent !== window) postToParent("monad-docs-open-palette", { query: "" });
    else openPalette("");
    return;
  }
  if (event.defaultPrevented) return;

  if (event.key === "Escape" && window.parent !== window && !commandPalette.open && !shortcutDialog.open) {
    postToParent("monad-docs-close-pane");
    return;
  }
  if (typing || commandPalette.open || shortcutDialog.open || modifier || event.altKey) return;

  if (key === "t") {
    event.preventDefault();
    if (window.parent !== window) postToParent("monad-docs-open-palette", { query: "" });
    else openPalette("");
  } else if (event.key === ".") {
    event.preventDefault();
    if (currentPath && canEdit) setMode(viewMode === "read" ? "edit" : "read", viewMode === "read");
  } else if (event.key === "?") {
    event.preventDefault();
    if (window.parent !== window) postToParent("monad-docs-open-palette", { query: "" });
    else openShortcuts();
  } else if (key === "y") {
    event.preventDefault();
    copyCurrentFileLink();
  }
}

sourceEditor = window.MonadEditorFeatures.createTextareaEditor(sourceText, multiCursorLayer);
window.MonadUnicode?.setInsertionHandler(
  sourceText,
  (text, start, end) => sourceEditor.replace(text, start, end),
);
try {
  setEditorFont(localStorage.getItem("monad-editor-font") || "maple");
} catch {
  setEditorFont("maple");
}

openButton.addEventListener("click", openProjectPath);
filePathInput.addEventListener("keydown", (event) => {
  if (!event.isComposing && event.keyCode !== 229 && event.key === "Enter") openProjectPath();
});
fileFilter.addEventListener("focus", () => renderFileList(fileFilter.value));
fileFilter.addEventListener("input", () => {
  activeFileFilterSuggestion = -1;
  renderFileList(fileFilter.value);
});
fileFilter.addEventListener("keydown", (event) => {
  if (event.isComposing || event.keyCode === 229) return;
  if ((event.key === "ArrowDown" || event.key === "ArrowUp") && fileFilterSuggestionItems.length) {
    event.preventDefault();
    const direction = event.key === "ArrowDown" ? 1 : -1;
    activeFileFilterSuggestion = activeFileFilterSuggestion < 0
      ? (direction > 0 ? 0 : fileFilterSuggestionItems.length - 1)
      : (activeFileFilterSuggestion + direction + fileFilterSuggestionItems.length)
        % fileFilterSuggestionItems.length;
    renderFileFilterSuggestions(fileFilter.value, visibleFileMatches);
    document.getElementById(`file-filter-option-${activeFileFilterSuggestion}`)
      ?.scrollIntoView({ block: "nearest" });
  } else if (event.key === "Enter") {
    if (!fileFilterSuggestions.hidden && activeFileFilterSuggestion >= 0) {
      event.preventDefault();
      acceptFileFilterSuggestion(activeFileFilterSuggestion);
    } else if (visibleFileMatches.length) {
      event.preventDefault();
      void loadFile(visibleFileMatches[0]);
    }
  } else if (event.key === "Escape" && !fileFilterSuggestions.hidden) {
    event.preventDefault();
    event.stopPropagation();
    hideFileFilterSuggestions();
  }
});
fileFilter.addEventListener("blur", () => {
  window.setTimeout(() => {
    if (document.activeElement !== fileFilter) hideFileFilterSuggestions();
  }, 0);
});
fileFilterSuggestions.addEventListener("mousedown", (event) => event.preventDefault());
fileFilterSuggestions.addEventListener("click", (event) => {
  const option = event.target.closest(".file-filter-suggestion");
  if (option) acceptFileFilterSuggestion(Number.parseInt(option.dataset.index, 10));
});
fileList.addEventListener("click", (event) => {
  const button = event.target.closest(".source-file-button");
  if (button && !button.disabled) void loadFile(button.dataset.path);
});
folderItems.addEventListener("click", (event) => {
  const button = event.target.closest(".folder-file-link");
  if (!button || button.disabled) return;
  if (button.dataset.folder !== undefined) showFolder(button.dataset.folder);
  else if (button.dataset.path) void loadFile(button.dataset.path);
});
folderBreadcrumbs.addEventListener("click", (event) => {
  const button = event.target.closest(".folder-breadcrumb");
  if (button) showFolder(button.dataset.folder || "");
});
folderUp.addEventListener("click", () => showFolder(parentDirectory(currentFolder)));
saveButton.addEventListener("click", saveFile);
modeToggle.addEventListener("click", () => setMode(viewMode === "read" ? "edit" : "read", viewMode === "read"));
copyLinkButton.addEventListener("click", copyCurrentFileLink);
showFileDirectoryButton.addEventListener("click", () => showFolder(parentDirectory(currentPath)));
formatSourceButton.addEventListener("click", formatSource);
copySourceImageButton.addEventListener("click", copySourceImage);
fullscreenToggle.addEventListener("click", toggleFullscreen);
editorFont.addEventListener("change", () => setEditorFont(editorFont.value));
definitionToggle?.addEventListener("click", () => {
  if (viewMode !== "read") return;
  const token = sourceTokenAtCaret();
  const candidates = definitionCandidates(token);
  if (candidates.length === 1) {
    navigateToDefinition(candidates[0]);
    return;
  }
  if (definitionLinks.hidden) renderDefinitionChoices(token, candidates, { focus: true });
  else closeDefinitionChoices();
});
document.addEventListener("click", (event) => {
  if (
    definitionPicker?.contains(event.target)
    || definitionLinks?.contains(event.target)
    || (!definitionLinks?.hidden && sourceTextWrap?.contains(event.target))
    || !definitionLinks
    || definitionLinks.hidden
  ) return;
  closeDefinitionChoices();
});
exportEditsButton?.addEventListener("click", exportUnsavedSource);
reviewConflictButton?.addEventListener("click", reviewSourceConflict);
document.querySelector("#export-conflict-edits")?.addEventListener("click", exportUnsavedSource);
document.querySelector("#close-conflict")?.addEventListener("click", () => conflictDialog.close());
document.querySelector("#close-conflict-bottom")?.addEventListener("click", () => conflictDialog.close());
reloadButton.addEventListener("click", () => {
  if (isDirty() && !window.confirm("Reloading discards all unsaved edits. Export edits first if you want to keep them. Reload latest anyway?")) return;
  loadFile(currentPath, lineAt(sourceText.selectionStart).line, true, viewMode);
});
sourceText.addEventListener("input", () => {
  window.MonadCommentHeadings?.sync({
    text: sourceText.value,
    currentPath,
    readMode: sourceText.readOnly,
  });
  if (viewMode === "read") {
    resetHoverLineCache();
    scheduleSourceSyntax();
  }
  updateEditorState();
  scheduleCurrentFileLineCount();
  scheduleBufferDiff();
  resetCaretBlink();
});
sourceText.addEventListener("keydown", handleEditorKeyDown);
sourceText.addEventListener("keyup", () => {
  updateEditorState();
  resetCaretBlink();
});
sourceText.addEventListener("click", (event) => {
  updateEditorState();
  resetCaretBlink();
  if (
    viewMode !== "read"
    || event.button !== 0
    || sourceText.selectionStart !== sourceText.selectionEnd
  ) return;
  const position = sourceText.selectionStart;
  if (
    openDefinitionAtPosition(position)
    || (position > 0 && openDefinitionAtPosition(position - 1))
  ) return;
});
sourceText.addEventListener("select", () => {
  updateEditorState();
  resetCaretBlink();
});
sourceText.addEventListener("scroll", () => {
  syncSourceHighlightScroll();
  updateCaretPosition();
});
sourceText.addEventListener("pointermove", scheduleHoverDefinition);
sourceText.addEventListener("pointerleave", scheduleHoverHide);
sourceDefinitionHover?.addEventListener("pointerenter", () => {
  window.clearTimeout(hoverHideTimer);
});
sourceDefinitionHover?.addEventListener("pointerleave", scheduleHoverHide);
sourceDefinitionHover?.addEventListener("click", openHoverDefinition);
sourceText.addEventListener("focus", resetCaretBlink);
sourceText.addEventListener("blur", () => {
  window.clearInterval(blinkTimer);
  cursorVisible = false;
  showCaret();
});
readerContent.addEventListener("click", handleReaderClick);
commandButton.addEventListener("click", () => {
  if (window.parent !== window) postToParent("monad-docs-open-palette", { query: "" });
  else openPalette("");
});
shortcutsButton.addEventListener("click", openShortcuts);
document.querySelector("#close-palette").addEventListener("click", () => closeDialog(commandPalette));
document.querySelector("#close-shortcuts").addEventListener("click", () => closeDialog(shortcutDialog));
commandPalette.addEventListener("click", (event) => {
  if (event.target === commandPalette) closeDialog(commandPalette);
});
shortcutDialog.addEventListener("click", (event) => {
  if (event.target === shortcutDialog) closeDialog(shortcutDialog);
});
paletteInput.addEventListener("input", () => {
  activePaletteIndex = 0;
  renderPalette();
});
window.MonadPaletteUI?.bindPickerNavigation({
  input: paletteInput,
  results: paletteResults,
  getItems: () => paletteItems,
  getIndex: () => activePaletteIndex,
  setIndex: (index) => { activePaletteIndex = index; },
  render: renderPalette,
  activate: runPaletteItem,
});
document.addEventListener("keydown", handleGlobalShortcuts);
document.addEventListener("monad-context-search", () => {
  const query = window.MonadPaletteUI?.contextualQuery("source-desk") || "/file";
  if (window.parent !== window) postToParent("monad-docs-open-palette", { query });
  else openPalette(query);
});
document.addEventListener("monad-navigation-command", (event) => {
  const command = event.detail;
  if (command?.type === "destination") {
    closeDialog(commandPalette);
    window.MonadPaletteUI?.navigateToDestination(command.item);
  } else if (command?.type === "palette") {
    if (window.parent !== window) postToParent("monad-docs-open-palette", { query: command.query });
    else openPalette(command.query);
  }
});
window.addEventListener("message", handleParentMessage);
htmlPagePreviewFrame.addEventListener("load", applyPreviewPosition);
window.addEventListener("popstate", (event) => {
  if (window.parent !== window) return;
  const params = new URLSearchParams(window.location.search);
  const path = params.get("path");
  if (path) {
    void loadFile(
      path,
      params.get("line") || "1",
      false,
      params.get("mode") || "",
      window.location.hash,
      false,
      event.state?.monadDocsEditor?.position || null,
    );
  } else if (params.has("folder")) {
    showFolder(params.get("folder") || "");
  }
});
document.addEventListener("fullscreenchange", updateFullscreenLabel);
try {
  if (window.parent !== window) {
    window.parent.document.addEventListener("fullscreenchange", updateFullscreenLabel);
  }
} catch {}
window.addEventListener("monad-theme-change", (event) => {
  if (event.detail?.broadcast) postToParent("monad-docs-theme-change", { theme: event.detail.theme });
});
window.addEventListener("beforeunload", (event) => {
  snapshotSourceBuffer();
  if (!sourceBuffers.modified().length) return;
  event.preventDefault();
  event.returnValue = "";
});

window.MonadSourceDesk = Object.freeze({
  open: (path,mode='') => loadFile(path,1,false,mode),
  save: () => saveFile({allowInRead:true}),
  entries: sourceBufferEntries,
  files: () => availableFiles.slice(),
  current: () => currentPath,
  dirty: () => isDirty(),
  registry: sourceBuffers,
  snapshot: snapshotSourceBuffer,
  mode: () => viewMode,
  toggleMode: () => setMode(viewMode === 'read' ? 'edit' : 'read', viewMode === 'read'),
  selection: () => ({start:sourceText.selectionStart,end:sourceText.selectionEnd,
    point:sourceText.selectionDirection==='backward'?sourceText.selectionStart:sourceText.selectionEnd,
    mark:markPosition}),
  select: (point,mark=null) => {
    if (currentKind!=='text') return false;
    const a=Math.max(0,Math.min(sourceText.value.length,point));
    const b=mark===null?a:Math.max(0,Math.min(sourceText.value.length,mark));
    markPosition=b===a && mark===null ? null : b;
    sourceText.setSelectionRange(Math.min(a,b),Math.max(a,b),a<b?'backward':'forward');
    sourceText.focus({preventScroll:true});updateEditorState();return true;
  },
  setMark: () => {
    if (!currentPath || currentKind!=='text')return false;
    snapshotSourceBuffer();
    sourceBuffers.setMark(currentPath,window.MonadSourceDesk.selection().point);
    markPosition=sourceBuffers.get(currentPath).mark;
    announce('Mark set.');return true;
  },
  exchangeMark: () => {
    if (!currentPath || markPosition===null)return false;
    snapshotSourceBuffer();
    const point=window.MonadSourceDesk.selection().point;
    const dest=sourceBuffers.exchangeMark(currentPath,point);
    markPosition=sourceBuffers.get(currentPath).mark;
    return window.MonadSourceDesk.select(dest,markPosition);
  },
  popMark: () => {
    snapshotSourceBuffer();const dest=sourceBuffers.popMark(currentPath);
    if(dest===null)return false;
    markPosition=sourceBuffers.get(currentPath).mark;
    return window.MonadSourceDesk.select(dest,markPosition);
  },
  goLine: (line) => {if(!currentPath)return false;scrollToLine(line);return true;},
  getText: () => sourceText.value,
  moveTo: (point) => {if(!currentPath)return false;moveCursor(point);return true;},
  focus: () => {sourceText.focus({preventScroll:true});},
  bufferKill: (path,discard=false) => {
    snapshotSourceBuffer();
    if(!sourceBuffers.kill(path,{discard}))return false;
    if(path===currentPath){
      // No orphan editor display after killing a file-visiting buffer.
      const next=sourceBuffers.entries()[0];
      if(next)return loadFile(next.path);
      currentPath='';currentKind='';savedHash='';savedContent='';canEdit=false;
      sourceText.value='';markPosition=null;sourceText.readOnly=true;
      filePathLabel.textContent='Choose a file from the list';
      fileTitle.textContent='Choose a file to begin';
      showFolder('',true);
    }
    window.MonadSourceBuffersUI?.updateCount?.();
    return true;
  },
});

loadCatalog();
