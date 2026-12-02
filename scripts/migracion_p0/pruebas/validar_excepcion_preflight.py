"""Arnés de la excepción controlada del preflight P0 (diario en revisión permanente).

Usa el atlas_core REAL del Motor destino (``--codigo``, p. ej. 230b6af extraído) y
su ``verificar_sin_escribir`` sobre una raíz temporal, con un cliente Cloud simulado
en memoria y LOCALAPPDATA aislado. SOLO PRUEBA: no toca Cloud, G: ni datos reales.

    python -I -B validar_excepcion_preflight.py --codigo <carpeta con atlas_core>
Código 0 si todos los casos dan el resultado esperado.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ESCRITOR_CASA = "pc-b7804417-42c3-4be3-b8b1-9ea3db3ec36b"
ESCRITOR_OTRO = "pc-00000000-1111-2222-3333-444444444444"
RUTAS = ["operacion/actual/acciones_operacionales.json", "operacion/actual/estado_operacion.json"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Nube:
    """Cliente Cloud simulado: manifiesto [[ruta, sha, version_publicacion]] y objetos por huella."""

    def __init__(self, version: int):
        self.version = version
        self.archivos: dict[str, tuple[str | None, int]] = {}
        self.objetos: dict[str, bytes] = {}
        self.versiones_siguientes: list[int] = []   # para simular cambios entre lecturas
        self.corruptos: set[str] = set()
        self.caida = False

    def poner(self, rel: str, datos: bytes | None, vpub: int) -> str | None:
        h = sha(datos) if datos is not None else None
        if datos is not None:
            self.objetos[h] = datos
        self.archivos[rel] = (h, vpub)
        return h

    def manifiesto(self) -> dict:
        if self.versiones_siguientes:
            self.version = self.versiones_siguientes.pop(0)
        return {"version": self.version, "protocolo_minimo": 2,
                "archivos": [[r, s, v] for r, (s, v) in sorted(self.archivos.items())]}

    def descargar(self, h: str) -> bytes:
        if self.caida:
            raise OSError("Cloud no responde (simulado)")
        datos = self.objetos[h]
        return datos + b" " if h in self.corruptos else datos


def diario(ec, escritor: str, epoca: int, *, version_base: int, base: dict, contenido: dict,
           pendientes=(), cierra=(), recuperacion=None, formato=2) -> tuple[str, bytes]:
    rutas = sorted(set(base))
    d = {"tipo": ec.TIPO_DIARIO, "formato": formato, "empresa_id": "mbt", "escritor_id": escritor, "epoca": epoca,
         "lease_sha256": "0" * 64, "version_base": version_base, "raiz": "C:\\AtlasTrabajo\\Atlas",
         "abierto_en": "2026-12-01T12:13:18+00:00", "actualizado_en": "2026-12-01T12:21:31+00:00",
         "rutas": rutas, "huellas_base": {r: base[r] for r in rutas}}
    if formato == 2:
        d.update(contenido=contenido, pendientes=sorted(pendientes), cierra=list(cierra), recuperacion=recuperacion or {})
    return ec.ruta_diario(escritor, epoca), ec.serializar_diario(d)


class Escenario:
    """Raíz local idéntica a Cloud (v2218) + diario 'como 9145' en revisión permanente."""

    def __init__(self, ec, tmp: Path):
        self.ec, self.tmp = ec, tmp
        self.raiz = tmp / "raiz"
        self.nube = Nube(2218)
        self.base_v1498 = {r: f"base {r}".encode() for r in RUTAS}
        self.turno = {r: f"turno {r}".encode() for r in RUTAS}
        self.actual = {r: f"actual posterior {r}".encode() for r in RUTAS}
        for r in RUTAS:
            self.escribir_local(r, self.actual[r])
            self.nube.poner(r, self.actual[r], 2211)
            self.nube.objetos[sha(self.base_v1498[r])] = self.base_v1498[r]
            self.nube.objetos[sha(self.turno[r])] = self.turno[r]
        # 9145 real: VERSION_POSTERIOR + CONTENIDO_NO_CUSTODIADO (directorio pendiente).
        base = {r: sha(self.base_v1498[r]) for r in RUTAS}
        base["operacion/actual"] = None
        contenido = {r: sha(self.turno[r]) for r in RUTAS}
        self.ruta_9145, datos = diario(ec, ESCRITOR_CASA, 9145, version_base=1498, base=base, contenido=contenido,
                                       pendientes=["operacion/actual"])
        self.sha_9145 = self.nube.poner(self.ruta_9145, datos, 1539)

    def escribir_local(self, rel: str, datos: bytes) -> None:
        p = self.raiz.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(datos)

    def diario_recuperable(self, escritor=ESCRITOR_OTRO, epoca=9300) -> tuple[str, str]:
        """Diario con base == actual en Cloud: recuperar_turno lo aplicaría."""
        r = RUTAS[0]
        rel, datos = diario(self.ec, escritor, epoca, version_base=2218, base={r: sha(self.actual[r])},
                            contenido={r: sha(b"nuevo no confirmado")})
        self.nube.objetos[sha(b"nuevo no confirmado")] = b"nuevo no confirmado"
        return rel, self.nube.poner(rel, datos, 2218 - 1)


def ejecutar(ec, verificador, esc: Escenario, *, aceptado: str | None = "9145", sha_aceptado: str | None = None,
             codigo: str) -> tuple[int, dict]:
    argv = ["--codigo", codigo, "--raiz", str(esc.raiz)]
    if aceptado == "9145":
        argv += ["--diario-aceptado", esc.ruta_9145, "--sha256-aceptado", sha_aceptado or esc.sha_9145]
    elif aceptado:
        argv += ["--diario-aceptado", aceptado, "--sha256-aceptado", sha_aceptado or ""]
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo_salida = verificador.main(argv, cliente=esc.nube)
    return codigo_salida, json.loads(salida.getvalue().strip().splitlines()[-1])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--codigo", required=True)
    args = parser.parse_args()
    codigo = str(Path(args.codigo).resolve())
    sys.path.insert(0, codigo)
    sys.path.insert(0, str(AQUI.parent))
    from atlas_core import estado_confirmado as ec
    import verificar_preflight_p0 as verificador
    assert str(Path(ec.__file__).resolve()).startswith(codigo), ec.__file__

    casos: list[tuple[str, bool, bool, str]] = []

    def caso(nombre: str, esperado_listo: bool, preparar, **kw):
        tmp = Path(tempfile.mkdtemp(prefix="p0-excepcion-"))
        previo = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = str(tmp / "localappdata")
        try:
            esc = Escenario(ec, tmp)
            kw = preparar(esc) or kw or {}
            codigo_salida, r = ejecutar(ec, verificador, esc, codigo=codigo, **kw)
            ok = (codigo_salida == 0) == esperado_listo and r["listo"] == esperado_listo
            casos.append((nombre, ok, r["listo"], "; ".join(r.get("fallas", [])) or "LISTO"))
        finally:
            if previo is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = previo
            shutil.rmtree(tmp, ignore_errors=True)

    nada = lambda e: None  # noqa: E731

    # --- Lo único que la excepción permite
    caso("E1 diario como 9145, ruta y SHA exactos, resto idéntico -> LISTO", True, nada)
    caso("E2 sin diarios abiertos y sin excepción -> LISTO (camino normal)", True,
         lambda e: (e.nube.archivos.pop(e.ruta_9145), {"aceptado": None})[1])
    # --- La excepción no se extiende a nada más
    caso("N1 mismo diario sin excepción -> NO", False, lambda e: {"aceptado": None})
    caso("N2 SHA con un carácter distinto -> NO", False,
         lambda e: {"sha_aceptado": e.sha_9145[:-1] + ("0" if e.sha_9145[-1] != "0" else "1")})
    caso("N3 SHA truncado (12) -> NO", False, lambda e: {"sha_aceptado": e.sha_9145[:12]})
    caso("N4 ruta de otra época del mismo escritor con el SHA de 9145 -> NO", False,
         lambda e: {"aceptado": e.ec.ruta_diario(ESCRITOR_CASA, 9146), "sha_aceptado": e.sha_9145})
    caso("N5 ruta fuera de .atlas_custodia/diarios -> NO", False,
         lambda e: {"aceptado": RUTAS[0], "sha_aceptado": e.sha_9145})
    caso("N6 otro diario abierto además del aceptado -> NO", False, lambda e: e.diario_recuperable() and None)
    def otro_permanente(e):
        r = RUTAS[1]
        rel, datos = diario(e.ec, ESCRITOR_OTRO, 7000, version_base=1000, base={r: sha(b"viejo")},
                            contenido={r: sha(b"x")})
        e.nube.poner(rel, datos, 1001)
    caso("N7 otro diario también permanente además del aceptado -> NO", False, otro_permanente)
    caso("N8 excepción apuntando a un diario recuperable (ruta+SHA exactos) -> NO", False,
         lambda e: (e.nube.archivos.pop(e.ruta_9145), dict(zip(("aceptado", "sha_aceptado"), e.diario_recuperable())))[1])
    def diario_modificado(e):
        base = {RUTAS[0]: sha(e.base_v1498[RUTAS[0]])}
        _rel, datos = diario(e.ec, ESCRITOR_CASA, 9145, version_base=1498, base=base, contenido={RUTAS[0]: sha(b"otro")})
        e.nube.poner(e.ruta_9145, datos, 1539)
    caso("N9 diario 9145 reemplazado en Cloud (misma ruta, otra huella) -> NO", False, diario_modificado)
    caso("N10 objeto del diario corrupto en Cloud (bytes != huella) -> NO", False,
         lambda e: e.nube.corruptos.add(e.sha_9145))
    caso("N11 diario aceptado vigente (nadie confirmó después) -> NO", False,
         lambda e: e.nube.archivos.__setitem__(e.ruta_9145, (e.sha_9145, 2218)))
    def solo_incompatible(e):
        r = RUTAS[0]
        rel, datos = diario(e.ec, ESCRITOR_CASA, 9145, version_base=9999, base={r: sha(e.actual[r])},
                            contenido={r: sha(e.actual[r])})
        return {"sha_aceptado": e.nube.poner(rel, datos, 1539)}
    caso("N12 bloqueo no permanente (VERSION_INCOMPATIBLE) -> NO", False, solo_incompatible)
    def recuperable_9145(e):
        r = RUTAS[0]
        e.nube.objetos[sha(b"z")] = b"z"
        rel, datos = diario(e.ec, ESCRITOR_CASA, 9145, version_base=1498, base={r: sha(e.actual[r])},
                            contenido={r: sha(b"z")})
        return {"sha_aceptado": e.nube.poner(rel, datos, 1539)}
    caso("N13 el diario aceptado pasó a ser RECUPERABLE -> NO", False, recuperable_9145)
    def encadenado(e):
        base = {r: sha(e.base_v1498[r]) for r in RUTAS}
        rel, datos = diario(e.ec, ESCRITOR_CASA, 9145, version_base=1498, base=base,
                            contenido={r: sha(e.turno[r]) for r in RUTAS}, cierra=[e.ec.ruta_diario(ESCRITOR_OTRO, 1)])
        return {"sha_aceptado": e.nube.poner(rel, datos, 1539)}
    caso("N14 diario aceptado con recuperaciones encadenadas (cierra) -> NO", False, encadenado)
    caso("N15 archivo local con contenido distinto de Cloud -> NO", False,
         lambda e: e.escribir_local(RUTAS[0], b"cambio local no confirmado"))
    caso("N16 archivo local ausente -> NO", False,
         lambda e: e.raiz.joinpath(*RUTAS[1].split("/")).unlink())
    def pendiente_local(e):
        p = Path(os.environ["LOCALAPPDATA"]) / "Atlas" / "cache" / "estado_confirmado" / "pendiente.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}", encoding="utf-8")
    caso("N17 pendiente.json local (turno sin confirmar) -> NO", False, pendiente_local)
    caso("N18 manifiesto cambia entre lecturas -> NO", False,
         lambda e: e.nube.versiones_siguientes.extend([2218, 2219]))
    caso("N19 diario aceptado ya cerrado en Cloud -> NO (la excepción no aplica)", False,
         lambda e: e.nube.archivos.__setitem__(e.ruta_9145, (None, 2219)))
    caso("N20 Cloud no entrega el diario -> NO", False, lambda e: setattr(e.nube, "caida", True))
    caso("N21 SHA en mayúsculas se normaliza (misma huella) -> LISTO", True,
         lambda e: {"sha_aceptado": e.sha_9145.upper()})

    # --codigo sin atlas_core
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        r = verificador.main(["--codigo", str(AQUI), "--raiz", str(AQUI)], cliente=Nube(1))
    casos.append(("N22 --codigo sin atlas_core -> NO", r == 1, r == 0, salida.getvalue().strip()))

    fallidos = 0
    for nombre, ok, listo, detalle in casos:
        fallidos += not ok
        print(f"{'OK  ' if ok else 'FALLA'} {nombre}\n       -> {'LISTO' if listo else 'NO LISTO'}: {detalle[:300]}")
    print(f"\n{len(casos) - fallidos}/{len(casos)} casos con el resultado esperado")
    return 0 if fallidos == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
