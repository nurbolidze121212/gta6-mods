// Автопостинг в Telegram-канал: каждые 30 минут один мод из очереди D1 (таблица tg_queue, её заполняет tools/tg_queue.py).
// Токен бота — секрет TG_TOKEN (npx wrangler secret put TG_TOKEN), без него ничего не отправляется. Бот должен быть админом канала.
const SITE = "https://gta6-mods.pages.dev", CHAT = "@vicemods_gta6";

export default {
  async scheduled(_event, env) {
    if (!env.TG_TOKEN) return;
    const live = await (await fetch(`${SITE}/js/catalog.js`)).text();
    for (let i = 0; i < 5; i++) {
      const p = await env.DB.prepare("SELECT id, photo, caption FROM tg_queue WHERE state = 'wait' ORDER BY pos LIMIT 1").first();
      if (!p) return;
      const set = state => env.DB.prepare("UPDATE tg_queue SET state = ?, at = ? WHERE id = ?").bind(state, new Date().toISOString(), p.id).run();
      // за дни в очереди мод могли скрыть, или антивирус нашёл в нём угрозу
      const at = live.indexOf(`{"id":"${p.id}"`), end = live.indexOf('{"id":"', at + 1);
      if (at < 0 || !live.slice(at, end < 0 ? undefined : end).includes('"av":1')) { await set("skip"); continue; }
      await set("sent"); // до отправки: при сбое записи лучше пропустить пост, чем прислать его дважды
      const call = (method, body) => fetch(`https://api.telegram.org/bot${env.TG_TOKEN}/${method}`, {
        method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ chat_id: CHAT, disable_notification: true, ...body }) });
      let r = await call("sendPhoto", { photo: p.photo, caption: p.caption });
      if (r.status === 400) r = await call("sendMessage", { text: p.caption }); // картинка не подошла — текст с превью страницы
      if (!r.ok) { await set("wait"); console.log("Telegram", r.status, await r.text()); } // нет прав, лимит, сбой: повтор через 30 минут
      return;
    }
  },
};
