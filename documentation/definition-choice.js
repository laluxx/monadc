(() => {
  function create({ label, candidates, onSelect, onClose }) {
    const panel = document.createElement("section");
    panel.className = "definition-choice-panel";
    panel.setAttribute("role", "region");
    panel.setAttribute("aria-label", label);

    const heading = document.createElement("header");
    heading.className = "definition-choice-heading";
    const title = document.createElement("strong");
    title.textContent = label;
    const count = document.createElement("span");
    count.textContent = `${candidates.length} ${candidates.length === 1 ? "match" : "matches"}`;
    const close = document.createElement("button");
    close.className = "definition-choice-close";
    close.type = "button";
    close.textContent = "Close";
    close.setAttribute("aria-label", "Close definition choices");
    close.addEventListener("click", onClose);
    heading.append(title, count, close);

    const list = document.createElement("div");
    list.className = "definition-choice-list";
    list.setAttribute("role", "group");
    list.setAttribute("aria-label", "Available source definitions");
    for (const candidate of candidates) {
      const row = document.createElement("button");
      row.className = "definition-choice-row";
      row.type = "button";
      row.setAttribute(
        "aria-label",
        `${candidate.name || label}; ${candidate.kind || "definition"}; ${candidate.signature || ""}; ${candidate.path}:${candidate.line}`,
      );

      const identity = document.createElement("span");
      identity.className = "definition-choice-identity";
      const name = document.createElement("strong");
      name.textContent = candidate.name || label;
      const kind = document.createElement("span");
      kind.textContent = candidate.kind || "definition";
      identity.append(name, kind);

      const details = document.createElement("span");
      details.className = "definition-choice-details";
      const signature = document.createElement("code");
      signature.textContent = candidate.signature || candidate.kind || "definition";
      const location = document.createElement("span");
      location.textContent = `${candidate.path}:${candidate.line}`;
      details.append(signature, location);

      row.append(identity, details);
      row.addEventListener("click", () => onSelect(candidate));
      list.append(row);
    }

    panel.append(heading, list);
    return panel;
  }

  window.MonadDefinitionChoices = Object.freeze({ create });
})();
