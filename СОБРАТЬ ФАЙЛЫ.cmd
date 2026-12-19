@echo off
cd /d "%~dp0"
chcp 65001 >nul
title СОБРАТЬ ФАЙЛЫ - не закрывай, пока качаешь
start "" "%~dp0collect.html"
powershell -NoProfile -ExecutionPolicy Bypass -File tools\import-downloads.ps1 -Watch
pause
