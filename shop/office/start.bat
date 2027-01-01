@echo off
rem Starts the tool and opens its page. Double-click this file. Not tried on a real Windows computer yet.
cd /d "%~dp0"
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=python"
if not defined PY goto missing
%PY% office.py --open %*
pause
exit /b

:missing
echo Python 3.11 or newer is needed. Get it from https://www.python.org/downloads/
echo Then double-click start.bat again.
pause
exit /b 1
