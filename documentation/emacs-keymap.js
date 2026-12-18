/* Monad Emacs keymaps. One canonical key-sequence grammar, command registry,
 * prefix dispatcher, and safe contextual key-describe UI across readers.
 * A browser cannot override OS-reserved shortcuts; editable fields retain keys.
 */
(function (root, factory) {
  const exported = factory();
  if (typeof module === 'object' && module.exports) module.exports = exported;
  if (root && root.document) {
    root.MonadEmacsKeys = exported;
    exported.install(root.document);
  }
})(typeof globalThis !== 'undefined' ? globalThis : null, function () {
  'use strict';
  const PREFIXES = ['A', 'C', 'H', 'M', 'S', 's'];
  const SPECIAL = new Set(['NUL', 'RET', 'TAB', 'LFD', 'ESC', 'SPC', 'DEL']);
  const scopes = new Map();
  const commands = new Map();
  let active = 'global', pending = [], capture = null;
  const lossage = [];
  let pane = null, paneAnchor = null;
  let observer = null;
  const KEY_RX = /(?<![A-Za-z0-9_])(?:(?:[ACHMSs]-)*(?:<[-_A-Za-z0-9]+>|(?:[\w\^+\-\]\[=\{\}]|SPC|DEL|TAB|RET|ESC)))(?: (?:(?:[ACHMSs]-)*(?:<[-_A-Za-z0-9]+>|[\w\^+\-\]\[=\{\}]|SPC|DEL|TAB|RET|ESC)))*(?![A-Za-z0-9_])/gu;
  function single(value) {
    return [...value].length === 1 && value.codePointAt(0) >= 32
      && !(value.codePointAt(0) >= 127 && value.codePointAt(0) <= 255)
      || /^<[-_A-Za-z0-9]+>$/.test(value) || SPECIAL.has(value);
  }
  function splitToken(token) {
    if (typeof token !== 'string' || !token) return null;
    let i = 0, mods = [];
    while (i + 2 <= token.length && token[i + 1] === '-' && PREFIXES.includes(token[i])) {
      if (mods.includes(token[i]) || (mods.length && PREFIXES.indexOf(token[i]) < PREFIXES.indexOf(mods.at(-1)))) return null;
      mods.push(token[i]); i += 2;
    }
    const base = token.slice(i);
    if (!single(base) || /^[ACHMSs]-/.test(base)) return null;
    return {mods, base};
  }
  function valid(sequence) {
    return typeof sequence === 'string' && sequence.length > 0 && sequence === sequence.trim()
      && sequence.split(' ').every(t => Boolean(splitToken(t)));
  }
  function stripModifiers(key) {
    const parts = splitToken(key);
    return parts ? parts.base : key;
  }
  function registerMap(name, list, options = {}) {
    if (!/^[a-zA-Z][\w-]*$/.test(name)) throw Error('Invalid keymap name');
    const entries = options.extend ? new Map(scopes.get(name) || []) : new Map();
    for (const row of list) {
      if (!row || !valid(row.key) || !/^[\w-]+$/.test(row.command || '')) throw Error('Invalid keymap entry');
      const entry = Object.freeze({key: row.key, command: row.command,
        description: String(row.description || ''), run: typeof row.run === 'function' ? row.run : null,
        context: name, allowInText: Boolean(row.allowInText)});
      entries.set(row.key, entry);
      commands.set(entry.command,{command:entry.command,description:entry.description,
        key:entry.key,context:name,run:entry.run,when:typeof row.when==='function'?row.when:null});
    }
    scopes.set(name, entries);
    if (options.active) setActive(name);
    refreshButtons();
    return entries.size;
  }
  function setActive(name) {
    if (name !== 'global' && !scopes.has(name)) throw Error('Unknown keymap');
    active = name; clearPending();
    refreshButtons();
  }
  function effective() {
    const entries = new Map(scopes.get('global') || []);
    if (active !== 'global') for (const [key, record] of scopes.get(active) || []) entries.set(key, record);
    return entries;
  }
  function registerCommands(context, list) {
    for(const item of list) {
      if(!/^[A-Za-z][A-Za-z0-9_-]*$/.test(item.command||'') || typeof item.run!=='function')
        throw Error('A command needs a name and an executable implementation');
      commands.set(item.command,{command:item.command,description:String(item.description||''),
        context, key:item.key||'', run:item.run,
        when:typeof item.when==='function'?item.when:null});
    }
    return list.length;
  }
  function availableCommands() {
    return [...commands.values()].filter(row=>!row.when||row.when());
  }
  function executeCommand(name) {
    const action=commands.get(name);
    if(!action||typeof action.run!=='function'||action.when&&!action.when())return false;
    action.run();return true;
  }
  function keymapBindings(name = active) {
    return [...(scopes.get(name) || new Map()).values()].map(row => [row.key, row.command, row.description]);
  }
  function effectiveBindings() {
    return [...effective().values()].filter(row => !!row.run);
  }
  function prefixBindings(prefix) {
    if (!valid(prefix)) return [];
    return effectiveBindings().filter(row => row.key.startsWith(prefix + ' '));
  }
  function whereIs(command) {
    return effectiveBindings().filter(row => row.command === command).map(row => row.key);
  }
  function commandInfo(name) {
    const current = commands.get(name);
    if (current) return {...current, keys:whereIs(name)};
    const binding = effectiveBindings().find(row=>row.command===name);
    return binding ? {...binding,keys:whereIs(name)} : null;
  }
  function recentKeys() {return lossage.map(row=>({...row}));}
  function remember(sequence, command='') {
    lossage.push({key:sequence, command});
    if (lossage.length > 300) lossage.splice(0,lossage.length-300);
  }
  function captureSequence(callback) {
    if (typeof callback !== 'function') throw Error('Key capture needs a callback');
    clearPending();
    capture={callback,keys:[]};
    showStatus('Press the key sequence to describe · C-g cancels');
  }
  function cancelCapture() {
    if (!capture) return false;
    capture=null;clearPending();showStatus('Key description cancelled.');return true;
  }
  function describe(key) {
    const entry = effective().get(key) || scopes.get('global')?.get(key) || null;
    return entry ? {...entry} : {key, command: 'undefined', description: 'No command is bound to this key sequence.', run: null, context: active};
  }
  function execute(key) {
    const record = describe(key);
    if (!record.run) return false;
    record.run(); return true;
  }
  function clearPending() {
    pending = [];
    hidePrefix();
  }
  function showStatus(message) {
    if (typeof document === 'undefined') return;
    const status = document.getElementById('info-status') || document.getElementById('manual-reader-status') || document.getElementById('editor-status');
    if (status) status.textContent = message;
    else if (typeof window !== 'undefined') window.MonadCommandHub?.status?.(message);
  }
  let prefixPanel = null;
  function hidePrefix() {if(prefixPanel) prefixPanel.remove();prefixPanel=null;}
  function prefixHint(prefix) {
    const next = prefixBindings(prefix);
    if (typeof document === 'undefined' || !next.length) return;
    hidePrefix();
    const doc=document;
    const panel=doc.createElement('aside');panel.className='emacs-prefix-help';
    panel.setAttribute('role','status');panel.setAttribute('aria-label',`Bindings starting with ${prefix}`);
    const heading=doc.createElement('div');heading.className='emacs-prefix-title';
    const label=doc.createElement('strong');label.textContent=`${prefix} —`;
    const detail=doc.createElement('span');detail.textContent=`${next.length} bindings · C-h for details`;
    heading.append(label,detail);panel.append(heading);
    for (const row of next.slice(0,12)) {
      const item=doc.createElement('div');item.className='emacs-prefix-entry';
      const key=doc.createElement('kbd');key.textContent=row.key.slice(prefix.length+1);
      const name=doc.createElement('span');name.textContent=row.command;
      item.append(key,name);panel.append(item);
    }
    doc.body.append(panel);prefixPanel=panel;
  }
  function inTextField(element) {
    return !!element?.closest?.('input,textarea,select,[contenteditable="true"],[role="textbox"]');
  }
  function normalizeEvent(event) {
    if (event.isComposing || event.key === 'Dead' || event.metaKey && event.ctrlKey) return null;
    let key = ({' ': 'SPC', Enter:'RET', Tab:'TAB', Escape:'ESC', Backspace:'DEL', Delete:'DEL',
      ArrowUp:'<up>', ArrowDown:'<down>', ArrowLeft:'<left>', ArrowRight:'<right>', PageUp:'<prior>', PageDown:'<next>'})[event.key] || event.key;
    // In Emacs notation Shift changes printable *characters*, not the key
    // prefix: C-x } is entered with Shift on most keyboard layouts. By
    // contrast, Shift+Tab is a named modified key, written S-TAB.
    const modifiers = [];
    if (event.ctrlKey) modifiers.push('C');
    if (event.altKey) modifiers.push('M');
    if (event.shiftKey && key.length > 1) modifiers.push('S');
    if (event.metaKey) modifiers.push('s');
    const normalized = modifiers.join('-');
    const candidate = normalized ? normalized + '-' + key : key;
    return valid(candidate) ? candidate : null;
  }
  function showPrefix() {
    const sequence=pending.join(' ');
    showStatus(sequence + ' —');
    prefixHint(sequence);
  }
  function handleKey(event) {
    if (event.defaultPrevented || event.isComposing || event.keyCode === 229) return false;
    const key = normalizeEvent(event);
    if (!key) {
      // A browser dispatches modifier keydown separately for every chord.
      // In Emacs a bare Control/Shift/Meta press does not terminate C-x.
      if (!['Control','Alt','Meta','Shift','AltGraph','OS','Fn'].includes(event.key)
          && !event.isComposing && pending.length) clearPending();
      return false;
    }
    const editing = inTextField(event.target);
    // Native links and controls must retain Enter/Space activation. The Info
    // command for RET applies to the reading surface, not to toolbar buttons.
    if ((key==='RET'||key==='SPC') && event.target?.closest?.('a,button,[role=button]')) return false;
    if (key === 'C-g') {
      if (capture || pending.length) {
        event.preventDefault();event.stopImmediatePropagation();
        cancelCapture();clearPending();showStatus('Quit');return true;
      }
    }
    // During C-h k/C-h c capture the next *physical* sequence, without
    // running the inspected command. Prefixes stay live until resolved.
    if (capture) {
      event.preventDefault();event.stopImmediatePropagation();
      const current=capture;
      if (key==='ESC' && current.keys.length===0) {cancelCapture();return true;}
      current.keys.push(key);
      const sequence=current.keys.join(' ');
      if (prefixBindings(sequence).length) {
        showStatus(`Describe key: ${sequence} —`);
        return true;
      }
      capture=null;
      remember(sequence,'describe-key');
      current.callback(sequence,describe(sequence));return true;
    }
    // Preserve the browser's native typing, textarea editing and native
    // modal command completion. Only explicitly safe Org chords may run in text.
    // Core Emacs help/buffer chords remain reachable from minibuffer inputs.
    // Other keys retain native text-field behavior outside Org source editing.
    const universal = key==='C-x'||key==='C-h'||key==='M-x'||
      pending[0]==='C-x'||pending[0]==='C-h';
    // An explicitly text-safe binding may run in a textarea even when it is
    // a single chord (C-s/C-r in Source Desk). All other printable editing
    // keys continue to belong to the native input method and composition.
    const directlyAllowed=effective().get(key)?.allowInText===true;
    if (editing && !(active==='org' && (event.ctrlKey||event.altKey||pending.length))
        && !universal && !directlyAllowed) return false;
    if (typeof document !== 'undefined' && document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]')) return false;
    // GNU Emacs: the help character after a prefix describes that prefix.
    if (pending.length && key === 'C-h') {
      event.preventDefault();event.stopImmediatePropagation();
      const prefix=pending.join(' ');clearPending();
      if (typeof window!=='undefined') window.MonadEmacsHelp?.openPrefix?.(prefix);
      else showStatus(`${prefix} · ${prefixBindings(prefix).length} bindings`);
      return true;
    }
    const chord = [...pending, key].join(' ');
    const map = effective();
    if (map.has(chord)) {
      const entry = map.get(chord);
      if (!entry.run || editing && !entry.allowInText) {clearPending();return false;}
      event.preventDefault(); event.stopImmediatePropagation();
      clearPending();remember(chord,entry.command);entry.run();return true;
    }
    if (prefixBindings(chord).some(row=>!editing||row.allowInText)) {
      event.preventDefault();event.stopImmediatePropagation();
      pending.push(key);showPrefix();return true;
    }
    if (pending.length) {
      event.preventDefault();event.stopImmediatePropagation();clearPending();
      remember(chord,'undefined');showStatus(`${chord} is undefined`);return true;
    }
    return false;
  }
  function linkFor(key) {
    const row = describe(key);
    const button = document.createElement('button');
    button.type = 'button'; button.className = 'emacs-key-link';
    button.dataset.key = key;
    button.setAttribute('aria-label', `${key} — ${row.description}`);
    button.textContent = key;
    button.addEventListener('click', event => { event.stopPropagation(); popover(button, key); });
    return button;
  }
  function popover(anchor, key) {
    closePopover();
    const info = describe(key);
    paneAnchor = anchor;
    pane = document.createElement('section');
    pane.className = 'emacs-key-popover'; pane.setAttribute('role', 'dialog');
    pane.setAttribute('aria-label', 'Key binding description');
    const header = document.createElement('div'); header.className = 'emacs-key-popover-header';
    const symbol = document.createElement('kbd'); symbol.textContent = key;
    const close = document.createElement('button'); close.type = 'button'; close.textContent = '×'; close.setAttribute('aria-label', 'Close binding description');
    close.onclick = closePopover;
    header.append(symbol, close);
    const title = document.createElement('strong'); title.textContent = info.command;
    const desc = document.createElement('p'); desc.textContent = info.description;
    const actions = document.createElement('div'); actions.className = 'emacs-key-popover-actions';
    const run = document.createElement('button'); run.textContent = info.run ? 'Run command' : 'Unbound key';
    run.disabled=!info.run;
    run.onclick = () => { closePopover(); if (info.run) info.run(); };
    actions.append(run);
    pane.append(header,title,desc,actions);
    document.body.append(pane);
    const rect = anchor.getBoundingClientRect(), width = pane.offsetWidth;
    pane.style.left = `${Math.max(12,Math.min(rect.left,window.innerWidth-width-12))}px`;
    pane.style.top = `${rect.bottom + 10 + pane.offsetHeight < innerHeight ? rect.bottom+10 : Math.max(12,rect.top-pane.offsetHeight-10)}px`;
    close.focus();
  }
  function closePopover() {
    const anchor=paneAnchor;
    if (pane) pane.remove();
    pane = null; paneAnchor = null;
    if(anchor?.isConnected)anchor.focus({preventScroll:true});
  }
  // Only transform plain prose. Never split markup in code, buttons, links,
  // text input, the existing key inspector, or the source-editing surface.
  function enhance(rootNode) {
    if (!rootNode || !rootNode.ownerDocument) return;
    const doc = rootNode.ownerDocument;
    const walker = doc.createTreeWalker(rootNode, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const parent = node.parentElement;
        if (!parent || !node.data || !/[- ]/.test(node.data)) return NodeFilter.FILTER_SKIP;
        if (parent.closest('a,button,kbd,code,pre,script,style,textarea,input,[contenteditable],.emacs-key-popover,.info-modeline,.info-dialog,.info-minibuffer,.wiki-context-popover')) return NodeFilter.FILTER_SKIP;
        return /(?:C-x |C-v|M-v|M-x|C-h |M-W|S-Tab)/.test(node.data) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      }
    });
    const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
    // kbd is semantic key notation. The entire key is one accessible control.
    for (const keyTag of [...rootNode.querySelectorAll('kbd')]) {
      if(keyTag.closest('button,a,.emacs-key-popover') || keyTag.querySelector('*'))continue;
      const key=keyTag.textContent.trim();
      if(valid(key) && (effective().has(key)||/^(?:C-|M-|S-|A-)/.test(key)))
        keyTag.replaceWith(linkFor(key));
    }
    for (const node of nodes) {
      const text = node.textContent, fragment = doc.createDocumentFragment();
      let position = 0, changed = false;
      for (const match of text.matchAll(KEY_RX)) {
        const key = match[0];
        if (!valid(key) || !(/^(?:C-x|C-v|M-v|M-x|C-h|M-W)/.test(key))) continue;
        fragment.append(doc.createTextNode(text.slice(position, match.index)));
        fragment.append(linkFor(key)); position = match.index + key.length; changed = true;
      }
      if (changed) { fragment.append(doc.createTextNode(text.slice(position))); node.replaceWith(fragment); }
    }
  }
  function refreshButtons() {
    if (typeof document === 'undefined') return;
    for (const button of document.querySelectorAll('.emacs-key-link')) {
      button.setAttribute('aria-label', `${button.dataset.key} — ${describe(button.dataset.key).description}`);
    }
  }
  function install(doc) {
    doc.addEventListener('keydown', event => {
      if (event.key === 'Escape' && pane) {
        event.preventDefault();event.stopImmediatePropagation();closePopover();return;
      }
      handleKey(event);
    }, true);
    doc.addEventListener('pointerdown', event => {
      if (pane && !pane.contains(event.target) && !paneAnchor?.contains(event.target)) closePopover();
    });
    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', () => enhance(doc.body));
    else enhance(doc.body);
  }
  // Baseline navigation is registered here, Info overrides with selected window scroll.
  registerMap('global', [
    {key:'C-v',command:'scroll-up-command',description:'Scroll selected reading window forward.',run:() => window.scrollBy({top:window.innerHeight*.75,behavior:'instant'})},
    {key:'M-v',command:'scroll-down-command',description:'Scroll selected reading window backward.',run:() => window.scrollBy({top:-window.innerHeight*.75,behavior:'instant'})},
    {key:'C-g',command:'keyboard-quit',description:'Cancel the current key sequence or help inspection.',run:()=>{cancelCapture();clearPending();closePopover();}},
  ]);
  return Object.freeze({valid, stripModifiers, splitToken, registerMap, setActive, keymapBindings,
    effectiveBindings,prefixBindings,whereIs,commandInfo,recentKeys,captureSequence,cancelCapture,
    pendingSequence:()=>pending.join(' '),captureActive:()=>Boolean(capture),
    describe,execute,handleKey,normalizeEvent,enhance,linkFor,popover,closePopover,inTextField,
    registerCommands,availableCommands,executeCommand,install});
});
