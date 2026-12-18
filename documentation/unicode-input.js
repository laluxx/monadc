(() => {
  const GLYPHS = [
    ["α", "alpha", "Greek small letter alpha", "Greek"],
    ["β", "beta", "Greek small letter beta", "Greek"],
    ["γ", "gamma", "Greek small letter gamma", "Greek"],
    ["δ", "delta", "Greek small letter delta", "Greek"],
    ["ε", "epsilon", "Greek small letter epsilon", "Greek"],
    ["θ", "theta", "Greek small letter theta", "Greek"],
    ["λ", "lambda", "Greek small letter lamda", "Greek"],
    ["μ", "mu", "Greek small letter mu", "Greek"],
    ["π", "pi", "Greek small letter pi", "Greek"],
    ["ρ", "rho", "Greek small letter rho", "Greek"],
    ["σ", "sigma", "Greek small letter sigma", "Greek"],
    ["τ", "tau", "Greek small letter tau", "Greek"],
    ["φ", "phi", "Greek small letter phi", "Greek"],
    ["ψ", "psi", "Greek small letter psi", "Greek"],
    ["ω", "omega", "Greek small letter omega", "Greek"],
    ["Α", "Alpha", "Greek capital letter alpha", "Greek"],
    ["Β", "Beta", "Greek capital letter beta", "Greek"],
    ["Γ", "Gamma", "Greek capital letter gamma", "Greek"],
    ["Δ", "Delta", "Greek capital letter delta", "Greek"],
    ["Θ", "Theta", "Greek capital letter theta", "Greek"],
    ["Λ", "Lambda", "Greek capital letter lamda", "Greek"],
    ["Π", "Pi", "Greek capital letter pi", "Greek"],
    ["Σ", "Sigma", "Greek capital letter sigma", "Greek"],
    ["Φ", "Phi", "Greek capital letter phi", "Greek"],
    ["Ψ", "Psi", "Greek capital letter psi", "Greek"],
    ["Ω", "Omega", "Greek capital letter omega", "Greek"],
    ["+", "plus", "Plus sign", "Arithmetic"],
    ["−", "minus", "Minus sign", "Arithmetic"],
    ["×", "times", "Multiplication sign", "Arithmetic"],
    ["÷", "divide", "Division sign", "Arithmetic"],
    ["±", "plusminus", "Plus-minus sign", "Arithmetic"],
    ["∓", "minusplus", "Minus-plus sign", "Arithmetic"],
    ["√", "sqrt", "Square root", "Arithmetic"],
    ["∛", "cbrt", "Cube root", "Arithmetic"],
    ["∞", "infinity", "Infinity", "Arithmetic"],
    ["∑", "sum", "N-ary summation", "Calculus"],
    ["∏", "prod", "N-ary product", "Calculus"],
    ["∫", "int", "Integral", "Calculus"],
    ["∬", "iint", "Double integral", "Calculus"],
    ["∂", "partial", "Partial differential", "Calculus"],
    ["∇", "nabla", "Nabla", "Calculus"],
    ["′", "prime", "Prime", "Calculus"],
    ["∀", "forall", "For all", "Logic"],
    ["∃", "exists", "There exists", "Logic"],
    ["∄", "nexists", "There does not exist", "Logic"],
    ["¬", "not", "Not sign", "Logic"],
    ["∧", "land", "Logical and", "Logic"],
    ["∨", "lor", "Logical or", "Logic"],
    ["⊕", "oplus", "Circled plus", "Logic"],
    ["⊗", "otimes", "Circled times", "Logic"],
    ["∈", "in", "Element of", "Sets"],
    ["∉", "notin", "Not an element of", "Sets"],
    ["∋", "ni", "Contains as member", "Sets"],
    ["∅", "emptyset", "Empty set", "Sets"],
    ["∪", "cup", "Union", "Sets"],
    ["∩", "cap", "Intersection", "Sets"],
    ["⊂", "subset", "Subset of", "Sets"],
    ["⊆", "subseteq", "Subset of or equal to", "Sets"],
    ["⊃", "supset", "Superset of", "Sets"],
    ["⊇", "supseteq", "Superset of or equal to", "Sets"],
    ["ℕ", "bbN", "Natural numbers", "Number sets"],
    ["ℤ", "bbZ", "Integers", "Number sets"],
    ["ℚ", "bbQ", "Rational numbers", "Number sets"],
    ["ℝ", "bbR", "Real numbers", "Number sets"],
    ["ℂ", "bbC", "Complex numbers", "Number sets"],
    ["=", "equals", "Equals", "Relations"],
    ["≠", "ne", "Not equal to", "Relations"],
    ["≈", "approx", "Almost equal to", "Relations"],
    ["≃", "simeq", "Asymptotically equivalent to", "Relations"],
    ["≡", "equiv", "Identical to", "Relations"],
    ["<", "lt", "Less than", "Relations"],
    ["≤", "le", "Less than or equal to", "Relations"],
    [">", "gt", "Greater than", "Relations"],
    ["≥", "ge", "Greater than or equal to", "Relations"],
    ["≪", "muchless", "Much less than", "Relations"],
    ["≫", "muchgreater", "Much greater than", "Relations"],
    ["→", "to", "Right arrow", "Arrows"],
    ["←", "left", "Left arrow", "Arrows"],
    ["↔", "leftright", "Left right arrow", "Arrows"],
    ["⇒", "implies", "Rightwards double arrow", "Arrows"],
    ["⇔", "iff", "Left right double arrow", "Arrows"],
    ["↦", "mapsto", "Maps to", "Arrows"],
    ["⟶", "longto", "Long right arrow", "Arrows"],
    ["⟵", "longleft", "Long left arrow", "Arrows"],
    ["∘", "compose", "Function composition", "Operators"],
    ["·", "cdot", "Middle dot", "Operators"],
    ["⋅", "dot", "Dot operator", "Operators"],
    ["⨯", "cross", "Vector or Cartesian product", "Operators"],
    ["⊥", "bot", "Bottom", "Operators"],
    ["⊤", "top", "Top", "Operators"],
    ["⌊", "floor", "Left floor", "Brackets"],
    ["⌋", "rfloor", "Right floor", "Brackets"],
    ["⌈", "ceil", "Left ceiling", "Brackets"],
    ["⌉", "rceil", "Right ceiling", "Brackets"],
    ["⟨", "langle", "Left angle bracket", "Brackets"],
    ["⟩", "rangle", "Right angle bracket", "Brackets"],
    ["…", "ellipsis", "Horizontal ellipsis", "Punctuation"],
    ["ℓ", "ell", "Script small l", "Letters"],
    ["℘", "weierp", "Weierstrass elliptic function", "Letters"],
    ["ℵ", "aleph", "Alef symbol", "Letters"],
    ["ℏ", "hbar", "Planck constant over two pi", "Letters"],
  ].map(([glyph, key, name, category], index) => ({
    id: `glyph-${index}`,
    glyph,
    key,
    name,
    category,
    codepoint: `U+${glyph.codePointAt(0).toString(16).toUpperCase().padStart(4, "0")}`,
    binding: `\\${key}`,
  }));

  const KEYMAP = new Map(GLYPHS.map((item) => [item.key, item.glyph]));
  const STORAGE_KEY = "monad-unicode-keymap-mode";
  const SVG_NS = "http://www.w3.org/2000/svg";
  const dialog = document.createElement("dialog");
  dialog.className = "unicode-dialog";
  dialog.setAttribute("aria-labelledby", "unicode-dialog-title");
  dialog.setAttribute("aria-describedby", "unicode-dialog-description");
  dialog.innerHTML = `
    <div class="unicode-dialog-shell">
      <header class="unicode-dialog-heading">
        <div>
          <p class="eyebrow">LOCAL GLYPH WORKBENCH</p>
          <h2 id="unicode-dialog-title">Glyphs and Unicode</h2>
          <p id="unicode-dialog-description">Search a name, Unicode code point, key binding, or Core declaration. Choose a glyph to insert it.</p>
        </div>
        <button class="unicode-dialog-close" type="button" aria-label="Close glyph search">×</button>
      </header>
      <div class="unicode-dialog-tools">
        <label class="visually-hidden" for="unicode-search-input">Filter names, glyphs, key bindings, and Core declarations</label>
        <input id="unicode-search-input" type="search" autocomplete="off" spellcheck="false" placeholder="Filter names…">
        <label class="unicode-keymap-mode-label" for="unicode-keymap-mode">Keymap</label>
        <select id="unicode-keymap-mode" aria-label="Mathematical keymap mode">
          <option value="auto">Auto</option>
          <option value="on">Always on</option>
          <option value="off">Off</option>
        </select>
      </div>
      <p class="unicode-keymap-hint" id="unicode-keymap-hint">Type <kbd>\\alpha</kbd> then <kbd>Space</kbd> to insert <span>α</span>. Auto mode enables this in Monad source and Core search.</p>
      <div class="unicode-tab-list" role="tablist" aria-label="Glyph search views">
        <button type="button" role="tab" id="unicode-tab-keyboard" aria-selected="true" aria-controls="unicode-panel-keyboard" data-unicode-tab="keyboard">Glyph keyboard</button>
        <button type="button" role="tab" id="unicode-tab-bindings" aria-selected="false" aria-controls="unicode-panel-bindings" data-unicode-tab="bindings">Keybindings</button>
        <button type="button" role="tab" id="unicode-tab-characters" aria-selected="false" aria-controls="unicode-panel-characters" data-unicode-tab="characters">Unicode</button>
        <button type="button" role="tab" id="unicode-tab-core" aria-selected="false" aria-controls="unicode-panel-core" data-unicode-tab="core">Core</button>
      </div>
      <section class="unicode-panel" id="unicode-panel-keyboard" role="tabpanel" aria-labelledby="unicode-tab-keyboard" data-unicode-panel="keyboard">
        <p class="unicode-panel-note">Each name is connected to its insertable glyph. Click a name or key; type a name to filter both.</p>
        <div class="unicode-board-stage" id="unicode-board-stage">
          <svg class="unicode-board-wires" id="unicode-board-wires" aria-hidden="true"></svg>
          <div class="unicode-name-rail unicode-name-rail--top" id="unicode-name-top"></div>
          <div class="unicode-board-row">
            <div class="unicode-name-rail unicode-name-rail--side" id="unicode-name-left"></div>
            <div class="unicode-keyboard-center">
              <div class="unicode-keyboard-grid" id="unicode-keyboard-grid"></div>
            </div>
            <div class="unicode-name-rail unicode-name-rail--side" id="unicode-name-right"></div>
          </div>
          <div class="unicode-name-rail unicode-name-rail--bottom" id="unicode-name-bottom"></div>
        </div>
        <p class="unicode-search-status" id="unicode-keyboard-status" role="status" aria-live="polite"></p>
      </section>
      <section class="unicode-panel" id="unicode-panel-bindings" role="tabpanel" aria-labelledby="unicode-tab-bindings" data-unicode-panel="bindings" hidden>
        <p class="unicode-panel-note">Search a glyph name, Unicode character, or sequence. The leader <kbd>\\\\</kbd> is followed by the name and a delimiter.</p>
        <ol class="unicode-result-list" id="unicode-binding-results" aria-label="Matching mathematical keybindings"></ol>
      </section>
      <section class="unicode-panel" id="unicode-panel-characters" role="tabpanel" aria-labelledby="unicode-tab-characters" data-unicode-panel="characters" hidden>
        <p class="unicode-panel-note">Names follow this Python runtime’s Unicode Character Database. Enter <code>U+1F642</code> to address any Unicode scalar value directly, including unassigned values.</p>
        <ol class="unicode-result-list" id="unicode-character-results" aria-label="Unicode character search results"></ol>
      </section>
      <section class="unicode-panel" id="unicode-panel-core" role="tabpanel" aria-labelledby="unicode-tab-core" data-unicode-panel="core" hidden>
        <p class="unicode-panel-note">Search declaration names, signatures, and paths. Enter a complete signature in Core search for structural matching.</p>
        <button class="unicode-core-type-search" id="unicode-core-type-search" type="button">Search this as a Core type</button>
        <ol class="unicode-result-list" id="unicode-core-results" aria-label="Matching Core declarations"></ol>
      </section>
      <footer class="unicode-dialog-footer">
        <span><kbd>Esc</kbd> Close</span>
        <span><kbd>Enter</kbd> Insert selected glyph</span>
        <span id="unicode-target-note">No insertion target</span>
      </footer>
    </div>`;
  document.body.append(dialog);

  const searchInput = dialog.querySelector("#unicode-search-input");
  const modeSelect = dialog.querySelector("#unicode-keymap-mode");
  const keymapHint = dialog.querySelector("#unicode-keymap-hint");
  const targetNote = dialog.querySelector("#unicode-target-note");
  const keyboardStatus = dialog.querySelector("#unicode-keyboard-status");
  const stage = dialog.querySelector("#unicode-board-stage");
  const wires = dialog.querySelector("#unicode-board-wires");
  const keyboardGrid = dialog.querySelector("#unicode-keyboard-grid");
  const nameRails = [
    dialog.querySelector("#unicode-name-top"),
    dialog.querySelector("#unicode-name-left"),
    dialog.querySelector("#unicode-name-right"),
    dialog.querySelector("#unicode-name-bottom"),
  ];
  const bindingResults = dialog.querySelector("#unicode-binding-results");
  const characterResults = dialog.querySelector("#unicode-character-results");
  const coreResults = dialog.querySelector("#unicode-core-results");
  const tabButtons = [...dialog.querySelectorAll("[data-unicode-tab]")];
  const panels = [...dialog.querySelectorAll("[data-unicode-panel]")];
  const inputs = new Set();
  const inputHandlers = new WeakMap();
  const pendingSequences = new WeakMap();
  const insertionHandlers = new WeakMap();
  let activeInput = null;
  let opener = null;
  let dialogCloseHandler = null;
  let activeTab = "keyboard";
  let pendingParentOpen = false;
  let unicodeTimer = 0;
  let coreTimer = 0;
  let unicodeController = null;
  let coreController = null;
  let unicodeQuery = "";
  let coreQuery = "";
  let visibleGlyphs = [];

  function currentMode() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return ["auto", "on", "off"].includes(saved) ? saved : "auto";
    } catch {
      return "auto";
    }
  }

  function setMode(mode) {
    const normalized = ["auto", "on", "off"].includes(mode) ? mode : "auto";
    modeSelect.value = normalized;
    try {
      localStorage.setItem(STORAGE_KEY, normalized);
    } catch {
      // The current page still uses the selected mode for this session.
    }
    updateKeymapHint();
    for (const input of inputs) {
      if (normalized === "off" && pendingSequences.has(input)) flushPending(input);
    }
  }

  function keymapEnabled(input) {
    if (!input || input.disabled || input.readOnly) return false;
    const mode = currentMode();
    if (mode === "off") return false;
    if (mode === "on") return true;
    return input.dataset.unicodeInput === "core"
      || (input.dataset.unicodeInput === "source" && input.dataset.unicodeContext === "monad");
  }

  function updateKeymapHint() {
    const mode = currentMode();
    const active = mode === "on" || (mode === "auto" && [...inputs].some(keymapEnabled));
    keymapHint.dataset.enabled = String(active);
    keymapHint.querySelector("span").textContent = active ? "α" : "off";
    targetNote.textContent = activeInput
      ? `Target: ${activeInput.id || activeInput.getAttribute("aria-label") || "text field"}`
      : "No insertion target";
  }

  function detachInput(input) {
    const handlers = inputHandlers.get(input);
    if (!handlers) return;
    if (pendingSequences.has(input)) flushPending(input);
    input.removeEventListener("focus", handlers.focus);
    input.removeEventListener("keydown", handlers.keydown);
    input.removeEventListener("blur", handlers.blur);
    inputHandlers.delete(input);
    inputs.delete(input);
    if (activeInput === input) activeInput = null;
    updateKeymapHint();
  }

  function attachInput(input, options = {}) {
    if (!input || typeof input.addEventListener !== "function") return () => {};
    if (options.kind && !input.dataset.unicodeInput) input.dataset.unicodeInput = options.kind;
    if (options.context) input.dataset.unicodeContext = options.context;
    if (!inputHandlers.has(input)) {
      const handlers = {
        focus: () => {
          activeInput = input;
          updateKeymapHint();
        },
        keydown: handleInputKeydown,
        blur: () => {
          if (pendingSequences.has(input)) flushPending(input);
        },
      };
      input.addEventListener("focus", handlers.focus);
      input.addEventListener("keydown", handlers.keydown);
      input.addEventListener("blur", handlers.blur);
      inputHandlers.set(input, handlers);
      inputs.add(input);
    }
    updateKeymapHint();
    return () => detachInput(input);
  }

  function setSourceContext(input, context) {
    if (!input) return;
    attachInput(input, { kind: "source", context });
  }

  function insertText(input, text, start, end) {
    if (!input || input.disabled || input.readOnly || typeof input.setRangeText !== "function") {
      return false;
    }
    const from = Number.isInteger(start) ? start : input.selectionStart;
    const to = Number.isInteger(end) ? end : input.selectionEnd;
    input.focus({ preventScroll: true });
    const customInsertion = insertionHandlers.get(input);
    if (customInsertion) return customInsertion(text, from, to) !== false;
    input.setRangeText(text, from, to, "end");
    input.dispatchEvent(new Event("input", { bubbles: true }));
    return true;
  }

  function setInsertionHandler(input, handler) {
    if (!input || typeof input.addEventListener !== "function") return () => {};
    if (typeof handler !== "function") {
      insertionHandlers.delete(input);
      return () => {};
    }
    insertionHandlers.set(input, handler);
    return () => {
      if (insertionHandlers.get(input) === handler) insertionHandlers.delete(input);
    };
  }

  function pendingText(state) {
    return `\\${state.text}`;
  }

  function flushPending(input, suffix = "") {
    const state = pendingSequences.get(input);
    if (!state) return false;
    pendingSequences.delete(input);
    const text = pendingText(state) + suffix;
    insertText(input, text, state.start, state.end);
    keyboardStatus.textContent = `Inserted literal ${text}.`;
    return true;
  }

  function commitPending(input, delimiter = "") {
    const state = pendingSequences.get(input);
    if (!state) return false;
    pendingSequences.delete(input);
    const glyph = KEYMAP.get(state.text);
    const insertion = `${glyph || pendingText(state)}${delimiter}`;
    insertText(input, insertion, state.start, state.end);
    keyboardStatus.textContent = glyph
      ? `Inserted ${glyph}, ${GLYPHS.find((item) => item.glyph === glyph)?.name || "Unicode glyph"}.`
      : `No keybinding for ${pendingText(state)}; inserted it literally.`;
    return true;
  }

  function handleInputKeydown(event) {
    const input = event.currentTarget;
    if (event.isComposing || event.keyCode === 229) return;
    let state = pendingSequences.get(input);

    if (!state) {
      if (event.key !== "\\" || !keymapEnabled(input)) return;
      event.preventDefault();
      state = {
        start: input.selectionStart,
        end: input.selectionEnd,
        text: "",
      };
      pendingSequences.set(input, state);
      keyboardStatus.textContent = "Keymap leader · type a name such as alpha, then Space.";
      return;
    }

    if (event.key === "Escape") {
      event.preventDefault();
      pendingSequences.delete(input);
      keyboardStatus.textContent = "Keymap sequence cancelled.";
      return;
    }
    if (event.key === "Backspace") {
      event.preventDefault();
      state.text = state.text.slice(0, -1);
      keyboardStatus.textContent = state.text
        ? `Keymap sequence: \\${state.text}`
        : "Keymap leader · type a name such as alpha, then Space.";
      if (!state.text) pendingSequences.set(input, state);
      return;
    }
    if (event.ctrlKey || event.metaKey || event.altKey) {
      flushPending(input);
      return;
    }
    if (/^[A-Za-z0-9]$/.test(event.key)) {
      event.preventDefault();
      state.text += event.key;
      keyboardStatus.textContent = `Keymap sequence: \\${state.text}`;
      return;
    }
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      const isTextArea = input instanceof HTMLTextAreaElement;
      const delimiter = event.key === "Enter"
        ? (isTextArea ? "\n" : "")
        : " ";
      commitPending(input, delimiter);
      if (event.key === "Enter" && !isTextArea) input.form?.requestSubmit();
      return;
    }
    if (event.key.length === 1) {
      event.preventDefault();
      commitPending(input, event.key);
      return;
    }
    flushPending(input);
  }

  function mappingMatches(item, rawQuery) {
    const query = rawQuery.trim().toLocaleLowerCase().replace(/^\\+/, "");
    if (!query) return true;
    const searchable = `${item.glyph} ${item.key} ${item.name} ${item.category} ${item.codepoint}`.toLocaleLowerCase();
    return query.split(/\s+/).every((term) => searchable.includes(term));
  }

  function createGlyphButton(item, className, label) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = className;
    button.dataset.glyphId = item.id;
    button.setAttribute("aria-label", label || `Insert ${item.glyph}, ${item.name}, with ${item.binding}`);
    button.title = `${item.name} · ${item.binding} · ${item.codepoint}`;
    button.addEventListener("click", () => insertGlyph(item.glyph));
    button.addEventListener("pointerenter", () => highlightMapping(item.id, true));
    button.addEventListener("pointerleave", () => highlightMapping(item.id, false));
    button.addEventListener("focus", () => highlightMapping(item.id, true));
    button.addEventListener("blur", () => highlightMapping(item.id, false));
    return button;
  }

  function highlightMapping(id, highlight) {
    dialog.querySelectorAll(`[data-glyph-id="${id}"]`).forEach((element) => {
      element.classList.toggle("is-linked", highlight);
    });
    wires.querySelectorAll(`[data-glyph-id="${id}"]`).forEach((element) => {
      element.classList.toggle("is-linked", highlight);
    });
  }

  function renderBoard() {
    visibleGlyphs = GLYPHS.filter((item) => mappingMatches(item, searchInput.value));
    keyboardGrid.replaceChildren();
    for (const rail of nameRails) rail.replaceChildren();
    wires.replaceChildren();

    visibleGlyphs.forEach((item, index) => {
      const key = createGlyphButton(item, "unicode-glyph-key");
      const glyph = document.createElement("span");
      glyph.className = "unicode-glyph-character";
      glyph.textContent = item.glyph;
      const binding = document.createElement("code");
      binding.className = "unicode-glyph-binding";
      binding.textContent = item.binding;
      key.append(glyph, binding);
      key.dataset.category = item.category.toLocaleLowerCase().replaceAll(" ", "-");
      keyboardGrid.append(key);

      const label = createGlyphButton(item, "unicode-name-label", item.name);
      label.textContent = item.name;
      label.dataset.glyphId = item.id;
      nameRails[index % nameRails.length].append(label);
    });
    keyboardStatus.textContent = `${visibleGlyphs.length} mathematical glyph key${visibleGlyphs.length === 1 ? "" : "s"} · filter by name, binding, or code point.`;
    window.requestAnimationFrame(drawWires);
  }

  function drawWires() {
    const bounds = stage.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    wires.setAttribute("viewBox", `0 0 ${bounds.width} ${bounds.height}`);
    wires.setAttribute("width", String(bounds.width));
    wires.setAttribute("height", String(bounds.height));
    wires.replaceChildren();

    for (const item of visibleGlyphs) {
      const key = keyboardGrid.querySelector(`[data-glyph-id="${item.id}"]`);
      const label = dialog.querySelector(`.unicode-name-label[data-glyph-id="${item.id}"]`);
      if (!key || !label) continue;
      const keyBounds = key.getBoundingClientRect();
      const labelBounds = label.getBoundingClientRect();
      const x1 = keyBounds.left + keyBounds.width / 2 - bounds.left;
      const y1 = keyBounds.top + keyBounds.height / 2 - bounds.top;
      const x2 = labelBounds.left + labelBounds.width / 2 - bounds.left;
      const y2 = labelBounds.top + labelBounds.height / 2 - bounds.top;
      const path = document.createElementNS(SVG_NS, "path");
      const bend = (x2 - x1) * 0.38;
      path.setAttribute("d", `M ${x1} ${y1} C ${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`);
      path.setAttribute("class", `unicode-wire unicode-wire--${item.category.toLocaleLowerCase().replaceAll(" ", "-")}`);
      path.dataset.glyphId = item.id;
      wires.append(path);
    }
  }

  function renderKeybindings() {
    bindingResults.replaceChildren();
    const matches = GLYPHS.filter((item) => mappingMatches(item, searchInput.value));
    for (const item of matches) {
      const row = document.createElement("li");
      row.className = "unicode-binding-result";
      const insert = createGlyphButton(item, "unicode-result-insert");
      insert.textContent = item.glyph;
      const details = document.createElement("span");
      details.className = "unicode-result-details";
      const name = document.createElement("strong");
      name.textContent = item.name;
      const sequence = document.createElement("code");
      sequence.textContent = `${item.binding} + Space`;
      const category = document.createElement("small");
      category.textContent = `${item.category} · ${item.codepoint}`;
      details.append(name, sequence, category);
      row.append(insert, details);
      bindingResults.append(row);
    }
    if (!matches.length) appendEmpty(bindingResults, "No mathematical keybindings match this filter.");
  }

  function appendEmpty(list, text) {
    const item = document.createElement("li");
    item.className = "unicode-empty-result";
    item.textContent = text;
    list.append(item);
  }

  function renderUnicodeResults(payload) {
    characterResults.replaceChildren();
    const results = Array.isArray(payload.results) ? payload.results : [];
    for (const result of results) {
      const row = document.createElement("li");
      row.className = "unicode-binding-result";
      const insert = document.createElement("button");
      insert.type = "button";
      insert.className = "unicode-result-insert";
      insert.textContent = result.character;
      insert.setAttribute("aria-label", `Insert ${result.name}, ${result.codepoint}`);
      insert.addEventListener("click", () => insertGlyph(result.character));
      const details = document.createElement("span");
      details.className = "unicode-result-details";
      const name = document.createElement("strong");
      name.textContent = result.name;
      const codepoint = document.createElement("code");
      codepoint.textContent = `${result.codepoint} · ${result.category}${result.assigned ? "" : " · unassigned"}`;
      details.append(name, codepoint);
      row.append(insert, details);
      characterResults.append(row);
    }
    if (!results.length) appendEmpty(characterResults, "No named Unicode characters match. Try a longer name or a U+ code point.");
    dialog.querySelector("#unicode-panel-characters .unicode-panel-note").textContent =
      `Names follow Unicode ${payload.version || "for this runtime"}. Enter U+1F642 to address any Unicode scalar value directly, including unassigned values.`;
  }

  function renderCoreResults(payload) {
    coreResults.replaceChildren();
    const results = Array.isArray(payload.results) ? payload.results : [];
    for (const result of results) {
      const row = document.createElement("li");
      row.className = "unicode-core-result";
      const link = document.createElement("a");
      const params = new URLSearchParams({
        path: result.path,
        line: String(result.line),
        mode: "read",
      });
      link.href = `editor.html?${params.toString()}#source`;
      const title = document.createElement("strong");
      title.textContent = result.name;
      const signature = document.createElement("code");
      signature.textContent = result.signature || result.kind;
      const location = document.createElement("small");
      location.textContent = `${result.path}:${result.line}`;
      link.append(title, signature, location);
      row.append(link);
      coreResults.append(row);
    }
    if (!results.length) appendEmpty(coreResults, "No Core declarations match this name, glyph, signature text, or path.");
  }

  function requestUnicodeSearch(query) {
    window.clearTimeout(unicodeTimer);
    unicodeController?.abort();
    unicodeQuery = query.trim();
    if (!unicodeQuery) {
      characterResults.replaceChildren();
      appendEmpty(characterResults, "Search a character name, glyph, or U+ code point.");
      return;
    }
    characterResults.replaceChildren();
    appendEmpty(characterResults, "Searching Unicode character names…");
    unicodeTimer = window.setTimeout(async () => {
      unicodeController = new AbortController();
      try {
        const response = await fetch(`/__api/unicode-search?q=${encodeURIComponent(unicodeQuery)}`, {
          cache: "no-store",
          signal: unicodeController.signal,
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || `Unicode search failed (${response.status}).`);
        if (unicodeQuery === searchInput.value.trim()) renderUnicodeResults(payload);
      } catch (error) {
        if (error.name === "AbortError") return;
        characterResults.replaceChildren();
        appendEmpty(characterResults, error.message || "Unicode search failed.");
      }
    }, 100);
  }

  function requestCoreSearch(query) {
    window.clearTimeout(coreTimer);
    coreController?.abort();
    coreQuery = query.trim();
    if (!coreQuery) {
      coreResults.replaceChildren();
      appendEmpty(coreResults, "Search a Core declaration name, signature text, or source path.");
      return;
    }
    coreResults.replaceChildren();
    appendEmpty(coreResults, "Searching Core declarations…");
    coreTimer = window.setTimeout(async () => {
      coreController = new AbortController();
      try {
        const response = await fetch(`/__api/core-symbol-search?q=${encodeURIComponent(coreQuery)}`, {
          cache: "no-store",
          signal: coreController.signal,
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || `Core search failed (${response.status}).`);
        if (coreQuery === searchInput.value.trim()) renderCoreResults(payload);
      } catch (error) {
        if (error.name === "AbortError") return;
        coreResults.replaceChildren();
        appendEmpty(coreResults, error.message || "Core search failed.");
      }
    }, 100);
  }

  function activateTab(tab) {
    activeTab = tab;
    for (const button of tabButtons) {
      const selected = button.dataset.unicodeTab === tab;
      button.setAttribute("aria-selected", String(selected));
      button.tabIndex = selected ? 0 : -1;
    }
    for (const panel of panels) panel.hidden = panel.dataset.unicodePanel !== tab;
    if (tab === "keyboard") renderBoard();
    if (tab === "bindings") renderKeybindings();
    if (tab === "characters") requestUnicodeSearch(searchInput.value);
    if (tab === "core") requestCoreSearch(searchInput.value);
  }

  function insertGlyph(glyph) {
    if (activeInput && insertText(activeInput, glyph)) {
      dialog.close();
      activeInput.focus({ preventScroll: true });
      keyboardStatus.textContent = `Inserted ${glyph}.`;
      return;
    }
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(glyph).then(
        () => { keyboardStatus.textContent = `Copied ${glyph}; focus an editable field to insert it directly.`; },
        () => { keyboardStatus.textContent = `Glyph ${glyph} is not insertable because the current target is read-only.`; },
      );
      return;
    }
    keyboardStatus.textContent = `Glyph ${glyph} is not insertable because the current target is read-only.`;
  }

  function open(input, source, options = {}) {
    dialogCloseHandler = typeof options.onClose === "function" ? options.onClose : null;
    if (input) attachInput(input);
    activeInput = input || activeInput;
    opener = source || input || document.activeElement;
    searchInput.value = "";
    modeSelect.value = currentMode();
    updateKeymapHint();
    activateTab("keyboard");
    if (window.parent !== window) {
      pendingParentOpen = true;
      dialog.dataset.glyphWorkbenchPending = "true";
      window.parent.postMessage(
        { type: "monad-docs-open-glyph-workbench", targetId: input?.id || "" },
        window.location.origin,
      );
      return;
    }
    showDialog(options.promoted === true);
  }

  function showDialog(promoted) {
    pendingParentOpen = false;
    delete dialog.dataset.glyphWorkbenchPending;
    dialog.classList.toggle("unicode-dialog--promoted", promoted);
    if (!dialog.open) dialog.showModal();
    searchInput.focus({ preventScroll: true });
  }

  document.querySelectorAll("[data-unicode-input]").forEach((input) => attachInput(input));

  document.querySelectorAll("[data-unicode-open]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.unicodeOpen);
      open(input, button);
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.altKey && !event.ctrlKey && !event.metaKey && event.key.toLowerCase() === "k" && !dialog.open) {
      event.preventDefault();
      event.stopPropagation();
      const input = event.target.matches?.("[data-unicode-input]") ? event.target : activeInput;
      open(input, event.target);
    }
  }, true);

  dialog.querySelector(".unicode-dialog-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    const wasPromoted = dialog.classList.contains("unicode-dialog--promoted");
    dialog.classList.remove("unicode-dialog--promoted");
    if (opener?.isConnected && !opener.disabled) opener.focus({ preventScroll: true });
    const closeHandler = dialogCloseHandler;
    dialogCloseHandler = null;
    closeHandler?.();
    if (wasPromoted && window.parent !== window) {
      window.parent.postMessage(
        { type: "monad-docs-close-glyph-workbench" },
        window.location.origin,
      );
    }
  });
  window.addEventListener("message", (event) => {
    if (event.origin !== window.location.origin || event.source !== window.parent) return;
    if (event.data?.type === "monad-docs-show-glyph-workbench" && pendingParentOpen) {
      showDialog(true);
    } else if (event.data?.type === "monad-docs-close-glyph-workbench") {
      pendingParentOpen = false;
      delete dialog.dataset.glyphWorkbenchPending;
      if (dialog.open) dialog.close();
    }
  });
  modeSelect.addEventListener("change", () => setMode(modeSelect.value));
  tabButtons.forEach((button) => {
    button.addEventListener("click", () => activateTab(button.dataset.unicodeTab));
  });
  dialog.querySelector(".unicode-tab-list").addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    const index = tabButtons.indexOf(event.target);
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const next = tabButtons[(index + delta + tabButtons.length) % tabButtons.length];
    next.focus();
    activateTab(next.dataset.unicodeTab);
  });
  searchInput.addEventListener("input", () => {
    renderBoard();
    renderKeybindings();
    if (activeTab === "characters") requestUnicodeSearch(searchInput.value);
    if (activeTab === "core") requestCoreSearch(searchInput.value);
  });
  searchInput.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      const first = dialog.querySelector(`[data-unicode-panel="${activeTab}"] .unicode-glyph-key, [data-unicode-panel="${activeTab}"] .unicode-result-insert, [data-unicode-panel="${activeTab}"] .unicode-core-result a`);
      if (first) {
        event.preventDefault();
        first.focus();
      }
    } else if (event.key === "Enter" && activeTab === "keyboard" && visibleGlyphs.length === 1) {
      event.preventDefault();
      insertGlyph(visibleGlyphs[0].glyph);
    }
  });
  dialog.querySelector("#unicode-core-type-search").addEventListener("click", () => {
    const coreInput = document.querySelector("#core-search-query");
    if (coreInput) {
      coreInput.value = searchInput.value;
      dialog.close();
      coreInput.form?.requestSubmit();
    } else {
      window.location.assign(`/documentation/core.html?q=${encodeURIComponent(searchInput.value)}#core-search`);
    }
  });
  window.addEventListener("resize", () => {
    if (dialog.open && activeTab === "keyboard") window.requestAnimationFrame(drawWires);
  });
  if ("ResizeObserver" in window) {
    new ResizeObserver(() => {
      if (dialog.open && activeTab === "keyboard") window.requestAnimationFrame(drawWires);
    }).observe(stage);
  }

  function registerGlyphs(entries) {
    if (!Array.isArray(entries)) return 0;
    let registered = 0;
    for (const entry of entries) {
      if (!entry || typeof entry !== "object") continue;
      const glyph = String(entry.glyph || "");
      const key = String(entry.key || "");
      const name = String(entry.name || "").trim();
      if (!glyph || !name || !/^[A-Za-z][A-Za-z0-9]*$/.test(key) || KEYMAP.has(key)) continue;
      const codepoint = `U+${glyph.codePointAt(0).toString(16).toUpperCase().padStart(4, "0")}`;
      const mapping = {
        id: `glyph-${GLYPHS.length}`,
        glyph,
        key,
        name,
        category: String(entry.category || "Custom"),
        codepoint,
        binding: `\\${key}`,
      };
      GLYPHS.push(mapping);
      KEYMAP.set(key, glyph);
      registered += 1;
    }
    if (registered) {
      renderBoard();
      renderKeybindings();
    }
    return registered;
  }

  setMode(currentMode());
  renderBoard();
  renderKeybindings();
  characterResults.replaceChildren();
  appendEmpty(characterResults, "Search a character name, glyph, or U+ code point.");
  coreResults.replaceChildren();
  appendEmpty(coreResults, "Search a Core declaration name, signature text, or source path.");

  window.MonadUnicode = Object.freeze({
    attach: attachInput,
    registerGlyphs,
    setSourceContext,
    setInsertionHandler,
    hasPendingSequence: (input) => pendingSequences.has(input),
    isKeymapEnabled: keymapEnabled,
    open,
    glyphs: () => GLYPHS.map((item) => ({ ...item })),
  });
})();
