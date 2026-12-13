@echo off
rem One command for the whole demo: database, backend (serves the built frontend), voice on.
rem   start            voice demo
rem   start --no-voice type and tap only
set PATH=%USERPROFILE%\miniconda3\envs\kvoice;%PATH%
call "%~dp0database\db.bat" start
if not exist "%~dp0frontend\dist\index.html" (pushd "%~dp0frontend" & call npm install & call npm run build & popd)
start "" http://localhost:8000
call "%~dp0run.bat" -m kvoice.server %*
