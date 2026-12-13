@echo off
rem Runs a command with the kvoice env (Python, Node, PostgreSQL). Usage: run -m kvoice.server
set PATH=%USERPROFILE%\miniconda3\envs\kvoice;%USERPROFILE%\miniconda3\envs\kvoice\Library\bin;%PATH%
pushd "%~dp0backend"
"%USERPROFILE%\miniconda3\envs\kvoice\python.exe" %*
popd
