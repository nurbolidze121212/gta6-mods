// Процедурные "фото" в стиле Леониды: закат, неон, пальмы, океан, город.
// Если в img/mods/<id>.jpg лежит настоящий скриншот — он показывается вместо арта.

(function () {
  function rng(seed) {
    let h = 2166136261;
    for (const c of String(seed)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); }
    return function () {
      h += 0x6D2B79F5; let t = h;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const PALETTES = [
    { name: "sunset", sky: ["#2a0845", "#8e1f6b", "#ff4f7b", "#ffb347"], sun: ["#fff27a", "#ff6a3d"], sea: ["#5b1a5e", "#13072e"], city: "#1a0526", glow: "#ff3fa4" },
    { name: "dusk",   sky: ["#0b0533", "#3a0f6b", "#c2307f", "#ff8a5c"], sun: ["#ffd36e", "#ff3d7f"], sea: ["#2b0d4f", "#07021a"], city: "#0e0320", glow: "#ff2bd6" },
    { name: "miami",  sky: ["#042a4a", "#0a6a8a", "#27c5c5", "#ffd3a5"], sun: ["#fff6c4", "#ff9f68"], sea: ["#0b6e8a", "#04263c"], city: "#06243a", glow: "#3ff0ff" },
    { name: "night",  sky: ["#02010d", "#0d0b3a", "#2c1a6b", "#7a2a8f"], sun: ["#ffe1ff", "#c86bff"], sea: ["#120a3a", "#02010d"], city: "#05031a", glow: "#a259ff" },
    { name: "golden", sky: ["#3b0a2a", "#b1365b", "#ff7e5f", "#feb47b"], sun: ["#fff5b8", "#ff9248"], sea: ["#6b2343", "#1e0718"], city: "#2a0a1c", glow: "#ffb347" }
  ];

  function palm(x, y, s, color, r) {
    const lean = (r() - 0.5) * 40 * s;
    const top = { x: x + lean, y: y - 150 * s };
    let d = `M${x - 4 * s},${y} Q${x + lean * 0.3},${y - 80 * s} ${top.x - 3 * s},${top.y} L${top.x + 3 * s},${top.y} Q${x + lean * 0.35 + 6 * s},${y - 80 * s} ${x + 5 * s},${y} Z`;
    let leaves = "";
    const n = 7;
    for (let i = 0; i < n; i++) {
      const a = (-160 + (i * 150) / (n - 1)) * Math.PI / 180 + (r() - 0.5) * 0.2;
      const len = (55 + r() * 25) * s;
      const ex = top.x + Math.cos(a) * len, ey = top.y + Math.sin(a) * len * 0.6 + 25 * s;
      const cx = top.x + Math.cos(a) * len * 0.5, cy = top.y + Math.sin(a) * len * 0.5 - 18 * s;
      leaves += `<path d="M${top.x},${top.y} Q${cx},${cy} ${ex},${ey} Q${cx},${cy + 10 * s} ${top.x},${top.y + 4 * s}Z" fill="${color}"/>`;
    }
    return `<path d="${d}" fill="${color}"/>${leaves}`;
  }

  function skyline(w, base, color, r, glow) {
    let x = 0, out = "", lights = "";
    while (x < w) {
      const bw = 14 + r() * 34, bh = 30 + r() * 120 * (r() > 0.85 ? 1.8 : 1);
      out += `<rect x="${x.toFixed(1)}" y="${(base - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}"/>`;
      if (r() > 0.6) out += `<rect x="${(x + bw / 2 - 1).toFixed(1)}" y="${(base - bh - 14).toFixed(1)}" width="2" height="14"/>`;
      for (let i = 0; i < 4; i++) if (r() > 0.4)
        lights += `<rect x="${(x + 3 + r() * (bw - 6)).toFixed(1)}" y="${(base - bh + 6 + r() * (bh - 12)).toFixed(1)}" width="2" height="2"/>`;
      x += bw + r() * 3;
    }
    return `<g fill="${color}">${out}</g><g fill="${glow}" opacity=".7">${lights}</g>`;
  }

  // Мини-иконка категории поверх сцены
  const GLYPH = {
    loader: "M-14,-14h28v28h-28z M-6,-6h12v12h-12z",
    trainer: "M-16,-10h32v4h-32z M-16,-2h32v4h-32z M-16,6h32v4h-32z",
    vehicles: "M-20,4 L-14,-8 H12 L20,4 V10 H-20Z M-12,10a5,5 0 1,0 0.1,0 M12,10a5,5 0 1,0 0.1,0",
    characters: "M0,-16a8,8 0 1,0 0.1,0 M-14,16 Q-14,0 0,0 Q14,0 14,16Z",
    gameplay: "M-18,-6 H18 Q22,10 12,12 L6,6 H-6 L-12,12 Q-22,10 -18,-6Z",
    scripts: "M-8,-14 L-18,0 L-8,14 M8,-14 L18,0 L8,14",
    graphics: "M0,-18 L5,-5 L18,0 L5,5 L0,18 L-5,5 L-18,0 L-5,-5Z",
    tools: "M-16,12 L4,-8 a8,8 0 1,1 4,4 L-12,16Z",
    maps: "M-18,-12 L-6,-16 L6,-12 L18,-16 V12 L6,16 L-6,12 L-18,16Z"
  };

  window.makeArt = function (seed, opts) {
    opts = opts || {};
    const W = opts.w || 640, H = opts.h || 360;
    const r = rng(seed);
    const p = PALETTES[Math.floor(r() * PALETTES.length)];
    const id = "a" + Math.floor(r() * 1e9).toString(36);
    const horizon = H * (0.58 + r() * 0.08);
    const sunX = W * (0.25 + r() * 0.5), sunR = H * (0.16 + r() * 0.1);
    const sunY = horizon - sunR * (0.2 + r() * 0.6);

    let stripes = "";
    for (let i = 0; i < 6; i++) {
      const y = sunY + sunR * (0.1 + i * 0.16);
      stripes += `<rect x="${sunX - sunR}" y="${y}" width="${sunR * 2}" height="${2 + i * 1.6}" fill="${p.sky[2]}"/>`;
    }
    let stars = "";
    if (p.name === "night" || p.name === "dusk") for (let i = 0; i < 60; i++)
      stars += `<circle cx="${r() * W}" cy="${r() * horizon * 0.7}" r="${r() * 1.2 + 0.2}" fill="#fff" opacity="${0.3 + r() * 0.7}"/>`;

    let waves = "";
    for (let i = 0; i < 9; i++) {
      const y = horizon + 6 + i * i * 2.4;
      const ww = sunR * (0.6 + i * 0.25) * (0.6 + r() * 0.5);
      waves += `<rect x="${sunX - ww / 2}" y="${y}" width="${ww}" height="${1 + i * 0.4}" fill="${p.sun[0]}" opacity="${0.55 - i * 0.05}"/>`;
    }

    let palms = "";
    const nPalms = opts.palms != null ? opts.palms : 1 + Math.floor(r() * 3);
    for (let i = 0; i < nPalms; i++) {
      const left = r() > 0.5;
      const px = left ? r() * W * 0.22 : W - r() * W * 0.22;
      palms += palm(px, H + 10, (0.9 + r() * 0.8) * H / 360, "#0a0212", r);
    }

    const glyph = opts.category && GLYPH[opts.category]
      ? `<g transform="translate(${W - 34},34)" fill="none" stroke="#fff" stroke-width="2.5" stroke-linejoin="round" opacity=".85">
           <circle r="24" fill="rgba(0,0,0,.35)" stroke="${p.glow}"/><path d="${GLYPH[opts.category]}" transform="scale(.75)"/></g>` : "";

    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid slice">
<defs>
 <linearGradient id="${id}s" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="${p.sky[0]}"/><stop offset=".45" stop-color="${p.sky[1]}"/>
  <stop offset=".8" stop-color="${p.sky[2]}"/><stop offset="1" stop-color="${p.sky[3]}"/></linearGradient>
 <linearGradient id="${id}u" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${p.sun[0]}"/><stop offset="1" stop-color="${p.sun[1]}"/></linearGradient>
 <linearGradient id="${id}w" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${p.sea[0]}"/><stop offset="1" stop-color="${p.sea[1]}"/></linearGradient>
 <radialGradient id="${id}g"><stop offset="0" stop-color="${p.sun[1]}" stop-opacity=".6"/><stop offset="1" stop-color="${p.sun[1]}" stop-opacity="0"/></radialGradient>
 <clipPath id="${id}c"><circle cx="${sunX}" cy="${sunY}" r="${sunR}"/></clipPath>
</defs>
<rect width="${W}" height="${H}" fill="url(#${id}s)"/>${stars}
<circle cx="${sunX}" cy="${sunY}" r="${sunR * 2.4}" fill="url(#${id}g)"/>
<circle cx="${sunX}" cy="${sunY}" r="${sunR}" fill="url(#${id}u)"/>
<g clip-path="url(#${id}c)">${stripes}</g>
${skyline(W, horizon, p.city, r, p.glow)}
<rect y="${horizon}" width="${W}" height="${H - horizon}" fill="url(#${id}w)"/>${waves}
<rect y="${horizon - 1}" width="${W}" height="2" fill="${p.glow}" opacity=".55"/>
${palms}${glyph}
</svg>`;
  };

  window.artDataUri = function (seed, opts) {
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(window.makeArt(seed, opts));
  };
})();
