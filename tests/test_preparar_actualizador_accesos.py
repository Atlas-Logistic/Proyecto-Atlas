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

    def test_destinos_alternativos_redirigen_al_canonico_y_reversion_protege_cambios(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            motor = root / 'motor'
            (motor / 'scripts').mkdir(parents=True)
            (motor / 'scripts' / 'iniciar_atlas.ps1').write_text('# launcher')
            exe = root / 'canonico.exe'
            alternativo = root / 'version vieja.exe'
            ajeno = root / 'ajeno.exe'
            for archivo in (exe, alternativo, ajeno):
                archivo.write_bytes(b'aislado')
            carpeta = root / 'accesos'
            carpeta.mkdir()
            respaldo = root / 'respaldo'
            runner = root / 'caso.ps1'
            runner.write_text(r"""
param($carpeta, $exe, $alternativo, $ajeno, $motor, $respaldo, $scripts)
$s = New-Object -ComObject WScript.Shell
foreach ($par in @(@('cualquier nombre.lnk',$exe), @('otro.lnk',$alternativo), @('Atlas.lnk',$ajeno))) {
  $l = $s.CreateShortcut((Join-Path $carpeta $par[0])); $l.TargetPath = $par[1]; $l.Save()
}
& (Join-Path $scripts 'accesos.ps1') -Motor $motor -Desktop $exe -DesktopAlternativos @($alternativo) -Carpetas @($carpeta) -Respaldo $respaldo -Aplicar
if (-not $?) { exit 1 }
foreach ($nombre in @('cualquier nombre.lnk','otro.lnk')) {
  $l = $s.CreateShortcut((Join-Path $carpeta $nombre))
  if ($l.TargetPath -notlike '*powershell.exe' -or -not $l.Arguments.Contains('-Desktop "' + $exe + '"') -or -not $l.Arguments.Contains('iniciar_atlas.ps1')) { exit 2 }
}
if ($s.CreateShortcut((Join-Path $carpeta 'Atlas.lnk')).TargetPath -ne $ajeno) { exit 3 }
""", encoding='utf-8')
            subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(runner), str(carpeta), str(exe), str(alternativo), str(ajeno), str(motor), str(respaldo), str(SCRIPTS)], check=True, capture_output=True)
            items = json.loads((respaldo / 'accesos.json').read_text(encoding='utf-8-sig'))
            self.assertEqual(len(items), 2)
            changed = Path(items[0]['original'])
            changed.write_bytes(b'cambio posterior')
            unchanged = Path(items[1]['original'])
            before = unchanged.read_bytes()
            r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPTS / 'revertir_accesos.ps1'), '-Respaldo', str(respaldo), '-Aplicar'], capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(unchanged.read_bytes(), before)

    def test_lanzador_pasa_al_actualizador_la_instalacion_canonica(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            motor = root / 'motor'
            motor.mkdir()
            exe = root / 'desktop con espacios' / 'nombre diferente.exe'
            exe.parent.mkdir()
            exe.write_bytes(b'aislado')
            registro = root / 'args.txt'
            python = root / 'python-falso.cmd'
            python.write_text('@echo off\r\necho %* > "' + str(registro) + '"\r\n', encoding='ascii')
            config = root / 'config.json'
            config.write_text(json.dumps({'proyecto': str(motor), 'python': str(python)}), encoding='utf-8')
            env = dict(os.environ, LOCALAPPDATA=str(root / 'local'))
            subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPTS.parent / 'iniciar_atlas.ps1'), '-Config', str(config), '-Desktop', str(exe), '-SoloActualizar'], env=env, check=True, capture_output=True)
            args = registro.read_text()
            self.assertIn('--desktop-recursos "' + str(exe.parent / 'resources') + '"', args)
            self.assertIn('--desktop-exe "' + str(exe) + '"', args)
            self.assertIn('--proceso-desktop "' + exe.name + '"', args)

    def test_lanzador_distingue_fallo_obligatorio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            motor = root / 'motor'
            motor.mkdir()
            config = root / 'config.json'
            fake = root / 'fake.cmd'
            config.write_text(json.dumps({'proyecto': str(motor), 'python': str(fake)}), encoding='utf-8')
            env = dict(os.environ, LOCALAPPDATA=str(root / 'local'))
            comando = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPTS.parent / 'iniciar_atlas.ps1'), '-Config', str(config), '-Desktop', str(root / 'Atlas.exe'), '-SoloActualizar']
            for obligatorio, codigo in ((True, 2), (False, 0)):
                salida = root / 'resultado.json'
                salida.write_text(json.dumps({'estado': 'REVERTIDA', 'actualizacion_obligatoria': obligatorio}), encoding='ascii')
                fake.write_text('@echo off\r\ntype "' + str(salida) + '"\r\n', encoding='ascii')
                r = subprocess.run(comando, env=env, capture_output=True)
                self.assertEqual(r.returncode, codigo, r.stderr)

if __name__ == '__main__': unittest.main()
