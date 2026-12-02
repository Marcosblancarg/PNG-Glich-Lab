/**
 * static/js/viewport.js
 * Manages zoom (wheel + buttons), drag-to-pan, split wipe, side-by-side,
 * spacebar peek-original, and 2x2 variants explorer.
 */

window.StudioViewport = (function () {
  let zoom = 1.0;
  let panX = 0;
  let panY = 0;
  let isPanning = false;
  let panStartX = 0;
  let panStartY = 0;

  let splitPct = 50;
  let isDraggingSplit = false;
  let viewMode = "glitch"; // glitch | split | side | original | variants
  let isPeekingOriginal = false;

  const els = {};
  let onVariantSelected = null;
  let onModeChanged = null;

  function init(callbacks = {}) {
    onVariantSelected = callbacks.onVariantSelected || null;
    onModeChanged = callbacks.onModeChanged || null;

    els.viewport = document.getElementById("canvasViewport");
    els.stage = document.getElementById("canvasStage");
    els.panZoom = document.getElementById("panZoomContainer");
    els.previewImg = document.getElementById("previewImg");
    els.splitContainer = document.getElementById("splitContainer");
    els.splitOriginalImg = document.getElementById("splitOriginalImg");
    els.splitGlitchImg = document.getElementById("splitGlitchImg");
    els.splitSliderLine = document.getElementById("splitSliderLine");
    els.sideBySideView = document.getElementById("sideBySideView");
    els.sideOriginalImg = document.getElementById("sideOriginalImg");
    els.sideGlitchImg = document.getElementById("sideGlitchImg");
    els.variantsView = document.getElementById("variantsView");
    els.variantsGrid = document.getElementById("variantsGrid");
    els.zoomReadout = document.getElementById("zoomReadout");
    els.peekBadge = document.getElementById("peekOriginalBadge");

    // Mode buttons
    document.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        setViewMode(btn.dataset.mode);
      });
    });

    // Zoom buttons
    document.getElementById("zoomInBtn")?.addEventListener("click", () => setZoom(zoom * 1.2));
    document.getElementById("zoomOutBtn")?.addEventListener("click", () => setZoom(zoom / 1.2));
    document.getElementById("zoomFitBtn")?.addEventListener("click", resetView);
    document.getElementById("zoom100Btn")?.addEventListener("click", () => {
      panX = 0;
      panY = 0;
      setZoom(1.0);
    });

    // Wheel zoom on canvas stage
    els.stage?.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.12 : 0.89;
        setZoom(zoom * factor);
      },
      { passive: false }
    );

    // Drag to pan
    els.stage?.addEventListener("mousedown", (e) => {
      if (isDraggingSplit || e.target.closest("#splitSliderLine")) return;
      if (e.button !== 0) return;
      isPanning = true;
      panStartX = e.clientX - panX;
      panStartY = e.clientY - panY;
      els.stage.classList.add("dragging");
    });

    window.addEventListener("mousemove", (e) => {
      if (isDraggingSplit) {
        const rect = els.splitContainer.getBoundingClientRect();
        if (rect.width > 0) {
          const pct = ((e.clientX - rect.left) / rect.width) * 100;
          updateSplit(pct);
        }
        return;
      }
      if (!isPanning) return;
      panX = e.clientX - panStartX;
      panY = e.clientY - panStartY;
      applyTransform();
    });

    window.addEventListener("mouseup", () => {
      isPanning = false;
      isDraggingSplit = false;
      els.stage?.classList.remove("dragging");
    });

    // Split slider dragging
    els.splitSliderLine?.addEventListener("mousedown", (e) => {
      e.stopPropagation();
      isDraggingSplit = true;
    });
    els.splitSliderLine?.addEventListener("touchstart", (e) => {
      e.stopPropagation();
      isDraggingSplit = true;
    });
    window.addEventListener("touchend", () => {
      isDraggingSplit = false;
    });
    window.addEventListener("touchmove", (e) => {
      if (!isDraggingSplit || !e.touches.length) return;
      const rect = els.splitContainer.getBoundingClientRect();
      if (rect.width > 0) {
        const pct = ((e.touches[0].clientX - rect.left) / rect.width) * 100;
        updateSplit(pct);
      }
    });

    // Double-click stage resets zoom & pan
    els.stage?.addEventListener("dblclick", resetView);
  }

  function setZoom(newZoom) {
    zoom = Math.max(0.25, Math.min(5.0, newZoom));
    applyTransform();
  }

  function resetView() {
    zoom = 1.0;
    panX = 0;
    panY = 0;
    applyTransform();
  }

  function applyTransform() {
    if (els.panZoom) {
      els.panZoom.style.transform = `translate(${panX}px, ${panY}px) scale(${zoom})`;
    }
    if (els.zoomReadout) {
      els.zoomReadout.textContent = `${Math.round(zoom * 100)}%`;
    }
  }

  function updateSplit(pct) {
    splitPct = Math.max(0, Math.min(100, pct));
    if (els.splitSliderLine) {
      els.splitSliderLine.style.left = `${splitPct}%`;
    }
    if (els.splitGlitchImg) {
      els.splitGlitchImg.style.clipPath = `polygon(${splitPct}% 0, 100% 0, 100% 100%, ${splitPct}% 100%)`;
    }
  }

  function setViewMode(mode, silent = false) {
    viewMode = mode;
    document.querySelectorAll(".mode-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === mode);
    });
    if (!silent && onModeChanged) onModeChanged(mode);
  }

  function getViewMode() {
    return viewMode;
  }

  function setPeekOriginal(active, originalUrl, glitchUrl) {
    if (isPeekingOriginal === active) return;
    isPeekingOriginal = active;
    els.peekBadge?.classList.toggle("active", active);
    updateDisplay(originalUrl, glitchUrl);
  }

  function setAlphaGrid(enabled) {
    els.viewport?.classList.toggle("alpha-grid", !!enabled);
  }

  function updateDisplay(originalUrl, glitchUrl) {
    if (!originalUrl) return;
    const effectiveGlitch = glitchUrl || originalUrl;

    els.stage.style.display = "none";
    els.sideBySideView.style.display = "none";
    els.variantsView.style.display = "none";

    if (viewMode === "variants") {
      els.variantsView.style.display = "flex";
      return;
    }

    if (viewMode === "side") {
      els.sideBySideView.style.display = "grid";
      els.sideOriginalImg.src = originalUrl;
      els.sideGlitchImg.src = effectiveGlitch;
      return;
    }

    els.stage.style.display = "flex";

    if (viewMode === "split" && !isPeekingOriginal) {
      els.previewImg.style.display = "none";
      els.splitContainer.style.display = "block";
      els.splitOriginalImg.src = originalUrl;
      els.splitGlitchImg.src = effectiveGlitch;
      updateSplit(splitPct);
    } else {
      els.splitContainer.style.display = "none";
      els.previewImg.style.display = "block";
      els.previewImg.src = viewMode === "original" || isPeekingOriginal ? originalUrl : effectiveGlitch;
    }
  }

  function renderVariantsGrid(variants) {
    if (!els.variantsGrid) return;
    els.variantsGrid.innerHTML = "";

    variants.forEach((v, idx) => {
      const card = document.createElement("div");
      card.className = "variant-card";
      card.innerHTML = `
        <img src="${v.image_data}" alt="Variante ${idx + 1}" draggable="false">
        <div class="variant-meta">
          <span>#${idx + 1} · SEED ${v.seed} · ${v.intensity}% · ${v.effects_applied.length} FX</span>
          <span class="variant-apply-pill">USAR ESTA</span>
        </div>
      `;
      card.addEventListener("click", () => {
        if (onVariantSelected) onVariantSelected(v);
      });
      els.variantsGrid.appendChild(card);
    });
  }

  return {
    init,
    setZoom,
    resetView,
    setViewMode,
    getViewMode,
    setPeekOriginal,
    setAlphaGrid,
    updateDisplay,
    renderVariantsGrid,
  };
})();
