"""P0 atomicidad B1: con más rutas que un bloque de confirmación, la raíz
publicada (Drive) nunca muestra un estado parcial, y un corte entre bloques
no la deja a medias: la siguiente alineación del mismo equipo completa Cloud
y Drive de una vez. Cloud simulada con la semántica del Worker."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atlas_core import estado_confirmado as ec
from tests.test_estado_confirmado import CloudFalsa, sha
from tests.test_raiz_trabajo_aislada import EquipoAislado

SEGMENTOS = [f"catalogos_privados/registro_relaciones_diario/s{n}.json" for n in range(4)]
ESTADO = ["operacion/actual/analisis_completo_guias.csv", "operacion/actual/decisiones_aplicadas.json",
          "operacion/actual/acciones_operacionales.json"]


class BloquesYDrive(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cloud = CloudFalsa()
        self.casa = EquipoAislado(Path(self._tmp.name), "casa", self.cloud)
        self._parches = [patch("atlas_core.escritor_operativo._json", side_effect=self.cloud.json),
                         patch.object(ec.ClienteEstado, "_crudo", lambda c, h, **kw: self.cloud.crudo(c, h, **kw)),
                         patch.object(ec, "LOTE_CONFIRMACION", 3)]
        for p in self._parches:
            p.start()
        with self.casa.lease() as lease:  # base confirmada y publicada
            self.assertTrue(lease.adquirir(), lease.motivo)
            for rel in SEGMENTOS + ESTADO:
                self.casa.escribir(rel, "v0")

    def tearDown(self):
        for p in self._parches:
            p.stop()
        ec._activas.clear()
        self._tmp.cleanup()

    def _escribir_lote(self, lease):
        self.assertTrue(lease.adquirir(), lease.motivo)
        for rel in SEGMENTOS + ESTADO:
            self.casa.escribir(rel, "v1")

    def _drive(self):
        return {rel: self.casa.publicado(rel) for rel in SEGMENTOS + ESTADO}

    def test_drive_nunca_muestra_un_bloque_intermedio(self):
        lease = self.casa.lease()
        self._escribir_lote(lease)
        vistos, original = [], ec.ClienteEstado.confirmar

        def confirmar(cliente, token, version, archivos):
            r = original(cliente, token, version, archivos)
            if any(not rel.startswith(ec.CARPETA_DIARIOS) for rel, _s in archivos):
                vistos.append(self._drive())  # lo que Drive muestra tras cada bloque de datos
            return r

        with patch.object(ec.ClienteEstado, "confirmar", confirmar):
            lease.cerrar()
        self.assertGreaterEqual(len(vistos), 3, "varios bloques")
        for drive in vistos:
            self.assertIn(set(drive.values()), ({"v0"}, {"v1"}), drive)
            self.assertEqual(set(drive.values()), {"v0"}, "Drive no cambia hasta confirmar el último bloque")
        self.assertEqual(set(self._drive().values()), {"v1"})
        self.assertFalse((self.casa.local / "publicacion_pendiente.json").exists())

    def test_corte_entre_bloques_drive_queda_entera_tras_la_siguiente_alineacion(self):
        lease = self.casa.lease()
        self._escribir_lote(lease)
        datos, original = [0], ec.ClienteEstado.confirmar

        def confirmar(cliente, token, version, archivos):
            if any(not rel.startswith(ec.CARPETA_DIARIOS) for rel, _s in archivos):
                datos[0] += 1
                if datos[0] == 2:
                    raise SystemExit("corte entre bloques")
            return original(cliente, token, version, archivos)

        with patch.object(ec.ClienteEstado, "confirmar", confirmar):
            with self.assertRaises(SystemExit):
                lease.custodia.confirmar(lease)
        lease.custodia.detener()
        lease._soltar_turno()
        lease.lease_token = ""
        self.assertEqual(set(self._drive().values()), {"v0"}, "nada a medias en Drive tras el corte")
        vigentes = self.cloud._vigentes()
        self.assertTrue(all(vigentes[rel][0] == sha(b"v0") for rel in ESTADO), "estado operativo intacto en Cloud")
        self.cloud.avanzar(3)
        with self.casa.lease() as siguiente:
            self.assertTrue(siguiente.adquirir(), siguiente.motivo)
            self.assertGreaterEqual(siguiente.custodia.resumen["pendiente_confirmado"], 1)
        vigentes = self.cloud._vigentes()
        self.assertTrue(all(vigentes[rel][0] == sha(b"v1") for rel in SEGMENTOS + ESTADO))
        self.assertFalse([r for r, (s, _v) in vigentes.items() if r.startswith(ec.CARPETA_DIARIOS) and s])
        self.assertEqual(set(self._drive().values()), {"v1"}, "Drive completa tras la alineación")
