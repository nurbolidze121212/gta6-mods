@echo off
cd /d "%~dp0"
chcp 65001 >nul
python tools\update_catalog.py
python tools\source_allgta6mods.py
python tools\github_releases.py
powershell -NoProfile -ExecutionPolicy Bypass -File tools\import-downloads.ps1
python tools\build_site.py
pause
