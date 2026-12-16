"""Contrato con las implementaciones reales del Worker, sin red ni claves persistidas."""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import zipfile

import pytest

from atlas_core import actualizacion_atlas as aa, escritor_operativo as eo, estado_confirmado as ec
from atlas_core import promocion_version as pv
from tests.test_distribucion import remoto  # noqa: F401 - fixture sintética de GitHub y Drive
from tests.test_estado_confirmado import Equipo

NUEVO = "cb2c916534eb0db5db12630355951311e7ea731d"
ANTIGUO = "33f90c41eb77f9a77f31e96d01018c1feeff0927"
RUTA = "/api/motor/estado/promover"


@pytest.fixture(scope="module")
def workers(tmp_path_factory):
    repo = os.environ.get("ATLAS_TEST_CLOUD_REPO")
    if not repo:
        pytest.skip("Indicar ATLAS_TEST_CLOUD_REPO para probar los dos Workers locales")
    carpetas = {}
    for commit in (NUEVO, ANTIGUO):
        destino = tmp_path_factory.mktemp("worker")
        datos = subprocess.check_output(["git", "-C", repo, "archive", "--format=zip", commit,
                                         "package.json", "src", "test/d1_sqlite.js", "migrations"])
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            z.extractall(destino)
        carpetas[commit] = destino
    return carpetas


@pytest.mark.parametrize("caso", ["normal", "antiguo", "carrera", "perdida", "sin_envio", "otro_descriptor",
                                  "otra_empresa", "marca_superada", "firma_ajena", "denegada"])
def test_promocion_real(workers, remoto, tmp_path, monkeypatch, caso):
    carpeta = workers[ANTIGUO if caso == "antiguo" else NUEVO]
    entorno = {k: os.environ[k] for k in ("PATH", "SystemRoot", "TEMP", "TMP") if k in os.environ}
    proceso = subprocess.Popen(["node", str(Path(__file__).with_name("worker_promocion.mjs")), str(carpeta)],
                               env=entorno, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               text=True, encoding="utf-8")
    rutas, envios = [], []
    casa = Equipo(tmp_path, "casa", None)
    paquete = aa._sha(remoto.verificar())

    def enviar(ruta, token, method="POST", **kw):
        rutas.append(ruta)
        proceso.stdin.write(json.dumps(dict(ruta=ruta, token=token, method=method, **kw)) + "\n")
        proceso.stdin.flush()
        return json.loads(proceso.stdout.readline())

    def consulta(base_url, ruta, token, *, method="GET", body=None, timeout):
        assert base_url == "https://cloud.test" and token == "t"
        assert not ruta.endswith("/confirmar")
        estado, datos = enviar(ruta, token, method, **({"body": body} if body is not None else {}))
        assert estado == 200
        return datos

    def crudo(cliente, h, *, method, data=None, lease_token="", comprimido=False):
        ruta = "/api/motor/estado/" + ("objetos-gzip/" if comprimido else "objetos/") + h
        if method == "PUT":
            status, _ = enviar(ruta, cliente.token_motor, method, headers={"x-atlas-lease": lease_token},
                               bytes=base64.b64encode(data).decode())
            assert status == 200
            return b"{}"
        status, respuesta = enviar(ruta, cliente.token_motor, method, binario=True)
        assert status == 200
        return base64.b64decode(respuesta)

    def post(url, token, cuerpo, timeout):
        if url == "https://autoridad.test/firmar":
            assert token == "solo-autoridad"
            assert set(cuerpo) == {"mensaje", "descriptor_base64"}
            assert lease.lease_token not in json.dumps(cuerpo)
            assert json.loads(cuerpo["mensaje"])[2:5] == [0, lease.epoca, aa._sha(lease.lease_token.encode())]
            if caso == "denegada":
                return 403, None
            if caso == "marca_superada":
                # Otro avance ordinario del mismo turno durante la firma.
                status, _ = enviar("/api/motor/estado/confirmar", "t", body={
                    "version_base": 0, "lease_token": lease.lease_token, "archivos": [["pull/a", paquete]]})
                assert status == 200
            return enviar("autoridad", token, body=cuerpo, certificado=remoto.ref["sha256"], paquete=paquete)
        assert url == "https://cloud.test" + RUTA and token == "t"
        assert set(cuerpo) == {"lease_token", "version_base", "descriptor_sha256", "expira", "firma"}
        envios.append(cuerpo.copy())
        if caso == "sin_envio":
            raise TimeoutError()
        if caso == "otro_descriptor":
            cuerpo["descriptor_sha256"] = paquete
        if caso == "firma_ajena":
            cuerpo["firma"] = "A" * 86
        resultado = enviar(RUTA, token, body=cuerpo, carrera=caso == "carrera")
        if caso == "perdida":
            assert resultado[0] == 200
            raise TimeoutError()
        if caso == "carrera":
            assert sorted(r[0] for r in resultado) == [200, 409]
            return next(r for r in resultado if r[0] == 200)
        return resultado

    monkeypatch.setenv("ATLAS_PROMOCION_URL", "https://autoridad.test/firmar")
    monkeypatch.setenv("ATLAS_PROMOCION_EMPRESA_ID", "otra" if caso == "otra_empresa" else "empresa-prueba")
    monkeypatch.setenv("ATLAS_PROMOCION_TOKEN", "solo-autoridad")
    monkeypatch.setattr(eo, "_json", consulta)
    monkeypatch.setattr(ec.ClienteEstado, "_crudo", crudo)

    class CanalLocal:
        """Intercepta únicamente el socket HTTPS. Se prueba la serialización del cliente."""
        def __init__(self, host, port, timeout):
            assert host in ("autoridad.test", "cloud.test") and port is None
            self.host = host
            self.timeout = timeout

        def request(self, method, path, data, headers):
            assert method == "POST" and headers["Content-Type"] == "application/json"
            token = headers["Authorization"].removeprefix("Bearer ")
            self.status, self.body = post("https://" + self.host + path, token, json.loads(data), self.timeout)

        def getresponse(self):
            return self

        def read(self, limite):
            return json.dumps(self.body).encode()[:limite]

        def close(self):
            pass

    monkeypatch.setattr(pv.http.client, "HTTPSConnection", CanalLocal)
    monkeypatch.setattr(aa, "verificar_commit_publicado", lambda *args: None)

    try:
        with casa.lease() as lease:
            def publicar():
                return aa.publicar_version(lease, version="v2", rama="rel", commit="2" * 40, motor=tmp_path,
                                           nivel_minimo=1, distribucion=remoto.ref, paquete_desktop=None,
                                           adquirir_lease=True)

            if caso in ("normal", "perdida", "carrera"):
                r = publicar()
                assert r["estado"] == "PUBLICADA" and r["version_marca"] == 1
                assert lease.custodia.manifiesto[aa.RUTA_DESCRIPTOR] == r["sha256"]
                assert lease.custodia.cliente.manifiesto()["archivos"] == [[aa.RUTA_DESCRIPTOR, r["sha256"], 1]]
                assert enviar(RUTA, "t", body=envios[0])[0] == 409
                assert lease.custodia.cliente.manifiesto()["version"] == 1
                assert envios[0]["firma"] not in json.dumps(r)
            else:
                with pytest.raises(pv.PromocionIncierta if caso == "sin_envio" else aa.ErrorActualizacion,
                                   match="404" if caso == "antiguo" else None):
                    publicar()
                assert aa.RUTA_DESCRIPTOR not in lease.custodia.manifiesto
                assert not any(f[0] == aa.RUTA_DESCRIPTOR for f in lease.custodia.cliente.manifiesto()["archivos"])
            assert len(envios) == (0 if caso in ("marca_superada", "denegada") else 1)
        assert rutas.count("/api/motor/estado/confirmar") == int(caso == "marca_superada")
    finally:
        proceso.stdin.close()
        proceso.wait(timeout=10)
        proceso.stdout.close()
