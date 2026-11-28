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
      // [x, foot y, scale, team apparel, gesture]. The near row is part of
      // the painting; these miniature actors live in specific seats behind it.
      fans: [[79,65,.9,"williams","turn"],[117,87,.86,"mclaren","clap"],
             [130,92,.73,"redbull","turn"],[144,96,.76,"mercedes","salute"],
             [154,111,.83,"ferrari","clap"],[165,110,.7,"redbull","turn"],
             [172,115,.71,"mercedes","clap"],[185,115,.6,"mclaren","salute"],
             [198,117,.56,"williams","turn"]],
      crew: [[314,127,.61],[369,130,.79],[405,133,.81],[458,141,.96]],
      trolley: [337,127,365,132,.73],
      boards: [[430,87,13],[451,88,7]],
      // [x, top rail, concrete wall] for each panel joint, in artwork coordinates.
      fence: [[263,116,120],[277,116,122],[296,116,124],[316,115,126],
              [333,115,129],[354,114,131],[375,113,133],[390,113,135],
              [411,112,137],[451,111,141],[480,110,145]],
    },
    portrait: {
      w: 270, h: 480,
      fans: [[45,164,.86,"ferrari","clap"],[64,175,.9,"williams","turn"],
             [76,183,.73,"mercedes","salute"],[87,193,.85,"mclaren","clap"],
             [94,199,.72,"redbull","turn"],[102,204,.65,"mercedes","clap"],
             [106,211,.74,"ferrari","salute"],[115,214,.57,"mclaren","clap"]],
      crew: [[173,218,.59],[190,223,.67],[214,229,.78],[251,243,.83]],
      trolley: [185,217,207,224,.68],
      boards: [[215,196,7],[260,193,8]],
      fence: [[151,211,215],[161,211,217],[171,212,221],[182,213,224],
              [190,214,227],[205,216,231],[230,218,237],[265,223,247],[270,224,249]],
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
  const teams = [["#ab8460","#665049"],["#76858a","#4b5863"],["#9a5142","#613d3b"]];
  const ink = "#20242e";
  const skin = ["#e8b689","#c79774","#987057","#ba896b","#d5a488"];
  let actorTimer;
  let shot, fans, fence;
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

  function mechanic(x,y,s,team,motion,walking,direction = 1) {
    const [light,shade] = teams[team % teams.length];
    const bend = !walking && motion > 1;
    const k = walking ? motion % 2 : 0;
    ctx.save();
    ctx.translate(Math.round(x), Math.round(y));
    ctx.scale(s*direction,s);
    const rect = (c,x,y,w,h) => { ctx.fillStyle = c; ctx.fillRect(x,y,w,h); };
    rect("#302444",-4,-1,9,1);
    rect(ink,-3-k,-5,2,5-k);
    rect(ink,1+k,-5+k,2,5-k);
    rect(shade,-3,-10,6,6);
    rect(light,-3,-10,5,4);
    rect("#fbdeaa",-2,-10,2,1);
    rect(ink,bend ? 1 : -2,bend ? -12 : -15,5,4);
    rect(light,bend ? 1 : -2,bend ? -12 : -15,4,1);
    rect("#95d9d7",bend ? 3 : 0,bend ? -11 : -14,3,1);
    rect(shade,2,-9+k,bend ? 5 : 3,2);
    rect("#ffc88b",bend ? 6 : 4,-8+k,1,2);
    if (!walking) {
      rect(ink,6,-6,5,5);
      rect("#635477",7,-5,3,3);
      rect("#9a8da1",8,-4,1,1);
    }
    ctx.restore();
  }

  function draw(now, still) {
    if (!ctx) return;
    const t = still ? 0 : now - epoch;
    ctx.clearRect(0, 0, shot.w, shot.h);
    fans.forEach((person,i) => fan(person,i,t,now-reactionAt,still));
    shot.boards.forEach(([x,y,width],i) => {
      for (let col = 0; col < width; col += 2) {
        ctx.fillStyle = (col+i+Math.floor(t/540))%5 < 2 ? "#a1c1a9" : "#406363";
        ctx.fillRect(x+col,y-Math.floor(col/5),1,1);
        ctx.fillRect(x+col,y+2-Math.floor(col/5),1,1);
      }
    });
    shot.crew.forEach(([x,y,s],i) => {
      const work = (t + i*1369)%(4900+i*930);
      mechanic(x,y,s,i,!still && work > 1900 && work < 3700 ? 2 : 0,false);
    });
    if (shot.trolley.length) {
      const [x0,y0,x1,y1,s] = shot.trolley;
      const cycle = still ? .065 : (t%14200)/14200;
      const p = Math.max(0, Math.min(1, (1 - Math.abs(2*cycle-1) - .13)/.74));
      const x = Math.round(x0+(x1-x0)*p);
      const y = Math.round(y0+(y1-y0)*p);
      // The cart stops at either end while the mechanic walks around it.
      // Keep its position independent of which direction the mechanic faces.
      let side = cycle < .5 ? -1 : 1;
      let turn = 0;
      if (cycle >= .435 && cycle <= .565) {
        turn = (cycle-.435)/.13;
        side = -1+2*turn;
      } else if (cycle >= .935 || cycle < .065) {
        turn = (cycle >= .935 ? cycle-.935 : cycle+.065)/.13;
        side = 1-2*turn;
      }
      const step = !still && (p > 0 && p < 1 || turn > 0 && turn < 1) ? Math.floor(t/180) : 0;
      mechanic(x+side*8,y-4*Math.sin(Math.PI*turn),s,1,step,true,side < 0 ? 1 : -1);
      ctx.fillStyle = "#242831";
      ctx.fillRect(x-4,y-8,9,7);
      ctx.fillStyle = "#626975";
      ctx.fillRect(x-4,y-8,9,2);
      ctx.fillStyle = "#a98960";
      ctx.fillRect(x-5,y-3,11,2);
      ctx.fillStyle = ink;
      ctx.fillRect(x-4,y-1,2,2);
      ctx.fillRect(x+3,y-1,2,2);
    }
    if (fence) {
      // Only repaint the fence where sprites cover it; the untouched mesh in
      // the matte stays sharp and doesn't show a second, misaligned lattice.
      ctx.globalCompositeOperation = "source-atop";
      ctx.drawImage(fence,0,0);
      ctx.globalCompositeOperation = "source-over";
    }
  }

  function prepareFence() {
    fence = null;
    if (!photo.complete || !photo.naturalWidth) return;
    fence = document.createElement("canvas");
    fence.width = shot.w;
    fence.height = shot.h;
    const layer = fence.getContext("2d");
    const panels = shot.fence;
    const lerp = (a,b,t) => a+(b-a)*t;
    layer.beginPath();
    for (let i=1; i<panels.length; i++) {
      const [x0,top0,bottom0] = panels[i-1];
      const [x1,top1,bottom1] = panels[i];
      // Rows converge in perspective like the mesh already in the scene.
      for (let row=1; row<12; row++) {
        layer.moveTo(x0,lerp(top0,bottom0,row/12));
        layer.lineTo(x1,lerp(top1,bottom1,row/12));
      }
      const columns = Math.max(3, Math.round((x1-x0)/((bottom1-top1)/13)));
      for (let col=1; col<columns; col++) {
        const p = col/columns;
        const x = lerp(x0,x1,p);
        layer.moveTo(x,lerp(top0,top1,p));
        layer.lineTo(x,lerp(bottom0,bottom1,p));
      }
    }
    layer.lineWidth = .44;
    layer.strokeStyle = "#d8aaaa";
    layer.stroke();

    // Keep the heavy posts, handrail and wall from the original artwork.
    layer.beginPath();
    panels.forEach(([x,top,bottom],i) => {
      layer.rect(x-.6,top,1.2,bottom-top);
      if (!i) return;
      const [prevX,prevTop,prevBottom] = panels[i-1];
      layer.moveTo(prevX,prevTop-.55); layer.lineTo(x,top-.55);
      layer.lineTo(x,top+.55); layer.lineTo(prevX,prevTop+.55); layer.closePath();
      layer.moveTo(prevX,prevBottom); layer.lineTo(x,bottom);
      layer.lineTo(x,shot.h); layer.lineTo(prevX,shot.h); layer.closePath();
    });
    layer.clip();
    layer.imageSmoothingEnabled = false;
    layer.drawImage(photo,0,0,shot.w,shot.h);
  }

  function refreshActors() {
    clearTimeout(actorTimer);
    if (!ctx || document.hidden) return;
    const still = reduce.matches || ["countdown","go"].includes(game.dataset.state);
    draw(performance.now(), still);
    if (!still) actorTimer = setTimeout(refreshActors, 100);
  }

  function frameScene() {
    shot = portrait.matches ? shots.portrait : shots.wide;
    canvas.width = shot.w;
    canvas.height = shot.h;
    fans = shot.fans;
    prepareFence();
    refreshActors();
  }
  function registerLights() {
    if (!photo.complete || !photo.naturalWidth) return;
    const lamps = scene.querySelector(".grid-practicals");
    lamps.style.backgroundImage = 'url("' + photo.currentSrc + '")';
    prepareFence();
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
