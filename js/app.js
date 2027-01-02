(function () {
  "use strict";
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const I = window.icon;
  const T = window.t;
  const TP = window.tPlural;
  const LANG = window.VM_LANG || "en";
  const PREFIX = LANG === "ru" ? "/ru" : "";
  const GUIDE_SLUGS = { en: ["best-gta-6-mods", "how-to-install-gta-6-mods", "gta-6-car-mods", "gta-6-mod-menu", "gta-6-graphics-mods", "gta-6-scripts", "gta-6-mods-not-working", "gta-6-vodka-mods", "gta-6-larp-mods", "gta-6-ps5-mods", "gta-6-multiplayer-coop-mods", "gta-6-save-editor", "gta-6-radio-music-mods", "gta-6-vodka-github-removed"], ru: ["luchshie-mody-gta-6", "kak-ustanovit-mody-gta-6", "mashiny-gta-6", "mod-menyu-gta-6", "grafika-gta-6", "skripty-gta-6", "mody-gta-6-ne-rabotayut", "mody-gta-6-vodka", "mody-gta-6-larp", "mody-gta-6-ps5", "gta-6-onlayn-kooperativ", "sohraneniya-gta-6", "radio-muzyka-gta-6", "vodka-gta-6-udalili-github"] }; // статические гайды, порядок совпадает
  const app = $("#app");
  const PER_PAGE = 24;

  // ---------------- данные ----------------
  const CATS = window.CATEGORIES;
  const catName = id => (CATS.find(c => c.id === id) || { name: T("cat.misc") }).name;
  const OV = window.OVERRIDES || {};
  const LOCAL = window.LOCAL_FILES || {};

  const ALL = (window.CATALOG || []).map(c => {
    const o = OV[c.id.split("-")[0]] || {};
    const title = LANG === "ru" ? (c.ru || c.name) : (c.name || c.ru);
    const im = c.im || [];
    // версия мода; «1.0.2.1» / «01.002.001» — это сборка игры, не версия мода
    const vm = (title.replace(/\b(?:build\s*)?v?(?:0?1\.0{1,3}\.0{0,2}2\.0{0,2}1|01\.002\.001)\b/gi, " ") + " " + (c.fn || "")).match(/\bv?(\d+\.\d+(?:\.\d+)*(?:-\w+)?)\b/);
    const ver = vm ? vm[1] : "";
    // качается файл релиза GitHub — показываем его версию, а не ту, что была на сайте-источнике
    const rel = c.gh && !(LOCAL[c.id] || []).length ? (c.gh.tag || "").match(/(\d+\.\d+(?:\.\d+)*(?:-\w+)?)/) : null;
    let t = title.replace(/\s*\(v?\d+\.\d+[^)]*\)\s*/, " ");
    if (ver) t = t.replace(new RegExp("\\s+v?" + ver.replace(/\./g, "\\.") + "(?![\\w.])"), "");
    return Object.assign({}, c, {
      title: t.replace(/\s{2,}/g, " ").trim(),
      version: rel ? rel[1] : ver,
      downloads: c.downloads || 0, votes: c.votes || 0, rating: c.rating || 0, // без числа сортировка ломается (NaN)
      images: im.map(f => `/img/mods/${c.id}/${f}`),
      thumbs: im.map(f => `/img/mods/${c.id}/t${f.replace(/\.\w+$/, "")}.webp`),
      adult: !!c.adult,
      exclusive: !!(c.exclusive || String(c.id).startsWith("vx-")),
      desc: "", descLang: LANG, files: [], detail: false, short: (LANG === "ru" && c.shortRu) || c.short || "",
      category: o.category || c.category,
      type: o.type || (c.category === "saves" ? "save" : c.category === "tools" ? "tool" : "file"),
      required: !!o.required, featured: !!o.featured, subtitle: (LANG === "ru" && o.subtitle) ? o.subtitle : "",
      install: o.install, deps: o.deps || [],
      local: (LOCAL[c.id] || []).map(p => /^https?:\/\//.test(p) ? p : "/" + p.replace(/^\/+/, ""))
    });
  });
  // На сайте только моды, чей файл качается сразу: из папки files/ или прямой файл GitHub-релиза.
  const canDownload = m => m.local.length > 0 || !!(m.gh && m.gh.main);
  const MODS = window.SHOW_ALL_MODS ? ALL : ALL.filter(canDownload);
  const byId = Object.fromEntries(MODS.map(m => [m.id, m]));

  // Подробности мода (описание, версии, файлы релиза) лежат в /data/mods/<id>.js и грузятся только на его странице.
  window.__mod = (id, d) => {
    const m = byId[id]; if (!m) return;
    let desc = "", descLang = d.lang || "en";
    if (d.desc_en != null || d.desc_ru != null) {
      if (LANG === "ru") {
        if (d.desc_ru) { desc = d.desc_ru; descLang = "ru"; }
        else { desc = d.desc_en || ""; descLang = "en"; }
      } else {
        if (d.desc_en) { desc = d.desc_en; descLang = "en"; }
        else { desc = d.desc_ru || ""; descLang = "ru"; }
      }
    } else {
      desc = d.desc || "";
    }
    Object.assign(m, { desc, descLang, files: d.files || [], authorSite: d.authorSite || "", detail: true });
    if (LANG === "ru" && d.install_ru && d.install_ru.length) m.install = d.install_ru;
    else if (LANG === "en" && d.install_en && d.install_en.length) m.install = d.install_en;
    else if (d.install && d.install.length) m.install = d.install;
    if (d.gh) m.gh = Object.assign({}, m.gh || {}, d.gh);
    const r = parseRoute().parts;
    if (r[0] === "mod" && r[1] === id) render(true);
  };
  function loadDetail(m) {
    if (m.detail || m.loading) return;
    m.loading = true;
    const s = document.createElement("script");
    s.src = "/data/mods/" + encodeURIComponent(m.id) + ".js"; s.async = true;
    s.onerror = () => { m.detail = true; m.desc = `<p>${esc(m.short)}</p>`; render(true); };
    document.head.appendChild(s);
  }
  const ts = m => Date.parse(m.date || 0) || 0;
  const isNew = m => Date.now() - ts(m) < 2 * 864e5;
  const files = n => TP("stat.file", n);
  const codePaths = s => esc(s).replace(/([\w.-]*\\[\w.\\-]*|[\w-]+\.(?:asi|luau|cmd|exe|elf|ini|dll))/g, "<code>$1</code>");
  const tidyDesc = h => (h || "").replace(/<p>([^<]{2,70})<\/p>(\s*<(?:ul|ol)\b)/g, (all, txt, next) => /[.!?;,]$/.test(txt.trim()) ? all : `<p class="sub">${txt.trim().replace(/:$/, "")}</p>${next}`)
    .replace(/([A-Za-zА-Яа-яЁё)]{2})\.([А-ЯЁ][а-яё])/g, "$1. $2");

  // ---------------- хранилище ----------------
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem("vm_" + k)) || d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem("vm_" + k, JSON.stringify(v)); } catch (e) {} }
  };
  const dl = () => store.get("dl", {});
  const adultOk = () => store.get("adult", false) === true;
  const veiled = m => m.adult && !adultOk();
  const inst = () => store.get("inst", {});
  window.VM_LIBRARY_COUNT = () => { const d = dl(), i = inst(); return MODS.filter(m => d[m.id] || i[m.id]).length; };
  // ---------------- поиск ----------------
  // «лексус» = lexus, «машина» = «машины»: слово ищем как есть, без русского окончания, латиницей и по синониму
  const LAT = { а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ё: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l", м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "c", ч: "ch", ш: "sh", щ: "sch", ъ: "", ы: "y", ь: "", э: "e", ю: "yu", я: "ya" };
  const SYN = { тачк: "машин", бмв: "bmw", спотифай: "spotify", ютуб: "youtube", ламборгини: "lamborghini", мерседес: "mercedes", порше: "porsche" };
  function variants(w) {
    const cut = /^[а-яё]+$/.test(w) ? w.replace(/(?:ами|ями|ов|ев|ах|ях|ам|ям|ой|ы|и|а|я|у|ю|е|о|ь)$/, "") : w;
    const stem = cut.length >= 4 ? cut : w;
    return [w, stem, stem.length >= 4 ? stem.replace(/кс/g, "x").replace(/[а-яё]/g, c => LAT[c]) : "", SYN[stem], SYN[w]].filter(Boolean);
  }
  function searchMods(text) {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean).map(variants);
    return MODS.filter(m => {
      const s = [m.title, m.name, m.ru, m.subtitle, m.author, catName(m.category), m.short, m.version].join(" ").toLowerCase();
      return words.every(vs => vs.some(v => s.includes(v)));
    });
  }

  const updateLibCount = () => { const d = dl(), i = inst(); const el = $("#libN"); if (el) el.textContent = MODS.filter(m => d[m.id] || i[m.id]).length; };

  // ---------------- роутер (History API) ----------------
  function parseRoute() {
    let path = location.pathname.replace(/^\/ru(?=\/|$)/, "");
    path = path.replace(/^\/+|\/+$/g, "");
    if (path === "index.html") path = "";
    const parts = path ? path.split("/").filter(Boolean).map(p => { try { return decodeURIComponent(p); } catch (e) { return p; } }) : [];
    const q = Object.fromEntries(new URLSearchParams(location.search));
    if (parts[0] === "search" && !parts[1] && q.q) parts[1] = q.q;
    return { parts, q };
  }
  function link(parts, q) {
    parts = (parts || []).filter(Boolean);
    const params = Object.assign({}, q || {});
    let path;
    if (parts[0] === "search") {
      path = PREFIX + "/search/";
      if (parts[1]) params.q = parts[1];
    } else {
      path = PREFIX + (parts.length ? "/" + parts.map(encodeURIComponent).join("/") + "/" : "/");
    }
    const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== "" && v !== null)).toString();
    return path + (s ? "?" + s : "");
  }
  window.vmLink = link;
  function go(url, replace) {
    if (replace) history.replaceState(null, "", url);
    else if (location.pathname + location.search !== url) history.pushState(null, "", url);
    render();
  }
  function switchLangUrl(targetLang) {
    const { parts, q } = parseRoute();
    if (parts[0] === "guides" && GUIDE_SLUGS[LANG].includes(parts[1])) parts[1] = GUIDE_SLUGS[targetLang][GUIDE_SLUGS[LANG].indexOf(parts[1])];
    const p = targetLang === "ru" ? "/ru" : "";
    const params = Object.assign({}, q || {});
    let path;
    if (parts[0] === "search") {
      path = p + "/search/";
      if (parts[1]) params.q = parts[1];
    } else {
      path = p + (parts.length ? "/" + parts.map(encodeURIComponent).join("/") + "/" : "/");
    }
    const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== "" && v !== null)).toString();
    return path + (s ? "?" + s : "");
  }

  // ---------------- утилиты ----------------
  const num = n => n >= 1e6 ? (n / 1e6).toFixed(1).replace(".0", "") + "M" : n >= 1e3 ? (n / 1e3).toFixed(1).replace(".0", "") + "K" : String(n || 0);
  const date = d => d ? new Date(d).toLocaleDateString(LANG === "ru" ? "ru-RU" : "en-US", { day: "numeric", month: "long", year: "numeric" }) : "";
  const stars = r => { const s = Math.round((r || 0) / 2); return "★★★★★".slice(0, s) + "☆☆☆☆☆".slice(0, 5 - s); };
  function cover(m, n, full) {
    const src = (full ? m.images : m.thumbs)[n || 0];
    const art = window.artDataUri(m.id + (n || ""), { w: 640, h: 360 });
    return src ? `<img src="${src}" data-art="${art}" onerror="this.onerror=null;this.src=this.dataset.art" alt="${esc(m.title)}" loading="lazy">`
      : `<img src="${art}" alt="${esc(m.title)}">`;
  }
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-copy]");
    if (b) navigator.clipboard.writeText(b.dataset.copy).then(() => toast(esc(T("mod.copied"))), () => toast(esc(b.dataset.copy)));
  });
  function toast(html) {
    const el = $("#toast"); el.innerHTML = html; el.classList.add("on");
    clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("on"), 4500);
  }

  // ---------------- скачивание ----------------
  function dlMode(m) { return m.local.length ? "local" : m.gh && m.gh.main ? "direct" : m.gh ? "github" : "source"; }
  function fire(href, name) {
    const a = document.createElement("a");
    a.href = href; if (name) a.download = name; a.rel = "noopener";
    document.body.appendChild(a); a.click(); a.remove();
  }
  function download(id, fileName, url) {
    const m = byId[id]; if (!m) return;
    const d = dl(); d[id] = Date.now(); store.set("dl", d); updateLibCount();
    try { navigator.sendBeacon("https://vice-mods-stats.nurbolzhman.workers.dev/dl?id=" + encodeURIComponent(id)); } catch (e) {} // счётчик скачиваний (stats-worker/)
    if (url) { fire(url); return toast(`${I("download")} ${T("dl.started", { name: esc(fileName || url.split("/").pop()) })}`); }
    const local = fileName ? m.local.find(p => p.split("/").pop() === fileName) : m.local[0];
    if (local) { fire(local, local.split("/").pop()); return toast(`${I("download")} ${T("dl.started", { name: esc(local.split("/").pop()) })}`); }
    if (dlMode(m) === "direct") { fire(m.gh.main); return toast(`${I("download")} ${T("dl.started", { name: esc(decodeURIComponent(m.gh.main.split("/").pop())) })}`); }
    toast(T("dl.missing"));
  }

  // ---------------- компоненты ----------------
  function card(m) {
    const i = inst()[m.id];
    return `<a class="card" href="${link(["mod", m.id])}">
      <div class="thumb${veiled(m) ? " nsfw" : ""}">${cover(m)}${veiled(m) ? '<span class="veil">18+</span>' : ""}
        <div class="flags">${m.exclusive ? `<span class="flag excl">${esc(T("flag.excl"))}</span>` : ""}${m.adult ? '<span class="flag adult">18+</span>' : ""}${m.required ? `<span class="flag req">${esc(T("flag.req"))}</span>` : ""}${/ps5/i.test(m.title + " " + m.short) ? '<span class="flag ps5">PS5</span>' : ""}${isNew(m) ? `<span class="flag new">${esc(T("flag.new"))}</span>` : ""}${i ? '<span class="flag have">✔</span>' : ""}</div>
        <div class="stats"><span class="r">${m.votes ? "★ " + m.rating.toFixed(1) : ""}</span><span>${I("download")} ${num(m.downloads)}</span><span>${I("like")} ${m.likes || 0}</span></div>
      </div>
      <div class="card-b"><div class="card-t">${esc(m.title)} ${m.version ? `<span class="ver">${esc(m.version)}</span>` : ""}</div>
        <div class="card-a">${esc(T("home.by"))} <b>${esc(m.author || "—")}</b></div></div></a>`;
  }
  const grid = list => list.length ? `<div class="grid">${list.map(card).join("")}</div>` : `<div class="empty"><b>${esc(T("list.empty_t"))}</b>${esc(T("list.empty_p"))}</div>`;

  function setHero(full, activeCat) {
    const h = $("#catHero");
    h.classList.toggle("compact", !full);
    $$("#catIcons a").forEach(a => a.classList.toggle("on", a.dataset.c === activeCat));
    const on = $("#catIcons a.on"), bar = $("#catIcons");
    if (on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
    if (!setHero.bg) { setHero.bg = 1; $("#catHeroBg").style.backgroundImage = "url('/img/hero/sunset.webp')"; }
  }

  // ---------------- страницы ----------------
  // антивирус (tools/scan_files.py): av = 1 — вирусов не найдено, строка — имя угрозы. В рекомендациях проверенные первыми, заражённых нет
  const infected = m => typeof m.av === "string";
  const byTrust = (a, b) => (b.av === 1) - (a.av === 1) || b.downloads - a.downloads;

  function home() {
    setHero(true, null);
    const quick = m => (m.local.length || (m.gh && m.gh.main)) && !infected(m);
    const feat = MODS.filter(m => m.featured && m.images.length && quick(m) && !m.adult).sort(byTrust);
    MODS.filter(m => !m.featured && m.images.length && quick(m) && m.category !== "saves" && !m.adult).sort(byTrust)
      .forEach(m => { if (feat.length < 5) feat.push(m); });
    const big = feat[0], small = feat.slice(1, 5);
    const excl = MODS.filter(m => m.exclusive).sort((a, b) => ts(b) - ts(a)).slice(0, 8);
    const latest = MODS.slice().sort((a, b) => ts(b) - ts(a)).slice(0, 12);
    const top = MODS.filter(m => !infected(m)).sort(byTrust).slice(0, 12);
    const req = MODS.filter(m => m.required);
    const featTile = (m, cls) => `<a class="feat ${cls}" href="${link(["mod", m.id])}">${cover(m, 0, cls === "big")}
      ${cls === "big" ? `<span class="kick">${esc(T("home.featured_badge"))}</span>` : ""}
      <div class="cap"><h3>${esc(m.title)}${m.version ? `<span class="tagv">${esc(m.version)}</span>` : ""}</h3>${cls === "big" ? `<p>${esc(T("home.by"))} ${esc(m.author)} · ${I("download")} ${num(m.downloads)}</p>` : ""}</div></a>`;
    return `
      <p class="invite">${T("home.invite", { n: MODS.length })}</p>
      ${big ? `<section class="sec"><div class="sec-h"><h2>${esc(T("home.featured"))}</h2><a class="all" href="${link(["all"], { sort: "top" })}">${esc(T("home.all"))}</a></div>
        <div class="featured">${featTile(big, "big")}<div class="side">${small.map(m => featTile(m, "small")).join("")}</div></div></section>` : ""}
      ${excl.length ? `<section class="sec"><div class="sec-h"><h2>${esc(T("home.exclusive"))}</h2><a class="all" href="${link(["exclusive"])}">${esc(T("home.all"))}</a></div>${grid(excl)}</section>` : ""}
      <section class="sec"><div class="sec-h"><h2>${esc(T("home.latest"))}</h2><a class="all" href="${link(["all"], { sort: "new" })}">${esc(T("home.all"))}</a></div>${grid(latest)}</section>
      ${ad("home")}
      ${req.length ? `<section class="sec"><div class="sec-h"><h2>${esc(T("home.start"))}</h2><a class="all" href="${link(["guide"])}">${esc(T("home.guide_link"))}</a></div>${grid(req)}</section>` : ""}
      <section class="sec"><div class="sec-h"><h2>${esc(T("home.top"))}</h2><a class="all" href="${link(["all"], { sort: "top" })}">${esc(T("home.all"))}</a></div>${grid(top)}</section>
      ${ad("home", "rect")}`;
  }

  // ---------------- реклама (баннеры) ----------------
  const ADS = window.ADS || {};
  function ad(place, size) {
    if (ADS.provider === "adsterra") return adAdsterra(place, size);
    if (ADS.provider === "aads") return adAads(place);
    const slot = ADS.client && ADS.slots && ADS.slots[place];
    if (!slot) return "";
    return `<aside class="ad-slot" aria-label="${LANG === "ru" ? "Реклама" : "Advertisement"}"><span class="ad-lbl">${LANG === "ru" ? "Реклама" : "Advertisement"}</span>
      <ins class="adsbygoogle" style="display:block" data-ad-client="${esc(ADS.client)}" data-ad-slot="${esc(slot)}" data-ad-format="horizontal" data-full-width-responsive="true"></ins></aside>`;
  }
  // Adsterra: баннер в iframe. allow-same-origin нужен: без него скрипт сети не показывает рекламу
  // (проверено 21.12.2026). Цена: скрипт сети получает доступ к нашему origin — решение владельца сайта.
  function adAdsterra(place, size) {
    const b = ADS.banners || {};
    const pick = size === "rect" ? b.rect : window.innerWidth < 760 ? b.mobile : b.desktop;
    const banner = (pick && pick.key) ? pick : (b.mobile && b.mobile.key ? b.mobile : null);
    if (!banner || (ADS.places && !ADS.places.includes(place))) return "";
    const k = String(banner.key).replace(/[^a-z0-9]/gi, "");
    const w = +banner.w, h = +banner.h;
    const lbl = LANG === "ru" ? "Реклама" : "Advertisement";
    return `<aside class="ad-slot" aria-label="${lbl}"><span class="ad-lbl">${lbl}</span>
      <iframe class="ad-frame" title="${lbl}" width="${w}" height="${h}" style="max-width:100%;border:0;display:block;margin:0 auto" loading="lazy" scrolling="no"
        sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox" src="/ad?k=${k}&amp;w=${w}&amp;h=${h}"></iframe></aside>`;
  }
  // A-Ads: баннер — их собственная страница в iframe, key = номер блока (ad unit id) из кабинета a-ads.com
  function adAads(place) {
    const b = ADS.banners || {};
    const pick = window.innerWidth < 760 ? b.mobile : b.desktop;
    const banner = (pick && pick.key) ? pick : (b.mobile && b.mobile.key ? b.mobile : null);
    if (!banner || (ADS.places && !ADS.places.includes(place))) return "";
    const id = String(banner.key).replace(/\D/g, "");
    const w = +banner.w, h = +banner.h;
    const lbl = LANG === "ru" ? "Реклама" : "Advertisement";
    return `<aside class="ad-slot" aria-label="${lbl}"><span class="ad-lbl">${lbl}</span>
      <iframe class="ad-frame" title="${lbl}" data-aa="${id}" width="${w}" height="${h}" style="max-width:100%;border:0;display:block;margin:0 auto;background:transparent" loading="lazy" scrolling="no"
        sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox" src="https://ad.a-ads.com/${id}?size=${w}x${h}"></iframe></aside>`;
  }
  function fillAds() {
    if (ADS.provider === "adsterra" || ADS.provider === "aads") return;
    const slots = $$(".ad-slot ins.adsbygoogle:not([data-adsbygoogle-status])");
    if (!slots.length) return;
    if (!window.__adsLoaded) {
      window.__adsLoaded = 1;
      const s = document.createElement("script");
      s.async = true; s.crossOrigin = "anonymous";
      s.src = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=" + encodeURIComponent(ADS.client);
      document.head.appendChild(s);
    }
    slots.forEach(() => { try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {} });
  }

  function listing(title, list, base, q, crumbs) {
    const sort = q.sort || "new";
    const sorters = { new: (a, b) => ts(b) - ts(a), top: (a, b) => b.downloads - a.downloads, rating: (a, b) => (b.rating * Math.min(b.votes, 5)) - (a.rating * Math.min(a.votes, 5)) || b.downloads - a.downloads, az: (a, b) => a.title.localeCompare(b.title) };
    let items = list.slice().sort(sorters[sort] || sorters.new);
    if (q.have === "1") items = items.filter(m => m.local.length || (m.gh && m.gh.main));
    const pages = Math.max(1, Math.ceil(items.length / PER_PAGE));
    const p = Math.min(pages, Math.max(1, +q.p || 1));
    const shown = items.slice((p - 1) * PER_PAGE, p * PER_PAGE);
    const sortBtn = (v, lbl) => `<button class="${sort === v ? "on" : ""}" data-go="${link(base, Object.assign({}, q, { sort: v, p: "" }))}">${esc(lbl)}</button>`;
    let pager = "";
    if (pages > 1) {
      const nums = [...new Set([1, p - 2, p - 1, p, p + 1, p + 2, pages])].filter(n => n >= 1 && n <= pages).sort((a, b) => a - b);
      let prev = 0;
      pager = `<nav class="pager">${p > 1 ? `<a href="${link(base, Object.assign({}, q, { p: p - 1 }))}">‹</a>` : ""}${nums.map(n => { const gap = n - prev > 1 ? "<span>…</span>" : ""; prev = n; return gap + `<a class="${n === p ? "on" : ""}" href="${link(base, Object.assign({}, q, { p: n }))}">${n}</a>`; }).join("")}${p < pages ? `<a href="${link(base, Object.assign({}, q, { p: p + 1 }))}">›</a>` : ""}</nav>`;
    }
    return `<div class="crumbs"><a href="${link([])}">${esc(T("list.home"))}</a> › ${crumbs || esc(title)}</div>
      <div class="toolbar"><h1>${esc(title)}<small>${esc(files(items.length))}</small></h1>
        <div class="seg">${sortBtn("new", T("list.sort_new"))}${sortBtn("top", T("list.sort_top"))}${sortBtn("rating", T("list.sort_rating"))}${sortBtn("az", T("list.sort_az"))}</div>
        ${window.SHOW_ALL_MODS ? `<label class="chk" style="margin:0"><input type="checkbox" data-have ${q.have === "1" ? "checked" : ""}> ${esc(T("list.only_direct"))}</label>` : ""}</div>
      ${ad("list")}${grid(shown)}${pager}${ad("list", "rect")}`;
  }

  function dlSub(m, size) {
    const mode = dlMode(m);
    if (mode === "local") return m.gh && (m.gh.src || m.gh.source) ? esc(T("dl.source_gh")) : (size ? esc(size) + " · " : "") + esc(T("dl.local"));
    if (mode === "direct") {
      const a = (m.gh.assets || []).find(x => x.url === m.gh.main) || { name: m.gh.name, size: m.gh.size };
      return esc(a.name || "") + (a.size ? " · " + esc(a.size) : "") + " · " + esc(m.gh.src || m.gh.source ? T("dl.source_gh") : T("dl.direct"));
    }
    if (mode === "github") return esc(T("dl.github"));
    return (size ? esc(size) + " · " : "") + esc(T("dl.on_site", { site: m.site }));
  }

  const avLine = m => m.av ? `<div class="av${infected(m) ? " bad" : ""}">${I("shield")} <span>${esc(infected(m) ? T("av.bad", { threat: m.av }) : T("av.ok"))}</span></div>` : "";

  function shareBox(m) {
    const u = encodeURIComponent(location.origin + link(["mod", m.id])), t = encodeURIComponent(m.title);
    const a = (href, name) => `<a href="${href}" target="_blank" rel="noopener noreferrer">${name}</a>`;
    return `<div class="share"><span>${esc(T("mod.share"))}</span>${a(`https://t.me/share/url?url=${u}&text=${t}`, "Telegram")}${a(`https://vk.com/share.php?url=${u}`, "VK")}${a(`https://wa.me/?text=${t}%20${u}`, "WhatsApp")}<button type="button" data-copy="${esc(decodeURIComponent(u))}">${esc(T("mod.copy"))}</button></div>`;
  }
  function modPage(m) {
    if (!m) { setHero(false, null); return `<div class="empty"><b>${esc(T("mod.not_found"))}</b><a href="${link([])}" style="color:var(--link)">${esc(T("mod.to_home"))}</a></div>`; }
    setHero(false, m.category);
    loadDetail(m);
    const imgs = m.images.length ? m.images : [null];
    const more = MODS.filter(x => x.author === m.author && x.id !== m.id).slice(0, 3);
    const similar = MODS.filter(x => x.category === m.category && x.id !== m.id && !infected(x)).sort(byTrust).slice(0, 4);
    const steps = m.install || window.INSTALL_BY_TYPE[m.type] || window.INSTALL_BY_TYPE.file;
    const sizeFirst = m.files[0] ? m.files[0].size : m.fs || m.size;
    const depLinks = m.deps.map(d => { const target = MODS.find(x => x.title.toLowerCase().startsWith(d.toLowerCase().split(" ")[0])); return target ? `<a href="${link(["mod", target.id])}">${esc(d)}</a>` : esc(d); }).join(", ");
    const ghVers = m.gh && m.gh.assets && m.gh.assets.length ? m.gh.assets.map(a => `<li><div class="vi"><b>${esc(a.name)}</b><span>${esc(m.gh.tag)}${a.size ? " · " + esc(a.size) : ""}${a.date ? " · " + esc(date(a.date)) : ""}${a.url === m.gh.main ? `<span class="badge-ok">${esc(T("mod.main_badge"))}</span>` : ""}</span></div>
        <button class="mini-dl" data-dl="${m.id}" data-url="${esc(a.url)}" data-file="${esc(a.name)}" title="${esc(T("mod.download_title", { name: a.name }))}">${I("download")}</button></li>`).join("") : "";
    const vers = ghVers ? ghVers : m.files.length ? m.files.map((f, i) => {
      const onSite = m.local.some(p => p.split("/").pop() === f.name);
      return `<li><div class="vi"><b>${esc(f.note || (i === 0 ? T("mod.latest_ver") : T("mod.ver_n", { n: m.files.length - i })))}${f.note && i === 0 ? esc(T("mod.latest_suf")) : ""}</b><span>${esc(f.date)}${f.size ? " · " + esc(f.size) : ""}${onSite ? `<span class="badge-ok">${esc(T("mod.on_site_badge"))}</span>` : ""}</span></div>
        ${f.vt ? `<a class="vt ${f.vt === "green" ? "" : "bad"}" href="${esc(f.vtUrl || "#")}" target="_blank" rel="noopener noreferrer" title="${esc(f.vt === "green" ? T("mod.vt_ok") : T("mod.vt_warn"))}">${I("shield")}</a>` : ""}
        ${onSite ? `<button class="mini-dl" data-dl="${m.id}" data-file="${esc(f.name)}" title="${esc(T("mod.download_title", { name: f.note || "" }))}">${I("download")}</button>` : ""}</li>`;
    }).join("") : `<li><div class="vi"><b>${esc(m.size || T("mod.file"))}</b><span>${esc(date(m.date))}</span></div></li>`;

    const showLangNote = m.detail && m.descLang && m.descLang !== LANG;
    return `<div class="crumbs"><a href="${link([])}">${esc(T("list.home"))}</a> › <a href="${link(["c", m.category])}">${esc(catName(m.category))}</a> › ${esc(m.title)}</div>
      <h1 class="mod-h1">${m.exclusive ? `<span class="flag excl" style="vertical-align:3px;margin-right:8px">${esc(T("flag.excl"))}</span>` : ""}${m.featured ? `<span class="star">★</span>` : ""}${esc(m.title)} ${m.version ? `<span class="ver">${esc(m.version)}</span>` : ""}</h1>
      <div class="mod">
        <aside>
          <div class="dl"><button class="dl-btn" data-dl="${m.id}">${I("download")} ${esc(T("dl.btn"))}</button>
            <div class="dl-sub">${dlSub(m, sizeFirst)}</div>${avLine(m)}</div>
          ${m.adult ? "" : shareBox(m)}
          <div class="box author"><div class="ava">${esc((m.author || "?").trim()[0].toUpperCase())}</div>
            <div><a href="${link(["author", m.author])}"><b>${esc(m.author || "—")}</b></a><small>${esc(T("mod.catalog_count", { files: files(MODS.filter(x => x.author === m.author).length) }))}</small>
            ${m.authorSite ? `<a href="${esc(m.authorSite)}" target="_blank" rel="noopener noreferrer" class="author-site">${I("external")} ${esc(T("mod.author_site"))}</a>` : ""}</div></div>
          <div class="box"><h4>${I("file")} ${ghVers ? esc(T("mod.release_files", { tag: m.gh.tag })) : esc(T("mod.all_versions"))}</h4><ul class="vers">${vers}</ul></div>
          <div class="box"><h4>${I("book")} ${esc(T("mod.info"))}</h4><table class="info">
            <tr><td>${esc(T("mod.cat"))}</td><td><a href="${link(["c", m.category])}">${esc(catName(m.category))}</a></td></tr>
            <tr><td>${esc(T("mod.uploaded"))}</td><td>${esc(date(m.date))}</td></tr>
            <tr><td>${esc(T("mod.size"))}</td><td>${esc(m.size || sizeFirst || "—")}</td></tr>
            ${m.deps.length ? `<tr><td>${esc(T("mod.requires"))}</td><td>${depLinks}</td></tr>` : ""}
            ${m.gh ? `<tr><td>${m.gh.page ? "GTAHub" : "GitHub"}</td><td><a href="${esc(m.gh.page || "https://github.com/" + m.gh.repo)}" target="_blank" rel="noopener noreferrer">${esc(m.gh.repo)} ${I("external")}</a></td></tr>` : ""}
            ${m.url ? `<tr><td>${esc(T("mod.catalog"))}</td><td><a href="${esc(m.url)}" target="_blank" rel="noopener noreferrer">${esc(m.site)} ${I("external")}</a></td></tr>` : `<tr><td>${esc(T("mod.source"))}</td><td>${esc(m.exclusive ? T("mod.source_excl") : T("mod.source_vm"))}</td></tr>`}</table>
            <label class="chk"><input type="checkbox" data-inst="${m.id}" ${inst()[m.id] ? "checked" : ""}> ${esc(T("mod.installed"))}</label></div>
          ${more.length ? `<div class="box"><h4>${I("user")} ${esc(T("mod.more_by", { author: m.author }))}</h4><div class="more-list">${more.map(card).join("")}</div></div>` : ""}
        </aside>
        <section${veiled(m) ? ' class="nsfw-zone"' : ""}>
          ${veiled(m) ? `<div class="age-gate"><b>${esc(T("mod.age_title"))}</b><p>${esc(T("mod.age_txt"))}</p>
            <div><button class="age-yes" data-age="1">${esc(T("mod.age_yes"))}</button> <a class="age-no" href="${link([])}">${esc(T("mod.age_no"))}</a></div></div>` : ""}
          <div class="viewer" id="viewer" data-i="0">${imgs[0] ? `<img src="${imgs[0]}" data-art="${window.artDataUri(m.id + "0", { w: 640, h: 360 })}" onerror="this.onerror=null;this.src=this.dataset.art" alt="${esc(m.title)}" fetchpriority="high">` : cover(m)}
            ${imgs.length > 1 ? `<button class="nav prev" data-nav="-1" aria-label="${esc(T("mod.prev"))}">‹</button><button class="nav next" data-nav="1" aria-label="${esc(T("mod.next"))}">›</button>` : ""}</div>
          ${imgs.length > 1 ? `<div class="strip">${imgs.map((s, i) => `<img src="${m.thumbs[i]}" data-full="${s}" data-shot="${i}" class="${i ? "" : "on"}" alt="" loading="lazy">`).join("")}</div>` : ""}
          <div class="box statbar">
            <div class="s">${I("download")}<div><b>${(m.downloads || 0).toLocaleString(LANG === "ru" ? "ru-RU" : "en-US")}</b><small>${esc(TP("stat.dl", m.downloads || 0))}</small></div></div>
            <div class="s">${I("like")}<div><b>${m.likes || 0}</b><small>${esc(TP("stat.like", m.likes || 0))}</small></div></div>
            <div class="s">${I("comment")}<div><b>${m.comments || 0}</b><small>${esc(TP("stat.cmt", m.comments || 0))}</small></div></div>
            ${m.votes ? `<div class="rate"><div class="stars">${stars(m.rating)}</div><small style="color:var(--mut)">${m.rating.toFixed(1)} / 10 · ${esc(TP("stat.vote", m.votes))}</small></div>` : ""}
          </div>
          <div class="box" style="padding:0 16px 12px">
            <div class="tabs"><button class="on" data-tab="desc">${I("book")} ${esc(T("mod.tab_desc"))}</button><button data-tab="inst">${I("tools")} ${esc(T("mod.tab_inst"))}</button></div>
            <div class="tab-body" id="tab-desc">
              ${m.subtitle ? `<p style="font-size:16px;font-weight:600;margin:0 0 12px">${esc(m.subtitle)}</p>` : ""}
              ${showLangNote ? `<div class="lang-note">${esc(T("mod.lang_note_en"))}</div>` : ""}
              <div class="desc">${m.detail ? (tidyDesc(m.desc) || `<p>${esc(m.short)}</p>`) : `<p style="color:var(--mut)">${esc(T("mod.desc_loading"))}</p>`}</div>
            </div>
            <div class="tab-body" id="tab-inst" hidden>
              <ol class="steps">${steps.map(s => `<li>${codePaths(s)}</li>`).join("")}</ol>
              ${m.install ? "" : `<div class="note">${esc(T("mod.inst_generic"))}</div>`}
              ${m.deps.length ? `<div class="note red">${T("mod.inst_deps", { deps: depLinks })}</div>` : ""}
              <div class="note">${T("mod.inst_full", { href: link(["guide"]) })}</div>
            </div>
          </div>
          ${m.adult ? "" : ad("mod")}
          ${similar.length ? `<section class="sec"><div class="sec-h"><h2>${esc(T("mod.similar"))}</h2><a class="all" href="${link(["c", m.category])}">${esc(T("mod.all_in", { cat: catName(m.category) }))}</a></div>${grid(similar)}</section>` : ""}
          ${m.adult ? "" : ad("mod", "rect")}
        </section>
      </div>`;
  }

  function guide() {
    setHero(false, null);
    const vise = MODS.find(m => m.required && /vise/i.test(m.title));
    return `<div class="crumbs"><a href="${link([])}">${esc(T("list.home"))}</a> › ${esc(T("guide.crumb"))}</div>
      <div class="toolbar"><h1>${esc(T("guide.h1"))}</h1></div>
      <div class="guide"><div style="display:flex;flex-direction:column;gap:14px">
        <div class="box"><h3>${esc(T("guide.s1_h"))}</h3><p>${T("guide.s1_p")}</p></div>
        <div class="box"><h3>${esc(T("guide.s2_h"))}</h3><ol class="steps">${OV.lc249494.install.map(s => `<li>${codePaths(s)}</li>`).join("")}</ol>
          ${vise ? `<p style="margin-top:12px"><a class="dl-btn" style="width:auto;display:inline-flex;height:46px;font-size:18px;padding:0 22px" href="${link(["mod", vise.id])}">${I("download")} ${esc(T("guide.s2_btn"))}</a></p>` : ""}</div>
        <div class="box"><h3>${esc(T("guide.s3_h"))}</h3>
<div class="tree">${esc(T("guide.tree"))}</div>
          <div class="note red">${esc(T("guide.s3_warn"))}</div></div>
        <div class="box"><h3>${esc(T("guide.s4_h"))}</h3>
          <p>${T("guide.s4_1")}</p><p>${T("guide.s4_2")}</p><p>${T("guide.s4_3")}</p><p>${T("guide.s4_4")}</p></div>
      </div>
      <aside style="display:flex;flex-direction:column;gap:14px">
        <div class="box"><h4>${I("shield")} ${esc(T("guide.side_safe_h"))}</h4><p style="margin:0;font-size:13px;color:var(--mut)">${esc(T("guide.side_safe_p"))}</p></div>
        <div class="box"><h4>${I("folder")} ${esc(T("guide.side_site_h"))}</h4><p style="margin:0;font-size:13px;color:var(--mut)">${esc(T("guide.side_site_p"))}</p></div>
      </aside></div>`;
  }

  function library(q) {
    const d = dl(), i = inst();
    const list = MODS.filter(m => d[m.id] || i[m.id]);
    setHero(false, null);
    if (!list.length) return `<div class="empty"><b>${esc(T("lib.empty_t"))}</b>${esc(T("lib.empty_p"))}<br><a class="btn" href="${link(["all"], { sort: "top" })}">${esc(T("lib.browse"))}</a></div>`;
    return listing(T("lib.title"), list, ["library"], q);
  }

  // ---------------- новости ----------------
  let NEWS = null;
  function newsText(e) {
    if (e.type === "update" && e.tag) return T("news.txt_update", { tag: e.tag });
    if (e.type === "hot" && e.gain) return T(e.perDay ? "news.txt_hot_spd" : "news.txt_hot_day", { n: e.gain });
    if (e.type === "update" && LANG === "en" && e.text) {
      const m = e.text.match(/(\S+)$/);
      if (m) return T("news.txt_update", { tag: m[1] });
    }
    if (e.type === "hot" && LANG === "en" && e.text) {
      const m = e.text.match(/\+?(\d+)/);
      if (m) return T(/день/.test(e.text) ? "news.txt_hot_spd" : "news.txt_hot_day", { n: m[1] });
    }
    return e.text || "";
  }
  function news(q) {
    setHero(false, null);
    if (!NEWS) {
      fetch("/data/news.json").then(r => r.json()).then(j => { NEWS = j; }).catch(() => { NEWS = []; }).then(() => { if (parseRoute().parts[0] === "news") render(); });
      return `<div class="crumbs"><a href="${link([])}">${esc(T("list.home"))}</a> › ${esc(T("news.crumb"))}</div><div class="empty"><b>${esc(T("prof.loading"))}</b></div>`;
    }
    const type = ["new", "update", "hot"].includes(q.t) ? q.t : "";
    const label = { new: T("news.lbl_new"), update: T("news.lbl_update"), hot: T("news.lbl_hot") };
    const items = NEWS.filter(e => byId[e.mod] && (!type || e.type === type));
    const n = Math.max(30, +q.n || 30);
    const ago = d => { const h = (Date.now() - Date.parse(d)) / 36e5; return h < 1 ? T("news.just_now") : h < 24 ? TP("news.hours_ago", Math.floor(h)) : h < 48 ? T("news.yesterday") : date(d); };
    const tab = (v, lbl) => `<button class="${type === v ? "on" : ""}" data-go="${link(["news"], { t: v })}">${esc(lbl)}</button>`;
    return `<div class="crumbs"><a href="${link([])}">${esc(T("list.home"))}</a> › ${esc(T("news.crumb"))}</div>
      <div class="toolbar"><h1>${esc(T("news.h1"))}</h1><div class="seg">${tab("", T("news.all"))}${tab("new", T("news.new"))}${tab("update", T("news.update"))}${tab("hot", T("news.hot"))}</div></div>
      ${items.length ? `<div class="news">${items.slice(0, n).map(e => { const m = byId[e.mod]; const txt = newsText(e); return `<article class="news-it">
        <a class="news-img thumb${veiled(m) ? " nsfw" : ""}" href="${link(["mod", m.id])}">${cover(m)}${veiled(m) ? '<span class="veil">18+</span>' : ""}</a>
        <div class="news-b"><div class="news-m"><span class="nb ${e.type}">${esc(label[e.type])}</span><time datetime="${esc(e.date)}">${esc(ago(e.date))}</time><span>${esc(catName(m.category))}</span></div>
          <h3><a href="${link(["mod", m.id])}">${esc(m.title)}</a>${m.version ? ` <span class="ver">${esc(m.version)}</span>` : ""}</h3>
          <p>${esc(txt ? txt + ". " : "")}${esc(m.short.replace(/^Download\s+/i, ""))}</p>
          <div class="news-a"><button class="nbtn" data-dl="${m.id}">${I("download")} ${esc(T("dl.btn"))}</button><span>${esc(T("home.by"))} <b>${esc(m.author || "—")}</b> · ${I("download")} ${num(m.downloads)}</span></div></div></article>`; }).join("")}</div>
        ${items.length > n ? `<div class="pager"><a href="${link(["news"], { t: type, n: n + 30 })}">${esc(T("news.more"))}</a></div>` : ""}`
        : `<div class="empty"><b>${esc(T("news.empty_t"))}</b>${esc(T("news.empty_p"))}</div>`}`;
  }

  // ---------------- роутер ----------------
  // Страница, которую отдал сервер: её заголовок и вводный текст написаны под поиск, скрипт их не затирает
  const SERVED = (() => {
    const h = app.querySelector("h1"), p = h && h.nextElementSibling;
    return { path: parseRoute().parts.join("/"), title: h ? document.title : "", h1: h ? h.textContent : "", intro: p && p.tagName === "P" ? p.textContent : "" };
  })();
  function render() {
    const { parts, q } = parseRoute();
    const [r, a] = parts;
    let html;
    if (r === "mod") html = modPage(byId[a]);
    else if (r === "c") { setHero(false, a); html = listing(catName(a), MODS.filter(m => m.category === a), ["c", a], q); }
    else if (r === "all") { setHero(false, null); html = listing(T("list.all"), MODS, ["all"], q); }
    else if (r === "exclusive") { setHero(false, "vehicles"); html = listing(T("list.exclusive"), MODS.filter(m => m.exclusive), ["exclusive"], q); }
    else if (r === "author") { setHero(false, null); html = listing(T("list.author", { name: a || "" }), MODS.filter(m => m.author === a), ["author", a || ""], q); }
    else if (r === "search") {
      setHero(false, null); $("#q").value = a || "";
      html = listing(T("list.search", { q: a || "" }), searchMods(a || ""), ["search", a || ""], Object.assign({ sort: "top" }, q));
    }
    else if (r === "guide") html = guide();
    else if (r === "guides") html = app.innerHTML; // статический SEO-гайд уже в HTML, не перерисовываем
    else if (r === "library") html = library(q);
    else if (r === "news") html = news(q);
    else if (r === "profile") { setHero(false, null); html = window.VMProfile.page(); }
    else if (r === "upload" || r === "admin") { setHero(false, null); html = `<div class="crumbs"><a href="${link([])}">${esc(T("list.home"))}</a> › ${esc(T(r === "upload" ? "up.crumb" : "up.admin_crumb"))}</div><div id="profile"></div>`; }
    else html = home();
    if (r !== "search") $("#q").value = "";
    app.innerHTML = html;
    fillAds();
    if (r === "profile") window.VMProfile.mount();
    if (r === "upload" || r === "admin") window.VMUpload.mount(r);
    if (r === "mod" && byId[a]) document.title = T("meta.mod_title", { title: byId[a].title });
    else if (r === "c") document.title = T("meta.cat_title", { cat: catName(a) });
    else if (r === "news") document.title = T("meta.news_title");
    else if (r === "guide") document.title = T("meta.guide_title");
    else if (r === "exclusive") document.title = T("meta.excl_title");
    else if (r !== "guides") document.title = T("meta.title");
    if (SERVED.title && SERVED.path === parts.join("/")) {
      document.title = SERVED.title;
      const h = r === "c" && app.querySelector(".toolbar h1");
      if (h) {
        h.firstChild.textContent = SERVED.h1;
        if (SERVED.intro) { const p = document.createElement("p"); p.textContent = SERVED.intro; h.parentNode.after(p); }
      }
    }
    if (render.last !== r + a) window.scrollTo(0, 0);
    render.last = r + a;
  }

  // ---------------- шапка и подвал ----------------
  document.documentElement.lang = LANG;
  $("#lnkHome").href = link([]); $("#lnkHome").setAttribute("aria-label", T("nav.home_aria"));
  $("#q").placeholder = T("nav.search_ph"); $("#q").setAttribute("aria-label", T("nav.search_aria"));
  $("#searchBtn").setAttribute("aria-label", T("nav.search_btn")); $("#searchBtn").innerHTML = I("search");
  $("#lnkNews").href = link(["news"]); $("#lnkNews").innerHTML = I("news") + `<span class="t">${esc(T("nav.news"))}</span>`;
  $("#lnkGuide").href = link(["guide"]); $("#lnkGuide").innerHTML = I("book") + `<span class="t">${esc(T("nav.guide"))}</span>`;
  $("#lnkUp").href = link(["upload"]); $("#lnkUp").innerHTML = I("upload") + `<span class="t">${esc(T("nav.upload"))}</span>`;
  $("#lnkLib").href = link(["library"]); $("#lnkLib").innerHTML = I("folder") + `<span class="t">${esc(T("nav.library"))}</span> <span class="count" id="libN">0</span>`;
  $("#lnkProf").href = link(["profile"]);
  $("#langBtn").textContent = LANG === "ru" ? "EN" : "RU";
  $("#langBtn").setAttribute("aria-label", T("nav.lang_aria"));
  $("#langBtn").title = LANG === "ru" ? "Switch to English" : "Переключить на русский";
  $("#themeBtn").setAttribute("aria-label", T("nav.theme_aria"));
  $("#catIcons").setAttribute("aria-label", T("nav.cats_aria"));
  updateLibCount();
  const themeIcon = () => $("#themeBtn").innerHTML = I(document.documentElement.classList.contains("dark") ? "sun" : "moon");
  themeIcon();
  $("#catHeroTitle").innerHTML = `<h1 class="sr">${esc(T("hero.sr"))}</h1><p>${T("hero.sub", { count: MODS.length })}</p>`;
  $("#catIcons").innerHTML = CATS.map(c => `<a href="${link(["c", c.id])}" data-c="${c.id}"><span class="ci">${I(c.icon)}</span><span class="cl">${esc(c.name)}</span></a>`).join("");
  $("#footHome").href = link([]);
  $("#footAbout").textContent = T("foot.about");
  $("#footSecH").textContent = T("foot.sections");
  $("#footPickH").textContent = T("foot.picks");
  $("#footPickL").innerHTML = T("foot.picks_l").split("|").map((t, i) => `<a href="${link(["guides", GUIDE_SLUGS[LANG][i + 6]])}">${esc(t)}</a>`).join("<br>"); // порядок как в GUIDE_SLUGS с 7-го
  $("#footSecL").innerHTML = `<a href="${link(["guide"])}">${esc(T("foot.guide"))}</a><br><a href="${link(["guides", GUIDE_SLUGS[LANG][0]])}">${esc(T("foot.best"))}</a><br><a href="${link(["guides", GUIDE_SLUGS[LANG][1]])}">${esc(T("foot.howto"))}</a><br><a href="${link(["library"])}">${esc(T("foot.library"))}</a><br><a href="${link(["exclusive"])}">${esc(T("foot.exclusive"))}</a><br><a href="${link(["c", "loader"])}">${esc(T("foot.loaders"))}</a>`;
  $("#footSafeH").textContent = T("foot.safety");
  $("#footSafeP").textContent = T("foot.safety_txt");

  // ---------------- события ----------------
  $("#searchForm").addEventListener("submit", e => { e.preventDefault(); const v = $("#q").value.trim(); go(v ? link(["search", v]) : link([])); });
  $("#themeBtn").addEventListener("click", () => { const on = document.documentElement.classList.toggle("dark"); store.set("theme", on ? "dark" : "light"); localStorage.setItem("vm_theme", on ? "dark" : "light"); themeIcon(); });
  $("#langBtn").addEventListener("click", () => {
    const next = LANG === "ru" ? "en" : "ru";
    try { localStorage.setItem("vm_lang", next); } catch (e) {}
    location.href = switchLangUrl(next);
  });
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-dl],[data-go],[data-tab],[data-shot],[data-nav],[data-age],#viewer img");
    if (t) {
      if (t.dataset.age) { store.set("adult", true); render(); return; }
      if (t.closest(".nsfw-zone") && !adultOk()) return;
      if (t.dataset.dl) { e.preventDefault(); download(t.dataset.dl, t.dataset.file, t.dataset.url); return; }
      if (t.dataset.go) { go(t.dataset.go); return; }
      if (t.dataset.tab) { $$(".tabs button").forEach(b => b.classList.toggle("on", b === t)); $("#tab-desc").hidden = t.dataset.tab !== "desc"; $("#tab-inst").hidden = t.dataset.tab !== "inst"; return; }
      if (t.dataset.shot || t.dataset.nav) {
        const shots = $$(".strip img"); const v = $("#viewer");
        let i = t.dataset.shot != null ? +t.dataset.shot : (+v.dataset.i + +t.dataset.nav + shots.length) % shots.length;
        v.dataset.i = i; $("img", v).src = shots[i].dataset.full; shots.forEach((s, n) => s.classList.toggle("on", n === i)); e.stopPropagation(); return;
      }
      if (t.closest("#viewer")) { const lb = document.createElement("div"); lb.className = "lightbox"; lb.innerHTML = `<img src="${t.src}" alt="">`; lb.onclick = () => lb.remove(); document.body.appendChild(lb); return; }
    }
    // Перехват внутренних ссылок (History API)
    const a = e.target.closest("a[href]");
    if (!a || a.target || a.hasAttribute("download") || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    const href = a.getAttribute("href") || "";
    if (!href.startsWith("/") || href.startsWith("//") || href.startsWith("/api/") || href.startsWith("/files/") || /^(\/ru)?\/guides\//.test(href)) return;
    const otherLang = LANG === "ru" ? !/^\/ru(?:\/|$)/.test(href) : /^\/ru(?:\/|$)/.test(href);
    if (otherLang) return; // переход на другой язык — полная загрузка страницы
    e.preventDefault();
    go(href);
  });
  document.addEventListener("change", e => {
    const t = e.target;
    if (t.dataset.inst) { const i = inst(); t.checked ? i[t.dataset.inst] = true : delete i[t.dataset.inst]; store.set("inst", i); updateLibCount(); }
    if (t.hasAttribute("data-have")) { const { parts, q } = parseRoute(); go(link(parts.length ? parts : ["all"], Object.assign({}, q, { have: t.checked ? "1" : "", p: "" }))); }
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") $$(".lightbox").forEach(l => l.remove()); });
  window.addEventListener("popstate", render);
  render();
})();
