// Самопроверка без сети: node tg-bot/test.mjs
import assert from "node:assert";
import worker from "./worker.js";

const run = async (rows, status, token = "T") => {
  const sent = [];
  globalThis.fetch = async (url, o) => {
    if (url.endsWith("catalog.js")) return new Response('window.CATALOG=[{"id":"a","av":1},{"id":"bad","av":"Trojan"},{"id":"b","av":1}];');
    const m = url.split("/").pop(); sent.push(m + ":" + (JSON.parse(o.body).caption || JSON.parse(o.body).text));
    return new Response("{}", { status: status[m] || 200 });
  };
  const DB = { prepare: q => ({ first: async () => rows.find(r => r.state === "wait") || null,
    bind: (state, _at, id) => ({ run: async () => { assert(q.startsWith("UPDATE")); rows.find(r => r.id === id).state = state; } }) }) };
  await worker.scheduled({}, { DB, TG_TOKEN: token });
  return [sent.join(), rows.map(r => r.state).join()];
};
const q = (...ids) => ids.map(id => ({ id, photo: "p", caption: id, state: "wait" }));
assert.deepEqual(await run(q("a", "b"), {}), ["sendPhoto:a", "sent,wait"]);                       // один пост за запуск
assert.deepEqual(await run(q("gone", "bad", "b"), {}), ["sendPhoto:b", "skip,skip,sent"]);        // скрытый и заражённый пропускаются
assert.deepEqual(await run(q("a"), { sendPhoto: 400 }), ["sendPhoto:a,sendMessage:a", "sent"]);   // картинка не подошла
assert.deepEqual(await run(q("a"), { sendPhoto: 403 }), ["sendPhoto:a", "wait"]);                 // бот не админ: пост не теряется
assert.deepEqual(await run(q("a"), {}, ""), ["", "wait"]);                                        // токена нет
assert.deepEqual(await run([], {}), ["", ""]);
console.log("ok");
