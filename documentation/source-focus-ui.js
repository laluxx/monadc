/* Cycle 30 — source reading chrome, progressive enhancement.
 * Preserve the original editor, buffer ownership, and source-section engine.
 * Move existing controls instead of cloning them: one control, one handler.
 */
(() => {
  'use strict';
  if (!document.body.classList.contains('is-embedded')) return;
  const toolbar = document.querySelector('.editor-toolbar');
  const panel = document.querySelector('.editor-panel');
  const outline = document.getElementById('source-comment-headings');
  const metadata = document.getElementById('source-metadata');
  if (!toolbar || !panel || !outline || !metadata) return;

  const create = (tag, className = '', label = '') => {
    const element = document.createElement(tag);
    element.className = className;
    if (label) element.textContent = label;
    return element;
  };
  const icon = name => {
    const element = create('span', `nytrix nytrix--${name}`);
    element.setAttribute('aria-hidden', 'true');
    return element;
  };
  const button = (id, label, glyph, hint) => {
    const element = create('button', 'source-focus-command');
    element.id = id;
    element.type = 'button';
    element.setAttribute('aria-label', hint || label);
    element.title = hint || label;
    element.append(icon(glyph), create('span', 'source-focus-command-label', label));
    return element;
  };
  const move = (parent, id, glyph, { compact = false } = {}) => {
    const node = document.getElementById(id);
    if (!node) return null;
    parent.append(node);
    node.classList.add('source-focus-moved');
    if (compact) node.classList.add('source-focus-icon-command');
    if (glyph && !node.querySelector('.nytrix')) node.prepend(icon(glyph));
    return node;
  };
  const view = create('div', 'source-focus-bar');
  const primary = create('div', 'source-focus-primary');
  const secondary = create('div', 'source-focus-secondary');
  const drawerButton = button('source-focus-outline-toggle', 'Contents', 'list', 'Toggle source chapter outline (Alt+O)');
  drawerButton.setAttribute('aria-controls', outline.id);
  drawerButton.setAttribute('aria-haspopup', 'true');
  drawerButton.setAttribute('aria-expanded', 'false');
  drawerButton.disabled = true;
  primary.append(drawerButton);
  const outlineCount = create('span', 'source-focus-outline-count');
  outlineCount.setAttribute('aria-hidden', 'true');
  drawerButton.append(outlineCount);

  move(primary, 'mode-toggle', 'code');
  move(primary, 'source-buffers-toggle', 'layers');
  const glyphs = toolbar.querySelector('[data-unicode-open="source-text"]');
  if (glyphs) {
    primary.append(glyphs);
    glyphs.classList.add('source-focus-moved');
    glyphs.prepend(icon('key'));
    glyphs.title = 'Mathematical glyphs and Unicode (Alt+K)';
  }
  const definition = document.getElementById('definition-picker');
  if (definition) primary.append(definition);

  const search = button('source-focus-search', 'Find', 'search', 'Find in source (Ctrl+S)');
  search.classList.add('source-focus-icon-command');
  search.addEventListener('click', () => window.MonadSourceBuffersUI?.startSearch?.(1));
  secondary.append(search);
  move(secondary, 'copy-link', 'link', { compact: true });
  const changes = document.getElementById('buffer-change-count');
  if (changes) secondary.append(changes);
  const cursor = document.getElementById('cursor-position');
  if (cursor) secondary.append(cursor);
  move(secondary, 'save-file', 'check');
  const state = toolbar.querySelector('.editor-file-state');
  if (state) secondary.append(state);

  const detailsButton = button('source-focus-details-toggle', 'Details', 'info', 'File details');
  detailsButton.classList.add('source-focus-icon-command');
  detailsButton.setAttribute('aria-controls', metadata.id);
  detailsButton.setAttribute('aria-haspopup', 'true');
  detailsButton.setAttribute('aria-expanded', 'false');
  detailsButton.disabled = metadata.hidden;
  secondary.append(detailsButton);

  const moreButton = button('source-focus-more-toggle', 'More', 'dots', 'More source actions and reading preferences');
  moreButton.classList.add('source-focus-icon-command');
  moreButton.setAttribute('aria-controls', 'source-focus-more');
  moreButton.setAttribute('aria-haspopup', 'true');
  moreButton.setAttribute('aria-expanded', 'false');
  secondary.append(moreButton);
  view.append(primary, secondary);

  const menu = create('section', 'source-focus-menu');
  menu.id = 'source-focus-more';
  menu.setAttribute('aria-label', 'More source actions and reading preferences');
  menu.hidden = true;
  const menuHeading = (label) => menu.append(create('p', 'source-focus-menu-label', label));
  const menuGroup = () => {
    const group = create('div', 'source-focus-menu-group');
    menu.append(group);
    return group;
  };
  menuHeading('FILE ACTIONS');
  const fileActions = menuGroup();
  move(fileActions, 'show-file-directory', 'folder');
  move(fileActions, 'source-open-in-info', 'book');
  move(fileActions, 'format-source', 'code');
  move(fileActions, 'copy-source-image', 'copy');
  move(fileActions, 'reload-file', 'history');
  move(fileActions, 'review-conflict', 'alert');
  move(fileActions, 'export-edits', 'file');
  menuHeading('READING VIEW');
  const viewActions = menuGroup();
  const font = toolbar.querySelector('.editor-font-control');
  if (font) viewActions.append(font);
  move(viewActions, 'fullscreen-toggle', 'window');
  const path = document.getElementById('current-path');
  if (path) menu.append(path);
  toolbar.replaceChildren(view, menu);
  toolbar.classList.add('source-focus-toolbar');
  document.body.classList.add('has-source-focus');

  // Keep metadata fully functional but remove its permanently reserved row.
  // Opening it uses a floating inspector rather than resizing the reading page.
  metadata.classList.add('source-focus-metadata');
  const setDetails = (open, focus = false) => {
    if (metadata.hidden) open = false;
    if (open) setMore(false);
    metadata.open = open;
    detailsButton.setAttribute('aria-expanded', String(open));
    detailsButton.classList.toggle('is-active', open);
    if (focus && open) metadata.querySelector('summary')?.focus();
  };
  detailsButton.addEventListener('click', () => setDetails(!metadata.open, true));
  metadata.addEventListener('toggle', () => {
    const open = metadata.open && !metadata.hidden;
    detailsButton.setAttribute('aria-expanded', String(open));
    detailsButton.classList.toggle('is-active', open);
  });

  let outlineOpen = false;
  const setOutline = (open, focus = false) => {
    outlineOpen = open && !outline.hidden;
    if (outlineOpen) {
      setMore(false);
      setDetails(false);
    }
    panel.classList.toggle('source-focus-outline-open', outlineOpen);
    drawerButton.setAttribute('aria-expanded', String(outlineOpen));
    drawerButton.classList.toggle('is-active', outlineOpen);
    if (focus && outlineOpen) outline.querySelector('input')?.focus();
  };
  drawerButton.addEventListener('click', () => setOutline(!outlineOpen, true));
  const outlineHeader = outline.querySelector('.source-comment-headings-bar');
  const dismiss = button('source-focus-outline-dismiss', 'Close', 'chevron', 'Close chapter outline');
  dismiss.classList.add('source-focus-icon-command');
  dismiss.addEventListener('click', () => { setOutline(false); drawerButton.focus(); });
  outlineHeader?.append(dismiss);
  outline.querySelector('.source-comment-headings-list')?.addEventListener('click', event => {
    if (event.target.closest('button')) queueMicrotask(() => setOutline(false));
  });

  const setMore = (open, focus = false) => {
    if (open) {
      setOutline(false);
      if (metadata.open) setDetails(false);
    }
    menu.hidden = !open;
    moreButton.setAttribute('aria-expanded', String(open));
    moreButton.classList.toggle('is-active', open);
    if (focus && open) menu.querySelector('button:not([hidden]):not(:disabled),a:not([hidden]),select')?.focus();
  };
  moreButton.addEventListener('click', () => setMore(menu.hidden, true));
  menu.addEventListener('click', event => {
    const target = event.target.closest('button,a');
    if (target && !target.closest('.editor-font-control')) setMore(false);
  });
  document.addEventListener('pointerdown', event => {
    if (!toolbar.contains(event.target)) setMore(false);
    if (!metadata.contains(event.target) && event.target !== detailsButton && !detailsButton.contains(event.target)) setDetails(false);
    if (outlineOpen && !outline.contains(event.target) && !drawerButton.contains(event.target)) setOutline(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      const wasOpen = !menu.hidden || outlineOpen || metadata.open;
      if (wasOpen) {
        event.preventDefault();event.stopPropagation();
        setMore(false);setOutline(false);setDetails(false);drawerButton.focus();
      }
      return;
    }
    // Consistent with existing navigation shortcuts: do not fire inside inputs.
    if (event.altKey && !event.ctrlKey && !event.metaKey && event.key.toLowerCase() === 'o' &&
      !event.isComposing && !document.querySelector('dialog[open]') &&
      !(event.target instanceof Element && event.target.closest('input,textarea,select,[contenteditable="true"]'))) {
      event.preventDefault();setOutline(!outlineOpen, true);
    }
  }, true);
  const updateAvailability = () => {
    const hasOutline = !outline.hidden;
    drawerButton.disabled = !hasOutline;
    const items = outline.querySelectorAll('.source-outline-entry').length;
    outlineCount.textContent = hasOutline && items ? String(items) : '';
    if (!hasOutline && outlineOpen) setOutline(false);
    detailsButton.disabled = metadata.hidden;
    if (metadata.hidden && metadata.open) setDetails(false);
  };
  new MutationObserver(updateAvailability).observe(outline, { attributes: true, attributeFilter: ['hidden'] });
  const outlineList = outline.querySelector('.source-comment-headings-list');
  if (outlineList) new MutationObserver(updateAvailability).observe(outlineList, { childList: true });
  new MutationObserver(updateAvailability).observe(metadata, { attributes: true, attributeFilter: ['hidden'] });
  updateAvailability();
  window.MonadSourceFocus = Object.freeze({
    openOutline: () => setOutline(true, true),
    closeOutline: () => setOutline(false),
    openDetails: () => setDetails(true, true),
    closeMenus: () => { setMore(false);setDetails(false);setOutline(false); },
  });
})();
