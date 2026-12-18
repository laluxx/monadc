(() => {
  "use strict";
  const core = window.MonadWikiCore;
  const $ = id => document.getElementById(id);
  const ui = {input: $("wiki-query-input"), form: $("wiki-search-form"),
    root: $("setup"), scroll: $("wiki-reader-scroll"),
    status: $("wiki-workspace-status"), outline: $("wiki-outline"),
    count: $("wiki-article-count"), snapshot: $("wiki-snapshot"),
    back: $("wiki-back"), forward: $("wiki-forward"),
    modeline: $("wiki-modeline-left")};
  let current = null;
  let history = [];
  let future = [];
  let requestIndex = 0;
  let controller = null;
  let status = null;

  function message(text) {ui.status.textContent = text;}
  function renderOutline(items) {
    ui.outline.replaceChildren();
    for (const item of items) {
      ui.outline.append(core.makeButton(item.title, () => {
        ui.scroll.querySelector(`#${item.anchor}`)?.scrollIntoView({behavior: "smooth", block: "start"});
      }));
    }
    if (!items.length) ui.outline.append(core.element("p", "wiki-overline", "Choose an article to see its sections."));
  }
  function renderSetup() {
    ui.root.replaceChildren();
    const box = core.element("section", "wiki-landing");
    box.append(core.element("div", "wiki-landing-icon", "W"));
    box.append(core.element("div", "wiki-overline", "SELF-HOSTED / OFFLINE / SEARCHABLE"));
    box.append(core.element("h1", "", "An encyclopedia next to every line of code."));
    box.append(core.element("p", "", "Monad's Wikipedia reader uses a local SQLite index built from a real Wikimedia XML dump. Nothing is queried from Wikipedia while you read. Any selected word in a Monad manual, Info page, or Source Desk can be searched with Alt+W."));
    if (status?.ready) {
      box.append(core.element("p", "", `Ready: ${status.articles.toLocaleString()} articles and ${status.redirects.toLocaleString()} redirects from the ${status.snapshot} snapshot.`));
    } else {
      box.append(core.element("h2", "", "Install your local corpus"));
      box.append(core.element("p", "", "Download the pages-articles XML dump for your preferred language. Import it once, from the repository root, and refresh this page. Large Wikipedias need substantial disk space and indexing time."));
      box.append(core.element("pre", "", "python3 documentation/wiki_backend.py import \\\n  /path/to/enwiki-YYYYMMDD-pages-articles-multistream.xml.bz2 \\\n  --language en"));
      box.append(core.element("p", "", "The importer accepts regular and multistream Wikimedia XML, and does not require a remote service or API key. The resulting database is stored in your user data directory, not inside the public web root."));
    }
    const source = core.element("p", "");
    const dumps = core.element("a", "", "Wikimedia official dumps");
    dumps.href = "https://dumps.wikimedia.org/"; dumps.target = "_blank"; dumps.rel = "noopener noreferrer";
    const docs = core.element("a", "", "Local setup and license guide");
    docs.href = "wiki-integration.org";
    source.append(dumps, document.createTextNode(" · "), docs);
    box.append(source);
    ui.root.append(box);
    ui.scroll.scrollTop = 0;
    renderOutline([]);
  }
  function operation(text) {
    controller?.abort();
    controller = new AbortController();
    message(text);
    return {id: ++requestIndex, signal: controller.signal};
  }
  function setRoute(params, replace = false) {
    const uri = `wiki.html${params ? `?${new URLSearchParams(params)}` : ""}`;
    window.history[replace ? "replaceState" : "pushState"]({}, "", uri);
  }
  function updateButtons() {ui.back.disabled = history.length === 0; ui.forward.disabled = future.length === 0;}
  function showError(error) {ui.root.replaceChildren(core.element("p", "wiki-context-error", error.message || String(error))); message("Wikipedia query failed");}

  async function find(query, {record = true, replaceRoute = false} = {}) {
    query = core.cleanQuery(query);
    if (!query) {renderSetup(); return;}
    ui.input.value = query;
    const request = operation(`Searching “${query}”…`);
    try {
      const response = await core.search(query, request.signal, 24);
      if (request.id !== requestIndex) return;
      if (!response.ready) {renderSetup(); message("Import required");return;}
      const exact = response.results.find(item => item.title.toLocaleLowerCase() === query.toLocaleLowerCase());
      if (exact) {await open(exact.title, {record, replaceRoute});return;}
      const section = core.element("section", "wiki-search-results");
      section.append(core.element("div", "wiki-overline", "LOCAL FULL-TEXT INDEX"));
      section.append(core.element("h1", "wiki-article-title", `Results for “${query}”`));
      if (response.results.length) section.append(core.makeResults(response.results, title => open(title)));
      else section.append(core.element("p", "", "No matches in this imported snapshot. Try a shorter word or import a larger Wikipedia dump."));
      ui.root.replaceChildren(section);
      renderOutline([]);
      if (record && current) {history.push(current); future = [];current = null;}
      if (record) setRoute({q: query}, replaceRoute);
      updateButtons();
      ui.scroll.scrollTop = 0;
      message(`${response.results.length} locally indexed result(s)`);
    } catch (error) {if (error.name !== "AbortError" && request.id === requestIndex) showError(error);}
  }

  async function open(title, {record = true, replaceRoute = false} = {}) {
    const request = operation(`Opening ${title}…`);
    try {
      const data = await core.article(title, request.signal);
      if (request.id !== requestIndex) return;
      if (record && current && current !== data.title) {history.push(current); future = [];}
      current = data.title;
      ui.input.value = data.title;
      ui.root.replaceChildren(core.buildArticle(data, {open, onOutline: renderOutline}));
      ui.scroll.scrollTop = 0;
      ui.modeline.textContent = `WIKIPEDIA · (${data.language}) ${data.title}`;
      if (record) setRoute({title: data.title}, replaceRoute);
      updateButtons();
      message(`Revision ${data.revision || "unknown"} · ${data.snapshot || "local edition"}`);
    } catch (error) {if (error.name !== "AbortError" && request.id === requestIndex) showError(error);}
  }

  async function navigate(direction) {
    const source = direction < 0 ? history : future;
    const destination = direction < 0 ? future : history;
    if (!source.length) return;
    const target = source.pop();
    if (current) destination.push(current);
    await open(target, {record: false});
    setRoute({title: target});
    updateButtons();
  }

  function selection() {
    const active = document.activeElement;
    if (active === ui.input && active.selectionEnd > active.selectionStart) {
      return core.cleanQuery(ui.input.value.slice(active.selectionStart, active.selectionEnd));
    }
    return core.cleanQuery(window.getSelection()?.toString());
  }

  ui.form.addEventListener("submit", event => {event.preventDefault();void find(ui.input.value);});
  document.querySelector(".wiki-setup-link")?.addEventListener("click", event => {
    event.preventDefault();
    renderSetup();
    window.history.pushState({}, "", "wiki.html#setup");
  });
  for (const button of document.querySelectorAll("[data-wiki-query]")) {
    button.addEventListener("click", () => void find(button.dataset.wikiQuery));
  }
  ui.back.addEventListener("click", () => void navigate(-1));
  ui.forward.addEventListener("click", () => void navigate(1));
  const keysDialog = $("wiki-keys-dialog");
  $("wiki-shortcuts").addEventListener("click", () => keysDialog.showModal());
  $("wiki-close-keys").addEventListener("click", () => keysDialog.close());
  document.addEventListener("keydown", event => {
    const typing = event.target.closest?.("input,textarea,[contenteditable=true]");
    if (event.defaultPrevented || event.isComposing || keysDialog.open) return;
    if (event.altKey && !event.ctrlKey && !event.metaKey && event.key === "ArrowLeft") {event.preventDefault();void navigate(-1);return;}
    if (event.altKey && !event.ctrlKey && !event.metaKey && event.key === "ArrowRight") {event.preventDefault();void navigate(1);return;}
    if (event.altKey && event.code === "KeyW") return; // Global Wiki context handles this.
    if (!typing && !event.altKey && !event.metaKey && !event.ctrlKey) {
      if (event.key === "/") {event.preventDefault();ui.input.focus();return;}
      if (event.key === "j" || event.key === "k") {event.preventDefault();ui.scroll.scrollBy({top:event.key === "j" ? 130 : -130,behavior:"smooth"});}
      if (event.key === "?") {event.preventDefault();keysDialog.showModal();}
    }
  });
  window.addEventListener("popstate", () => {
    const params = new URLSearchParams(location.search);
    if (params.has("title")) void open(params.get("title"), {record: false});
    else if (params.has("q")) void find(params.get("q"), {record: false});
    else renderSetup();
  });
  async function init() {
    try {
      status = await core.status();
      ui.count.textContent = status.articles.toLocaleString();
      ui.snapshot.textContent = status.ready ? `${status.language.toUpperCase()} · ${status.snapshot}` : "No corpus imported";
      const params = new URLSearchParams(location.search);
      if (params.has("title")) await open(params.get("title"), {record: false});
      else if (params.has("q")) await find(params.get("q"), {record: false});
      else renderSetup();
    } catch (error) {showError(error);}
  }
  void init();
})();
