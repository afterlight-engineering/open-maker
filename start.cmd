@echo off
rem Start Open Maker on Windows from the folder of its code:
rem
rem     start.cmd              what somebody types who works on it
rem     start.cmd --prepare    only fetch what it needs
rem
rem It needs uv (https://docs.astral.sh/uv), which fetches Python and the drawing library, each compared with its checksum
rem in uv.lock. Python goes into the folder .open-maker here, and the libraries are copied into .venv and not linked: the
rem locked box may read those folders only because their permissions say so, and nothing outside of this folder is changed.
setlocal
cd /d "%~dp0"
set "UV_PYTHON_INSTALL_DIR=%~dp0.open-maker\python"
set "UV_LINK_MODE=copy"
where uv >nul 2>nul
if errorlevel 1 (
  echo Open Maker needs uv to fetch Python and the drawing library. Get it from https://docs.astral.sh/uv, open a new window, and start this again. 1>&2
  exit /b 1
)
if not exist ".venv\Scripts\open-maker.exe" echo Fetching Python and the drawing library. This happens once and takes some minutes.
uv sync --frozen --quiet --inexact
if errorlevel 1 (
  echo Python or the drawing library could not be put in place. What stands above says why. It needs the internet once, and 2 GB of room on your disk. 1>&2
  exit /b 1
)
if "%~1"=="--prepare" exit /b 0
".venv\Scripts\open-maker.exe" %*
