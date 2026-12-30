@echo off
rem Sets Berg up the first time, then starts it.
cd /d "%~dp0"
set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
  echo Berg needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)
fc /b pyproject.toml ".venv\berg-ready" >nul 2>&1
if errorlevel 1 (
  echo Setting up Berg. This takes a minute the first time.
  %PY% -m venv .venv || goto failed
  rem Text recognition isn't made for every system. Berg works without it.
  ".venv\Scripts\python" -m pip install --quiet --disable-pip-version-check --only-binary tesserocr -e ".[pictures]" 2>nul || ".venv\Scripts\python" -m pip install --quiet --disable-pip-version-check -e . || goto failed
  copy /y pyproject.toml ".venv\berg-ready" >nul
)
".venv\Scripts\python" -m berg %*
exit /b %errorlevel%
:failed
echo Setup did not finish. Check your internet connection, then try again.
pause
exit /b 1
