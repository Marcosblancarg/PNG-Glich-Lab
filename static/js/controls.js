/**
 * static/js/controls.js
 * Manages the 34-effect catalog, search & category filters, 3-state locks,
 * draggable effect chain, presets strip (built-in + custom), and the full Randomizer Toolkit.
 */

window.StudioControls = (function () {
  let catalog = {
    effects: [],
    categories: [],
    blend_modes: [],
    presets: [],
  };
  let effectById = {};
  let customPresets = [];

  // UI filters
  let activeCategory = "ALL";
  let searchQuery = "";
  let onlyActive = false;

  // App state hooks
  let getState = null;
  let onChange = null;
  let onPresetApply = null;
  let onTriggerRender = null;
  let onOpenVariants = null;
  let showToast = null;

  let dragSrcIndex = null;

  function init(opts) {
    getState = opts.getState;
    onChange = opts.onChange;
    onPresetApply = opts.onPresetApply;
    onTriggerRender = opts.onTriggerRender;
    onOpenVariants = opts.onOpenVariants;
    showToast = opts.showToast;

    loadCustomPresets();
    bindStaticControls();
  }

  function loadCustomPresets() {
    try {
      const raw = localStorage.getItem("glitch_studio_v2_custom_presets");
      customPresets = raw ? JSON.parse(raw) : [];
    } catch {
      customPresets = [];
    }
  }

  function saveCustomPresets() {
    try {
      localStorage.setItem("glitch_studio_v2_custom_presets", JSON.stringify(customPresets));
    } catch {}
  }

  function setCatalog(data) {
    catalog = data;
    effectById = {};
    data.effects.forEach((e) => {
      effectById[e.id] = e;
    });

    // Populate blend mode select
    const blendSel = document.getElementById("blendModeSelect");
    if (blendSel) {
      blendSel.innerHTML = data.blend_modes
        .map((m) => `<option value="${m.id}">${m.name}</option>`)
        .join("");
    }

    document.getElementById("tabEffectsBadge").textContent = data.effects.length;
    renderCategoryPills();
    renderPresetsStrip();
    renderEffectsList();
    renderChainList();
  }

  function bindStaticControls() {
    // Tabs
    document.querySelectorAll(".panel-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".panel-tab").forEach((t) => t.classList.remove("active"));
        document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
        tab.classList.add("active");
        document.getElementById(`tab-${tab.dataset.tab}`)?.classList.add("active");
      });
    });

    // Search
    const searchInput = document.getElementById("effectSearchInput");
    const btnClearSearch = document.getElementById("btnClearSearch");
    searchInput?.addEventListener("input", (e) => {
      searchQuery = e.target.value.trim().toLowerCase();
      if (btnClearSearch) btnClearSearch.style.display = searchQuery ? "block" : "none";
      renderEffectsList();
    });
    btnClearSearch?.addEventListener("click", () => {
      searchQuery = "";
      searchInput.value = "";
      btnClearSearch.style.display = "none";
      renderEffectsList();
    });

    // Only active filter
    document.getElementById("onlyActiveToggle")?.addEventListener("change", (e) => {
      onlyActive = e.target.checked;
      renderEffectsList();
    });

    // Bulk effect buttons
    document.getElementById("btnSelectAll")?.addEventListener("click", () => {
      const state = getState();
      const visible = getFilteredEffects();
      visible.forEach((eff) => {
        if (state.locks[eff.id] === "off") return;
        if (!state.chain.some((c) => c.id === eff.id)) {
          state.chain.push({ id: eff.id, strength: eff.default_strength || 70 });
        }
      });
      syncUIAndChange(true);
    });

    document.getElementById("btnClearAll")?.addEventListener("click", () => {
      const state = getState();
      state.chain = state.chain.filter((c) => state.locks[c.id] === "on");
      syncUIAndChange(true);
    });

    document.getElementById("btnClearChain")?.addEventListener("click", () => {
      const state = getState();
      state.chain = state.chain.filter((c) => state.locks[c.id] === "on");
      syncUIAndChange(true);
    });

    document.getElementById("btnUnlockAll")?.addEventListener("click", () => {
      const state = getState();
      state.locks = {};
      renderEffectsList();
      showToast?.("Todos los candados de efectos fueron liberados");
    });

    // Randomizer buttons
    document.getElementById("btnRandomMix")?.addEventListener("click", () => randomizeMix());
    document.getElementById("btnMutate")?.addEventListener("click", () => mutateConfig());
    document.getElementById("btnQuickSeed")?.addEventListener("click", () => rerollSeed(true));
    document.getElementById("btnQuickOrder")?.addEventListener("click", () => shuffleChainOrder());
    document.getElementById("btnShuffleOrder")?.addEventListener("click", () => shuffleChainOrder());
    document.getElementById("btnQuickStrengths")?.addEventListener("click", () => randomizeStrengths());
    document.getElementById("btnRandStrengths")?.addEventListener("click", () => randomizeStrengths());
    document.getElementById("btnQuick4x")?.addEventListener("click", () => onOpenVariants?.());
    document.getElementById("btnRandomizeAll")?.addEventListener("click", () => randomizeChaos());

    // Save custom preset
    document.getElementById("btnSaveCustomPreset")?.addEventListener("click", () => {
      const name = prompt("Nombre para tu nueva receta:");
      if (!name || !name.trim()) return;
      const state = getState();
      customPresets.unshift({
        id: `custom_${Date.now()}`,
        name: `⭐ ${name.trim()}`,
        desc: "Receta personalizada",
        custom: true,
        intensity: state.intensity,
        opacity: state.opacity,
        blend_mode: state.blendMode,
        chain: state.chain.map((c) => ({ ...c })),
      });
      saveCustomPresets();
      renderPresetsStrip();
      showToast?.(`Receta "${name.trim()}" guardada en la barra superior`, "success");
    });
  }

  function renderCategoryPills() {
    const container = document.getElementById("categoryPills");
    if (!container) return;

    const pills = [
      { id: "ALL", label: "Todos (34)" },
      ...catalog.categories.map((c) => ({
        id: c.id,
        label: `${c.icon} ${c.label.split(" ")[0]}`,
      })),
    ];

    container.innerHTML = "";
    pills.forEach((p) => {
      const btn = document.createElement("button");
      btn.className = `cat-pill ${activeCategory === p.id ? "active" : ""}`;
      btn.textContent = p.label;
      btn.addEventListener("click", () => {
        activeCategory = p.id;
        renderCategoryPills();
        renderEffectsList();
      });
      container.appendChild(btn);
    });
  }

  function renderPresetsStrip() {
    const strip = document.getElementById("presetsStrip");
    if (!strip) return;
    strip.innerHTML = "";

    const allPresets = [...customPresets, ...catalog.presets];
    const activeId = getState()?.activePresetId;

    allPresets.forEach((preset) => {
      const btn = document.createElement("button");
      btn.className = `preset-pill ${preset.custom ? "custom-preset" : ""} ${activeId === preset.id ? "active" : ""}`;
      btn.textContent = preset.name;
      btn.title = preset.custom ? `${preset.desc} (Clic derecho para borrar)` : preset.desc;

      btn.addEventListener("click", () => {
        onPresetApply?.(preset);
      });

      if (preset.custom) {
        btn.addEventListener("contextmenu", (e) => {
          e.preventDefault();
          if (confirm(`¿Eliminar receta personalizada "${preset.name}"?`)) {
            customPresets = customPresets.filter((p) => p.id !== preset.id);
            saveCustomPresets();
            renderPresetsStrip();
          }
        });
      }

      strip.appendChild(btn);
    });
  }

  function getFilteredEffects() {
    const state = getState();
    const activeIds = new Set(state.chain.map((c) => c.id));

    return catalog.effects.filter((eff) => {
      if (activeCategory !== "ALL" && eff.category !== activeCategory) return false;
      if (onlyActive && !activeIds.has(eff.id)) return false;
      if (searchQuery) {
        const hay = `${eff.name} ${eff.desc} ${eff.id} ${eff.category}`.toLowerCase();
        if (!hay.includes(searchQuery)) return false;
      }
      return true;
    });
  }

  function renderEffectsList() {
    const container = document.getElementById("effectsContainer");
    if (!container) return;
    const state = getState();

    const filtered = getFilteredEffects();
    container.innerHTML = "";

    if (filtered.length === 0) {
      container.innerHTML = `<div class="chain-empty">No se encontraron efectos con ese filtro.</div>`;
      return;
    }

    // Group by category preserving catalog category order
    const groups = {};
    filtered.forEach((eff) => {
      if (!groups[eff.category]) groups[eff.category] = [];
      groups[eff.category].push(eff);
    });

    const catOrder = catalog.categories.map((c) => c.id);
    const orderedKeys = Object.keys(groups).sort((a, b) => catOrder.indexOf(a) - catOrder.indexOf(b));

    orderedKeys.forEach((catName) => {
      const catMeta = catalog.categories.find((c) => c.id === catName) || { icon: "⚡", color: "#00f3ff" };
      const groupEffects = groups[catName];
      const activeInCat = groupEffects.filter((e) => state.chain.some((c) => c.id === e.id)).length;

      const header = document.createElement("div");
      header.className = "category-group-header";
      header.innerHTML = `
        <span class="cat-group-title" style="color:${catMeta.color}">
          <span>${catMeta.icon}</span>
          <span>${catName}</span>
          <span style="opacity:0.6">(${activeInCat}/${groupEffects.length})</span>
        </span>
        <button class="btn-cat-dice" title="Aleatorizar solo los efectos de ${catName}">🎲 Dado Cat.</button>
      `;
      header.querySelector(".btn-cat-dice").addEventListener("click", () => randomizeCategory(catName));
      container.appendChild(header);

      groupEffects.forEach((eff) => {
        const chainEntry = state.chain.find((c) => c.id === eff.id);
        const isActive = !!chainEntry;
        const lockState = state.locks[eff.id] || null; // null | 'on' | 'off'

        const card = document.createElement("div");
        card.className = `effect-card ${isActive ? "active" : ""} ${lockState === "off" ? "locked-off" : ""}`;

        const lockIcon = lockState === "on" ? "🔒" : lockState === "off" ? "🚫" : "🔓";
        const lockClass = lockState === "on" ? "lock-on" : lockState === "off" ? "lock-off" : "";
        const lockTitle =
          lockState === "on"
            ? "Bloqueado ACTIVO (clic para bloquear desactivado)"
            : lockState === "off"
            ? "Bloqueado DESACTIVADO (clic para desbloquear)"
            : "Sin candado (clic para proteger activo al aleatorizar)";

        card.innerHTML = `
          <div class="effect-card-top">
            <div class="effect-toggle-area">
              <div class="effect-check">${isActive ? "✓" : ""}</div>
              <div class="effect-text">
                <div class="effect-title-row">
                  <span class="effect-name">${eff.name}</span>
                  ${eff.is_new ? `<span class="new-tag">V2</span>` : ""}
                </div>
                <div class="effect-desc" title="${eff.desc}">${eff.desc}</div>
              </div>
            </div>
            <button class="btn-effect-lock ${lockClass}" title="${lockTitle}">${lockIcon}</button>
          </div>
          ${
            isActive
              ? `<div class="effect-strength-row">
                   <input type="range" class="studio-slider studio-slider-cyan eff-strength-slider" min="5" max="100" value="${chainEntry.strength}">
                   <span class="effect-strength-val">${chainEntry.strength}%</span>
                 </div>`
              : ""
          }
        `;

        // Toggle active
        card.querySelector(".effect-toggle-area").addEventListener("click", () => {
          toggleEffect(eff.id);
        });

        // Cycle 3-state lock
        card.querySelector(".btn-effect-lock").addEventListener("click", (e) => {
          e.stopPropagation();
          cycleLock(eff.id);
        });

        // Inline strength slider
        const slider = card.querySelector(".eff-strength-slider");
        if (slider) {
          const readout = card.querySelector(".effect-strength-val");
          slider.addEventListener("input", (e) => {
            const val = parseInt(e.target.value, 10);
            readout.textContent = `${val}%`;
            // Update first matching item in chain
            const item = state.chain.find((c) => c.id === eff.id);
            if (item) item.strength = val;
            renderChainList();
            onChange?.(false);
          });
        }

        container.appendChild(card);
      });
    });

    updateBadges();
  }

  function renderChainList() {
    const list = document.getElementById("chainList");
    if (!list) return;
    const state = getState();
    list.innerHTML = "";

    updateBadges();

    if (state.chain.length === 0) {
      list.innerHTML = `
        <div class="chain-empty">
          No hay efectos activos.<br>
          Activa efectos en la pestaña <strong>Efectos</strong> o pulsa <strong>🎲 Caos Total</strong>.
        </div>
      `;
      return;
    }

    state.chain.forEach((item, idx) => {
      const meta = effectById[item.id] || { name: item.id };
      const row = document.createElement("div");
      row.className = "chain-item";
      row.draggable = true;
      row.dataset.index = idx;

      row.innerHTML = `
        <div class="chain-item-top">
          <span class="chain-drag" title="Arrastrar para reordenar">⋮⋮</span>
          <span class="chain-step-num">${idx + 1}</span>
          <span class="chain-item-name">${meta.name}</span>
          <div class="chain-item-btns">
            <button class="btn-chain-mini btn-up" title="Subir paso" ${idx === 0 ? "disabled" : ""}>↑</button>
            <button class="btn-chain-mini btn-down" title="Bajar paso" ${idx === state.chain.length - 1 ? "disabled" : ""}>↓</button>
            <button class="btn-chain-mini btn-dup" title="Duplicar efecto en cadena">⧉</button>
            <button class="btn-chain-mini btn-chain-del" title="Quitar de la cadena">×</button>
          </div>
        </div>
        <div class="effect-strength-row" style="padding-left:0;">
          <input type="range" class="studio-slider studio-slider-cyan chain-str-slider" min="5" max="100" value="${item.strength}">
          <span class="effect-strength-val">${item.strength}%</span>
        </div>
      `;

      // Drag and Drop reordering
      row.addEventListener("dragstart", (e) => {
        dragSrcIndex = idx;
        row.classList.add("dragging");
        e.dataTransfer.effectAllowed = "move";
      });
      row.addEventListener("dragend", () => {
        row.classList.remove("dragging");
        list.querySelectorAll(".chain-item").forEach((el) => el.classList.remove("drag-over"));
      });
      row.addEventListener("dragover", (e) => {
        e.preventDefault();
        row.classList.add("drag-over");
      });
      row.addEventListener("dragleave", () => row.classList.remove("drag-over"));
      row.addEventListener("drop", (e) => {
        e.preventDefault();
        row.classList.remove("drag-over");
        if (dragSrcIndex === null || dragSrcIndex === idx) return;
        const [moved] = state.chain.splice(dragSrcIndex, 1);
        state.chain.splice(idx, 0, moved);
        dragSrcIndex = null;
        syncUIAndChange(true);
      });

      // Arrows, Duplicate, Delete
      row.querySelector(".btn-up").addEventListener("click", () => {
        if (idx === 0) return;
        [state.chain[idx - 1], state.chain[idx]] = [state.chain[idx], state.chain[idx - 1]];
        syncUIAndChange(true);
      });
      row.querySelector(".btn-down").addEventListener("click", () => {
        if (idx >= state.chain.length - 1) return;
        [state.chain[idx + 1], state.chain[idx]] = [state.chain[idx], state.chain[idx + 1]];
        syncUIAndChange(true);
      });
      row.querySelector(".btn-dup").addEventListener("click", () => {
        state.chain.splice(idx + 1, 0, { id: item.id, strength: item.strength });
        syncUIAndChange(true);
      });
      row.querySelector(".btn-chain-del").addEventListener("click", () => {
        state.chain.splice(idx, 1);
        syncUIAndChange(true);
      });

      // Strength slider
      const slider = row.querySelector(".chain-str-slider");
      const valEl = row.querySelector(".effect-strength-val");
      slider.addEventListener("input", (e) => {
        const val = parseInt(e.target.value, 10);
        item.strength = val;
        valEl.textContent = `${val}%`;
        renderEffectsList();
        onChange?.(false);
      });

      list.appendChild(row);
    });
  }

  function updateBadges() {
    const state = getState();
    const chainBadge = document.getElementById("tabChainBadge");
    if (chainBadge) chainBadge.textContent = state.chain.length;
  }

  function toggleEffect(id) {
    const state = getState();
    const existsIdx = state.chain.findIndex((c) => c.id === id);
    if (existsIdx >= 0) {
      state.chain = state.chain.filter((c) => c.id !== id);
    } else {
      const eff = effectById[id];
      state.chain.push({ id, strength: eff?.default_strength || 70 });
    }
    state.activePresetId = null;
    syncUIAndChange(true);
  }

  function cycleLock(id) {
    const state = getState();
    const cur = state.locks[id] || null;
    if (cur === null) {
      state.locks[id] = "on";
      if (!state.chain.some((c) => c.id === id)) {
        state.chain.push({ id, strength: effectById[id]?.default_strength || 70 });
      }
    } else if (cur === "on") {
      state.locks[id] = "off";
      state.chain = state.chain.filter((c) => c.id !== id);
    } else {
      delete state.locks[id];
    }
    syncUIAndChange(false);
  }

  function syncUIAndChange(immediateRender) {
    renderEffectsList();
    renderChainList();
    renderPresetsStrip();
    onChange?.(immediateRender);
  }

  // ==================== RANDOMIZER TOOLKIT ====================
  function randomInt(min, max) {
    return Math.floor(Math.random() * (max - min + 1)) + min;
  }

  function generateSeed() {
    return randomInt(100000000, 999999999);
  }

  function rerollSeed(triggerNow = true) {
    const state = getState();
    state.seed = generateSeed();
    const seedInput = document.getElementById("seedInput");
    if (seedInput) seedInput.value = state.seed;
    if (triggerNow) onTriggerRender?.();
  }

  function shuffleChainOrder() {
    const state = getState();
    if (state.chain.length < 2) {
      showToast?.("Activa al menos 2 efectos para mezclar el orden");
      return;
    }
    for (let i = state.chain.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [state.chain[i], state.chain[j]] = [state.chain[j], state.chain[i]];
    }
    state.activePresetId = null;
    syncUIAndChange(true);
    showToast?.("Orden de la cadena mezclado");
  }

  function randomizeStrengths() {
    const state = getState();
    if (state.chain.length === 0) return;
    state.chain.forEach((c) => {
      c.strength = randomInt(25, 100);
    });
    if (!state.isIntensityLocked) {
      state.intensity = randomInt(45, 98);
      syncGlobalControls(state);
    }
    state.activePresetId = null;
    syncUIAndChange(true);
  }

  function randomizeCategory(catName) {
    const state = getState();
    const catEffects = catalog.effects.filter((e) => e.category === catName);
    const catIds = new Set(catEffects.map((e) => e.id));

    // Keep effects outside this category + locked-on effects in this category
    state.chain = state.chain.filter((c) => !catIds.has(c.id) || state.locks[c.id] === "on");

    const pool = catEffects.filter((e) => !state.locks[e.id]);
    const pickCount = randomInt(1, Math.min(3, pool.length));
    const shuffled = [...pool].sort(() => Math.random() - 0.5);
    shuffled.slice(0, pickCount).forEach((eff) => {
      state.chain.push({ id: eff.id, strength: randomInt(45, 95) });
    });

    if (!state.isSeedLocked) rerollSeed(false);
    state.activePresetId = null;
    syncUIAndChange(true);
    showToast?.(`Categoría "${catName}" aleatorizada`);
  }

  function randomizeMix() {
    const state = getState();
    const lockedOn = catalog.effects.filter((e) => state.locks[e.id] === "on");
    const pool = catalog.effects.filter((e) => !state.locks[e.id]);

    const nPick = randomInt(3, 6);
    const chosen = [...pool].sort(() => Math.random() - 0.5).slice(0, nPick);
    const combined = [...lockedOn, ...chosen].sort(() => Math.random() - 0.5);

    state.chain = combined.map((eff) => ({
      id: eff.id,
      strength: randomInt(40, 98),
    }));
    state.activePresetId = null;
    if (!state.isSeedLocked) rerollSeed(false);
    syncUIAndChange(true);
  }

  function mutateConfig() {
    const state = getState();
    if (state.chain.length === 0) {
      randomizeMix();
      return;
    }

    // Mutate strengths ±20%
    state.chain.forEach((c) => {
      c.strength = Math.max(15, Math.min(100, c.strength + randomInt(-22, 22)));
    });

    if (!state.isIntensityLocked) {
      state.intensity = Math.max(15, Math.min(100, state.intensity + randomInt(-15, 15)));
      syncGlobalControls(state);
    }

    // Optionally add, remove, or swap 1 unlocked effect
    const unlockedIndices = state.chain
      .map((c, i) => (state.locks[c.id] === "on" ? -1 : i))
      .filter((i) => i >= 0);
    const candidates = catalog.effects.filter(
      (e) => state.locks[e.id] !== "off" && !state.chain.some((c) => c.id === e.id)
    );

    const roll = Math.random();
    if (roll < 0.4 && candidates.length > 0) {
      const add = candidates[randomInt(0, candidates.length - 1)];
      state.chain.push({ id: add.id, strength: randomInt(40, 88) });
    } else if (roll < 0.7 && unlockedIndices.length > 1) {
      const remIdx = unlockedIndices[randomInt(0, unlockedIndices.length - 1)];
      state.chain.splice(remIdx, 1);
    } else if (candidates.length > 0 && unlockedIndices.length > 0) {
      const swapIdx = unlockedIndices[randomInt(0, unlockedIndices.length - 1)];
      const add = candidates[randomInt(0, candidates.length - 1)];
      state.chain[swapIdx] = { id: add.id, strength: randomInt(45, 92) };
    }

    if (!state.isSeedLocked) rerollSeed(false);
    state.activePresetId = null;
    syncUIAndChange(true);
  }

  function randomizeChaos() {
    const state = getState();
    if (!state.isIntensityLocked) {
      state.intensity = randomInt(52, 99);
    }
    if (!state.isSeedLocked) {
      state.seed = generateSeed();
    }

    const lockedOn = catalog.effects.filter((e) => state.locks[e.id] === "on");
    const pool = catalog.effects.filter((e) => !state.locks[e.id]);
    const nPick = randomInt(3, 7);
    const chosen = [...pool].sort(() => Math.random() - 0.5).slice(0, nPick);
    const combined = [...lockedOn, ...chosen].sort(() => Math.random() - 0.5);

    state.chain = combined.map((eff) => ({
      id: eff.id,
      strength: randomInt(38, 100),
    }));

    // Mostly normal blend, occasionally creative blend mode
    const blends = ["normal", "normal", "normal", "normal", "screen", "overlay", "difference", "exclusion", "hard_light"];
    state.blendMode = blends[randomInt(0, blends.length - 1)];
    state.opacity = state.blendMode === "normal" ? 100 : randomInt(72, 100);
    state.activePresetId = null;

    syncGlobalControls(state);
    renderEffectsList();
    renderChainList();
    renderPresetsStrip();
    onTriggerRender?.();
  }

  function syncGlobalControls(state) {
    const intSlider = document.getElementById("intensitySlider");
    const intRead = document.getElementById("intensityReadout");
    if (intSlider) intSlider.value = state.intensity;
    if (intRead) intRead.textContent = `${state.intensity}%`;

    const seedIn = document.getElementById("seedInput");
    if (seedIn && state.seed) seedIn.value = state.seed;

    const opSlider = document.getElementById("opacitySlider");
    const opRead = document.getElementById("opacityReadout");
    if (opSlider) opSlider.value = state.opacity;
    if (opRead) opRead.textContent = `${state.opacity}%`;

    const blendSel = document.getElementById("blendModeSelect");
    if (blendSel) blendSel.value = state.blendMode;
  }

  function getEffectMeta(id) {
    return effectById[id] || null;
  }

  return {
    init,
    setCatalog,
    renderEffectsList,
    renderChainList,
    renderPresetsStrip,
    syncGlobalControls,
    randomizeChaos,
    mutateConfig,
    rerollSeed,
    shuffleChainOrder,
    randomizeStrengths,
    generateSeed,
    getEffectMeta,
  };
})();
