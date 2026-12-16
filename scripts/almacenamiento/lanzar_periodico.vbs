' Mantenimiento periodico de almacenamiento de Atlas, SIN ventana (para la tarea programada).
' Uso: wscript.exe lanzar_periodico.vbs <python.exe> <mantenimiento_almacenamiento.py> <CASA|OFICINA> [aplicar]
' Con "aplicar" fija ATLAS_ALMACENAMIENTO_APLICAR=1 y pasa --aplicar; la herramienta igualmente SIMULA
' mientras el equipo no este habilitado por una persona. La salida va a %LOCALAPPDATA%\Atlas\mantenimiento\tarea.log.
Option Explicit
Dim a, sh, fso, q, py, sc, eq, aplicar, dir, log, cmd
Set a = WScript.Arguments
If a.Count < 3 Then WScript.Quit 2
py = a(0) : sc = a(1) : eq = UCase(a(2))
If eq <> "CASA" And eq <> "OFICINA" Then WScript.Quit 2
aplicar = False
If a.Count >= 4 Then aplicar = (LCase(a(3)) = "aplicar")
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Atlas\mantenimiento"
If Not fso.FolderExists(dir) Then fso.CreateFolder dir
log = dir & "\tarea.log"
sh.Environment("PROCESS")("PYTHONIOENCODING") = "utf-8"
If aplicar Then sh.Environment("PROCESS")("ATLAS_ALMACENAMIENTO_APLICAR") = "1"
q = Chr(34)
cmd = "cmd.exe /d /c " & q & "echo === %DATE% %TIME% >> " & q & log & q & " & " & q & py & q & " -I " & q & sc & q & _
      " periodico --equipo " & eq
If aplicar Then cmd = cmd & " --aplicar"
cmd = cmd & " >> " & q & log & q & " 2>&1" & q
WScript.Quit sh.Run(cmd, 0, True)
