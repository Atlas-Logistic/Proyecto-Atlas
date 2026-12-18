// "Atlas Viajes.exe" del mundo sintetico de validar.ps1: deja constancia de cada arranque
// (arranques_prueba.jsonl junto al ejecutable) y termina. Nunca se instala en un equipo real.
using System;
using System.Diagnostics;
using System.IO;

class ArranquePrueba
{
    static void Main()
    {
#if MUDO
        return;  // variante "Desktop que termina al arrancar": no deja constancia
#endif
        string exe = Process.GetCurrentProcess().MainModule.FileName;
        string linea = "{\"pid\":" + Process.GetCurrentProcess().Id
            + ",\"exe\":\"" + exe.Replace("\\", "\\\\") + "\""
            + ",\"inicio\":\"" + DateTime.Now.ToString("s") + "\"}";
        File.AppendAllText(Path.Combine(Path.GetDirectoryName(exe), "arranques_prueba.jsonl"), linea + Environment.NewLine);
    }
}
