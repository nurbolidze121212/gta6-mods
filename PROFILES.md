# Профили, уникальные ники и загрузка модов (настраивается один раз, ~15 минут)

Кнопка «Войти» в шапке → вход через Google → человек выбирает ник.
Ник уникальный: пока он у человека, никто другой его не займёт (заглавные/строчные буквы, знаки `_ . -`
и похожие кириллические буквы считаются одинаковыми: `ViceRider` = `vice_rider` = `Vice_Rіder`).
При смене ника старый освобождается.

Сервер — `functions/api/[[path]].js` (Cloudflare Pages Functions), ники хранятся в базе Cloudflare D1.
Всё бесплатно. Пока настройка не сделана, на странице профиля написано «Профили скоро появятся» — сайт работает как раньше.

## 1. Google: Client ID

1. https://console.cloud.google.com → создай проект (например `vice-mods`).
2. APIs & Services → **OAuth consent screen** → External → название `VICE MODS`, твоя почта → сохранить → **Publish app**.
3. APIs & Services → **Credentials** → Create credentials → **OAuth client ID** → тип **Web application**.
4. **Authorized JavaScript origins**: `https://gta6-mods.pages.dev` (и свой домен, если есть). Redirect URI не нужен.
5. Create → скопируй **Client ID** (вида `1234-abc.apps.googleusercontent.com`). Секрет (Client secret) не нужен.

## 2. Cloudflare: база и настройки

1. Cloudflare → Storage & Databases → **D1** → Create → имя `vice-mods-users`.
2. Workers & Pages → **gta6-mods** → Settings → **Bindings** → Add → D1 database →
   Variable name **`DB`**, база `vice-mods-users` → Save.
3. Там же Settings → **Variables and Secrets** → Add → имя **`GOOGLE_CLIENT_ID`**, значение — Client ID из шага 1 → Save.
4. Перевыложи сайт: GitHub → Actions → «Обновить и опубликовать» → Run workflow (или дождись автообновления).

Таблицы в базе создаются сами при первом входе.

## 3. Загрузка модов посетителями

Вошедший человек с ником жмёт «Загрузить» → название, категория, описание, как установить, фото (до 6, сжимаются
в браузере), файл (.zip/.7z/.rar/.luau/.asi, до 24 МБ; до 50 МБ, если у R2 есть публичный адрес).
Мод попадает **на проверку**. Модератор (ты) открывает страницу `#/admin` — ссылка «Модерация» в профиле — и одобряет
или отклоняет. Одобренный мод появляется на сайте с ближайшей публикацией (или сразу — см. п. 6).

1. Cloudflare → **R2** → Create bucket `vice-mods-files` (если ещё нет).
2. Workers & Pages → gta6-mods → Settings → **Bindings** → Add → R2 bucket → Variable name **`UPLOADS`**, бакет `vice-mods-files`.
3. Settings → **Variables and Secrets**:
   - **`ADMIN_EMAILS`** — твоя почта Google (модераторы; можно несколько через запятую);
   - **`EXPORT_TOKEN`** — тип Secret, любая длинная случайная строка (пароль для автосборки).
4. GitHub → репозиторий → Settings → Secrets and variables → Actions:
   - Secrets → **`EXPORT_TOKEN`** — та же строка;
   - Variables → **`SITE_URL`** — `https://gta6-mods.pages.dev` (или твой домен).
5. Перевыложи сайт (Actions → Run workflow).
6. (По желанию) публикация сразу после одобрения: GitHub → Settings → Developer settings → Fine-grained token
   с правом *Contents: Read and write* на репозиторий → в Cloudflare добавь **`GITHUB_DISPATCH_TOKEN`** (Secret)
   и **`GITHUB_REPO`** = `логин/vice-mods`. Без этого одобренные моды выходят с автообновлением (раз в 3 часа).

## Сколько выдержит и что бесплатно

- Сайт, фото и файлы модов раздаёт CDN Cloudflare Pages: трафик и запросы **без лимита и бесплатно** — хоть десятки
  миллионов посетителей одновременно. Одобренные моды переносятся туда же (`tools/sync_uploads.py`), поэтому их
  скачивание тоже ничего не стоит и не упирается в лимиты.
- Обычный посетитель не делает ни одного запроса к серверу. Сервер (функции) работает только при входе, смене ника,
  загрузке и модерации. Бесплатно — **100 000 таких запросов в сутки**; если когда-нибудь не хватит, тариф Workers Paid — $5 в месяц.
- База D1 бесплатно: 5 ГБ и 5 млн чтений в сутки. R2 бесплатно: 10 ГБ (это тысячи модов) и 1 млн загрузок в месяц.
- Файл больше 25 МБ Cloudflare Pages не раздаёт — такие качаются из R2 по публичному адресу (нужен `R2_PUBLIC_URL`).

## Безопасность загрузок

- Ничего не появляется на сайте без одобрения модератора.
- Сервер проверяет, что файл действительно архив/скрипт своего типа, фото — настоящие JPG/PNG/WebP; размеры ограничены;
  не больше 3 загрузок в час и 10 модов на проверке от одного человека.
- В модерации у каждого файла есть ссылка «VirusTotal по хэшу». Перед одобрением скачай файл и проверь антивирусом.
- Текст описания экранируется — скрипты и HTML из описания на сайте не выполняются.

## Проверка на компьютере

```powershell
npx wrangler@3 pages dev dist --d1 DB=vice-mods-users-local --r2 UPLOADS=vice-mods-files --binding DEV_LOGIN=1 --binding GOOGLE_CLIENT_ID=test --binding ADMIN_EMAILS=boss@dev.local --binding EXPORT_TOKEN=test
```

Открой http://localhost:8788/#/profile и в консоли браузера `VMProfile._devLogin("test")` — тестовый вход без Google
(работает только на localhost; на сайте `DEV_LOGIN` не задавай). `VMProfile._devLogin("boss")` — тестовый модератор.
