/**
 * static/js/app.js
 * Main coordinator for Glitch Art Studio v2.0 (16:9 Workstation).
 * Handles image sessions, fast JSON rendering, history filmstrip + undo/redo,
 * feedback loop commits, clipboard copy, recipe import/export, and animated GIF/WebP export.
 */

document.addEventListener("DOMContentLoaded", () => {
  // ==================== CENTRAL STATE ====================
  const state = {
    rootImageId: null,
    rootPreviewUrl: null,
    activeImageId: null,
    activeOriginalUrl: null,
    currentGlitchUrl: null,
    hasAlpha: false,
    feedbackLayers: 0,

    intensity: 80,
    seed: null,
    opacity: 100,
    blendMode: "normal",
    preserveAlpha: false,
    previewMaxSize: 1280,
    chain: [], // [{id, strength}]
    locks: {}, // {effectId: 'on' | 'off'}
    isSeedLocked: false,
    isIntensityLocked: false,
    autoRender: true,
    activePresetId: null,
    variantsMode: "mutate",

    // History & Undo/Redo
    history: [], // [{id, thumb, seed, intensity, opacity, blendMode, preserveAlpha, chain, fav, activeImageId, feedbackLayers}]
    historyIndex: -1,
    showOnlyFavs: false,
  };

  let isRendering = false;
  let pendingRender = false;
  let debounceTimer = null;

  // DOM refs
  const dropzoneOverlay = document.getElementById("dropzoneOverlay");
  const fileInput = document.getElementById("fileInput");
  const renderPill = document.getElementById("renderPill");
  const loadingOverlay = document.getElementById("loadingOverlay");
  const loadingText = document.getElementById("loadingText");
  const hudRes = document.getElementById("hudRes");
  const hudLatency = document.getElementById("hudLatency");
  const hudEffects = document.getElementById("hudEffects");
  const hudAlpha = document.getElementById("hudAlpha");
  const btnUndo = document.getElementById("btnUndo");
  const btnRedo = document.getElementById("btnRedo");
  const btnFeedbackCommit = document.getElementById("btnFeedbackCommit");
  const btnRevertRoot = document.getElementById("btnRevertRoot");
  const feedbackBadge = document.getElementById("feedbackBadge");
  const feedbackLayerNum = document.getElementById("feedbackLayerNum");

  // ==================== TOAST HELPER ====================
  function showToast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type === "error" ? "toast-error" : type === "success" ? "toast-success" : ""}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s";
      setTimeout(() => el.remove(), 260);
    }, 2600);
  }

  function setBlockingLoader(active, text = "PROCESANDO...") {
    if (loadingText) loadingText.textContent = text;
    loadingOverlay?.classList.toggle("active", active);
  }

  // ==================== INIT SUBMODULES ====================
  StudioViewport.init({
    onModeChanged: (mode) => {
      StudioViewport.updateDisplay(state.activeOriginalUrl, state.currentGlitchUrl);
      if (mode === "variants" && state.activeImageId) {
        generateVariants();
      }
    },
    onVariantSelected: (variant) => {
      state.seed = variant.seed;
      state.intensity = variant.intensity;
      state.chain = variant.chain.map((c) => ({ ...c }));
      state.blendMode = variant.blend_mode || "normal";
      state.opacity = variant.opacity ?? 100;
      state.activePresetId = null;

      StudioControls.syncGlobalControls(state);
      StudioControls.renderEffectsList();
      StudioControls.renderChainList();
      StudioControls.renderPresetsStrip();

      StudioViewport.setViewMode("glitch");
      renderCurrent(true);
      showToast("Variante aplicada al lienzo principal", "success");
    },
  });

  StudioControls.init({
    getState: () => state,
    showToast,
    onChange: (immediate) => {
      if (!state.activeImageId) return;
      if (state.autoRender) {
        scheduleRender(immediate ? 40 : 180);
      }
    },
    onTriggerRender: () => {
      if (!state.activeImageId) {
        showToast("Primero carga una imagen (o pulsa ✨ Prueba)");
        return;
      }
      renderCurrent(true);
    },
    onPresetApply: (preset) => {
      state.intensity = preset.intensity ?? 80;
      state.opacity = preset.opacity ?? 100;
      state.blendMode = preset.blend_mode || "normal";
      state.chain = (preset.chain || []).map((c) => ({ id: c.id, strength: c.strength ?? 75 }));
      state.activePresetId = preset.id;
      if (!state.isSeedLocked) {
        state.seed = StudioControls.generateSeed();
      }
      StudioControls.syncGlobalControls(state);
      StudioControls.renderEffectsList();
      StudioControls.renderChainList();
      StudioControls.renderPresetsStrip();
      showToast(`Receta aplicada: ${preset.name}`);
      if (state.activeImageId) renderCurrent(true);
    },
    onOpenVariants: () => {
      if (!state.activeImageId) {
        showToast("Primero carga una imagen para generar variantes");
        return;
      }
      StudioViewport.setViewMode("variants");
      generateVariants();
    },
  });

  // ==================== LOAD CATALOG ====================
  async function loadCatalog() {
    try {
      const res = await fetch("/api/catalog");
      const data = await res.json();
      // Initialize default chain from defaults
      state.chain = data.effects
        .filter((e) => e.default)
        .map((e) => ({ id: e.id, strength: e.default_strength || 70 }));
      state.seed = StudioControls.generateSeed();

      StudioControls.setCatalog(data);
      StudioControls.syncGlobalControls(state);
    } catch (err) {
      showToast("Error cargando el catálogo de efectos", "error");
    }
  }
  loadCatalog();

  // ==================== IMAGE UPLOAD & INGESTION ====================
  async function uploadImageFile(file) {
    if (!file || !file.type.startsWith("image/")) {
      showToast("Selecciona un archivo de imagen válido (PNG, JPG, WEBP...)", "error");
      return;
    }

    setBlockingLoader(true, "CARGANDO IMAGEN...");
    try {
      const formData = new FormData();
      formData.append("image", file);

      const res = await fetch("/api/upload", { method: "POST", body: formData });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "No se pudo subir la imagen");
      }

      const data = await res.json();
      state.rootImageId = data.image_id;
      state.rootPreviewUrl = data.preview_data;
      state.activeImageId = data.image_id;
      state.activeOriginalUrl = data.preview_data;
      state.currentGlitchUrl = data.preview_data;
      state.hasAlpha = !!data.has_alpha;
      state.feedbackLayers = 0;

      // Auto-enable alpha preservation if PNG has transparency
      state.preserveAlpha = state.hasAlpha;
      const alphaToggle = document.getElementById("preserveAlphaToggle");
      if (alphaToggle) alphaToggle.checked = state.preserveAlpha;
      StudioViewport.setAlphaGrid(state.preserveAlpha);

      if (hudRes) hudRes.innerHTML = `RES <strong>${data.width}×${data.height}</strong>`;
      if (hudAlpha) hudAlpha.style.display = state.hasAlpha ? "inline" : "none";

      dropzoneOverlay.style.display = "none";
      updateFeedbackUI();
      StudioViewport.resetView();
      if (StudioViewport.getViewMode() === "variants") {
        StudioViewport.setViewMode("glitch", true);
      }
      StudioViewport.updateDisplay(state.activeOriginalUrl, state.currentGlitchUrl);

      // Clear history for new root image
      state.history = [];
      state.historyIndex = -1;
      renderHistoryFilmstrip();

      showToast(`Imagen cargada (${data.width}×${data.height})`, "success");
      await renderCurrent(true);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBlockingLoader(false);
    }
  }

  // Drag & drop + Paste + Browse
  ["dragenter", "dragover"].forEach((ev) => {
    window.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzoneOverlay?.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((ev) => {
    window.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzoneOverlay?.classList.remove("dragover");
    });
  });
  window.addEventListener("drop", (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file && file.type.startsWith("image/")) {
      uploadImageFile(file);
    }
  });
  window.addEventListener("paste", (e) => {
    const items = e.clipboardData?.items || [];
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        uploadImageFile(item.getAsFile());
        break;
      }
    }
  });

  document.getElementById("btnBrowse")?.addEventListener("click", () => fileInput.click());
  document.getElementById("btnChangeImage")?.addEventListener("click", () => fileInput.click());
  fileInput?.addEventListener("change", (e) => {
    if (e.target.files?.[0]) {
      uploadImageFile(e.target.files[0]);
      fileInput.value = "";
    }
  });

  // Procedural Cyberpunk Sample Generator
  function loadCyberpunkSample() {
    const c = document.createElement("canvas");
    c.width = 960;
    c.height = 540;
    const ctx = c.getContext("2d");

    // Sky gradient
    const sky = ctx.createLinearGradient(0, 0, 0, 540);
    sky.addColorStop(0, "#050714");
    sky.addColorStop(0.38, "#290a46");
    sky.addColorStop(0.62, "#b8005c");
    sky.addColorStop(0.72, "#ff6a00");
    sky.addColorStop(1, "#0b081a");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, 960, 540);

    // Stars
    for (let i = 0; i < 90; i++) {
      ctx.fillStyle = `rgba(255,255,255,${0.25 + Math.random() * 0.7})`;
      ctx.fillRect(Math.random() * 960, Math.random() * 240, 2, 2);
    }

    // Synthwave striped sun
    const sunGrad = ctx.createLinearGradient(0, 120, 0, 350);
    sunGrad.addColorStop(0, "#fff066");
    sunGrad.addColorStop(0.55, "#ff3c78");
    sunGrad.addColorStop(1, "#a800ff");
    ctx.save();
    ctx.beginPath();
    ctx.arc(480, 255, 115, 0, Math.PI * 2);
    ctx.clip();
    ctx.fillStyle = sunGrad;
    ctx.fillRect(350, 130, 260, 260);
    ctx.fillStyle = "#290a46";
    for (let y = 250; y < 370; y += 16) {
      ctx.fillRect(350, y, 260, 5 + (y - 250) * 0.04);
    }
    ctx.restore();

    // Neon city skyline silhouette
    ctx.fillStyle = "#080914";
    const buildings = [
      [0, 260, 75], [70, 210, 60], [125, 240, 55], [175, 180, 70],
      [240, 250, 50], [670, 235, 65], [730, 175, 72], [800, 225, 65],
      [860, 195, 100],
    ];
    buildings.forEach(([x, y, w]) => {
      ctx.fillRect(x, y, w, 340 - y);
      // Glowing windows
      ctx.fillStyle = Math.random() > 0.5 ? "#00f3ff" : "#ff0066";
      for (let wy = y + 12; wy < 325; wy += 16) {
        for (let wx = x + 10; wx < x + w - 12; wx += 14) {
          if ((wx + wy) % 3 !== 0) ctx.fillRect(wx, wy, 6, 8);
        }
      }
      ctx.fillStyle = "#080914";
    });

    // Horizon perspective grid
    ctx.fillStyle = "#080614";
    ctx.fillRect(0, 340, 960, 200);
    ctx.strokeStyle = "#00f3ff";
    ctx.lineWidth = 1.6;
    for (let i = 0; i <= 12; i++) {
      const y = 340 + Math.pow(i / 12, 1.8) * 200;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(960, y);
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(255, 0, 128, 0.75)";
    for (let x = -400; x <= 1360; x += 65) {
      ctx.beginPath();
      ctx.moveTo(480, 340);
      ctx.lineTo(x, 540);
      ctx.stroke();
    }

    // Neon title
    ctx.font = "900 44px Orbitron, monospace";
    ctx.textAlign = "center";
    ctx.fillStyle = "#00f3ff";
    ctx.shadowColor = "#00f3ff";
    ctx.shadowBlur = 18;
    ctx.fillText("NEON // PROTOCOL 2099", 480, 95);

    c.toBlob((blob) => {
      const file = new File([blob], "cyberpunk_protocol.png", { type: "image/png" });
      uploadImageFile(file);
    }, "image/png");
  }

  document.getElementById("loadSampleLink")?.addEventListener("click", loadCyberpunkSample);
  document.getElementById("btnHeaderSample")?.addEventListener("click", loadCyberpunkSample);

  // ==================== FAST SESSION RENDERING ====================
  function scheduleRender(delay = 160) {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => renderCurrent(true), delay);
  }

  async function renderCurrent(pushToHistory = true) {
    if (!state.activeImageId) return;
    if (isRendering) {
      pendingRender = true;
      return;
    }

    isRendering = true;
    renderPill?.classList.add("active");

    try {
      const payload = {
        image_id: state.activeImageId,
        intensity: state.intensity,
        seed: state.seed || StudioControls.generateSeed(),
        chain: state.chain,
        opacity: state.opacity,
        blend_mode: state.blendMode,
        preserve_alpha: state.preserveAlpha,
        max_size: state.previewMaxSize,
        preview_format: "webp",
      };

      const res = await fetch("/api/render", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Error en renderizado");
      }

      const data = await res.json();
      state.seed = data.seed;
      state.currentGlitchUrl = data.image_data;

      const seedInput = document.getElementById("seedInput");
      if (seedInput) seedInput.value = data.seed;

      if (hudLatency) hudLatency.innerHTML = `TIEMPO <strong>${data.elapsed_ms} ms</strong>`;
      if (hudEffects) hudEffects.innerHTML = `CADENA <strong>${data.effects_applied.length} FX</strong>`;

      StudioViewport.updateDisplay(state.activeOriginalUrl, state.currentGlitchUrl);

      if (pushToHistory) {
        pushHistorySnapshot(data.image_data);
      }
      if (btnFeedbackCommit) btnFeedbackCommit.disabled = false;
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      isRendering = false;
      renderPill?.classList.remove("active");
      if (pendingRender) {
        pendingRender = false;
        renderCurrent(true);
      }
    }
  }

  // ==================== 2x2 VARIANTS EXPLORER ====================
  async function generateVariants() {
    if (!state.activeImageId) return;
    setBlockingLoader(true, "GENERANDO 4 VARIANTES...");
    try {
      const lockedOn = Object.entries(state.locks)
        .filter(([, v]) => v === "on")
        .map(([k]) => k);
      const lockedOff = Object.entries(state.locks)
        .filter(([, v]) => v === "off")
        .map(([k]) => k);

      const res = await fetch("/api/variants", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: state.activeImageId,
          count: 4,
          mode: state.variantsMode,
          intensity: state.intensity,
          chain: state.chain,
          locked_on: lockedOn,
          locked_off: lockedOff,
          opacity: state.opacity,
          blend_mode: state.blendMode,
          preserve_alpha: state.preserveAlpha,
          max_size: 560,
        }),
      });
      if (!res.ok) throw new Error("No se pudieron generar variantes");
      const data = await res.json();
      StudioViewport.renderVariantsGrid(data.variants);
      if (hudLatency) hudLatency.innerHTML = `TIEMPO <strong>${data.elapsed_ms} ms (4×)</strong>`;
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBlockingLoader(false);
    }
  }

  document.querySelectorAll(".vmode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".vmode-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.variantsMode = btn.dataset.vmode;
      generateVariants();
    });
  });
  document.getElementById("btnRegenVariants")?.addEventListener("click", generateVariants);

  // ==================== FEEDBACK LOOP (RE-GLITCH ON TOP) ====================
  function updateFeedbackUI() {
    if (btnFeedbackCommit) btnFeedbackCommit.disabled = !state.activeImageId;
    if (btnRevertRoot) btnRevertRoot.style.display = state.feedbackLayers > 0 ? "inline-flex" : "none";
    if (feedbackBadge) feedbackBadge.style.display = state.feedbackLayers > 0 ? "block" : "none";
    if (feedbackLayerNum) feedbackLayerNum.textContent = state.feedbackLayers;
  }

  btnFeedbackCommit?.addEventListener("click", async () => {
    if (!state.activeImageId) return;
    setBlockingLoader(true, "CONSOLIDANDO CAPA FEEDBACK...");
    try {
      const res = await fetch("/api/commit-feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: state.activeImageId,
          intensity: state.intensity,
          seed: state.seed,
          chain: state.chain,
          opacity: state.opacity,
          blend_mode: state.blendMode,
          preserve_alpha: state.preserveAlpha,
          max_size: 0,
        }),
      });
      if (!res.ok) throw new Error("Error al consolidar capa feedback");
      const data = await res.json();
      state.activeImageId = data.image_id;
      state.activeOriginalUrl = data.preview_data;
      state.currentGlitchUrl = data.preview_data;
      state.feedbackLayers += 1;

      if (!state.isSeedLocked) {
        state.seed = StudioControls.generateSeed();
        StudioControls.syncGlobalControls(state);
      }
      updateFeedbackUI();
      showToast(`Capa Feedback #${state.feedbackLayers} lista — aplicando nuevo glitch encima`, "success");
      await renderCurrent(true);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBlockingLoader(false);
    }
  });

  btnRevertRoot?.addEventListener("click", () => {
    if (!state.rootImageId) return;
    state.activeImageId = state.rootImageId;
    state.activeOriginalUrl = state.rootPreviewUrl;
    state.feedbackLayers = 0;
    updateFeedbackUI();
    showToast("Volviste a la imagen original real");
    renderCurrent(true);
  });

  // ==================== HISTORY FILMSTRIP + UNDO/REDO ====================
  function pushHistorySnapshot(thumbUrl) {
    // Drop forward redo branch if user diverged
    if (state.historyIndex < state.history.length - 1) {
      state.history = state.history.slice(0, state.historyIndex + 1);
    }

    const snap = {
      id: Date.now() + Math.random(),
      thumb: thumbUrl,
      seed: state.seed,
      intensity: state.intensity,
      opacity: state.opacity,
      blendMode: state.blendMode,
      preserveAlpha: state.preserveAlpha,
      chain: state.chain.map((c) => ({ ...c })),
      activeImageId: state.activeImageId,
      activeOriginalUrl: state.activeOriginalUrl,
      feedbackLayers: state.feedbackLayers,
      fav: false,
    };

    state.history.push(snap);
    if (state.history.length > 30) {
      // Keep favorites when trimming oldest non-fav
      const idxToDrop = state.history.findIndex((h) => !h.fav);
      state.history.splice(idxToDrop >= 0 ? idxToDrop : 0, 1);
    }
    state.historyIndex = state.history.length - 1;
    renderHistoryFilmstrip();
  }

  function restoreHistoryIndex(idx) {
    const snap = state.history[idx];
    if (!snap) return;
    state.historyIndex = idx;
    state.seed = snap.seed;
    state.intensity = snap.intensity;
    state.opacity = snap.opacity;
    state.blendMode = snap.blendMode;
    state.preserveAlpha = snap.preserveAlpha;
    state.chain = snap.chain.map((c) => ({ ...c }));
    state.activeImageId = snap.activeImageId;
    state.activeOriginalUrl = snap.activeOriginalUrl;
    state.feedbackLayers = snap.feedbackLayers;
    state.currentGlitchUrl = snap.thumb;
    state.activePresetId = null;

    const alphaToggle = document.getElementById("preserveAlphaToggle");
    if (alphaToggle) alphaToggle.checked = state.preserveAlpha;
    StudioViewport.setAlphaGrid(state.preserveAlpha);
    updateFeedbackUI();
    StudioControls.syncGlobalControls(state);
    StudioControls.renderEffectsList();
    StudioControls.renderChainList();
    StudioControls.renderPresetsStrip();
    StudioViewport.updateDisplay(state.activeOriginalUrl, state.currentGlitchUrl);
    renderHistoryFilmstrip();
  }

  function renderHistoryFilmstrip() {
    const strip = document.getElementById("historyFilmstrip");
    const countEl = document.getElementById("historyCount");
    if (!strip) return;

    if (countEl) countEl.textContent = state.history.length;
    if (btnUndo) btnUndo.disabled = state.historyIndex <= 0;
    if (btnRedo) btnRedo.disabled = state.historyIndex >= state.history.length - 1;

    const items = state.history
      .map((h, i) => ({ h, i }))
      .filter(({ h }) => !state.showOnlyFavs || h.fav);

    if (items.length === 0) {
      strip.innerHTML = `<div class="filmstrip-empty">${
        state.showOnlyFavs ? "No hay favoritos marcados con ⭐ todavía" : "Tus renders aparecerán aquí para volver atrás en 1 clic"
      }</div>`;
      return;
    }

    strip.innerHTML = "";
    items.forEach(({ h, i }) => {
      const card = document.createElement("div");
      card.className = `history-thumb ${i === state.historyIndex ? "active" : ""}`;
      card.title = `#${i + 1} · Seed ${h.seed} · ${h.intensity}% · ${h.chain.length} FX`;
      card.innerHTML = `
        <img src="${h.thumb}" alt="Render ${i + 1}" draggable="false">
        <span class="thumb-idx">#${i + 1}</span>
        <button class="thumb-fav-btn ${h.fav ? "fav" : ""}" title="Marcar favorito">★</button>
      `;

      card.addEventListener("click", () => restoreHistoryIndex(i));
      card.querySelector(".thumb-fav-btn").addEventListener("click", (e) => {
        e.stopPropagation();
        h.fav = !h.fav;
        renderHistoryFilmstrip();
      });
      strip.appendChild(card);
    });

    // Keep latest active visible
    const activeThumb = strip.querySelector(".history-thumb.active");
    activeThumb?.scrollIntoView({ behavior: "smooth", inline: "nearest", block: "nearest" });
  }

  btnUndo?.addEventListener("click", () => {
    if (state.historyIndex > 0) restoreHistoryIndex(state.historyIndex - 1);
  });
  btnRedo?.addEventListener("click", () => {
    if (state.historyIndex < state.history.length - 1) restoreHistoryIndex(state.historyIndex + 1);
  });
  document.getElementById("btnFilterFavs")?.addEventListener("click", (e) => {
    state.showOnlyFavs = !state.showOnlyFavs;
    e.currentTarget.classList.toggle("active", state.showOnlyFavs);
    renderHistoryFilmstrip();
  });

  // ==================== GLOBAL CONTROLS BINDING ====================
  const intensitySlider = document.getElementById("intensitySlider");
  const intensityReadout = document.getElementById("intensityReadout");
  intensitySlider?.addEventListener("input", (e) => {
    state.intensity = parseInt(e.target.value, 10);
    if (intensityReadout) intensityReadout.textContent = `${state.intensity}%`;
    if (state.autoRender && state.activeImageId) scheduleRender(160);
  });

  document.querySelectorAll(".btn-mini-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.intensity = parseInt(btn.dataset.val, 10);
      StudioControls.syncGlobalControls(state);
      if (state.autoRender && state.activeImageId) scheduleRender(40);
    });
  });

  document.getElementById("btnLockIntensity")?.addEventListener("click", (e) => {
    state.isIntensityLocked = !state.isIntensityLocked;
    e.currentTarget.textContent = state.isIntensityLocked ? "🔒" : "🔓";
    e.currentTarget.classList.toggle("locked", state.isIntensityLocked);
  });

  const seedInput = document.getElementById("seedInput");
  seedInput?.addEventListener("change", () => {
    const val = parseInt(seedInput.value, 10);
    if (!isNaN(val) && val > 0) {
      state.seed = val;
      if (state.autoRender && state.activeImageId) scheduleRender(80);
    }
  });
  document.getElementById("btnRerollSeed")?.addEventListener("click", () => StudioControls.rerollSeed(true));
  document.getElementById("btnLockSeed")?.addEventListener("click", (e) => {
    state.isSeedLocked = !state.isSeedLocked;
    e.currentTarget.textContent = state.isSeedLocked ? "🔒" : "🔓";
    e.currentTarget.classList.toggle("locked", state.isSeedLocked);
  });

  // Opacity, Blend, Alpha, Preview quality
  const opacitySlider = document.getElementById("opacitySlider");
  const opacityReadout = document.getElementById("opacityReadout");
  opacitySlider?.addEventListener("input", (e) => {
    state.opacity = parseInt(e.target.value, 10);
    if (opacityReadout) opacityReadout.textContent = `${state.opacity}%`;
    if (state.autoRender && state.activeImageId) scheduleRender(150);
  });

  document.getElementById("blendModeSelect")?.addEventListener("change", (e) => {
    state.blendMode = e.target.value;
    if (state.autoRender && state.activeImageId) scheduleRender(50);
  });

  document.getElementById("preserveAlphaToggle")?.addEventListener("change", (e) => {
    state.preserveAlpha = e.target.checked;
    StudioViewport.setAlphaGrid(state.preserveAlpha);
    if (state.autoRender && state.activeImageId) scheduleRender(50);
  });

  document.getElementById("previewQualitySelect")?.addEventListener("change", (e) => {
    state.previewMaxSize = parseInt(e.target.value, 10);
    if (state.activeImageId) renderCurrent(false);
  });

  // Header toggles (Auto-render, Theme, CRT)
  document.getElementById("autoRenderToggle")?.addEventListener("change", (e) => {
    state.autoRender = e.target.checked;
  });

  document.getElementById("crtToggleBtn")?.addEventListener("click", (e) => {
    const crt = document.getElementById("crtOverlay");
    crt?.classList.toggle("disabled");
    e.currentTarget.classList.toggle("active", !crt?.classList.contains("disabled"));
  });

  document.getElementById("themeToggleBtn")?.addEventListener("click", () => {
    const html = document.documentElement;
    const isCyber = html.dataset.theme !== "studio";
    html.dataset.theme = isCyber ? "studio" : "cyber";
    document.getElementById("themeLabel").textContent = isCyber ? "Studio" : "Cyber";
  });

  // Primary Process button
  document.getElementById("btnProcessGlitch")?.addEventListener("click", () => {
    if (!state.activeImageId) {
      showToast("Primero carga una imagen (o pulsa ✨ Prueba)");
      return;
    }
    if (!state.isSeedLocked) {
      state.seed = StudioControls.generateSeed();
      StudioControls.syncGlobalControls(state);
    }
    renderCurrent(true);
  });

  // ==================== EXPORT HD, CLIPBOARD & ANIMATED GIF ====================
  document.getElementById("btnDownload")?.addEventListener("click", async () => {
    if (!state.activeImageId) {
      showToast("Primero carga una imagen", "error");
      return;
    }
    const fmt = document.getElementById("exportFormatSelect")?.value || "png";
    setBlockingLoader(true, `EXPORTANDO ${fmt.toUpperCase()} HD...`);
    try {
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: state.activeImageId,
          intensity: state.intensity,
          seed: state.seed,
          chain: state.chain,
          opacity: state.opacity,
          blend_mode: state.blendMode,
          preserve_alpha: state.preserveAlpha,
          output_format: fmt,
        }),
      });
      if (!res.ok) throw new Error("Error al exportar imagen HD");
      const blob = await res.blob();
      triggerDownload(blob, `glitch_v2_seed_${state.seed}_int_${state.intensity}.${fmt}`);
      showToast(`Descargado en resolución completa (${fmt.toUpperCase()})`, "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBlockingLoader(false);
    }
  });

  document.getElementById("btnCopyClipboard")?.addEventListener("click", async () => {
    if (!state.currentGlitchUrl) {
      showToast("No hay imagen para copiar", "error");
      return;
    }
    try {
      // Convert data URL to PNG blob for universal clipboard support
      const img = new Image();
      img.src = state.currentGlitchUrl;
      await img.decode();
      const c = document.createElement("canvas");
      c.width = img.naturalWidth;
      c.height = img.naturalHeight;
      c.getContext("2d").drawImage(img, 0, 0);
      const blob = await new Promise((resolve) => c.toBlob(resolve, "image/png"));
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      showToast("Imagen copiada al portapapeles", "success");
    } catch {
      showToast("Tu navegador bloqueó el portapapeles; usa Descargar HD", "error");
    }
  });

  // Animated GIF / WebP Preview Modal
  const animFramesInput = document.getElementById("animFramesInput");
  const animFpsInput = document.getElementById("animFpsInput");
  const animPreviewModal = document.getElementById("animPreviewModal");
  const animPreviewImg = document.getElementById("animPreviewImg");
  const animPreviewMeta = document.getElementById("animPreviewMeta");
  const animModalStage = document.getElementById("animModalStage");
  let pendingAnimBlob = null;
  let pendingAnimUrl = null;
  let pendingAnimFilename = "glitch_loop.gif";

  animFramesInput?.addEventListener("input", () => {
    document.getElementById("animFramesVal").textContent = animFramesInput.value;
  });
  animFpsInput?.addEventListener("input", () => {
    document.getElementById("animFpsVal").textContent = animFpsInput.value;
  });

  function closeAnimModal() {
    if (animPreviewModal) animPreviewModal.style.display = "none";
    if (pendingAnimUrl) {
      URL.revokeObjectURL(pendingAnimUrl);
      pendingAnimUrl = null;
    }
    pendingAnimBlob = null;
    if (animPreviewImg) animPreviewImg.removeAttribute("src");
  }

  async function generateAnimPreview(overrideSeed = null) {
    if (!state.activeImageId) {
      showToast("Primero carga una imagen", "error");
      return;
    }
    const fmt = document.getElementById("animFormatSelect")?.value || "gif";
    const animMode = document.getElementById("animModeSelect")?.value || "chaotic";
    const frames = parseInt(animFramesInput?.value || "8", 10);
    const fps = parseInt(animFpsInput?.value || "10", 10);
    const useSeed = overrideSeed ?? state.seed ?? StudioControls.generateSeed();

    setBlockingLoader(true, `GENERANDO PREVIEW ${fmt.toUpperCase()} (${frames} FRAMES)...`);
    try {
      const res = await fetch("/api/export-animation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_id: state.activeImageId,
          intensity: state.intensity,
          seed: useSeed,
          chain: state.chain,
          opacity: state.opacity,
          blend_mode: state.blendMode,
          preserve_alpha: state.preserveAlpha,
          frames,
          fps,
          anim_mode: animMode,
          output_format: fmt,
          max_size: 720,
        }),
      });
      if (!res.ok) throw new Error("Error generando la vista previa animada");

      const blob = await res.blob();
      if (pendingAnimUrl) URL.revokeObjectURL(pendingAnimUrl);
      pendingAnimBlob = blob;
      pendingAnimUrl = URL.createObjectURL(blob);
      pendingAnimFilename = `glitch_v2_loop_${useSeed}_${frames}f.${fmt}`;

      const sizeStr =
        blob.size >= 1024 * 1024
          ? `${(blob.size / (1024 * 1024)).toFixed(2)} MB`
          : `${(blob.size / 1024).toFixed(1)} KB`;

      if (animPreviewImg) animPreviewImg.src = pendingAnimUrl;
      if (animPreviewMeta) {
        animPreviewMeta.textContent = `${fmt.toUpperCase()} · ${frames} frames · ${fps} FPS · SEED ${useSeed} · ${sizeStr}`;
      }
      animModalStage?.classList.toggle("alpha-grid", state.preserveAlpha && fmt === "webp");
      if (animPreviewModal) animPreviewModal.style.display = "flex";
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBlockingLoader(false);
    }
  }

  document.getElementById("btnExportAnim")?.addEventListener("click", () => generateAnimPreview());
  document.getElementById("btnCloseAnimModal")?.addEventListener("click", closeAnimModal);
  animPreviewModal?.addEventListener("click", (e) => {
    if (e.target === animPreviewModal) closeAnimModal();
  });
  document.getElementById("btnAnimRegenSeed")?.addEventListener("click", () => {
    generateAnimPreview(StudioControls.generateSeed());
  });
  document.getElementById("btnAnimDownloadNow")?.addEventListener("click", () => {
    if (!pendingAnimBlob) return;
    triggerDownload(pendingAnimBlob, pendingAnimFilename);
    showToast(`Loop descargado (${pendingAnimFilename})`, "success");
  });

  // Export / Import Recipe JSON
  document.getElementById("btnExportRecipeJson")?.addEventListener("click", () => {
    const recipe = {
      version: "2.0",
      intensity: state.intensity,
      seed: state.seed,
      opacity: state.opacity,
      blend_mode: state.blendMode,
      preserve_alpha: state.preserveAlpha,
      chain: state.chain,
    };
    const blob = new Blob([JSON.stringify(recipe, null, 2)], { type: "application/json" });
    triggerDownload(blob, `glitch_recipe_${state.seed || "custom"}.json`);
    showToast("Receta exportada como JSON", "success");
  });

  const importRecipeInput = document.getElementById("importRecipeInput");
  document.getElementById("btnImportRecipeJson")?.addEventListener("click", () => importRecipeInput?.click());
  importRecipeInput?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      state.intensity = parsed.intensity ?? state.intensity;
      state.seed = parsed.seed ?? state.seed;
      state.opacity = parsed.opacity ?? 100;
      state.blendMode = parsed.blend_mode || "normal";
      state.preserveAlpha = !!parsed.preserve_alpha;
      state.chain = Array.isArray(parsed.chain) ? parsed.chain : [];
      state.activePresetId = null;

      StudioControls.syncGlobalControls(state);
      StudioControls.renderEffectsList();
      StudioControls.renderChainList();
      StudioControls.renderPresetsStrip();
      showToast("Receta JSON cargada", "success");
      if (state.activeImageId) renderCurrent(true);
    } catch {
      showToast("Archivo JSON de receta inválido", "error");
    } finally {
      importRecipeInput.value = "";
    }
  });

  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ==================== KEYBOARD SHORTCUTS ====================
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && animPreviewModal && animPreviewModal.style.display !== "none") {
      closeAnimModal();
      return;
    }

    const tag = document.activeElement?.tagName;
    const isTyping = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";

    // Spacebar = hold to peek original
    if (e.code === "Space" && !isTyping && state.activeOriginalUrl) {
      e.preventDefault();
      StudioViewport.setPeekOriginal(true, state.activeOriginalUrl, state.currentGlitchUrl);
      return;
    }

    if (e.ctrlKey && e.key === "Enter") {
      e.preventDefault();
      document.getElementById("btnProcessGlitch")?.click();
    } else if (e.ctrlKey && e.key.toLowerCase() === "r") {
      e.preventDefault();
      StudioControls.randomizeChaos();
    } else if (e.ctrlKey && e.key.toLowerCase() === "z" && !isTyping) {
      e.preventDefault();
      if (e.shiftKey) btnRedo?.click();
      else btnUndo?.click();
    } else if (e.ctrlKey && e.key.toLowerCase() === "y" && !isTyping) {
      e.preventDefault();
      btnRedo?.click();
    } else if (!isTyping && e.key === "0") {
      StudioViewport.resetView();
    }
  });

  window.addEventListener("keyup", (e) => {
    if (e.code === "Space") {
      StudioViewport.setPeekOriginal(false, state.activeOriginalUrl, state.currentGlitchUrl);
    }
  });
});
