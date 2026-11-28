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
      sections: [[9,109,112,116,9,1.05], [17,87,162,117,11,.76],
                 [9,31,146,95,10,.72], [108,120,194,123,7,.65]],
      crew: [[352,131,.7], [387,134,.85], [430,140,1.08], [464,142,1.13]],
      trolley: [374,129,405,132,.81],
      boards: [[388,106,10],[445,103,15]],
      // [x, top rail, concrete wall] for each panel joint, in artwork coordinates.
      fence: [[263,120,128],[278,119,129],[291,119,131],[305,118,132],
              [316,117,133],[329,116,135],[341,114,136],[361,113,138],
              [387,111,142],[430,110,148],[477,108,154],[480,108,155]],
    },
    portrait: {
      w: 270, h: 480,
      sections: [[8,259,76,259,9,1.28], [20,230,106,255,10,.81],
                 [7,168,81,228,9,.78], [77,257,114,255,7,.6]],
      crew: [[167,257,.63], [194,260,.86], [218,268,1.05], [259,279,1.25]],
      trolley: [170,261,192,267,.71],
      boards: [[212,237,9],[245,229,12]],
      fence: [[151,253,258],[156,253,260],[163,253,262],[172,254,264],
              [184,256,267],[198,258,272],[212,260,276],[231,263,283],
              [259,267,292],[270,269,296]],
    },
  };
  const jerseys = [["#ffbd60","#e26c5c"],["#83e7bd","#339f9e"],["#ffc0b5","#ce5877"],
    ["#ffebbd","#b290b4"],["#96cefb","#7177bb"],["#f39365","#ac4e53"]];
  const teams = [["#f5b45d","#bd5d56"],["#59c9bf","#307083"],["#ea8cac","#954c7a"]];
  const ink = "#29203d";
  const skin = ["#ffd192", "#e9a273", "#b87965"];
  let actorTimer;
  let shot, fans, fence;
  const epoch = performance.now();
  let reactionAt = -Infinity;

  // Arms, torsos and legs are separate pixel shapes. Movement changes the pose,
  // not the background texture: no shivering slices of fences or bleachers.
  function fan({x,y,s,i}, mood) {
    const [light,shade] = jerseys[i % jerseys.length];
    const face = skin[i % skin.length];
    const hop = mood === 2 ? 1 : 0;
    ctx.save();
    ctx.translate(Math.round(x), Math.round(y));
    ctx.scale(s,s);
    const rect = (c,x,y,w,h) => { ctx.fillStyle = c; ctx.fillRect(x,y-hop,w,h); };
    rect(ink,-3,-5,6,5);
    rect(shade,-2,-5,4,5);
    rect(light,-2,-5,3,3);
    rect(face,-1,-8,3,3);
    rect(ink,-1,-9,3,1);
    if (mood) {
      rect(light,-4,-7,2,3);
      rect(face,-4,-8,1,1);
      rect(light,2,mood === 2 ? -8 : -6,2,3);
      rect(face,3,mood === 2 ? -9 : -7,1,1);
    } else {
      rect(shade,2,-4,2,2);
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
    const cheer = !still && now - reactionAt < 2400;
    ctx.clearRect(0, 0, shot.w, shot.h);
    for (const person of fans) {
      const beat = ((t - person.x*21 + person.row*130) % 4300 + 4300) % 4300;
      const mood = still ? 0 : cheer ? 1 + Math.floor((t/145 + person.i)%2) :
        beat < 700 ? (beat < 260 ? 1 : 2) : beat > 3400 && person.i % 9 === 0 ? 1 : 0;
      fan(person, mood);
    }
    shot.boards.forEach(([x,y,width],i) => {
      for (let col = 0; col < width; col += 2) {
        ctx.fillStyle = (col+i+Math.floor(t/330))%5 < 2 ? "#a1f6b9" : "#3c8e91";
        ctx.fillRect(x+col,y-Math.floor(col/5),1,1);
        ctx.fillRect(x+col,y+2-Math.floor(col/5),1,1);
      }
    });
    shot.crew.forEach(([x,y,s],i) => mechanic(x,y,s,i,Math.floor(t/260+i*1.1)%8,false));
    if (shot.trolley.length) {
      const [x0,y0,x1,y1,s] = shot.trolley;
      const cycle = (t%9200)/9200;
      const p = 1 - Math.abs(2*cycle-1);
      const x = Math.round(x0+(x1-x0)*p);
      const y = Math.round(y0+(y1-y0)*p);
      const d = cycle < .5 ? 1 : -1;
      const step = Math.floor(t/150);
      ctx.fillStyle = "#26233d";
      ctx.fillRect(x+d*7-2,y-8,9,7);
      ctx.fillStyle = "#7a7393";
      ctx.fillRect(x+d*7-2,y-8,9,2);
      ctx.fillStyle = "#ffc36c";
      ctx.fillRect(x+d*7-3,y-3,11,2);
      ctx.fillStyle = ink;
      ctx.fillRect(x+d*7-2,y-1,2,2);
      ctx.fillRect(x+d*7+5,y-1,2,2);
      mechanic(x-2*d,y,s,1,step,true,d);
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
    fans = [];
    shot.sections.forEach(([x0,y0,x1,y1,spacing,s], row) => {
      for (let x=x0; x<=x1; x+=spacing) {
        const i = fans.length;
        fans.push({x,y:y0+(y1-y0)*(x-x0)/(x1-x0),s:s*(1-(x-x0)/(x1-x0)*.37),i,row});
      }
    });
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
  const nightCurves = [[.006,.026,.052,.082,.125,.185,.29,.56,.97],
                      [.012,.034,.067,.106,.16,.23,.36,.66,.98],
                      [.027,.055,.094,.145,.209,.29,.43,.73,1]];
  function relight() {
    const time = serverTime + (Date.now() - opened);
    const p = deadline && serverTime ? clamp(1 - (deadline-time)/week) : 0;
    const night = smooth(clamp((p-.36)/.64));
    matte.style.setProperty("--dusk", p.toFixed(6));
    matte.style.setProperty("--night", night.toFixed(6));
    matte.style.setProperty("--sun-visible", (1-smooth(clamp((p-.62)/.2))).toFixed(5));
    saturation.setAttribute("values", (1 - .58 * night).toFixed(5));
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
