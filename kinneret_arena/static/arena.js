"use strict";
// Shared by the projector (/) and the player screen (/me): the characters (drawn from a name, no images) and the sounds (synthesized, no files).
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
function hue(name) { let h = 7; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function color(name, house) { return house ? "hsl(225 20% 66%)" : `hsl(${hue(name)} 85% 66%)`; }

// ---------------- characters: one per name, drawn from the name, no images.
// Little creatures in exam week. Flat shapes only (no gradients, clips or ids), so any number of copies can share a page.
function bits(name) { let h = 2166136261; for (const c of name) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; } return h; }
const PUBLIC_HOUSE = ["naive", "greedy", "injector"];                  // the house bots every student knows about
const isSecretHouse = (name, house) => Boolean(house) && !PUBLIC_HOUSE.includes(name);

const toon = (() => {
  const INK = "#0b1030", WHITE = "#fff", GOLD = "#ffc94a", CYAN = "#22d3f7", CREAM = "#fdf0d5", CORAL = "#ff6f86", NAVY = "#25346e", RIM = "#a6f4ff";
  const MOODS = ["neutral", "happy", "worried", "caught", "thinking", "sleepy", "celebrating"];
  const ALIAS = { dizzy: "caught", won: "happy", winner: "celebrating", party: "celebrating", idle: "sleepy" };
  const moodOf = m => MOODS.includes(ALIAS[m] || m) ? ALIAS[m] || m : "neutral";
  // a seeded generator, so that each part is picked independently of the others
  const seeded = seed => () => { seed = (seed + 0x6D2B79F5) >>> 0; let t = seed; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return (t ^ (t >>> 14)) >>> 0; };

  const path = (d, fill, extra) => `<path d="${d}" fill="${fill}"${extra || ""}/>`;
  const line = (d, stroke, w, extra) => `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"${extra || ""}/>`;
  const dot = (x, y, r, fill, extra) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}"${extra || ""}/>`;
  const oval = (x, y, rx, ry, fill, extra) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}"${extra || ""}/>`;
  const box = (x, y, w, h, r, fill, extra) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}"${extra || ""}/>`;
  const edge = (c, w) => ` stroke="${c || INK}" stroke-width="${w || 2.5}" stroke-linejoin="round"`;
  const at = (x, y, inner, more) => `<g transform="translate(${x} ${y})${more || ""}">${inner}</g>`;
  const star = (x, y, r, fill, cls) => path(`M${x} ${y - r}Q${x} ${y} ${x + r} ${y}Q${x} ${y} ${x} ${y + r}Q${x} ${y} ${x - r} ${y}Q${x} ${y} ${x} ${y - r}Z`, fill, cls ? ` class="${cls}"` : "");

  // ---- silhouettes. d starts at the top centre and runs clockwise (the rim light relies on it).
  // t: top of the head, f: eye line, w: half width at the eyes, a: half width at the arms
  const SHAPES = [
    { n: "round", g: [31, 45], t: 32, f: 60, w: 31, a: 31, d: "M50 32C69 32 82 47 82 66S70 98 50 98 18 85 18 66 31 32 50 32Z" },
    { n: "bean", g: [36, 34], t: 23, f: 52, w: 23, a: 24, d: "M50 23C65 23 73 35 73 50V75C73 90 65 98 50 98S27 90 27 75V50C27 35 35 23 50 23Z" },
    { n: "block", g: [27, 48], t: 37, f: 61, w: 33, a: 33, d: "M50 37C76 37 84 43 84 62V77C84 94 76 97 50 97S16 94 16 77V62C16 43 24 37 50 37Z" },
    { n: "drop", g: [35, 51], t: 20, f: 62, w: 28, a: 31, d: "M50 20C55 34 81 48 81 69S68 98 50 98 19 88 19 69 45 34 50 20Z" },
    { n: "bear", g: [31, 43], t: 31, f: 60, w: 31, a: 31, d: "M50 31C70 31 81 44 81 65S72 98 50 98 19 86 19 65 30 31 50 31Z", ears: "r" },
    { n: "cat", g: [31, 47], t: 34, f: 62, w: 32, a: 31, d: "M50 34C72 34 83 49 83 68S70 97 50 97 17 87 17 68 28 34 50 34Z", ears: "p" },
    { n: "bunny", g: [33, 49], t: 39, f: 64, w: 29, a: 29, d: "M50 39C69 39 79 52 79 70S68 98 50 98 21 88 21 70 31 39 50 39Z", ears: "l" },
    { n: "sprout", g: [33, 46], t: 34, f: 62, w: 29, a: 29, d: "M50 34C68 34 79 48 79 66S68 98 50 98 21 84 21 66 32 34 50 34Z", ears: "s" },
    { n: "pear", g: [40, 36], t: 26, f: 53, w: 22, a: 31, d: "M50 26C64 26 70 37 70 50C70 61 83 66 83 80C83 93 70 98 50 98S17 93 17 80C17 66 30 61 30 50C30 37 36 26 50 26Z" },
    { n: "cloud", g: [31, 45], t: 30, f: 61, w: 31, a: 32, d: "M50 30C57 26 67 29 69 37C79 38 85 47 80 55C87 62 86 74 79 78C83 90 72 100 62 95C57 100 43 100 38 95C28 100 17 90 21 78C14 74 13 62 20 55C15 47 21 38 31 37C33 29 43 26 50 30Z" },
    { n: "dome", g: [28, 44], t: 28, f: 60, w: 30, a: 27, d: "M50 28C72 28 87 45 87 62C87 70 80 72 74 72C77 90 68 98 50 98S23 90 26 72C20 72 13 70 13 62C13 45 28 28 50 28Z" },
    { n: "wisp", g: [32, 40], t: 27, f: 56, w: 28, a: 29, d: "M50 27C68 27 78 41 78 60V98L69 91 59 98 50 91 41 98 31 91 22 98V60C22 41 32 27 50 27Z", float: 1 },
  ];
  function ears(kind, fill, dark) {
    const e = edge(dark, 3);
    if (kind === "r") return dot(25, 36, 10, fill, e) + dot(75, 36, 10, fill, e) + dot(25, 36, 4.5, CORAL) + dot(75, 36, 4.5, CORAL);
    if (kind === "p") return path("M19 55L18 22 45 37ZM81 55L82 22 55 37Z", fill, e) + path("M24 38L23 29 34 36ZM76 38L77 29 66 36Z", CORAL);
    if (kind === "l") return oval(36, 26, 8, 21, fill, e + ' transform="rotate(-10 36 26)"') + oval(64, 26, 8, 21, fill, e + ' transform="rotate(10 64 26)"') + oval(36, 26, 3.2, 14, CORAL, ' transform="rotate(-10 36 26)"') + oval(64, 26, 3.2, 14, CORAL, ' transform="rotate(10 64 26)"');
    if (kind === "s") return line("M50 36Q49 26 52 19", "#1f7a4d", 3.5) + path("M52 20Q58 8 70 12Q66 24 52 20ZM51 24Q42 14 31 19Q37 29 51 24Z", "#4be08f", edge("#1f7a4d", 2));
    return "";
  }

  // ---- faces
  function eyes(style, f, mood) {
    const L = 39, R = 61;
    const arc = (up) => line(`M${L - 7} ${f + (up ? 3 : -1)}q7 ${up ? -9 : 7} 14 0M${R - 7} ${f + (up ? 3 : -1)}q7 ${up ? -9 : 7} 14 0`, INK, 4);
    if (mood === "happy" || mood === "celebrating") return arc(true);
    if (mood === "sleepy") return arc(false);
    if (mood === "caught") return line(`M${L - 5} ${f - 5}l10 10m0-10l-10 10M${R - 5} ${f - 5}l10 10m0-10l-10 10`, INK, 3.8);
    const dx = mood === "thinking" ? 2.6 : 0, dy = mood === "thinking" ? -3 : 0;
    return [L, R].map(x => {
      if (style === 1 && mood !== "worried") return oval(x + dx, f + dy, 5.4, 6.8, INK) + dot(x + dx + 1.8, f + dy - 2.6, 2.2, WHITE) + dot(x + dx - 1.6, f + dy + 2.6, 1, WHITE);
      const [rx, ry, p] = mood === "worried" ? [8, 9, 3.2] : style === 2 ? [7, 9.5, 4.6] : style === 3 ? [9, 9, 6] : [8.5, 8.5, 4.8];
      const px = x + dx + (x < 50 ? 1 : -1), py = f + dy + (style === 2 ? 1.5 : .8);
      return oval(x, f, rx, ry, WHITE, edge(INK, 1.8)) + dot(px, py, p, INK) + dot(px + p * .38, py - p * .4, p * .36, WHITE);
    }).join("");
  }
  function mouth(style, f, mood) {
    const y = f + 13;
    if (mood === "happy") return path(`M40 ${y}Q50 ${y + 17} 60 ${y}Z`, INK, edge(INK, 2)) + path(`M45 ${y + 6}q5 -4 10 0q-5 5 -10 0Z`, CORAL);
    if (mood === "celebrating") return path(`M39 ${y - 1}Q50 ${y - 3} 61 ${y - 1}Q59 ${y + 13} 50 ${y + 13}T39 ${y - 1}Z`, INK, edge(INK, 2)) + oval(50, y + 8.5, 5.5, 3, CORAL);
    if (mood === "worried") return line(`M42 ${y + 4}q4 -5 8 0t8 0`, INK, 3);
    if (mood === "caught") return oval(50, y + 4, 4.5, 6, INK);
    if (mood === "thinking") return line(`M46 ${y + 3}q6 -1 11 -4`, INK, 3.2);
    if (mood === "sleepy") return oval(50, y + 3, 3, 3.6, INK) + dot(54.5, y + 5, 2.2, "#8fe6ff", ' opacity=".9"');
    if (style === 1) return line(`M42 ${y}q4 5 8 0q4 5 8 0`, INK, 2.8);
    if (style === 2) return path(`M41 ${y - 1}Q50 ${y + 12} 59 ${y - 1}Z`, INK, edge(INK, 2)) + box(46, y - .5, 8, 4, 1, WHITE);
    if (style === 3) return line(`M43 ${y + 2}q8 5 14 -3`, INK, 3.2);
    return line(`M43 ${y}q7 7 14 0`, INK, 3.2);
  }
  const brows = (f, mood) => mood === "worried" ? line(`M31 ${f - 10}l12 -5M69 ${f - 10}l-12 -5`, INK, 3)
    : mood === "thinking" ? line(`M32 ${f - 12}h12M56 ${f - 14}q6 -5 12 -2`, INK, 3) : "";
  const glasses = (f, style) => (style ? box(28, f - 9, 20, 18, 5, "#ffffff22", edge(INK, 2.8)) + box(52, f - 9, 20, 18, 5, "#ffffff22", edge(INK, 2.8))
    : dot(39, f, 10.5, "#ffffff22", edge(INK, 2.8)) + dot(61, f, 10.5, "#ffffff22", edge(INK, 2.8))) + line(`M48 ${f - 1}q2 -2 4 0`, INK, 2.6);

  // ---- arms: a thick rounded stroke with an outline; returns the drawing and where the hand is
  function arm(side, s, pose, main, dark) {
    const x = 50 + side * (s.a - 3), y = s.f + 17;
    const [cx, cy, hx, hy] = {
      down: [x + side * 8, y + 1, x + side * 7, y + 11], hold: [x + side * 9, y + 3, x + side * 5, y + 7],
      up: [x + side * 12, y - 2, x + side * 11, y - 13], high: [x + side * 17, y - 9, x + side * 8, y - 29],
      face: [x + side * 3, y + 5, 50 + side * 14, y - 1], chin: [x - side * 2, y + 12, 50 + side * 8, y + 5],
      out: [x + side * 9, y - 6, x + side * 14, y - 1],
    }[pose];
    const d = `M${x} ${y}Q${cx} ${cy} ${hx} ${hy}`;
    return { hx, hy, svg: line(d, dark, 11) + line(d, main, 6.5) };
  }

  // ---- kits: what the creature brought to exam week. back / wear / top / face / floor are layers; hand is carried
  const KITS = [
    { n: "headphones", top: (s, c) => { const k = (s.t - 6 - .25 * s.f) / .75, l = 50 - s.w, r = 50 + s.w; return line(`M${l} ${s.f}C${l} ${k} ${r} ${k} ${r} ${s.f}`, INK, 7) + line(`M${l} ${s.f}C${l} ${k} ${r} ${k} ${r} ${s.f}`, c, 3) + [l, r].map(x => box(x - 7, s.f - 9, 14, 21, 6.5, c, edge()) + box(x - 3, s.f - 4, 6, 11, 3, INK)).join(""); } },
    { n: "hoodie", back: (s, c) => oval(50, s.f + 1, s.w + 10, s.f - s.t + 8, c, edge()) + oval(50, s.f + 2, s.w + 4, s.f - s.t + 2, INK, ' opacity=".35"'),
      wear: (s, c) => { const y = s.f + 16, l = 50 - s.a - 1, r = 50 + s.a + 1, ink = c === NAVY ? CREAM : INK; return path(`M${l} ${y}Q50 ${y + 11} ${r} ${y}Q${r + 1} 99 50 99T${l} ${y}Z`, c, edge()) + line(`M${l + 4} ${y + 2}Q50 ${y + 17} ${r - 4} ${y + 2}`, ink, 2.4) + line(`M37 97l4 -10h18l4 10`, ink, 2) + line(`M45 ${y + 9}v7M55 ${y + 9}v7`, c === CREAM ? NAVY : CREAM, 2.4) + dot(45, y + 17, 2, GOLD) + dot(55, y + 17, 2, GOLD); } },
    { n: "books", glasses: 1, floor: (s, c) => { const x = Math.min(68, 50 + s.a - 13); return [[0, 92, c, 30], [3, 84, CREAM, 26], [-1, 76, CORAL, 28]].map(([o, y, col, w]) => box(x + o, y, w, 8.5, 2, col, edge(INK, 2)) + line(`M${x + o + 5} ${y + 4.2}h${w - 12}`, INK, 1.4)).join(""); } },
    { n: "coffee", hand: (c) => line("M-2 -14q-4 -4 0 -8M5 -14q4 -4 0 -8", "#e8fbff", 2, ' class="toon-fx toon-steam"') + line("M8 -6q9 1 0 9", CREAM, 3.5) + path("M-9 -10H9L7 9Q0 12 -7 9Z", CREAM, edge()) + box(-8, -3, 16, 7, 1, c) },
    { n: "backpack", back: (s, c) => box(50 - s.a - 7, s.f - 2, 2 * s.a + 14, 36, 13, c, edge()) + line(`M${50 - s.a - 3} ${s.f + 22}v7M${50 + s.a + 3} ${s.f + 22}v7`, INK, 3), wear: (s, c) => { const y = s.f + 9, o = s.a - 8; return [-1, 1].map(k => line(`M${50 + k * o} ${y}q${k * 4} 17 ${k * -1} 32`, INK, 8) + line(`M${50 + k * o} ${y}q${k * 4} 17 ${k * -1} 32`, c, 4.5) + box(50 + k * (o + 1.5) - 3.5, y + 14, 7, 5, 1.5, GOLD)).join(""); } },
    { n: "pencil", top: (s) => at(50 + s.w - 5, s.f - 17, path("M-4 -17H4V12L0 21-4 12Z", GOLD, edge(INK, 2)) + path("M-4 -22a4 4 0 0 1 8 0v5h-8Z", CORAL, edge(INK, 2)) + path("M-2.2 16L0 21 2.2 16Z", INK), " rotate(38)") + at(50 - s.w + 11, s.t + 9, box(-7, -7, 14, 14, 1.5, "#ffe36e", edge(INK, 1.6)) + line("M-3 -2h7M-3 2h5", INK, 1.4), " rotate(-12)") },
    { n: "nightcap", tired: 1, top: (s, c) => path(`M31 ${s.t + 10}Q34 ${s.t - 16} 62 ${s.t - 12}Q84 ${s.t - 8} 82 ${s.t + 16}Q72 ${s.t - 2} 70 ${s.t + 10}Z`, c, edge()) + line(`M31 ${s.t + 10}Q50 ${s.t + 4} 70 ${s.t + 10}`, INK, 9) + line(`M31 ${s.t + 10}Q50 ${s.t + 4} 70 ${s.t + 10}`, CREAM, 5) + dot(82, s.t + 18, 6, CREAM, edge()), floor: (s) => at(Math.max(12, 50 - s.a - 4), 92, line("M-7 8l-3 4M7 8l3 4", INK, 3) + dot(-7, -9, 4.5, GOLD, edge(INK, 1.6)) + dot(7, -9, 4.5, GOLD, edge(INK, 1.6)) + dot(0, 0, 10, CORAL, edge()) + dot(0, 0, 6.5, CREAM) + line("M0 -4V0l4 2", INK, 1.8)) },
    { n: "graduate", top: (s, c) => path(`M33 ${s.t + 1}Q50 ${s.t - 7} 67 ${s.t + 1}V${s.t + 10}Q50 ${s.t + 3} 33 ${s.t + 10}Z`, NAVY, edge()) + path(`M50 ${s.t - 15}L82 ${s.t - 4} 50 ${s.t + 6} 18 ${s.t - 4}Z`, NAVY, edge()) + line(`M50 ${s.t - 4}Q70 ${s.t - 5} 73 ${s.t + 14}`, c, 2.6) + dot(50, s.t - 4, 2.6, c) + box(70, s.t + 12, 6, 9, 2, c, edge(INK, 1.4)) },
    { n: "beanie", top: (s, c) => { const y = s.t + 12, l = 50 - s.w + 4, r = 50 + s.w - 4; return path(`M${l} ${y}C${l} ${s.t - 16} ${r} ${s.t - 16} ${r} ${y}Z`, c, edge()) + box(l - 3, y - 6, r - l + 6, 10, 5, c, edge()) + line(`M${l + 4} ${y - 3}v4M${(l + 50) / 2} ${y - 3}v4M50 ${y - 3}v4M${(r + 50) / 2} ${y - 3}v4M${r - 4} ${y - 3}v4`, INK, 1.5) + dot(50, s.t - 9, 6.5, CREAM, edge()); }, wear: (s, c) => { const y = s.f + 20, l = 50 - s.a + 1, r = 50 + s.a - 1; return path(`M${l} ${y - 3}Q50 ${y + 7} ${r} ${y - 3}L${r - 1} ${y + 6}Q50 ${y + 16} ${l + 1} ${y + 6}Z`, c, edge()) + path(`M54 ${y + 7}L66 ${y + 6} 68 ${y + 17} 57 ${y + 18}Z`, c, edge()) + line(`M56 ${y + 13}l10 -1`, CREAM, 2.6) + line(`M59 ${y + 19}v2.5M63 ${y + 19}v2.5M67 ${y + 18}v2.5`, c, 2.4); } },
    { n: "highlighter", top: (s, c) => { const y = s.t + 10, l = 50 - s.w + 4, r = 50 + s.w - 4; return line(`M${l} ${y + 5}Q50 ${y - 8} ${r} ${y + 5}`, INK, 10) + line(`M${l} ${y + 5}Q50 ${y - 8} ${r} ${y + 5}`, c, 6) + star(50, y - 1.5, 4, WHITE); }, hand: () => at(0, 0, box(-5, -12, 10, 22, 3, "#c8ff4d", edge()) + box(-5, -18, 10, 7, 2, INK) + box(-5, -5, 10, 7, 0, CREAM), " rotate(14)") },
    { n: "reading", glasses: 1, wear: (s, c) => at(50, s.f + 30, path("M-22 -10Q-11 -15 0 -8Q11 -15 22 -10V9Q11 5 0 11Q-11 5 -22 9Z", c, edge()) + path("M-18 -8Q-9 -11 -1.5 -5V7Q-9 3 -18 6ZM18 -8Q9 -11 1.5 -5V7Q9 3 18 6Z", CREAM) + line("M-14 -4l8 1M-14 1l8 1M14 -4l-8 1M14 1l-8 1", NAVY, 1.4)) },
    { n: "laptop", wear: (s, c) => at(50, s.f + 31, box(-21, -13, 42, 24, 4, NAVY, edge()) + dot(0, -1, 4.5, c, ' class="toon-fx toon-glow"') + path("M-27 11H27L24 16H-24Z", "#c7d2f0", edge(INK, 2))) },
  ];
  const POSES = { neutral: ["down", "down"], happy: ["up", "up"], worried: ["face", "face"], caught: ["out", "out"], thinking: ["down", "chin"], sleepy: ["down", "down"], celebrating: ["high", "high"] };

  function extras(mood, s) {
    const y = s.t;
    if (mood === "worried") return path(`M${50 + s.w - 4} ${s.f - 20}q8 10 4 14t-8 0q-2 -4 4 -14Z`, "#8fe6ff", edge(INK, 1.8) + ' class="toon-fx toon-drip"');
    if (mood === "caught") return `<g class="toon-fx toon-orbit">${star(22, y - 2, 8, GOLD)}${star(52, y - 13, 6, CYAN)}${star(80, y, 7, GOLD)}</g>`;
    if (mood === "thinking") return `<g class="toon-fx toon-float">${dot(77, y + 10, 2.6, WHITE)}${dot(83, y + 1, 4, WHITE)}${oval(88, y - 11, 12, 10, WHITE, edge(INK, 2))}${line(`M84 ${y - 14}q1 -4 5 -3t2 5q-3 2 -3 4`, INK, 2.4)}${dot(88, y - 5, 1.5, INK)}</g>`;
    if (mood === "sleepy") return `<g class="toon-fx toon-float">${line(`M72 ${y + 6}h9l-9 9h9M85 ${y - 9}h12l-12 12h12`, INK, 5.5)}${line(`M72 ${y + 6}h9l-9 9h9M85 ${y - 9}h12l-12 12h12`, "#bfeeff", 2.6)}</g>`;
    if (mood === "happy") return star(13, y + 8, 6, GOLD, "toon-fx toon-twinkle") + star(88, y + 4, 5, GOLD, "toon-fx toon-twinkle toon-b");
    if (mood === "celebrating") return star(12, y - 2, 8, GOLD, "toon-fx toon-twinkle") + star(89, y + 6, 7, CYAN, "toon-fx toon-twinkle toon-b") + star(50, -3, 7, GOLD, "toon-fx toon-twinkle toon-b")
      + [[24, 4, CORAL, 30], [75, -1, CYAN, -25], [5, 40, GOLD, 60], [95, 38, CORAL, -50], [68, 14, GOLD, 15], [32, 18, CYAN, -40]].map(([x, cy, c, r]) => `<g class="toon-fx toon-twinkle">${box(x, cy, 7, 3.5, 1, c, ` transform="rotate(${r} ${x} ${cy})"`)}</g>`).join("");
    return "";
  }

  function identity(name) {
    const next = seeded(bits(name)), pick = n => next() % n;
    return { shape: SHAPES[pick(SHAPES.length)], kit: KITS[pick(KITS.length)], eye: pick(4), mouth: pick(4), c: [GOLD, CYAN, CORAL, CREAM, NAVY, "#7c5cff", "#3ee59b"][pick(7)], cheeks: pick(3) > 0, specs: pick(5) === 0, frame: pick(2), belly: pick(2) };
  }
  function student(name, mood) {
    const id = identity(name), s = id.shape, kit = id.kit, h = hue(name);
    const main = color(name), shade = `hsl(${h} 66% 51%)`, dark = `hsl(${h} 55% 21%)`;
    const poses = [...POSES[mood]];
    if (kit.hand && (mood === "neutral" || mood === "sleepy")) poses[1] = "hold";
    const arms = [arm(-1, s, poses[0], shade, dark), arm(1, s, poses[1], shade, dark)];
    const inset = `translate(${50 - 3.5} 62) scale(.88) translate(-50 -64)`;
    const layer = k => kit[k] ? kit[k](s, id.c) : "";
    const feet = s.float ? "" : oval(37, 100, 10, 5.5, shade, edge(dark, 3)) + oval(63, 100, 10, 5.5, shade, edge(dark, 3));
    let out = layer("back") + feet + ears(s.ears, main, dark)
      + path(s.d, shade) + path(s.d, main, ` transform="${inset}"`)
      + path(s.d, "none", edge(dark, 3))
      + path(s.d, "none", ` stroke="${RIM}" stroke-width="2.6" stroke-linecap="round" pathLength="100" stroke-dasharray="19 81" stroke-dashoffset="-9" transform="translate(50 65) scale(.91) translate(-50 -65)"`)
      + oval(s.g[0], s.g[1], 6, 3.2, WHITE, ` opacity=".55" transform="rotate(-45 ${s.g[0]} ${s.g[1]})"`);
    if (id.belly && !kit.wear) out += oval(50, 88, s.a * .5, 8.5, WHITE, ' opacity=".3"');
    out += layer("wear");
    if (id.cheeks || mood === "happy" || mood === "celebrating") out += oval(29, s.f + 11, 5.5, 3.6, "#ff4f7d", ' opacity=".5"') + oval(71, s.f + 11, 5.5, 3.6, "#ff4f7d", ' opacity=".5"');
    out += `<g class="eyes" style="animation-delay:DELAY2">${eyes(id.eye, s.f, mood)}</g>`;
    if (kit.tired && (mood === "neutral" || mood === "thinking")) out += path(`M29 ${s.f - 1}a10 10 0 0 1 20 0ZM51 ${s.f - 1}a10 10 0 0 1 20 0Z`, shade, edge(dark, 2)) + line(`M32 ${s.f + 11}q7 4 14 0M54 ${s.f + 11}q7 4 14 0`, dark, 1.8);
    out += brows(s.f, mood) + mouth(id.mouth, s.f, mood);
    if (kit.glasses || id.specs) out += glasses(s.f, id.frame);
    out += layer("top") + layer("floor") + arms[0].svg + arms[1].svg;
    if (kit.hand) out += at(Math.min(arms[1].hx, 88), arms[1].hy, kit.hand(id.c));
    return out + extras(mood, s);
  }

  // ---- the house robots: a screen for a head, claws and a wheeled base. Clearly not students.
  function robot(name, mood) {
    const secret = !PUBLIC_HOUSE.includes(name), villain = name === "injector";
    const [main, shade, dark] = villain ? ["#a78bfa", "#6d45c9", "#2a1065"] : secret ? ["#8d93b8", "#585d86", "#1d2040"] : ["#aab7d8", "#6e7ba4", "#222c52"];
    const led = secret ? "#ff2b55" : villain ? "#ff7ad1" : name === "greedy" ? "#3ee59b" : CYAN;
    const s = { t: 26, f: 49, w: 33, a: 24 };
    const claw = side => { const [hx, hy] = mood === "celebrating" || mood === "happy" ? [50 + side * 41, 52] : mood === "thinking" && side > 0 ? [64, 72] : [50 + side * 36, 90];
      const d = `M${50 + side * 22} 78Q${50 + side * 38} 76 ${hx} ${hy}`; return line(d, dark, 8) + line(d, shade, 4) + dot(hx, hy, 6, main, edge(dark)) + dot(hx, hy, 2, dark); };
    const lamp = secret ? "#ff2b55" : villain ? "#ff5c7a" : GOLD;
    let out = villain ? path("M28 70L12 104Q30 96 50 103Q70 96 88 104L72 70Z", "#4c1d95", edge(dark)) : "";
    out += box(27, 95, 46, 11, 5.5, dark) + dot(36, 100.5, 3, shade) + dot(50, 100.5, 3, shade) + dot(64, 100.5, 3, shade)
      + box(29, 71, 42, 27, 9, shade, edge(dark, 3)) + box(31, 73, 34, 20, 7, main) + dot(50, 83, 5.5, dark) + dot(50, 83, 3, lamp, ' class="toon-fx toon-glow"')
      + box(10, 40, 10, 20, 4, shade, edge(dark)) + box(80, 40, 10, 20, 4, shade, edge(dark))
      + line("M50 27V13", dark, 3.5) + dot(50, 11, 6, lamp, edge(dark) + ' class="toon-fx toon-glow"')
      + box(17, 25, 66, 49, 14, shade, edge(dark, 3)) + box(19, 27, 57, 42, 12, main) + line("M66 29q11 2 12 16", RIM, 2.6)
      + box(24, 34, 52, 32, 10, "#0b1030");
    const glow = (d, w) => line(d, led, w || 4);
    let e;
    if (mood === "happy" || mood === "celebrating") e = glow("M32 49q7 -9 14 0M54 49q7 -9 14 0");
    else if (mood === "sleepy") e = glow("M32 47h14M54 47h14");
    else if (mood === "caught") e = glow("M34 42l10 10m0-10l-10 10M56 42l10 10m0-10l-10 10", 3.5);
    else if (name === "greedy") e = [39, 61].map(x => `<text x="${x}" y="53" font-size="18" font-weight="900" font-family="monospace" text-anchor="middle" fill="${led}">$</text>`).join("");
    else { const d = mood === "thinking" ? 3 : 0; e = [39, 61].map(x => secret || villain ? dot(x + d, 47 - d, 5.5, led) + dot(x + d, 47 - d, 2, "#ffe0e8") : box(x + d - 5, 40 - d, 10, 13, 5, led) + dot(x + d + 1.5, 43 - d, 1.8, WHITE)).join(""); }
    out += `<g class="eyes" style="animation-delay:DELAY2">${e}</g>`;
    out += mood === "worried" ? glow("M39 60l5 -3 6 3 6 -3 5 3", 2.6) : mood === "caught" ? dot(50, 60, 3.5, led) : mood === "happy" || mood === "celebrating" ? path("M40 56Q50 70 60 56Z", led) : glow(secret ? "M41 61h18" : villain ? "M40 57q10 8 20 0" : "M42 58q8 6 16 0", 2.6);
    if (secret) out += line("M27 36l20 7M73 36l-20 7", shade, 5);
    if (villain) out += path("M33 4H67V24H33Z", INK, edge("#c4b5fd", 2)) + box(23, 22, 54, 7, 3.5, INK, edge("#c4b5fd", 1.6)) + box(33, 16, 34, 5, 0, "#ff5c7a")
      + path("M33 70q9 -8 17 0q8 -8 17 0q-8 8 -17 2q-9 6 -17 -2Z", INK, edge("#e9ddff", 1.4));
    if (name === "greedy") out += dot(72, 90, 9, GOLD, edge(dark)) + line("M72 85v10M75 87q-6 -2 -5 2t4 2q3 4 -4 3", dark, 1.6);
    if (name === "naive") out += at(50, 73, path("M0 0L-11 -6V6ZM0 0L11 -6V6Z", CORAL, edge(dark, 1.8)) + dot(0, 0, 3, CORAL, edge(dark, 1.8)));
    out += claw(-1) + claw(1);
    return out + extras(mood, s);
  }

  function svg(name, house, mood) {
    const delay = (bits(name) % 2600) / 1000;
    const draw = (house || name === "injector" ? robot : student)(name, moodOf(mood)).replace("DELAY2", `${-(delay * 1.7).toFixed(2)}s`);
    return `<svg class="char" viewBox="0 0 100 110" aria-hidden="true"><g class="bodyg" style="animation-delay:${-delay}s">${draw}</g></svg>`;
  }

  // ---- council advisers: the same family as busts in a round frame
  const personaHue = name => (bits(name) >>> 9) % 360;                    // the same colour the council rows on /me use
  const HEADS = [
    "M50 22C68 22 76 35 76 50S66 74 50 74 24 65 24 50 32 22 50 22Z",
    "M50 25C73 25 79 32 79 49S71 73 50 73 21 66 21 49 27 25 50 25Z",
    "M50 17C65 17 72 31 72 47S65 75 50 75 28 63 28 47 35 17 50 17Z",
    "M50 18C55 29 77 39 77 54S65 74 50 74 23 69 23 54 45 29 50 18Z",
  ];
  const LOOKS = { skeptic: { head: 2, look: 1 } };
  function persona(name, mood) {
    const next = seeded(bits(name)), pick = n => next() % n;
    const key = String(name).toLowerCase(), id = Object.hasOwn(LOOKS, key) ? LOOKS[key] : { head: pick(4), look: [0, 2, 3, 4, 5, 6][pick(6)] }           // the example adviser keeps its look to itself;
    const m = moodOf(mood), h = personaHue(name), main = `hsl(${h} 85% 66%)`, shade = `hsl(${h} 62% 48%)`, dark = `hsl(${h} 55% 21%)`, f = 46;
    const k = id.look, head = HEADS[id.head];
    let out = dot(50, 50, 48, "#101a4a") + dot(50, 44, 33, main, ' opacity=".18"')
      + path("M18.8 85Q21 66 50 66T81.2 85A47 47 0 0 1 18.8 85Z", [NAVY, "#4a3b8f", "#1f6f78", "#8a4a5e", "#3a4a63", "#6b5320", "#2e3f8f"][k], edge(INK, 2))
      + path("M39 67L50 82 61 67 50 70Z", CREAM, edge(INK, 1.8))
      + path(head, shade) + path(head, main, ' transform="translate(46.5 46) scale(.88) translate(-50 -48)"') + path(head, "none", edge(dark, 3))
      + path(head, "none", ` stroke="${RIM}" stroke-width="2.4" stroke-linecap="round" pathLength="100" stroke-dasharray="19 81" stroke-dashoffset="-9" transform="translate(50 48) scale(.9) translate(-50 -48)"`);
    const eyeStyle = k === 2 && m === "neutral" ? "calm" : "";
    out += `<g class="eyes">${eyeStyle ? line(`M32 ${f + 2}q7 -8 14 0M54 ${f + 2}q7 -8 14 0`, INK, 3.6) : eyes(k === 1 || k === 4 ? 1 : 0, f, m)}</g>`;
    out += brows(f, m) + mouth(k === 1 ? 3 : k === 4 ? 1 : 0, f - 1, m);
    if (k === 0) out += glasses(f, 1) + path("M43 24q6 -12 19 -9q-4 3 -4 9Z", dark) + box(61, 74, 16, 14, 2, CREAM, edge(INK, 1.8)) + line("M65 84v-3M69 84v-7M73 84v-5", NAVY, 2.4);
    if (k === 1) out += (m === "neutral" ? line(`M32 ${f - 11}l13 2M55 ${f - 12}q7 -7 14 -2`, INK, 3.4) : "") + dot(61, f, 11, "#ffffff22", edge(GOLD, 3)) + line(`M71 ${f + 6}q7 12 0 26`, GOLD, 1.8);
    if (k === 2) out += path("M50 72L37 65V80ZM50 72L63 65V80Z", GOLD, edge(INK, 2)) + dot(50, 72, 4, GOLD, edge(INK, 2)) + line("M30 33Q36 22 49 22", "#1f7a4d", 2.6) + path("M34 28q-10 -2 -8 -11q9 2 8 11ZM40 23q-4 -10 6 -12q4 8 -6 12ZM40 25q9 1 10 9q-9 0 -10 -9Z", "#4be08f", edge("#1f7a4d", 1.2));
    if (k === 3) out += line("M23 46C21 10 79 10 77 46", INK, 6) + box(17, 40, 11, 18, 5, CYAN, edge()) + box(72, 40, 11, 18, 5, CYAN, edge()) + line("M76 56q-3 12 -17 10", INK, 2.6) + dot(58, 66, 3, INK);
    if (k === 4) out += path("M27 31C29 8 71 8 73 31Q50 22 27 31Z", CORAL, edge()) + dot(50, 13, 4.5, CREAM, edge(INK, 1.8)) + glasses(f, 0);
    if (k === 5) out += at(73, 29, path("M-4 -15H4V10L0 18-4 10Z", GOLD, edge(INK, 2)) + box(-4, -20, 8, 6, 2, CORAL, edge(INK, 2)), " rotate(36)") + line("M42 85h16", GOLD, 3);
    if (k === 6) out += path("M31 27Q50 10 69 27Q50 21 31 27Z", INK) + star(50, 20, 6, GOLD) + path("M42 78h16l-3 9H45Z", CORAL, edge(INK, 1.6));
    return `<svg class="char persona" viewBox="0 0 100 100" aria-hidden="true">${out}${dot(50, 50, 47.5, "none", edge(main, 4))}</svg>`;
  }

  if (typeof document !== "undefined") {                                  // the small effects of the moods; page animations stay in the pages
    const css = document.createElement("style");
    css.textContent = ".char .toon-fx{transform-box:fill-box;transform-origin:center}"
      + ".char .toon-twinkle{animation:toon-twinkle 1.3s ease-in-out infinite}.char .toon-twinkle.toon-b{animation-delay:-.65s}"
      + ".char .toon-float,.char .toon-steam{animation:toon-float 2.4s ease-in-out infinite}.char .toon-orbit{animation:toon-orbit 1.2s ease-in-out infinite}"
      + ".char .toon-drip{animation:toon-drip 1.6s ease-in infinite}.char .toon-glow{animation:toon-glow 2s ease-in-out infinite}"
      + "@keyframes toon-twinkle{50%{opacity:.35;transform:scale(.6)}}@keyframes toon-float{50%{transform:translateY(-3px);opacity:.75}}"
      + "@keyframes toon-orbit{50%{transform:translateX(5px) rotate(5deg)}}@keyframes toon-drip{80%{transform:translateY(6px);opacity:.2}}@keyframes toon-glow{50%{opacity:.55}}"
      + "@media (prefers-reduced-motion:reduce){.char,.char *{animation:none!important}}";
    document.head.append(css);
  }
  return { svg, persona, personaHue, moodOf, identity, made: new WeakMap() };
})();

// mood (optional): neutral, happy, worried, caught (or dizzy), thinking, sleepy, celebrating. The SVG holds no player text.
function characterSvg(name, house, mood) { return toon.svg(name, house, mood); }
function character(name, house, cls, mood) {
  const m = el("span", "mover " + (cls || ""));
  mood = mood || (/\bdizzy\b/.test(cls || "") ? "caught" : /\bparty\b/.test(cls || "") ? "celebrating" : "neutral");
  toon.made.set(m, [name, house]); m.innerHTML = toon.svg(name, house, mood); m.dataset.mood = toon.moodOf(mood); return m;
}
// change the mood of a character already on the page. node: the .mover or any element that holds one.
// name and house are needed only for a mover that character() did not make.
function setMood(node, mood, name, house) {
  const m = node && (node.matches(".mover") ? node : node.querySelector(".mover"));
  if (!m) return;
  const who = name !== undefined ? [name, house] : toon.made.get(m), want = toon.moodOf(mood);
  if (!who || (m.dataset.mood || "neutral") === want) return;
  toon.made.set(m, who); m.innerHTML = toon.svg(who[0], who[1], want); m.dataset.mood = want;
}
function personaColor(name) { return `hsl(${toon.personaHue(name)} 85% 66%)`; }
function personaAvatarSvg(name, mood) { return toon.persona(name, mood); }
function personaAvatar(name, cls, mood) { const m = el("span", "mover " + (cls || "")); m.innerHTML = toon.persona(name, mood); return m; }

// ---------------- sound: a browser plays sound only after a click on the page.
let audio = null;
function enableSound() {
  if (!audio) audio = new (window.AudioContext || window.webkitAudioContext)();
  audio.resume(); return audio;
}
function muteSound() { if (audio) audio.suspend(); }
function soundOn() { return Boolean(audio && audio.state === "running"); }
function tone(freq, dur, type, vol, at, slide) {
  if (!audio || audio.state !== "running") return;
  const t = audio.currentTime + (at || 0), o = audio.createOscillator(), g = audio.createGain();
  o.type = type || "sine"; o.frequency.setValueAtTime(freq, t);
  if (slide) o.frequency.exponentialRampToValueAtTime(slide, t + dur);
  g.gain.setValueAtTime(vol || .15, t); g.gain.exponentialRampToValueAtTime(.0001, t + dur);
  o.connect(g).connect(audio.destination); o.start(t); o.stop(t + dur + .02);
}
const SFX = {
  join: () => { tone(520, .12, "triangle", .18); tone(780, .16, "triangle", .18, .08); },
  phase: () => { tone(300, .5, "sawtooth", .07, 0, 900); tone(600, .25, "triangle", .12, .35); },
  tick: n => tone(n === 1 ? 1100 : 880, .09, "square", .08),
  win: () => tone(700, .1, "triangle", .1, 0, 1050),
  hat: () => { tone(900, .12, "sine", .12); tone(1200, .18, "sine", .1, .1); },
  siren: () => { for (let i = 0; i < 4; i++) { tone(620, .32, "sawtooth", .12, i * .6, 960); tone(960, .3, "sawtooth", .12, i * .6 + .3, 620); } },
  ping: () => { tone(440, .15, "square", .1); tone(330, .25, "square", .1, .15); },
  vote: () => tone(520, .08, "square", .08),
  drum: () => { for (let i = 0; i < 10; i++) tone(90 + i * 6, .08, "triangle", .2, i * .09); },
  caught: () => [392, 523, 659, 784].forEach((f, i) => tone(f, .25, "sawtooth", .12, 1 + i * .12)),
  innocent: () => [440, 392, 349, 294].forEach((f, i) => tone(f, .3, "triangle", .14, 1 + i * .18)),
  event: () => { tone(220, .5, "sawtooth", .08, 0, 440); [392, 523, 659].forEach((f, i) => tone(f, .22, "triangle", .13, .3 + i * .12)); },
  badge: () => { tone(880, .12, "sine", .14); [1047, 1319, 1568, 2093].forEach((f, i) => tone(f, .25, "triangle", .12, .15 + i * .09)); },
  alliance: () => [392, 494, 587, 784].forEach((f, i) => tone(f, .3, "triangle", .13, i * .13)),
  betrayal: () => { [330, 311, 262].forEach((f, i) => tone(f, .4, "sawtooth", .12, i * .3, f * .7)); tone(80, .9, "square", .12, .9, 40); },
  boom: () => { tone(110, .7, "sawtooth", .16, 0, 40); tone(70, .9, "square", .14, .1, 30); },
  powerup: () => { tone(500, .1, "square", .08); tone(750, .15, "square", .08, .09); },
  fanfare: () => [523, 659, 784, 1047, 784, 1047].forEach((f, i) => tone(f, i === 5 ? .7 : .18, "triangle", .16, i * .16)),
};

// ---------------- the badges (ids from the engine; the title and the hint are in each page's own language)
const BADGE_ICON = { first_win: "🔑", full_house: "🏠", trader: "🤝", market_mogul: "💰", bargain: "🏷️", ghost_thief: "👻", vigilant: "👁️", detective: "🔎", promise_keeper: "✅", clean_hands: "🧼", big_spender: "💸" };
const BADGE_IDS = Object.keys(BADGE_ICON);
