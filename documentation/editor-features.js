(() => {
  const MAX_UNDO_ENTRIES = 80;
  const MAX_UNDO_BYTES = 8 * 1024 * 1024;
  const NON_TEXT_KEYS = new Set([
    "Alt", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowUp", "Backspace",
    "CapsLock", "Control", "Delete", "End", "Enter", "Escape", "F1", "F2",
    "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12",
    "Home", "Meta", "PageDown", "PageUp", "Pause", "Process", "ScrollLock",
    "Shift", "Tab", "Unidentified",
  ]);
  const wordCharacter = /[\p{L}\p{N}_'?!-]/u;

  function cloneSelections(selections) {
    return selections.map(({ anchor, head }) => ({ anchor, head }));
  }

  function lineAt(text, offset) {
    const position = Math.max(0, Math.min(text.length, offset));
    const start = text.lastIndexOf("\n", position - 1) + 1;
    const newline = text.indexOf("\n", position);
    return {
      start,
      end: newline < 0 ? text.length : newline,
      column: position - start,
    };
  }

  function previousCharacter(text, offset) {
    if (offset <= 0) return 0;
    const trailing = text.charCodeAt(offset - 1);
    const hasPair = offset > 1
      && trailing >= 0xdc00
      && trailing <= 0xdfff
      && text.charCodeAt(offset - 2) >= 0xd800
      && text.charCodeAt(offset - 2) <= 0xdbff;
    return offset - (hasPair ? 2 : 1);
  }

  function nextCharacter(text, offset) {
    if (offset >= text.length) return text.length;
    return offset + (text.codePointAt(offset) > 0xffff ? 2 : 1);
  }

  function previousWord(text, offset) {
    let position = offset;
    while (position > 0 && /\s/u.test(text.slice(previousCharacter(text, position), position))) {
      position = previousCharacter(text, position);
    }
    while (position > 0) {
      const start = previousCharacter(text, position);
      if (!wordCharacter.test(text.slice(start, position))) break;
      position = start;
    }
    return position;
  }

  function nextWord(text, offset) {
    let position = offset;
    while (position < text.length && !wordCharacter.test(text.slice(position, nextCharacter(text, position)))) {
      position = nextCharacter(text, position);
    }
    while (position < text.length && wordCharacter.test(text.slice(position, nextCharacter(text, position)))) {
      position = nextCharacter(text, position);
    }
    return position;
  }

  function offsetOnLine(text, offset, direction) {
    const current = lineAt(text, offset);
    if (direction < 0) {
      if (current.start === 0) return null;
      const previousEnd = current.start - 1;
      const previousStart = text.lastIndexOf("\n", previousEnd - 1) + 1;
      return Math.min(previousEnd, previousStart + current.column);
    }
    if (current.end === text.length) return null;
    const nextStart = current.end + 1;
    const nextNewline = text.indexOf("\n", nextStart);
    const nextEnd = nextNewline < 0 ? text.length : nextNewline;
    return Math.min(nextEnd, nextStart + current.column);
  }

  function toggleLineComments(text, marker, selectionStart, selectionEnd) {
    const lines = text.split("\n");
    const starts = [];
    let offset = 0;
    for (const line of lines) {
      starts.push(offset);
      offset += line.length + 1;
    }
    const firstLine = lineAt(text, selectionStart).start;
    const lastPosition = selectionEnd > selectionStart ? selectionEnd - 1 : selectionEnd;
    const lastLine = lineAt(text, lastPosition).start;
    const firstIndex = starts.indexOf(firstLine);
    const lastIndex = starts.indexOf(lastLine);
    const selected = lines.slice(firstIndex, lastIndex + 1);
    const allCommented = selected.every((line) => {
      const trimmed = line.trimStart();
      return !trimmed || trimmed.startsWith(marker);
    });
    const edits = [];

    for (let index = firstIndex; index <= lastIndex; index += 1) {
      const line = lines[index];
      const trimmed = line.trimStart();
      if (!trimmed) continue;
      const indent = line.length - trimmed.length;
      const start = starts[index] + indent;
      if (allCommented) {
        if (!trimmed.startsWith(marker)) continue;
        const removeSpace = trimmed[marker.length] === " " ? 1 : 0;
        edits.push({ start, end: start + marker.length + removeSpace, text: "" });
      } else {
        edits.push({ start, end: start, text: `${marker} ` });
      }
    }
    if (!edits.length) return { text, selectionStart, selectionEnd };

    let result = text;
    for (const edit of [...edits].sort((left, right) => right.start - left.start)) {
      result = `${result.slice(0, edit.start)}${edit.text}${result.slice(edit.end)}`;
    }
    const mapOffset = (position) => {
      let delta = 0;
      for (const edit of edits) {
        if (position < edit.start) break;
        if (position <= edit.end) {
          return Math.max(0, Math.min(result.length, edit.start + delta + edit.text.length));
        }
        delta += edit.text.length - (edit.end - edit.start);
      }
      return Math.max(0, Math.min(result.length, position + delta));
    };
    return {
      text: result,
      selectionStart: mapOffset(selectionStart),
      selectionEnd: mapOffset(selectionEnd),
    };
  }

  function createTextareaEditor(input, cursorLayer) {
    const listenerController = new AbortController();
    let cursors = [];
    let undoStack = [];
    let redoStack = [];
    let undoBytes = 0;
    let suppressSelection = false;
    let internalEdit = false;
    let nativeBefore = null;
    let compositionBefore = null;
    const measureCanvas = document.createElement("canvas");
    const measureContext = measureCanvas.getContext("2d");
    let cursorResizeObserver = null;

    function readPrimary() {
      const start = input.selectionStart || 0;
      const end = input.selectionEnd || 0;
      if (input.selectionDirection === "backward") return { anchor: end, head: start };
      return { anchor: start, head: end };
    }

    function currentSelections() {
      const primary = readPrimary();
      if (!cursors.length) cursors = [primary];
      else if (!suppressSelection) cursors[0] = primary;
      return cloneSelections(cursors);
    }

    function setSelections(nextSelections) {
      const next = [];
      const seen = new Set();
      for (const selection of nextSelections) {
        const bounded = {
          anchor: Math.max(0, Math.min(input.value.length, selection.anchor)),
          head: Math.max(0, Math.min(input.value.length, selection.head)),
        };
        const key = `${bounded.anchor}:${bounded.head}`;
        if (seen.has(key)) continue;
        seen.add(key);
        next.push(bounded);
      }
      cursors = next.length ? next : [{ anchor: 0, head: 0 }];
      const primary = cursors[0];
      const start = Math.min(primary.anchor, primary.head);
      const end = Math.max(primary.anchor, primary.head);
      suppressSelection = true;
      input.setSelectionRange(start, end, primary.anchor > primary.head ? "backward" : "forward");
      suppressSelection = false;
      drawCursors();
    }

    function setValue(value, selections) {
      input.value = value;
      setSelections(selections);
      internalEdit = true;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      internalEdit = false;
    }

    function drawCursors() {
      if (!cursorLayer) return;
      cursorLayer.replaceChildren();
      if (cursors.length < 2 || document.activeElement !== input || input.disabled || input.readOnly) return;

      const text = input.value;
      const style = window.getComputedStyle(input);
      const font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      measureContext.font = font;
      const lineHeight = Number.parseFloat(style.lineHeight) || 21;
      const paddingLeft = Number.parseFloat(style.paddingLeft) || 0;
      const paddingTop = Number.parseFloat(style.paddingTop) || 0;
      const spaceWidth = measureContext.measureText(" ").width || 8;
      const fragment = document.createDocumentFragment();

      function xAt(lineStart, position) {
        const prefix = text.slice(lineStart, position);
        let column = 0;
        let expanded = "";
        for (const character of prefix) {
          if (character === "\t") {
            const spaces = 2 - (column % 2);
            expanded += " ".repeat(spaces);
            column += spaces;
          } else {
            expanded += character;
            column += 1;
          }
        }
        return paddingLeft + measureContext.measureText(expanded).width - input.scrollLeft;
      }

      function appendRect(className, left, top, width, height) {
        const rectangle = document.createElement("span");
        rectangle.className = className;
        Object.assign(rectangle.style, {
          left: `${left}px`,
          top: `${top}px`,
          width: `${Math.max(2, width)}px`,
          height: `${height}px`,
        });
        fragment.append(rectangle);
      }

      for (const selection of cursors.slice(1)) {
        const start = Math.min(selection.anchor, selection.head);
        const end = Math.max(selection.anchor, selection.head);
        if (start === end) {
          const line = lineAt(text, start);
          const nextCharacter = text.slice(start, nextCharacterOffset(text, start)) || " ";
          const width = measureContext.measureText(nextCharacter).width || spaceWidth;
          appendRect(
            "editor-secondary-caret",
            xAt(line.start, start),
            paddingTop + (text.slice(0, line.start).match(/\n/g) || []).length * lineHeight - input.scrollTop,
            width,
            lineHeight,
          );
          continue;
        }

        let lineStart = text.lastIndexOf("\n", start - 1) + 1;
        while (lineStart <= end) {
          const newline = text.indexOf("\n", lineStart);
          const lineEnd = newline < 0 ? text.length : newline;
          const from = Math.max(start, lineStart);
          const to = Math.min(end, lineEnd);
          if (to > from || (end > lineEnd && from <= lineEnd)) {
            const startX = xAt(lineStart, from);
            const endX = xAt(lineStart, to) + (end > lineEnd ? spaceWidth : 0);
            const lineNumber = (text.slice(0, lineStart).match(/\n/g) || []).length;
            appendRect(
              "editor-secondary-selection",
              startX,
              paddingTop + lineNumber * lineHeight - input.scrollTop,
              Math.max(spaceWidth, endX - startX),
              lineHeight,
            );
          }
          if (newline < 0 || newline >= end) break;
          lineStart = newline + 1;
        }
      }
      cursorLayer.append(fragment);
    }

    function nextCharacterOffset(text, offset) {
      return nextCharacter(text, offset);
    }

    function transactionCost(transaction) {
      return transaction.operations.reduce(
        (bytes, operation) => bytes + (operation.removed.length + operation.inserted.length) * 2,
        0,
      );
    }

    function record(transaction) {
      const cost = transactionCost(transaction);
      if (!cost || cost > MAX_UNDO_BYTES) return;
      transaction.bytes = cost;
      undoStack.push(transaction);
      undoBytes += cost;
      redoStack = [];
      while (undoStack.length > MAX_UNDO_ENTRIES || undoBytes > MAX_UNDO_BYTES) {
        undoBytes -= undoStack.shift().bytes;
      }
    }

    function normalizeOperations(operations) {
      const sorted = operations
        .map((operation, owner) => ({
          start: Math.max(0, Math.min(input.value.length, operation.start)),
          end: Math.max(0, Math.min(input.value.length, operation.end)),
          text: String(operation.text ?? ""),
          owners: [Number.isInteger(operation.owner) ? operation.owner : owner],
        }))
        .map((operation) => ({
          ...operation,
          start: Math.min(operation.start, operation.end),
          end: Math.max(operation.start, operation.end),
        }))
        .sort((left, right) => left.start - right.start || left.end - right.end);
      const merged = [];
      for (const operation of sorted) {
        const previous = merged[merged.length - 1];
        if (previous && operation.start <= previous.end && operation.text === previous.text) {
          previous.end = Math.max(previous.end, operation.end);
          previous.owners.push(...operation.owners);
        } else {
          merged.push(operation);
        }
      }
      return merged;
    }

    function applyOperations(rawOperations, afterSelectionOverride = null) {
      const text = input.value;
      const beforeSelections = currentSelections();
      const operations = normalizeOperations(rawOperations);
      if (!operations.length) return false;

      let output = "";
      let sourceOffset = 0;
      let delta = 0;
      const nextByOwner = new Map();
      const storedOperations = [];
      for (const operation of operations) {
        output += text.slice(sourceOffset, operation.start);
        output += operation.text;
        const newStart = operation.start + delta;
        for (const owner of operation.owners) {
          nextByOwner.set(owner, { anchor: newStart + operation.text.length, head: newStart + operation.text.length });
        }
        storedOperations.push({
          start: operation.start,
          end: operation.end,
          newStart,
          removed: text.slice(operation.start, operation.end),
          inserted: operation.text,
        });
        sourceOffset = operation.end;
        delta += operation.text.length - (operation.end - operation.start);
      }
      output += text.slice(sourceOffset);
      if (output === text) return false;

      const afterSelections = afterSelectionOverride
        ? cloneSelections(afterSelectionOverride)
        : beforeSelections.map((_, owner) => nextByOwner.get(owner)).filter(Boolean);
      if (!afterSelections.length) afterSelections.push({ anchor: 0, head: 0 });
      const transaction = {
        operations: storedOperations,
        beforeSelections,
        afterSelections: cloneSelections(afterSelections),
      };
      record(transaction);
      setValue(output, afterSelections);
      return true;
    }

    function replace(text, start, end) {
      const selections = currentSelections();
      if (Number.isInteger(start) && Number.isInteger(end)) {
        selections[0] = { anchor: start, head: end };
      }
      return applyOperations(selections.map((selection, owner) => ({
        start: Math.min(selection.anchor, selection.head),
        end: Math.max(selection.anchor, selection.head),
        text,
        owner,
      })));
    }

    function replaceText(nextText, afterSelections = null) {
      const previous = input.value;
      if (previous === nextText) return false;
      let start = 0;
      while (start < previous.length && start < nextText.length && previous[start] === nextText[start]) start += 1;
      let previousEnd = previous.length;
      let nextEnd = nextText.length;
      while (previousEnd > start && nextEnd > start && previous[previousEnd - 1] === nextText[nextEnd - 1]) {
        previousEnd -= 1;
        nextEnd -= 1;
      }
      const delta = nextEnd - previousEnd;
      const mappedSelections = afterSelections || currentSelections().map((selection) => {
        const map = (position) => position <= start
          ? position
          : position >= previousEnd
            ? position + delta
            : start + (nextEnd - start);
        return { anchor: map(selection.anchor), head: map(selection.head) };
      });
      return applyOperations([{
        start,
        end: previousEnd,
        text: nextText.slice(start, nextEnd),
        owner: 0,
      }], mappedSelections);
    }

    function deleteSelections(direction, granularity = "character") {
      const text = input.value;
      const selections = currentSelections();
      const operations = selections.map((selection, owner) => {
        let start = Math.min(selection.anchor, selection.head);
        let end = Math.max(selection.anchor, selection.head);
        if (start === end) {
          if (direction < 0) {
            start = granularity === "word" ? previousWord(text, start) : previousCharacter(text, start);
          } else {
            end = granularity === "word" ? nextWord(text, end) : nextCharacter(text, end);
          }
        }
        return { start, end, text: "", owner };
      });
      return applyOperations(operations);
    }

    function move(direction, granularity = "character", extend = false) {
      const text = input.value;
      const next = currentSelections().map((selection) => {
        let position = selection.head;
        const low = Math.min(selection.anchor, selection.head);
        const high = Math.max(selection.anchor, selection.head);
        if (!extend && low !== high && granularity === "character") {
          position = direction < 0 ? low : high;
        } else if (granularity === "character") {
          position = direction < 0 ? previousCharacter(text, position) : nextCharacter(text, position);
        } else if (granularity === "word") {
          position = direction < 0 ? previousWord(text, position) : nextWord(text, position);
        } else if (granularity === "line") {
          position = offsetOnLine(text, position, direction) ?? position;
        } else if (granularity === "line-start") {
          position = lineAt(text, position).start;
        } else if (granularity === "line-end") {
          position = lineAt(text, position).end;
        } else if (granularity === "document-start") {
          position = 0;
        } else if (granularity === "document-end") {
          position = text.length;
        }
        return extend
          ? { anchor: selection.anchor, head: position }
          : { anchor: position, head: position };
      });
      setSelections(next);
    }

    function addCursor(direction) {
      const current = currentSelections();
      const additions = [];
      for (const selection of current) {
        const offset = offsetOnLine(input.value, selection.head, direction);
        if (offset !== null) additions.push({ anchor: offset, head: offset });
      }
      if (!additions.length) return false;
      const seen = new Set(current.map(({ anchor, head }) => `${anchor}:${head}`));
      for (const selection of additions) {
        const key = `${selection.anchor}:${selection.head}`;
        if (!seen.has(key)) {
          current.push(selection);
          seen.add(key);
        }
      }
      if (current.length === cursors.length) return false;
      setSelections(current);
      input.focus({ preventScroll: true });
      return true;
    }

    function undo() {
      const transaction = undoStack.pop();
      if (!transaction) return false;
      undoBytes -= transaction.bytes;
      let text = input.value;
      for (const operation of [...transaction.operations].reverse()) {
        text = `${text.slice(0, operation.newStart)}${operation.removed}${text.slice(operation.newStart + operation.inserted.length)}`;
      }
      redoStack.push(transaction);
      setValue(text, transaction.beforeSelections);
      return true;
    }

    function redo() {
      const transaction = redoStack.pop();
      if (!transaction) return false;
      let text = input.value;
      let delta = 0;
      for (const operation of transaction.operations) {
        const start = operation.start + delta;
        text = `${text.slice(0, start)}${operation.inserted}${text.slice(start + operation.removed.length)}`;
        delta += operation.inserted.length - operation.removed.length;
      }
      undoStack.push(transaction);
      undoBytes += transaction.bytes;
      while (undoStack.length > MAX_UNDO_ENTRIES || undoBytes > MAX_UNDO_BYTES) {
        undoBytes -= undoStack.shift().bytes;
      }
      setValue(text, transaction.afterSelections);
      return true;
    }

    function snapshotForDiff() {
      return { text: input.value, selections: currentSelections() };
    }

    function recordNativeChange(before) {
      if (!before || before.text === input.value) return;
      let start = 0;
      while (start < before.text.length && start < input.value.length && before.text[start] === input.value[start]) start += 1;
      let oldEnd = before.text.length;
      let newEnd = input.value.length;
      while (oldEnd > start && newEnd > start && before.text[oldEnd - 1] === input.value[newEnd - 1]) {
        oldEnd -= 1;
        newEnd -= 1;
      }
      const inserted = input.value.slice(start, newEnd);
      const transaction = {
        operations: [{
          start,
          end: oldEnd,
          newStart: start,
          removed: before.text.slice(start, oldEnd),
          inserted,
        }],
        beforeSelections: before.selections,
        afterSelections: currentSelections(),
      };
      record(transaction);
      redoStack = [];
    }

    function handleKeydown(event) {
      if (event.isComposing || event.keyCode === 229) return;
      const key = event.key.toLowerCase();
      const modifier = event.ctrlKey || event.metaKey;
      if (modifier && key === "z") {
        event.preventDefault();
        event.stopImmediatePropagation();
        if (event.shiftKey) redo();
        else undo();
        return;
      }
      if (modifier && event.shiftKey && ["ArrowUp", "ArrowDown"].includes(event.key)) {
        if (addCursor(event.key === "ArrowUp" ? -1 : 1)) {
          event.preventDefault();
          event.stopImmediatePropagation();
        }
        return;
      }
      if (cursors.length < 2) return;
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopImmediatePropagation();
        const primary = cursors[0];
        setSelections([{ anchor: primary.head, head: primary.head }]);
        return;
      }
      if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)
          && !event.altKey && !event.metaKey) {
        event.preventDefault();
        event.stopImmediatePropagation();
        let direction = ["ArrowLeft", "ArrowUp", "Home"].includes(event.key) ? -1 : 1;
        let granularity = "character";
        if (event.key === "ArrowUp" || event.key === "ArrowDown") granularity = "line";
        else if (event.key === "Home") granularity = event.ctrlKey ? "document-start" : "line-start";
        else if (event.key === "End") granularity = event.ctrlKey ? "document-end" : "line-end";
        else if (event.ctrlKey) granularity = "word";
        move(direction, granularity, event.shiftKey);
        return;
      }
      if (!modifier && !event.altKey && ["Backspace", "Delete", "Enter"].includes(event.key)) {
        event.preventDefault();
        event.stopImmediatePropagation();
        if (event.key === "Enter") replace("\n");
        else deleteSelections(event.key === "Backspace" ? -1 : 1, event.ctrlKey ? "word" : "character");
        return;
      }
      if (modifier || event.altKey) return;
      if (window.MonadUnicode?.hasPendingSequence(input)) return;
      if (event.key === "\\" && window.MonadUnicode?.isKeymapEnabled(input)) return;
      if (!NON_TEXT_KEYS.has(event.key) && event.key !== "Dead" && event.key !== "Compose") {
        event.preventDefault();
        event.stopImmediatePropagation();
        replace(event.key);
      }
    }

    input.addEventListener("keydown", handleKeydown, {
      capture: true,
      signal: listenerController.signal,
    });
    input.addEventListener("beforeinput", (event) => {
      if (event.isComposing) return;
      const type = event.inputType;
      if (type === "historyUndo" || type === "historyRedo") {
        event.preventDefault();
        if (type === "historyUndo") undo();
        else redo();
        return;
      }
      if (["insertText", "insertReplacementText", "insertCompositionText"].includes(type) && event.data !== null) {
        event.preventDefault();
        replace(event.data);
      } else if (["insertLineBreak", "insertParagraph"].includes(type)) {
        event.preventDefault();
        replace("\n");
      } else if (type === "insertFromPaste" || type === "insertFromDrop") {
        const text = event.dataTransfer?.getData("text/plain");
        if (text !== undefined && text !== null) {
          event.preventDefault();
          replace(text.replace(/\r\n?/g, "\n"));
        } else {
          nativeBefore = snapshotForDiff();
        }
      } else if (["deleteContentBackward", "deleteContentForward", "deleteWordBackward", "deleteWordForward"].includes(type)) {
        event.preventDefault();
        const backwards = type.endsWith("Backward");
        deleteSelections(backwards ? -1 : 1, type.startsWith("deleteWord") ? "word" : "character");
      } else {
        nativeBefore = snapshotForDiff();
      }
    }, { capture: true, signal: listenerController.signal });
    input.addEventListener("input", () => {
      if (internalEdit) return;
      recordNativeChange(nativeBefore);
      nativeBefore = null;
    }, { signal: listenerController.signal });
    input.addEventListener("paste", (event) => {
      const text = event.clipboardData?.getData("text/plain");
      if (text === undefined || text === null) return;
      event.preventDefault();
      replace(text.replace(/\r\n?/g, "\n"));
    }, { capture: true, signal: listenerController.signal });
    input.addEventListener("copy", (event) => {
      if (cursors.length < 2) return;
      const text = input.value;
      const copied = cursors
        .map((selection) => text.slice(Math.min(selection.anchor, selection.head), Math.max(selection.anchor, selection.head)))
        .filter(Boolean);
      if (!copied.length) return;
      event.preventDefault();
      event.clipboardData?.setData("text/plain", copied.join("\n"));
    }, { capture: true, signal: listenerController.signal });
    input.addEventListener("cut", (event) => {
      if (cursors.length < 2) return;
      const text = input.value;
      let ranges = cursors.map((selection) => ({
        start: Math.min(selection.anchor, selection.head),
        end: Math.max(selection.anchor, selection.head),
      }));
      if (ranges.every(({ start, end }) => start === end)) {
        ranges = ranges.map(({ start }) => {
          const line = lineAt(text, start);
          return { start: line.start, end: line.end < text.length ? line.end + 1 : line.end };
        });
      }
      const copied = ranges
        .map(({ start, end }) => text.slice(start, end))
        .filter(Boolean);
      if (!copied.length) return;
      event.preventDefault();
      event.clipboardData?.setData("text/plain", copied.join("\n"));
      applyOperations(ranges.map(({ start, end }, owner) => ({ start, end, text: "", owner })));
    }, { capture: true, signal: listenerController.signal });
    input.addEventListener("pointerdown", () => {
      if (cursors.length > 1) {
        cursors = [readPrimary()];
        drawCursors();
      }
    }, { capture: true, signal: listenerController.signal });
    input.addEventListener("compositionstart", () => {
      if (cursors.length > 1) cursors = [readPrimary()];
      compositionBefore = snapshotForDiff();
      drawCursors();
    }, { signal: listenerController.signal });
    input.addEventListener("compositionend", () => {
      recordNativeChange(compositionBefore);
      compositionBefore = null;
      drawCursors();
    }, { signal: listenerController.signal });
    input.addEventListener("select", () => {
      if (suppressSelection) return;
      const primary = readPrimary();
      if (cursors.length > 1 && (primary.anchor !== cursors[0].anchor || primary.head !== cursors[0].head)) {
        cursors = [primary];
      } else if (cursors.length) {
        cursors[0] = primary;
      } else {
        cursors = [primary];
      }
      drawCursors();
    }, { signal: listenerController.signal });
    input.addEventListener("scroll", drawCursors, { signal: listenerController.signal });
    input.addEventListener("focus", drawCursors, { signal: listenerController.signal });
    input.addEventListener("blur", drawCursors, { signal: listenerController.signal });
    document.addEventListener("selectionchange", () => {
      if (document.activeElement !== input || suppressSelection) return;
      const primary = readPrimary();
      if (cursors.length > 1 && (primary.anchor !== cursors[0].anchor || primary.head !== cursors[0].head)) {
        cursors = [primary];
      } else if (cursors.length) {
        cursors[0] = primary;
      }
      drawCursors();
    }, { signal: listenerController.signal });
    window.addEventListener("resize", drawCursors, { signal: listenerController.signal });
    if ("ResizeObserver" in window) {
      cursorResizeObserver = new ResizeObserver(drawCursors);
      cursorResizeObserver.observe(input);
    }

    return Object.freeze({
      active: () => cursors.length > 1,
      selections: currentSelections,
      reset() {
        undoStack = [];
        redoStack = [];
        undoBytes = 0;
        cursors = [readPrimary()];
        drawCursors();
      },
      destroy() {
        listenerController.abort();
        cursorResizeObserver?.disconnect();
        cursorLayer?.replaceChildren();
      },
      clear() {
        const primary = currentSelections()[0];
        setSelections([{ anchor: primary.head, head: primary.head }]);
      },
      replace,
      replaceText,
      applyOperations,
      deleteSelections,
      move,
      addCursor,
      previousCharacterOffset: (text, offset) => previousCharacter(text, offset),
      nextCharacterOffset: (text, offset) => nextCharacter(text, offset),
      undo,
      redo,
      draw: drawCursors,
    });
  }

  window.MonadEditorFeatures = Object.freeze({ createTextareaEditor, toggleLineComments });
})();
