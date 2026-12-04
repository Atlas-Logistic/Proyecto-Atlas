@echo off
rem Identidad de MBT (primer cliente): doble clic y elegir el paso. Ver docs\ACTIVACION_IDENTIDAD_MBT.md.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0activacion_identidad_mbt.ps1" %*
