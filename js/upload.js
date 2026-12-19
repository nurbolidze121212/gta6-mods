// «Загрузить мод» и «Модерация». Сервер — lib/uploads.js. Фото сжимаются прямо в браузере (WebP до 1600 px),
// чтобы на сайте все снимки были одного качества и не тяжёлые.
(function () {
  "use strict";
  const P = () => window.VMProfile;
  const T = (k, v) => window.t ? window.t(k, v) : k;
  const TE = (j, fb) => window.tErr ? window.tErr(j, fb) : (j && j.error) || fb;
  const lnk = parts => window.vmLink ? window.vmLink(parts) : (window.VM_LANG === "ru" ? "/ru/" : "/") + (parts.length ? parts.join("/") + "/" : "");
  const I = n => window.icon(n);
  const esc = s => P().esc(s);
  const CATS = (window.CATEGORIES || []).filter(c => c.id);
  const mb = n => (n / 1048576).toFixed(n < 10485760 ? 1 : 0) + (window.VM_LANG === "ru" ? " МБ" : " MB");

  async function toWebp(file) {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, 1600 / bmp.width);
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * scale); c.height = Math.round(bmp.height * scale);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    const blob = await new Promise(r => c.toBlob(r, "image/webp", 0.86));
    if (!blob || blob.type !== "image/webp") throw new Error(T("up.err_webp"));
    return { blob, url: URL.createObjectURL(blob), w: c.width, h: c.height };
  }

  function gate(el, needKey) {
    const s = P().state;
    if (!s.loaded) { el.innerHTML = `<div class="empty"><b>${esc(T("prof.loading"))}</b></div>`; return false; }
    if (!s.enabled || !s.uploads) { el.innerHTML = `<div class="empty"><b>${esc(T("up.soon_t"))}</b>${esc(T("up.soon_p"))}</div>`; return false; }
    if (!s.user) { el.innerHTML = `<div class="empty"><b>${esc(T(needKey))}</b>${esc(T("up.need_login_p"))}<br><a class="btn" href="${lnk(["profile"])}">${esc(T("nav.login"))}</a></div>`; return false; }
    if (!s.user.nick && needKey !== "up.need_login_adm") { el.innerHTML = `<div class="empty"><b>${esc(T("up.need_nick_t"))}</b>${esc(T("up.need_nick_p"))}<br><a class="btn" href="${lnk(["profile"])}">${esc(T("up.need_nick_btn"))}</a></div>`; return false; }
    return true;
  }

  // ---------- загрузка ----------
  function uploadView(el) {
    if (!gate(el, "up.need_login_up")) return;
    const max = P().state.maxMB;
    el.innerHTML = `<form class="up box" id="upForm" novalidate>
      <h2>${esc(T("up.h2"))}</h2>
      <p class="mut">${T("up.sub", { nick: esc(P().state.user.nick) })}</p>
      <label>${esc(T("up.title"))} <i>*</i><input name="title" maxlength="90" required placeholder="${esc(T("up.title_ph"))}"></label>
      <div class="up-row">
        <label>${esc(T("up.cat"))} <i>*</i><select name="category" required><option value="">${esc(T("up.cat_pick"))}</option>${CATS.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></label>
        <label>${esc(T("up.ver"))}<input name="version" maxlength="20" placeholder="1.0"></label>
      </div>
      <label>${esc(T("up.desc"))} <i>*</i><textarea name="description" rows="6" maxlength="5000" required placeholder="${esc(T("up.desc_ph"))}"></textarea></label>
      <label>${esc(T("up.inst"))} <i>*</i><textarea name="install" rows="5" maxlength="3000" required placeholder="${esc(T("up.inst_ph"))}"></textarea></label>
      <div class="up-lbl">${esc(T("up.shots"))} <i>*</i> <span class="mut">${esc(T("up.shots_hint"))}</span></div>
      <div class="up-shots" id="shots"><label class="up-add">${I("download")}<span>${esc(T("up.add_shot"))}</span><input type="file" accept="image/jpeg,image/png,image/webp" multiple hidden id="imgIn"></label></div>
      <div class="up-lbl">${esc(T("up.file"))} <i>*</i> <span class="mut">${esc(T("up.file_hint", { max }))}</span></div>
      <label class="up-file" id="fileBox"><input type="file" accept=".zip,.7z,.rar,.luau,.asi" hidden id="fileIn"><span id="fileTxt">${I("file")} ${esc(T("up.pick_file"))}</span></label>
      <label class="chk"><input type="checkbox" name="rights" value="1"> ${esc(T("up.rights"))}</label>
      <div class="up-prog" id="prog" hidden><div id="progBar"></div></div>
      <p class="err" id="upErr"></p>
      <button class="dl-btn up-send" type="submit">${I("download")} ${esc(T("up.submit"))}</button>
    </form>`;
    const shots = [], form = el.querySelector("#upForm"), err = el.querySelector("#upErr");
    let file = null;
    const drawShots = () => {
      el.querySelectorAll(".up-shot").forEach(x => x.remove());
      el.querySelector(".up-add").insertAdjacentHTML("beforebegin", shots.map((s, i) => `<div class="up-shot"><img src="${s.url}" alt="">${i ? "" : `<span class="cov">${esc(T("up.cover"))}</span>`}${s.w < 1280 ? `<span class="lowres" title="${esc(T("up.lowres_t"))}">${esc(T("up.lowres"))}</span>` : ""}<button type="button" data-rm="${i}" aria-label="${esc(T("up.rm_shot"))}">×</button></div>`).join(""));
      el.querySelector(".up-add").hidden = shots.length >= 6;
    };
    el.querySelector("#imgIn").addEventListener("change", async e => {
      err.textContent = "";
      for (const f of [...e.target.files].slice(0, 6 - shots.length)) {
        try { shots.push(await toWebp(f)); } catch (x) { err.textContent = T("up.err_img", { name: f.name }); }
      }
      e.target.value = ""; drawShots();
    });
    el.querySelector("#shots").addEventListener("click", e => { const b = e.target.closest("[data-rm]"); if (b) { shots.splice(+b.dataset.rm, 1); drawShots(); } });
    el.querySelector("#fileIn").addEventListener("change", e => {
      file = e.target.files[0] || null; err.textContent = "";
      if (file && file.size > max * 1048576) { err.textContent = T("up.err_size", { size: mb(file.size), max }); file = null; }
      el.querySelector("#fileTxt").innerHTML = file ? `${I("check")} ${esc(file.name)} · ${mb(file.size)}` : `${I("file")} ${esc(T("up.pick_file"))}`;
      el.querySelector("#fileBox").classList.toggle("on", !!file);
    });
    form.addEventListener("submit", e => {
      e.preventDefault(); err.textContent = "";
      const fd = new FormData(form);
      const need = [["title", "up.err_need_title"], ["category", "up.err_need_cat"], ["description", "up.err_need_desc"], ["install", "up.err_need_inst"]].find(([k]) => !String(fd.get(k) || "").trim());
      if (need) return err.textContent = T(need[1]);
      if (!shots.length) return err.textContent = T("up.err_need_shot");
      if (!file) return err.textContent = T("up.err_need_file");
      if (fd.get("rights") !== "1") return err.textContent = T("up.err_rights");
      shots.forEach((s, i) => fd.append("images", s.blob, "img" + (i + 1) + ".webp"));
      fd.append("file", file, file.name);
      const btn = form.querySelector(".up-send"), prog = el.querySelector("#prog"), bar = el.querySelector("#progBar");
      btn.disabled = true; prog.hidden = false;
      const x = new XMLHttpRequest();
      x.open("POST", "/api/upload"); x.withCredentials = true;
      x.upload.onprogress = ev => { if (ev.lengthComputable) bar.style.width = (ev.loaded / ev.total * 100) + "%"; };
      x.onload = () => {
        let j = {}; try { j = JSON.parse(x.responseText); } catch (z) {}
        if (x.status === 200 && j.ok) {
          el.innerHTML = `<div class="empty"><b>${esc(T("up.sent_t"))}</b>${esc(T("up.sent_p"))}<br><a class="btn" href="${lnk(["profile"])}">${esc(T("nav.profile_title"))}</a></div>`;
        } else { err.textContent = TE(j, T("up.err_http", { status: x.status })); btn.disabled = false; prog.hidden = true; }
      };
      x.onerror = () => { err.textContent = T("up.err_net"); btn.disabled = false; prog.hidden = true; };
      x.send(fd);
    });
  }

  // ---------- модерация ----------
  function adminView(el, status) {
    const s = P().state;
    if (!gate(el, "up.need_login_adm")) return;
    if (!s.user.admin) { el.innerHTML = `<div class="empty"><b>${esc(T("adm.only"))}</b></div>`; return; }
    status = status || "pending";
    const tab = (v, t) => `<button class="${status === v ? "on" : ""}" data-st="${v}">${esc(t)}</button>`;
    el.innerHTML = `<div class="toolbar"><h1>${esc(T("adm.h1"))}</h1><div class="seg">${tab("pending", T("adm.pending"))}${tab("approved", T("adm.approved"))}${tab("rejected", T("adm.rejected"))}</div></div><div id="adm" class="mut">${esc(T("prof.loading"))}</div>`;
    el.querySelectorAll("[data-st]").forEach(b => b.onclick = () => adminView(el, b.dataset.st));
    const blob = k => "/api/admin/blob/" + encodeURIComponent(k);
    P().api("admin/uploads?status=" + status).then(r => {
      const box = el.querySelector("#adm");
      if (!r.uploads.length) return box.innerHTML = `<div class="empty"><b>${esc(T("adm.empty"))}</b></div>`;
      box.innerHTML = r.uploads.map(u => `<div class="box adm" data-id="${u.id}">
        <div class="adm-shots">${u.imageKeys.map(k => `<a href="${blob(k)}" target="_blank" rel="noopener noreferrer"><img src="${blob(k)}" alt="" loading="lazy"></a>`).join("")}</div>
        <div class="adm-b"><h3>${esc(u.title)} ${u.version ? `<span class="ver">${esc(u.version)}</span>` : ""}</h3>
          <p class="mut">${esc(u.nick)} · ${esc((CATS.find(c => c.id === u.category) || {}).name || u.category)} · ${new Date(u.created).toLocaleString(window.VM_LANG === "ru" ? "ru-RU" : "en-US")}</p>
          <div class="adm-txt">${esc(u.description).replace(/\n/g, "<br>")}</div>
          <b>${esc(T("adm.inst"))}</b><ol class="adm-inst">${u.install.split("\n").filter(Boolean).map(l => `<li>${esc(l)}</li>`).join("")}</ol>
          <p><a class="linkish" style="color:var(--link)" href="${blob(u.fileKey)}">${I("download")} ${esc(u.fileName)} · ${mb(u.fileSize)}</a>
            <a class="linkish" style="margin-left:12px" target="_blank" rel="noopener noreferrer" href="https://www.virustotal.com/gui/file/${esc(u.sha256)}">${esc(T("adm.vt"))} ${I("external")}</a></p>
          ${u.reason ? `<p class="mut">${esc(T("adm.reason", { r: u.reason }))}</p>` : ""}
          <div class="adm-act">${status !== "approved" ? `<button class="nick-save" data-act="approve">${esc(T("adm.approve"))}</button>` : ""}
            ${status !== "rejected" ? `<button class="adm-rej" data-act="reject">${esc(T("adm.reject"))}</button>` : ""}
            <button class="linkish" data-act="delete">${esc(T("adm.delete"))}</button></div></div></div>`).join("");
      box.onclick = async e => {
        const b = e.target.closest("[data-act]"); if (!b) return;
        const id = b.closest("[data-id]").dataset.id, act = b.dataset.act;
        let reason = "";
        if (act === "reject" && (reason = prompt(T("adm.reject_prompt"), "")) === null) return;
        if (act === "delete" && !confirm(T("adm.del_confirm"))) return;
        b.disabled = true;
        try { await P().api("admin/review", { id, action: act, reason }); b.closest("[data-id]").remove(); P().toast(act === "approve" ? T("adm.approved_toast") : T("adm.done_toast")); }
        catch (x) { alert(x.message); b.disabled = false; }
      };
    }).catch(x => { el.querySelector("#adm").textContent = x.message; });
  }

  function mount(kind) {
    const el = document.getElementById("profile"); if (!el) return;
    const run = () => el.isConnected && (kind === "admin" ? adminView(el) : uploadView(el));
    run(); if (!P().state.loaded) P().ensure().then(run);
  }
  window.VMUpload = { mount };
})();
