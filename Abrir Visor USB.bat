@echo off
set "PY=C:\laragon\bin\python\python-3.13\pythonw.exe"
if not exist "%PY%" set "PY=pythonw.exe"
start "" "%PY%" "%~dp0visor_usb.py"
