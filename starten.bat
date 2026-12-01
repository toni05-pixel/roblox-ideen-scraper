@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Roblox-Ideen-Scraper
echo === Roblox-Ideen-Scraper (ohne API-Key) ===
echo.

set "PYEXE="
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PYEXE goto haben_python

echo Python ist noch nicht installiert. Es wird jetzt mit winget installiert.
echo Falls gefragt wird, ob du den Bedingungen zustimmst: mit Y bestaetigen und Enter druecken.
echo.
winget install -e --id Python.Python.3.12 --scope user --source winget
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYEXE (
    echo.
    echo [!] Python konnte nicht automatisch installiert werden.
    echo     Installiere es von https://www.python.org/downloads/ und starte diese Datei nochmal.
    pause
    exit /b 1
)

:haben_python
echo Python gefunden: %PYEXE%
if not exist ".venv\Scripts\python.exe" (
    echo Richte die Arbeitsumgebung ein ...
    "%PYEXE%" -m venv .venv
)
echo Installiere/aktualisiere yt-dlp ...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check --upgrade yt-dlp
if errorlevel 1 (
    echo [!] yt-dlp konnte nicht installiert werden. Bitte Internetverbindung pruefen.
    pause
    exit /b 1
)
echo.
set "MINUTEN=%~1"
if "%MINUTEN%"=="" set "MINUTEN=15"
".venv\Scripts\python.exe" roblox_ideen_scraper_ytdlp.py --minuten %MINUTEN%
echo.
echo Fertig! Die Notiz "scraped roblox ideen" ist jetzt in Obsidian.
pause
