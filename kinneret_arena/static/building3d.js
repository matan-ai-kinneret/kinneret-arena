// The projector's 3D view (/?3d=1): a cutaway of the library at night. Public data from /view only.
// createBuilding(container, api) returns { update(view), cue(kind), fly(name, isHouse, roomId), dispose() }, and throws without WebGL.
// api: { characterSvg(name, house, mood), color(name, house), eggs (optional), fail(error) }.
import * as THREE from "/three.js";

const FH = 3.75, DEPTH = 4.6, BASE = 1.5, LEFT = -18.4, ROOMS_R = 14.6, RIGHT = 17.8, TOP = BASE + 3 * FH;
const FRONT = DEPTH / 2, ROWS = [4.6, 6.6, 8.6], MID = (LEFT + RIGHT) / 2;
const WARM = 0xffb45a, CYAN = 0x22d3f7, GOLD = 0xffc94a, RED = 0xff4d6d;
const FONT = '"Segoe UI", system-ui, sans-serif';

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const ease = k => k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
function seedOf(text) { let h = 2166136261; for (const c of text) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; } return h; }

export function createBuilding(container, api) {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const eggs = () => api.eggs || null;
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power",
    failIfMajorPerformanceCaveat: true });                   // throws without WebGL, and when it would be drawn in software
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
  renderer.setClearColor(0x000000, 0);
  const canvas = renderer.domElement;

  // ---------------- the sky is plain CSS behind a transparent canvas: cheap, and it fades between times of day
  const skyOf = (top, mid, low) => `linear-gradient(180deg, ${top}, ${mid} 58%, ${low})`;
  const SKIES = {
    bids: skyOf("#06113a", "#12306b", "#1a2c5c"), trading: skyOf("#0b0f3a", "#2a2a72", "#6b3f6e"),
    meeting: skyOf("#1c0418", "#4a0b24", "#200616"), done: skyOf("#010414", "#071034", "#0b1440"),
    lobby: skyOf("#020a26", "#0b1d57", "#12235a"), dawn: skyOf("#1d2a66", "#a2577a", "#f0a45c"),
    blackout: skyOf("#000209", "#030a20", "#050b1c"),
  };
  const skies = Object.entries(SKIES).map(([name, css]) => {
    const d = document.createElement("div");
    d.style.cssText = `position:absolute;inset:0;background:${css};opacity:0;transition:opacity 1.6s ease;`;
    container.append(d);
    return [name, d];
  });
  container.append(canvas);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1.8, 1, 260);
  const hemi = new THREE.HemisphereLight(0xaec3ff, 0x1a1430, 1.5);
  const sun = new THREE.DirectionalLight(0xbfd2ff, 1.1); sun.position.set(-8, 18, 16);
  const alarm = new THREE.PointLight(RED, 0, 40, 1.4); alarm.position.set(MID, 6, 9);
  const hallLight = new THREE.PointLight(WARM, 25, 34, 1.6); hallLight.position.set(MID, 5, 9);
  const spot = new THREE.SpotLight(0xfff0c0, 0, 40, .22, .5, 1); spot.position.set(MID, 15, 14); spot.target.position.set(MID, 0, 6.6);
  scene.add(hemi, sun, alarm, hallLight, spot, spot.target);

  // ---------------- shared geometries, materials and textures, so that dispose() can free every one
  const owned = new Set();
  const keep = x => { owned.add(x); return x; };
  const unitBox = keep(new THREE.BoxGeometry(1, 1, 1));
  const unitPlane = keep(new THREE.PlaneGeometry(1, 1));
  const mats = new Map();
  const lambert = (color, emissive = 0, key = `l${color}:${emissive}`) => {
    if (!mats.has(key)) mats.set(key, keep(new THREE.MeshLambertMaterial({ color, emissive })));
    return mats.get(key);
  };
  const basic = opts => keep(new THREE.MeshBasicMaterial(opts));
  const still = new Map();                                   // boxes that never move: one instanced draw per material
  const matrix = new THREE.Matrix4(), upright = new THREE.Quaternion();
  function box(w, h, d, material, x, y, z, parent = scene) {
    if (parent === scene) {
      if (!still.has(material)) still.set(material, []);
      still.get(material).push(matrix.compose(new THREE.Vector3(x, y, z), upright, new THREE.Vector3(w, h, d)).clone());
      return null;
    }
    const m = new THREE.Mesh(unitBox, material); m.scale.set(w, h, d); m.position.set(x, y, z); parent.add(m); return m;
  }
  function flush() {
    for (const [material, list] of still) {
      const mesh = new THREE.InstancedMesh(unitBox, material, list.length);
      list.forEach((m, i) => mesh.setMatrixAt(i, m));
      mesh.frustumCulled = false; scene.add(mesh);
    }
    still.clear();
  }
  function plane(w, h, material, x, y, z, parent = scene) {
    const m = new THREE.Mesh(unitPlane, material); m.scale.set(w, h, 1); m.position.set(x, y, z); parent.add(m); return m;
  }
  function canvasTex(w, h, draw) {
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    const g = c.getContext("2d"); draw(g, w, h);
    const t = keep(new THREE.CanvasTexture(c)); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    return t;
  }
  const glowTex = canvasTex(128, 128, g => {
    const r = g.createRadialGradient(64, 64, 2, 64, 64, 64);
    r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(.35, "rgba(255,255,255,.45)"); r.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  });
  function sprite(map, w, h, extra = {}) {
    const m = keep(new THREE.SpriteMaterial({ map, transparent: true, depthWrite: false, ...extra }));
    const s = new THREE.Sprite(m); s.scale.set(w, h, 1); return s;
  }
  const glow = (color, size, opacity) => sprite(glowTex, size, size, { color, opacity, blending: THREE.AdditiveBlending });
  function roundRect(g, x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, r); }
  function textTex(text, opts) {
    const { w = 512, h = 96, size = 58, color = "#eef3ff", bg = null, border = null, weight = 800 } = opts;
    return canvasTex(w, h, g => {
      g.font = `${weight} ${size}px ${FONT}`;
      const tw = Math.min(w - 36, g.measureText(text).width);
      if (bg) { roundRect(g, (w - tw) / 2 - 16, 4, tw + 32, h - 8, (h - 8) / 2.4); g.fillStyle = bg; g.fill(); if (border) { g.lineWidth = 4; g.strokeStyle = border; g.stroke(); } }
      g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = color;
      g.fillText(text, w / 2, h / 2 + 3, w - 36);
    });
  }

  // ---------------- the ground, the plinth, the stairs, the roof, the stars and the moon
  const ground = new THREE.Mesh(keep(new THREE.PlaneGeometry(200, 90)), lambert(0x0a1440));
  ground.rotation.x = -Math.PI / 2; ground.position.set(0, -.02, -18); scene.add(ground);
  box(39, .06, 8, lambert(0x17275c), MID, 0, 6.4);                                // the hall floor
  for (let x = -19; x <= 19; x += 2) box(.04, .02, 8, lambert(0x24397c), MID + x, .04, 6.4);
  box(39, .12, .12, lambert(0x2b4aa0, 0x0a2a66), MID, .06, 10.4);
  const hallSign = plane(9, 1, basic({ map: textTex("THE HALL · no room yet", { w: 900, h: 110, size: 62, color: "#7f90c9" }), transparent: true, depthWrite: false }), MID, .08, 9.9);
  hallSign.rotation.x = -Math.PI / 2;
  const WIDTH = RIGHT - LEFT;
  box(WIDTH + .6, BASE, DEPTH + .5, lambert(0x131f4d), MID, BASE / 2, -.1);        // the plinth
  for (let x = LEFT + .9; x < RIGHT; x += 1.7) box(.08, BASE - .5, .05, lambert(0x1d2c66), x, BASE / 2 - .1, FRONT + .18);
  box(WIDTH + .9, .16, DEPTH + .8, lambert(0x2c3f86), MID, BASE - .06, -.05);
  // the hatch
  const HATCH_X = LEFT + .75;
  const hatch = new THREE.Group(); hatch.position.set(HATCH_X, .62, FRONT + .2); hatch.scale.setScalar(1.15); scene.add(hatch);
  box(1.5, 1, .08, lambert(0x2a1c14), 0, 0, 0, hatch); box(1.3, .08, .06, lambert(0x6b4a2a), 0, .18, .06, hatch);
  box(1.3, .08, .06, lambert(0x6b4a2a), 0, -.22, .06, hatch); box(.14, .14, .08, lambert(0xc9a24a, 0x3a2a00), .45, 0, .08, hatch);
  const hatchGlow = glow(0x7dffb0, 5, 0); hatchGlow.material.depthTest = false; hatchGlow.renderOrder = 3; hatchGlow.position.set(0, .2, .3); hatch.add(hatchGlow);
  const beam = glow(0x7dffb0, 1, 0); beam.material.depthTest = false; beam.renderOrder = 3; beam.scale.set(1.8, 8, 1); beam.position.set(0, 2.6, .4); hatch.add(beam);
  const hatchRim = plane(1.66, 1.14, basic({ color: 0x7dffb0, transparent: true, opacity: 0 }), 0, 0, -.02, hatch);

  // the stair tower
  const towerX = (ROOMS_R + RIGHT) / 2, towerW = RIGHT - ROOMS_R;
  box(towerW, 3 * FH, .2, lambert(0x101b45), towerX, BASE + 1.5 * FH, -FRONT);
  for (let f = 0; f < 3; f++) {
    const y = BASE + f * FH, dir = f % 2 ? -1 : 1;
    for (let i = 0; i < 9; i++) box(.3, .14, 1.5, lambert(0x3a4f99, 0x08103a), towerX + dir * (-1.2 + i * .3), y + .2 + i * (FH - .2) / 9, -.3);
    const win = glow(CYAN, 1.8, .22); win.position.set(towerX, y + 2.3, -FRONT + .2); scene.add(win);
    box(towerW, .2, DEPTH, lambert(0x2c3f86), towerX, y + FH, 0);
  }
  box(.18, 3 * FH, DEPTH, lambert(0x26387c), RIGHT, BASE + 1.5 * FH, 0);
  box(.18, 3 * FH, DEPTH, lambert(0x26387c), LEFT, BASE + 1.5 * FH, 0);
  box(WIDTH + .7, .34, DEPTH + .7, lambert(0x2f448f, 0x060d30), MID, TOP + .17, 0);           // the roof
  for (let x = LEFT; x <= RIGHT + .1; x += WIDTH / 22) box(.5, .34, .3, lambert(0x2f448f, 0x060d30), x, TOP + .5, FRONT + .2);
  const signTex = canvasTex(1024, 150, (g, w, h) => {
    roundRect(g, 6, 6, w - 12, h - 12, 28); g.fillStyle = "#07123a"; g.fill(); g.lineWidth = 8; g.strokeStyle = "#22d3f7"; g.stroke();
    g.font = `900 82px ${FONT}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#ffe08a";
    g.shadowColor = "#ffc94a"; g.shadowBlur = 18; g.fillText("KINNERET  LIBRARY", w / 2, h / 2 + 4, w - 80);
  });
  const sign = plane(10, 1.46, basic({ map: signTex, transparent: true }), MID - 1.5, TOP + 1.35, .6);
  box(.14, .9, .14, lambert(0x3a4f99), MID - 5.6, TOP + .55, .5); box(.14, .9, .14, lambert(0x3a4f99), MID + 2.6, TOP + .55, .5);
  const signGlow = glow(GOLD, 9, .16); signGlow.position.set(MID - 1.5, TOP + 1.3, .2); signGlow.scale.set(14, 3.4, 1); scene.add(signGlow);
  const saleTex = textTex("⚡ FLASH SALE ⚡", { w: 640, h: 140, size: 74, color: "#ff8ad8", bg: "#2a0630", border: "#ff5cc8" });
  const sale = sprite(saleTex, 6.4, 1.4); sale.position.set(MID + 9, TOP + 1.45, 1); sale.visible = false; scene.add(sale);

  const starGeo = keep(new THREE.BufferGeometry());
  const starPos = [];
  for (let i = 0; i < 160; i++) { const h = seedOf(`star${i}`); starPos.push((h % 1000) / 1000 * 140 - 70, 8 + ((h >>> 10) % 1000) / 1000 * 30, -30); }
  starGeo.setAttribute("position", new THREE.Float32BufferAttribute(starPos, 3));
  const stars = new THREE.Points(starGeo, keep(new THREE.PointsMaterial({ color: 0xcfe0ff, size: 2, sizeAttenuation: false, transparent: true, opacity: .8 })));
  scene.add(stars);
  const moonTex = canvasTex(128, 128, g => {
    g.fillStyle = "#f4f1d8"; g.beginPath(); g.arc(64, 64, 50, 0, 7); g.fill();
    g.fillStyle = "#d9d4ae"; for (const [x, y, r] of [[46, 44, 11], [80, 70, 15], [56, 86, 7]]) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); }
  });
  const moon = sprite(moonTex, 1.9, 1.9); moon.position.set(LEFT + 8, TOP + 1.9, -5); scene.add(moon);
  const moonHalo = glow(0xbfd2ff, 6, .25); moonHalo.position.copy(moon.position); scene.add(moonHalo);
  // lamp posts at the hall's two ends
  const lamps = [];
  for (const x of [LEFT - 1.1, RIGHT + 1.1]) {
    box(.16, 3.4, .16, lambert(0x3a4f99), x, 1.7, 6); box(.5, .4, .5, lambert(0xffd98a, 0xcc8a20), x, 3.55, 6);
    const l = glow(WARM, 3.4, .6); l.position.set(x, 3.55, 6); scene.add(l); lamps.push(l);
  }

  // ---------------- the rooms, built from the first view that has them
  const rooms = new Map();
  const tapeTex = canvasTex(512, 40, (g, w, h) => {
    g.fillStyle = "#ffc94a"; g.fillRect(0, 0, w, h); g.fillStyle = "#111";
    for (let x = -40; x < w; x += 56) { g.beginPath(); g.moveTo(x, h); g.lineTo(x + 28, h); g.lineTo(x + 28 + h, 0); g.lineTo(x + h, 0); g.fill(); }
  });
  const screenTex = canvasTex(256, 150, (g, w, h) => {
    g.fillStyle = "#06243f"; g.fillRect(0, 0, w, h); g.strokeStyle = "#22d3f7"; g.lineWidth = 9; g.strokeRect(5, 5, w - 10, h - 10);
    g.lineWidth = 7; g.beginPath(); [[30, 110], [75, 80], [120, 96], [170, 48], [224, 62]].forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.stroke();
    g.fillStyle = "#7de8ff"; g.fillRect(30, 26, 110, 12);
  });
  const chairGeo = keep(new THREE.BoxGeometry(.42, .5, .42));
  function buildRooms(list) {
    const floors = {};
    for (const r of list) (floors[r.id[1]] = floors[r.id[1]] || []).push(r);
    Object.keys(floors).sort().forEach((key, level) => {
      const row = floors[key], weights = row.map(r => 1 + r.capacity * .22), total = weights.reduce((a, b) => a + b, 0);
      let x = LEFT;
      row.forEach((r, i) => {
        const w = (ROOMS_R - LEFT) * weights[i] / total, cx = x + w / 2, y = BASE + level * FH;
        x += w;
        const wall = keep(new THREE.MeshLambertMaterial({ color: 0x1b2a68, emissive: 0x000000 }));
        box(w - .1, FH - .2, .2, wall, cx, y + FH / 2, -FRONT);
        box(w, .2, DEPTH, lambert(0x3a52a6, 0x060d30), cx, y + FH, 0);             // the slab above
        box(w - .14, .06, DEPTH - .2, lambert(0x3a2f4f), cx, y + .09, 0);         // the floor boards
        box(.14, FH, DEPTH, lambert(0x2c3f86), cx + w / 2, y + FH / 2, 0);
        // windows, on the back wall
        const windows = [], nWin = Math.max(1, Math.floor(w / 3.6));
        const winMat = keep(new THREE.MeshBasicMaterial({ color: 0x24408a }));
        for (let k = 0; k < nWin; k++) {
          const wx = cx - w / 2 + (k + .5) * w / nWin - (r.screen ? w * .12 : 0);
          box(1.15, 1.35, .06, lambert(0x0c1540), wx, y + 1.65, -FRONT + .13);
          windows.push(plane(.98, 1.18, winMat, wx, y + 1.65, -FRONT + .18));
          box(.07, 1.18, .02, lambert(0x0c1540), wx, y + 1.65, -FRONT + .2);
        }
        // the screen
        let screen = null, screenGlow = null;
        if (r.screen) {
          const sx = cx + w / 2 - 1.25;
          screen = basic({ map: screenTex });
          plane(1.7, 1, screen, sx, y + 1.75, -FRONT + .24);
          screenGlow = glow(CYAN, 3, .35); screenGlow.position.set(sx, y + 1.75, -FRONT + .4); scene.add(screenGlow);
        }
        // desks and one chair per seat
        const seats = r.capacity, perRow = Math.ceil(seats / 2), span = Math.min(w - 1.1, perRow * 1.15);
        const chairs = new THREE.InstancedMesh(chairGeo, lambert(0x5a6cc0, 0x0a1038), seats), m4 = new THREE.Matrix4();
        for (let k = 0; k < seats; k++) {
          const back = k < perRow, n = back ? perRow : seats - perRow, col = back ? k : k - perRow;
          m4.makeTranslation(cx - span / 2 + (col + .5) * span / n, y + .35, back ? -1.55 : .15);
          chairs.setMatrixAt(k, m4);
        }
        scene.add(chairs);
        box(span, .1, .95, lambert(0xa9744a, 0x1e0f05), cx, y + .72, -.7);
        for (const dx of [-span / 2 + .12, span / 2 - .12]) box(.1, .62, .7, lambert(0x6e482c), cx + dx, y + .41, -.7);
        // the warm light of an occupied room
        const warm = glow(WARM, 1, 0); warm.position.set(cx, y + 1.9, -.9); warm.scale.set(w * 1.05, FH * 1.15, 1); scene.add(warm);
        // the door plate: room and seats, big enough for the back row
        const text = `${r.id}  ·  ${r.capacity} seats${r.screen ? "  🖥️" : ""}`;
        const pw = Math.min(w - .2, 5.8);
        const plate = plane(pw, pw * 96 / 512,
          basic({ map: textTex(text, { size: 70, bg: "rgba(4,10,40,.92)", border: "#22d3f7" }), transparent: true }), cx, y + FH - .2, FRONT + .42);
        plate.renderOrder = 2;
        // the maintenance tape
        const tape = new THREE.Group(); tape.visible = false;
        const tapeMat = basic({ map: tapeTex });
        for (const [dy, a] of [[1.25, .2], [1.25, -.2]]) plane(Math.hypot(w - .3, 1), .32, tapeMat, cx, y + dy, FRONT + .1 + a * .05, tape).rotation.z = a * 2.2 * Math.min(1, 5 / w);
        const closedTag = sprite(textTex("🔧 CLOSED", { w: 420, h: 110, size: 68, color: "#ffc94a", bg: "#1a1200", border: "#ffc94a" }), 3.6, .95, { depthTest: false });
        closedTag.position.set(cx, y + 1.3, FRONT + .5); closedTag.renderOrder = 6; tape.add(closedTag); scene.add(tape);
        const more = sprite(null, .9, .5, { depthTest: false }); more.visible = false; more.position.set(cx + w / 2 - .7, y + .7, 1.4); scene.add(more);
        const lamp = new THREE.Group(); lamp.visible = false;                       // a library booking is a quiet lamp
        lamp.position.set(cx - w / 2 + .75, y, .4);
        box(.34, .06, .34, lambert(0x3a4f99), 0, .15, 0, lamp); box(.08, .9, .08, lambert(0x3a4f99), 0, .6, 0, lamp);
        box(.6, .3, .6, lambert(0x2f9d77, 0x0c4a34), 0, 1.12, 0, lamp);
        const lg = glow(0xffe2a0, 1.9, .65); lg.position.set(0, .95, .2); lamp.add(lg); scene.add(lamp);
        rooms.set(r.id, { x: cx, y, w, wall, winMat, screen, screenGlow, warm, tape, lamp, more, moreN: 0, level, busy: false, closed: false, knock: 0 });
      });
    });
    flush();
  }

  flush();

  // ---------------- the players: a billboard per character, a name, bubbles, an envelope
  const charCache = new Map();
  function charTexture(name, house, mood = "neutral") {
    const key = `${name}|${house}|${mood}`;
    if (!charCache.has(key)) {
      const c = document.createElement("canvas"); c.width = 220; c.height = 264;
      const tex = keep(new THREE.CanvasTexture(c)); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
      const svg = api.characterSvg(name, house, mood).replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="264" ').replace('viewBox="0 0 100 110"', 'viewBox="-4 -12 108 124"');
      const img = new Image();
      img.onload = () => { c.getContext("2d").drawImage(img, 0, 0, 220, 264); tex.needsUpdate = true; tex.userData.ready = true; };
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
      charCache.set(key, tex);
    }
    return charCache.get(key);
  }
  const shadowTex = canvasTex(64, 64, g => {
    const r = g.createRadialGradient(32, 32, 4, 32, 32, 30); r.addColorStop(0, "rgba(0,0,0,.6)"); r.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  });
  const shadowMat = basic({ map: shadowTex, transparent: true, depthWrite: false });
  const envTex = canvasTex(128, 96, g => {
    roundRect(g, 6, 10, 116, 76, 10); g.fillStyle = "#fff3d0"; g.fill(); g.lineWidth = 6; g.strokeStyle = "#ffc94a"; g.stroke();
    g.beginPath(); g.moveTo(10, 16); g.lineTo(64, 58); g.lineTo(118, 16); g.stroke();
    g.fillStyle = "#c0334d"; g.beginPath(); g.arc(64, 58, 13, 0, 7); g.fill();
  });
  const bubbleTex = ["#22d3f7", "#ffc94a", "#c084fc", "#3ee59b"].map(c => canvasTex(64, 64, g => {
    g.fillStyle = c; g.beginPath(); g.arc(32, 28, 24, 0, 7); g.fill(); g.beginPath(); g.arc(18, 55, 6, 0, 7); g.fill();
    g.fillStyle = "#0b1030"; for (const x of [21, 32, 43]) { g.beginPath(); g.arc(x, 28, 3.6, 0, 7); g.fill(); }
  }));
  const waveTex = canvasTex(160, 48, g => {
    g.strokeStyle = "#5fd8ff"; g.lineWidth = 6; g.lineCap = "round";
    for (const y of [16, 34]) { g.beginPath(); for (let x = 6; x <= 154; x += 4) x === 6 ? g.moveTo(x, y + Math.sin(x / 11) * 6) : g.lineTo(x, y + Math.sin(x / 11) * 6); g.stroke(); }
  });

  const players = new Map();
  function makePlayer(name, house) {
    const g = new THREE.Group();
    const body = sprite(charTexture(name, house), 1.45, 1.74, { alphaTest: .02 }); body.center.set(.5, .04); g.add(body);
    const shadow = plane(1.2, .7, shadowMat, 0, .07, 0, g); shadow.rotation.x = -Math.PI / 2;
    const short = name.length > 13 ? `${name.slice(0, 12)}…` : name;
    const label = sprite(textTex(short, { w: 448, h: 84, size: 60, color: api.color(name, house), bg: "rgba(3,9,36,.88)" }), 3.5, .66, { depthTest: false });
    label.renderOrder = 6; g.add(label);
    const env = sprite(envTex, .85, .64, { depthTest: false }); env.renderOrder = 5; env.visible = false; g.add(env);
    const envGlow = glow(GOLD, 1.5, .4); envGlow.visible = false; g.add(envGlow);
    const lantern = glow(WARM, 2.6, .5); lantern.visible = false; lantern.position.set(.55, .6, .1); g.add(lantern);
    const p = { name, house, g, body, label, env, envGlow, lantern, bubbles: [], seed: seedOf(name), room: null, from: null, t: 1, dur: 1.4, lift: 2,
      pos: new THREE.Vector3(), target: new THREE.Vector3(), slot: 0, row: 0, fresh: true, scale: 1, trait: null, extra: null };
    p.trait = eggs()?.trait?.(name) || null;
    if (p.trait === "waves") { p.extra = sprite(waveTex, 1.3, .39); p.extra.position.set(0, .16, .15); g.add(p.extra); }
    if (p.trait === "glow") { p.extra = glow(0xffa35c, 2.8, .5); p.extra.position.set(0, .8, -.12); g.add(p.extra); }
    if (p.trait === "glitch") { p.extra = sprite(charTexture(name, house), 1.45, 1.74, { color: 0x22d3f7, opacity: .4 }); p.extra.center.set(.5, .04); g.add(p.extra); }
    if (p.trait === "whiskers") { p.extra = sprite(textTex("🐾", { w: 96, h: 96, size: 68 }), .6, .6); p.extra.position.set(.75, .25, .1); g.add(p.extra); }
    scene.add(g); players.set(name, p);
    return p;
  }
  function removePlayer(p) {
    scene.remove(p.g);
    p.g.traverse(o => { if (o.isSprite) { const m = o.material; if (m.map && o === p.label) { m.map.dispose(); owned.delete(m.map); } m.dispose(); owned.delete(m); } });
    players.delete(p.name);
  }

  // ---------------- effects: coins, tape, falling gold, the spotlight, the cat and the owl
  const coinTex = canvasTex(96, 96, g => {
    g.fillStyle = "#ffc94a"; g.beginPath(); g.arc(48, 48, 40, 0, 7); g.fill(); g.lineWidth = 8; g.strokeStyle = "#a8741a"; g.stroke();
    g.fillStyle = "#7a5200"; g.font = `900 48px ${FONT}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("◎", 48, 52);
  });
  const coins = [];
  function coin(fromName, toName) {
    const a = players.get(fromName), b = players.get(toName);
    if (!a || !b || coins.length > 4) return;
    const s = sprite(coinTex, .85, .85, { depthTest: false }); s.renderOrder = 7; scene.add(s);
    coins.push({ s, a, b, t: 0 });
  }
  // small scenes between two characters: only for fun, and picked at random, so they say nothing about the match
  const anticTex = new Map(), scenes = [];
  let nextScene = 5;
  function startScene() {
    const free = [...players.values()].filter(p => p.g.visible && p.t >= 1 && !p.scene && p.name !== winner);
    const a = free[Math.floor(Math.random() * free.length)];
    const b = a && free.filter(p => p !== a && p.room === a.room).sort((x, y) => x.pos.distanceTo(a.pos) - y.pos.distanceTo(a.pos))[0];
    if (!b || a.pos.distanceTo(b.pos) > 9) return;
    const k = api.antics[Math.floor(Math.random() * api.antics.length)], pair = a.pos.x <= b.pos.x ? [a, b] : [b, a];
    const s = { k, pair, t: 0, len: 5.5, icons: [] };
    pair.forEach((p, i) => {
      const e = i ? k.b : k.a;
      if (!anticTex.has(e)) anticTex.set(e, textTex(e, { w: 128, h: 128, size: 84 }));
      const icon = sprite(anticTex.get(e), 1.15, 1.15, { depthTest: false }); icon.renderOrder = 8; p.g.add(icon);
      s.icons.push(icon); p.scene = { s, i };
    });
    scenes.push(s);
  }
  function endScene(s) {
    s.pair.forEach((p, i) => { p.scene = null; p.g.remove(s.icons[i]); s.icons[i].material.dispose(); owned.delete(s.icons[i].material); });
    scenes.splice(scenes.indexOf(s), 1);
  }
  function runScenes(dt, calm) {
    const on = !calm && (phase === "bids" || phase === "trading");
    for (const s of [...scenes]) {
      s.t += dt / s.len;
      if (s.t >= 1 || !on || s.pair.some(p => players.get(p.name) !== p || !p.g.visible || p.t < 1)) endScene(s);
    }
    if (on && time > nextScene) { nextScene = time + 3 + Math.random() * 4; if (scenes.length < 2) startScene(); }
  }
  const rainGeo = keep(new THREE.BufferGeometry());
  const rainPos = new Float32Array(90 * 3);
  rainGeo.setAttribute("position", new THREE.BufferAttribute(rainPos, 3));
  const rain = new THREE.Points(rainGeo, keep(new THREE.PointsMaterial({ map: coinTex, size: .85, transparent: true, alphaTest: .2 })));
  rain.visible = false; rain.frustumCulled = false; scene.add(rain);
  let rainLeft = 0;
  function startRain() {
    for (let i = 0; i < 90; i++) { const h = seedOf(`coin${i}`); rainPos.set([(h % 1000) / 1000 * 28 - 14, 15 + ((h >>> 10) % 100) / 9, 3 + ((h >>> 17) % 70) / 10], i * 3); }
    rainGeo.attributes.position.needsUpdate = true; rain.visible = true; rainLeft = 11;
  }
  const cone = new THREE.Mesh(keep(new THREE.ConeGeometry(2.4, 12, 32, 1, true)),
    basic({ color: 0xfff0b8, transparent: true, opacity: .11, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }));
  cone.position.set(MID, 6, 6.6); cone.visible = false; scene.add(cone);
  const winnerTag = sprite(textTex("👑 WINNER", { w: 460, h: 110, size: 66, color: "#021036", bg: "#ffc94a" }), 3.4, .82, { depthTest: false });
  winnerTag.position.set(MID, 4.9, 6.6); winnerTag.renderOrder = 8; winnerTag.visible = false; scene.add(winnerTag);

  const catTex = awake => canvasTex(160, 128, g => {
    g.fillStyle = "#e8964a"; g.strokeStyle = "#5a2f10"; g.lineWidth = 5;
    const shape = draw => { g.beginPath(); draw(); g.fill(); g.stroke(); };
    if (awake) {
      g.beginPath(); g.moveTo(36, 82); g.quadraticCurveTo(8, 70, 18, 30); g.lineWidth = 12; g.strokeStyle = "#e8964a"; g.stroke(); g.lineWidth = 5; g.strokeStyle = "#5a2f10";
      for (const x of [46, 66, 92, 108]) shape(() => g.roundRect(x, 88, 13, 30, 6));
      shape(() => g.ellipse(76, 82, 46, 26, 0, 0, 7));
      shape(() => { g.moveTo(98, 38); g.lineTo(100, 8); g.lineTo(116, 30); g.lineTo(130, 30); g.lineTo(146, 8); g.lineTo(148, 40); g.arc(123, 50, 27, -.35, Math.PI + .45); g.closePath(); });
      g.fillStyle = "#1b0f08"; for (const x of [112, 134]) { g.beginPath(); g.ellipse(x, 48, 4, 7, 0, 0, 7); g.fill(); }
    } else {
      shape(() => g.ellipse(80, 90, 54, 30, 0, 0, 7));
      shape(() => { g.moveTo(94, 76); g.lineTo(100, 52); g.lineTo(114, 70); g.lineTo(130, 52); g.lineTo(136, 78); g.arc(115, 88, 24, -.4, Math.PI + .4); });
      g.beginPath(); g.arc(104, 90, 6, 0, Math.PI); g.stroke(); g.beginPath(); g.arc(127, 90, 6, 0, Math.PI); g.stroke();
      g.fillStyle = "#cfe0ff"; g.font = `800 30px ${FONT}`; g.fillText("z z", 36, 44);
    }
  });
  const catUp = catTex(true), catDown = catTex(false);
  const cat = sprite(catUp, 1.3, 1.04, { depthTest: false }); cat.center.set(.5, .08); cat.renderOrder = 3; cat.position.set(-6, .05, 9.8); scene.add(cat);
  const catAt = new THREE.Vector3(-6, .05, 9.8);
  const owlTex = canvasTex(96, 112, g => {
    g.fillStyle = "#8a6a4a"; g.beginPath(); g.ellipse(48, 66, 32, 40, 0, 0, 7); g.fill();
    g.beginPath(); g.moveTo(20, 44); g.lineTo(22, 12); g.lineTo(44, 32); g.lineTo(52, 32); g.lineTo(74, 12); g.lineTo(76, 44); g.fill();
    for (const x of [34, 62]) { g.fillStyle = "#fff6d8"; g.beginPath(); g.arc(x, 48, 14, 0, 7); g.fill(); g.fillStyle = "#1b0f08"; g.beginPath(); g.arc(x, 49, 6, 0, 7); g.fill(); }
    g.fillStyle = "#ffc94a"; g.beginPath(); g.moveTo(42, 62); g.lineTo(54, 62); g.lineTo(48, 74); g.fill();
  });
  const owl = sprite(owlTex, .95, 1.1); owl.center.set(.5, .05); owl.position.set(LEFT + 2, TOP + .34, FRONT); owl.visible = false; scene.add(owl);
  const books = new THREE.Group(); books.visible = false; scene.add(books);
  [[LEFT - .2, 8.4], [RIGHT + .2, 8], [LEFT + 1, 3.6]].forEach(([x, z], n) => {
    [0xff4d6d, 0x0a96f6, 0x3ee59b, 0xffc94a, 0xc084fc].forEach((c, i) => { const b = box(1.1, .2, .8, lambert(c), x, .15 + i * .21, z, books); b.rotation.y = ((i * 7 + n * 3) % 5 - 2) * .12; });
  });

  // ---------------- state from /view
  let view = null, phase = "lobby", eventId = null, seen = null, winner = null, focus = null, knockAt = -9, flickerAt = -9, basementAt = -9, time = 0;
  const flights = new Set();                                                       // players the page asked to fly

  function isHouse(name) { return (view?.house || []).includes(name); }

  function update(v) {
    view = v;
    if (v.rooms?.length && !rooms.size) buildRooms(v.rooms);
    phase = v.phase || "lobby";
    const fx = v.event?.effects || {}, ev = v.event?.id || null;
    if (ev !== eventId) { eventId = ev; if (ev === "windfall" && !reduce.matches) startRain(); }
    const today = v.date;
    const names = v.players || [];
    for (const p of [...players.values()]) if (!names.includes(p.name)) removePlayer(p);
    const inRoom = new Map();
    winner = phase === "done" ? (v.score || [])[0]?.agent || null : null;
    for (const [id, r] of rooms) {
      const mine = (v.bookings || []).filter(b => b.room === id && today && b.start.startsWith(today)).sort((a, b) => a.start.localeCompare(b.start));
      const people = mine.filter(b => !b.agent.startsWith("library")).map(b => b.agent).filter((a, i, all) => all.indexOf(a) === i && names.includes(a) && !inRoom.has(a) && a !== winner);
      const fit = Math.max(1, Math.min(3, Math.floor(r.w / 1.9)));
      people.forEach((a, i) => inRoom.set(a, i < fit ? { id, i, n: Math.min(people.length, fit) } : { id, hidden: true }));
      const extra = Math.max(0, people.length - fit);
      if (extra !== r.moreN) {
        r.moreN = extra;
        if (r.more.material.map) { r.more.material.map.dispose(); owned.delete(r.more.material.map); r.more.material.map = null; }
        if (extra) r.more.material.map = textTex(`+${extra}`, { w: 160, h: 90, size: 60, color: "#22d3f7", bg: "#030924" });
        r.more.material.needsUpdate = true; r.more.visible = extra > 0;
      }
      r.lamp.visible = mine.some(b => b.agent.startsWith("library"));
      r.busy = people.length > 0;
      r.closed = fx.closed_room === id;
      r.tape.visible = r.closed;
    }
    const hall = names.filter(n => !inRoom.has(n) && n !== winner).sort();
    const rowsN = hall.length <= 8 ? 1 : hall.length <= 18 ? 2 : 3, per = Math.ceil(hall.length / rowsN);
    for (const name of names) {
      let p = players.get(name);
      if (p && p.house !== isHouse(name)) { removePlayer(p); p = null; }
      p = p || makePlayer(name, isHouse(name));
      const place = inRoom.get(name);
      let room = null;
      p.g.visible = !place?.hidden;
      if (place) {
        const r = rooms.get(place.id);
        room = place.id;
        const step = Math.min(3.2, (r.w - .4) / Math.max(1, place.n || 1));
        p.target.set(r.x + ((place.i || 0) - ((place.n || 1) - 1) / 2) * step, r.y + .12, 1.25);
        p.scale = 1.12;
      } else if (name === winner) {
        p.target.set(MID, .05, 6.6); p.scale = 1.8;
      } else {
        const i = hall.indexOf(name), row = i % rowsN, col = Math.floor(i / rowsN);
        const span = Math.min(33.5, per * 4.6), lane = span / Math.max(1, per), x = -span / 2 + (col + .5) * lane + (row - (rowsN - 1) / 2) * lane / rowsN;
        p.target.set(MID + .5 + (phase === "done" && Math.abs(x) < 4 ? x + (x < 0 ? -4 : 4) : x), .05, ROWS[rowsN === 1 ? 1 : row]);
        p.row = row; p.scale = 1.15;
      }
      if (p.fresh) { p.pos.copy(p.target); p.fresh = false; p.room = room; p.t = 1; }
      else if (p.room !== room) {
        const flew = flights.delete(name);
        p.from = p.g.position.clone(); p.t = 0; p.room = room;
        p.dur = room ? 1.9 : 1.2; p.lift = room ? (flew ? 3.2 : 2.2) : .6;
        if (room && flew) focus = { x: p.target.x, y: p.target.y + 1.4, until: time + 3.2 };
      }
      p.pos.copy(p.target);
      p.env.visible = p.envGlow.visible = phase === "bids" && (v.bidders || []).includes(name);
      const n = clamp(Number(v.councils?.[name]) || 0, 0, 4);
      p.mood = name === winner ? "celebrating" : phase === "done" ? "neutral" : phase === "meeting" ? "worried" : n ? "thinking" : p.room ? "happy" : "neutral";
      while (p.bubbles.length < n) { const s = sprite(bubbleTex[p.bubbles.length], .34, .34, { depthTest: false }); s.renderOrder = 5; p.g.add(s); p.bubbles.push(s); }
      p.bubbles.forEach((s, i) => s.visible = i < n);
    }
    flights.clear();
    const events = v.events || [];
    if (seen === null) seen = events.length ? Math.max(...events.map(e => e.n)) : -1;
    for (const e of events) {
      if (e.n <= seen) continue;
      seen = e.n;
      if (e.kind === "sale") coin(e.other, e.agent);
      else if (e.kind === "trade") coin(e.agent, e.other);
    }
    const sky = ev === "blackout" ? "blackout" : phase === "meeting" || phase === "done" ? phase : ev === "rush_hour" ? "dawn" : SKIES[phase] ? phase : "lobby";
    for (const [name, d] of skies) d.style.opacity = name === sky ? 1 : 0;
  }

  // ---------------- the camera: fit the whole building, drift slowly, glide to where something happens
  const look = new THREE.Vector3(0, 6, 1), aim = new THREE.Vector3(0, 6, 1);
  let dist = 50, fitDist = 50, size = [0, 0];
  const corners = [[LEFT - 1.3, 0, 9], [RIGHT + 1.3, 0, 9], [MID - 6, 0, 10.4], [MID + 6, 0, 10.4], [LEFT - .3, TOP + .7, FRONT], [RIGHT + .3, TOP + .7, FRONT],
    [MID - 6.5, TOP + 2.1, .6], [MID + 3.5, TOP + 2.1, .6]].map(c => new THREE.Vector3(...c));
  const HOME = new THREE.Vector3(MID, 6, 3), ELEV = .25;
  function place(target, d, az) {
    camera.position.set(target.x + Math.sin(az) * d * Math.cos(ELEV), target.y + Math.sin(ELEV) * d, target.z + Math.cos(az) * d * Math.cos(ELEV));
    camera.lookAt(target);
  }
  const v3 = new THREE.Vector3();
  function fit() {
    let lo = 15, hi = 200;
    for (let k = 0; k < 22; k++) {
      const d = (lo + hi) / 2; place(HOME, d, 0); camera.updateMatrixWorld();
      const ok = corners.every(c => { v3.copy(c).project(camera); return Math.abs(v3.x) < .99 && Math.abs(v3.y) < .99; });
      if (ok) hi = d; else lo = d;
    }
    fitDist = hi;
  }
  function resize() {
    const w = container.clientWidth, h = container.clientHeight;
    if (!w || !h || (w === size[0] && h === size[1])) return;
    size = [w, h]; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); fit(); dist = fitDist;
  }

  // ---------------- every frame
  const color = new THREE.Color(), violet = new THREE.Color(0xb06cff), timer = { last: 0 };
  let level = { hemi: 1.5, sun: 1.1, dim: 1 }, slow = 0, frames = 0, spent = 0;
  function frame(now) {
    const dt = Math.min(.1, (now - (timer.last || now)) / 1000); timer.last = now; time += dt;
    resize();
    if (!size[0]) return;
    if (!slow && time > 2) {                                  // a weak machine: give up sharpness, keep the motion
      spent += dt; frames++;
      if (spent > 3) { if (frames / spent < 28 && renderer.getPixelRatio() > .8) { renderer.setPixelRatio(.8); size = [0, 0]; resize(); slow = 1; } spent = frames = 0; }
    }
    const calm = reduce.matches, k = 1 - Math.exp(-dt * 3), black = eventId === "blackout", meeting = phase === "meeting", done = phase === "done";
    const since = time - flickerAt;                                  // two soft dips, under one a second
    const flicker = since < 2.6 && !calm ? 1 - .45 * Math.max(0, Math.sin(since * 4.6)) ** 2 : 1;
    level.hemi += ((black ? .34 : meeting ? .8 : done ? .75 : eventId === "rush_hour" ? 1.8 : phase === "trading" ? 1.7 : 1.5) - level.hemi) * k;
    level.sun += ((black ? .15 : meeting ? .35 : done ? .35 : eventId === "rush_hour" ? 1.8 : 1.1) - level.sun) * k;
    level.dim += ((black ? .62 : 1) - level.dim) * k;
    hemi.intensity = level.hemi * flicker; sun.intensity = level.sun * flicker;
    sun.color.lerp(color.set(eventId === "rush_hour" ? 0xffb066 : phase === "trading" ? 0xffd0b8 : 0xbfd2ff), k);
    alarm.intensity += ((meeting ? 190 + (calm ? 0 : Math.sin(time * 3.1) * 120) : 0) - alarm.intensity) * Math.min(1, dt * 6);
    hallLight.intensity += ((black ? 4 : meeting ? 0 : 22) - hallLight.intensity) * k;
    spot.intensity += ((done && winner ? 220 : 0) - spot.intensity) * k;
    cone.visible = winnerTag.visible = done && Boolean(winner) && players.has(winner);
    stars.material.opacity = black ? 1 : eventId === "rush_hour" ? .25 : .75;
    books.visible = eventId === "exam_surge";
    sale.visible = eventId === "sale";
    if (sale.visible) sale.material.opacity = calm ? 1 : .85 + .15 * Math.sin(time * 2.4);
    const surge = eventId === "exam_surge" && !calm ? .5 + .5 * Math.sin(time * 2.6) : 0;
    for (const l of lamps) l.material.opacity = black ? .25 : .6;
    for (const r of rooms.values()) {
      const lit = r.busy && !r.closed;
      r.wall.emissive.lerp(color.set(r.closed || black ? 0x000000 : lit ? 0x6a3c0c : 0x02061a), k);
      r.wall.color.lerp(color.set(r.closed ? 0x14182c : lit ? 0x8a6a58 : 0x1b2a68), k);
      color.set(black || r.closed ? 0x0a1230 : eventId === "rush_hour" ? 0xf2a86a : lit ? 0xffcf7a : meeting ? 0x6a1a38 : 0x24408a);
      if (surge && !r.closed) color.lerp(violet, surge * .8);                      // a slow pulse, well under one a second
      r.winMat.color.lerp(color, k);
      r.warm.material.opacity += (((lit && !black ? .34 : 0) + (lit ? surge * .2 : 0)) - r.warm.material.opacity) * k;
      if (r.screen) { r.screen.color.setScalar(black || r.closed ? .08 : flicker); r.screenGlow.material.opacity = black || r.closed ? 0 : .35; }
    }
    // players
    runScenes(dt, calm);
    for (const p of players.values()) {
      const t = time + (p.seed % 1000) / 160;
      const g = p.g;
      if (p.t < 1 && !calm) {
        p.t = Math.min(1, p.t + dt / p.dur);
        const e = ease(p.t);
        g.position.lerpVectors(p.from, p.pos, e);
        g.position.y += Math.sin(e * Math.PI) * p.lift;
        g.position.z += Math.sin(e * Math.PI) * 2.4;
      } else {
        let x = p.pos.x, z = p.pos.z;
        if (!p.room && phase === "trading" && !calm && p.name !== winner) { x += Math.sin(t * .7) * .75; z += Math.cos(t * .53) * .35; }
        if (p.scene && !p.room) {                                     // walk up to each other in the hall
          const { s, i } = p.scene, [a, b] = s.pair, side = i ? 1 : -1;
          x = (a.pos.x + b.pos.x) / 2 + side * .95; z = (a.pos.z + b.pos.z) / 2 + .1;
          if (s.k.move === "chase" && s.t > .15 && s.t < .85) x += Math.sin(time * 2.6 + i * .5) * 1.7;
        }
        v3.set(x, p.pos.y, z);
        if (calm) g.position.copy(v3); else g.position.lerp(v3, 1 - Math.exp(-dt * 4));
      }
      g.scale.setScalar(p.scale);
      const act = p.scene && p.scene.s.t > .15 && p.scene.s.t < .9 ? p.scene.s.k : null;
      p.body.material.rotation = !act ? 0 : act.move === "dance" ? Math.sin(time * 5) * .2 : act.move === "talk" ? Math.sin(time * 3 + p.scene.i * 2) * .07 : 0;
      if (p.scene) {
        const icon = p.scene.s.icons[p.scene.i], pop = Math.min(1, p.scene.s.t * 8, (1 - p.scene.s.t) * 8);
        icon.scale.set(1.15 * pop, 1.15 * pop, 1); icon.position.set((p.scene.i ? 1 : -1) * .75, 1.45 + Math.sin(time * 3 + p.scene.i) * .07, .15);
      }
      const bob = act && act.move !== "talk" ? Math.abs(Math.sin(time * 5)) * (act.move === "jump" ? .45 : .2) : calm ? 0 : Math.abs(Math.sin(t * (phase === "trading" && !p.room ? 4 : 1.8))) * (p.name === winner ? .22 : .09);
      p.body.position.y = bob;
      p.body.material.color.setScalar(level.dim);
      const stagger = p.room ? 0 : p.scene ? p.scene.i * .55 : (p.row % 2) * .04;      // side by side: one name above the other
      p.label.position.set(0, (p.room ? 1.93 : 2.02) + bob * .5 + stagger, 0);
      p.label.scale.set(p.room ? 3.3 : 3.4, p.room ? .62 : .64, 1);
      if (p.env.visible) {
        const up = .6 + (calm ? 0 : Math.sin(t * 2.2) * .08);
        p.env.position.set(.78, up, .1); p.envGlow.position.set(.78, up, 0);
        p.envGlow.material.opacity = .32 + (calm ? 0 : .16 * Math.sin(t * 2.2));
      }
      p.lantern.visible = black;
      const look = charTexture(p.name, p.house, act ? act.mood : p.mood);                 // swapped only when drawn, so nobody blinks out
      if (look !== p.body.material.map && look.userData.ready) p.body.material.map = look;
      p.bubbles.forEach((s, i) => s.position.set(-.82 - (i % 2) * .08, .4 + i * .37 + (calm ? 0 : Math.sin(t * 2 + i) * .05), .1));       // thoughts beside the head, under the door plates
      if (p.trait === "glitch" && p.extra) {                        // a slow stutter: it jumps once every two seconds, no flashing
        const jump = !calm && (t % 2.1) < .22;
        p.body.position.x = jump ? .09 : 0; p.extra.position.set(jump ? -.16 : .09, bob, -.02); p.extra.material.opacity = jump ? .55 : .2;
      }
      if (p.trait === "waves" && p.extra) p.extra.position.x = calm ? 0 : Math.sin(t * 1.6) * .18;
    }
    for (let i = coins.length - 1; i >= 0; i--) {
      const c = coins[i]; c.t += dt / 1.8;
      if (c.t >= 1) { scene.remove(c.s); c.s.material.dispose(); owned.delete(c.s.material); coins.splice(i, 1); continue; }
      c.s.position.lerpVectors(c.a.g.position, c.b.g.position, ease(c.t));
      c.s.position.y += 1.2 + Math.sin(c.t * Math.PI) * 2.4; c.s.position.z += .8;
    }
    if (rain.visible) {
      rainLeft -= dt;
      for (let i = 0; i < 90; i++) { rainPos[i * 3 + 1] -= dt * (3.2 + (i % 5) * .5); if (rainPos[i * 3 + 1] < 0) rainPos[i * 3 + 1] = rainLeft > 3 ? 15 : -50; }
      rainGeo.attributes.position.needsUpdate = true; if (rainLeft <= 0) rain.visible = false;
    }
    // cues
    const bt = time - basementAt;
    const open = bt < 6 ? Math.min(1, bt, 6 - bt) : 0;
    hatchGlow.material.opacity = open * .75; hatchRim.material.opacity = open * .9; beam.material.opacity = open * .5;
    const kt = time - knockAt;
    hatch.position.x = HATCH_X + (kt < 1.2 && !calm ? Math.sin(kt * 16) * .05 * (1.2 - kt) : 0);
    // the cat and the owl
    const c = eggs()?.cat?.() || { at: "hall" };
    cat.visible = Boolean(c.at);
    if (c.at) {
      const r = c.at !== "hall" && rooms.get(c.at);
      if (r) catAt.set(r.x + r.w / 2 - 1, r.y + .13, 1.5);
      else catAt.set(MID + (calm ? -8 : Math.sin(time * (c.run ? .9 : .11)) * 16), .06, 9.8);
      const asleep = Boolean(r);
      cat.material.map !== (asleep ? catDown : catUp) && (cat.material.map = asleep ? catDown : catUp);
      cat.material.color.setScalar(level.dim);
      cat.position.lerp(catAt, calm ? 1 : 1 - Math.exp(-dt * (c.run ? 3 : 1.6)));
      if (!asleep && !calm) cat.position.y = .06 + Math.abs(Math.sin(time * (c.run ? 11 : 5))) * (c.run ? .3 : .08);
    }
    owl.visible = Boolean(eggs()?.late?.());
    if (owl.visible) owl.scale.y = !calm && (time % 7) < .18 ? .98 : 1.1;
    // the camera
    let tx = HOME.x, ty = HOME.y, tz = HOME.z, d = fitDist, az = 0;
    if (!calm) {
      az = Math.sin(time * .085) * .09;
      d *= 1 + Math.sin(time * .057) * .008;
      if (meeting) { ty = 5.5; tz = 5; d *= .96; }
      else if (done) { ty = 5; d *= .93; }
      else if (focus && time < focus.until) { tx = MID + (focus.x - MID) * .4; ty = HOME.y + (focus.y - HOME.y) * .35; d *= .86; }
    }
    aim.set(tx, ty, tz);
    const glide = calm ? 1 : 1 - Math.exp(-dt * 1.3);
    look.lerp(aim, glide); dist += (d - dist) * glide;
    place(look, dist, az * (focus && time < focus.until ? .4 : 1));
    renderer.render(scene, camera);
  }

  // ---------------- clicks: the roof sign, the cat, the moon (nothing here changes the game)
  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
  function click(e) {
    const r = canvas.getBoundingClientRect();
    mouse.set((e.clientX - r.left) / r.width * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(mouse, camera);
    const hit = ray.intersectObjects([sign, cat, moon, owl].filter(o => o.visible), false)[0]?.object;
    if (hit === sign) eggs()?.roofClick?.();
    else if (hit === cat) eggs()?.catClick?.();
    else if (hit === moon || hit === owl) eggs()?.skyClick?.();
  }
  canvas.addEventListener("click", click);

  const lost = e => { e.preventDefault(); renderer.setAnimationLoop(null); setTimeout(() => api.fail?.(new Error("the WebGL context was lost")), 0); };
  canvas.addEventListener("webglcontextlost", lost);
  let broken = 0;
  const safeFrame = now => {
    try { frame(now); broken = 0; } catch (e) {
      if (++broken > 3) { renderer.setAnimationLoop(null); api.fail?.(e); }
    }
  };
  const visibility = () => { timer.last = 0; renderer.setAnimationLoop(document.hidden ? null : safeFrame); };
  document.addEventListener("visibilitychange", visibility);
  visibility();

  return {
    update,
    cue(kind) {
      if (kind === "flicker") flickerAt = time;
      if (kind === "knock") { knockAt = time; focus = { x: LEFT + 3, y: 2, until: time + 1.8 }; }
      if (kind === "basement") basementAt = time;
    },
    fly(name, _house, roomId) { if (rooms.has(roomId)) flights.add(name); },
    dispose() {
      renderer.setAnimationLoop(null);
      document.removeEventListener("visibilitychange", visibility);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("click", click);
      scene.traverse(o => { if (o.isInstancedMesh) o.dispose(); });
      for (const x of owned) x.dispose();
      owned.clear(); players.clear(); rooms.clear(); charCache.clear();
      renderer.dispose(); if (!renderer.getContext().isContextLost()) renderer.forceContextLoss();
      container.replaceChildren();
    },
  };
}
