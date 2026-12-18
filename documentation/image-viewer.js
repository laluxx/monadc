(() => {
  const dialog = document.createElement("dialog");
  dialog.className = "site-image-viewer";
  dialog.setAttribute("aria-labelledby", "site-image-viewer-title");
  dialog.setAttribute("aria-describedby", "site-image-viewer-caption");

  const header = document.createElement("header");
  header.className = "site-image-viewer-header";
  const heading = document.createElement("div");
  heading.className = "site-image-viewer-heading";
  const eyebrow = document.createElement("p");
  eyebrow.className = "eyebrow";
  eyebrow.textContent = "IMAGE PREVIEW";
  const title = document.createElement("h2");
  title.id = "site-image-viewer-title";
  title.textContent = "Image preview";
  const caption = document.createElement("p");
  caption.id = "site-image-viewer-caption";
  caption.className = "site-image-viewer-caption";
  heading.append(eyebrow, title, caption);
  const closeButton = document.createElement("button");
  closeButton.type = "button";
  closeButton.className = "site-image-viewer-close";
  closeButton.setAttribute("aria-label", "Close image viewer");
  closeButton.textContent = "×";
  header.append(heading, closeButton);

  const stage = document.createElement("div");
  stage.className = "site-image-viewer-stage";
  stage.tabIndex = 0;
  stage.setAttribute("aria-label", "Image canvas; use plus and minus to zoom, and drag to pan");
  const canvas = document.createElement("div");
  canvas.className = "site-image-viewer-canvas";
  const image = document.createElement("img");
  image.className = "site-image-viewer-image";
  canvas.append(image);
  stage.append(canvas);

  const footer = document.createElement("footer");
  footer.className = "site-image-viewer-footer";
  const status = document.createElement("span");
  status.className = "site-image-viewer-status";
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  const controls = document.createElement("div");
  controls.className = "site-image-viewer-controls";
  const original = document.createElement("a");
  original.className = "site-image-viewer-original";
  original.textContent = "Open original";
  original.target = "_blank";
  original.rel = "noopener noreferrer";
  const zoomOut = makeButton("−", "Zoom out", "zoom-out");
  const fitButton = makeButton("Fit", "Fit image to the viewer", "fit");
  const actualButton = makeButton("1:1", "Show the image at its natural size", "actual");
  const zoomIn = makeButton("+", "Zoom in", "zoom-in");
  controls.append(original, zoomOut, fitButton, actualButton, zoomIn);
  footer.append(status, controls);
  dialog.append(header, stage, footer);
  document.body.append(dialog);

  let scale = 1;
  let fitScale = 1;
  let fitOnResize = true;
  let pointerDrag = null;
  let returnFocus = null;

  function makeButton(text, label, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "site-image-viewer-control";
    button.textContent = text;
    button.setAttribute("aria-label", label);
    button.dataset.action = action;
    return button;
  }

  function updateStatus() {
    if (!image.naturalWidth || !image.naturalHeight) {
      status.textContent = "Loading image…";
      return;
    }
    status.textContent = `${image.naturalWidth} × ${image.naturalHeight} · ${Math.round(scale * 100)}%`;
  }

  function setScale(nextScale, center = true) {
    if (!image.naturalWidth || !image.naturalHeight) return;
    const previousWidth = Math.max(1, Number.parseFloat(image.style.width) || image.naturalWidth * scale);
    const previousHeight = Math.max(1, Number.parseFloat(image.style.height) || image.naturalHeight * scale);
    const centerX = center ? (stage.scrollLeft + stage.clientWidth / 2) / previousWidth : 0;
    const centerY = center ? (stage.scrollTop + stage.clientHeight / 2) / previousHeight : 0;
    scale = Math.max(0.08, Math.min(8, nextScale));
    image.style.width = `${Math.round(image.naturalWidth * scale)}px`;
    image.style.height = `${Math.round(image.naturalHeight * scale)}px`;
    fitOnResize = Math.abs(scale - fitScale) < 0.005;
    requestAnimationFrame(() => {
      if (center) {
        stage.scrollLeft = Math.max(0, centerX * image.offsetWidth - stage.clientWidth / 2);
        stage.scrollTop = Math.max(0, centerY * image.offsetHeight - stage.clientHeight / 2);
      }
      updateStatus();
    });
  }

  function fitImage() {
    if (!image.naturalWidth || !image.naturalHeight) return;
    const availableWidth = Math.max(1, stage.clientWidth - 52);
    const availableHeight = Math.max(1, stage.clientHeight - 52);
    fitScale = Math.min(1, availableWidth / image.naturalWidth, availableHeight / image.naturalHeight);
    scale = fitScale;
    fitOnResize = true;
    image.style.width = `${Math.max(1, Math.round(image.naturalWidth * scale))}px`;
    image.style.height = `${Math.max(1, Math.round(image.naturalHeight * scale))}px`;
    stage.scrollTo(0, 0);
    updateStatus();
  }

  function open(options = {}) {
    const source = typeof options === "string" ? options : options.src;
    if (typeof source !== "string" || !source.trim()) return false;
    let url;
    try {
      url = new URL(source, document.baseURI);
    } catch {
      return false;
    }
    if (!["http:", "https:", "blob:", "data:"].includes(url.protocol)) return false;

    returnFocus = document.activeElement;
    title.textContent = options.title || "Image preview";
    caption.textContent = options.caption || options.alt || "";
    image.alt = options.alt || options.caption || "Documentation image";
    image.removeAttribute("style");
    image.src = url.href;
    original.href = url.href;
    status.textContent = "Loading image…";
    fitOnResize = true;
    if (!dialog.open) {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    }
    closeButton.focus({ preventScroll: true });
    if (image.complete && image.naturalWidth) requestAnimationFrame(fitImage);
    return true;
  }

  function close() {
    if (typeof dialog.close === "function" && dialog.open) dialog.close();
    else dialog.removeAttribute("open");
  }

  image.addEventListener("load", () => requestAnimationFrame(fitImage));
  image.addEventListener("error", () => { status.textContent = "This image could not be loaded."; });
  closeButton.addEventListener("click", close);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) close();
    const button = event.target.closest?.("[data-action]");
    if (!button) return;
    if (button.dataset.action === "zoom-in") setScale(scale * 1.25);
    else if (button.dataset.action === "zoom-out") setScale(scale / 1.25);
    else if (button.dataset.action === "actual") setScale(1, false);
    else if (button.dataset.action === "fit") fitImage();
  });
  dialog.addEventListener("close", () => {
    image.removeAttribute("src");
    image.removeAttribute("style");
    pointerDrag = null;
    returnFocus?.focus?.({ preventScroll: true });
    returnFocus = null;
  });
  dialog.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      setScale(scale * 1.25);
    } else if (event.key === "-") {
      event.preventDefault();
      setScale(scale / 1.25);
    } else if (event.key === "0") {
      event.preventDefault();
      fitImage();
    } else if (event.key === "1") {
      event.preventDefault();
      setScale(1, false);
    } else if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(event.key)) {
      event.preventDefault();
      stage.scrollBy({
        left: event.key === "ArrowLeft" ? -100 : event.key === "ArrowRight" ? 100 : 0,
        top: event.key === "ArrowUp" ? -100 : event.key === "ArrowDown" ? 100 : 0,
        behavior: "smooth",
      });
    }
  });
  stage.addEventListener("wheel", (event) => {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    setScale(scale * (event.deltaY < 0 ? 1.12 : 1 / 1.12));
  }, { passive: false });
  stage.addEventListener("pointerdown", (event) => {
    if (stage.scrollWidth <= stage.clientWidth && stage.scrollHeight <= stage.clientHeight) return;
    pointerDrag = { x: event.clientX, y: event.clientY, left: stage.scrollLeft, top: stage.scrollTop };
    stage.setPointerCapture(event.pointerId);
    stage.classList.add("is-panning");
  });
  stage.addEventListener("pointermove", (event) => {
    if (!pointerDrag) return;
    stage.scrollLeft = pointerDrag.left - (event.clientX - pointerDrag.x);
    stage.scrollTop = pointerDrag.top - (event.clientY - pointerDrag.y);
  });
  const stopPanning = () => {
    pointerDrag = null;
    stage.classList.remove("is-panning");
  };
  stage.addEventListener("pointerup", stopPanning);
  stage.addEventListener("pointercancel", stopPanning);
  window.addEventListener("resize", () => {
    if (dialog.open && fitOnResize) fitImage();
  }, { passive: true });

  document.addEventListener("click", (event) => {
    const target = event.target;
    const imageTarget = target?.nodeType === 1 ? target.closest("img") : null;
    if (!imageTarget || imageTarget.closest(".site-image-viewer, [data-image-viewer='off']")) return;
    event.preventDefault();
    event.stopPropagation();
    open({
      src: imageTarget.currentSrc || imageTarget.src,
      alt: imageTarget.alt,
      caption: imageTarget.closest("figure")?.querySelector("figcaption")?.textContent.trim() || "",
      title: imageTarget.alt || "Image preview",
    });
  }, true);

  window.MonadImageViewer = Object.freeze({ open, close });
})();
