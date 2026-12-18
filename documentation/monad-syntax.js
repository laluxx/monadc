(() => {
  const keywords = new Set([
    "and", "bind", "case", "class", "data", "def", "define", "defun", "do",
    "else", "export", "if", "import", "in", "infer", "infix", "infixl",
    "infixr", "instance", "lambda", "layout", "let", "letrec", "macro",
    "match", "method", "module", "newtype", "of", "open", "pattern", "private",
    "public", "rec", "sub", "then", "type", "where", "with",
  ]);
  const declarationKeywords = new Set([
    "class", "data", "define", "defun", "export", "instance", "macro", "method",
    "module", "newtype", "pattern", "type",
  ]);
  const identifierStart = /^[\p{L}_]$/u;
  const identifierPart = /^[\p{L}\p{N}_'?!-]$/u;
  const operatorPart = /^[!#$%&*+./:<=>?@\\^|~_-]$/u;
  const visibleOperator = /[!#$%&*+./:<=>?@\\^|~]/u;
  const uppercase = /^\p{Lu}/u;
  const lineCommentMarkers = ["•", "╭", "╮", "╯", "╰"];
  const delimiters = new Set(["(", ")", "[", "]", "{", "}"]);
  const punctuation = new Set([",", ";", ":"]);

  function characterAt(text, index) {
    const value = String.fromCodePoint(text.codePointAt(index));
    return { value, end: index + value.length };
  }

  function glyphTooltip(glyph, glyphs) {
    const entry = glyphs?.get(glyph);
    return entry ? `${entry.name} · ${entry.codepoint} · ${entry.binding}` : "";
  }

  function emit(parent, text, role, start, glyphs, lexemes) {
    if (!text) return;
    const end = start + text.length;
    const title = glyphTooltip(text, glyphs);
    if (!role && !title) {
      parent.append(document.createTextNode(text));
      return;
    }
    const token = document.createElement("span");
    token.className = role ? `monad-lexeme monad-lexeme--${role}` : "monad-lexeme";
    token.textContent = text;
    if (title) token.title = title;
    parent.append(token);
    lexemes.set(`${start}:${end}`, token);
  }

  function emitComment(parent, text, start, end, glyphs, lexemes) {
    let cursor = start;
    let marker = text.indexOf("|", cursor);
    while (marker >= 0 && marker < end) {
      emit(parent, text.slice(cursor, marker), "comment", cursor, glyphs, lexemes);
      emit(parent, "|", "comment-marker", marker, glyphs, lexemes);
      cursor = marker + 1;
      marker = text.indexOf("|", cursor);
    }
    emit(parent, text.slice(cursor, end), "comment", cursor, glyphs, lexemes);
  }

  function quotedEnd(text, start, quote) {
    for (let index = start + 1; index < text.length; index += 1) {
      if (text[index] === "\\") {
        index += 1;
      } else if (text[index] === quote) {
        return index + 1;
      } else if (text[index] === "\n") {
        break;
      }
    }
    return start + 1;
  }

  function paragraphCommentEnd(text, start) {
    const closing = text.indexOf("|-", start + 2);
    const nextOpening = text.indexOf("-|", start + 2);
    if (closing >= 0 && (nextOpening < 0 || closing < nextOpening)) return closing + 2;

    let lineStart = text.indexOf("\n", start);
    while (lineStart >= 0) {
      const nextLine = lineStart + 1;
      const nextEnd = text.indexOf("\n", nextLine);
      const line = text.slice(nextLine, nextEnd < 0 ? text.length : nextEnd);
      if (!line.trim()) return nextLine;
      lineStart = nextEnd;
    }
    return text.length;
  }

  function lineCommentEnd(text, start) {
    const end = text.indexOf("\n", start);
    return end < 0 ? text.length : end;
  }

  function isOperatorRun(text, start, end) {
    const run = text.slice(start, end);
    return visibleOperator.test(run) || /[→⟶⇒∷∀λ]/u.test(run);
  }

  function hasTypeSignaturePrefix(text, index) {
    const lineStart = text.lastIndexOf("\n", index - 1) + 1;
    const prefix = text.slice(lineStart, index);
    return prefix.includes(":") && !prefix.includes("=") && !/^\s*;/u.test(prefix);
  }

  function isDeclaredOperator(text, start, end) {
    const lineStart = text.lastIndexOf("\n", start - 1) + 1;
    const lineEnd = lineCommentEnd(text, start);
    const linePrefix = text.slice(lineStart, start);
    const lineSuffix = text.slice(end, lineEnd);
    return /^\s*infix(?:l|r)?\b/u.test(linePrefix) || /^\s*:/u.test(lineSuffix);
  }

  function highlight(parent, value, options = {}) {
    const text = String(value ?? "");
    const glyphs = new Map((options.glyphs || []).map((item) => [item.glyph, item]));
    const lexemes = new Map();
    parent.replaceChildren();
    let plainStart = 0;
    let index = 0;
    let pendingDeclaration = false;

    while (index < text.length) {
      const character = text[index];
      let end = index;
      let role = "";

      if (text.startsWith("-|", index)) {
        end = paragraphCommentEnd(text, index);
        role = "comment";
        pendingDeclaration = false;
      } else if (
        character === ";"
        || lineCommentMarkers.some((marker) => text.startsWith(marker, index))
      ) {
        end = lineCommentEnd(text, index);
        role = "comment";
        pendingDeclaration = false;
      } else if (
        character === "|"
        && (index === 0 || text[index - 1] === "\n")
        && /[\t\r\n ]/.test(text[index + 1] || "\0")
      ) {
        end = lineCommentEnd(text, index);
        role = "comment";
        pendingDeclaration = false;
      } else if (character === '"') {
        end = quotedEnd(text, index, '"');
        role = "string";
        pendingDeclaration = false;
      } else if (
        character === "'"
        && quotedEnd(text, index, "'") > index + 2
      ) {
        end = quotedEnd(text, index, "'");
        role = "string";
        pendingDeclaration = false;
      } else {
        const first = characterAt(text, index);
        const operatorEnd = (() => {
          let cursor = index;
          while (cursor < text.length) {
            const candidate = characterAt(text, cursor);
            if (!operatorPart.test(candidate.value) && !"→⟶⇒∷∀λ".includes(candidate.value)) break;
            cursor = candidate.end;
          }
          return cursor;
        })();
        if (operatorEnd > index && isOperatorRun(text, index, operatorEnd)) {
          end = operatorEnd;
          role = isDeclaredOperator(text, index, end) ? "declaration" : "operator";
          pendingDeclaration = false;
        } else if (identifierStart.test(first.value)) {
          end = first.end;
          while (end < text.length) {
            const next = characterAt(text, end);
            if (!identifierPart.test(next.value)) break;
            end = next.end;
          }
          const name = text.slice(index, end);
          const signature = hasTypeSignaturePrefix(text, index);
          role = keywords.has(name)
            ? "keyword"
            : pendingDeclaration
              ? "declaration"
              : uppercase.test(name)
                ? "type-name"
                : signature
                  ? "type-variable"
                  : "identifier";
          pendingDeclaration = declarationKeywords.has(name);
        } else if (/\p{N}/u.test(first.value)) {
          end = first.end;
          while (end < text.length) {
            const next = characterAt(text, end);
            if (!/[\p{N}._xXa-fA-F]/u.test(next.value)) break;
            end = next.end;
          }
          role = "number";
          pendingDeclaration = false;
        } else if (/\p{Sm}/u.test(first.value) || "→⟶⇒∷∀λ".includes(first.value)) {
          end = first.end;
          role = "operator";
          pendingDeclaration = false;
        } else if (delimiters.has(first.value)) {
          end = first.end;
          role = "delimiter";
          pendingDeclaration = false;
        } else if (punctuation.has(first.value)) {
          end = first.end;
          role = "punctuation";
          pendingDeclaration = false;
        } else {
          if (first.value === "\n") pendingDeclaration = false;
          index = first.end;
          continue;
        }
      }

      emit(parent, text.slice(plainStart, index), "", plainStart, glyphs, lexemes);
      if (role === "comment") emitComment(parent, text, index, end, glyphs, lexemes);
      else emit(parent, text.slice(index, end), role, index, glyphs, lexemes);
      index = end;
      plainStart = end;
    }
    emit(parent, text.slice(plainStart), "", plainStart, glyphs, lexemes);
    return lexemes;
  }

  window.MonadSyntax = Object.freeze({ highlight });
})();
