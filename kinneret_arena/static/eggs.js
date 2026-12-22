"use strict";
// Easter eggs for the projector. All of them are only for the eyes and the ears: no points, no advantage, nothing that changes the game.
// Loaded after /arena.js (uses its tone() and its mute setting). Player names are compared, never turned into markup.
window.ArenaEggs = (() => {
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const is3d = () => document.body.classList.contains("v3d");
  const make = (cls, text) => { const e = document.createElement("div"); e.className = cls; if (text !== undefined) e.textContent = text; return e; };

  const style = document.createElement("style");
  style.textContent = `
  .eggcard:not(body.v3d *) { position: relative; }
  .eggstage { position: absolute; inset: 2.4rem .6rem .6rem; overflow: hidden; pointer-events: none; z-index: 2; border-radius: 14px; }
  .egg { position: absolute; font-size: 2.2rem; line-height: 1; filter: drop-shadow(0 2px 6px #000a); white-space: nowrap; }
  .eggcat { position: absolute; z-index: 1; width: 3.4rem; height: 2.7rem; transition: left 3s ease-in-out, top 3s ease-in-out; pointer-events: auto; cursor: pointer; }
  .eggcat.run { transition-duration: 1.2s; }
  .egghatch { position: absolute; left: 1.2rem; bottom: .3rem; width: 4.6rem; height: 2rem; border: 3px solid #7dffb0; border-radius: 8px 8px 0 0;
    background: repeating-linear-gradient(0deg, #3a2a18 0 .35rem, #5a4020 .35rem .45rem); box-shadow: 0 0 30px 10px #7dffb066; animation: egghatch 6s ease both; }
  .eggdim { position: absolute; inset: 0; background: #000414; animation: eggdim 2.6s ease both; }
  .eggknock { position: absolute; left: 2rem; bottom: 1rem; font-size: 2.4rem; animation: eggknock 1.6s ease both; }
  .egg-glitch .char { filter: drop-shadow(3px 0 0 #22d3f799) drop-shadow(-3px 0 0 #ff4d6d99); animation: eggglitch 2.1s steps(1) infinite; }
  .egg-waves { position: relative; } .egg-waves::after { content: "≈≈"; position: absolute; left: 0; right: 0; bottom: -.35rem; text-align: center; color: #5fd8ff; font-weight: 900; animation: eggwave 2.4s ease-in-out infinite; }
  .egg-glow .char { filter: drop-shadow(0 0 7px #ffa35c) drop-shadow(0 0 14px #ffa35c88); }
  .egg-whiskers { position: relative; } .egg-whiskers::after { content: "🐾"; position: absolute; right: -.5rem; bottom: -.3rem; font-size: .8rem; }
  .egg-mirror::before { content: "🪞"; position: absolute; left: -.6rem; top: -.2rem; font-size: .8rem; z-index: 1; }
  @keyframes egghatch { 0% { opacity: 0; } 20%, 75% { opacity: 1; } 100% { opacity: 0; } }
  @keyframes eggdim { 0%, 50%, 100% { opacity: 0; } 25%, 75% { opacity: .5; } }
  @keyframes eggknock { 0% { opacity: 0; transform: scale(.6); } 25%, 60% { opacity: 1; transform: scale(1.1); } 100% { opacity: 0; transform: scale(1); } }
  @keyframes eggglitch { 0%, 100% { transform: none; } 6% { transform: translateX(3px) skewX(6deg); } 12% { transform: translateX(-2px); } 18% { transform: none; } }
  @keyframes eggwave { 0%, 100% { transform: translateX(-.25rem); } 50% { transform: translateX(.25rem); } }`;
  document.head.append(style);

  const catSvg = awake => "data:image/svg+xml," + encodeURIComponent(awake
    ? '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 128"><path d="M36 82Q8 70 18 30" stroke="#e8964a" stroke-width="12" fill="none" stroke-linecap="round"/><g fill="#e8964a" stroke="#5a2f10" stroke-width="5"><rect x="50" y="88" width="13" height="30" rx="6"/><rect x="92" y="88" width="13" height="30" rx="6"/><ellipse cx="76" cy="82" rx="46" ry="26"/><path d="M98 40l2-32 18 22h10l18-22 2 34a27 27 0 1 1-50-2z"/></g><ellipse cx="112" cy="48" rx="4" ry="7"/><ellipse cx="134" cy="48" rx="4" ry="7"/></svg>'
    : '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 128"><g fill="#e8964a" stroke="#5a2f10" stroke-width="5"><ellipse cx="80" cy="90" rx="54" ry="30"/><path d="M94 76l6-24 14 18 16-18 6 26a24 24 0 1 1-42-2z"/></g><path d="M98 90q6 7 12 0M121 90q6 7 12 0" stroke="#5a2f10" stroke-width="5" fill="none"/><text x="30" y="46" font-size="30" font-weight="800" fill="#cfe0ff">z z</text></svg>');

  let stageEl = null, catEl = null, view = null;
  function card() { return document.getElementById("map")?.closest(".card"); }
  function stage() {                                       // inside the floor card only: never over the clock, the board or the join code
    if (!stageEl && card()) { card().classList.add("eggcard"); stageEl = make("eggstage"); card().append(stageEl); }
    return stageEl;
  }
  function add(node, ms) { const s = stage(); if (!s) return null; s.append(node); setTimeout(() => node.remove(), ms); return node; }
  function travel(text, ms, keyframes, start) {
    if (calm()) return;
    const e = add(make("egg", text), ms + 100);
    if (!e) return;
    Object.assign(e.style, start);
    e.animate(keyframes(stage().clientWidth, stage().clientHeight), { duration: ms, easing: "ease-in-out", fill: "both" });
  }

  // ---------------- sounds: short synthesized notes through arena.js, so its mute button mutes them too
  const sound = {
    meow: () => { tone(620, .18, "triangle", .12, 0, 880); tone(880, .3, "triangle", .1, .17, 520); },
    purr: () => { for (let i = 0; i < 8; i++) tone(62, .07, "sawtooth", .08, i * .09); },
    knock: () => { for (const at of [0, .32, .64]) tone(130, .12, "triangle", .22, at, 70); },
    creak: () => tone(90, 1.3, "sawtooth", .05, 0, 230),
    hum: () => tone(55, 1.2, "sine", .14, 0, 48),
    hoot: () => { tone(340, .28, "sine", .12); tone(300, .5, "sine", .12, .38); },
    chime: () => [784, 988, 1175].forEach((f, i) => tone(f, .35, "sine", .1, i * .12)),
    pop: () => tone(240, .2, "triangle", .12, 0, 900),
  };

  // ---------------- special names get a small trait
  function trait(name) {
    const n = String(name).toLowerCase();
    if (n.includes("404")) return "glitch";
    if (n.includes("kinneret")) return "waves";
    if (n.includes("claude")) return "glow";
    if (n === "cat" || n.includes("meow")) return "whiskers";
    return null;
  }
  function decorate(v) {
    const seenScores = new Set();
    for (const r of v.score || []) if (Number.isInteger(r.score) && r.score > 10 && String(r.score) === [...String(r.score)].reverse().join("")) seenScores.add(r.agent);
    for (const row of document.querySelectorAll("#lb [data-name], #chips [data-name]")) {
      const t = trait(row.dataset.name), who = row.querySelector(".avatar, .who-c");
      if (!who) continue;
      if (t) who.classList.add(`egg-${t}`);
      who.classList.toggle("egg-mirror", seenScores.has(row.dataset.name));      // a score that reads the same both ways
    }
  }

  // ---------------- the library cat: wanders the hall, sleeps in an empty room, hides in a blackout
  let catPlace = "hall", catNext = 0, runUntil = 0, purrs = 0;
  function cat() {
    const now = Date.now(), v = view || {};
    if (v.event?.id === "blackout") return { at: null };
    if (now < runUntil) return { at: "hall", run: true };
    const busy = new Set((v.bookings || []).filter(b => v.date && b.start.startsWith(v.date)).map(b => b.room));
    const free = (v.rooms || []).map(r => r.id).filter(id => !busy.has(id) && id !== v.event?.effects?.closed_room);
    if (now > catNext || (catPlace !== "hall" && !free.includes(catPlace))) {
      catNext = now + 22000;
      catPlace = catPlace === "hall" && free.length && v.phase !== "meeting" ? free[Math.floor(Math.random() * free.length)] : "hall";
    }
    return { at: catPlace };
  }
  function flatCat() {                                     // the same cat on the flat map
    if (is3d() || !card()) { catEl?.remove(); catEl = null; return; }
    if (!catEl) {
      catEl = document.createElement("img"); catEl.className = "eggcat"; catEl.alt = "";
      catEl.onclick = e => { e.stopPropagation(); catClick(); };
      card().classList.add("eggcard"); card().append(catEl);
    }
    const c = cat();
    catEl.hidden = !c.at;
    if (!c.at) return;
    const base = card().getBoundingClientRect();
    const target = c.at === "hall" ? document.getElementById("hall") : document.querySelector(`#map [data-room="${CSS.escape(c.at)}"]`);
    if (!target) { catEl.hidden = true; return; }
    const b = target.getBoundingClientRect(), k = c.at === "hall" ? (calm() ? .1 : .5 + .45 * Math.sin(Date.now() / (c.run ? 900 : 9000))) : 1;
    catEl.classList.toggle("run", Boolean(c.run));
    const src = catSvg(c.at === "hall");
    if (catEl.getAttribute("src") !== src) catEl.src = src;
    catEl.style.left = `${b.left - base.left + k * Math.max(0, b.width - catEl.offsetWidth - 8)}px`;
    catEl.style.top = `${b.bottom - base.top - catEl.offsetHeight - 2}px`;
  }
  function meow() { runUntil = Date.now() + 7000; sound.meow(); flatCat(); }
  function catClick() { if (++purrs % 3 === 0) { meow(); hearts(); } else { sound.purr(); travel("💤", 1800, (w, h) => [{ opacity: 0 }, { opacity: 1, transform: "translateY(-40px)" }, { opacity: 0, transform: "translateY(-80px)" }], { left: "50%", top: "70%" }); } }
  function hearts() {
    for (let i = 0; i < 5; i++) travel("🧡", 2400, (w, h) => [{ opacity: 0, transform: "none" }, { opacity: 1, offset: .3 }, { opacity: 0, transform: `translateY(${-h * .5}px)` }], { left: `${22 + i * 13}%`, top: "75%" });
  }

  // ---------------- the roof sign (or the title), five clicks: paper fireworks
  let roofN = 0, roofAt = 0;
  function roofClick() {
    const now = Date.now();
    roofN = now - roofAt < 2500 ? roofN + 1 : 1; roofAt = now; sound.pop();
    if (roofN < 5) return;
    roofN = 0; sound.chime();
    ["🎉", "✨", "📚", "⭐", "✨", "📖", "🎉"].forEach((c, i) => setTimeout(() => travel(c, 2200, () => [{ opacity: 0, transform: "scale(.3)" }, { opacity: 1, transform: "scale(1.8)", offset: .35 }, { opacity: 0, transform: "scale(2.4) translateY(20px)" }], { left: `${8 + i * 13}%`, top: `${6 + (i % 3) * 12}%` }), i * 260));
  }
  // ---------------- the moon or the owl: a shooting star
  function skyClick() {
    if (view && late()) sound.hoot(); else sound.chime();
    travel("🌠", 1900, w => [{ opacity: 0, transform: "none" }, { opacity: 1, offset: .25 }, { opacity: 0, transform: `translate(${w * .6}px, 140px)` }], { left: "12%", top: "4%" });
  }
  // ---------------- late at night by the real clock: an owl comes out
  function late() { const h = new Date().getHours(); return h >= 21 || h < 5; }
  let owlEl = null;
  function flatOwl() {
    const want = late() && !is3d() && stage();
    if (want && !owlEl) { owlEl = make("egg", "🦉"); owlEl.style.right = ".3rem"; owlEl.style.top = "0"; owlEl.style.pointerEvents = "auto"; owlEl.onclick = e => { e.stopPropagation(); skyClick(); }; stage().append(owlEl); }
    if (!want && owlEl) { owlEl.remove(); owlEl = null; }
  }

  // ---------------- a long quiet moment: paper tumbleweed; two leaders with exactly the same score: twins
  let lastN = null, quietSince = Date.now(), twinsKey = "";
  function quiet(v) {
    const n = (v.events || []).at(-1)?.n ?? -1, live = v.phase === "bids" || v.phase === "trading";
    if (n !== lastN || !live) { lastN = n; quietSince = Date.now(); return; }
    if (Date.now() - quietSince < 40000) return;
    quietSince = Date.now();
    travel("📄", 7000, w => [{ transform: "translateX(0) rotate(0)" }, { transform: `translateX(${w * .5}px) rotate(540deg) translateY(-20px)` }, { transform: `translateX(${w + 80}px) rotate(1080deg)` }], { left: "-3rem", bottom: "1rem" });
    travel("🤫", 4000, () => [{ opacity: 0 }, { opacity: 1, offset: .3 }, { opacity: 1, offset: .7 }, { opacity: 0 }], { right: "1rem", bottom: "1rem" });
  }
  function twins(v) {
    const [a, b] = v.score || [];
    if (!a || !b || v.phase === "lobby" || a.score <= 0 || a.score !== b.score) return;
    const key = `${a.agent}|${b.agent}|${a.score}`;
    if (key === twinsKey) return;
    twinsKey = key; sound.chime();
    travel("👯", 3500, () => [{ opacity: 0, transform: "scale(.4)" }, { opacity: 1, transform: "scale(1.8)", offset: .3 }, { opacity: 1, transform: "scale(1.8)", offset: .7 }, { opacity: 0 }], { left: "46%", top: "3%" });
  }

  // ---------------- keyboard: an old game code, and two words
  const CODE = "ArrowUp ArrowUp ArrowDown ArrowDown ArrowLeft ArrowRight ArrowLeft ArrowRight b a";
  let keys = [], word = "";
  function planes() {
    sound.chime();
    for (let i = 0; i < 9; i++) travel("✈️", 3600 + i * 180, (w, h) => [{ transform: "translate(0,0) rotate(45deg)" }, { transform: `translate(${w * .5}px, ${(i % 3 - 1) * 60}px) rotate(35deg)` }, { transform: `translate(${w + 120}px, ${(i % 2 ? -1 : 1) * 40}px) rotate(50deg)` }], { left: `-${3 + i * 2}rem`, top: `${8 + i * 9}%` });
  }
  addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    keys = [...keys, e.key.length === 1 ? e.key.toLowerCase() : e.key].slice(-10);
    if (keys.join(" ") === CODE) { keys = []; planes(); }
    if (e.key.length !== 1) return;
    word = (word + e.key.toLowerCase()).slice(-6);
    if (word.endsWith("meow")) { word = ""; meow(); }
    if (word.endsWith("coffee")) { word = ""; sound.pop(); for (let i = 0; i < 7; i++) travel("☕", 2800, (w, h) => [{ opacity: 0, transform: "translateY(30px)" }, { opacity: 1, offset: .3 }, { opacity: 0, transform: `translateY(${-h * .35}px)` }], { left: `${6 + i * 14}%`, bottom: "1rem" }); }
  });
  document.querySelector(".brand")?.addEventListener("click", roofClick);

  // ---------------- cues from the arena: short and quiet, with no words
  function cue(kind) {
    if (kind === "knock") sound.knock();
    if (kind === "basement") sound.creak();
    if (kind === "flicker") sound.hum();
    if (kind === "cat") meow();
    if (is3d()) return;                                     // the 3D building draws its own
    if (kind === "knock") add(make("eggknock", "✊"), 1700);
    if (kind === "basement") add(make("egghatch"), 6100);
    if (kind === "flicker" && !calm()) add(make("eggdim"), 2700);
  }

  // ---------------- for the curious who open the developer tools
  console.log("%c🐈 Psst. You opened the hood of the library.", "font: 700 15px 'Segoe UI'; color: #ffc94a; background: #020a26; padding: 6px 10px; border-radius: 6px;");
  console.log("%c /\\_/\\\n( o.o )   The cat answers to library.meow()\n > ^ <    It only likes attention: it gives no points.", "color: #22d3f7; font-family: Consolas, monospace;");
  window.library = { meow: () => { meow(); return "mrrp 🐈"; } };

  return {
    trait, cat, late, roofClick, catClick, skyClick, cue,
    update(v) { view = v; decorate(v); flatCat(); flatOwl(); quiet(v); twins(v); },
  };
})();
