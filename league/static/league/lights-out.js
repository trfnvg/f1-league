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
  const leagueBoard = game.querySelector("[data-league-board]");
  const wideBoard = leagueBoard && window.matchMedia("(min-width: 1000px) and (min-height: 540px)");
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
  let soundDecode;
  let mediaCue;
  let mediaPrimer;
  let mediaReady = false;
  let frame = 0;
  let nextLightAt = 0;
  let lightCount = 0;
  let goAt = 0;
  let phase = "ready";
  let consumedPointerClick = false;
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
    audioButton.title = soundEnabled ? "Звук включён" : "Звук выключен";
    if (audioOutput) audioOutput.gain.value = soundEnabled ? 1 : 0;
    if (!soundEnabled) mediaCue?.pause();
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

  function primeMediaCue() {
    if (mediaReady) return Promise.resolve();
    if (mediaPrimer) return mediaPrimer;
    if (typeof Audio !== "function") return Promise.reject(new Error("Media audio unavailable"));
    mediaCue ||= new Audio(game.dataset.soundUrl);
    // Unlock a fallback in the same trusted gesture, without making a sound.
    mediaCue.muted = true;
    mediaPrimer = Promise.resolve(mediaCue.play()).then(() => {
      mediaCue.pause();
      mediaCue.currentTime = 0;
      mediaReady = true;
    }).finally(() => { mediaPrimer = null; });
    return mediaPrimer;
  }

  function prepareWebAudio() {
    const AudioEngine = window.AudioContext || window.webkitAudioContext;
    if (!AudioEngine) throw new Error("Web Audio unavailable");
    if (!audioContext) {
      audioContext = new AudioEngine();
      audioOutput = audioContext.createGain();
      audioOutput.connect(audioContext.destination);
    }
    const resumed = audioContext.state === "running" ? Promise.resolve() : audioContext.resume();
    audioOutput.gain.value = 1;
    if (!soundBuffer && !soundDecode) {
      soundDecode = downloadSound().then(data => {
        if (!data) throw new Error("Lamp sound unavailable");
        return audioContext.decodeAudioData(data.slice(0));
      }).then(buffer => { soundBuffer = buffer; })
        .finally(() => { soundDecode = null; });
    }
    return Promise.all([resumed, soundDecode]);
  }

  function prepareSound() {
    if (!soundEnabled || (soundBuffer && audioContext?.state === "running")) return null;
    let webAudio, fallback;
    try { webAudio = prepareWebAudio(); } catch (error) { webAudio = Promise.reject(error); }
    try { fallback = primeMediaCue(); } catch (error) { fallback = Promise.reject(error); }
    // Do not light the first lamp while both audio paths are still loading.
    // The game still starts on a muted/restricted device or when the file fails.
    let timer;
    const timeLimit = new Promise(resolve => { timer = setTimeout(() => resolve(false), 1400); });
    return Promise.race([Promise.any([webAudio, fallback]).then(() => true, () => false), timeLimit])
      .then(ready => {
        if (!ready && soundEnabled) audioButton.title = "Звук не запустился — попробуй переключить динамик";
      }).finally(() => clearTimeout(timer));
  }

  function playLampSound() {
    if (!soundEnabled) return;
    if (soundBuffer && audioContext?.state === "running") {
      try {
        const source = audioContext.createBufferSource();
        source.buffer = soundBuffer;
        source.connect(audioOutput);
        source.onended = () => source.disconnect();
        source.start();
        return;
      } catch { /* Use the prepared media player if the audio engine failed. */ }
    }
    if (mediaReady) {
      const failed = () => {
        mediaReady = false;
        audioButton.title = "Браузер не воспроизвёл сигнал — попробуй переключить динамик";
      };
      try {
        mediaCue.muted = false;
        mediaCue.currentTime = 0;
        void mediaCue.play().catch(failed);
      } catch { failed(); }
    }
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
    updateLeagueBoard(data.league_board);
  }

  function updateLeagueBoard(data) {
    if (!leagueBoard) return;
    leagueBoard.hidden = !data;
    if (!data) return;
    const name = leagueBoard.querySelector("[data-league-name]");
    name.textContent = name.title = data.name;
    const fragment = document.createDocumentFragment();
    for (const record of data.rows) {
      const row = document.createElement("li");
      if (record.is_current_user) row.className = "is-you";
      const rank = document.createElement("span");
      rank.className = "lights-out-league-rank";
      rank.textContent = String(record.rank).padStart(2, "0");
      const player = document.createElement("span");
      player.className = "lights-out-league-player";
      player.textContent = player.title = record.username;
      const time = document.createElement("strong");
      time.textContent = record.score_label + " мс";
      row.append(rank, player, time);
      fragment.append(row);
    }
    if (!data.rows.length) {
      const row = document.createElement("li");
      row.className = "lights-out-league-empty";
      row.textContent = "У игроков лиги пока нет результатов.";
      fragment.append(row);
    }
    leagueBoard.querySelector("[data-league-rows]").replaceChildren(fragment);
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
    const audioReady = prepareSound();
    result.hidden = true;
    if (ranked || audioReady) {
      void startPreparedAttempt(audioReady);
      return;
    }
    beginCountdown();
  }

  function beginCountdown() {
    if (leagueBoard && !wideBoard.matches) leagueBoard.open = false;
    setLamps(0);
    goAt = 0;
    nextLightAt = performance.now() + 300;
    showPhase("countdown", "Жди сигнала", "Старт", "Нажми, когда погаснут все пять огней");
    frame = requestAnimationFrame(tick);
  }

  async function startPreparedAttempt(audioReady) {
    action.disabled = true;
    if (saveStatus) saveStatus.textContent = "";
    showPhase("starting", "Готовим попытку…", "Подожди", "Пять огней зажгутся по очереди");
    try {
      const [data] = await Promise.all([ranked ? post(game.dataset.startUrl, {}) : null, audioReady]);
      if (data) {
        attemptId = data.attempt_id;
        holdMs = data.hold_ms;
      }
      if (document.hidden) endAttempt("expired", "Попытка прервана");
      else beginCountdown();
    } catch (error) {
      showPhase("ready", "Старт не начался", "Ещё раз", "Попробуй ещё раз");
      if (saveStatus) saveStatus.textContent = error.message;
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
    consumedPointerClick = phase === "countdown" || phase === "go";
    if (consumedPointerClick) press(actionTime(event));
  });
  action.addEventListener("pointercancel", () => {
    consumedPointerClick = false;
  });
  action.addEventListener("click", event => {
    // Start from a completed click/tap to unlock audio. In a running attempt,
    // only pointerdown counts (the subsequent click must not restart the game).
    if (consumedPointerClick && (event.detail > 0 || event.pointerType)) {
      consumedPointerClick = false;
      return;
    }
    press(actionTime(event));
  });
  document.addEventListener("keydown", event => {
    if (event.code !== "Space" || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const focusedControl = event.target.closest?.("a, button, summary, input, select, textarea, [contenteditable]");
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
    if (soundEnabled) void prepareSound();
  });

  showBest();
  showSound();
  if (wideBoard) {
    leagueBoard.open = wideBoard.matches;
    wideBoard.addEventListener("change", event => { leagueBoard.open = event.matches; });
  }
  if (soundEnabled) downloadSound();
})();
