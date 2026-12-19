// Профили VICE MODS: вход через Google, уникальные ники.
// Cloudflare Pages Functions + база D1 (привязка DB) + переменная GOOGLE_CLIENT_ID.
// Настройка — PROFILES.md. Таблицы создаются сами при первом запросе.
//
// GET  /api/config          -> { enabled, clientId }
// GET  /api/me              -> { user: { nick, name, picture } | null }
// GET  /api/nick-check?nick -> { ok, reason }
// POST /api/login  {credential}  — ID-токен Google из кнопки «Войти через Google»
// POST /api/nick   {nick}        — выбрать / сменить ник (старый ник освобождается)
// POST /api/logout
// загрузка модов и модерация — lib/uploads.js

import { handleUploads, isAdmin, UPLOADS_SCHEMA } from "../../lib/uploads.js";

const SESSION_DAYS = 180;
const COOKIE = "vm_s";
const RESERVED = new Set(["admin", "administrator", "moderator", "mod", "support", "vicemods", "vice", "rockstar",
  "rockstargames", "taketwo", "system", "root", "null", "undefined", "api", "profile", "official", "staff", "owner"]);
// похожие кириллические буквы приравниваются к латинским, чтобы нельзя было занять «копию» чужого ника
const LOOKALIKE = { "а": "a", "в": "b", "е": "e", "ё": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c",
  "т": "t", "у": "y", "х": "x", "і": "i", "ї": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "0": "o", "1": "l" };

const json = (data, status = 200, headers = {}) =>
  new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...headers } });

export function nickKey(nick) {
  return [...nick.normalize("NFKC").toLowerCase()].map(c => LOOKALIKE[c] || c).join("").replace(/[_.\-]/g, "");
}

export function checkNick(nick) {
  nick = String(nick || "").normalize("NFKC").trim();
  if (nick.length < 3) return { ok: false, code: "nick_short", reason: "Минимум 3 символа" };
  if (nick.length > 20) return { ok: false, code: "nick_long", reason: "Максимум 20 символов" };
  if (!/^[\p{L}\p{N}_.\-]+$/u.test(nick)) return { ok: false, code: "nick_chars", reason: "Только буквы, цифры и _ . -" };
  if (/^[_.\-]|[_.\-]$/.test(nick)) return { ok: false, code: "nick_edge", reason: "Не начинай и не заканчивай знаком _ . -" };
  if (/[_.\-]{2}/.test(nick)) return { ok: false, code: "nick_repeat", reason: "Два знака _ . - подряд нельзя" };
  const key = nickKey(nick);
  if (key.length < 3) return { ok: false, code: "nick_key_short", reason: "Минимум 3 буквы или цифры" };
  if (RESERVED.has(key)) return { ok: false, code: "nick_reserved", reason: "Этот ник зарезервирован" };
  return { ok: true, nick, key };
}

let schemaReady = false;
async function schema(db) {
  if (schemaReady) return;
  await db.batch([
    db.prepare(`CREATE TABLE IF NOT EXISTS users (
      sub TEXT PRIMARY KEY, email TEXT, name TEXT, picture TEXT,
      nick TEXT, nick_key TEXT UNIQUE, created INTEGER NOT NULL, updated INTEGER NOT NULL)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS sessions (
      token TEXT PRIMARY KEY, sub TEXT NOT NULL, expires INTEGER NOT NULL)`),
    db.prepare(`CREATE INDEX IF NOT EXISTS sessions_sub ON sessions(sub)`),
    db.prepare(UPLOADS_SCHEMA),
    db.prepare(`CREATE INDEX IF NOT EXISTS uploads_status ON uploads(status, created)`),
    db.prepare(`CREATE INDEX IF NOT EXISTS uploads_sub ON uploads(sub, created)`),
  ]);
  schemaReady = true;
}

// ---------- проверка ID-токена Google (RS256, ключи Google) ----------
const b64u = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")), c => c.charCodeAt(0));
let certs = { keys: [], until: 0 };
async function googleKeys() {
  if (Date.now() < certs.until) return certs.keys;
  const r = await fetch("https://www.googleapis.com/oauth2/v3/certs");
  if (!r.ok) throw new Error("certs " + r.status);
  const age = +(/max-age=(\d+)/.exec(r.headers.get("cache-control") || "") || [])[1] || 3600;
  certs = { keys: (await r.json()).keys, until: Date.now() + age * 1000 };
  return certs.keys;
}
async function verifyGoogle(token, clientId) {
  const [h, p, sig] = String(token || "").split(".");
  if (!h || !p || !sig) throw new Error("bad token");
  const header = JSON.parse(new TextDecoder().decode(b64u(h)));
  const jwk = (await googleKeys()).find(k => k.kid === header.kid);
  if (!jwk || header.alg !== "RS256") throw new Error("unknown key");
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64u(sig), new TextEncoder().encode(h + "." + p));
  if (!ok) throw new Error("bad signature");
  const claims = JSON.parse(new TextDecoder().decode(b64u(p)));
  if (!["accounts.google.com", "https://accounts.google.com"].includes(claims.iss)) throw new Error("bad iss");
  if (claims.aud !== clientId) throw new Error("bad aud");
  if (claims.exp * 1000 < Date.now()) throw new Error("expired");
  return claims;
}

// ---------- сессии ----------
function cookieOf(request) {
  const m = new RegExp("(?:^|;\\s*)" + COOKIE + "=([A-Za-z0-9_-]+)").exec(request.headers.get("cookie") || "");
  return m ? m[1] : "";
}
const setCookie = (token, maxAge) => `${COOKIE}=${token}; Path=/api; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`;

async function currentUser(db, request) {
  const token = cookieOf(request);
  if (!token) return null;
  return db.prepare("SELECT u.* FROM sessions s JOIN users u ON u.sub = s.sub WHERE s.token = ? AND s.expires > ?")
    .bind(token, Date.now()).first();
}
const publicUser = (u, env) => u ? { nick: u.nick || "", name: u.name || "", picture: /^https:\/\//i.test(u.picture || "") ? u.picture : "", admin: isAdmin(env || {}, u) || undefined } : null;

// ---------- маршруты ----------
export async function onRequest({ request, env, params, waitUntil }) {
  const route = [].concat(params.path || []).join("/");
  const url = new URL(request.url);
  const enabled = !!(env.DB && env.GOOGLE_CLIENT_ID);
  if (route === "config") return json({ enabled, clientId: env.GOOGLE_CLIENT_ID || "", uploads: !!env.UPLOADS, maxMB: env.R2_PUBLIC_URL ? 50 : 24 });
  if (!env.DB) return json({ error: "Профили ещё не настроены", code: "not_configured" }, 503);
  await schema(env.DB);

  if (request.method === "POST") {
    // защита от отправки формы с чужого сайта
    const origin = request.headers.get("origin");
    let oh = ""; try { oh = origin ? new URL(origin).host : url.host; } catch (e) { oh = "bad"; } // Origin: null и т.п. — отказ, а не 500
    const sfs = request.headers.get("sec-fetch-site");
    if (oh !== url.host || (sfs && !["same-origin", "none"].includes(sfs))) return json({ error: "forbidden", code: "forbidden" }, 403);
  }

  if (route === "me" && request.method === "GET") return json({ user: publicUser(await currentUser(env.DB, request), env) });

  if (/^(upload|my-uploads|admin\/|export$|blob\/)/.test(route)) {
    const me = route === "export" || route.startsWith("blob/") ? null : await currentUser(env.DB, request);
    const r = await handleUploads({ route, request, env, url, me, json, waitUntil });
    if (r) return r;
  }

  if (route === "nick-check" && request.method === "GET") {
    const c = checkNick(url.searchParams.get("nick"));
    if (!c.ok) return json(c);
    const me = await currentUser(env.DB, request);
    const taken = await env.DB.prepare("SELECT sub FROM users WHERE nick_key = ?").bind(c.key).first();
    return json(taken && (!me || taken.sub !== me.sub) ? { ok: false, code: "nick_taken", reason: "Ник уже занят" } : { ok: true });
  }

  if (route === "login" && request.method === "POST") {
    const body = await request.json().catch(() => ({}));
    let claims;
    const local = ["localhost", "127.0.0.1"].includes(url.hostname);
    if (env.DEV_LOGIN === "1" && local && body.dev) {
      claims = { dev: 1, sub: "dev-" + String(body.dev).slice(0, 40), email: String(body.dev).slice(0, 40) + "@dev.local", name: "Тест " + body.dev, picture: "" }; // только локальная проверка (wrangler pages dev)
    } else {
      if (!env.GOOGLE_CLIENT_ID) return json({ error: "Вход через Google ещё не настроен", code: "google_not_configured" }, 503);
      try { claims = await verifyGoogle(body.credential, env.GOOGLE_CLIENT_ID); }
      catch (e) { return json({ error: "Не удалось проверить вход Google", code: "google_verify_failed" }, 401); }
    }
    const now = Date.now();
    await env.DB.prepare(`INSERT INTO users (sub, email, name, picture, created, updated) VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT(sub) DO UPDATE SET email = excluded.email, name = excluded.name, picture = excluded.picture, updated = excluded.updated`)
      .bind(claims.sub, (claims.email_verified === true || claims.email_verified === "true" || claims.dev) ? (claims.email || "") : "", claims.name || "", claims.picture || "", now, now).run(); // админ по e-mail — только для подтверждённого адреса
    const token = [...crypto.getRandomValues(new Uint8Array(32))].map(b => b.toString(16).padStart(2, "0")).join("");
    await env.DB.batch([
      env.DB.prepare("DELETE FROM sessions WHERE expires < ?").bind(now),
      env.DB.prepare("INSERT INTO sessions (token, sub, expires) VALUES (?, ?, ?)").bind(token, claims.sub, now + SESSION_DAYS * 864e5),
    ]);
    const u = await env.DB.prepare("SELECT * FROM users WHERE sub = ?").bind(claims.sub).first();
    return json({ user: publicUser(u, env) }, 200, { "set-cookie": setCookie(token, SESSION_DAYS * 86400) });
  }

  if (route === "nick" && request.method === "POST") {
    const me = await currentUser(env.DB, request);
    if (!me) return json({ error: "Сначала войди", code: "auth_required" }, 401);
    const c = checkNick((await request.json().catch(() => ({}))).nick);
    if (!c.ok) return json({ error: c.reason, code: c.code }, 400);
    try {
      // ник один на всех: уникальность держит сама база (nick_key UNIQUE), старый ник при смене освобождается
      await env.DB.prepare("UPDATE users SET nick = ?, nick_key = ?, updated = ? WHERE sub = ?").bind(c.nick, c.key, Date.now(), me.sub).run();
    } catch (e) {
      if (/UNIQUE/i.test(String(e && e.message))) return json({ error: "Ник уже занят", code: "nick_taken" }, 409);
      throw e;
    }
    return json({ user: publicUser({ ...me, nick: c.nick }, env) });
  }

  if (route === "logout" && request.method === "POST") {
    const token = cookieOf(request);
    if (token) await env.DB.prepare("DELETE FROM sessions WHERE token = ?").bind(token).run();
    return json({ ok: true }, 200, { "set-cookie": setCookie("", 0) });
  }

  return json({ error: "not found", code: "not_found" }, 404);
}
