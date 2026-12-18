(() => {
  const destinations = Object.freeze([
    {
      id: "overview",
      href: "/documentation/index.html#overview",
      label: "Guide overview",
      detail: "Full-screen page · Language guide and project overview",
      keywords: "guide home introduction overview",
    },
    {
      id: "core",
      href: "/documentation/core.html#builtins",
      label: "Core explorer",
      detail: "Full-screen page · Search types and browse definitions",
      keywords: "core types functions definitions source",
    },
    {
      id: "history",
      href: "/documentation/history.html#project-history",
      label: "Project history",
      detail: "Full-screen page · Search commits and inspect patches",
      keywords: "history commits patches diffs",
    },
    {
      id: "changelog",
      href: "/documentation/changelog.html#changelog",
      label: "Changelog",
      detail: "Full-screen page · Curated project notes",
      keywords: "changelog release notes updates",
    },
    {
      id: "blog",
      href: "/documentation/blog.html#blog",
      label: "Compiler blog",
      detail: "Full-screen page · Read and publish compiler notes",
      keywords: "blog posts comments votes rss",
    },
    {
      id: "source-desk",
      href: "/documentation/editor.html",
      label: "Source Desk",
      detail: "Full-screen page · Browse and edit repository files",
      keywords: "source desk editor files workspace",
    },
    {
      id: "documentation",
      href: "/documentation/reader.html?manual=mark/index.html",
      label: "Documentation",
      detail: "Full-screen page · Browse the complete local reference",
      keywords: "documentation docs manual reference chapters search",
    },
    {
      id: "info",
      href: "/documentation/info.html",
      label: "GNU Info reader",
      detail: "Full-screen page · Read local Info manuals with Emacs-style keys",
      keywords: "info emacs m-x manual node texinfo directory",
    },
    {
      id: "wikipedia",
      href: "/documentation/wiki.html",
      label: "Wikipedia · local reader",
      detail: "Self-hosted encyclopedia · Search any word in the local Wikipedia corpus",
      keywords: "wikipedia wiki encyclopedia self hosted offline reference research word m-x wikipedia",
    },
    {
      id: "downloads",
      href: "/documentation/downloads.html#releases",
      label: "Downloads",
      detail: "Full-screen page · GitHub release files and source snapshots",
      keywords: "downloads releases assets binaries source install distribution",
    },
    {
      id: "shortcuts",
      href: "/documentation/shortcuts.html#top",
      label: "Keyboard reference",
      detail: "Full-screen page · Shortcuts for every interface",
      keywords: "keyboard shortcuts keys help",
    },
    {
      id: "settings",
      href: "/documentation/settings.html#display",
      label: "Settings",
      detail: "Full-screen page · Tune code line spacing and reading comfort",
      keywords: "settings preferences line height spacing display",
    },
    {
      id: "core-search",
      href: "/documentation/core.html#core-search",
      label: "Core search",
      detail: "Full-screen Core explorer · Search names, paths, or signatures",
      keywords: "core type query signatures name path search",
    },
    {
      id: "documentation-builtins",
      href: "/documentation/reader.html?manual=mark/language.html#doc.language.surface",
      label: "Documentation · Language surface",
      detail: "Full-screen Monad documentation · syntax and type inference",
      keywords: "documentation manual language syntax types",
    },
  ]);

  const pageSearchCommands = Object.freeze({
    overview: "guide",
    core: "core",
    history: "history",
    changelog: "changelog",
    blog: "blog",
    "source-desk": "file",
    documentation: "docs",
    info: "info",
    wikipedia: "wiki",
    downloads: "downloads",
    shortcuts: "keys",
    settings: "settings",
  });

  const navigationCommands = Object.freeze({
    h: { type: "destination", id: "overview" },
    t: { type: "destination", id: "core" },
    c: { type: "destination", id: "history" },
    b: { type: "destination", id: "blog" },
    l: { type: "destination", id: "changelog" },
    d: { type: "destination", id: "documentation" },
    e: { type: "destination", id: "source-desk" },
    k: { type: "destination", id: "shortcuts" },
    q: { type: "destination", id: "core-search" },
    m: { type: "destination", id: "documentation-builtins" },
    i: { type: "destination", id: "info" },
    w: { type: "destination", id: "wikipedia" },
    r: { type: "destination", id: "downloads" },
    s: { type: "destination", id: "settings" },
  });

  function commandQuery(query = "", command = "") {
    const normalized = String(query).trim();
    const prefix = `/${String(command).toLocaleLowerCase()}`;
    const folded = normalized.toLocaleLowerCase();
    if (!command || !folded.startsWith(prefix)) {
      return { matched: false, query: normalized };
    }
    const next = normalized.slice(prefix.length, prefix.length + 1);
    if (next && !/\s/.test(next)) return { matched: false, query: normalized };
    return { matched: true, query: normalized.slice(prefix.length).trim() };
  }

  function contextualQuery(page) {
    const command = pageSearchCommands[page];
    return command ? `/${command}` : "";
  }

  function contextFromQuery(query = "") {
    for (const [page, command] of Object.entries(pageSearchCommands)) {
      const parsed = commandQuery(query, command);
      if (parsed.matched) return { page, command, query: parsed.query };
    }
    return null;
  }

  function destinationQuery(query = "") {
    const page = commandQuery(query, "page");
    const go = commandQuery(query, "go");
    const mx = /^m-x(?:\s+|$)(.*)$/i.exec(query.trim());
    const parsed = page.matched ? page : go;
    return (mx ? mx[1] : parsed.matched ? parsed.query : query.trim()).toLocaleLowerCase();
  }

  function isDestinationQuery(query = "") {
    return commandQuery(query, "page").matched || commandQuery(query, "go").matched
      || /^m-x(?:\s|$)/i.test(query.trim());
  }

  function destinationItems(query = "") {
    const filter = destinationQuery(query);
    return destinations
      .filter((item) => !filter
        || `${item.label} ${item.detail} ${item.keywords}`.toLocaleLowerCase().includes(filter))
      .sort((left, right) => {
        if (!filter) return 0;
        const leftLabel = left.label.toLocaleLowerCase();
        const rightLabel = right.label.toLocaleLowerCase();
        const rank = (label) => label === filter ? 0 : label.startsWith(filter) ? 1 : 2;
        return rank(leftLabel) - rank(rightLabel)
          || leftLabel.localeCompare(rightLabel);
      })
      .map((item) => ({ type: "destination", ...item }));
  }

  function navigationCommand(key) {
    const command = navigationCommands[String(key).toLocaleLowerCase()];
    if (!command) return null;
    if (command.type === "palette") return { ...command };
    const destination = destinations.find((item) => item.id === command.id);
    return destination ? { type: "destination", item: { type: "destination", ...destination } } : null;
  }

  function navigateToDestination(item) {
    if (!item || item.type !== "destination") return false;
    let url;
    try {
      url = new URL(item.href, window.location.origin);
    } catch {
      return false;
    }
    if (url.origin !== window.location.origin || !url.pathname.startsWith("/documentation/")) {
      return false;
    }

    const href = `${url.pathname}${url.search}${url.hash}`;
    if (window.parent !== window) {
      window.parent.postMessage(
        { type: "monad-docs-open-full-page", href },
        window.location.origin,
      );
    } else {
      window.location.assign(href);
    }
    return true;
  }

  function appendThemeSwatches(detail, theme) {
    const swatches = document.createElement("span");
    swatches.className = "palette-theme-swatches";
    for (const color of theme.swatches) {
      const swatch = document.createElement("span");
      swatch.className = "palette-theme-swatch";
      swatch.style.setProperty("--swatch-color", color);
      swatch.setAttribute("aria-hidden", "true");
      swatches.append(swatch);
    }
    detail.append(swatches);
    if (window.MonadThemes?.current().id === theme.id) {
      const current = document.createElement("span");
      current.textContent = "Current";
      detail.append(current);
    }
  }

  function resultIcon(item) {
    const icons = {
      executable: "terminal", destination: "route", section: "layers",
      source: "code", file: "file", manual: "book", theme: "gear",
      action: "zap", "page-match": "search",
    };
    const name = icons[item.type] || "link";
    const icon = document.createElement("span");
    icon.className = `nytrix nytrix--${name}`;
    icon.setAttribute("aria-hidden", "true");
    return icon;
  }

  function createResult(item, index, options = {}) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "palette-result";
    button.id = `${options.results?.id || "palette-results"}-option-${index}`;
    button.setAttribute("role", "option");
    button.setAttribute("aria-selected", String(Boolean(options.selected)));
    const label = document.createElement("span");
    label.className = "palette-result-name";
    label.textContent = item.label;
    const detail = document.createElement("span");
    detail.className = "palette-result-kind";
    const detailText = document.createElement("span");
    detailText.textContent = item.detail;
    detail.append(detailText);
    if (item.type === "theme") appendThemeSwatches(detail, item);
    options.decorate?.(detail, item);
    const iconFrame = document.createElement("span");
    iconFrame.className = "palette-result-icon";
    iconFrame.setAttribute("aria-hidden", "true");
    iconFrame.append(resultIcon(item));
    const copy = document.createElement("span");
    copy.className = "palette-result-copy";
    copy.append(label, detail);
    const affordance = document.createElement("span");
    affordance.className = "palette-result-affordance";
    affordance.setAttribute("aria-hidden", "true");
    affordance.textContent = "↵";
    button.append(iconFrame, copy, affordance);
    if (options.onSelect) button.addEventListener("click", options.onSelect);
    return button;
  }

  function syncActiveResult(input, results, index) {
    const option = results.querySelectorAll('[role="option"]')[index];
    if (option?.id) input.setAttribute("aria-activedescendant", option.id);
    else input.removeAttribute("aria-activedescendant");
  }

  function bindPickerNavigation({ input, results, getItems, getIndex, setIndex, render, activate }) {
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", results.id);
    input.addEventListener("keydown", (event) => {
      if (event.isComposing || event.keyCode === 229) return;
      const metaOnly = event.metaKey
        && !event.ctrlKey
        && !event.altKey
        && !event.shiftKey;
      const metaKey = event.key.toLocaleLowerCase();
      if (metaOnly && (metaKey === "n" || metaKey === "p")) {
        event.preventDefault();
        const items = getItems();
        if (!items.length) return;
        const direction = metaKey === "n" ? 1 : -1;
        setIndex((getIndex() + direction + items.length) % items.length);
        render();
        results.querySelectorAll('[role="option"]')[getIndex()]
          ?.scrollIntoView({ block: "nearest" });
        return;
      }
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const items = getItems();
        if (!items.length) return;
        const direction = event.key === "ArrowDown" ? 1 : -1;
        setIndex((getIndex() + direction + items.length) % items.length);
        render();
        results.querySelectorAll('[role="option"]')[getIndex()]
          ?.scrollIntoView({ block: "nearest" });
      } else if (
        event.key === "Enter"
        || (metaOnly && metaKey === "j")
      ) {
        const item = getItems()[getIndex()];
        if (!item) return;
        event.preventDefault();
        activate(item);
      }
    });
  }

  window.MonadPaletteUI = Object.freeze({
    appendThemeSwatches,
    bindPickerNavigation,
    commandQuery,
    contextFromQuery,
    contextualQuery,
    createResult,
    destinationItems,
    isDestinationQuery,
    navigationCommand,
    navigateToDestination,
    syncActiveResult,
  });
})();
