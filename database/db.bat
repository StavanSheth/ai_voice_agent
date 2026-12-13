@echo off
rem Local PostgreSQL for the demo, no admin needed. Data lives in database\data (git-ignored).
rem Usage: db start | db stop | db status | db psql
set BIN=%USERPROFILE%\miniconda3\envs\kvoice\Library\bin
set DATA=%~dp0data
if not exist "%DATA%\PG_VERSION" (
  "%BIN%\initdb.exe" -D "%DATA%" -U kvoice -A trust -E UTF8 >nul || exit /b 1
)
if "%1"=="start" (
  "%BIN%\pg_ctl.exe" -D "%DATA%" -o "-p 5433 -c listen_addresses=localhost" -l "%~dp0postgres.log" -w start
  "%BIN%\psql.exe" -h localhost -p 5433 -U kvoice -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='kvoice'" | findstr 1 >nul || "%BIN%\createdb.exe" -h localhost -p 5433 -U kvoice kvoice
  "%BIN%\psql.exe" -h localhost -p 5433 -U kvoice -d kvoice -q -f "%~dp0schema.sql"
) else if "%1"=="stop" (
  "%BIN%\pg_ctl.exe" -D "%DATA%" stop
) else if "%1"=="psql" (
  "%BIN%\psql.exe" -h localhost -p 5433 -U kvoice -d kvoice
) else (
  "%BIN%\pg_ctl.exe" -D "%DATA%" status
)
