(() => {
  "use strict";
  const scene = document.querySelector(".lights-out-scene");
  if (!scene) return;
  const matte = scene.querySelector(".grid-matte");
  const photo = matte.querySelector("picture img");
  const game = scene.closest("[data-lights-out]");
  const canvas = scene.querySelector("[data-grid-actors]");
  const ctx = canvas.getContext("2d");
  const portrait = matchMedia("(max-aspect-ratio: 1/1)");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");

  // Sprite origins are their feet (or the railing for spectators). Coordinates
  // are in the same virtual framebuffer as the matte, independent of crop.
  const shots = {
    wide: {
      w: 480, h: 270,
      // [x, foot y, scale, team apparel, gesture] in the distant seating rows.
      fans: [[24,61,.53,"ferrari","clap"],[37,71,.49,"redbull","turn"],
             [50,67,.50,"mclaren","salute"],[67,77,.47,"mclaren","clap"],
             [81,82,.45,"mercedes","turn"],[94,77,.40,"williams","clap"],
             [109,86,.40,"ferrari","salute"],[125,87,.36,"redbull","turn"],
             [143,92,.35,"mercedes","clap"]],
      boards: [[384,93,4],[423,90,7],[471,87,5]],
    },
    portrait: {
      w: 336, h: 480,
      fans: [[35,202,.53,"ferrari","clap"],[46,204,.53,"mclaren","turn"],
             [54,210,.49,"mclaren","salute"],[66,207,.48,"mercedes","clap"],
             [73,213,.44,"redbull","turn"],[84,213,.42,"mercedes","clap"],
             [94,215,.37,"ferrari","salute"],[103,216,.34,"williams","clap"]],
      boards: [[261,214,5],[298,213,6]],
    },
  };
  // Team apparel: jacket, shadow, cap, and embroidered accent.
  const jerseys = {
    ferrari: ["#9e4741","#592c30","#9c352f","#e1bd66"],
    mclaren: ["#c2814b","#704a34","#2b3034","#d79152"],
    redbull: ["#3b4960","#242d43","#323c58","#be6a56"],
    mercedes: ["#565b60","#313b43","#727776","#78aaa5"],
    williams: ["#537089","#2c405a","#405b70","#b7bdc5"],
  };
  const ink = "#20242e";
  const skin = ["#e8b689","#c79774","#987057","#ba896b","#d5a488"];
  let actorTimer;
  let shot;
  const epoch = performance.now();
  let reactionAt = -Infinity;

  // Each fan has a costume and one readable gesture. No free-floating props.
  function fan([x,y,s,team,gesture], i, t, resultAge, still) {
    const [light,shade,cap,patch] = jerseys[team];
    const face = skin[i % skin.length];
    const period = 4700 + (i * 1079) % 7600;
    const phase = (t + i * 1327) % period;
    const cheer = resultAge - (200 + (1291*i)%970);
    const active = !still && (phase < 570 || (cheer >= 0 && cheer < 800 && i % 3 !== 1));
    const pose = active && gesture === "clap" ? (cheer >= 0 && cheer < 800 ? cheer : phase) : 0;
    const lean = active && gesture === "turn" ? 1 : 0;
    const facing = i % 4 === 1 ? -1 : 1;
    const broad = i % 3 === 0 ? 1 : 0;
    ctx.save();
    ctx.translate(Math.round(x), Math.round(y));
    ctx.scale(s*facing,s);
    const rect = (c,x,y,w,h) => { ctx.fillStyle = c; ctx.fillRect(x,y,w,h); };
    rect(ink,-3-broad,-4,7+2*broad,4);
    rect(shade,-3-broad,-5,7+2*broad,4);
    rect(light,-2,-5,5,4);
    rect(patch,-1,-4,1,1);
    rect(face,-2+lean,-9,4,4);
    rect(ink,-2+lean,-8,1,3);
    rect(cap,-2+lean,-10,4,2);
    rect(cap,1+lean,-9,3,1);
    rect(patch,1+lean,-10,1,1);
    if (i % 4 === 2) rect(patch,-2,-5,5,1); // Scarf over the collar.
    if (gesture === "clap" && active) {
      const open = Math.floor(pose/130)%2 === 0;
      rect(light,-4,-4,3,2);
      rect(light,3,-4,2,2);
      rect(face,open ? -2 : -1,-5,1,2);
      rect(face,open ? 2 : 0,-5,1,2);
    } else if (gesture === "salute" && active && cheer >= 0 && cheer < 800) {
      rect(light,3,-6,2,4);
      rect(light,4,-9,2,4);
      rect(face,4,-10,2,1);
    } else {
      rect(light,3,-3,2,2);
      rect(face,4,-2,1,1);
    }
    ctx.restore();
  }


  function draw(now, still) {
    if (!ctx) return;
    const t = still ? 0 : now - epoch;
    ctx.clearRect(0, 0, shot.w, shot.h);
    shot.fans.forEach((person,i) => fan(person,i,t,now-reactionAt,still));
    shot.boards.forEach(([x,y,width],i) => {
      for (let col = 0; col < width; col += 2) {
        ctx.fillStyle = (col+i+Math.floor(t/540))%5 < 2 ? "#a1c1a9" : "#406363";
        ctx.fillRect(x+col,y-Math.floor(col/5),1,1);
        ctx.fillRect(x+col,y+2-Math.floor(col/5),1,1);
      }
    });
  }

  function refreshActors() {
    clearTimeout(actorTimer);
    if (!ctx || document.hidden || !photo.complete || !photo.naturalWidth ||
        (photo.naturalWidth < photo.naturalHeight) !== portrait.matches) return;
    const still = reduce.matches || ["countdown","go"].includes(game.dataset.state);
    draw(performance.now(), still);
    if (!still) actorTimer = setTimeout(refreshActors, 100);
  }

  function frameScene() {
    shot = portrait.matches ? shots.portrait : shots.wide;
    canvas.width = shot.w;
    canvas.height = shot.h;
    refreshActors();
  }
  function registerLights() {
    if (!photo.complete || !photo.naturalWidth) return;
    const lamps = scene.querySelector(".grid-practicals");
    lamps.style.backgroundImage = 'url("' + photo.currentSrc + '")';
    refreshActors();
  }
  photo.addEventListener("load", registerLights);
  portrait.addEventListener("change", frameScene);
  reduce.addEventListener("change", refreshActors);
  document.addEventListener("visibilitychange", refreshActors);
  window.addEventListener("pagehide", () => clearTimeout(actorTimer));
  window.addEventListener("pageshow", refreshActors);
  new MutationObserver(() => {
    if (game.dataset.state === "result") reactionAt = performance.now();
    refreshActors();
  }).observe(game, { attributeFilter: ["data-state"] });
  frameScene();
  registerLights();

  // Anchor the shared seven-day sunset to server time rather than the player's clock.
  const serverTime = Number(scene.dataset.serverMs);
  const deadline = Number(scene.dataset.deadlineMs);
  const opened = Date.now();
  const week = 7 * 24 * 3600 * 1000;
  const clamp = v => Math.max(0, Math.min(1, v));
  const smooth = v => v * v * (3 - 2 * v);
  const channels = scene.querySelector("feComponentTransfer").children;
  const saturation = scene.querySelector("feColorMatrix");
  // Nonlinear exposure keeps garage lights and canopy LEDs lit at night.
  const nightCurves = [[.006,.058,.112,.163,.224,.309,.43,.65,.97],
                      [.012,.068,.133,.194,.254,.35,.48,.71,.98],
                      [.026,.091,.163,.226,.30,.40,.55,.76,1]];
  function relight() {
    const time = serverTime + (Date.now() - opened);
    const p = deadline && serverTime ? clamp(1 - (deadline-time)/week) : 0;
    const night = smooth(clamp((p-.36)/.64));
    matte.style.setProperty("--dusk", p.toFixed(6));
    matte.style.setProperty("--night", night.toFixed(6));
    matte.style.setProperty("--sun-visible", (1-smooth(clamp((p-.62)/.2))).toFixed(5));
    saturation.setAttribute("values", (1 - .35 * night).toFixed(5));
    for (let c=0; c<channels.length; c++) {
      channels[c].setAttribute("type", "table");
      channels[c].setAttribute("tableValues", nightCurves[c].map((v,i) =>
        (i/8*(1-night) + v*night).toFixed(5)).join(" "));
    }
    matte.style.filter = night ? "url(#grid-grade)" : "none";
    scene.dataset.light = p === 1 ? "night" : "sunset";
  }
  let timer;
  function refresh() {
    clearTimeout(timer);
    if (document.hidden) return;
    relight();
    const remaining = deadline - (serverTime + Date.now() - opened);
    if (remaining > 0) timer = setTimeout(refresh, Math.min(30000, remaining));
  }
  document.addEventListener("visibilitychange", refresh);
  window.addEventListener("pageshow", refresh);
  refresh();
})();
