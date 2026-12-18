import { observeTextBlocks } from "./text-layout.js";

const stage = document.querySelector("#sigma-stage");
const detailsTitle = document.querySelector("#sigma-node-title");
const detailsCopy = document.querySelector("#sigma-node-description");
const controls = new Map(
  [...(stage?.querySelectorAll("[data-sigma-node]") || [])]
    .map((button) => [button.dataset.sigmaNode, button]),
);

const descriptions = Object.freeze({
  sum: {
    title: "A type that carries its dependency",
    copy: "The second component has type B(x), so its valid type depends on the first value x : A.",
  },
  domain: {
    title: "First choose a value x : A",
    copy: "The left branch is the domain. Its value determines which type appears on the right.",
  },
  family: {
    title: "Then provide y : B(x)",
    copy: "B is a family of types indexed by A; changing x may change the type required for y.",
  },
  pair: {
    title: "A value is a dependent pair",
    copy: "A pair contains x : A and y : B(x). The projections preserve that relationship.",
  },
});

function selectNode(name) {
  const description = descriptions[name];
  if (!description) return;
  for (const [key, button] of controls) {
    button.setAttribute("aria-pressed", String(key === name));
  }
  detailsTitle.textContent = description.title;
  detailsCopy.textContent = description.copy;
}

for (const [name, button] of controls) {
  button.addEventListener("click", () => selectNode(name));
}

const prose = document.querySelectorAll(
  ".portal-hero-lede, .sigma-node-detail p, .sigma-definition-note",
);
observeTextBlocks(prose);

function showStaticFallback() {
  stage.dataset.webgl = "unavailable";
  const resetButton = stage.querySelector("[data-sigma-reset]");
  if (resetButton) resetButton.hidden = true;
  const instruction = stage.querySelector(".sigma-stage-instruction");
  if (instruction) instruction.textContent = "Select a node to inspect the relationship.";
}

if (stage && "IntersectionObserver" in window) {
  let activated = false;
  const startWhenVisible = new IntersectionObserver((entries) => {
    if (activated || !entries.some((entry) => entry.isIntersecting)) return;
    activated = true;
    startWhenVisible.disconnect();
    void buildSigmaScene();
  }, { rootMargin: "140px" });
  startWhenVisible.observe(stage);
} else if (stage) {
  void buildSigmaScene();
}

async function buildSigmaScene() {
  let THREE;
  try {
    THREE = await import("./vendor/three/three.module.min.js");
  } catch {
    showStaticFallback();
    return;
  }

  if (!stage.isConnected) return;
  const width = stage.clientWidth;
  const height = stage.clientHeight;
  if (width < 2 || height < 2) return;

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: true,
      antialias: true,
      powerPreference: "low-power",
    });
  } catch {
    showStaticFallback();
    return;
  }

  const view = window;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 40);
  camera.position.set(0, 0, 7.4);
  const graph = new THREE.Group();
  scene.add(graph);
  renderer.setPixelRatio(Math.min(view.devicePixelRatio || 1, 1.5));
  renderer.setSize(width, height, false);
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.domElement.className = "sigma-stage-canvas";
  renderer.domElement.setAttribute("aria-hidden", "true");
  renderer.domElement.setAttribute("tabindex", "-1");
  stage.prepend(renderer.domElement);

  const positions = {
    sum: new THREE.Vector3(0, 1.25, 0),
    domain: new THREE.Vector3(-1.6, 0.08, 0.08),
    family: new THREE.Vector3(1.6, 0.08, -0.08),
    pair: new THREE.Vector3(0, -1.15, 0.18),
  };
  const nodes = new Map();
  const geometries = [];
  const materials = [];
  const lines = [
    ["sum", "domain"],
    ["sum", "family"],
    ["domain", "pair"],
    ["family", "pair"],
  ];

  function themeColor(name, fallback) {
    const value = getComputedStyle(stage).getPropertyValue(name).trim();
    return value || fallback;
  }

  function updatePalette() {
    const colors = {
      sum: themeColor("--sigma-root", "#bd5738"),
      domain: themeColor("--sigma-domain", "#28483a"),
      family: themeColor("--sigma-family", "#6d9d87"),
      pair: themeColor("--sigma-pair", "#c8dfc8"),
      edge: themeColor("--sigma-edge", "#9aa89a"),
    };
    for (const [name, node] of nodes) {
      node.material.color.set(colors[name]);
    }
    for (const material of materials.filter((item) => item.userData.sigmaEdge)) {
      material.color.set(colors.edge);
    }
    rootRingMaterial.color.set(colors.sum);
  }

  for (const name of Object.keys(positions)) {
    const geometry = new THREE.SphereGeometry(name === "sum" ? 0.17 : 0.13, 24, 18);
    const material = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.copy(positions[name]);
    graph.add(mesh);
    nodes.set(name, mesh);
    geometries.push(geometry);
    materials.push(material);
  }

  for (const [from, to] of lines) {
    const geometry = new THREE.BufferGeometry().setFromPoints([
      positions[from].clone(),
      positions[to].clone(),
    ]);
    const material = new THREE.LineBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.64,
    });
    material.userData.sigmaEdge = true;
    graph.add(new THREE.Line(geometry, material));
    geometries.push(geometry);
    materials.push(material);
  }

  const rootRingGeometry = new THREE.TorusGeometry(0.3, 0.008, 6, 64);
  const rootRingMaterial = new THREE.MeshBasicMaterial({
    color: themeColor("--sigma-root", "#bd5738"),
    transparent: true,
    opacity: 0.5,
  });
  const rootRing = new THREE.Mesh(rootRingGeometry, rootRingMaterial);
  rootRing.position.copy(positions.sum);
  graph.add(rootRing);
  geometries.push(rootRingGeometry);
  materials.push(rootRingMaterial);
  updatePalette();

  const labels = new Map(
    [...controls].map(([name, button]) => [name, button]),
  );
  let visible = true;
  let dragging = false;
  let pointerStart = null;
  let frame = 0;

  function positionLabels() {
    graph.updateMatrixWorld(true);
    for (const [name, button] of labels) {
      const point = positions[name].clone().applyMatrix4(graph.matrixWorld).project(camera);
      const x = (point.x * 0.5 + 0.5) * stage.clientWidth;
      const y = (-point.y * 0.5 + 0.5) * stage.clientHeight;
      button.style.left = `${x}px`;
      button.style.top = `${y}px`;
    }
  }

  function draw() {
    renderer.render(scene, camera);
    positionLabels();
  }

  function animate() {
    frame = 0;
    if (!visible || document.hidden || reducedMotion.matches) return;
    if (!dragging) {
      graph.rotation.y += 0.0009;
      rootRing.rotation.z += 0.0018;
    }
    draw();
    frame = view.requestAnimationFrame(animate);
  }

  function scheduleFrame() {
    if (!frame && visible && !document.hidden && !reducedMotion.matches) {
      frame = view.requestAnimationFrame(animate);
    } else if (reducedMotion.matches) {
      draw();
    }
  }

  function resize() {
    const nextWidth = stage.clientWidth;
    const nextHeight = stage.clientHeight;
    if (nextWidth < 2 || nextHeight < 2) return;
    camera.aspect = nextWidth / nextHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(nextWidth, nextHeight, false);
    draw();
  }

  let reducedMotion = view.matchMedia("(prefers-reduced-motion: reduce)");
  const resizeObserver = "ResizeObserver" in view ? new view.ResizeObserver(resize) : null;
  resizeObserver?.observe(stage);
  if (!resizeObserver) view.addEventListener("resize", resize, { passive: true });
  const visibilityObserver = "IntersectionObserver" in view
    ? new view.IntersectionObserver((entries) => {
      visible = entries.some((entry) => entry.isIntersecting);
      if (visible) scheduleFrame();
      else if (frame) {
        view.cancelAnimationFrame(frame);
        frame = 0;
      }
    }, { rootMargin: "120px" })
    : null;
  visibilityObserver?.observe(stage);

  renderer.domElement.addEventListener("pointerdown", (event) => {
    dragging = true;
    pointerStart = { x: event.clientX, y: event.clientY };
    renderer.domElement.setPointerCapture(event.pointerId);
  });
  renderer.domElement.addEventListener("pointermove", (event) => {
    if (!dragging || !pointerStart) return;
    const dx = event.clientX - pointerStart.x;
    const dy = event.clientY - pointerStart.y;
    graph.rotation.y += dx * 0.006;
    graph.rotation.x = THREE.MathUtils.clamp(graph.rotation.x + dy * 0.004, -0.52, 0.52);
    pointerStart = { x: event.clientX, y: event.clientY };
    draw();
  });
  const stopDragging = () => {
    dragging = false;
    pointerStart = null;
    scheduleFrame();
  };
  renderer.domElement.addEventListener("pointerup", stopDragging);
  renderer.domElement.addEventListener("pointercancel", stopDragging);
  stage.querySelector("[data-sigma-reset]")?.addEventListener("click", () => {
    graph.rotation.set(0, 0, 0);
    draw();
    scheduleFrame();
  });
  const themeObserver = new MutationObserver(updatePalette);
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  reducedMotion.addEventListener?.("change", scheduleFrame);
  document.addEventListener("visibilitychange", scheduleFrame);
  view.addEventListener("pagehide", (event) => {
    if (frame) view.cancelAnimationFrame(frame);
    frame = 0;
    if (event.persisted) return;
    resizeObserver?.disconnect();
    if (!resizeObserver) view.removeEventListener("resize", resize);
    visibilityObserver?.disconnect();
    themeObserver.disconnect();
    for (const geometry of geometries) geometry.dispose();
    for (const material of materials) material.dispose();
    renderer.dispose();
    renderer.domElement.remove();
  });
  view.addEventListener("pageshow", (event) => {
    if (event.persisted) scheduleFrame();
  });

  stage.dataset.webgl = "ready";
  draw();
  scheduleFrame();
}
