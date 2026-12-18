/* Monad shared navigation semantics / Cycle 21.
 * This deliberately does not intercept page navigation or source-pane links.
 * The app owning each workspace remains responsible for its own actions.
 */
(() => {
  "use strict";
  const PAGE_FILES = Object.freeze({
    "index.html": "overview",
    "core.html": "core",
    "history.html": "history",
    "changelog.html": "changelog",
    "blog.html": "blog",
    "reader.html": "documentation",
    "info.html": "info",
    "wiki.html": "wiki",
    "downloads.html": "downloads",
    "settings.html": "settings",
    "shortcuts.html": "shortcuts",
    "editor.html": "source-desk",
    "org.html": "org",
    "lisp.html": "lisp",
    "wisp.html": "wisp",
  });
  const NAV_SELECTORS = [
    ".portal-nav", ".portal-page-menu-popover", ".info-primary-links",
    ".wiki-toplinks", ".syntax-topnav", ".org-page-topbar nav",
  ].join(",");
  const MENU_SELECTOR = "details.portal-more-menu, details.portal-page-menu";
  const filename = (url) => (url.pathname.split("/").filter(Boolean).pop() || "index.html").toLowerCase();
  const baseURL = new URL(document.baseURI);
  const bodyPage = document.body?.dataset.page || "";
  const here = bodyPage && bodyPage !== "syntax" ? bodyPage : PAGE_FILES[filename(baseURL)] || "";
  const NAV_LINK_SELECTOR = NAV_SELECTORS.split(",").map((selector) => `${selector.trim()} a[href]`).join(",");

  function matchPage(href) {
    if (!href || href.startsWith("#")) return false;
    try {
      const destination = new URL(href, baseURL);
      if (destination.origin !== baseURL.origin) return false;
      return PAGE_FILES[filename(destination)] === here;
    } catch { return false; }
  }

  function updatePageNavigation() {
    document.querySelectorAll(NAV_LINK_SELECTOR).forEach((link) => {
      // Never turn a deep link / source target into the current page marker.
      if (matchPage(link.getAttribute("href"))) link.setAttribute("aria-current", "page");
      else if (link.getAttribute("aria-current") === "page") link.removeAttribute("aria-current");
    });
    document.querySelectorAll(MENU_SELECTOR).forEach((menu) => {
      const trigger = menu.querySelector(":scope > summary");
      if (!trigger) return;
      trigger.classList.toggle("is-current", Boolean(menu.querySelector('a[aria-current="page"]')));
      trigger.setAttribute("aria-expanded", menu.open ? "true" : "false");
    });
  }

  function closeMenus(exception = null) {
    document.querySelectorAll(`${MENU_SELECTOR}[open]`).forEach((menu) => {
      if (menu === exception) return;
      menu.open = false;
    });
  }

  function installMenus() {
    document.querySelectorAll(MENU_SELECTOR).forEach((menu) => {
      const summary = menu.querySelector(":scope > summary");
      // The native <details> toggle event is asynchronous. Close the other
      // popovers at activation time so two menus never flash open together.
      summary?.addEventListener("click", () => {
        if (!menu.open) closeMenus(menu);
      });
      menu.addEventListener("toggle", () => {
        if (menu.open) closeMenus(menu);
        menu.querySelector(":scope > summary")?.setAttribute("aria-expanded", menu.open ? "true" : "false");
      });
    });
    document.addEventListener("pointerdown", (event) => {
      if (!event.target.closest(MENU_SELECTOR)) closeMenus();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      const focusedMenu = document.activeElement?.closest?.(MENU_SELECTOR);
      const menu = focusedMenu?.open ? focusedMenu : document.querySelector(`${MENU_SELECTOR}[open]`);
      if (!menu) return;
      closeMenus();
      menu.querySelector(":scope > summary")?.focus({ preventScroll: true });
      event.preventDefault();
    });
  }

  function enhanceControls() {
    // Search and source panes own these status messages, but native status
    // semantics should be consistent even if an app renders them asynchronously.
    for (const input of document.querySelectorAll('input[type="search"]')) {
      if (!input.getAttribute("aria-label") && !input.labels?.length && !input.hasAttribute("aria-labelledby")) {
        input.setAttribute("aria-label", input.getAttribute("placeholder") || "Search");
      }
    }
    for (const button of document.querySelectorAll("button")) {
      if (!button.hasAttribute("type") && !button.closest("form")) button.type = "button";
    }
  }

  function init() {
    updatePageNavigation();
    installMenus();
    enhanceControls();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true });
  else init();
  // The portal header is created synchronously by page-chrome.js (defer) before
  // DOMContentLoaded; dynamic navigation may still be refreshed by consumers.
  window.MonadUIFoundation = Object.freeze({ refreshNavigation: updatePageNavigation, page: here });
})();
