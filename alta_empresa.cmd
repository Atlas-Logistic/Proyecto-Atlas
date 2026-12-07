@echo off
rem Alta de una empresa nueva en Atlas: doble clic y responder. Ver docs\ALTA_EMPRESA.md.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0alta_empresa.ps1"
