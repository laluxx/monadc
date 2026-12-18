/* Monad Wiki: local, read-only Wikipedia client. No CDN, remote API, or HTML injection. */
(() => {
  "use strict";
  const ENDPOINT = "/__api/wiki";
  const LIMIT = 180;

  function element(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined && content !== null) node.textContent = String(content);
    return node;
  }

  function makeButton(label, action, className) {
    const button = element("button", className, label);
    button.type = "button";
    button.addEventListener("click", action);
    return button;
  }

  function cleanQuery(raw) {
    const query = String(raw || "").replace(/\s+/gu, " ").trim();
    return query.length <= LIMIT ? query : query.slice(0, LIMIT).trim();
  }

  async function get(url, signal) {
    const response = await fetch(url, {cache: "no-store", headers: {Accept: "application/json"}, signal});
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Wikipedia endpoint returned ${response.status}`);
    return payload;
  }

  function status(signal) {
    return get(`${ENDPOINT}/status`, signal);
  }

  function search(query, signal, limit = 15) {
    return get(`${ENDPOINT}/search?${new URLSearchParams({q: cleanQuery(query), limit: String(limit)})}`, signal);
  }

  function article(title, signal) {
    return get(`${ENDPOINT}/article?${new URLSearchParams({title: String(title || "")})}`, signal);
  }

  function makeResults(items, open) {
    const list = element("div", "wiki-result-list");
    for (const item of items) {
      const entry = makeButton("", () => open(item.title), "wiki-result");
      entry.append(element("strong", "wiki-result-title", item.title));
      if (item.summary) entry.append(element("span", "wiki-result-summary", item.summary));
      list.append(entry);
    }
    return list;
  }

  function buildArticle(data, {open, onOutline} = {}) {
    const root = element("article", "wiki-article");
    root.append(element("div", "wiki-eyebrow", `WIKIPEDIA · ${String(data.language || "").toUpperCase()} · OFFLINE EDITION`));
    root.append(element("h1", "wiki-article-title", data.title));
    if (data.redirected) root.append(element("p", "wiki-redirect-label", `Redirected from ${data.requested_title}`));
    if (data.summary) root.append(element("p", "wiki-article-lead", data.summary));

    const outline = [];
    const sections = Array.isArray(data.sections) ? data.sections : [];
    const byOffset = new Map(sections.map((item, index) => [Number(item.offset), {...item, index}]));
    const lines = String(data.body || "").split("\n");
    let offset = 0;
    let paragraphs = [];
    const flush = () => {
      if (paragraphs.length) {
        root.append(element("p", "wiki-article-paragraph", paragraphs.join("\n")));
        paragraphs = [];
      }
    };
    for (const line of lines) {
      const heading = byOffset.get(offset);
      if (heading && heading.title === line) {
        flush();
        const level = Math.max(2, Math.min(4, Number(heading.level) || 2));
        const anchor = `wiki-section-${heading.index}`;
        const item = element(`h${level}`, "wiki-section-title", line);
        item.id = anchor;
        root.append(item);
        outline.push({title: line, anchor});
      } else if (!line.trim()) {
        flush();
      } else if (line.startsWith("• ")) {
        flush();
        root.append(element("p", "wiki-article-list-line", line));
      } else {
        paragraphs.push(line);
      }
      offset += line.length + 1;
    }
    flush();
    if (data.truncated) root.append(element("p", "wiki-article-warning", "The source revision was too large; this local text projection is truncated."));
    onOutline?.(outline);

    if (Array.isArray(data.related) && data.related.length) {
      const aside = element("aside", "wiki-article-related");
      aside.append(element("h2", "wiki-section-title", "References in this article"));
      const links = element("div", "wiki-related-grid");
      for (const ref of data.related.slice(0, 32)) {
        links.append(makeButton(ref.label || ref.title, () => open?.(ref.title), "wiki-related-link"));
      }
      aside.append(links);
      root.append(aside);
    }
    const provenance = element("footer", "wiki-provenance");
    provenance.append(element("strong", "", "Source & attribution"));
    provenance.append(element("p", "", "Wikipedia contributors. The plain-text projection removes templates, images and some original formatting; it is not a complete MediaWiki renderer."));
    const links = element("div", "wiki-provenance-links");
    for (const [text, href] of [
      ["Original article", data.source_url], ["Contributors / history", data.history_url],
      ["CC BY-SA 4.0 license", data.license_url],
    ]) {
      if (!/^https:\/\/(?:[a-z-]+\.wikipedia\.org|creativecommons\.org)\//.test(href || "")) continue;
      const a = element("a", "", text);
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      links.append(a);
    }
    provenance.append(links);
    provenance.append(element("small", "", `Revision ${data.revision || "not recorded"} · ${data.timestamp || "unknown date"} · Snapshot ${data.snapshot || "unspecified"}`));
    root.append(provenance);
    return root;
  }

  const interfaceObject = Object.freeze({element, makeButton, cleanQuery, status, search, article, makeResults, buildArticle});
  window.MonadWikiCore = interfaceObject;
})();
