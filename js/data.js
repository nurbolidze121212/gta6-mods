// Ручные настройки поверх каталога (js/catalog.js генерируется tools/update_catalog.py).
// Ключ — сайт + номер файла из ссылки источника: lc249494 = libertycity.net/files/gta-6/249494-…, vg102040 = vgtimes.com/…/102040-…

// false — на сайте только моды, которые качаются сразу (без перехода на другие сайты).
window.SHOW_ALL_MODS = false;

// Реклама: только баннеры, без всплывающих окон, далеко от кнопки «Скачать», не на страницах 18+, профиля и загрузки.
// Пока client пустой — рекламы нет совсем. AdSense: client = "ca-pub-XXXXXXXXXXXXXXXX", slots — номера блоков из кабинета.
// Adsterra: key — из кода баннера в кабинете (atOptions.key), src — адрес скрипта из кода баннера, ключ заменён на {key}.
// A-Ads: provider: "aads", key — номер блока (ad unit id) из a-ads.com, src не нужен.
// Пустой key — нет рекламы. Только форматы «Banner»: Popunder/Social Bar/Direct Link не подключать.
window.ADS = {
  provider: "adsterra",
  src: "https://bellnewyork.org/22/{key}",
  places: ["home", "list", "mod"],
  banners: {
    desktop: { key: "44e9ffc1f48cd5638af0e3aad48c4d8c", w: 728, h: 90 },
    mobile:  { key: "2ac9a3f729fb0f7a4efd01c942c31822", w: 320, h: 50 },
    rect:    { key: "3448e3472bb87dbf4c372cf1fab96b07", w: 300, h: 250 },
  },
};

window.CATEGORIES = [
  { id: "loader",     name: "Загрузчики",  icon: "loader" },
  { id: "trainer",    name: "Мод-меню",    icon: "menu" },
  { id: "vehicles",   name: "Транспорт",   icon: "car" },
  { id: "characters", name: "Персонажи",   icon: "player" },
  { id: "weapons",    name: "Оружие",      icon: "weapon" },
  { id: "gameplay",   name: "Геймплей",    icon: "gameplay" },
  { id: "scripts",    name: "Скрипты",     icon: "script" },
  { id: "graphics",   name: "Графика",     icon: "graphics" },
  { id: "tools",      name: "Программы",   icon: "tools" },
  { id: "saves",      name: "Сохранения",  icon: "save" },
  { id: "sound",      name: "Звук и радио", icon: "sound" },
  { id: "maps",       name: "Карты",       icon: "map" },
  { id: "misc",       name: "Разное",      icon: "misc" }
];
if (window.t) window.CATEGORIES.forEach(c => { c.name = window.t("cat." + c.id); });

// required: показывать как основу; featured: в блок «Избранное»; type: тип установки (см. INSTALL_BY_TYPE)
window.OVERRIDES = {
  lc249494: { category: "loader", type: "loader", required: true, featured: true, subtitle: "Загрузчик модов, Luau-скрипты и встроенное мод-меню",
    install: [
      "Распакуй архив целиком в отдельную папку.",
      "Запусти Install-VISE.cmd — он сам найдёт папку раннера.",
      "Вручную: для CNF-Larp / Larp файлы кладутся в Larp\\bin\\, для VIctory — рядом с victory.exe.",
      "Не клади файлы в папку с игровыми файлами.",
      "Запусти игру и дождись компиляции шейдеров.",
      "Меню: F4 или Insert. Плагины .asi → plugins\\, скрипты .luau → scripts\\, замены файлов → mods\\ и mods\\stream\\."
    ] },
  lc249868: { category: "loader", type: "loader", required: true, featured: true, subtitle: "Script hook, загрузчик .asi и меню ViceMenu" },
  lc249464: { type: "asi", featured: true, subtitle: "Мод-меню и трейнер для сюжета", deps: ["ViceHook"] },
  lc249443: { type: "asi", subtitle: "Мод-меню: бессмертие, скины, тюнинг машин" },
  lc249601: { type: "asi", subtitle: "Бессмертие, спавн машин и оружия, погода, телепорт" },
  lc249708: { type: "asi", subtitle: "Многофункциональное мод-меню" },
  lc249850: { type: "asi", featured: true, subtitle: "1071 модель, телохранители, 288 машин, ViceTuner" },
  lc250544: { type: "ps5", subtitle: "Сюжетный трейнер для PS5 (jailbreak)" },
  vg102076: { type: "asi", subtitle: "Всё-в-одном: Spooner, аддон-педы, 1560 телепортов" },
  lc249657: { type: "asi", subtitle: "Мод-меню, спавн, телохранители, freecam, запись", deps: ["ViceHook"] },
  lc249527: { type: "asi", featured: true, subtitle: "Играй за любого из 312 персонажей" },
  lc249530: { type: "asi", subtitle: "Редактор внешности, тела и гардероба" },
  lc249642: { type: "asi", subtitle: "Все причёски, тату и стили NPC в магазинах" },
  lc250420: { type: "luau", subtitle: "Макияж и причёски дома у зеркала", deps: ["VISE"] },
  lc250542: { category: "gameplay", type: "asi", featured: true, subtitle: "Войны банд: захват районов, своя банда и база", deps: ["ViceHook"] },
  lc250541: { category: "gameplay", type: "luau", subtitle: "Движение, грави-пушка, оружие и HUD из Half-Life 2", deps: ["VISE"] },
  lc250534: { category: "gameplay", type: "asi", subtitle: "Война банд + реакция полиции" },
  lc249766: { type: "asi", subtitle: "Уведомления о достижениях и список по F7" },
  vg102042: { type: "asi", subtitle: "Достижения, прогресс и чек-лист 100%" },
  vg102045: { category: "gameplay", type: "multiplayer", featured: true, subtitle: "Мультиплеер: ресурсы FiveM, голосовой чат, сервер" },
  lc250543: { category: "gameplay", type: "asi", subtitle: "Покупай магазины и дома, получай аренду" },
  lc250546: { type: "ps5", subtitle: "Удобные суммы в банкоматах и BuckMe (PS5)" },
  lc250520: { category: "gameplay", type: "asi", subtitle: "Карьера киллера: контракты, досье, маскировка" },
  lc250561: { category: "scripts", type: "asi", featured: true, subtitle: "Клавиатура и мышь + сенсор телефона" },
  lc249748: { category: "sound", type: "asi", subtitle: "Своя радиостанция: музыка, YouTube, Spotify" },
  lc249913: { category: "sound", type: "asi", subtitle: "Spotify как радио в машине" },
  lc249563: { category: "scripts", type: "asi", subtitle: "Свободная камера, телепорт, туры по точкам" },
  lc250488: { category: "vehicles", type: "asi", subtitle: "Моргание фарами за рулём", deps: ["ViceHook"] },
  lc250004: { category: "vehicles", type: "asi", featured: true, subtitle: "Автосалон в телефоне: 155 машин, гараж, доставка" },
  lc250433: { category: "graphics", type: "tool", subtitle: "Генерация кадров XeFG через OptiScaler: x2…x6" },
  lc249770: { type: "tool", subtitle: "Редактор игровых файлов" },
  lc248679: { type: "tool", featured: true, subtitle: "RPF9-архивы, 3D-карта, модели, текстуры" },
  lc250414: { category: "maps", type: "app", subtitle: "2D/3D карта Леониды с живым GPS для ПК и Android" }
};

// Типовая установка, если у мода нет своих шагов в описании.
window.INSTALL_BY_TYPE = {
  loader: window.t ? window.t("inst.loader") : ["Распакуй архив в отдельную папку."],
  asi: window.t ? window.t("inst.asi") : ["Распакуй архив мода."],
  luau: window.t ? window.t("inst.luau") : ["Файлы .luau положи в папку scripts\\ VISE."],
  ps5: window.t ? window.t("inst.ps5") : ["Отправь .elf-файл мода через payload-загрузчик."],
  tool: window.t ? window.t("inst.tool") : ["Распакуй архив и запусти exe."],
  app: window.t ? window.t("inst.app") : ["Запускай отдельно от игры."],
  multiplayer: window.t ? window.t("inst.multiplayer") : ["Подключись к серверу из меню мода."],
  save: window.t ? window.t("inst.save") : ["Замени файлы сохранения."],
  file: window.t ? window.t("inst.file") : ["Читай описание мода."]
};
if (window.t && window.OVERRIDES.lc249494) window.OVERRIDES.lc249494.install = window.t("inst.vise");
