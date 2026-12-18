(() => {
  const MAX_EDITABLE_BYTES = 128 * 1024;
  const queued = new WeakSet();
  const mounted = new WeakSet();
  const documents = new WeakMap();
  const widgetDisposers = new WeakMap();
  const EDITOR_FEATURES_URL = "/documentation/editor-features.js";
  const SYNTAX_URL = "/documentation/monad-syntax.js";

  function isCodeBlock(pre) {
    const belongsToPage = Boolean(pre.closest(".document, main, article"));
    const hasInlineCode = Boolean(pre.querySelector(":scope > code"));
    const hasRenderedCode = Boolean(pre.closest(".highlight, .literal-block, .doctest"));
    return pre instanceof pre.ownerDocument.defaultView.HTMLElement
      && pre.tagName === "PRE"
      && (hasInlineCode || (belongsToPage && hasRenderedCode))
      && !pre.closest(
        ".monad-code-widget, .commit-diff-viewer, .commit-diff-hunk, .source-text-wrap",
      );
  }

  function sourceLinkFor(doc, path, line) {
    if (!path) return null;
    const url = new URL("/documentation/editor.html", doc.location.origin);
    url.searchParams.set("path", path);
    url.searchParams.set("line", String(line || 1));
    url.searchParams.set("mode", "read");
    url.hash = "workspace";
    return url.href;
  }

  function addButton(doc, parent, text, className, label) {
    const button = doc.createElement("button");
    button.type = "button";
    button.className = className;
    button.textContent = text;
    if (label) button.setAttribute("aria-label", label);
    parent.append(button);
    return button;
  }

  function setModeToggle(button, doc, editing) {
    const svg = doc.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const path = doc.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", "M12 20h9M16.5 3.5a2.12 2.12 0 013 3L8 18l-4 1 1-4L16.5 3.5z");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    path.setAttribute("stroke-width", "1.7");
    svg.append(path);
    button.replaceChildren(svg);
    button.setAttribute("aria-label", editing ? "Finish editing this scratch copy" : "Edit a local scratch copy");
    button.dataset.editing = String(editing);
    button.title = button.disabled
      ? "This large code block is read-only to keep the page responsive."
      : editing
        ? "Finish editing this scratch copy"
        : "Edit a local scratch copy";
  }

  function enhance(pre) {
    if (!isCodeBlock(pre) || mounted.has(pre)) return;
    const doc = pre.ownerDocument;
    const view = doc.defaultView;
    const code = pre.querySelector(":scope > code") || pre;
    const sourceMetadata = pre.closest("[data-source-path], [data-source-line], [data-language]");
    const path = pre.dataset.sourcePath || code.dataset.sourcePath || sourceMetadata?.dataset.sourcePath || "";
    const startLine = Number.parseInt(
      pre.dataset.sourceLine || code.dataset.sourceLine || sourceMetadata?.dataset.sourceLine || "1",
      10,
    ) || 1;
    const language = (
      pre.dataset.language
      || code.dataset.language
      || code.className
      || sourceMetadata?.dataset.language
      || pre.parentElement?.className
    )
      .toLocaleLowerCase();
    const monadSource = /\.(mon|wisp)$/u.test(path)
      || language.includes("monad")
      || language.includes("wisp");
    const originalMarkup = code.innerHTML;
    const originalText = code.textContent || "";
    const editable = new TextEncoder().encode(originalText).byteLength <= MAX_EDITABLE_BYTES;

    mounted.add(pre);
    const widget = doc.createElement("div");
    widget.className = "monad-code-widget";
    widget.setAttribute("role", "group");
    widget.setAttribute("aria-label", path ? `Code example from ${path}` : "Interactive code example");

    const actions = doc.createElement("div");
    actions.className = "monad-code-actions";
    actions.setAttribute("role", "group");
    actions.setAttribute("aria-label", "Code example actions");

    const toggleButton = addButton(doc, actions, "", "monad-code-toggle", "Edit a local scratch copy");
    toggleButton.disabled = !editable;
    if (!editable) toggleButton.title = "This large code block is read-only to keep the page responsive.";
    setModeToggle(toggleButton, doc, false);

    const copyButton = addButton(doc, actions, "Copy", "monad-code-action", "Copy code");
    const resetButton = addButton(doc, actions, "Reset", "monad-code-action", "Reset the scratch copy");
    resetButton.hidden = true;

    const sourceHref = sourceLinkFor(doc, path, startLine);
    if (sourceHref) {
      const sourceLink = doc.createElement("a");
      sourceLink.className = "monad-code-source";
      sourceLink.href = sourceHref;
      sourceLink.textContent = "Source";
      sourceLink.setAttribute("aria-label", `Open source at ${path}, line ${startLine}`);
      actions.append(sourceLink);
    }

    const status = doc.createElement("span");
    status.className = "monad-code-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    status.setAttribute("aria-atomic", "true");
    actions.append(status);

    const editor = doc.createElement("div");
    editor.className = "monad-code-editor";
    editor.hidden = true;

    const highlight = doc.createElement("pre");
    highlight.className = "monad-code-highlight";
    highlight.setAttribute("aria-hidden", "true");
    const cursorLayer = doc.createElement("div");
    cursorLayer.className = "editor-multicursor-layer monad-code-cursors";
    cursorLayer.setAttribute("aria-hidden", "true");
    const textarea = doc.createElement("textarea");
    textarea.className = "monad-code-textarea";
    textarea.setAttribute("aria-label", path
      ? `Editable scratch copy of ${path}`
      : "Editable scratch copy of code example");
    textarea.setAttribute(
      "aria-keyshortcuts",
      "Control+Z Meta+Z Control+Shift+Z Meta+Shift+Z Control+Shift+ArrowUp Meta+Shift+ArrowUp Control+Shift+ArrowDown Meta+Shift+ArrowDown Tab Escape",
    );
    textarea.autocomplete = "off";
    textarea.autocapitalize = "off";
    textarea.autocorrect = "off";
    textarea.spellcheck = false;
    textarea.wrap = "off";
    textarea.value = originalText;
    editor.append(highlight, textarea, cursorLayer);

    pre.before(widget);
    widget.append(actions, pre, editor);

    let editing = false;
    let runtimePromise = null;
    let textareaEditor = null;

    function textValue() {
      return textarea.value;
    }

    function updateReadView() {
      const text = textValue();
      if (text === originalText) {
        code.innerHTML = originalMarkup;
      } else {
        code.textContent = text;
        if (monadSource && view.MonadSyntax) {
          view.MonadSyntax.highlight(code, text);
        }
      }
      resetButton.hidden = text === originalText;
    }

    function updateHighlight() {
      if (!monadSource || !view.MonadSyntax) {
        highlight.hidden = true;
        textarea.classList.remove("has-syntax-overlay");
        return;
      }
      highlight.hidden = false;
      textarea.classList.add("has-syntax-overlay");
      view.MonadSyntax.highlight(highlight, textValue());
      highlight.style.transform = `translate(${-textarea.scrollLeft}px, ${-textarea.scrollTop}px)`;
      const lines = Math.min(26, Math.max(4, textValue().split("\n").length));
      editor.style.setProperty("--monad-code-lines", String(lines));
    }

    function updateModeToggle() {
      setModeToggle(toggleButton, doc, editing);
      pre.hidden = editing;
      editor.hidden = !editing;
      widget.classList.toggle("is-editing", editing);
      resetButton.hidden = !editing || textValue() === originalText;
    }

    async function loadEditingRuntime() {
      if (!runtimePromise) {
        runtimePromise = (async () => {
          if (!view.MonadEditorFeatures) await import(EDITOR_FEATURES_URL);
          if (monadSource && !view.MonadSyntax) await import(SYNTAX_URL);
        })().catch((error) => {
          runtimePromise = null;
          throw error;
        });
      }
      await runtimePromise;
    }

    async function enterEdit() {
      if (!editable || editing) return;
      editing = true;
      updateModeToggle();
      status.textContent = "Scratch copy · changes stay in this page.";
      try {
        await loadEditingRuntime();
        if (!widget.isConnected || !editing) return;
        if (!textareaEditor && view.MonadEditorFeatures) {
          textareaEditor = view.MonadEditorFeatures.createTextareaEditor(textarea, cursorLayer);
        }
      } catch {
        status.textContent = "Native text editing is available; enhanced editor controls could not load.";
      }
      updateHighlight();
      textarea.focus({ preventScroll: true });
    }

    function enterRead() {
      if (!editing) return;
      updateReadView();
      editing = false;
      textareaEditor?.destroy();
      textareaEditor = null;
      updateModeToggle();
      status.textContent = "Read mode · source is unchanged.";
    }

    function resetDraft() {
      textarea.value = originalText;
      textareaEditor?.reset();
      updateReadView();
      updateHighlight();
      status.textContent = "Scratch copy reset.";
    }

    async function copyCode() {
      const value = editing ? textValue() : code.textContent || "";
      try {
        await view.navigator.clipboard.writeText(value);
        status.textContent = "Copied to clipboard.";
      } catch {
        status.textContent = "Clipboard access was denied. Select the code and copy it.";
      }
    }

    toggleButton.addEventListener("click", () => {
      if (editing) enterRead();
      else void enterEdit();
    });
    copyButton.addEventListener("click", () => { void copyCode(); });
    resetButton.addEventListener("click", resetDraft);
    textarea.addEventListener("input", () => {
      resetButton.hidden = textValue() === originalText;
      updateHighlight();
    });
    textarea.addEventListener("scroll", updateHighlight, { passive: true });
    textarea.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !event.isComposing && !event.defaultPrevented) {
        event.preventDefault();
        event.stopPropagation();
        enterRead();
        toggleButton.focus();
      } else if (event.key === "Tab" && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        if (textareaEditor) {
          textareaEditor.replace("  ");
        } else {
          textarea.setRangeText("  ", textarea.selectionStart, textarea.selectionEnd, "end");
          textarea.dispatchEvent(new view.Event("input", { bubbles: true }));
        }
      }
    });

    pre.tabIndex = pre.tabIndex < 0 ? 0 : pre.tabIndex;
    pre.setAttribute("aria-label", path ? `Read-only code example from ${path}` : "Read-only code example");
    updateModeToggle();
    widgetDisposers.set(widget, () => {
      textareaEditor?.destroy();
      textareaEditor = null;
    });
  }

  function addFrameStyles(doc) {
    if (doc.querySelector('link[data-monad-code-widgets="true"]')) return;
    const link = doc.createElement("link");
    link.rel = "stylesheet";
    link.href = "/documentation/code-widgets.css?v=paper-read-mode-2";
    link.dataset.monadCodeWidgets = "true";
    doc.head?.append(link);
  }

  function attachDocument(doc) {
    if (!doc?.body || documents.has(doc)) return;
    addFrameStyles(doc);
    const view = doc.defaultView;
    const state = {
      intersection: "IntersectionObserver" in view
        ? new view.IntersectionObserver((entries) => {
          for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            state.intersection.unobserve(entry.target);
            enhance(entry.target);
          }
        }, { rootMargin: "360px 0px" })
        : null,
      mutations: null,
    };
    documents.set(doc, state);

    function scan(root) {
      if (root?.nodeType === 1 && root.matches("pre")) queue(root);
      for (const pre of root?.querySelectorAll?.("pre") || []) queue(pre);
    }

    function queue(pre) {
      if (!isCodeBlock(pre) || queued.has(pre) || mounted.has(pre)) return;
      queued.add(pre);
      if (state.intersection) state.intersection.observe(pre);
      else enhance(pre);
    }

    function disposeRemoved(root) {
      if (root?.nodeType !== 1) return;
      const widgets = [];
      if (root.matches(".monad-code-widget")) widgets.push(root);
      widgets.push(...(root.querySelectorAll(".monad-code-widget")));
      for (const widget of widgets) {
        if (widget.isConnected) continue;
        widgetDisposers.get(widget)?.();
        widgetDisposers.delete(widget);
      }
    }

    scan(doc.body);
    state.mutations = new view.MutationObserver((records) => {
      for (const record of records) {
        for (const node of record.addedNodes) scan(node);
        for (const node of record.removedNodes) disposeRemoved(node);
      }
    });
    state.mutations.observe(doc.body, { childList: true, subtree: true });
    view.addEventListener("pagehide", (event) => {
      if (event.persisted) return;
      state.intersection?.disconnect();
      state.mutations?.disconnect();
      for (const widget of doc.querySelectorAll(".monad-code-widget")) {
        widgetDisposers.get(widget)?.();
        widgetDisposers.delete(widget);
      }
    });
  }

  window.MonadCodeWidgets = Object.freeze({ attachDocument });
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => attachDocument(document), { once: true });
  } else {
    attachDocument(document);
  }
})();
