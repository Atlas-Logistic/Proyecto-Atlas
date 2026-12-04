import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts' / 'preparar_actualizador'

@unittest.skipUnless(os.name == 'nt', 'requiere accesos directos Windows')
class Accesos(unittest.TestCase):
    def test_inventario_aplicacion_y_reversion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            motor = root / 'motor'
            (motor / 'scripts').mkdir(parents=True)
            (motor / 'scripts' / 'iniciar_atlas.ps1').write_text('# launcher')
            exe = root / 'Atlas Viajes.exe'
            exe.write_bytes(b'prueba')
            carpeta = root / 'accesos'
            (carpeta / 'sub').mkdir(parents=True)
            otra = root / 'otra.exe'
            otra.write_bytes(b'otro')
            crear = "$s=New-Object -ComObject WScript.Shell; foreach ($p in @('uno.lnk','sub\\otro nombre.lnk')) {$l=$s.CreateShortcut((Join-Path $args[0] $p));$l.TargetPath=$args[1];$l.Save()};$l=$s.CreateShortcut((Join-Path $args[0] 'ajeno.lnk'));$l.TargetPath=$args[2];$l.Save()"
            creador = root / 'crear.ps1'
            creador.write_text(crear, encoding='utf-8')
            subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(creador), str(carpeta), str(exe), str(otra)], check=True)
            acceso = carpeta / 'uno.lnk'
            original = acceso.read_bytes()
            base = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPTS / 'accesos.ps1'), '-Motor', str(motor), '-Desktop', str(exe), '-Carpetas', str(carpeta)]
            salida = subprocess.run(base, check=True, capture_output=True, text=True)
            self.assertEqual(2, len(json.loads(salida.stdout)['accesos']))
            self.assertEqual(original, acceso.read_bytes())
            respaldo = root / 'respaldo'
            subprocess.run(base + ['-Respaldo', str(respaldo), '-Aplicar'], check=True, capture_output=True)
            self.assertNotEqual(original, acceso.read_bytes())
            self.assertEqual(2, len(json.loads((respaldo / 'accesos.json').read_text(encoding='utf-8-sig'))))
            subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPTS / 'revertir_accesos.ps1'), '-Respaldo', str(respaldo), '-Aplicar'], check=True)
            self.assertEqual(original, acceso.read_bytes())

if __name__ == '__main__': unittest.main()
