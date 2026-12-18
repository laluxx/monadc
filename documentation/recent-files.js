(() => {
  const STORAGE_KEY = "monad-docs-recent-files";
  const MAX_RECENT_FILES = 8;
  let sessionRecentFiles = [];

  function normalizePath(path) {
    if (typeof path !== "string") return null;
    const normalized = path.trim().replace(/\\/g, "/");
    const segments = normalized.split("/");
    if (
      !normalized
      || normalized.startsWith("/")
      || segments.some((segment) => !segment || segment === "." || segment === "..")
    ) {
      return null;
    }
    return normalized;
  }

  function list() {
    try {
      const serialized = window.localStorage.getItem(STORAGE_KEY);
      if (serialized === null) return [...sessionRecentFiles];
      const stored = JSON.parse(serialized);
      if (!Array.isArray(stored)) return [...sessionRecentFiles];
      sessionRecentFiles = [...new Set(stored.map(normalizePath).filter(Boolean))].slice(0, MAX_RECENT_FILES);
      return [...sessionRecentFiles];
    } catch {
      return [...sessionRecentFiles];
    }
  }

  function remember(path) {
    const normalized = normalizePath(path);
    if (!normalized) return;
    const recent = [normalized, ...list().filter((candidate) => candidate !== normalized)]
      .slice(0, MAX_RECENT_FILES);
    sessionRecentFiles = recent;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(recent));
    } catch {
      // Recent-file commands remain available for this page session.
    }
  }

  window.MonadRecentFiles = Object.freeze({ list, remember });
})();
