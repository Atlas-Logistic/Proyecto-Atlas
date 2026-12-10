"""P0 10/12: descarga de objetos custodiados con plazo total y avance visible.

OFICINA (hotspot ~1 Mbit/s) restauraba 43 envíos Mobile de 1-3,5 MB: el
Worker respondía cabeceras en <1 s, pero cada cuerpo tardaba 25-90 s y la
alineación no daba señal de avance, por lo que se terminaron ciclos que
estaban avanzando. Además el timeout de urllib es por operación de socket:
un cuerpo que gotea nunca vencía. Todo sintético: sin red real ni Cloud.
"""
from __future__ import annotations

import http.client
import http.server
import json
import socket
import threading
import unittest
from unittest.mock import patch

from atlas_core import escritor_operativo as eo
from atlas_core import estado_confirmado as ec
from tests.test_estado_confirmado import DATASET, CATALOGO, RelevoEstadoConfirmado


class Respuesta:
    """Respuesta HTTP mínima: entrega ``bloques`` y avanza el reloj falso."""

    def __init__(self, bloques, largo, reloj, paso=1.0, error_final=None):
        self.bloques, self.reloj, self.paso, self.error_final = list(bloques), reloj, paso, error_final
        self.headers = {} if largo is None else {"Content-Length": str(largo)}

    def read1(self, _n):
        self.reloj[0] += self.paso
        if self.bloques:
            return self.bloques.pop(0)
        if self.error_final is not None:
            raise self.error_final
        return b""

    def read(self):
        return b'{"estado": "GUARDADO"}'

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def cliente_con_reloj():
    c = ec.ClienteEstado("https://cloud.prueba", "token", 10)
    reloj = [0.0]
    c._reloj = lambda: reloj[0]
    c._dormir = lambda _s: None
    return c, reloj


class LecturaConPlazo(unittest.TestCase):
    def test_plazo_crece_con_el_tamano_y_es_finito(self):
        self.assertEqual(ec.plazo_descarga(0), ec.PLAZO_BASE_DESCARGA)
        tres_mb = ec.plazo_descarga(3_500_000)
        self.assertGreater(tres_mb, 3_500_000 / (95 * 1024) * 3)  # holgura sobre el caudal medido
        self.assertEqual(ec.plazo_descarga(None), ec.PLAZO_MAXIMO_DESCARGA)
        self.assertEqual(ec.plazo_descarga(10**12), ec.PLAZO_MAXIMO_DESCARGA)

    def test_descarga_lenta_dentro_del_plazo_termina_y_avisa_avance(self):
        c, reloj = cliente_con_reloj()
        avisos = []
        c.al_progresar = lambda sha, recibidos, esperado: avisos.append((recibidos, esperado))
        bloques = [b"x" * 100_000] * 30  # 3 MB, un bloque cada 1,2 s (~80 KB/s)
        r = Respuesta(bloques, 3_000_000, reloj, paso=1.2)
        with patch("urllib.request.urlopen", return_value=r):
            datos = c.descargar("a" * 64)
        self.assertEqual(len(datos), 3_000_000)
        self.assertTrue(avisos and all(e == 3_000_000 for _r, e in avisos))
        self.assertEqual([r for r, _e in avisos], sorted(r for r, _e in avisos))

    def test_goteo_que_excede_el_plazo_total_falla_transitorio_y_se_reintenta(self):
        c, reloj = cliente_con_reloj()
        largo = 2_000_000
        plazo = ec.plazo_descarga(largo)

        def lenta(*_a, **_k):  # 1 KB por "segundo": nunca vence el socket, sí el plazo
            return Respuesta([b"y" * 1024] * int(plazo + 10), largo, reloj, paso=1.0)

        with patch("urllib.request.urlopen", side_effect=lenta) as abrir:
            with self.assertRaises(eo.ErrorEscritorOperativo) as error:
                c.descargar("b" * 64)
        self.assertTrue(ec.es_transitorio(error.exception))
        self.assertIsInstance(error.exception.__cause__, ec.DescargaExcedida)
        self.assertEqual(abrir.call_count, len(c.ESPERAS_REINTENTO) + 1)
        self.assertLessEqual(reloj[0], (plazo + 2) * abrir.call_count)

    def test_cuerpo_truncado_se_reintenta_y_luego_se_completa(self):
        c, reloj = cliente_con_reloj()
        corta = Respuesta([b"z" * 60], 100, reloj)
        completa = Respuesta([b"z" * 60, b"z" * 40], 100, reloj)
        with patch("urllib.request.urlopen", side_effect=[corta, completa]) as abrir:
            self.assertEqual(c.descargar("c" * 64), b"z" * 100)
        self.assertEqual(abrir.call_count, 2)

    def test_incomplete_read_de_http_client_es_transitorio(self):
        c, reloj = cliente_con_reloj()
        r = Respuesta([b"k" * 10], 50, reloj, error_final=http.client.IncompleteRead(b"k" * 10, 40))
        with patch("urllib.request.urlopen", return_value=r):
            with self.assertRaises(eo.ErrorEscritorOperativo) as error:
                c.descargar("d" * 64)
        self.assertTrue(ec.es_transitorio(error.exception))

    def test_sin_content_length_usa_plazo_maximo(self):
        c, reloj = cliente_con_reloj()
        r = Respuesta([b"q" * 10, b"q" * 5], None, reloj)
        with patch("urllib.request.urlopen", return_value=r):
            self.assertEqual(c.descargar("e" * 64), b"q" * 15)

    def test_aviso_que_falla_no_interrumpe_la_descarga(self):
        c, reloj = cliente_con_reloj()
        c.al_progresar = lambda *_a: 1 / 0
        r = Respuesta([b"w" * 10] * 5, 50, reloj, paso=ec.AVISO_PROGRESO_DESCARGA)
        with patch("urllib.request.urlopen", return_value=r):
            self.assertEqual(c.descargar("f" * 64), b"w" * 50)

    def test_subida_no_cambia(self):
        c, reloj = cliente_con_reloj()
        r = Respuesta([], None, reloj)
        with patch("urllib.request.urlopen", return_value=r) as abrir:
            c.subir("a" * 64, b"datos", "lease")
        self.assertEqual(abrir.call_args.args[0].get_method(), "PUT")


class _Servidor(http.server.BaseHTTPRequestHandler):
    modo = "normal"
    cuerpo = b"0123456789" * 20_000  # 200 KB

    def log_message(self, *_a):
        pass

    def do_GET(self):
        datos = self.cuerpo
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        try:
            if self.modo == "normal":
                self.wfile.write(datos)
            elif self.modo == "truncado":
                self.wfile.write(datos[:len(datos) // 2])
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_RDWR)
            elif self.modo == "pausa":
                self.wfile.write(datos[:1000])
                self.wfile.flush()
                _Servidor.parar.wait(10)
            elif self.modo == "goteo":
                for i in range(0, len(datos), 512):
                    self.wfile.write(datos[i:i + 512])
                    self.wfile.flush()
                    if _Servidor.parar.wait(0.02):
                        return
        except OSError:
            pass


class ServidorHttpReal(unittest.TestCase):
    """Con http.client real: read1, Content-Length y cortes de conexión."""

    def setUp(self):
        _Servidor.parar = threading.Event()
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Servidor)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.parches = [patch("atlas_core.escritor_operativo._url", lambda _b, ruta: base + ruta)]
        for p in self.parches:
            p.start()
        self.c = ec.ClienteEstado(base, "token", 5)
        self.c._dormir = lambda _s: None

    def tearDown(self):
        _Servidor.parar.set()
        for p in self.parches:
            p.stop()
        self.srv.shutdown()
        self.srv.server_close()

    def test_descarga_normal_exacta(self):
        _Servidor.modo = "normal"
        self.assertEqual(self.c.descargar("1" * 64), _Servidor.cuerpo)

    def test_conexion_cortada_a_mitad_es_transitoria(self):
        _Servidor.modo = "truncado"
        with self.assertRaises(eo.ErrorEscritorOperativo) as error:
            self.c.descargar("2" * 64)
        self.assertTrue(ec.es_transitorio(error.exception))

    def test_goteo_real_vence_por_plazo_total_sin_esperar_el_socket(self):
        _Servidor.modo = "goteo"
        self.c.ESPERAS_REINTENTO = ()
        with patch.object(ec, "PLAZO_BASE_DESCARGA", 0.3), patch.object(ec, "CAUDAL_MINIMO_DESCARGA", 10**12):
            inicio = ec.time.monotonic()
            with self.assertRaises(eo.ErrorEscritorOperativo) as error:
                self.c.descargar("3" * 64)
            duracion = ec.time.monotonic() - inicio
        self.assertIsInstance(error.exception.__cause__, ec.DescargaExcedida)
        self.assertLess(duracion, 3.0)  # el socket (120 s) nunca habría vencido


    def test_pausa_del_enlace_vence_por_inactividad_y_reintenta(self):
        _Servidor.modo = "pausa"
        self.c.ESPERAS_REINTENTO = ()
        self.c.timeout = 0.1
        with patch.object(ec, "INACTIVIDAD_DESCARGA", 0.5):
            inicio = ec.time.monotonic()
            with self.assertRaises(eo.ErrorEscritorOperativo) as error:
                self.c.descargar("4" * 64)
        self.assertTrue(ec.es_transitorio(error.exception))
        self.assertLess(ec.time.monotonic() - inicio, 5.0)

    def test_subida_conserva_inactividad_de_120_s(self):
        with patch("urllib.request.urlopen", return_value=Respuesta([], None, [0.0])) as abrir:
            self.c.subir("5" * 64, b"x", "lease")
            self.assertEqual(abrir.call_args.kwargs["timeout"], 120.0)
        with patch("urllib.request.urlopen", return_value=Respuesta([b"x"], 1, [0.0])) as abrir:
            self.c.descargar("6" * 64)
            self.assertEqual(abrir.call_args.kwargs["timeout"], ec.INACTIVIDAD_DESCARGA)


class AvanceDeAlineacion(RelevoEstadoConfirmado):
    """La alineación deja señal de avance y termina igual que antes."""

    def test_alineacion_escribe_avance_y_termina(self):
        self.oficina.escribir(DATASET, "v0")
        self.turno(self.casa, {DATASET: "v1", CATALOGO: "cat-1"})
        self.cloud.avanzar(11)
        with self.assertLogs("atlas_core.estado_confirmado", level="WARNING") as registro:
            with self.oficina.lease() as lease:
                self.assertTrue(lease.adquirir(), lease.motivo)
                custodia = lease.custodia
                self.assertEqual(self.oficina.leer(DATASET), "v1")
                self.assertEqual(self.oficina.leer(CATALOGO), "cat-1")
        avance = json.loads((custodia.local / "alineacion_progreso.json").read_text(encoding="utf-8"))
        self.assertEqual(avance["estado"], "TERMINADA")
        self.assertEqual(avance["hechos"], avance["total"])
        self.assertGreaterEqual(avance["total"], 2)
        texto = "\n".join(registro.output)
        self.assertIn("alineando", texto)
        self.assertIn("alineación terminada", texto)
        self.assertIsNone(custodia.cliente.al_progresar)

    def test_falla_de_descarga_deja_avance_en_curso_y_no_escribe(self):
        self.turno(self.casa, {DATASET: "v1"})
        self.cloud.avanzar(11)
        self.cloud.descarga_falla = True
        lease = self.oficina.lease()
        self.assertFalse(lease.adquirir())
        self.assertEqual(lease.motivo, "ESTADO_NO_VERIFICADO")
        self.assertFalse(self.oficina.archivo(DATASET).exists())


if __name__ == "__main__":
    unittest.main()
