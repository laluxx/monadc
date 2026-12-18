/*
 * Local lab trace only; it sends and persists nothing.
 * CLS session windows follow https://web.dev/articles/cls.
 * A local longest event sample is not field INP:
 * https://web.dev/articles/inp.
 * Observer API: https://developer.mozilla.org/en-US/docs/Web/API/PerformanceObserver
 */
(() => {
  const supportsEntries = new Set(window.PerformanceObserver?.supportedEntryTypes || []);
  const traces = {
    fcp: null,
    lcp: null,
    cls: 0,
    clsWindowValue: 0,
    clsWindowStart: 0,
    clsWindowEnd: 0,
    clsWindowHasEntry: false,
    interactions: new Map(),
    longTaskCount: 0,
    longestTask: null,
    resources: 0,
    resourceBytes: 0,
    slowestResource: null,
  };
  const observers = [];

  function observe(type, callback, options = { buffered: true }) {
    if (!supportsEntries.has(type)) return;
    try {
      const observer = new PerformanceObserver((list) => callback(list.getEntries()));
      observer.observe({ type, ...options });
      observers.push(observer);
    } catch {
      // Entry types and buffering support vary by browser.
    }
  }

  observe("paint", (entries) => {
    for (const entry of entries) {
      if (entry.name === "first-contentful-paint") traces.fcp = entry.startTime;
    }
  });

  observe("largest-contentful-paint", (entries) => {
    for (const entry of entries) {
      traces.lcp = {
        time: entry.renderTime || entry.loadTime || entry.startTime,
        tag: entry.element?.tagName?.toLowerCase() || "unknown element",
      };
    }
  });

  observe("layout-shift", (entries) => {
    for (const entry of entries) {
      if (entry.hadRecentInput) continue;
      const start = entry.startTime;
      if (
        !traces.clsWindowHasEntry
        || start - traces.clsWindowEnd >= 1000
        || start - traces.clsWindowStart > 5000
      ) {
        traces.clsWindowValue = 0;
        traces.clsWindowStart = start;
        traces.clsWindowHasEntry = true;
      }
      traces.clsWindowValue += entry.value;
      traces.clsWindowEnd = start;
      traces.cls = Math.max(traces.cls, traces.clsWindowValue);
    }
  });

  observe("event", (entries) => {
    for (const entry of entries) {
      if (!entry.interactionId || entry.duration <= 0) continue;
      const previous = traces.interactions.get(entry.interactionId) || 0;
      traces.interactions.set(entry.interactionId, Math.max(previous, entry.duration));
    }
  }, { durationThreshold: 16, buffered: true });

  observe("longtask", (entries) => {
    for (const entry of entries) {
      traces.longTaskCount += 1;
      if (!traces.longestTask || entry.duration > traces.longestTask.duration) {
        traces.longestTask = { duration: entry.duration, time: entry.startTime };
      }
    }
  });

  observe("resource", (entries) => {
    for (const entry of entries) {
      if (entry.name && new URL(entry.name, window.location.href).origin !== window.location.origin) continue;
      traces.resources += 1;
      traces.resourceBytes += entry.transferSize || 0;
      if (!traces.slowestResource || entry.duration > traces.slowestResource.duration) {
        traces.slowestResource = {
          duration: entry.duration,
          path: new URL(entry.name, window.location.href).pathname,
        };
      }
    }
  });

  function makeRow(label, value, note = "") {
    const row = document.createElement("tr");
    const heading = document.createElement("th");
    heading.scope = "row";
    heading.textContent = label;
    const result = document.createElement("td");
    result.textContent = value;
    if (note) result.title = note;
    row.append(heading, result);
    return row;
  }

  function milliseconds(value) {
    return Number.isFinite(value) ? `${value.toFixed(1)} ms` : "—";
  }

  function renderTrace(tableBody) {
    const navigation = performance.getEntriesByType("navigation")[0];
    const interactions = [...traces.interactions.values()].sort((left, right) => left - right);
    const longestInteraction = interactions.at(-1);
    const cls = traces.cls.toFixed(3);
    const rows = [
      ["First contentful paint", milliseconds(traces.fcp)],
      ["Largest contentful paint", traces.lcp ? `${milliseconds(traces.lcp.time)} · ${traces.lcp.tag}` : "—"],
      ["Cumulative layout shift", cls, "Maximum standard 1 s / 5 s session window; recent-input shifts excluded."],
      ["Longest observed interaction", milliseconds(longestInteraction), `${interactions.length} distinct interaction IDs; a live sample, not field INP.`],
      ["Long tasks ≥ 50 ms", `${traces.longTaskCount}${traces.longestTask ? ` · max ${milliseconds(traces.longestTask.duration)}` : ""}`],
      ["Same-origin resources", `${traces.resources} · ${traces.resourceBytes.toLocaleString()} transferred bytes`],
      ["Slowest same-origin resource", traces.slowestResource ? `${traces.slowestResource.path} · ${milliseconds(traces.slowestResource.duration)}` : "—"],
      ["Navigation response", navigation ? milliseconds(navigation.responseEnd) : "—"],
      ["DOM interactive", navigation ? milliseconds(navigation.domInteractive) : "—"],
      ["Sample elapsed", milliseconds(performance.now())],
    ];
    tableBody.replaceChildren(...rows.map(([label, value, note]) => makeRow(label, value, note)));
  }

  let dialog;
  let tableBody;
  let refreshTimer = 0;

  function open() {
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.className = "command-dialog performance-dialog";
      dialog.setAttribute("aria-labelledby", "performance-trace-title");
      dialog.innerHTML = `
        <div class="command-dialog-heading">
          <div>
            <p class="eyebrow">LOCAL PERFORMANCE TRACE</p>
            <h2 id="performance-trace-title">This page, measured here.</h2>
          </div>
          <button class="dialog-close" type="button" aria-label="Close performance trace">×</button>
        </div>
        <p class="palette-hint">Browser PerformanceObserver entries only. No telemetry, external requests, or saved profile.</p>
        <div class="performance-dialog-content">
          <table aria-label="Live browser performance measurements"><tbody></tbody></table>
        </div>
      `;
      dialog.querySelector(".dialog-close").addEventListener("click", () => dialog.close());
      dialog.addEventListener("close", () => {
        window.clearInterval(refreshTimer);
        refreshTimer = 0;
      });
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
      });
      tableBody = dialog.querySelector("tbody");
      document.body.append(dialog);
    }
    renderTrace(tableBody);
    if (!dialog.open) {
      dialog.showModal();
      refreshTimer = window.setInterval(() => renderTrace(tableBody), 500);
    }
  }

  window.MonadPerformanceTrace = Object.freeze({ open });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && dialog?.open) renderTrace(tableBody);
  });
  window.addEventListener("pagehide", () => {
    for (const observer of observers) observer.disconnect();
  }, { once: true });
})();
