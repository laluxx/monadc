(() => {
  const STORAGE_KEY = "monad.keyboard-bindings.v1";
  const PAGE_LABELS = {
    overview: "Guide",
    core: "Core explorer",
    history: "Commit history",
    changelog: "Changelog",
    blog: "Compiler blog",
    downloads: "Downloads",
    settings: "Settings",
    shortcuts: "Keyboard reference",
    "source-desk": "Source Desk",
    documentation: "Documentation",
  };
  const SECTION_IDS = {
    core: "core-keys-title",
    history: "history-keys-title",
    settings: "settings-keys-title",
    "source-desk": "source-keys-title",
    documentation: "documentation-keys-title",
  };
  const registrations = new Map();
  let bindings = readBindings();
  let activeContext = document.body?.dataset.page || "overview";
  let activePath = "";
  let providerWindow = window;
  let bindingTarget = null;
  let overlayOpen = false;
  let mapMarkupPromise = null;
  let arrayKeyboardModulePromise = null;
  let pendingArrayKeyboardState = null;
  let arrayKeyboardLoadPending = false;
  let glyphWorkbenchRequester = null;
  let glyphWorkbenchState = null;
  let unicodeStylesPromise = null;

  const dialog = document.createElement("dialog");
  dialog.className = "keyboard-inspector";
  dialog.setAttribute("aria-labelledby", "keyboard-inspector-title");
  dialog.innerHTML = `
    <div class="keyboard-inspector-shell">
      <header class="keyboard-inspector-heading">
        <div class="keyboard-inspector-title">
          <p class="eyebrow" id="keyboard-inspector-context">GLOBAL KEYMAP / GUIDE</p>
          <h2 id="keyboard-inspector-title">Keyboard map</h2>
          <p>Commands and shortcuts for this interface, with the full map one scroll away.</p>
        </div>
        <div class="keyboard-inspector-actions">
          <span class="keyboard-inspector-trigger">Shortcut inspector · page header</span>
          <button class="keyboard-inspector-close" type="button" aria-label="Close keyboard map">
            Close <kbd>Esc</kbd>
          </button>
        </div>
      </header>
      <div class="keyboard-inspector-tools">
        <label class="keyboard-inspector-search-label" for="keyboard-inspector-search">Find a key or command</label>
        <input id="keyboard-inspector-search" class="keyboard-inspector-search" type="search"
          autocomplete="off" spellcheck="false" placeholder="Search shortcuts, commands, or keys">
        <p class="keyboard-inspector-status" id="keyboard-inspector-status" role="status" aria-live="polite"></p>
      </div>
      <div class="keyboard-inspector-scroll" id="keyboard-inspector-scroll">
        <section class="keyboard-command-catalog" aria-labelledby="keyboard-command-title">
          <div class="keyboard-command-heading">
            <div>
              <p class="eyebrow">CTRL+. COMMANDS</p>
              <h3 id="keyboard-command-title">Commands here</h3>
            </div>
            <p>Run one now, or bind a local shortcut for this interface.</p>
          </div>
          <div class="keyboard-command-list" id="keyboard-command-list"></div>
        </section>
        <div class="keyboard-inspector-reference" id="keyboard-inspector-reference"></div>
      </div>
      <footer class="keyboard-inspector-footer">
        <span>Local key assignments stay in this browser.</span>
        <button class="keyboard-inspector-reset" id="keyboard-inspector-reset" type="button">Reset custom bindings</button>
        <a href="/documentation/shortcuts.html">Full key reference <span aria-hidden="true">↗</span></a>
      </footer>
    </div>`;
  document.body.append(dialog);

  const contextLabel = dialog.querySelector("#keyboard-inspector-context");
  const title = dialog.querySelector("#keyboard-command-title");
  const search = dialog.querySelector("#keyboard-inspector-search");
  const status = dialog.querySelector("#keyboard-inspector-status");
  const commandList = dialog.querySelector("#keyboard-command-list");
  const referenceHost = dialog.querySelector("#keyboard-inspector-reference");
  const closeButton = dialog.querySelector(".keyboard-inspector-close");
  const resetButton = dialog.querySelector("#keyboard-inspector-reset");

  function readBindings() {
    try {
      const stored = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "{}");
      return stored && typeof stored === "object" && !Array.isArray(stored) ? stored : {};
    } catch {
      return {};
    }
  }

  function persistBindings(nextBindings) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nextBindings));
      bindings = nextBindings;
      return true;
    } catch {
      status.textContent = "This browser cannot save key assignments.";
      return false;
    }
  }

  function contextName(context) {
    return Object.hasOwn(PAGE_LABELS, context)
      ? PAGE_LABELS[context]
      : context.replaceAll("-", " ");
  }

  function isTypingTarget(target) {
    return Boolean(
      target?.isContentEditable
      || target?.closest?.("[contenteditable='true']")
      || target?.matches?.("input, textarea, select, [role='textbox']"),
    );
  }

  function isMetaK(event) {
    return event.metaKey
      && !event.ctrlKey
      && !event.altKey
      && !event.shiftKey
      && event.key.toLocaleLowerCase() === "k";
  }

  function isCtrlK(event) {
    return event.ctrlKey
      && !event.metaKey
      && !event.altKey
      && !event.shiftKey
      && event.key.toLocaleLowerCase() === "k";
  }

  function loadArrayKeyboard() {
    if (!arrayKeyboardModulePromise) {
      arrayKeyboardModulePromise = import("./arraybox-keyboard.js");
    }
    return arrayKeyboardModulePromise;
  }

  function reportArrayKeyboardError(error) {
    console.error("ArrayBox keyboard failed to load.", error);
    let alert = document.querySelector(".arraybox-keyboard-error");
    if (!alert) {
      alert = document.createElement("p");
      alert.className = "arraybox-keyboard-error";
      alert.setAttribute("role", "alert");
      document.body.append(alert);
    }
    alert.textContent = `ArrayBox keyboard failed to load: ${error.message || error}`;
  }

  function runArrayKeyboard(action) {
    if (overlayOpen) close();
    window.MonadGlobalSearch?.close?.();
    const keyboard = window.MonadArrayKeyboard;
    if (keyboard && typeof keyboard[action] === "function") {
      keyboard[action]();
      return;
    }

    const previousState = pendingArrayKeyboardState ?? false;
    pendingArrayKeyboardState = action === "toggle"
      ? !previousState
      : action === "open";
    if (arrayKeyboardLoadPending) return;
    arrayKeyboardLoadPending = true;
    void loadArrayKeyboard()
      .then((keyboardModule) => {
        arrayKeyboardLoadPending = false;
        const shouldOpen = pendingArrayKeyboardState;
        pendingArrayKeyboardState = null;
        return shouldOpen ? keyboardModule.open() : keyboardModule.close();
      })
      .catch((error) => {
        arrayKeyboardLoadPending = false;
        pendingArrayKeyboardState = null;
        reportArrayKeyboardError(error);
      });
  }

  function closeArrayKeyboardForSearch() {
    if (pendingArrayKeyboardState !== null) pendingArrayKeyboardState = false;
    window.MonadArrayKeyboard?.close();
  }

  function toggleArrayKeyboard() {
    if (window.parent !== window) {
      window.parent.postMessage(
        { type: "monad-docs-array-keyboard", action: "toggle" },
        window.location.origin,
      );
      return;
    }
    runArrayKeyboard("toggle");
  }

  function openGlobalSearch() {
    if (window.parent !== window) {
      window.parent.postMessage(
        { type: "monad-docs-open-palette", query: "" },
        window.location.origin,
      );
      return;
    }
    closeArrayKeyboardForSearch();
    if (overlayOpen) close();
    if (typeof window.MonadGlobalSearch?.toggle === "function") {
      window.MonadGlobalSearch.toggle("");
    } else {
      document.dispatchEvent(new CustomEvent("monad-global-search"));
    }
  }

  function descendantsContain(root, target, seen = new Set()) {
    if (!root || seen.has(root)) return false;
    seen.add(root);
    if (root === target) return true;
    let frames;
    try {
      frames = root.document.querySelectorAll("iframe");
    } catch {
      return false;
    }
    for (const frame of frames) {
      try {
        if (descendantsContain(frame.contentWindow, target, seen)) return true;
      } catch {
        continue;
      }
    }
    return false;
  }

  function restoreGlyphWorkbench(notifyChild = false) {
    const state = glyphWorkbenchState;
    if (!state) return;
    glyphWorkbenchState = null;
    if (notifyChild) {
      state.relayWindow?.postMessage(
        { type: "monad-docs-close-glyph-workbench" },
        window.location.origin,
      );
    }
    if (state.dialog.open) state.dialog.close();
    state.dialog.classList.remove("unicode-dialog--promoted");
    if (state.placeholder.parentNode) state.placeholder.replaceWith(state.dialog);
    else if (state.parent.isConnected) state.parent.append(state.dialog);
  }

  function findPendingGlyphWorkbench(root, seen = new Set()) {
    if (!root || seen.has(root)) return null;
    seen.add(root);
    let frames;
    try {
      const pendingDialog = root.document.querySelector(
        'dialog.unicode-dialog[data-glyph-workbench-pending="true"]',
      );
      if (pendingDialog) return { dialog: pendingDialog };
      frames = root.document.querySelectorAll("iframe");
    } catch {
      return null;
    }
    for (const frame of frames) {
      try {
        const pending = findPendingGlyphWorkbench(frame.contentWindow, seen);
        if (pending) return pending;
      } catch {
        continue;
      }
    }
    return null;
  }

  function loadUnicodeStyles() {
    if (!unicodeStylesPromise) {
      const stylesheetUrl = new URL("/documentation/unicode-input.css", window.location.origin);
      const existing = [...document.querySelectorAll('link[rel="stylesheet"]')]
        .find((link) => link.href === stylesheetUrl.href);
      if (existing?.sheet) return Promise.resolve();

      const link = existing || document.createElement("link");
      if (!existing) {
        link.rel = "stylesheet";
        link.href = stylesheetUrl.href;
        link.dataset.promotedUnicodeStyles = "true";
      }
      unicodeStylesPromise = new Promise((resolve) => {
        link.addEventListener("load", resolve, { once: true });
        link.addEventListener("error", resolve, { once: true });
        if (!existing) document.head.append(link);
        else if (existing.sheet) resolve();
      });
    }
    return unicodeStylesPromise;
  }

  function promoteGlyphWorkbench(sourceWindow) {
    const pending = findPendingGlyphWorkbench(sourceWindow);
    if (!pending) return;
    if (glyphWorkbenchState?.dialog === pending.dialog) {
      glyphWorkbenchState.relayWindow = sourceWindow;
      sourceWindow.postMessage(
        { type: "monad-docs-show-glyph-workbench" },
        window.location.origin,
      );
      return;
    }
    if (glyphWorkbenchState) restoreGlyphWorkbench(true);

    const parent = pending.dialog.parentNode;
    if (!parent) return;
    const placeholder = document.createComment("glyph-workbench-frame-position");
    parent.insertBefore(placeholder, pending.dialog);
    const state = {
      dialog: pending.dialog,
      parent,
      placeholder,
      relayWindow: sourceWindow,
    };
    glyphWorkbenchState = state;
    document.body.append(state.dialog);
    void loadUnicodeStyles().then(() => {
      if (glyphWorkbenchState !== state) return;
      state.relayWindow.postMessage(
        { type: "monad-docs-show-glyph-workbench" },
        window.location.origin,
      );
    });
  }

  function findProvider(context, root = providerWindow, seen = new Set()) {
    if (!root || seen.has(root)) return null;
    seen.add(root);
    try {
      const api = root.MonadKeyboardInspector;
      if (api?.hasContext(context)) return { api, owner: root };
      for (const frame of root.document.querySelectorAll("iframe")) {
        const nested = findProvider(context, frame.contentWindow, seen);
        if (nested) return nested;
      }
    } catch {
      return null;
    }
    return null;
  }

  function currentCatalog() {
    const provider = findProvider(activeContext, providerWindow)
      || findProvider(activeContext, window);
    if (!provider) return { provider: null, commands: [] };
    return {
      provider,
      commands: provider.api.getCommands(activeContext),
    };
  }

  function open(options = {}) {
    const context = typeof options.context === "string" ? options.context : activeContext;
    const registration = registrations.get(context);
    let detailPath = typeof options.path === "string" ? options.path : "";
    if (!detailPath && typeof registration?.getContextDetail === "function") {
      try {
        detailPath = registration.getContextDetail() || "";
      } catch {
        detailPath = "";
      }
    }
    if (window.parent !== window) {
      window.parent.postMessage(
        {
          type: "monad-docs-open-keyboard",
          context,
          path: detailPath,
        },
        window.location.origin,
      );
      return true;
    }
    show(context, detailPath, window);
    return true;
  }

  function show(context, path = "", preferredWindow = window) {
    activeContext = Object.hasOwn(PAGE_LABELS, context)
      ? context
      : document.body?.dataset.page || "overview";
    activePath = path;
    providerWindow = preferredWindow;
    bindingTarget = null;
    contextLabel.textContent = `GLOBAL KEYMAP / ${contextName(activeContext).toLocaleUpperCase()}${activePath ? ` / ${activePath}` : ""}`;
    title.textContent = `${contextName(activeContext)} commands`;
    search.value = "";
    render();
    overlayOpen = true;
    if (!dialog.open) {
      try {
        dialog.showModal();
      } catch {
        dialog.setAttribute("open", "");
      }
    }
    window.requestAnimationFrame(() => search.focus({ preventScroll: true }));
  }

  function close() {
    if (!dialog.open) return;
    overlayOpen = false;
    bindingTarget = null;
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
  }

  function sourceHref(source) {
    if (!source || typeof source.path !== "string" || !Number.isFinite(Number(source.line))) return "";
    const params = new URLSearchParams({
      path: source.path,
      line: String(Math.max(1, Number(source.line))),
      mode: "read",
    });
    return `/documentation/editor.html?${params.toString()}#workspace`;
  }

  function appendSourceLink(parent, source, label) {
    const href = sourceHref(source);
    if (!href) return;
    const link = document.createElement("a");
    link.className = "keyboard-command-source";
    link.href = href;
    link.textContent = label;
    link.title = `${source.label || "JavaScript"} · ${source.path}:${source.line}`;
    parent.append(link);
  }

  function formattedBinding(binding) {
    if (!binding || typeof binding !== "object") return "";
    const parts = [];
    if (binding.ctrl) parts.push("Ctrl");
    if (binding.meta) parts.push("Meta");
    if (binding.alt) parts.push(binding.meta ? "Option" : "Alt");
    if (binding.shift) parts.push("Shift");
    if (binding.key) parts.push(String(binding.key).toLocaleUpperCase());
    return parts.join(" + ");
  }

  function bindingFor(commandId) {
    return bindings[activeContext]?.[commandId] || null;
  }

  function focusBindingButton(commandId) {
    const row = [...commandList.querySelectorAll(".keyboard-command-row")]
      .find((candidate) => candidate.dataset.commandId === commandId);
    row?.querySelector(".keyboard-command-bind")?.focus({ preventScroll: true });
  }

  function cancelBinding() {
    const commandId = bindingTarget?.id;
    bindingTarget = null;
    renderCommands();
    filterRows(search.value);
    status.textContent = "Shortcut assignment cancelled.";
    if (commandId) focusBindingButton(commandId);
  }

  function addCommandRow(command) {
    const row = document.createElement("article");
    row.className = "keyboard-command-row";
    row.dataset.commandId = command.id;
    row.dataset.commandSearch = `${command.label} ${command.detail || ""} ${command.id}`.toLocaleLowerCase();

    const description = document.createElement("div");
    description.className = "keyboard-command-description";
    const runButton = document.createElement("button");
    runButton.type = "button";
    runButton.className = "keyboard-command-run";
    runButton.textContent = command.label;
    runButton.addEventListener("click", () => runCommand(command.id));
    const detail = document.createElement("p");
    detail.textContent = command.detail || command.category || "";
    description.append(runButton, detail);

    const sourceLinks = document.createElement("div");
    sourceLinks.className = "keyboard-command-sources";
    appendSourceLink(sourceLinks, command.source, "Definition");
    appendSourceLink(sourceLinks, command.dispatchSource, "Dispatch");

    const binding = document.createElement("div");
    binding.className = "keyboard-command-binding";
    const current = document.createElement("span");
    current.className = "keyboard-command-current-binding";
    current.textContent = formattedBinding(bindingFor(command.id)) || "Unbound";
    current.setAttribute("aria-label", current.textContent === "Unbound"
      ? "No custom shortcut"
      : `Custom shortcut ${current.textContent}`);
    const bindButton = document.createElement("button");
    bindButton.type = "button";
    bindButton.className = "keyboard-command-bind";
    const listening = bindingTarget?.id === command.id;
    bindButton.textContent = listening
      ? "Press shortcut…"
      : bindingFor(command.id) ? "Change" : "Bind";
    bindButton.setAttribute("aria-label", listening
      ? `Press a shortcut for ${command.label}`
      : `${bindButton.textContent} shortcut for ${command.label}`);
    bindButton.setAttribute("aria-pressed", String(listening));
    row.classList.toggle("is-binding", listening);
    bindButton.addEventListener("click", () => {
      bindingTarget = command;
      renderCommands();
      filterRows(search.value);
      status.textContent = `Press Ctrl+Alt+letter or ⌘+Option+letter, optionally with Shift, for “${command.label}”. Escape cancels.`;
      focusBindingButton(command.id);
    });
    binding.append(current, bindButton);

    row.append(description, sourceLinks, binding);
    commandList.append(row);
  }

  function mapSectionForContext() {
    return SECTION_IDS[activeContext] || "global-keys-title";
  }

  async function loadReference() {
    if (!mapMarkupPromise) {
      mapMarkupPromise = fetch(new URL("shortcuts.html", document.baseURI), { cache: "no-cache" })
        .then((response) => {
          if (!response.ok) throw new Error(`Keyboard reference unavailable (${response.status}).`);
          return response.text();
        })
        .then((markup) => new DOMParser().parseFromString(markup, "text/html"))
        .then((parsed) => parsed.querySelector(".key-reference"))
        .catch(() => null);
    }
    const source = await mapMarkupPromise;
    if (!source) {
      const fallback = document.createElement("p");
      fallback.className = "keyboard-inspector-fallback";
      fallback.textContent = "The full keyboard reference could not be loaded. Open the reference page instead.";
      const link = document.createElement("a");
      link.href = "/documentation/shortcuts.html";
      link.textContent = "Open keyboard reference";
      referenceHost.replaceChildren(fallback, link);
      return;
    }
    const reference = document.importNode(source, true);
    const sections = [...reference.querySelectorAll(":scope > section")];
    const currentId = mapSectionForContext();
    sections.sort((left, right) => {
      const leftCurrent = left.getAttribute("aria-labelledby") === currentId ? 0 : 1;
      const rightCurrent = right.getAttribute("aria-labelledby") === currentId ? 0 : 1;
      const leftGlobal = left.getAttribute("aria-labelledby") === "global-keys-title" ? 0 : 1;
      const rightGlobal = right.getAttribute("aria-labelledby") === "global-keys-title" ? 0 : 1;
      return leftCurrent - rightCurrent || leftGlobal - rightGlobal;
    });
    reference.replaceChildren(...sections);
    for (const section of sections) {
      if (section.getAttribute("aria-labelledby") === currentId) {
        section.classList.add("is-current-key-context");
      }
    }
    referenceHost.replaceChildren(reference);
    filterRows(search.value);
  }

  function renderCommands() {
    const { commands } = currentCatalog();
    commandList.replaceChildren();
    if (!commands.length) {
      const empty = document.createElement("p");
      empty.className = "keyboard-command-empty";
      empty.textContent = "No command palette actions are registered for this interface.";
      commandList.append(empty);
      return;
    }
    for (const command of commands) addCommandRow(command);
  }

  function filterRows(value) {
    const query = String(value || "").trim().toLocaleLowerCase();
    let visible = 0;
    for (const row of commandList.querySelectorAll(".keyboard-command-row")) {
      const matches = !query || row.dataset.commandSearch.includes(query);
      row.hidden = !matches;
      if (matches) visible += 1;
    }
    for (const section of referenceHost.querySelectorAll(".key-reference > section")) {
      const heading = section.querySelector("h2")?.textContent.toLocaleLowerCase() || "";
      const rows = [...section.querySelectorAll("dl > div")];
      let sectionVisible = heading.includes(query);
      for (const row of rows) {
        const matches = !query || heading.includes(query)
          || row.textContent.toLocaleLowerCase().includes(query);
        row.hidden = !matches;
        if (matches) sectionVisible = true;
      }
      section.hidden = !sectionVisible;
    }
    const mapMatches = referenceHost.querySelectorAll(".key-reference > section:not([hidden]) dl > div:not([hidden])").length;
    status.textContent = query
      ? `${visible + mapMatches} matching commands or shortcuts.`
      : `${visible} commands · complete shortcut map below.`;
  }

  function render() {
    renderCommands();
    void loadReference();
    filterRows(search.value);
  }

  function runCommand(commandId) {
    const provider = findProvider(activeContext, providerWindow)
      || findProvider(activeContext, window);
    if (!provider) {
      status.textContent = "This command is no longer available in the current interface.";
      return;
    }
    close();
    provider.api.run(activeContext, commandId);
  }

  function validBindingEvent(event) {
    const key = event.key.toLocaleLowerCase();
    if (!/^[a-z0-9]$/.test(key)) return null;
    const control = event.ctrlKey && event.altKey && !event.metaKey;
    const command = event.metaKey && event.altKey && !event.ctrlKey;
    if (!control && !command) return null;
    return {
      key,
      ctrl: control,
      meta: command,
      alt: true,
      shift: event.shiftKey,
    };
  }

  function chordMatches(event, binding) {
    if (!binding) return false;
    return event.key.toLocaleLowerCase() === binding.key
      && event.ctrlKey === Boolean(binding.ctrl)
      && event.metaKey === Boolean(binding.meta)
      && event.altKey === Boolean(binding.alt)
      && event.shiftKey === Boolean(binding.shift);
  }

  function captureBinding(event) {
    if (!bindingTarget) return false;
    if (["Control", "Alt", "Meta", "Shift"].includes(event.key)) {
      event.preventDefault();
      event.stopImmediatePropagation();
      return true;
    }
    const binding = validBindingEvent(event);
    event.preventDefault();
    event.stopImmediatePropagation();
    if (!binding) {
      status.textContent = "Use Ctrl+Alt+letter or ⌘+Option+letter, optionally with Shift. Escape cancels.";
      return true;
    }
    const contextBindings = { ...(bindings[activeContext] || {}) };
    const previous = Object.entries(contextBindings).find(([, value]) => chordMatches({
      key: binding.key,
      ctrlKey: binding.ctrl,
      metaKey: binding.meta,
      altKey: binding.alt,
      shiftKey: binding.shift,
    }, value));
    if (previous && previous[0] !== bindingTarget.id) {
      delete contextBindings[previous[0]];
    }
    contextBindings[bindingTarget.id] = binding;
    const label = bindingTarget.label;
    const commandId = bindingTarget.id;
    const nextBindings = { ...bindings, [activeContext]: contextBindings };
    if (!persistBindings(nextBindings)) {
      bindingTarget = null;
      renderCommands();
      filterRows(search.value);
      status.textContent = "This browser cannot save key assignments.";
      focusBindingButton(commandId);
      return true;
    }
    bindingTarget = null;
    renderCommands();
    filterRows(search.value);
    status.textContent = previous && previous[0] !== commandId
      ? `${formattedBinding(binding)} reassigned to “${label}”.`
      : `${formattedBinding(binding)} assigned to “${label}”.`;
    focusBindingButton(commandId);
    return true;
  }

  function dispatchCustomBinding(event, context = document.body?.dataset.page || "overview") {
    if (overlayOpen || event.defaultPrevented || isTypingTarget(event.target)) return false;
    const contextBindings = bindings[context];
    if (!contextBindings) return false;
    const match = Object.entries(contextBindings).find(([, binding]) => chordMatches(event, binding));
    if (!match) return false;
    const api = window.MonadKeyboardInspector;
    if (!api?.hasContext(context)) return false;
    event.preventDefault();
    event.stopImmediatePropagation();
    api.run(context, match[0]);
    return true;
  }

  document.addEventListener("keydown", (event) => {
    if (event.isComposing || event.keyCode === 229) return;
    if (isCtrlK(event)) {
      event.preventDefault();
      event.stopImmediatePropagation();
      toggleArrayKeyboard();
      return;
    }
    if (isMetaK(event)) {
      event.preventDefault();
      event.stopImmediatePropagation();
      openGlobalSearch();
      return;
    }
    if (overlayOpen && event.key === "Escape") {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (bindingTarget) {
        cancelBinding();
      } else {
        close();
      }
      return;
    }
    if (overlayOpen && bindingTarget) {
      captureBinding(event);
      return;
    }
    if (!overlayOpen) dispatchCustomBinding(event);
  }, true);
  document.addEventListener("monad-array-keyboard-toggle", toggleArrayKeyboard);

  window.addEventListener("message", (event) => {
    const type = event.data?.type;
    if (
      event.origin === window.location.origin
      && event.source === window.parent
      && type === "monad-docs-show-glyph-workbench"
    ) {
      glyphWorkbenchRequester?.postMessage({ type }, window.location.origin);
      return;
    }
    if (
      event.origin === window.location.origin
      && event.source === window.parent
      && type === "monad-docs-close-glyph-workbench"
    ) {
      glyphWorkbenchRequester?.postMessage({ type }, window.location.origin);
      glyphWorkbenchRequester = null;
      return;
    }
    if (
      event.origin === window.location.origin
      && descendantsContain(window, event.source)
      && type === "monad-docs-array-keyboard"
    ) {
      const action = ["open", "close", "toggle"].includes(event.data.action)
        ? event.data.action
        : "toggle";
      if (window.parent !== window) {
        window.parent.postMessage({ type, action }, window.location.origin);
      } else {
        runArrayKeyboard(action);
      }
      return;
    }
    if (
      event.origin === window.location.origin
      && descendantsContain(window, event.source)
      && type === "monad-docs-open-glyph-workbench"
    ) {
      if (window.parent !== window) {
        glyphWorkbenchRequester = event.source;
        window.parent.postMessage({ type }, window.location.origin);
      } else {
        promoteGlyphWorkbench(event.source);
      }
      return;
    }
    if (
      event.origin === window.location.origin
      && descendantsContain(window, event.source)
      && type === "monad-docs-close-glyph-workbench"
    ) {
      if (window.parent !== window) {
        if (event.source === glyphWorkbenchRequester) {
          glyphWorkbenchRequester = null;
          window.parent.postMessage({ type }, window.location.origin);
        }
      } else if (glyphWorkbenchState?.relayWindow === event.source) {
        restoreGlyphWorkbench();
      }
      return;
    }
    if (
      event.origin === window.location.origin
      && descendantsContain(window, event.source)
      && type === "monad-docs-open-palette"
      && window.parent === window
    ) {
      if (overlayOpen) close();
      closeArrayKeyboardForSearch();
    }
    if (event.origin !== window.location.origin || event.data?.type !== "monad-docs-open-keyboard") return;
    if (!descendantsContain(window, event.source)) return;
    const context = typeof event.data.context === "string" ? event.data.context : "overview";
    if (window.parent !== window) {
      window.parent.postMessage(
        {
          type: "monad-docs-open-keyboard",
          context,
          path: typeof event.data.path === "string" ? event.data.path : "",
        },
        window.location.origin,
      );
      return;
    }
    show(context, typeof event.data.path === "string" ? event.data.path : "", event.source);
  });

  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) close();
    const link = event.target.closest?.("a[href]");
    if (link && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) close();
  });
  dialog.addEventListener("close", () => {
    overlayOpen = false;
    bindingTarget = null;
  });
  closeButton.addEventListener("click", close);
  search.addEventListener("input", () => filterRows(search.value));
  resetButton.addEventListener("click", () => {
    bindingTarget = null;
    const nextBindings = { ...bindings };
    delete nextBindings[activeContext];
    const saved = persistBindings(nextBindings);
    renderCommands();
    filterRows(search.value);
    status.textContent = saved
      ? `Custom bindings for ${contextName(activeContext)} reset.`
      : "This browser cannot save key assignments.";
  });
  dialog.querySelector(".keyboard-inspector-footer a")
    .addEventListener("click", () => close());
  window.addEventListener("storage", (event) => {
    if (event.key !== STORAGE_KEY) return;
    bindings = readBindings();
    if (overlayOpen) renderCommands();
  });

  window.MonadKeyboardInspector = Object.freeze({
    register(context, registration) {
      if (typeof context !== "string" || !context || !registration || typeof registration.run !== "function") {
        return false;
      }
      registrations.set(context, {
        getCommands: typeof registration.getCommands === "function"
          ? registration.getCommands
          : () => registration.commands || [],
        run: registration.run,
        getContextDetail: typeof registration.getContextDetail === "function"
          ? registration.getContextDetail
          : null,
        source: registration.source || null,
        dispatchSource: registration.dispatchSource || null,
      });
      if (overlayOpen && activeContext === context) renderCommands();
      return true;
    },
    hasContext(context) {
      return registrations.has(context);
    },
    getCommands(context) {
      const registration = registrations.get(context);
      if (!registration) return [];
      let sourceCommands = [];
      try {
        sourceCommands = registration.getCommands() || [];
      } catch {
        return [];
      }
      return sourceCommands
        .filter((command) => command && typeof command.id === "string" && typeof command.label === "string")
        .map((command) => ({
          id: command.id,
          label: command.label,
          detail: command.detail || "",
          category: command.category || "",
          source: command.source || registration.source,
          dispatchSource: command.dispatchSource || registration.dispatchSource,
        }));
    },
    run(context, commandId) {
      const registration = registrations.get(context);
      if (!registration) return false;
      return registration.run(commandId) !== false;
    },
    dispatch(event, context = document.body?.dataset.page || "overview") {
      return dispatchCustomBinding(event, context);
    },
    open,
    close,
  });
})();
