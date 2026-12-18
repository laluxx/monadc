(() => {
  function globRegex(pattern) {
    let expression = "^";
    for (let index = 0; index < pattern.length; index += 1) {
      const character = pattern[index];
      if (character === "*" && pattern[index + 1] === "*") {
        if (pattern[index + 2] === "/") {
          expression += "(?:.*/)?";
          index += 2;
        } else {
          expression += ".*";
          index += 1;
        }
      } else if (character === "*") {
        expression += "[^/]*";
      } else if (character === "?") {
        expression += "[^/]";
      } else {
        expression += character.replace(/[|\\{}()[\]^$+?.]/g, "\\$&");
      }
    }
    return new RegExp(`${expression}$`, "i");
  }

  function matches(path, filter) {
    const pattern = filter.trim().replaceAll("\\", "/");
    if (!pattern) return true;
    if (!/[*?]/.test(pattern)) {
      return path.toLocaleLowerCase().includes(pattern.toLocaleLowerCase());
    }
    const candidate = pattern.includes("/") ? path : path.split("/").at(-1);
    return globRegex(pattern).test(candidate);
  }

  window.MonadFileGlobs = Object.freeze({ matches });
})();
