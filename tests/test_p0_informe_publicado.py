"""P0 02/12/2026 (CASA): Desktop abría con «Carga tu archivo de viajes».

La raíz publicada (G:) recibió ``estado_operacion.json`` apuntando a
``reportes/vigentes/accion_operacional_20261202_182150_657165``, pero esa
carpeta nunca llegó: el manifiesto (custodiado) se reintentaba al alinear y
la carpeta del reporte (no custodiada) se descartaba tras un warning.

Invariante: la publicada nunca recibe un estado_operacion.json cuyo reporte
no esté publicado; y si ya lo tiene (estado anterior a la corrección), la
siguiente alineación lo repara.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from atlas_core import estado_confirmado as ec
from tests.test_estado_confirmado import CATALOGO, CloudFalsa
from tests.test_raiz_trabajo_aislada import DATASET, EquipoAislado

ESTADO = "operacion/actual/estado_operacion.json"


def manifiesto(carpeta: str) -> str:
    return json.dumps({"schema_version": 1, "reporte_vigente": carpeta,
                       "dataset_operacional": DATASET}, ensure_ascii=False)


class InformePublicado(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cloud = CloudFalsa()
        self.casa = EquipoAislado(Path(self._tmp.name), "casa", self.cloud)
        self._parches = [patch("atlas_core.escritor_operativo._json", side_effect=self.cloud.json),
                         patch.object(ec.ClienteEstado, "_crudo", lambda c, h, **kw: self.cloud.crudo(c, h, **kw))]
        for p in self._parches:
            p.start()
        self.r1 = "reportes/vigentes/r1"
        self.turno({DATASET: "archivo;g\ng1;1\n", f"{self.r1}/viajes.csv": "v1",
                    f"{self.r1}/documentos_sin_transporte.csv": "s1", ESTADO: manifiesto(self.r1)})

    def tearDown(self):
        for p in self._parches:
            p.stop()
        ec._activas.clear()
        self._tmp.cleanup()

    def turno(self, escrituras):
        self.cloud.avanzar(3)
        with self.casa.lease() as lease:
            self.assertTrue(lease.adquirir(), lease.motivo)
            for rel, texto in escrituras.items():
                self.casa.escribir(rel, texto)
        return lease

    def alinear(self):
        self.cloud.avanzar(3)
        with self.casa.lease() as lease:
            self.assertTrue(lease.adquirir(), lease.motivo)
            return lease.custodia.resumen

    def apunta_a_reporte_publicado(self):
        carpeta = json.loads(self.casa.publicado(ESTADO))["reporte_vigente"]
        return self.casa.publicado(f"{carpeta}/viajes.csv") is not None

    # ------------------------------------------------------------------
    def test_turno_normal_publica_reporte_y_manifiesto(self):
        self.assertEqual(self.casa.publicado(f"{self.r1}/viajes.csv"), "v1")
        self.assertEqual(self.casa.publicado(f"{self.r1}/documentos_sin_transporte.csv"), "s1")
        self.assertTrue(self.apunta_a_reporte_publicado())

    def test_reporte_que_no_se_publica_retiene_el_manifiesto_y_se_reintenta(self):
        # Defecto real: la publicación del turno falla entera (turno de G:
        # ocupado) y la siguiente alineación sólo reintentaba el manifiesto.
        r2 = "reportes/vigentes/r2"
        with patch.object(ec.CustodiaEstado, "_turno_publicada", side_effect=ec.EstadoNoVerificado("ocupado")):
            self.turno({f"{r2}/viajes.csv": "v2", ESTADO: manifiesto(r2)})
        self.assertEqual(json.loads(self.casa.publicado(ESTADO))["reporte_vigente"], self.r1)
        self.alinear()
        self.assertEqual(json.loads(self.casa.publicado(ESTADO))["reporte_vigente"], r2)
        self.assertEqual(self.casa.publicado(f"{r2}/viajes.csv"), "v2")
        self.assertTrue(self.apunta_a_reporte_publicado())

    def test_fallo_solo_al_copiar_el_reporte_no_publica_el_manifiesto(self):
        r2 = "reportes/vigentes/r2"
        original = ec.CustodiaEstado._escribir_publicada

        def escribir(custodia, rel, datos):
            if rel.startswith(r2):
                raise OSError("Drive sin espacio")
            return original(custodia, rel, datos)

        with patch.object(ec.CustodiaEstado, "_escribir_publicada", escribir):
            self.turno({f"{r2}/viajes.csv": "v2", ESTADO: manifiesto(r2), CATALOGO: "cat-2"})
        self.assertEqual(json.loads(self.casa.publicado(ESTADO))["reporte_vigente"], self.r1)  # sigue válido
        self.assertEqual(self.casa.publicado(CATALOGO), "cat-2")  # lo demás sí se publica
        self.assertTrue(self.apunta_a_reporte_publicado())
        self.alinear()
        self.assertEqual(json.loads(self.casa.publicado(ESTADO))["reporte_vigente"], r2)
        self.assertTrue(self.apunta_a_reporte_publicado())

    def test_alineacion_repara_publicada_que_ya_apunta_a_reporte_ausente(self):
        # Estado exacto de CASA 02/12: el manifiesto publicado nombra r2,
        # que sólo existe en la raíz de trabajo.
        r2 = "reportes/vigentes/r2"
        with patch.object(ec.CustodiaEstado, "_publicar_carpeta_reporte", lambda c, carpeta: None), \
                patch.object(ec.CustodiaEstado, "_publicar_no_custodiados", lambda c, rels: None):
            self.turno({f"{r2}/viajes.csv": "v2", f"{r2}/documentos_sin_transporte.csv": "s2",
                        ESTADO: manifiesto(r2)})
        self.assertFalse(self.apunta_a_reporte_publicado())
        resumen = self.alinear()
        self.assertTrue(resumen["reporte_publicado_reparado"])
        self.assertEqual(self.casa.publicado(f"{r2}/viajes.csv"), "v2")
        self.assertEqual(self.casa.publicado(f"{r2}/documentos_sin_transporte.csv"), "s2")
        self.assertTrue(self.apunta_a_reporte_publicado())
        self.assertFalse(self.alinear()["reporte_publicado_reparado"])  # ya sano: no hace nada

    def test_turno_caido_recuperado_por_el_pull_publica_tambien_su_reporte(self):
        # Vía real CASA 02/12: desktop_operacion_cli (pid 26084) escribió el
        # reporte y murió sin confirmar; el PULL siguiente del mismo equipo
        # confirmó ese turno desde pendiente.json y publicó sólo el manifiesto.
        r2 = "reportes/vigentes/r2"
        self.cloud.avanzar(3)
        lease = self.casa.lease()
        self.assertTrue(lease.adquirir(), lease.motivo)
        self.casa.escribir(DATASET, "archivo;g\ng1;1\ng2;2\n")
        self.casa.escribir(f"{r2}/viajes.csv", "v2")
        self.casa.escribir(ESTADO, manifiesto(r2))
        lease.custodia.detener()  # el proceso muere: sin confirmar ni publicar
        lease._soltar_turno()
        self.assertEqual(json.loads(self.casa.publicado(ESTADO))["reporte_vigente"], self.r1)
        self.cloud.avanzar(11)
        with self.casa.lease() as pull:
            self.assertTrue(pull.adquirir(), pull.motivo)
            self.assertGreater(pull.custodia.resumen.get("pendiente_confirmado", 0), 0)
        self.assertEqual(self.casa.publicado(DATASET), "archivo;g\ng1;1\ng2;2\n")
        self.assertEqual(json.loads(self.casa.publicado(ESTADO))["reporte_vigente"], r2)
        self.assertTrue(self.apunta_a_reporte_publicado())

    def test_publicada_sana_no_se_toca(self):
        resumen = self.alinear()
        self.assertFalse(resumen["reporte_publicado_reparado"])

    def test_ruta_de_reporte_insegura_no_se_publica(self):
        for valor in ("../fuera", "C:/x/reportes", "operacion/actual", "reportes", "/reportes/x", None, 3):
            self.assertIsNone(ec.carpeta_reporte_vigente(json.dumps({"reporte_vigente": valor}).encode()))
        self.assertEqual(ec.carpeta_reporte_vigente(b'{"reporte_vigente": "reportes/vigentes/a"}'),
                         "reportes/vigentes/a")
        self.assertIsNone(ec.carpeta_reporte_vigente(b"no-json"))


if __name__ == "__main__":
    unittest.main()
