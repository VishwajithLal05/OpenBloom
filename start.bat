@echo off
rem Sets OpenBloom up the first time, then starts it.
cd /d "%~dp0"
set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
  echo OpenBloom needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)
fc /b pyproject.toml ".venv\openbloom-ready" >nul 2>&1
if errorlevel 1 (
  echo Setting up OpenBloom. This takes a minute the first time.
  %PY% -m venv .venv || goto failed
  rem Text recognition isn't made for every system. OpenBloom works without it.
  ".venv\Scripts\python" -m pip install --quiet --disable-pip-version-check --only-binary tesserocr -e ".[pictures]" 2>nul || ".venv\Scripts\python" -m pip install --quiet --disable-pip-version-check -e . || goto failed
  copy /y pyproject.toml ".venv\openbloom-ready" >nul
)
".venv\Scripts\python" -m openbloom %*
exit /b %errorlevel%
:failed
echo Setup did not finish. Check your internet connection, then try again.
pause
exit /b 1
