# Как добавить эксклюзивную машину за 2 минуты

Эксклюзивные машины VICE MODS отображаются в отдельном блоке **«Эксклюзивные машины VICE MODS»** на главной (над «Новыми файлами»), на странице `/exclusive/` и с бейджем **«Эксклюзив»**. Автор — `VICE MODS`.

## 1. Создай папку

В корне проекта создай папку `exclusive\<slug>\`, где `<slug>` — короткое имя латиницей (например `bmw-m5-f90`).

## 2. Положи файлы

- `1.jpg` (или `.png` / `.webp`), `2.jpg`, … — скриншоты машины (первый станет обложкой, лучше 16:9).
- Архив мода (`bmw-m5-f90.zip` / `.7z` / `.rar`).
  - До **24 МБ** — попадёт в `files/vx-<slug>/` и будет раздаваться с Cloudflare Pages.
  - Больше **24 МБ** — залей в Cloudflare R2 (`vx-<slug>/имя_файла.zip`) и укажи `r2_file` в `info.json`.
  - Архивы внутри `exclusive/` автоматически игнорируются в `.gitignore`, чтобы не раздувать репозиторий.

## 3. Создай `info.json`

```json
{
  "name_en": "BMW M5 F90 Competition",
  "name_ru": "BMW M5 F90 Competition",
  "version": "1.0",
  "category": "vehicles",
  "date": "2026-12-19",
  "description_en": "Custom BMW M5 F90 model for GTA VI with detailed interior and tuning.",
  "description_ru": "Авторская модель BMW M5 F90 для GTA VI с проработанным салоном и тюнингом.",
  "install_en": [
    "Install VISE loader.",
    "Copy the files into mods\\stream\\.",
    "Launch the game and spawn the car in the menu."
  ],
  "install_ru": [
    "Поставь загрузчик VISE.",
    "Скопируй файлы в папку mods\\stream\\.",
    "Запусти игру и заспавни машину в меню."
  ]
}
```

## 4. Собери сайт

```powershell
python tools/sync_exclusive.py
python tools/sync_r2_index.py
python tools/build_site.py
```

При автообновлении (`.github/workflows/update.yml`) `sync_exclusive.py` запускается сам.

## 5. Архив — только на сайт, не в GitHub

Репозиторий публичный, поэтому архивы эксклюзивов в него не отправляются. Положи архив в хранилище `gta6-mods-files`
(отдельный проект Cloudflare Pages) и впиши имя файла в `info.json` → `"file"`:

```powershell
cd C:\bb\gta6-mods; mkdir xf\files\vx-<slug> -Force; copy exclusive\<slug>\*.zip xf\files\vx-<slug>\
```

```powershell
npx wrangler@3 pages deploy xf --project-name gta6-mods-files --branch main
```

(в `xf` должны лежать архивы ВСЕХ эксклюзивов — выкладка заменяет содержимое целиком). Сборка сайта сама заберёт архив оттуда.
