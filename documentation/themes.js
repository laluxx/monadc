(() => {
  const STORAGE_KEY = "monad-docs-theme";

  /*
   * Palettes were authored in OKLCH (perceptually uniform lightness/chroma/hue),
   * gamut-clamped to sRGB hex, and checked against WCAG 2.x contrast and APCA Lc.
   * Semantic roles are unchanged across themes, so components never need to know
   * which theme is active:
   *   --paper / --paper-raised   page and raised surfaces
   *   --ink / --muted            primary and quiet text
   *   --pine / --pine-deep       primary accent and its stronger variant
   *   --clay / --clay-light      secondary accent and its tint
   *   --mint                     accent-tinted fill (pair with --pine-deep text)
   */
  const themes = [
    {
      id: "paper",
      label: "Pine & Paper",
      detail: "Warm parchment · original Monad guide",
      colorScheme: "light",
      swatches: ["#f3f0e8", "#28483a", "#bd5738"],
      variables: {
        "--paper": "#f3f0e8",
        "--paper-raised": "#faf8f2",
        "--ink": "#202721",
        "--muted": "#69716a",
        "--line": "#d9d8cd",
        "--pine": "#28483a",
        "--pine-deep": "#1a352a",
        "--mint": "#c8dfc8",
        "--clay": "#bd5738",
        "--clay-light": "#f1e2d9",
        "--surface-hover": "#e9ece3",
        "--surface-card": "#e9ede4",
        "--surface-soft": "#edf0e9",
        "--surface-token": "#e7e6dc",
        "--input-surface": "#f3f0e8",
        "--text-secondary": "#535d54",
        "--text-soft": "#788176",
        "--line-soft": "#e5e3d9",
        "--caution-surface": "#f7eee7",
        "--caution-border": "#dfc2b2",
      },
    },
    {
      id: "river",
      label: "River Stone",
      detail: "Cool mineral paper · blue-green ink",
      colorScheme: "light",
      swatches: ["#edf3f2", "#3b6571", "#ba6446"],
      variables: {
        "--paper": "#edf3f2",
        "--paper-raised": "#f9fbfa",
        "--ink": "#1f2d2f",
        "--muted": "#647578",
        "--line": "#d2dddc",
        "--pine": "#3b6571",
        "--pine-deep": "#24454e",
        "--mint": "#c5e1dc",
        "--clay": "#ba6446",
        "--clay-light": "#f2e1d8",
        "--surface-hover": "#e0ece9",
        "--surface-card": "#e1eeea",
        "--surface-soft": "#e8f0ef",
        "--surface-token": "#e2eaea",
        "--input-surface": "#edf3f2",
        "--text-secondary": "#435657",
        "--text-soft": "#66797a",
        "--line-soft": "#d7e0de",
        "--caution-surface": "#f1e7dc",
        "--caution-border": "#dfc9b8",
      },
    },
    {
      id: "night",
      label: "Night Garden",
      detail: "Low-glare forest · soft clay highlights",
      colorScheme: "dark",
      swatches: ["#111915", "#a5c7a7", "#f0a580"],
      variables: {
        "--paper": "#111915",
        "--paper-raised": "#1a241e",
        "--ink": "#e5eee6",
        "--muted": "#a5b1a6",
        "--line": "#35443a",
        "--pine": "#a5c7a7",
        "--pine-deep": "#d7e9d4",
        "--mint": "#294737",
        "--clay": "#f0a580",
        "--clay-light": "#4b342b",
        "--surface-hover": "#24362c",
        "--surface-card": "#202e26",
        "--surface-soft": "#22312a",
        "--surface-token": "#29392f",
        "--input-surface": "#151e19",
        "--text-secondary": "#c2d0c4",
        "--text-soft": "#a4b3a7",
        "--line-soft": "#34443a",
        "--caution-surface": "#382b25",
        "--caution-border": "#5b4136",
      },
    },
  ];

  const DEFAULT_ID = "paper";
  const SYSTEM_DARK_ID = "night";

  function ensureMeta(name) {
    let meta = document.querySelector(`meta[name="${name}"]`);
    if (!meta) {
      meta = document.createElement("meta");
      meta.name = name;
      document.head.appendChild(meta);
    }
    return meta;
  }

  function apply(themeId, options = {}) {
    const theme = themes.find((candidate) => candidate.id === themeId);
    if (!theme) return false;

    const root = document.documentElement;
    root.dataset.theme = theme.id;
    root.dataset.contrast = theme.contrast || "standard";
    root.style.colorScheme = theme.colorScheme;
    // Keep native UI (scrollbars, form controls) and browser chrome in step.
    ensureMeta("color-scheme").setAttribute("content", theme.colorScheme);
    ensureMeta("theme-color").setAttribute("content", theme.variables["--paper"]);
    for (const [name, value] of Object.entries(theme.variables)) {
      root.style.setProperty(name, value);
    }

    if (options.persist !== false) {
      try {
        window.localStorage.setItem(STORAGE_KEY, theme.id);
      } catch {
        // Theme remains active for this page when storage is unavailable.
      }
    }
    window.dispatchEvent(new CustomEvent("monad-theme-change", {
      detail: { theme: theme.id, broadcast: options.broadcast !== false },
    }));
    return true;
  }

  function current() {
    return themes.find((theme) => theme.id === document.documentElement.dataset.theme) || themes[0];
  }

  function readSaved() {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      return saved && themes.some((theme) => theme.id === saved) ? saved : null;
    } catch {
      return null;
    }
  }

  // With no explicit choice, follow the operating system's light/dark preference.
  // prefers-contrast is deliberately NOT mapped to a theme: it is independent of
  // light/dark, so Signal stays an explicit opt-in.
  const darkQuery = typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-color-scheme: dark)")
    : null;

  function systemThemeId() {
    return darkQuery && darkQuery.matches ? SYSTEM_DARK_ID : DEFAULT_ID;
  }

  // Forget the saved choice and go back to following the system.
  function reset() {
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Nothing to clear when storage is unavailable.
    }
    return apply(systemThemeId(), { persist: false });
  }

  apply(readSaved() || systemThemeId(), { persist: false, broadcast: false });

  if (darkQuery) {
    const onSystemChange = () => {
      if (!readSaved()) apply(systemThemeId(), { persist: false, broadcast: false });
    };
    if (darkQuery.addEventListener) darkQuery.addEventListener("change", onSystemChange);
    else if (darkQuery.addListener) darkQuery.addListener(onSystemChange); // older Safari
  }

  window.addEventListener("storage", (event) => {
    if (event.key && event.key !== STORAGE_KEY) return;
    const next = event.newValue && themes.some((theme) => theme.id === event.newValue)
      ? event.newValue
      : systemThemeId(); // key was cleared in another tab
    apply(next, { persist: false, broadcast: false });
  });

  window.MonadThemes = { themes, apply, current, reset };
})();
