import {
  ArrayKeyboard,
  aplGlyphDocs,
  aplGlyphNames,
} from "./vendor/array-box/src/keyboard.js";
import { aplKeymap } from "./vendor/array-box/src/keymap.js";
import { syntaxRules } from "./vendor/array-box/src/syntax.js";

let dialog = null;
let keyboard = null;
let referenceDialog = null;
let referenceFrame = null;
let referenceReturnTarget = null;

const DYALOG_LAYOUT_URL = "https://dfns.dyalog.com/n_keyboards.htm";

function loadArrayBoxTheme() {
  if (document.querySelector('link[data-arraybox-theme="true"]')) return;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = new URL("./vendor/array-box/src/theme.css", import.meta.url).href;
  link.dataset.arrayboxTheme = "true";
  document.head.append(link);
}

function preservePageContainer(action) {
  const pageContainer = document.querySelector(".container");
  if (!pageContainer) {
    action();
    return;
  }

  const opacity = pageContainer.style.opacity;
  const pointerEvents = pageContainer.style.pointerEvents;
  action();
  pageContainer.style.opacity = opacity;
  pageContainer.style.pointerEvents = pointerEvents;
}

function createKeyboard() {
  if (keyboard) return;

  loadArrayBoxTheme();
  dialog = document.createElement("dialog");
  dialog.className = "arraybox-keyboard-dialog";
  dialog.setAttribute("aria-label", "ArrayBox APL keyboard");

  const closeButton = document.createElement("button");
  closeButton.className = "arraybox-keyboard-dismiss";
  closeButton.type = "button";
  closeButton.textContent = "Close · Esc";
  closeButton.addEventListener("click", close);

  const host = document.createElement("div");
  host.className = "arraybox-keyboard-host";
  dialog.append(closeButton, host);
  document.body.append(dialog);

  keyboard = new ArrayKeyboard({
    keymap: aplKeymap,
    language: "APL",
    prefixKey: "`",
    fontFamily: "'APL', 'Courier New', monospace",
    syntaxRules: syntaxRules.apl,
    toggleKey: "F24",
    container: host,
    enabled: true,
    glyphNames: aplGlyphNames,
    glyphDocs: aplGlyphDocs,
    docLinks: {
      layout: "https://dfns.dyalog.com/n_keyboards.htm",
      primitives: "https://docs.dyalog.com/20.0/language-reference-guide/primitive-functions/",
      syntax: "https://docs.dyalog.com/20.0/language-reference-guide/key-to-notation/",
    },
    logoPath: "/documentation/vendor/array-box/assets/apl.png",
  });

  dialog.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href]");
    if (!link) return;
    let destination;
    try {
      destination = new URL(link.href);
    } catch {
      return;
    }
    if (destination.origin !== "https://dfns.dyalog.com"
      || destination.pathname !== "/n_keyboards.htm") return;

    link.target = "_self";
    event.preventDefault();
    event.stopPropagation();
    openDyalogReference(link);
  });

  const title = keyboard.overlay.querySelector(".array-keyboard-title");
  if (title) {
    title.id = "arraybox-keyboard-title";
    dialog.setAttribute("aria-labelledby", title.id);
  }
  const hint = keyboard.overlay.querySelector(".array-keyboard-hint");
  if (hint?.firstChild?.nodeType === Node.TEXT_NODE) {
    hint.firstChild.textContent = "Ctrl+K / Esc close ";
  }

  const componentShow = keyboard.show.bind(keyboard);
  const componentHide = keyboard.hide.bind(keyboard);
  keyboard.show = () => {
    if (!dialog.open) dialog.showModal();
    preservePageContainer(componentShow);
    closeButton.focus({ preventScroll: true });
  };
  keyboard.hide = () => {
    preservePageContainer(componentHide);
    if (dialog.open) dialog.close();
  };

  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    close();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) close();
  });
  dialog.addEventListener("close", () => {
    if (keyboard?.isVisible()) preservePageContainer(componentHide);
  });
}

function createDyalogReference() {
  if (referenceDialog) return;

  referenceDialog = document.createElement("dialog");
  referenceDialog.className = "arraybox-reference-dialog";
  referenceDialog.setAttribute("aria-labelledby", "arraybox-reference-title");
  referenceDialog.innerHTML = `
    <div class="arraybox-reference-shell">
      <header class="arraybox-reference-header">
        <div>
          <p class="arraybox-reference-eyebrow">IN-APP REFERENCE</p>
          <h2 id="arraybox-reference-title">Dyalog APL keyboard layouts</h2>
          <code>dfns.dyalog.com/n_keyboards.htm</code>
        </div>
        <button class="arraybox-reference-close" type="button" aria-label="Close keyboard reference">
          Close <kbd>Esc</kbd>
        </button>
      </header>
      <iframe class="arraybox-reference-frame" title="Dyalog APL keyboard layouts"
        referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-forms"></iframe>
    </div>`;
  referenceFrame = referenceDialog.querySelector("iframe");
  referenceDialog.querySelector(".arraybox-reference-close")
    .addEventListener("click", closeDyalogReference);
  referenceDialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    closeDyalogReference();
  });
  referenceDialog.addEventListener("close", () => {
    referenceFrame.src = "about:blank";
    referenceReturnTarget?.focus({ preventScroll: true });
    referenceReturnTarget = null;
  });
  document.body.append(referenceDialog);
}

function openDyalogReference(returnTarget) {
  createDyalogReference();
  referenceReturnTarget = returnTarget;
  referenceFrame.src = DYALOG_LAYOUT_URL;
  if (!referenceDialog.open) referenceDialog.showModal();
  referenceDialog.querySelector(".arraybox-reference-close")
    .focus({ preventScroll: true });
}

function closeDyalogReference() {
  if (referenceDialog?.open) referenceDialog.close();
}

function postToParent(action) {
  window.parent.postMessage(
    { type: "monad-docs-array-keyboard", action },
    window.location.origin,
  );
}

export function isOpen() {
  return Boolean(keyboard?.isVisible());
}

export function open() {
  if (window.parent !== window) {
    postToParent("open");
    return true;
  }
  createKeyboard();
  if (!keyboard.isVisible()) keyboard.show();
  return true;
}

export function close() {
  if (window.parent !== window) {
    postToParent("close");
    return true;
  }
  if (keyboard?.isVisible()) keyboard.hide();
  else if (dialog?.open) dialog.close();
  return true;
}

export function toggle() {
  if (window.parent !== window) {
    postToParent("toggle");
    return true;
  }
  if (isOpen()) close();
  else open();
  return true;
}

window.MonadArrayKeyboard = Object.freeze({ open, close, toggle, isOpen });
