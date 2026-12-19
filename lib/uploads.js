// Загрузка модов посетителями: файл + фото + способ установки -> R2 (привязка UPLOADS) и D1 (таблица uploads).
// Каждый мод сначала на проверке: на сайт попадает только после одобрения модератором (ADMIN_EMAILS).
// Одобренные моды забирает GitHub Actions (tools/sync_uploads.py) и выкладывает как обычные файлы сайта —
// посетители качают их с CDN Cloudflare Pages, а не через эти функции (бесплатно и без лимита запросов).

export const CATEGORIES = ["loader", "trainer", "vehicles", "characters", "weapons", "gameplay", "scripts", "graphics", "tools", "saves", "sound", "maps", "misc"];
const FILE_EXT = /\.(zip|7z|rar|luau|asi)$/i;
const MAX_IMAGES = 6, MAX_IMAGE = 4 * 1024 * 1024;
const PER_HOUR = 3, MAX_PENDING = 10;

export const UPLOADS_SCHEMA = `CREATE TABLE IF NOT EXISTS uploads (
  id TEXT PRIMARY KEY, sub TEXT NOT NULL, nick TEXT NOT NULL,
  title TEXT NOT NULL, category TEXT NOT NULL, version TEXT, description TEXT NOT NULL, install TEXT NOT NULL,
  file_key TEXT NOT NULL, file_name TEXT NOT NULL, file_size INTEGER NOT NULL, file_sha256 TEXT,
  images TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', reason TEXT, created INTEGER NOT NULL, updated INTEGER NOT NULL)`;

const maxFile = env => (env.R2_PUBLIC_URL ? 50 : 24) * 1024 * 1024; // больше 24 МБ — только если у R2 есть публичный адрес

function isAdmin(env, user) {
  const list = String(env.ADMIN_EMAILS || "").toLowerCase().split(/[\s,;]+/).filter(Boolean);
  return !!(user && user.email && list.includes(user.email.toLowerCase()));
}
export { isAdmin };

// сравнение за постоянное время (секрет EXPORT_TOKEN)
function safeEq(a, b) {
  a = String(a); b = String(b);
  let d = a.length ^ b.length;
  for (let i = 0; i < Math.max(a.length, b.length); i++) d |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return d === 0;
}
// файлы пользователей никогда не исполняются в браузере: без угадывания типа, как вложение, в песочнице
const SAFE_HDR = { "x-content-type-options": "nosniff", "content-security-policy": "sandbox; default-src 'none'", "cross-origin-resource-policy": "same-origin" };
const keyOf = raw => { try { const k = decodeURIComponent(raw); return /^u\/[\w-]+\/[\w.\- ]+$/.test(k) ? k : ""; } catch (e) { return ""; } };

function bytesStart(buf, ...sig) { const b = new Uint8Array(buf, 0, Math.min(12, buf.byteLength)); return sig.every(([i, v]) => b[i] === v); }
function imageKind(buf) {
  if (bytesStart(buf, [0, 0x52], [1, 0x49], [2, 0x46], [3, 0x46], [8, 0x57], [9, 0x45], [10, 0x42], [11, 0x50])) return "webp";
  if (bytesStart(buf, [0, 0xff], [1, 0xd8], [2, 0xff])) return "jpeg";
  if (bytesStart(buf, [0, 0x89], [1, 0x50], [2, 0x4e], [3, 0x47])) return "png";
  return "";
}
function fileOk(name, buf) {
  if (/\.zip$/i.test(name)) return bytesStart(buf, [0, 0x50], [1, 0x4b]);
  if (/\.7z$/i.test(name)) return bytesStart(buf, [0, 0x37], [1, 0x7a], [2, 0xbc], [3, 0xaf]);
  if (/\.rar$/i.test(name)) return bytesStart(buf, [0, 0x52], [1, 0x61], [2, 0x72], [3, 0x21]);
  if (/\.asi$/i.test(name)) return bytesStart(buf, [0, 0x4d], [1, 0x5a]); // PE-файл (dll)
  if (/\.luau$/i.test(name)) return !new Uint8Array(buf).includes(0); // текст
  return false;
}
const safeName = n => String(n || "file").split(/[\\/]/).pop().replace(/[^\w.\- ]+/g, "_").replace(/\s+/g, " ").trim().slice(0, 80) || "file";
const clean = (s, max) => String(s || "").replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000b-\u001f]/g, "").trim().slice(0, max);
async function sha256(buf) { return [...new Uint8Array(await crypto.subtle.digest("SHA-256", buf))].map(b => b.toString(16).padStart(2, "0")).join(""); }
const row = (u, full) => {
  const o = { id: u.id, nick: u.nick, title: u.title, category: u.category, version: u.version || "", status: u.status, reason: u.reason || "",
    created: u.created, images: JSON.parse(u.images || "[]").length, fileName: u.file_name, fileSize: u.file_size };
  if (full) Object.assign(o, { description: u.description, install: u.install, imageKeys: JSON.parse(u.images || "[]"), fileKey: u.file_key, sha256: u.file_sha256 || "" });
  return o;
};

async function dispatch(env) {
  // сразу запустить публикацию (необязательно): GITHUB_DISPATCH_TOKEN + GITHUB_REPO = "логин/vice-mods"
  if (!env.GITHUB_DISPATCH_TOKEN || !env.GITHUB_REPO) return;
  await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/dispatches`, {
    method: "POST",
    headers: { authorization: "Bearer " + env.GITHUB_DISPATCH_TOKEN, accept: "application/vnd.github+json", "user-agent": "vice-mods", "content-type": "application/json" },
    body: JSON.stringify({ event_type: "upload-approved" }),
  }).catch(() => {});
}

export async function handleUploads({ route, request, env, url, me, json, waitUntil }) {
  const db = env.DB, bucket = env.UPLOADS;

  // ---------- выгрузка для GitHub Actions (секрет EXPORT_TOKEN) ----------
  if (route === "export" || route.startsWith("blob/")) {
    const auth = request.headers.get("authorization") || "";
    if (!env.EXPORT_TOKEN || !safeEq(auth, "Bearer " + env.EXPORT_TOKEN)) return json({ error: "forbidden" }, 403);
    if (route === "export") {
      // автор — по текущему нику: сменил ник — на сайте меняется у всех его модов (старый ник может занять другой)
      const { results } = await db.prepare("SELECT up.*, COALESCE(us.nick, up.nick) AS nick FROM uploads up LEFT JOIN users us ON us.sub = up.sub WHERE up.status = 'approved' ORDER BY up.created").all();
      return json({ mods: results.map(u => row(u, true)), r2: env.R2_PUBLIC_URL || "" });
    }
    const k = keyOf(route.slice(5));
    const obj = bucket && k && await bucket.get(k);
    return obj ? new Response(obj.body, { headers: { ...SAFE_HDR, "content-type": obj.httpMetadata?.contentType || "application/octet-stream", "content-disposition": "attachment" } }) : json({ error: "not found" }, 404);
  }

  if (!me) return json({ error: "Сначала войди", code: "auth_required" }, 401);
  if (!bucket) return json({ error: "Загрузка модов ещё не настроена", code: "uploads_not_configured" }, 503);

  if (route === "upload" && request.method === "POST") {
    if (!me.nick) return json({ error: "Сначала выбери ник в профиле", code: "nick_required" }, 400);
    const now = Date.now();
    const recent = await db.prepare("SELECT COUNT(*) n FROM uploads WHERE sub = ? AND created > ?").bind(me.sub, now - 3600e3).first();
    if (recent.n >= PER_HOUR) return json({ error: "Не больше " + PER_HOUR + " модов в час — попробуй позже", code: "rate_limit" }, 429);
    const pend = await db.prepare("SELECT COUNT(*) n FROM uploads WHERE sub = ? AND status = 'pending'").bind(me.sub).first();
    if (pend.n >= MAX_PENDING) return json({ error: "У тебя уже " + MAX_PENDING + " модов на проверке — дождись решения", code: "max_pending" }, 429);
    const len = +request.headers.get("content-length") || 0;
    if (!len) return json({ error: "Пустой запрос", code: "bad_form" }, 411);
    if (len > maxFile(env) + MAX_IMAGES * MAX_IMAGE + 200000) return json({ error: "Слишком большой запрос", code: "payload_too_large" }, 413);

    let form;
    try { form = await request.formData(); } catch (e) { return json({ error: "Не удалось прочитать форму", code: "bad_form" }, 400); }
    const title = clean(form.get("title"), 90), category = clean(form.get("category"), 20), version = clean(form.get("version"), 20).replace(/^v/i, "");
    const description = clean(form.get("description"), 5000), install = clean(form.get("install"), 3000);
    if (title.length < 3) return json({ error: "Название — минимум 3 символа", code: "title_short" }, 400);
    if (!CATEGORIES.includes(category)) return json({ error: "Выбери категорию", code: "bad_category" }, 400);
    if (description.length < 20) return json({ error: "Описание — минимум 20 символов", code: "desc_short" }, 400);
    if (install.length < 10) return json({ error: "Напиши, как установить мод", code: "install_short" }, 400);
    if (version && !/^[\w.\-]{1,20}$/.test(version)) return json({ error: "Версия: например 1.0 или 2.3.1", code: "bad_version" }, 400);
    if (form.get("rights") !== "1") return json({ error: "Подтверди, что ты автор или у тебя есть разрешение", code: "rights_required" }, 400);

    const file = form.get("file");
    if (!file || typeof file === "string") return json({ error: "Прикрепи файл мода", code: "file_required" }, 400);
    const fname = safeName(file.name);
    if (!FILE_EXT.test(fname)) return json({ error: "Файл: .zip, .7z, .rar, .luau или .asi", code: "bad_file_ext" }, 400);
    if (file.size > maxFile(env)) return json({ error: "Файл больше " + Math.round(maxFile(env) / 1048576) + " МБ", code: "file_too_large" }, 413);
    const fbuf = await file.arrayBuffer();
    if (!fileOk(fname, fbuf)) return json({ error: "Файл повреждён или не совпадает с расширением", code: "bad_file_content" }, 400);

    const imgs = form.getAll("images").filter(f => f && typeof f !== "string").slice(0, MAX_IMAGES);
    if (!imgs.length) return json({ error: "Добавь хотя бы одно фото", code: "image_required" }, 400);
    const ibufs = [];
    for (const f of imgs) {
      if (f.size > MAX_IMAGE) return json({ error: "Фото больше 4 МБ", code: "image_too_large" }, 413);
      const b = await f.arrayBuffer();
      const kind = imageKind(b);
      if (!kind) return json({ error: "Фото: только JPG, PNG или WebP", code: "bad_image_type" }, 400);
      ibufs.push([b, kind]);
    }

    const id = now.toString(36) + crypto.getRandomValues(new Uint32Array(1))[0].toString(36);
    const fileKey = `u/${id}/${fname}`;
    await bucket.put(fileKey, fbuf, { httpMetadata: { contentType: "application/octet-stream", contentDisposition: `attachment; filename="${fname}"` } });
    const keys = [];
    for (let i = 0; i < ibufs.length; i++) {
      const [b, kind] = ibufs[i];
      const k = `u/${id}/img${i + 1}.${kind === "jpeg" ? "jpg" : kind}`;
      await bucket.put(k, b, { httpMetadata: { contentType: "image/" + kind } });
      keys.push(k);
    }
    await db.prepare(`INSERT INTO uploads (id, sub, nick, title, category, version, description, install, file_key, file_name, file_size, file_sha256, images, status, created, updated)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)`)
      .bind(id, me.sub, me.nick, title, category, version, description, install, fileKey, fname, fbuf.byteLength, await sha256(fbuf), JSON.stringify(keys), now, now).run();
    return json({ ok: true, id });
  }

  if (route === "my-uploads" && request.method === "GET") {
    const { results } = await db.prepare("SELECT * FROM uploads WHERE sub = ? ORDER BY created DESC LIMIT 50").bind(me.sub).all();
    return json({ uploads: results.map(u => row(u)) });
  }

  // ---------- модерация ----------
  if (route.startsWith("admin/")) {
    if (!isAdmin(env, me)) return json({ error: "Только для модераторов", code: "admin_only" }, 403);
    if (route === "admin/uploads") {
      const status = ["pending", "approved", "rejected"].includes(url.searchParams.get("status")) ? url.searchParams.get("status") : "pending";
      const { results } = await db.prepare("SELECT * FROM uploads WHERE status = ? ORDER BY created DESC LIMIT 100").bind(status).all();
      return json({ uploads: results.map(u => row(u, true)) });
    }
    if (route.startsWith("admin/blob/")) {
      const key = keyOf(route.slice(11));
      const obj = key && await bucket.get(key);
      if (!obj) return json({ error: "not found" }, 404);
      const h = new Headers(); obj.writeHttpMetadata(h); h.set("cache-control", "private, no-store");
      for (const [n, v] of Object.entries(SAFE_HDR)) h.set(n, v);
      if (!/^image\//.test(h.get("content-type") || "")) h.set("content-disposition", "attachment");
      return new Response(obj.body, { headers: h });
    }
    if (route === "admin/review" && request.method === "POST") {
      const b = await request.json().catch(() => ({}));
      const u = await db.prepare("SELECT * FROM uploads WHERE id = ?").bind(String(b.id || "")).first();
      if (!u) return json({ error: "Мод не найден", code: "not_found" }, 404);
      if (b.action === "delete") {
        await bucket.delete([u.file_key, ...JSON.parse(u.images || "[]")]);
        await db.prepare("DELETE FROM uploads WHERE id = ?").bind(u.id).run();
        if (u.status === "approved") waitUntil(dispatch(env));
        return json({ ok: true });
      }
      const status = b.action === "approve" ? "approved" : b.action === "reject" ? "rejected" : "";
      if (!status) return json({ error: "bad action", code: "bad_action" }, 400);
      await db.prepare("UPDATE uploads SET status = ?, reason = ?, updated = ? WHERE id = ?").bind(status, clean(b.reason, 300), Date.now(), u.id).run();
      waitUntil(dispatch(env));
      return json({ ok: true });
    }
  }
  return null;
}
