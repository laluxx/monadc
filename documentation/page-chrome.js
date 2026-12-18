(() => {
  const renderedPreview = window.parent !== window
    && window.frameElement?.id === "html-page-preview-frame";
  if (renderedPreview) document.body.classList.add("is-rendered-preview");

  const sourcePaneOnly = document.body.dataset.pageChrome === "source-pane";
  const currentPage = document.body.dataset.page || "";
  const keyGuides = {
    overview: {
      label: "GUIDE KEYS",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search this guide" },
        { keys: [["Ctrl", "K"]], text: "Open commands" },
      ],
    },
    core: {
      label: "CORE EXPLORER",
      items: [
        { keys: [["Enter"]], text: "Run the type query" },
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search Core names and types" },
        { keys: [["Ctrl", "K"]], text: "Open commands" },
        { keys: [["Alt", "K"]], text: "Open glyphs" },
        { keys: [["?"]], text: "Show all keys" },
      ],
    },
    history: {
      label: "HISTORY EXPLORER",
      items: [
        { keys: [["n"]], text: "Next diff hunk or section" },
        { keys: [["p"]], text: "Previous diff hunk or section" },
        { keys: [["j"]], text: "Scroll down through the patch" },
        { keys: [["k"]], text: "Scroll up through the patch" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search commits and paths" },
        { keys: [["↑"], ["↓"]], separator: "/", text: "Move through commits when focused" },
        { keys: [["Esc"]], text: "Close the open patch" },
      ],
    },
    changelog: {
      label: "CHANGELOG",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search changelog entries" },
        { keys: [["Ctrl", "K"]], text: "Open commands" },
      ],
    },
    blog: {
      label: "COMPILER BLOG",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search blog posts" },
        { keys: [["Ctrl", "K"]], text: "Open commands" },
      ],
    },
    documentation: {
      label: "DOCUMENTATION",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["["]], text: "Previous manual page" },
        { keys: [["]"]], text: "Next manual page" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["Home"], ["End"]], text: "Top / bottom of page" },
        { keys: [["/"]], text: "Search this Documentation page" },
        { keys: [["Ctrl", "K"]], text: "Open commands and search" },
        { keys: [["?"]], text: "Show all keys" },
      ],
    },
    shortcuts: {
      label: "KEY REFERENCE",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search this key reference" },
        { keys: [["Ctrl", "K"]], text: "Search pages and commands" },
        { keys: [["Esc"]], text: "Close an open pane or dialog" },
      ],
    },
    settings: {
      label: "SETTINGS",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search settings on this page" },
        { keys: [["Ctrl", "K"]], text: "Open commands" },
        { keys: [["←"], ["→"]], separator: "/", text: "Adjust spacing when focused" },
        { keys: [["Home"], ["End"]], separator: "/", text: "Tightest / loosest spacing" },
      ],
    },
    downloads: {
      label: "DOWNLOADS",
      items: [
        { keys: [["j"]], text: "Scroll down" },
        { keys: [["k"]], text: "Scroll up" },
        { keys: [["n"]], text: "Next section" },
        { keys: [["p"]], text: "Previous section" },
        { keys: [["g"]], text: "Go to page top" },
        { keys: [["/"]], text: "Search releases and build instructions" },
        { keys: [["Ctrl", "K"]], text: "Open commands" },
      ],
    },
  };
  Object.values(keyGuides).forEach((guide) => {
    if (!guide.items.some((item) => item.keys.some((chord) => chord.length === 1 && chord[0] === "?"))) {
      guide.items.push({ keys: [["?"]], text: "Keyboard help" });
    }
    guide.items.push({ keys: [["Shift", "G"]], text: "Choose a page destination" });
    guide.items.push({ keys: [["Alt", "X"]], text: "M-x · run a page command (try info)" });
    guide.items.push({ keys: [["Meta", "K"]], text: "Inspect and bind keyboard commands" });
  });
  const destinations = [
    ["overview", "index.html#overview", "Guide", "overview introduction"],
    ["core", "core.html#builtins", "Core explorer", "core types functions definitions source"],
    ["history", "history.html#project-history", "History", "commits patches diffs"],
    ["changelog", "changelog.html#changelog", "Changelog", "release notes project updates"],
    ["blog", "blog.html#blog", "Blog", "compiler posts writing comments votes"],
    ["documentation", "/documentation/reader.html", "Documentation", "Mark-authored Monad manual language compiler source local docs"],
    ["info", "info.html", "GNU Info", "emacs info manual nodes texinfo m-x reader"],
    ["wikipedia", "wiki.html", "Wikipedia", "self hosted offline encyclopedia wiki search selected word"],
    ["downloads", "downloads.html#releases", "Downloads", "releases binaries source archives installation"],
    ["settings", "settings.html#display", "Settings", "display code line spacing preferences"],
  ];
  const destinationIcons = {
    overview: "home",
    core: "math",
    history: "history",
    changelog: "list",
    blog: "book",
    documentation: "book",
    info: "library",
    wikipedia: "book",
    downloads: "package",
    settings: "gear",
    "source-desk": "code",
  };
  const destinationLink = ([id, href, label, search]) => {
    const current = currentPage === id ? ' aria-current="page"' : "";
    return `<a class="nav-link" href="${href}" data-search="${search}"${current} data-destination="${id}">
      <span class="portal-nav-icon portal-nav-icon--${destinationIcons[id]}" aria-hidden="true"></span>
      <span class="portal-nav-label">${label}</span>
    </a>`;
  };
  const primaryDestinations = destinations.filter(
    ([id]) => !["documentation", "info", "wikipedia", "downloads", "settings"].includes(id),
  );
  const links = primaryDestinations.map(destinationLink).join("");
  const moreDestinations = [
    ...destinations.filter(([id]) => ["documentation", "info", "wikipedia", "downloads", "settings"].includes(id)),
    ["source-desk", "editor.html", "Source desk", "source desk browse edit project files"],
  ];
  const moreLinks = moreDestinations.map(destinationLink).join("");
  const sourceDeskDestination = moreDestinations.find(([id]) => id === "source-desk");
  const pageChoices = [...destinations, sourceDeskDestination]
    .map(destinationLink)
    .join("");
  const currentLabel = [...destinations, sourceDeskDestination]
    .find(([id]) => currentPage === id)?.[2] || "Guide";

  const header = document.createElement("header");
  header.className = "portal-header";
  header.classList.add("monad-shell-header");
  const icon = (name) => `<span class="nytrix nytrix--${name}" aria-hidden="true"></span>`;
  const topLevel = [
    ["overview", "index.html#overview", "Guide", "home"],
    ["core", "core.html#builtins", "Core", "math"],
    ["documentation", "reader.html", "Docs", "library"],
    ["blog", "blog.html#blog", "Discussions", "book"],
  ];
  const topLinks = topLevel.map(([id, href, label, glyph]) => `
    <a class="nav-link monad-shell-link" data-destination="${id}" data-search="${label.toLowerCase()}"
       href="${href}"${currentPage === id ? ' aria-current="page"' : ""}>
      ${icon(glyph)}<span>${label}</span>
    </a>`).join("");
  const extraLinks = [
    ["source-desk", "editor.html", "Source Desk", "code"],
    ["info", "info.html", "GNU Info", "info"],
    ["wikipedia", "wiki.html", "Wikipedia", "globe"],
    ["history", "history.html#project-history", "History", "history"],
    ["changelog", "changelog.html#changelog", "Changelog", "list"],
    ["downloads", "downloads.html#releases", "Downloads", "package"],
    ["settings", "settings.html#display", "Settings", "gear"],
    ["shortcuts", "shortcuts.html", "Keyboard reference", "key"],
  ];
  const dropdownLinks = extraLinks.map(([id, href, label, glyph]) => `
    <a class="nav-link monad-shell-menu-link" data-destination="${id}" href="${href}"
       ${currentPage === id ? ' aria-current="page"' : ""}>
      ${icon(glyph)}<span>${label}</span>
    </a>`).join("");
  header.innerHTML = `
    <a class="portal-brand monad-shell-brand" href="index.html#overview" aria-label="Monad home">
      <span class="portal-brand-mark monad-shell-mark" aria-hidden="true">M</span>
      <span class="monad-shell-brand-copy"><strong>monad</strong><small>LANGUAGE ENVIRONMENT</small></span>
    </a>
    <nav class="portal-nav monad-shell-nav" aria-label="Primary pages">
      ${topLinks}
      <details class="portal-more-menu monad-shell-more">
        <summary class="nav-link monad-shell-more-trigger">${icon("dots")}<span>Explore</span>${icon("chevron")}</summary>
        <div class="portal-more-menu-popover monad-shell-popover">${dropdownLinks}</div>
      </details>
    </nav>
    <details class="portal-page-menu monad-shell-mobile-menu">
      <summary class="portal-page-menu-trigger">${icon("layers")}<span>Explore</span>${icon("chevron")}</summary>
      <nav class="portal-page-menu-popover monad-shell-popover" aria-label="All pages">${topLinks}${dropdownLinks}</nav>
    </details>
    <div class="portal-actions monad-shell-actions">
      <button class="portal-search monad-shell-search" id="doc-search-trigger" type="button"
        aria-label="Search Monad" aria-keyshortcuts="/" aria-haspopup="dialog" aria-controls="guide-command-palette">
        ${icon("search")}<span>Search anywhere</span><kbd>/</kbd>
      </button>
      <button class="command-button portal-command monad-shell-command" id="guide-command-button" type="button"
        aria-label="Open command palette" aria-keyshortcuts="Alt+X Control+K" aria-haspopup="dialog"
        aria-controls="guide-command-palette">
        ${icon("terminal")}<span>Commands</span><kbd>M-x</kbd>
      </button>
      <button class="command-button portal-keyboard monad-shell-icon-button" id="keyboard-inspector-button" type="button"
        aria-label="Inspect keyboard bindings" title="Inspect key bindings">${icon("key")}</button>
      <a class="shortcut-button portal-shortcuts monad-shell-icon-button" href="shortcuts.html"
         aria-label="Keyboard reference" title="Keyboard reference" data-destination="shortcuts">${icon("checklist")}</a>
    </div>
  `;
  header.querySelector("#keyboard-inspector-button")?.addEventListener("click", () => {
    window.MonadKeyboardInspector?.open({ context: currentPage });
  });
  const main = document.querySelector("main");
  let siteFrame = main.closest(".site-frame");
  if (!renderedPreview && !siteFrame) {
    siteFrame = document.createElement("div");
    siteFrame.className = "site-frame";
    main.parentElement.insertBefore(siteFrame, main);
    siteFrame.append(main);
  }
  if (!sourcePaneOnly) {
    if (siteFrame) siteFrame.insertBefore(header, main);
    else main.parentElement.insertBefore(header, main);
  }

  if (!sourcePaneOnly && window.parent === window && currentPage !== "downloads") {
    const compilerBanner = document.createElement("aside");
    compilerBanner.className = "compiler-missing-banner";
    compilerBanner.setAttribute("role", "status");
    compilerBanner.setAttribute("aria-label", "Compiler availability");
    compilerBanner.hidden = true;
    compilerBanner.innerHTML = `
      <span class="compiler-missing-message">
        <span class="distribution-icon distribution-icon--package" aria-hidden="true"></span>
        <span class="compiler-missing-copy">
          <strong>No Monad executable was found in the checked locations.</strong>
          <span>Download a release or build from source.</span>
        </span>
      </span>
      <a class="compiler-missing-link" href="/documentation/downloads.html#releases">
        Get Monad <span aria-hidden="true">↗</span>
      </a>
    `;
    const bannerParent = siteFrame || main.parentElement;
    bannerParent?.insertBefore(compilerBanner, main);
    fetch("/__api/compiler-status", { cache: "no-store" })
      .then((response) => response.ok ? response.json() : null)
      .then((status) => {
        if (status?.available === false) compilerBanner.hidden = false;
      })
      .catch(() => {});
  }

  const keyGuide = keyGuides[currentPage];
  if (keyGuide && !renderedPreview && !sourcePaneOnly) {
    const help = document.createElement("aside");
    help.className = `location-key-help location-key-help--${currentPage}`;
    help.setAttribute("aria-label", `${keyGuide.label.toLocaleLowerCase()} keyboard shortcuts`);
    const label = document.createElement("span");
    label.className = "location-key-help-label";
    label.textContent = keyGuide.label;
    const list = document.createElement("ul");
    list.tabIndex = 0;
    list.setAttribute("aria-label", "Page keyboard shortcuts; scroll horizontally for more");
    for (const entry of keyGuide.items) {
      const item = document.createElement("li");
      if (entry.action) item.dataset.keyAction = entry.action;
      const keys = document.createElement("span");
      keys.className = "location-key-caps";
      entry.keys.forEach((chord, index) => {
        if (index) {
          const then = document.createElement("span");
          then.className = "location-key-then";
          then.textContent = entry.separator || "then";
          keys.append(then);
        }
        chord.forEach((key, keyIndex) => {
          if (keyIndex) keys.append(document.createTextNode("+"));
          const cap = document.createElement("kbd");
          cap.textContent = key;
          keys.append(cap);
        });
      });
      const description = document.createElement("span");
      description.textContent = entry.text;
      item.append(keys, description);
      list.append(item);
    }
    const fullMap = document.createElement("a");
    fullMap.href = "/documentation/shortcuts.html";
    fullMap.textContent = "All keys ↗";
    help.append(label, list, fullMap);
    const keyStrip = document.createElement("div");
    keyStrip.className = "location-key-strip";
    keyStrip.append(help);
    if (siteFrame) siteFrame.insertBefore(keyStrip, main);
    else main.parentElement.insertBefore(keyStrip, main);
  }

  if (!renderedPreview && !document.querySelector("#source-split-pane")) {
    const pane = document.createElement("section");
    pane.className = "source-split-pane";
    pane.id = "source-split-pane";
    pane.setAttribute("aria-label", "Source browser pane");
    pane.setAttribute("aria-hidden", "true");
    pane.inert = true;

    const divider = document.createElement("button");
    divider.className = "source-split-divider";
    divider.id = "source-split-divider";
    divider.type = "button";
    divider.setAttribute("role", "separator");
    divider.setAttribute("aria-label", "Resize source pane");
    divider.setAttribute("aria-orientation", "vertical");
    divider.setAttribute("aria-valuemin", "360");
    divider.setAttribute("aria-valuemax", "900");
    divider.setAttribute("aria-valuenow", "640");
    divider.setAttribute("aria-controls", "source-editor-frame");
    divider.tabIndex = 0;
    const handle = document.createElement("span");
    handle.setAttribute("aria-hidden", "true");
    const dividerHelp = document.createElement("span");
    dividerHelp.className = "visually-hidden";
    dividerHelp.textContent = "Use left and right arrow keys to resize this pane.";
    divider.append(handle, dividerHelp);

    const panel = document.createElement("div");
    panel.className = "source-split-panel";
    const paneHeader = document.createElement("header");
    paneHeader.className = "source-split-header";
    const paneHeading = document.createElement("div");
    paneHeading.className = "source-split-heading";
    const paneKind = document.createElement("p");
    paneKind.className = "eyebrow";
    paneKind.id = "source-split-kind";
    paneKind.textContent = "LOCAL SOURCE";
    const panePath = document.createElement("nav");
    panePath.id = "source-split-path";
    panePath.className = "source-split-breadcrumbs";
    panePath.setAttribute("aria-label", "Source path");
    panePath.textContent = "Select a file";
    paneHeading.append(paneKind, panePath);
    const close = document.createElement("button");
    close.className = "source-split-close";
    close.id = "source-split-close";
    close.type = "button";
    close.setAttribute("aria-label", "Close source pane");
    close.title = "Close source pane";
    close.textContent = "×";
    paneHeader.append(paneHeading, close);
    const frame = document.createElement("iframe");
    frame.id = "source-editor-frame";
    frame.title = "Monad source browser";
    frame.src = "about:blank";
    frame.loading = "eager";
    frame.referrerPolicy = "no-referrer";
    frame.allow = "fullscreen";
    frame.allowFullscreen = true;
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin");
    panel.append(paneHeader, frame);
    pane.append(divider, panel);
    siteFrame?.append(pane);
  }

  if (!sourcePaneOnly) {
    const palette = document.createElement("dialog");
    palette.className = "command-dialog guide-command-dialog";
    palette.id = "guide-command-palette";
    palette.setAttribute("aria-labelledby", "guide-command-title");
    palette.classList.add("monad-unified-palette");
    palette.innerHTML = `
      <div class="monad-palette-topline"><span class="monad-palette-identity">
        <span class="nytrix nytrix--terminal" aria-hidden="true"></span> MONAD / COMMAND CENTRE</span>
        <button class="dialog-close monad-palette-close" id="guide-command-close" type="button"
                aria-label="Close commands"><span class="nytrix nytrix--check" aria-hidden="true"></span><kbd>Esc</kbd></button>
      </div>
      <h2 id="guide-command-title" class="monad-palette-heading">Where would you like to go?</h2>
      <div class="monad-palette-field">
        <span class="nytrix nytrix--search" aria-hidden="true"></span>
        <label class="visually-hidden" for="guide-palette-input">Search destinations, commands, files and definitions</label>
        <input class="palette-input" id="guide-palette-input" type="search" autocomplete="off"
          spellcheck="false" placeholder="Search pages, commands, symbols, source…">
        <kbd>⌘ K</kbd>
      </div>
      <div class="monad-react-palette-scopes monad-legacy-palette-scopes" role="group" aria-label="Search modes">
        <button type="button" data-palette-scope="" aria-pressed="true">
          <span class="nytrix nytrix--search" aria-hidden="true"></span> Everything
        </button>
        <button type="button" data-palette-scope="M-x " aria-pressed="false">
          <span class="nytrix nytrix--terminal" aria-hidden="true"></span> Commands
        </button>
        <button type="button" data-palette-scope="/docs " aria-pressed="false">
          <span class="nytrix nytrix--book" aria-hidden="true"></span> Documentation
        </button>
        <button type="button" data-palette-scope="/recent " aria-pressed="false">
          <span class="nytrix nytrix--history" aria-hidden="true"></span> Recent files
        </button>
      </div>
      <label class="palette-search-scope" for="guide-manual-current-chapter">
        <input id="guide-manual-current-chapter" type="checkbox" disabled>
        <span>Search only this documentation chapter</span>
        <code id="guide-manual-scope-path">Open a documentation chapter to enable</code>
      </label>
      <div class="monad-palette-results-wrap">
        <div class="palette-results" id="guide-palette-results" role="listbox"
             aria-label="Search results and executable commands"></div>
      </div>
      <footer class="monad-palette-footer">
        <p class="palette-hint" id="guide-palette-hint">↑ ↓ navigate · Enter open · Esc close · M-x commands</p>
        <span><kbd>↑</kbd><kbd>↓</kbd> select <kbd>↵</kbd> run</span>
      </footer>
    `;
    document.body.append(palette);

    const toast = document.createElement("p");
    toast.className = "guide-shortcut-toast";
    toast.id = "guide-shortcut-toast";
    toast.setAttribute("role", "status");
    toast.setAttribute("aria-live", "polite");
    toast.hidden = true;
    document.body.append(toast);
  }
})();
