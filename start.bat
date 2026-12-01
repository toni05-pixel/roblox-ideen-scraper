@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Roblox-Ideen-Scraper

where py >nul 2>nul
if %errorlevel%==0 (
    py roblox_ideen_scraper.py
    goto ende
)
where python >nul 2>nul
if %errorlevel%==0 (
    python roblox_ideen_scraper.py
    goto ende
)
echo.
echo [!] Python ist nicht installiert.
echo     Lade es von https://www.python.org/downloads/ herunter
echo     und setze beim Installieren den Haken bei "Add python.exe to PATH".
echo     Danach start.bat nochmal doppelklicken.

:ende
echo.
pause
