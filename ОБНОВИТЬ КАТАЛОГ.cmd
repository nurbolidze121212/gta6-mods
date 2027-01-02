@echo off
cd /d "%~dp0"
chcp 65001 >nul
python tools\update_catalog.py
python tools\source_allgta6mods.py
python tools\discover_github.py
python tools\github_releases.py
python tools\find_on_gtahub.py
powershell -NoProfile -ExecutionPolicy Bypass -File tools\import-downloads.ps1
python tools\build_site.py
pause
