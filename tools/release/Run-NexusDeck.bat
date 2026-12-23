@echo off
REM NexusDeck - Release Launcher (no Python needed)
REM Starts the Companion in desktop mode: native window, no browser tab.
REM If NexusDeck is already running in the background, this reopens its
REM desktop window instead of starting a second server.
start "" "%~dp0NexusDeckCompanion.exe" %*
