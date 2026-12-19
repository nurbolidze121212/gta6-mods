// Профиль: вход через Google и уникальный ник. Сервер — functions/api/[[path]].js (Cloudflare Pages Functions + D1).
(function () {
  "use strict";
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const I = n => window.icon(n);
  const T = (k, v) => window.t ? window.t(k, v) : k;
  const TE = (j, fb) => window.tErr ? window.tErr(j, fb) : (j && j.error) || fb;
  const lnk = parts => window.vmLink ? window.vmLink(parts) : (window.VM_LANG === "ru" ? "/ru/" : "/") + (parts.length ? parts.join("/") + "/" : "");
  let state = { loaded: false, enabled: false, clientId: "", user: null };

  async function api(path, body) {
    const r = await fetch("/api/" + path, body ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), credentials: "same-origin" } : { credentials: "same-origin" });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(TE(j, T("up.err_http", { status: r.status })));
    return j;
  }

  // Обычный посетитель не делает ни одного запроса к серверу (бесплатный лимит функций — 100 тыс. в день):
  // /api/me спрашиваем только у тех, кто уже входил (метка vm_auth), и на страницах профиля/загрузки.
  const hint = { get: () => { try { return localStorage.getItem("vm_auth") === "1"; } catch (e) { return false; } },
    set: on => { try { on ? localStorage.setItem("vm_auth", "1") : localStorage.removeItem("vm_auth"); } catch (e) {} } };
  let full = null;
  async function load() {
    try {
      const c = await api("config");
      Object.assign(state, { enabled: c.enabled, clientId: c.clientId, uploads: c.uploads, maxMB: c.maxMB || 24 });
      if (c.enabled && hint.get()) { state.user = (await api("me")).user; hint.set(!!state.user); }
    } catch (e) { state.enabled = false; } // сайт открыт без сервера (с диска или python http.server)
    state.loaded = true;
    header();
  }
  const ensure = () => full || (full = load());

  const avatar = (u, cls) => u && /^https:\/\//i.test(u.picture || "")
    ? `<img class="${cls}" src="${esc(u.picture)}" alt="" referrerpolicy="no-referrer">`
    : `<span class="${cls}">${esc(((u && (u.nick || u.name)) || "?").trim()[0].toUpperCase())}</span>`;

  function header() {
    const a = document.getElementById("lnkProf"); if (!a) return;
    const u = state.user;
    a.innerHTML = u ? `${avatar(u, "pava")}<span class="t">${esc(u.nick || T("nav.profile"))}</span>` : `${I("user")}<span class="t">${esc(T("nav.login"))}</span>`;
    a.title = u ? T("nav.profile_title") : T("nav.login_title");
  }

  function loadGis() {
    return new Promise((ok, fail) => {
      if (window.google && google.accounts) return ok();
      const s = document.createElement("script");
      s.src = "https://accounts.google.com/gsi/client"; s.async = true; s.onload = ok; s.onerror = () => fail(new Error(T("prof.gis_err")));
      document.head.appendChild(s);
    });
  }

  // ---------- страница ----------
  function view(el) {
    const u = state.user;
    if (!state.loaded) return el.innerHTML = `<div class="empty"><b>${esc(T("prof.loading"))}</b></div>`;
    if (!state.enabled) return el.innerHTML = `<div class="empty"><b>${esc(T("prof.disabled_t"))}</b>${esc(T("prof.disabled_p"))}</div>`;
    if (!u) {
      el.innerHTML = `<div class="prof-card box"><div class="prof-hero">${I("user")}</div>
        <h2>${esc(T("prof.signin_h"))}</h2>
        <p class="mut">${esc(T("prof.signin_p"))}</p>
        <div id="gbtn" class="gbtn"></div><p class="err" id="perr"></p></div>`;
      loadGis().then(() => {
        google.accounts.id.initialize({ client_id: state.clientId, callback: r => login(r.credential, el), ux_mode: "popup" });
        google.accounts.id.renderButton(document.getElementById("gbtn"), { theme: "filled_black", size: "large", shape: "pill", text: "signin_with", locale: window.VM_LANG === "ru" ? "ru" : "en" });
      }).catch(e => { document.getElementById("perr").textContent = e.message; });
      return;
    }
    const lib = (window.VM_LIBRARY_COUNT && window.VM_LIBRARY_COUNT()) || 0;
    el.innerHTML = `<div class="prof-card box">
        <div class="prof-top">${avatar(u, "prof-ava")}<div><h2>${u.nick ? esc(u.nick) : esc(T("prof.pick_nick"))}</h2><p class="mut">${esc(u.name)}</p></div></div>
        <form id="nickForm" class="nick-form" autocomplete="off">
          <label for="nickIn">${esc(u.nick ? T("prof.change_nick") : T("prof.your_nick"))}</label>
          <div class="nick-row"><input id="nickIn" maxlength="20" value="${esc(u.nick)}" placeholder="${esc(T("prof.nick_ph"))}" spellcheck="false">
            <button type="submit" class="nick-save">${esc(u.nick ? T("prof.save") : T("prof.claim"))}</button></div>
          <p class="nick-hint" id="nickHint">${esc(T("prof.nick_rules"))}</p>
        </form>
        ${state.uploads ? `<div class="my-up"><div class="my-up-h"><b>${esc(T("prof.my_mods"))}</b><a class="nick-save up-btn" href="${lnk(["upload"])}">${esc(T("prof.upload_btn"))}</a></div><div id="myUploads" class="mut">${esc(T("prof.loading"))}</div></div>` : ""}
        <div class="prof-links"><a href="${lnk(["library"])}">${I("folder")} ${esc(T("prof.library"))} <span class="count">${lib}</span></a>
          ${u.admin ? `<a href="${lnk(["admin"])}">${I("shield")} ${esc(T("prof.admin"))}</a>` : ""}
          <button type="button" class="linkish" id="logout">${esc(T("prof.logout"))}</button></div>
      </div>`;
    if (state.uploads) api("my-uploads").then(r => {
      const box = document.getElementById("myUploads"); if (!box) return;
      const st = { pending: T("prof.st_pending"), approved: T("prof.st_approved"), rejected: T("prof.st_rejected") };
      box.innerHTML = r.uploads.length ? r.uploads.map(x => `<div class="my-up-row"><span>${esc(x.title)}${x.version ? " " + esc(x.version) : ""}</span>
        <span class="st ${x.status}">${esc(st[x.status] || x.status)}${x.reason ? ": " + esc(x.reason) : ""}</span></div>`).join("") : esc(T("prof.no_uploads"));
    }).catch(() => {});
    const inp = document.getElementById("nickIn"), hint = document.getElementById("nickHint"), btn = el.querySelector(".nick-save");
    let t, seq = 0;
    const setHint = (txt, cls) => { hint.textContent = txt; hint.className = "nick-hint " + (cls || ""); };
    inp.addEventListener("input", () => {
      clearTimeout(t); const v = inp.value.trim(), my = ++seq;
      if (v === u.nick) return setHint(T("prof.nick_cur"));
      if (!v) return setHint(T("prof.nick_rules"));
      t = setTimeout(async () => {
        try { const c = await api("nick-check?nick=" + encodeURIComponent(v)); if (my === seq) setHint(c.ok ? T("prof.nick_free") : TE(c, c.reason), c.ok ? "ok" : "bad"); } catch (e) {}
      }, 300);
    });
    document.getElementById("nickForm").addEventListener("submit", async e => {
      e.preventDefault(); const v = inp.value.trim();
      if (v === u.nick) return;
      btn.disabled = true;
      try { state.user = (await api("nick", { nick: v })).user; header(); view(el); toast(T("prof.nick_saved", { nick: esc(state.user.nick) })); }
      catch (err) { setHint(err.message, "bad"); btn.disabled = false; }
    });
    document.getElementById("logout").addEventListener("click", async () => {
      try { await api("logout", {}); } catch (e) {}
      state.user = null; hint.set(false); header(); view(el);
      if (window.google && google.accounts) google.accounts.id.disableAutoSelect();
    });
    if (!u.nick) inp.focus();
  }

  async function login(credential, el) {
    try { state.user = (await api("login", { credential })).user; hint.set(true); header(); view(el); }
    catch (e) { const p = document.getElementById("perr"); if (p) p.textContent = e.message; }
  }

  function toast(html) {
    const t = document.getElementById("toast"); if (!t) return;
    t.innerHTML = html; t.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("on"), 3500);
  }

  window.VMProfile = {
    page() { return `<div class="crumbs"><a href="${lnk([])}">${esc(T("list.home"))}</a> › ${esc(T("prof.crumb"))}</div><div id="profile"></div>`; },
    mount() { const el = document.getElementById("profile"); if (!el) return; view(el); if (!state.loaded) ensure().then(() => el.isConnected && view(el)); },
    state, api, ensure, esc, toast, avatar,
    _devLogin: location.hostname === "localhost" || location.hostname === "127.0.0.1" ? async name => { state.user = (await api("login", { dev: name })).user; hint.set(true); header(); window.dispatchEvent(new PopStateEvent("popstate")); } : undefined
  };
  if (hint.get()) ensure(); else header();
})();
