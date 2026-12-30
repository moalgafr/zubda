@echo off
rem Double-click to start Zubda. The first start installs what it needs into this folder.
title Zubda
if not exist "%~dp0run.ps1" (
    echo This file was started from inside the zip.
    echo Close this window, right-click the zip, choose "Extract All", and start it from the new folder.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" serve --open
if errorlevel 1 pause
