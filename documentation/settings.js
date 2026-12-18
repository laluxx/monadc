(() => {
  const STORAGE_KEY = "monad.code-line-spacing-adjustment";
  const DEFAULT_ADJUSTMENT = -2;
  const MIN_ADJUSTMENT = -8;
  const MAX_ADJUSTMENT = 8;
  const ADJUSTMENT_STEP = 2;
  const PREFERENCE_PREFIX = "monad.site-preference.";
  const THEME_STORAGE_KEY = "monad-docs-theme";
  const PREFERENCES = [
    {
      id: "theme",
      group: "Paper & reading",
      label: "Page theme",
      description: "Choose the shared color palette for documentation and tools.",
      default: "paper",
      choices: [
        ["paper", "Paper"],
        ["river", "River"],
        ["night", "Night"],
        ["harbor", "Harbor"],
        ["heather", "Heather"],
        ["olive", "Olive"],
        ["slate", "Slate"],
        ["orchard", "Orchard"],
      ],
    },
    {
      id: "reading-width",
      group: "Paper & reading",
      label: "Reading measure",
      description: "Set the maximum width of long-form documentation.",
      default: "standard",
      css: {
        name: "--reading-measure",
        values: { narrow: "44rem", standard: "52rem", wide: "66rem" },
      },
      choices: [["narrow", "Narrow"], ["standard", "Standard"], ["wide", "Wide"]],
    },
    {
      id: "reading-font",
      group: "Paper & reading",
      label: "Reading typeface",
      description: "Change the type family used by explanatory prose.",
      default: "serif",
      css: {
        name: "--reading-font",
        values: {
          serif: '"Iowan Old Style", "Palatino Linotype", "Book Antiqua", Georgia, serif',
          humanist: '"Noto Serif", "Source Serif 4", Georgia, serif',
          sans: '"Noto Sans", "Segoe UI", system-ui, sans-serif',
        },
      },
      choices: [["serif", "Book serif"], ["humanist", "Humanist serif"], ["sans", "Sans serif"]],
    },
    {
      id: "reading-size",
      group: "Paper & reading",
      label: "Reading text size",
      description: "Scale paper text without changing interface labels.",
      default: "standard",
      css: { name: "--reading-size", values: { compact: "15px", standard: "17px", large: "19px" } },
      choices: [["compact", "Compact"], ["standard", "Standard"], ["large", "Large"]],
    },
    {
      id: "paragraph-leading",
      group: "Paper & reading",
      label: "Paragraph leading",
      description: "Choose the vertical rhythm inside prose paragraphs.",
      default: "relaxed",
      css: { name: "--reading-leading", values: { tight: "1.55", relaxed: "1.78", airy: "1.98" } },
      choices: [["tight", "Tight"], ["relaxed", "Relaxed"], ["airy", "Airy"]],
    },
    {
      id: "paragraph-spacing",
      group: "Paper & reading",
      label: "Paragraph spacing",
      description: "Adjust the space separating paragraphs and lists.",
      default: "standard",
      css: { name: "--reading-paragraph-gap", values: { close: "0.65rem", standard: "1rem", open: "1.45rem" } },
      choices: [["close", "Close"], ["standard", "Standard"], ["open", "Open"]],
    },
    {
      id: "ui-density",
      group: "Interface",
      label: "Interface density",
      description: "Use compact or comfortable spacing for repeated controls.",
      default: "comfortable",
      choices: [["comfortable", "Comfortable"], ["compact", "Compact"]],
    },
    {
      id: "ui-scale",
      group: "Interface",
      label: "Interface scale",
      description: "Scale navigation and control text together.",
      default: "standard",
      css: { name: "--interface-scale", values: { small: "0.92", standard: "1", large: "1.1" } },
      choices: [["small", "Small"], ["standard", "Standard"], ["large", "Large"]],
    },
    {
      id: "header-density",
      group: "Interface",
      label: "Header spacing",
      description: "Choose a compact or spacious site header.",
      default: "standard",
      choices: [["compact", "Compact"], ["standard", "Standard"], ["spacious", "Spacious"]],
    },
    {
      id: "keyboard-hints",
      group: "Interface",
      label: "Keyboard hints",
      description: "Show shortcut hints next to actions where available.",
      default: "show",
      choices: [["show", "Show hints"], ["hide", "Hide hints"]],
    },
    {
      id: "focus-ring",
      group: "Interface",
      label: "Focus indicator",
      description: "Set the thickness of keyboard focus outlines.",
      default: "standard",
      css: { name: "--focus-ring-width", values: { subtle: "2px", standard: "3px", strong: "5px" } },
      choices: [["subtle", "Subtle"], ["standard", "Standard"], ["strong", "Strong"]],
    },
    {
      id: "contrast",
      group: "Interface",
      label: "Contrast",
      description: "Increase text and control contrast when needed.",
      default: "standard",
      choices: [["standard", "Standard"], ["high", "High"]],
    },
    {
      id: "toc-side",
      group: "Navigation",
      label: "Contents position",
      description: "Place the table of contents on either side of the reading surface.",
      default: "right",
      choices: [["right", "Right"], ["left", "Left"]],
    },
    {
      id: "toc-stickiness",
      group: "Navigation",
      label: "Contents behavior",
      description: "Keep the table of contents in view or let it scroll with the page.",
      default: "sticky",
      choices: [["sticky", "Stay in view"], ["flow", "Scroll with page"]],
    },
    {
      id: "toc-density",
      group: "Navigation",
      label: "Contents spacing",
      description: "Adjust the vertical space between section links.",
      default: "standard",
      css: { name: "--toc-item-gap", values: { compact: "3px", standard: "7px", relaxed: "12px" } },
      choices: [["compact", "Compact"], ["standard", "Standard"], ["relaxed", "Relaxed"]],
    },
    {
      id: "motion",
      group: "Navigation",
      label: "Motion",
      description: "Use the operating-system preference or force reduced or full motion.",
      default: "system",
      choices: [["system", "System"], ["reduced", "Reduced"], ["full", "Full"]],
    },
    {
      id: "source-open-mode",
      group: "Navigation",
      label: "Source-link opening",
      description: "Open linked source in the companion Source Desk or as a full page.",
      default: "split",
      choices: [["split", "Companion pane"], ["page", "Full page"]],
    },
    {
      id: "source-pane-width",
      group: "Navigation",
      label: "Source Desk width",
      description: "Choose the default width for the companion source pane.",
      default: "wide",
      css: { name: "--preferred-source-pane-width", values: { narrow: "520px", standard: "640px", wide: "760px" } },
      choices: [["narrow", "Narrow"], ["standard", "Standard"], ["wide", "Wide"]],
    },
    {
      id: "code-font",
      group: "Code",
      label: "Code typeface",
      description: "Choose a clear monospace family for source and examples.",
      default: "system",
      css: {
        name: "--code-font-family",
        values: {
          system: "var(--mono)",
          humanist: '"Iosevka", "JetBrains Mono", "SFMono-Regular", monospace',
        },
      },
      choices: [["system", "System monospace"], ["humanist", "Humanist monospace"]],
    },
    {
      id: "code-size",
      group: "Code",
      label: "Code text size",
      description: "Set code text size in examples and interactive code blocks.",
      default: "standard",
      css: { name: "--code-font-size", values: { compact: "11px", standard: "12px", large: "14px" } },
      choices: [["compact", "Compact"], ["standard", "Standard"], ["large", "Large"]],
    },
    {
      id: "tab-width",
      group: "Code",
      label: "Tab width",
      description: "Set how many character cells a tab occupies.",
      default: "2",
      css: { name: "--code-tab-size", values: { "2": "2", "4": "4", "8": "8" } },
      choices: [["2", "2 spaces"], ["4", "4 spaces"], ["8", "8 spaces"]],
    },
    {
      id: "code-wrap",
      group: "Code",
      label: "Long code lines",
      description: "Wrap long code lines or keep them on a horizontal line.",
      default: "scroll",
      choices: [["scroll", "Keep one line"], ["wrap", "Wrap lines"]],
    },
    {
      id: "syntax-palette",
      group: "Code",
      label: "Syntax palette",
      description: "Choose the standard or quieter syntax-highlight colors.",
      default: "standard",
      choices: [["standard", "Standard"], ["quiet", "Quiet"]],
    },
    {
      id: "code-actions",
      group: "Code",
      label: "Code actions",
      description: "Keep copy and edit actions visible or reveal them on hover.",
      default: "hover",
      choices: [["hover", "On hover"], ["always", "Always visible"]],
    },
    {
      id: "editor-size",
      group: "Source Desk",
      label: "Editor text size",
      description: "Set the source buffer's reading size.",
      default: "standard",
      css: { name: "--source-editor-size", values: { compact: "16px", standard: "18px", large: "20px" } },
      choices: [["compact", "Compact"], ["standard", "Standard"], ["large", "Large"]],
    },
    {
      id: "cursor-shape",
      group: "Source Desk",
      label: "Edit cursor",
      description: "Use a block cursor or a narrow insertion bar while editing.",
      default: "block",
      choices: [["block", "Block"], ["line", "Line"]],
    },
    {
      id: "cursor-position",
      group: "Source Desk",
      label: "Cursor position",
      description: "Show or hide the editor's current line and column.",
      default: "show",
      choices: [["show", "Show"], ["hide", "Hide"]],
    },
    {
      id: "file-details",
      group: "Source Desk",
      label: "File details",
      description: "Open file metadata automatically or keep it collapsed.",
      default: "collapsed",
      choices: [["collapsed", "Collapsed"], ["expanded", "Expanded"]],
    },
    {
      id: "directory-density",
      group: "Source Desk",
      label: "Directory listing",
      description: "Choose compact or comfortable rows in directory listings.",
      default: "comfortable",
      choices: [["comfortable", "Comfortable"], ["compact", "Compact"]],
    },
    {
      id: "definition-flash",
      group: "Source Desk",
      label: "Definition arrival",
      description: "Briefly highlight a line after navigating to its definition.",
      default: "on",
      choices: [["on", "Flash line"], ["off", "No flash"]],
    },
  ];
  const preferenceValues = new Map();
  const preferencesById = new Map(PREFERENCES.map((preference) => [preference.id, preference]));
  let storageAvailable = true;
  let hasStoredAdjustment = false;

  function normalizeAdjustment(value) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return DEFAULT_ADJUSTMENT;
    const stepped = Math.round(parsed / ADJUSTMENT_STEP) * ADJUSTMENT_STEP;
    return Math.max(MIN_ADJUSTMENT, Math.min(MAX_ADJUSTMENT, stepped));
  }

  function readAdjustment() {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      hasStoredAdjustment = stored !== null;
      return stored === null ? DEFAULT_ADJUSTMENT : normalizeAdjustment(stored);
    } catch {
      storageAvailable = false;
      return DEFAULT_ADJUSTMENT;
    }
  }

  let adjustment = readAdjustment();

  function applyAdjustment(value) {
    adjustment = normalizeAdjustment(value);
    document.documentElement.style.setProperty(
      "--code-line-height-adjustment",
      `${adjustment}px`,
    );
    window.dispatchEvent(new CustomEvent("monad-settings-change", {
      detail: { codeLineSpacingAdjustment: adjustment },
    }));
    return adjustment;
  }

  function persistAdjustment(value) {
    const normalized = applyAdjustment(value);
    try {
      window.localStorage.setItem(STORAGE_KEY, String(normalized));
      storageAvailable = true;
      hasStoredAdjustment = true;
      return true;
    } catch {
      storageAvailable = false;
      return false;
    }
  }

  function formatAdjustment(value) {
    if (value === 0) return "Default spacing";
    return `${Math.abs(value)} px ${value < 0 ? "tighter" : "looser"}`;
  }

  function readPreference(preference) {
    try {
      const key = preference.id === "theme"
        ? THEME_STORAGE_KEY
        : `${PREFERENCE_PREFIX}${preference.id}`;
      const stored = window.localStorage.getItem(key);
      const value = stored === null ? preference.default : stored;
      return preference.choices.some(([choice]) => choice === value)
        ? value
        : preference.default;
    } catch {
      storageAvailable = false;
      return preference.default;
    }
  }

  function applyPreference(preference, value, { notify = true } = {}) {
    const selected = preference.choices.some(([choice]) => choice === value)
      ? value
      : preference.default;
    preferenceValues.set(preference.id, selected);
    document.documentElement.setAttribute(`data-setting-${preference.id}`, selected);
    if (preference.css) {
      document.documentElement.style.setProperty(
        preference.css.name,
        preference.css.values[selected],
      );
    }
    if (preference.id === "theme" && window.MonadThemes) {
      const current = window.MonadThemes.current?.();
      if (current?.id !== selected) window.MonadThemes.apply(selected);
    }
    if (notify) {
      window.dispatchEvent(new CustomEvent("monad-settings-change", {
        detail: { preference: preference.id, value: selected },
      }));
    }
    return selected;
  }

  function getPreference(id) {
    const preference = preferencesById.get(id);
    if (!preference) return undefined;
    if (id === "theme" && window.MonadThemes) {
      const theme = window.MonadThemes.current?.();
      if (theme?.id) return theme.id;
    }
    return preferenceValues.get(id) || preference.default;
  }

  function setPreference(id, value) {
    const preference = preferencesById.get(id);
    if (!preference || !preference.choices.some(([choice]) => choice === value)) return false;
    if (id === "theme" && window.MonadThemes) {
      window.MonadThemes.apply(value);
      applyPreference(preference, value);
      updatePreferenceControl(preference, value);
      updatePreferenceStatus("Page theme applied and saved when browser storage is available.");
      return true;
    }
    const selected = applyPreference(preference, value);
    try {
      window.localStorage.setItem(`${PREFERENCE_PREFIX}${id}`, selected);
      storageAvailable = true;
      updatePreferenceStatus(`${preference.label} saved in this browser.`);
      updatePreferenceControl(preference, selected);
      return true;
    } catch {
      storageAvailable = false;
      updatePreferenceStatus(`${preference.label} applies now but could not be saved.`);
      updatePreferenceControl(preference, selected);
      return false;
    }
  }

  function prefersReducedMotion() {
    const motion = getPreference("motion");
    return motion === "reduced"
      || (motion === "system"
        && (window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false));
  }

  function preferenceChoices(preference) {
    if (preference.id !== "theme" || !window.MonadThemes?.themes) return preference.choices;
    return window.MonadThemes.themes.map((theme) => [theme.id, theme.label]);
  }

  function updatePreferenceControl(preference, value = getPreference(preference.id)) {
    const control = document.querySelector(`#setting-${preference.id}`);
    if (control) control.value = value;
  }

  function updatePreferenceStatus(message) {
    const status = document.querySelector("#settings-preference-status");
    if (status) status.textContent = message;
  }

  function renderPreferences() {
    const container = document.querySelector("#settings-preference-groups");
    if (!container) return;
    container.replaceChildren();
    const groups = new Map();

    for (const preference of PREFERENCES) {
      let group = groups.get(preference.group);
      if (!group) {
        group = document.createElement("section");
        group.className = "settings-preference-group";
        const title = document.createElement("h3");
        title.textContent = preference.group;
        group.append(title);
        const list = document.createElement("div");
        list.className = "settings-preference-list";
        group.append(list);
        container.append(group);
        groups.set(preference.group, list);
      }

      const row = document.createElement("div");
      row.className = "settings-preference-row";
      const copy = document.createElement("div");
      copy.className = "settings-preference-copy";
      const controlId = `setting-${preference.id}`;
      const label = document.createElement("label");
      label.htmlFor = controlId;
      label.textContent = preference.label;
      const description = document.createElement("p");
      description.id = `${controlId}-description`;
      description.textContent = preference.description;
      copy.append(label, description);

      const select = document.createElement("select");
      select.id = controlId;
      select.dataset.preference = preference.id;
      select.setAttribute("aria-describedby", description.id);
      for (const [value, name] of preferenceChoices(preference)) {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = name;
        select.append(option);
      }
      select.value = getPreference(preference.id);
      select.addEventListener("change", () => {
        setPreference(preference.id, select.value);
      });
      row.append(copy, select);
      groups.get(preference.group).append(row);
    }

    const count = document.querySelector("#settings-preference-count");
    if (count) count.textContent = `${PREFERENCES.length} OPTIONS`;
  }

  function renderCompilerLocations(locations) {
    const status = document.querySelector("#compiler-path-status");
    const output = document.querySelector("#compiler-path-list");
    const missing = document.querySelector("#compiler-path-missing");
    if (!status || !output || !missing) return;
    output.replaceChildren();

    const validLocations = locations.filter(
      (location) => typeof location?.path === "string" && location.path,
    );
    if (!validLocations.length) {
      status.textContent = "No executable found in the checked locations.";
      missing.hidden = false;
      return;
    }

    missing.hidden = true;
    status.textContent = `${validLocations.length} executable location${validLocations.length === 1 ? "" : "s"} found.`;
    const list = document.createElement("dl");
    list.className = "settings-path-list";
    for (const location of validLocations) {
      const row = document.createElement("div");
      const source = document.createElement("dt");
      source.textContent = Array.isArray(location.sources)
        ? location.sources.join(" · ")
        : "Detected executable";
      const value = document.createElement("dd");
      const path = document.createElement("code");
      path.textContent = location.path;
      const copy = document.createElement("button");
      copy.type = "button";
      copy.className = "settings-copy-path";
      copy.dataset.compilerPath = location.path;
      copy.setAttribute("aria-label", `Copy ${location.path}`);
      copy.textContent = "Copy path";
      value.append(path, copy);
      row.append(source, value);
      list.append(row);
    }
    output.append(list);
  }

  async function loadCompilerLocations() {
    const status = document.querySelector("#compiler-path-status");
    const output = document.querySelector("#compiler-path-list");
    if (!status || !output) return;
    try {
      const response = await fetch("/__api/compiler-status", { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const result = await response.json();
      if (!Array.isArray(result.locations)) throw new Error("Unexpected response");
      renderCompilerLocations(result.locations);
    } catch {
      status.textContent = "Could not inspect local executable paths. Open Settings from the local Monad server.";
    }
  }

  function updateSettingsPage(statusText) {
    const slider = document.querySelector("#code-line-spacing");
    if (!slider) return;
    slider.value = String(adjustment);
    const value = document.querySelector("#code-line-spacing-value");
    if (value) value.textContent = formatAdjustment(adjustment);
    const status = document.querySelector("#settings-status");
    if (status) {
      status.textContent = statusText || (storageAvailable
        ? hasStoredAdjustment ? "Saved in this browser." : "Using the default setting."
        : "Storage unavailable; this setting is temporary.");
    }
  }

  for (const preference of PREFERENCES) {
    applyPreference(preference, readPreference(preference), { notify: false });
  }
  applyAdjustment(adjustment);

  window.MonadSettings = Object.freeze({
    preferences: Object.freeze(PREFERENCES.map(({ id, group, label, description }) =>
      Object.freeze({ id, group, label, description }),
    )),
    getCodeLineSpacingAdjustment: () => adjustment,
    getPreference,
    prefersReducedMotion,
    setPreference,
    setCodeLineSpacingAdjustment(value) {
      const saved = persistAdjustment(value);
      updateSettingsPage(saved
        ? "Saved in this browser."
        : "Storage is unavailable; this setting lasts only for this page.");
      return saved;
    },
  });

  document.addEventListener("DOMContentLoaded", () => {
    void loadCompilerLocations();
    renderPreferences();
    const slider = document.querySelector("#code-line-spacing");
    if (slider) {
      updateSettingsPage();
      slider.addEventListener("input", () => {
        const saved = persistAdjustment(slider.value);
        updateSettingsPage(saved
          ? "Saved in this browser."
          : "Storage is unavailable; this setting lasts only for this page.");
      });
      document.querySelector("#reset-code-line-spacing")?.addEventListener("click", () => {
        window.MonadSettings.setCodeLineSpacingAdjustment(DEFAULT_ADJUSTMENT);
      });
    }

    document.querySelector("#compiler-path-list")?.addEventListener("click", async (event) => {
      const button = event.target.closest("button[data-compiler-path]");
      if (!button) return;
      const status = document.querySelector("#compiler-path-status");
      try {
        if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
        await navigator.clipboard.writeText(button.dataset.compilerPath);
        if (status) status.textContent = "Executable path copied.";
      } catch {
        if (status) status.textContent = "Clipboard unavailable; select the path to copy it.";
      }
    });

    window.addEventListener("monad-theme-change", (event) => {
      const themeId = event.detail?.theme || window.MonadThemes?.current?.()?.id;
      if (!themeId || !preferencesById.has("theme")) return;
      preferenceValues.set("theme", themeId);
      document.documentElement.setAttribute("data-setting-theme", themeId);
      updatePreferenceControl(preferencesById.get("theme"), themeId);
    });

    window.addEventListener("storage", (event) => {
      if (event.key === STORAGE_KEY || event.key === null) {
        storageAvailable = true;
        hasStoredAdjustment = event.newValue !== null;
        applyAdjustment(event.newValue === null ? DEFAULT_ADJUSTMENT : event.newValue);
        updateSettingsPage("Updated from another open tab.");
      }
      if (event.key === THEME_STORAGE_KEY && event.newValue) {
        const themePreference = preferencesById.get("theme");
        applyPreference(themePreference, event.newValue);
        updatePreferenceControl(themePreference, event.newValue);
      }
      for (const preference of PREFERENCES) {
        if (event.key === null && preference.id === "theme") continue;
        const key = `${PREFERENCE_PREFIX}${preference.id}`;
        if (event.key !== key && event.key !== null) continue;
        const value = event.key === null
          ? preference.default
          : event.newValue ?? preference.default;
        applyPreference(preference, value);
        updatePreferenceControl(preference, value);
      }
    });
  });
})();
