(() => {
  "use strict";

  const state = {
    personas: [],
    voices: [],
    activeRecorder: null,
    activePersonaRec: null,
    deferredPrompt: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  let toastTimer = null;
  function showToast(msg, isError = false) {
    const el = $("#toast");
    el.textContent = msg;
    el.style.borderColor = isError ? "#ef4444" : "#423f36";
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 3600);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, options);
    let data = {};
    try { data = await resp.json(); } catch (_) { /* ignore */ }
    if (!resp.ok) {
      throw new Error(data.detail || `Erro ${resp.status}`);
    }
    return data;
  }

  function setLoading(btn, loading, busyText = "Processando...") {
    if (!btn.dataset.origText) btn.dataset.origText = btn.textContent;
    btn.disabled = loading;
    btn.textContent = loading ? busyText : btn.dataset.origText;
  }

  function renderWarnings(warnings = []) {
    if (!warnings || !warnings.length) return "";
    return warnings.map((w) => `<div class="warning-box">${escapeHtml(w)}</div>`).join("");
  }

  // --- Navegação por abas (Android bottom bar) ---
  function switchTab(tab) {
    $$(".panel").forEach((p) => p.classList.toggle("is-active", p.dataset.panel === tab));
    $$(".nav-btn").forEach((b) => b.classList.toggle("is-active", b.dataset.tab === tab));
    window.scrollTo({ top: 0, behavior: "smooth" });
    if (tab === "settings") loadHistory();
  }

  $$(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // --- PWA Install ---
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredPrompt = e;
    $("#installPwaBtn").hidden = false;
  });

  $("#installPwaBtn").addEventListener("click", async () => {
    if (!state.deferredPrompt) return;
    state.deferredPrompt.prompt();
    await state.deferredPrompt.userChoice;
    state.deferredPrompt = null;
    $("#installPwaBtn").hidden = true;
  });

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  // --- Carregamento inicial ---
  async function loadHealth() {
    try {
      const data = await apiJson("/api/health");
      state.voices = data.voices || [];
      const hasGpu = data.integrations?.custom_tts_connected || data.integrations?.mirli_connected;
      $("#statusText").textContent = hasGpu ? "GPU Conectada" : (data.ffmpeg ? "Online · Free" : "Sem FFmpeg");
      renderSettingsStatus(data.integrations || {});
      populateVoiceSelects();
      fillSettingsForm(data.integrations || {});
    } catch (err) {
      $("#statusText").textContent = "Offline";
      showToast("Não foi possível conectar ao servidor.", true);
    }
  }

  function populateVoiceSelects() {
    const pVoice = $("#pVoice");
    pVoice.innerHTML = state.voices
      .map((v) => `<option value="${escapeHtml(v.id)}">${escapeHtml(v.label)}</option>`)
      .join("");
  }

  async function loadPersonas() {
    try {
      state.personas = await apiJson("/api/personas");
      const opts = state.personas
        .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
        .join("");
      ["#videoPersona", "#dubPersona", "#ttsPersona"].forEach((sel) => {
        const el = $(sel);
        if (el) el.innerHTML = opts;
      });
      renderPersonasList();
    } catch (_) {
      showToast("Erro ao carregar perfis de voz.", true);
    }
  }

  function renderPersonasList() {
    const container = $("#personasList");
    container.innerHTML = state.personas.map((p) => {
      const hasRef = Boolean(p.reference_audio);
      return `
        <div class="persona-item">
          <div class="persona-top">
            <div>
              <div class="persona-name">${escapeHtml(p.name)}</div>
              <div class="persona-desc">${escapeHtml(p.description || p.instructions || "Perfil personalizado")}</div>
            </div>
            ${!p.is_default ? `<button class="btn-danger" data-del-persona="${escapeHtml(p.id)}" type="button">Excluir</button>` : ""}
          </div>
          <div class="result-meta">
            <span class="meta-tag">${escapeHtml(p.voice)}</span>
            <span class="meta-tag">${escapeHtml(p.style)}</span>
            <span class="meta-tag">${hasRef ? "Amostra salva" : "Sem amostra"}</span>
          </div>
          ${hasRef ? `<audio controls class="result-media" src="/voice-refs/${encodeURIComponent(p.reference_audio)}"></audio>` : ""}
          <div class="persona-controls">
            <button class="btn-secondary rec-btn" data-rec-persona="${escapeHtml(p.id)}" type="button">
              ${state.activePersonaRec === p.id ? "Parar gravação" : "Gravar minha voz"}
            </button>
            <label class="btn-secondary" style="cursor:pointer;">
              Enviar áudio
              <input type="file" accept="audio/*" data-upload-persona="${escapeHtml(p.id)}" hidden />
            </label>
          </div>
        </div>
      `;
    }).join("");

    container.querySelectorAll("[data-del-persona]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await apiJson(`/api/personas/${encodeURIComponent(btn.dataset.delPersona)}`, { method: "DELETE" });
        showToast("Perfil removido.");
        loadPersonas();
      });
    });

    container.querySelectorAll("[data-rec-persona]").forEach((btn) => {
      btn.addEventListener("click", () => toggleVoiceRecording(btn.dataset.recPersona, btn));
    });

    container.querySelectorAll("[data-upload-persona]").forEach((input) => {
      input.addEventListener("change", async () => {
        const file = input.files?.[0];
        if (!file) return;
        await uploadReferenceAudio(input.dataset.uploadPersona, file);
        input.value = "";
      });
    });
  }

  async function toggleVoiceRecording(personaId, btn) {
    if (state.activeRecorder && state.activePersonaRec === personaId) {
      state.activeRecorder.stop();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      showToast("Use 'Enviar áudio' — microfone não disponível neste navegador.", true);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks = [];
      const recorder = new MediaRecorder(stream);
      state.activeRecorder = recorder;
      state.activePersonaRec = personaId;
      btn.classList.add("is-recording");
      btn.textContent = "Parar gravação";

      recorder.ondataavailable = (ev) => { if (ev.data.size > 0) chunks.push(ev.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        state.activeRecorder = null;
        state.activePersonaRec = null;
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        const file = new File([blob], "minha_voz.webm", { type: blob.type });
        await uploadReferenceAudio(personaId, file);
      };
      recorder.start();
      showToast("Gravando... fale naturalmente por 10 a 20 segundos.");
    } catch (err) {
      showToast("Permissão de microfone negada no celular.", true);
    }
  }

  async function uploadReferenceAudio(personaId, file) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await apiJson(`/api/personas/${encodeURIComponent(personaId)}/reference`, { method: "POST", body: fd });
      showToast("Amostra de voz salva no perfil!");
      loadPersonas();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // --- Gerar roteiro PT-BR ---
  $("#btnGenScript").addEventListener("click", async () => {
    const topic = $("#videoTopic").value.trim();
    if (!topic) {
      showToast("Digite o tema do vídeo primeiro.", true);
      return;
    }
    const btn = $("#btnGenScript");
    btn.disabled = true;
    btn.textContent = "Escrevendo...";
    try {
      const data = await apiJson("/api/script", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          duration_seconds: 25,
          persona_id: $("#videoPersona").value || null,
        }),
      });
      $("#videoScript").value = data.script;
      showToast(`Roteiro criado (${data.provider}).`);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "Gerar roteiro";
    }
  });

  // --- Criar Vídeo MP4 ---
  $("#videoForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#btnCreateVideo");
    const box = $("#videoResult");
    const fd = new FormData();
    fd.append("topic", $("#videoTopic").value);
    fd.append("script", $("#videoScript").value);
    fd.append("scene_prompts", $("#videoScenes").value);
    fd.append("aspect", $("#videoAspect").value);
    fd.append("persona_id", $("#videoPersona").value);
    fd.append("add_bg_music", $("#videoBgMusic").checked ? "true" : "false");
    fd.append("burn_subtitles", $("#videoSubtitles").checked ? "true" : "false");
    fd.append("bg_preset", $("#videoBgPreset").value);
    Array.from($("#videoImages").files || []).forEach((f) => fd.append("images", f));

    setLoading(btn, true, "Gerando cenas e renderizando...");
    try {
      const data = await apiJson("/api/video", { method: "POST", body: fd });
      box.hidden = false;
      box.innerHTML = `
        <div class="result-card">
          <video class="result-media" controls playsinline src="${escapeHtml(data.video_url)}"></video>
          <div class="result-meta">
            <span class="meta-tag">${escapeHtml(data.aspect)}</span>
            <span class="meta-tag">${escapeHtml(data.duration)}s</span>
            <span class="meta-tag">${escapeHtml(data.tts_provider)}</span>
          </div>
          ${renderWarnings(data.warnings)}
          <div class="result-actions">
            <a class="btn-primary" href="${escapeHtml(data.video_url)}" download>Baixar MP4</a>
            <a class="btn-secondary" href="${escapeHtml(data.srt_url)}" download>Baixar legenda SRT</a>
          </div>
        </div>
      `;
      showToast("Vídeo pronto para baixar!");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(btn, false);
    }
  });

  // --- Gerar Imagem ---
  $("#imageForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#btnCreateImage");
    const box = $("#imageResult");
    setLoading(btn, true, "Gerando imagem...");
    try {
      const data = await apiJson("/api/image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: $("#imagePrompt").value,
          aspect: $("#imageAspect").value,
          style: $("#imageStyle").value,
        }),
      });
      box.hidden = false;
      box.innerHTML = `
        <div class="result-card">
          <img class="result-media" src="${escapeHtml(data.url)}" alt="${escapeHtml(data.prompt)}" />
          <div class="result-meta">
            <span class="meta-tag">${escapeHtml(data.provider)}</span>
            <span class="meta-tag">${escapeHtml(data.aspect)}</span>
          </div>
          ${renderWarnings(data.warnings)}
          <div class="result-actions">
            <a class="btn-primary" href="${escapeHtml(data.url)}" download>Baixar imagem</a>
          </div>
        </div>
      `;
      showToast("Imagem gerada!");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(btn, false);
    }
  });

  // --- Gerar Som / SFX / Música ---
  $("#audioForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#btnCreateAudio");
    const box = $("#audioResult");
    setLoading(btn, true, "Gerando som...");
    try {
      const data = await apiJson("/api/audio", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: $("#audioPrompt").value,
          mode: $("#audioMode").value,
          preset: $("#audioPreset").value,
          duration: parseFloat($("#audioDuration").value) || 4,
        }),
      });
      box.hidden = false;
      box.innerHTML = `
        <div class="result-card">
          <audio class="result-media" controls src="${escapeHtml(data.url)}"></audio>
          <div class="result-meta">
            <span class="meta-tag">${escapeHtml(data.provider)}</span>
            <span class="meta-tag">${escapeHtml(data.duration)}s</span>
          </div>
          ${renderWarnings(data.warnings)}
          <div class="result-actions">
            <a class="btn-primary" href="${escapeHtml(data.url)}" download>Baixar WAV</a>
          </div>
        </div>
      `;
      showToast("Áudio gerado!");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(btn, false);
    }
  });

  // --- Dublagem PT-BR ---
  $("#dubOrigVol").addEventListener("input", () => {
    $("#dubOrigVolLabel").textContent = `${Math.round(parseFloat($("#dubOrigVol").value) * 100)}%`;
  });

  $("#dubForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const file = $("#dubVideo").files?.[0];
    if (!file) {
      showToast("Selecione um vídeo do celular.", true);
      return;
    }
    const btn = $("#btnDubVideo");
    const box = $("#dubResult");
    const fd = new FormData();
    fd.append("video", file);
    fd.append("manual_text", $("#dubManualText").value);
    fd.append("source_lang", $("#dubSourceLang").value);
    fd.append("persona_id", $("#dubPersona").value);
    fd.append("original_volume", $("#dubOrigVol").value);
    fd.append("burn_subtitles", $("#dubBurnSubs").checked ? "true" : "false");

    setLoading(btn, true, "Dublando para PT-BR...");
    try {
      const data = await apiJson("/api/dub", { method: "POST", body: fd });
      box.hidden = false;
      box.innerHTML = `
        <div class="result-card">
          <video class="result-media" controls playsinline src="${escapeHtml(data.video_url)}"></video>
          <div class="result-meta">
            <span class="meta-tag">Tradução: ${escapeHtml(data.translate_provider)}</span>
            <span class="meta-tag">Voz: ${escapeHtml(data.tts_provider)}</span>
          </div>
          <div class="text-preview">${escapeHtml(data.dubbed_text)}</div>
          ${renderWarnings(data.warnings)}
          <div class="result-actions">
            <a class="btn-primary" href="${escapeHtml(data.video_url)}" download>Baixar vídeo dublado</a>
            <a class="btn-secondary" href="${escapeHtml(data.srt_url)}" download>Legenda SRT</a>
          </div>
        </div>
      `;
      showToast("Dublagem concluída!");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(btn, false);
    }
  });

  // --- Teste de TTS PT-BR ---
  $("#ttsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#btnTestTts");
    const box = $("#ttsResult");
    setLoading(btn, true, "Sintetizando voz...");
    try {
      const data = await apiJson("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: $("#ttsText").value,
          persona_id: $("#ttsPersona").value,
          apply_persona_intro: $("#ttsApplyIntro").checked,
        }),
      });
      box.hidden = false;
      box.innerHTML = `
        <div class="result-card">
          <audio class="result-media" controls src="${escapeHtml(data.url)}"></audio>
          <div class="result-meta">
            <span class="meta-tag">${escapeHtml(data.provider)}</span>
            <span class="meta-tag">${escapeHtml(data.voice)}</span>
          </div>
          <div class="text-preview">${escapeHtml(data.normalized_text)}</div>
          ${renderWarnings(data.warnings)}
          <div class="result-actions">
            <a class="btn-primary" href="${escapeHtml(data.url)}" download>Baixar áudio</a>
          </div>
        </div>
      `;
      showToast("Fala PT-BR gerada!");
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setLoading(btn, false);
    }
  });

  // --- Salvar perfil de personalidade ---
  $("#personaForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiJson("/api/personas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("#pName").value,
          voice: $("#pVoice").value,
          style: $("#pStyle").value,
          greeting: $("#pGreeting").value,
          catchphrase: $("#pCatchphrase").value,
          instructions: $("#pInstructions").value,
        }),
      });
      $("#personaForm").reset();
      showToast("Perfil de personalidade salvo!");
      loadPersonas();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // --- Ajustes ---
  function fillSettingsForm(s) {
    $("#setCustomTts").value = s.custom_tts_url || "";
    $("#setMirli").value = s.mirli_url || "";
    $("#setComfy").value = s.comfyui_url || "";
  }

  function renderSettingsStatus(s) {
    const rows = [
      ["Clonagem Colab / Morpheu / OmniVoice", s.custom_tts_connected],
      ["Mirli / Soundbox (SFX & Música IA)", s.mirli_connected],
      ["ComfyUI remoto", s.comfyui_connected],
      ["Gemini (Roteiro & Tradução)", s.gemini_configured],
      ["Groq Whisper (Transcrição)", s.groq_configured],
      ["Hugging Face FLUX (Imagens)", s.hf_configured],
      ["OpenAI API", s.openai_configured],
    ];
    $("#settingsStatus").innerHTML = rows.map(([label, ok]) => `
      <div class="status-row">
        <span>${escapeHtml(label)}</span>
        <span class="${ok ? "ok-text" : "muted-text"} mono">${ok ? "ATIVO" : "modo grátis"}</span>
      </div>
    `).join("");
  }

  $("#settingsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      custom_tts_url: $("#setCustomTts").value,
      mirli_url: $("#setMirli").value,
      comfyui_url: $("#setComfy").value,
    };
    const keys = [
      ["gemini_api_key", "#setGemini"],
      ["groq_api_key", "#setGroq"],
      ["hf_token", "#setHf"],
      ["openai_api_key", "#setOpenai"],
    ];
    keys.forEach(([k, sel]) => {
      const val = $(sel).value.trim();
      if (val) payload[k] = val;
    });

    try {
      const data = await apiJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      renderSettingsStatus(data.settings);
      keys.forEach(([, sel]) => { $(sel).value = ""; });
      showToast("Ajustes salvos com sucesso!");
      loadHealth();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // --- Histórico ---
  async function loadHistory() {
    try {
      const items = await apiJson("/api/history");
      const box = $("#historyList");
      if (!items.length) {
        box.innerHTML = `<p class="hint-block">Suas criações aparecerão aqui.</p>`;
        return;
      }
      box.innerHTML = items.slice(0, 12).map((item) => `
        <div class="history-item">
          <div class="persona-top">
            <div>
              <div class="persona-name">${escapeHtml(item.title)}</div>
              <div class="persona-desc">${escapeHtml(item.kind.toUpperCase())}</div>
            </div>
            <a class="btn-secondary" href="${escapeHtml(item.url)}" download>Baixar</a>
          </div>
        </div>
      `).join("");
    } catch (_) { /* ignore */ }
  }

  $("#btnRefreshHistory").addEventListener("click", loadHistory);

  // Inicialização
  loadHealth();
  loadPersonas();
})();
