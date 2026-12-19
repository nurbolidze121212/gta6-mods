@echo off
cd /d "%~dp0"
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File tools\import-downloads.ps1
start "" "%~dp0index.html"
