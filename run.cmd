@echo off
rem Runs Transcribe from source, in one command. The window runs from
rem .venv-build\, with the packages Transcribe.exe bundles ("build.cmd env"
rem prepares it). The speech engine, its models and ffmpeg are the install
rem first-run setup makes in %LOCALAPPDATA%\Transcribe, shared with
rem Transcribe.exe; when they're missing, the window shows the setup screen.
setlocal
cd /d "%~dp0"

call "%~dp0build.cmd" env
if errorlevel 1 exit /b 1

echo Starting Transcribe ...
start "" ".venv-build\Scripts\pythonw.exe" -m backend.bootstrap
if errorlevel 1 goto :fail
exit /b 0

:fail
echo RUN FAILED
if not defined CI pause
exit /b 1
