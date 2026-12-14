"""P1 14/12/2026: retención segura de reportes rotativos en la raíz publicada.

Dos equipos aislados (CASA y OFICINA), cada uno con su raíz de trabajo, su
copia de Drive y su LOCALAPPDATA; Cloud simulado con la semántica del Worker
(lease, marca versionada, objetos por huella). Drive se replica a mano para
reproducir sincronización tardía.
"""
from __future__ import annotations

import contextlib
import errno
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from atlas_core import estado_confirmado as ec
from atlas_core import publicacion_reportes as pub
from atlas_core import retencion_reportes as ret
from atlas_core.almacenamiento_portable import escribir_estado_operacion
from tests.test_estado_confirmado import CloudFalsa
from tests.test_publicacion_reportes_p0 import _rel, _reporte
from tests.test_raiz_trabajo_aislada import EquipoAislado, drive_sincroniza

ESTADO = "operacion/actual/estado_operacion.json"
CONFIG = json.dumps({"version": 1, "modo": "rotativo", "conservar": 3})


def carpetas(base: Path) -> list[str]:
    directorio = base / "reportes" / "vigentes"
    return sorted(c.name for c in directorio.iterdir() if c.is_dir()) if directorio.is_dir() else []


def arbol(base: Path) -> dict[str, tuple[int, float]]:
    return {p.relative_to(base).as_posix(): (p.stat().st_size, p.stat().st_mtime)
            for p in base.rglob("*") if p.is_file()}


class DriveEspejo:
    """Google Drive como espejo bidireccional: cada equipo sube lo que creó o
    modificó y lo que borró desde su última sincronización, y recibe altas y
    bajas del servidor; una baja remota no borra un archivo modificado
    localmente (lo vuelve a subir). Sin sincronizar = equipo desconectado."""

    def __init__(self):
        self.servidor: dict[str, bytes] = {}
        self.visto: dict[str, dict[str, bytes]] = {}

    @staticmethod
    def _leer(raiz: Path) -> dict[str, bytes]:
        return {p.relative_to(raiz).as_posix(): p.read_bytes() for p in raiz.rglob("*")
                if p.is_file() and not any(parte.endswith(".tmp") for parte in p.relative_to(raiz).parts)}

    def sincronizar(self, equipo) -> None:
        local, previo = self._leer(equipo.publicada), self.visto.get(equipo.id, {})
        for rel, datos in local.items():
            if previo.get(rel) != datos:
                self.servidor[rel] = datos
        for rel in previo:
            if rel not in local:
                self.servidor.pop(rel, None)
        for rel, datos in self.servidor.items():
            if local.get(rel) != datos:
                destino = equipo.publicada.joinpath(*rel.split("/"))
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(datos)
        for rel, datos in local.items():
            if rel not in self.servidor and previo.get(rel) == datos:
                equipo.publicada.joinpath(*rel.split("/")).unlink()
        for carpeta in sorted((p for p in equipo.publicada.rglob("*") if p.is_dir()), reverse=True):
            if not any(carpeta.iterdir()):
                carpeta.rmdir()
        self.visto[equipo.id] = self._leer(equipo.publicada)

    def carpetas(self) -> set[str]:
        return {rel.split("/")[2] for rel in self.servidor if rel.startswith("reportes/vigentes/") and rel.count("/") >= 3}


@contextlib.contextmanager
def motor_anterior():
    """Motor 218e3ca (sin retención): se anulan exactamente los caminos que
    d348adc agrega o cambia. Poda local sin registro, custodia sin bajas en
    la publicada, publicar/traer sin filtro, sin reintento por espacio."""
    with patch.object(pub, "_publicada_del_turno", return_value=None), \
            patch.object(ret, "registrar_bajas", return_value={}), \
            patch.object(ec.CustodiaEstado, "_aplicar_retencion", return_value={}), \
            patch.object(ec.CustodiaEstado, "_retencion_bajo_turno", return_value={}), \
            patch.object(ec.CustodiaEstado, "_carpetas_dadas_de_baja", return_value=set()):
        yield


class _BaseRetencion(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.cloud = CloudFalsa()
        self.casa = EquipoAislado(self.base, "casa", self.cloud)
        self.oficina = EquipoAislado(self.base, "oficina", self.cloud)
        self.reloj = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
        self._parches = [
            patch("atlas_core.escritor_operativo._json", side_effect=self.cloud.json),
            patch.object(ec.ClienteEstado, "_crudo", lambda c, h, **kw: self.cloud.crudo(c, h, **kw)),
            patch.object(pub, "_ahora", lambda: self.reloj.isoformat()),
            patch.object(ret, "_ahora", lambda: self.reloj),
        ]
        for p in self._parches:
            p.start()
        for equipo in (self.casa, self.oficina):
            config = equipo.raiz / "reportes" / "vigentes" / "publicacion.json"
            config.parent.mkdir(parents=True)
            config.write_text(CONFIG, encoding="utf-8")
        pub._CAPTURADAS_EN_PROCESO.clear()
        self.ultimo = None

    def tearDown(self):
        for p in self._parches:
            p.stop()
        ec._activas.clear()
        pub._CAPTURADAS_EN_PROCESO.clear()
        self._tmp.cleanup()

    # ------------------------------------------------------------ utilidades
    def turno(self, equipo, accion=None):
        """Un ciclo (proceso nuevo) con lease; ``accion`` escribe en el turno."""
        self.cloud.avanzar(11 if self.ultimo not in (None, equipo) else 3)
        self.ultimo = equipo
        pub._CAPTURADAS_EN_PROCESO.clear()
        with equipo.lease() as lease:
            self.assertTrue(lease.adquirir(), lease.motivo)
            if accion is not None:
                accion(equipo)
        pub._CAPTURADAS_EN_PROCESO.clear()
        return lease

    def publicar(self, equipo, nombre, *, horas=2):
        def accion(eq):
            carpeta = _reporte(pub.ruta_reporte_automatico(eq.raiz, nombre), [_rel(nombre)])
            escribir_estado_operacion(reporte_vigente=carpeta, raiz=eq.raiz)
        self.reloj += timedelta(hours=horas)
        return self.turno(equipo, accion)

    def historial_sin_retencion(self, equipo, cantidad, prefijo="h", horas=2):
        """Estado real antes de la corrección: la poda local borra sin
        registro y la publicada acumula todo."""
        with patch.object(pub, "_publicada_del_turno", return_value=None), \
                patch.object(ret, "registrar_bajas", return_value={}), \
                patch.object(ec.CustodiaEstado, "_aplicar_retencion", return_value={}):
            for i in range(cantidad):
                self.publicar(equipo, f"{prefijo}{i:02d}", horas=horas)

    def registro_confirmado(self) -> dict:
        sha = self.cloud._vigentes().get(ret.RUTA_REGISTRO, (None,))[0]
        return json.loads(self.cloud.objetos[sha]) if sha else {"bajas": {}}

    def vigente_publicado(self, equipo) -> str:
        return json.loads(equipo.publicado(ESTADO))["reporte_vigente"].rsplit("/", 1)[-1]


class RetencionDrive(_BaseRetencion):
    def test_atraso_en_drive_se_registra_antes_y_se_borra_tras_confirmar(self):
        self.historial_sin_retencion(self.casa, 15, horas=30)  # un reporte por día y algo
        self.assertEqual(len(carpetas(self.casa.publicada)), 15)
        self.assertEqual(len(carpetas(self.casa.raiz)), 3)
        self.publicar(self.casa, "n00")
        confirmadas = self.registro_confirmado()["bajas"]
        # Límite por turno: 5 candidatas de Drive + la poda local; todas
        # confirmadas en Cloud y ya fuera de Drive.
        origenes = [e["origen"] for e in confirmadas.values()]
        self.assertEqual((origenes.count("publicada"), origenes.count("trabajo")), (ret.LIMITE_POR_TURNO, 1))
        for rel in confirmadas:
            self.assertFalse((self.casa.publicada / rel).exists(), rel)
        # Ciclos siguientes: termina el atraso. Drive queda como la raíz de
        # trabajo: las ``conservar`` (3) publicaciones más recientes, vigente incluida.
        self.publicar(self.casa, "n01")
        self.publicar(self.casa, "n02", horas=30)
        self.publicar(self.casa, "n03", horas=30)
        publicadas = carpetas(self.casa.publicada)
        self.assertEqual(publicadas, ["n01", "n02", "n03"])
        self.assertEqual(carpetas(self.casa.raiz), publicadas)
        self.assertEqual(self.vigente_publicado(self.casa), "n03")
        self.assertTrue((self.casa.publicada / "reportes/vigentes/n03/viajes.csv").is_file())
        # El registro también llega a Drive (ruta custodiada publicada).
        self.assertTrue(self.casa.publicado(ret.RUTA_REGISTRO))

    def test_antiguedad_minima_y_recientes_se_conservan(self):
        self.historial_sin_retencion(self.casa, 8)  # cada 2 h: h00..h07
        self.publicar(self.casa, "n00", horas=10)
        bajas = self.registro_confirmado()["bajas"]
        # Las de la poda local (este equipo, ya confirmadas) siguen su
        # política; las que sólo están en Drive exigen 24 h de antigüedad
        # (otro equipo puede seguir subiéndolas).
        for rel, entrada in bajas.items():
            if entrada["origen"] == "publicada":
                publicado = datetime.fromisoformat(entrada["publicado_en"])
                self.assertGreaterEqual(self.reloj - publicado, ret.ANTIGUEDAD_MINIMA, rel)
        # n00 a las 34 h; h_i a las 10+2i h: sólo h00 cumple 24 h; h05 la poda local.
        self.assertEqual({r.rsplit("/", 1)[-1]: e["origen"] for r, e in bajas.items()},
                         {"h00": "publicada", "h05": "trabajo"})
        self.assertEqual(carpetas(self.casa.publicada), ["h01", "h02", "h03", "h04", "h06", "h07", "n00"])

    def test_sin_registro_no_se_borra_nada_y_la_operacion_sigue(self):
        self.historial_sin_retencion(self.casa, 6)
        locales = carpetas(self.casa.raiz)
        with patch.object(ret, "registrar_bajas", side_effect=OSError(errno.ENOSPC, "disco lleno")):
            self.publicar(self.casa, "n00", horas=30)
        self.assertEqual(self.vigente_publicado(self.casa), "n00")  # publicar no se bloquea
        self.assertEqual(len(carpetas(self.casa.publicada)), 7)  # Drive intacto
        self.assertTrue(set(locales) <= set(carpetas(self.casa.raiz)))  # local tampoco borró
        self.assertEqual(self.registro_confirmado()["bajas"], {})

    def test_drive_ilegible_no_impide_la_poda_local_registrada(self):
        self.historial_sin_retencion(self.casa, 6)
        with patch.object(ret, "evaluar_publicada", side_effect=OSError("G: desmontada")):
            self.publicar(self.casa, "n00", horas=30)
        bajas = self.registro_confirmado()["bajas"]
        self.assertEqual({e["origen"] for e in bajas.values()}, {"trabajo"})
        self.assertEqual(len(carpetas(self.casa.raiz)), 3)

    def test_registro_no_confirmado_nunca_borra_en_drive(self):
        self.historial_sin_retencion(self.casa, 12)
        # Turno cae antes de confirmar (equipo apagado): Cloud no confirma.
        with patch.object(ec.CustodiaEstado, "confirmar", side_effect=RuntimeError("corte de energía")):
            self.publicar(self.casa, "n00", horas=30)
        self.assertTrue(ret.leer_registro(self.casa.raiz)["bajas"])  # escrito localmente...
        self.assertEqual(self.registro_confirmado()["bajas"], {})  # ...pero no confirmado
        self.assertEqual(len(carpetas(self.casa.publicada)), 12)
        # OFICINA releva: la marca vigente no tiene bajas, nada se borra en su Drive.
        drive_sincroniza(self.casa.publicada, self.oficina.publicada)
        self.cloud.avanzar(5)
        self.turno(self.oficina)
        self.assertEqual(len(carpetas(self.oficina.publicada)), 12)
        # CASA vuelve: su registro sin confirmar se descarta y el ciclo normal lo rehace.
        self.publicar(self.casa, "n01", horas=1)
        self.assertTrue(self.registro_confirmado()["bajas"])
        for rel in self.registro_confirmado()["bajas"]:
            self.assertFalse((self.casa.publicada / rel).exists())

    def test_interrupcion_al_borrar_se_reanuda_y_no_se_recupera(self):
        self.historial_sin_retencion(self.casa, 12)
        real = shutil.rmtree
        cortes = []

        def rmtree_con_corte(ruta, *a, **kw):
            if ret.SUFIJO_BAJA in str(ruta) and not cortes:
                cortes.append(ruta)
                raise OSError("proceso interrumpido")
            return real(ruta, *a, **kw)

        with patch.object(ret.shutil, "rmtree", rmtree_con_corte):
            self.publicar(self.casa, "n00", horas=30)
        apartadas = [p.name for p in (self.casa.publicada / "reportes/vigentes").iterdir() if p.name.endswith(ret.SUFIJO_BAJA)]
        self.assertEqual(len(apartadas), 1)
        # Raíz de trabajo nueva en CASA (p. ej. reinstalación): no trae bajas ni apartadas.
        shutil.rmtree(self.casa.raiz / "reportes" / "vigentes")
        resumen = self.turno(self.casa).custodia.resumen
        self.assertTrue(resumen["retencion_publicada"]["borradas"])  # reanudada al alinear
        self.assertFalse([p for p in (self.casa.publicada / "reportes/vigentes").iterdir() if p.name.endswith(ret.SUFIJO_BAJA)])
        bajas = ret.nombres_dados_de_baja(self.casa.raiz)
        self.assertFalse(bajas & set(carpetas(self.casa.raiz)))
        self.assertIn("n00", carpetas(self.casa.raiz))  # el vigente sí se trae

    def test_sincronizacion_tardia_de_drive_en_oficina(self):
        self.historial_sin_retencion(self.casa, 12)
        drive_sincroniza(self.casa.publicada, self.oficina.publicada)  # OFICINA ve todo
        self.publicar(self.casa, "n00", horas=30)
        bajas = set(self.registro_confirmado()["bajas"])
        # Drive todavía no le replicó a OFICINA los borrados de CASA.
        self.assertTrue(all((self.oficina.publicada / rel).exists() for rel in bajas))
        shutil.rmtree(self.oficina.raiz / "reportes" / "vigentes")  # nada local: lo trae de Drive
        resumen = self.turno(self.oficina).custodia.resumen
        # El registro le llega por Cloud: aplica las bajas en su vista de Drive
        # y no recupera ninguna carpeta dada de baja.
        self.assertEqual(len(resumen["retencion_publicada"]["borradas"]), len(bajas))
        self.assertFalse(any((self.oficina.publicada / rel).exists() for rel in bajas))
        self.assertFalse({r.rsplit("/", 1)[-1] for r in bajas} & set(carpetas(self.oficina.raiz)))
        # Drive de CASA recibe tarde una copia vieja (un equipo desconectado
        # vuelve a subirla): la siguiente alineación la vuelve a dar de baja.
        viejo = sorted(bajas)[0]
        shutil.copytree(self.casa.raiz / "reportes" / "vigentes" / "n00", self.casa.publicada / viejo)
        self.cloud.avanzar(11)
        self.turno(self.casa)
        self.assertFalse((self.casa.publicada / viejo).exists())

    def test_no_se_republica_una_carpeta_dada_de_baja(self):
        self.historial_sin_retencion(self.casa, 12)
        self.publicar(self.casa, "n00", horas=30)
        viejo = sorted(self.registro_confirmado()["bajas"])[0]
        # Un escritor desfasado reescribe una carpeta dada de baja en su turno.
        def reescribir(eq):
            destino = eq.raiz.joinpath(*viejo.split("/"))
            destino.mkdir(parents=True, exist_ok=True)
            (destino / "viajes.csv").write_text("reescrito", encoding="utf-8")
        self.turno(self.casa, reescribir)
        self.assertFalse((self.casa.publicada / viejo).exists())

    def test_vigente_y_manifiesto_ilegible_protegidos(self):
        self.historial_sin_retencion(self.casa, 6)
        # Registro forzado (confirmado) que nombra el vigente: nunca se borra.
        vigente = f"reportes/vigentes/{self.vigente_publicado(self.casa)}"
        self.reloj += timedelta(days=2)
        self.turno(self.casa, lambda eq: ret.registrar_bajas(eq.raiz, {vigente: {"origen": "prueba"}}))
        self.turno(self.casa)
        self.assertTrue((self.casa.publicada / vigente / "viajes.csv").is_file())
        # Manifiesto publicado ilegible: no se borra nada.
        (self.casa.publicada / ESTADO).write_text("{roto", encoding="utf-8")
        protegidas = ret.protegidas(self.casa.raiz, self.casa.publicada)
        self.assertIn(ret.ILEGIBLE, protegidas)
        self.assertEqual(ret.aplicar_bajas(self.casa.raiz, self.casa.publicada)["borradas"], [])

    def test_sin_marcador_o_sin_evidencia_nunca_son_candidatas(self):
        self.historial_sin_retencion(self.casa, 6)
        vigentes = self.casa.publicada / "reportes" / "vigentes"
        _reporte(vigentes / "sin_marcador", [_rel("x")])
        sin_captura = _reporte(vigentes / "sin_captura", [_rel("y")])
        (sin_captura / pub.MARCADOR).write_text(json.dumps({"publicado_en": "2026-01-01T00:00:00+00:00",
                                                            "capturado": False}), encoding="utf-8")
        sin_evidencia = _reporte(vigentes / "sin_evidencia", [_rel("no-registrada")])
        (sin_evidencia / pub.MARCADOR).write_text(json.dumps({"publicado_en": "2026-01-01T00:00:00+00:00",
                                                              "capturado": True}), encoding="utf-8")
        self.reloj += timedelta(days=3)
        evaluacion = ret.evaluar_publicada(self.casa.raiz, self.casa.publicada)
        self.assertIn("sin_marcador", evaluacion["protegidas"]["sin_marcador"])
        self.assertIn("sin_captura", evaluacion["protegidas"]["evidencia_solo_aqui"])
        self.assertIn("sin_evidencia", evaluacion["protegidas"]["evidencia_no_registrada"])
        self.publicar(self.casa, "n00")
        for nombre in ("sin_marcador", "sin_captura", "sin_evidencia"):
            self.assertTrue((vigentes / nombre).is_dir(), nombre)

    def test_custodia_y_diarios_intactos_y_recuperacion_en_curso_no_poda(self):
        self.historial_sin_retencion(self.casa, 12)
        custodia_antes = {r: s for r, (s, _v) in self.cloud._vigentes().items() if ec.es_ruta_custodia(r)}
        diario_publicado = self.casa.publicada / ".atlas_custodia" / "diarios" / "pc-x" / "9145.json"
        diario_publicado.parent.mkdir(parents=True)
        diario_publicado.write_text("{}", encoding="utf-8")
        # Recuperación de un diario ajeno en curso: no se evalúa Drive (sólo
        # la poda local de este equipo queda registrada).
        with patch.object(pub, "_publicada_del_turno", return_value=None):
            self.publicar(self.casa, "n00", horas=30)
        self.assertEqual({e["origen"] for e in self.registro_confirmado()["bajas"].values()}, {"trabajo"})
        self.publicar(self.casa, "n01")
        self.assertTrue(diario_publicado.is_file())
        despues = {r: s for r, (s, _v) in self.cloud._vigentes().items() if ec.es_ruta_custodia(r)}
        self.assertEqual({r for r in custodia_antes if custodia_antes[r]}, {r for r in despues if despues[r]} & set(custodia_antes))
        custodia = self.casa.lease().custodia
        custodia._recuperacion = {"x": None}
        self.assertEqual(custodia._retencion_bajo_turno(), {})

    def test_turno_de_drive_ocupado_no_bloquea_y_se_reintenta(self):
        self.historial_sin_retencion(self.casa, 12)
        # Otro proceso (Desktop, un PULL solapado) tiene tomado el turno de G:
        # durante todo el ciclo: ni publicación ni retención, sin error.
        with patch.object(ec.CustodiaEstado, "_turno_publicada",
                          side_effect=ec.EstadoNoVerificado("turno de la raíz publicada no disponible")):
            self.publicar(self.casa, "n00", horas=30)
        bajas = set(self.registro_confirmado()["bajas"])
        self.assertTrue(bajas)  # registro confirmado en Cloud igualmente
        self.assertTrue(all((self.casa.publicada / r).exists() for r in bajas))
        self.turno(self.casa)  # siguiente ciclo con G: libre: publica y aplica
        self.assertEqual(self.vigente_publicado(self.casa), "n00")
        self.assertFalse(any((self.casa.publicada / r).exists() for r in bajas))

    def test_alternancia_casa_oficina_con_drive_compartido(self):
        self.historial_sin_retencion(self.casa, 10, horas=30)
        drive_sincroniza(self.casa.publicada, self.oficina.publicada)
        shutil.rmtree(self.oficina.raiz / "reportes" / "vigentes")
        for ciclo in range(6):
            equipo, otro = (self.casa, self.oficina) if ciclo % 2 else (self.oficina, self.casa)
            self.publicar(equipo, f"{equipo.id[3]}{ciclo}", horas=30)
            # Drive replica en ambos sentidos (altas y bajas) antes del ciclo siguiente.
            for a, b in ((equipo, otro), (otro, equipo)):
                for nombre in set(carpetas(b.publicada)) - set(carpetas(a.publicada)):
                    if nombre in ret.nombres_dados_de_baja(equipo.raiz):
                        shutil.rmtree(b.publicada / "reportes" / "vigentes" / nombre)
            drive_sincroniza(equipo.publicada, otro.publicada)
        for equipo in (self.casa, self.oficina):
            publicadas = carpetas(equipo.publicada)
            self.assertIn(self.vigente_publicado(equipo), publicadas)
            self.assertFalse(set(publicadas) & ret.nombres_dados_de_baja(equipo.raiz))
            self.assertLessEqual(len(publicadas), 5, publicadas)
        self.assertFalse(any(n.startswith("h") for n in carpetas(self.casa.publicada)))

    def test_concurrencia_solo_el_titular_del_lease_registra_y_borra(self):
        self.historial_sin_retencion(self.casa, 12)
        drive_sincroniza(self.casa.publicada, self.oficina.publicada)
        self.cloud.avanzar(11)
        with self.casa.lease() as lease_casa:
            self.assertTrue(lease_casa.adquirir())
            lease_oficina = self.oficina.lease()
            self.assertFalse(lease_oficina.adquirir())  # Cloud: un solo escritor
            lease_oficina.cerrar()
            self.assertEqual(len(carpetas(self.oficina.publicada)), 12)
        # Sin lease, la poda no conoce la publicada (no registra bajas de Drive).
        self.assertIsNone(pub._publicada_del_turno(self.oficina.raiz))

    def test_drive_sin_espacio_libera_historicos_y_publica_el_vigente(self):
        self.historial_sin_retencion(self.casa, 12)
        original = ec.CustodiaEstado._escribir_publicada
        limite = 6

        def drive_lleno(custodia, rel, datos):
            if rel.startswith("reportes/vigentes/") and len(carpetas(custodia.publicada)) > limite \
                    and not (custodia.publicada / rel).parent.exists():
                raise OSError(errno.ENOSPC, "No queda espacio en el dispositivo")
            return original(custodia, rel, datos)

        with patch.object(ec.CustodiaEstado, "_escribir_publicada", drive_lleno), \
                patch.object(ec.CustodiaEstado, "_aplicar_retencion", return_value={}):
            self.publicar(self.casa, "n00", horas=30)
        self.assertEqual(self.vigente_publicado(self.casa), "n00")
        self.assertTrue((self.casa.publicada / "reportes/vigentes/n00/viajes.csv").is_file())
        self.assertLessEqual(len(carpetas(self.casa.publicada)), limite + 1)

    def test_compactacion_del_registro(self):
        self.historial_sin_retencion(self.casa, 14)
        self.publicar(self.casa, "n00", horas=30)
        self.publicar(self.casa, "n01")
        total = len(self.registro_confirmado()["bajas"])
        self.assertGreater(total, 0)
        self.reloj += ret.GRACIA_REGISTRO + timedelta(days=1)
        self.publicar(self.casa, "n02")
        restantes = self.registro_confirmado()["bajas"]
        for rel, entrada in restantes.items():
            reciente = self.reloj - datetime.fromisoformat(entrada["registrada_en"]) < ret.GRACIA_REGISTRO
            self.assertTrue(reciente or (self.casa.publicada / rel).exists() or (self.casa.raiz / rel).exists(), rel)
        self.assertLess(len(restantes), total + 3)
        self.assertEqual([e for e in restantes.values()
                          if self.reloj - datetime.fromisoformat(e["registrada_en"]) >= ret.GRACIA_REGISTRO], [])

    def test_multiempresa_registro_ajeno_se_ignora(self):
        otra = self.base / "Atlas_empresas" / "andes"
        (otra / "operacion" / "retencion").mkdir(parents=True)
        (otra / ret.RUTA_REGISTRO).write_text(json.dumps({
            "version": 1, "empresa_id": "mbt", "bajas": {"reportes/vigentes/x": {}}}), encoding="utf-8")
        leido = ret.leer_registro(otra)
        self.assertEqual(leido["empresa_id"], "andes")
        self.assertEqual(leido["bajas"], {})
        self.assertEqual(leido["error"], "REGISTRO_DE_OTRA_EMPRESA")
        with self.assertRaises(OSError):
            ret.registrar_bajas(otra, {"reportes/vigentes/y": {}})
        self.assertIn("mbt", (otra / ret.RUTA_REGISTRO).read_text(encoding="utf-8"))  # no se pisa

    def test_rutas_invalidas_nunca_se_registran_ni_borran(self):
        for malo in ("../x", "a/b", ".atlas_custodia", "x.tmp", "", "."):
            self.assertFalse(ret.nombre_valido(malo), malo)
        r = ret.registrar_bajas(self.casa.raiz, {"reportes/vigentes/../../.atlas_custodia": {}, "operacion/x": {}})
        self.assertEqual(r["nuevas"], [])

    def test_simulacion_no_escribe_e_informa_espacio(self):
        self.historial_sin_retencion(self.casa, 15)
        self.reloj += timedelta(days=2)
        antes_trabajo, antes_publicada = arbol(self.casa.raiz), arbol(self.casa.publicada)
        simulacion = ret.simular(self.casa.raiz, self.casa.publicada)
        self.assertEqual(arbol(self.casa.raiz), antes_trabajo)
        self.assertEqual(arbol(self.casa.publicada), antes_publicada)
        self.assertEqual(simulacion["carpetas_publicadas"], 15)
        self.assertEqual(simulacion["candidatas"], 15 - 3)  # vigente + 2 recientes, las 3 locales
        self.assertEqual(simulacion["protegidas"], {"vigente_o_en_publicacion": 1, "recientes": 2})
        self.assertGreater(simulacion["bytes_recuperables"], 0)
        self.assertEqual(simulacion["archivos_recuperables"], 2 * simulacion["candidatas"])  # viajes.csv + marcador
        self.assertEqual(simulacion["turnos_estimados"], -(-12 // ret.LIMITE_POR_TURNO))

    def test_cli_simulacion(self):
        import contextlib
        import io
        import publicacion_reportes as cli
        self.historial_sin_retencion(self.casa, 8, horas=30)
        antes = arbol(self.casa.publicada)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = cli.main(["--raiz", str(self.casa.raiz), "--simular-retencion",
                               "--raiz-publicada", str(self.casa.publicada)])
        self.assertEqual(codigo, 0)
        resultado = json.loads(salida.getvalue())
        self.assertEqual((resultado["carpetas_publicadas"], resultado["candidatas"]), (8, 5))
        self.assertNotIn("detalle_candidatas", resultado)
        self.assertEqual(arbol(self.casa.publicada), antes)
        with contextlib.redirect_stdout(io.StringIO()), \
                patch("atlas_core.raiz_publicada.configuracion", return_value=None):
            self.assertEqual(cli.main(["--raiz", str(self.casa.raiz), "--simular-retencion"]), 2)
        # El proceso redirige la publicada a la de trabajo: se recupera la configurada.
        with contextlib.redirect_stdout(salida := io.StringIO()), \
                patch("atlas_core.raiz_publicada.configuracion", return_value=self.casa.config):
            self.assertEqual(cli.main(["--raiz", str(self.casa.raiz), "--simular-retencion",
                                       "--raiz-publicada", str(self.casa.raiz)]), 0)
        self.assertEqual(json.loads(salida.getvalue())["raiz_publicada"], str(self.casa.publicada))


class ConvivenciaOficina(_BaseRetencion):
    """Cierre 14/12: CASA con retención, OFICINA con Motor anterior o
    desconectada más que la gracia del registro. Drive es un espejo."""

    def setUp(self):
        super().setUp()
        self.drive = DriveEspejo()
        self.dadas_de_baja: set[str] = set()

    def sync(self, *equipos):
        for equipo in equipos or (self.casa, self.oficina):
            self.drive.sincronizar(equipo)

    def publicar_casa(self, nombre, horas=30):
        self.sync(self.casa)
        self.publicar(self.casa, nombre, horas=horas)
        self.dadas_de_baja |= ret.nombres_dados_de_baja(self.casa.raiz)
        self.sync(self.casa)

    def preparar_atraso(self):
        self.historial_sin_retencion(self.casa, 12, horas=30)
        self.sync(self.casa, self.oficina)
        # OFICINA operó antes: conserva copias locales de esas publicaciones.
        shutil.copytree(self.oficina.publicada / "reportes" / "vigentes", self.oficina.raiz / "reportes" / "vigentes",
                        dirs_exist_ok=True)

    def comprobar_sin_reaparicion(self):
        self.assertTrue(self.dadas_de_baja)
        self.assertFalse(self.dadas_de_baja & self.drive.carpetas())
        for equipo in (self.casa, self.oficina):
            self.assertFalse(self.dadas_de_baja & set(carpetas(equipo.publicada)), equipo.id)
        self.assertFalse(self.dadas_de_baja & set(carpetas(self.casa.raiz)))
        vigente = self.vigente_publicado(self.casa)
        self.assertIn(vigente, self.drive.carpetas())
        self.assertTrue((self.casa.publicada / "reportes" / "vigentes" / vigente / "viajes.csv").is_file())

    def test_oficina_con_motor_anterior_no_republica_ni_recupera(self):
        self.preparar_atraso()
        for i in range(3):
            self.publicar_casa(f"c{i}")
        self.assertGreaterEqual(len(self.dadas_de_baja), 10)
        # OFICINA (Motor anterior) toma turnos ANTES de que Drive le replique
        # las bajas y con su raíz de reportes perdida: trae todo de su Drive.
        shutil.rmtree(self.oficina.raiz / "reportes" / "vigentes")
        with motor_anterior():
            self.turno(self.oficina)
            self.assertTrue(self.dadas_de_baja & set(carpetas(self.oficina.raiz)))  # recuperadas localmente
            config = self.oficina.raiz / "reportes" / "vigentes" / "publicacion.json"
            config.write_text(CONFIG, encoding="utf-8")
            for i in range(3):
                self.publicar(self.oficina, f"o{i}", horas=30)
        self.sync(self.oficina, self.casa, self.oficina)
        for i in range(3, 6):
            self.publicar_casa(f"c{i}")
            with motor_anterior():
                self.sync(self.oficina)
                self.publicar(self.oficina, f"o{i}", horas=30)
                self.sync(self.oficina)
        self.sync(self.casa, self.oficina)
        self.comprobar_sin_reaparicion()
        # El Motor anterior nunca subió una carpeta antigua: sólo las suyas nuevas.
        self.assertFalse(self.dadas_de_baja & set(carpetas(self.oficina.publicada)))

    def _oficina_desconectada(self, anterior: bool):
        self.preparar_atraso()
        self.publicar_casa("c0")
        primeras = set(self.dadas_de_baja)
        # OFICINA queda desconectada (sin Drive ni turnos) mientras CASA opera
        # más de 7 días: el registro compacta las bajas ya ausentes.
        for dia in range(1, 10):
            self.publicar_casa(f"c{dia}", horas=24)
        olvidadas = primeras - ret.nombres_dados_de_baja(self.casa.raiz)
        self.assertTrue(olvidadas, "la compactación debe haber olvidado bajas")
        self.assertTrue(olvidadas <= set(carpetas(self.oficina.publicada)))  # Drive de OFICINA desactualizado
        self.assertTrue(olvidadas <= set(carpetas(self.oficina.raiz)))
        # Reconecta: el PULL corre antes de que Drive termine de sincronizar.
        contexto = motor_anterior() if anterior else contextlib.nullcontext()
        with contexto:
            self.turno(self.oficina)
            self.publicar(self.oficina, "o0", horas=1)
            self.sync(self.oficina)
            self.publicar(self.oficina, "o1", horas=1)
            self.sync(self.oficina)
        for i in range(3):
            self.publicar_casa(f"d{i}", horas=2)
        self.sync(self.casa, self.oficina)
        self.comprobar_sin_reaparicion()

    def test_oficina_desconectada_mas_de_7_dias_motor_nuevo(self):
        self._oficina_desconectada(anterior=False)

    def test_oficina_desconectada_mas_de_7_dias_motor_anterior(self):
        self._oficina_desconectada(anterior=True)

    def test_reaparicion_por_resubida_de_drive_tras_compactar_se_vuelve_a_dar_de_baja(self):
        # Fuera del Motor: un cliente de Drive que reinicia su caché vuelve a
        # subir copias viejas. Sin registro (ya compactado) son candidatas
        # comunes otra vez: nunca entran a la raíz de trabajo de CASA y salen
        # de Drive en los turnos siguientes, respetando el límite por turno.
        self.preparar_atraso()
        self.publicar_casa("c0")
        primeras = set(self.dadas_de_baja)
        for dia in range(1, 10):
            self.publicar_casa(f"c{dia}", horas=24)
        olvidadas = primeras - ret.nombres_dados_de_baja(self.casa.raiz)
        self.assertTrue(olvidadas)
        self.drive.visto[self.oficina.id] = {}  # caché perdida: todo lo local es "nuevo"
        self.sync(self.oficina, self.casa)
        self.assertTrue(olvidadas <= set(carpetas(self.casa.publicada)))
        for i in range(-(-len(olvidadas) // ret.LIMITE_POR_TURNO) + 1):
            self.publicar_casa(f"e{i}", horas=2)
            self.assertFalse(olvidadas & set(carpetas(self.casa.raiz)))
        self.sync(self.oficina, self.casa)
        self.assertFalse(olvidadas & self.drive.carpetas())


if __name__ == "__main__":
    unittest.main()
