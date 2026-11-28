(() => {
  "use strict";

  const game = document.querySelector("[data-lights-out]");
  if (!game) return;
  const lamps = Array.from(game.querySelectorAll("[data-lamp]"));
  const action = game.querySelector("[data-action]");
  const status = game.querySelector("[data-status]");
  const hint = game.querySelector("[data-hint]");
  const audioButton = game.querySelector("[data-audio]");
  const bestDisplay = game.querySelector("[data-best]");
  const result = game.querySelector("[data-result]");
  const time = game.querySelector("[data-time]");
  const ranked = game.dataset.ranked !== undefined;
  const saveStatus = game.querySelector("[data-save-status]");
  const bestKey = "fastlap-lights-out-best-" + game.dataset.playerId;
  const soundKey = "fastlap-lights-out-sound";
  const lampIntervalMs = 1000; // The interval between lamp cues in the supplied recording.
  const maxReactionMs = 10000;
  const decimalPlaces = 5;
  const ticksPerMs = 10 ** decimalPlaces; // Compare at the same resolution that the player sees.

  function load(key) {
    try { return localStorage.getItem(key); } catch { return null; }
  }

  function save(key, value) {
    try { localStorage.setItem(key, value); } catch { /* Private mode can deny storage. */ }
  }

  const savedBestMs = Number(load(bestKey)?.trim() || NaN);
  let best = ranked
    ? (game.dataset.bestTicks === "" ? null : Number(game.dataset.bestTicks))
    : (savedBestMs >= 0 && savedBestMs <= maxReactionMs ? Math.round(savedBestMs * ticksPerMs) : null);
  let soundEnabled = load(soundKey) !== "off";
  let audioContext;
  let audioOutput;
  let soundBuffer;
  let soundDownload;
  let loadingSound = false;
  let frame = 0;
  let nextLightAt = 0;
  let lightCount = 0;
  let goAt = 0;
  let phase = "ready";
  let pendingTouchStart = null;
  let attemptId = null;
  let holdMs = null;

  function formatReaction(ticks) {
    return (ticks / ticksPerMs).toFixed(decimalPlaces).replace(/\.?0+$/, "").replace(".", ",");
  }

  function showBest() {
    bestDisplay.textContent = best === null ? "—" : formatReaction(best) + " мс";
  }

  function showSound() {
    audioButton.setAttribute("aria-pressed", String(soundEnabled));
    if (audioOutput) audioOutput.gain.value = soundEnabled ? 1 : 0;
  }

  function downloadSound() {
    soundDownload ||= fetch(game.dataset.soundUrl)
      .then(response => {
        if (!response.ok) throw new Error("Lamp sound unavailable");
        return response.arrayBuffer();
      })
      .catch(() => {
        soundDownload = null;
        return null;
      });
    return soundDownload;
  }

  function prepareSound() {
    if (!soundEnabled) return;
    const AudioEngine = window.AudioContext || window.webkitAudioContext;
    if (!AudioEngine) return;
    try {
      if (!audioContext) {
        audioContext = new AudioEngine();
        audioOutput = audioContext.createGain();
        audioOutput.connect(audioContext.destination);
      }
      if (audioContext.state !== "running") audioContext.resume().catch(() => {});
      if (!loadingSound && !soundBuffer) {
        loadingSound = true;
        downloadSound()
          .then(data => data && audioContext.decodeAudioData(data.slice(0)))
          .then(buffer => { soundBuffer = buffer; })
          .catch(() => { /* The visual signal still works. */ })
          .finally(() => { loadingSound = false; });
      }
    } catch { /* The visual signal still works. */ }
  }

  function playLampSound() {
    if (!soundEnabled || !soundBuffer || audioContext?.state !== "running") return;
    const source = audioContext.createBufferSource();
    source.buffer = soundBuffer;
    source.connect(audioOutput);
    source.onended = () => source.disconnect();
    source.start();
  }

  function showPhase(value, message, label, instruction) {
    phase = value;
    game.dataset.state = value;
    status.textContent = message;
    action.textContent = label;
    hint.textContent = instruction;
  }

  function setLamps(count) {
    lightCount = count;
    lamps.forEach((lamp, index) => lamp.classList.toggle("is-lit", index < count));
  }

  function endAttempt(state, message, reaction = null) {
    cancelAnimationFrame(frame);
    setLamps(0);
    showPhase(state, message, "Ещё раз", "Попытки без лимита");
    if (attemptId !== null) void saveAttempt(reaction);
  }

  async function post(url, payload) {
    const token = document.querySelector("#arcade-csrf-form input[name=csrfmiddlewaretoken]").value;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(url, {
        method: "POST", credentials: "same-origin",
        headers: {"Content-Type": "application/json", "X-CSRFToken": token, "X-Lights-Out-Event": game.dataset.eventId},
        signal: controller.signal, body: JSON.stringify(payload),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.error || "Не удалось связаться с зачётом.");
      return body;
    } catch (error) {
      if (error.name === "AbortError" || error instanceof TypeError || error instanceof SyntaxError) {
        throw new Error("Не удалось получить подтверждение сервера.");
      }
      throw error;
    } finally {
      clearTimeout(timeout);
    }
  }

  function updateBoard(data) {
    best = data.best;
    showBest();
    const list = document.querySelector("[data-lights-ranking]");
    document.querySelector("#lights-out-total").textContent = data.total.toLocaleString("ru-RU");
    const fragment = document.createDocumentFragment();
    for (const record of data.rows) {
      const row = document.createElement("li");
      if (record.is_current_user) row.className = "is-you";
      for (const [cssClass, content] of [
        ["arcade-rank", String(record.rank).padStart(2, "0")], ["arcade-driver-name", record.username],
        ["arcade-record-score", record.score_label + " мс"], ["arcade-attempt-count", record.attempts],
      ]) {
        const cell = document.createElement("span");
        cell.className = cssClass;
        cell.textContent = content;
        row.append(cell);
      }
      fragment.append(row);
    }
    list.replaceChildren(fragment);
  }

  async function saveAttempt(reaction) {
    const id = attemptId;
    attemptId = null;
    if (reaction === null) {
      // No score to wait for; false starts can be retried immediately.
      void post(game.dataset.finishUrl, {attempt_id:id, reaction_ticks:null}).catch(() => {});
      return;
    }
    action.disabled = true;
    saveStatus.textContent = "Сохраняем результат…";
    try {
      const data = await post(game.dataset.finishUrl, {attempt_id:id, reaction_ticks:reaction});
      updateBoard(data);
      saveStatus.textContent = "Результат сохранён";
    } catch (error) {
      saveStatus.textContent = error.message + " Проверь таблицу после обновления страницы.";
    } finally {
      action.disabled = false;
    }
  }

  function tick() {
    const now = performance.now();
    if (phase === "countdown" && now >= nextLightAt) {
      if (lightCount < lamps.length) {
        setLamps(lightCount + 1);
        playLampSound();
        nextLightAt = now + (lightCount === lamps.length ? (holdMs ?? 450 + Math.random() * 1850) : lampIntervalMs);
      } else {
        setLamps(0);
        // Timestamp the visual change in the frame that switches off the lamps.
        goAt = performance.now();
        showPhase("go", "Огни погасли!", "Старт", "Жми сейчас");
      }
    } else if (phase === "go" && now - goAt >= maxReactionMs) {
      endAttempt("expired", "Старт пропущен");
      return;
    }
    frame = requestAnimationFrame(tick);
  }

  function press(pressedAt) {
    if (action.disabled) return;
    if (phase === "countdown" || (phase === "go" && pressedAt < goAt)) {
      endAttempt("false-start", "Фальстарт");
      return;
    }
    if (phase === "go") {
      const elapsed = pressedAt - goAt;
      if (elapsed > maxReactionMs) {
        endAttempt("expired", "Старт пропущен");
        return;
      }
      const reaction = Math.round(elapsed * ticksPerMs);
      const improved = best === null || reaction < best;
      if (improved && !ranked) {
        best = reaction;
        save(bestKey, best / ticksPerMs); // Storage still uses milliseconds, including old whole-ms records.
        showBest();
      }
      const display = formatReaction(reaction);
      time.textContent = display;
      result.hidden = false;
      endAttempt("result", (improved && !ranked ? "Новый рекорд" : "Твоя реакция") + " · " + display + " мс", reaction);
      return;
    }
    pendingTouchStart = null;
    prepareSound();
    result.hidden = true;
    if (ranked) {
      void startRankedAttempt();
      return;
    }
    beginCountdown();
  }

  function beginCountdown() {
    setLamps(0);
    goAt = 0;
    nextLightAt = performance.now() + 300;
    showPhase("countdown", "Жди сигнала", "Старт", "Нажми, когда погаснут все пять огней");
    frame = requestAnimationFrame(tick);
  }

  async function startRankedAttempt() {
    action.disabled = true;
    saveStatus.textContent = "";
    showPhase("starting", "Готовим попытку…", "Подожди", "Пять огней зажгутся по очереди");
    try {
      const data = await post(game.dataset.startUrl, {});
      attemptId = data.attempt_id;
      holdMs = data.hold_ms;
      if (document.hidden) endAttempt("expired", "Попытка прервана");
      else beginCountdown();
    } catch (error) {
      showPhase("ready", "Старт не начался", "Ещё раз", "Попробуй ещё раз");
      saveStatus.textContent = error.message;
    } finally {
      action.disabled = false;
    }
  }

  function actionTime(event) {
    const now = performance.now();
    const stamp = event.timeStamp;
    if (stamp > 0 && stamp <= now) return stamp;
    // Older event producers may use Unix time rather than the page's time origin.
    const relative = stamp - performance.timeOrigin;
    return relative > 0 && relative <= now ? relative : now;
  }

  action.addEventListener("pointerdown", event => {
    if (action.disabled || !event.isPrimary || event.button !== 0) return;
    if (event.pointerType !== "mouse" && phase !== "countdown" && phase !== "go") {
      pendingTouchStart = event.pointerId;
      return;
    }
    press(actionTime(event));
  });
  action.addEventListener("pointerup", event => {
    // Begin on touch release to unlock audio. Measure reactions on touch down.
    if (event.pointerId !== pendingTouchStart) return;
    pendingTouchStart = null;
    press(actionTime(event));
  });
  action.addEventListener("pointercancel", event => {
    if (event.pointerId === pendingTouchStart) pendingTouchStart = null;
  });
  action.addEventListener("click", event => {
    // Assistive technology and Enter trigger a click without pointerdown.
    if (event.detail === 0) press(actionTime(event));
  });
  document.addEventListener("keydown", event => {
    if (event.code !== "Space" || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const focusedControl = event.target.closest?.("a, button, input, select, textarea, [contenteditable]");
    if (focusedControl && focusedControl !== action) return;
    event.preventDefault();
    if (!event.repeat) press(actionTime(event));
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && (phase === "countdown" || phase === "go")) {
      endAttempt("expired", "Попытка прервана");
    }
  });
  audioButton.addEventListener("click", () => {
    soundEnabled = !soundEnabled;
    save(soundKey, soundEnabled ? "on" : "off");
    showSound();
    if (soundEnabled) prepareSound();
  });

  showBest();
  showSound();
  if (soundEnabled) downloadSound();
})();
