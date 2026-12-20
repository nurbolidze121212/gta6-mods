// Счётчик скачиваний VICE MODS: сайт шлёт POST /dl?id=<mod id> при нажатии «Скачать».
// Отдельный Worker со своей D1, чтобы не трогать привязки Pages-проекта.
// Посмотреть: npx wrangler d1 execute vice-mods-stats --remote --command "SELECT mod, SUM(n) FROM downloads GROUP BY mod ORDER BY 2 DESC"
// shortcut: без защиты от накрутки (любой может слать POST), при важных цифрах — лимит по IP/день.
const ORIGINS = ["https://gta6-mods.pages.dev"];

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get("origin") || "";
    const cors = { "access-control-allow-origin": ORIGINS.includes(origin) ? origin : ORIGINS[0], "vary": "origin" };
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: { ...cors, "access-control-allow-methods": "POST" } });
    if (url.pathname === "/dl" && request.method === "POST") {
      if (origin && !ORIGINS.includes(origin)) return new Response("forbidden", { status: 403 });
      const id = url.searchParams.get("id") || "";
      if (!/^[a-z0-9][a-z0-9-]{0,119}$/.test(id)) return new Response("bad id", { status: 400, headers: cors });
      const day = new Date().toISOString().slice(0, 10);
      await env.DB.prepare("CREATE TABLE IF NOT EXISTS downloads (mod TEXT NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (mod, day))").run();
      await env.DB.prepare("INSERT INTO downloads (mod, day, n) VALUES (?, ?, 1) ON CONFLICT (mod, day) DO UPDATE SET n = n + 1").bind(id, day).run();
      return new Response(null, { status: 204, headers: cors });
    }
    return new Response("VICE MODS stats", { headers: cors });
  },
};
