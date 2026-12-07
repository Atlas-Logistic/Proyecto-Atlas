"""Medición de etapas de una operación Desktop con turno (P0 07/12). SOLO MIDE.

Una confirmación B1 pasa por: espera del turno (lease y, si PULL lo tiene,
su cesión), aplicación en la raíz de trabajo, regeneración del informe de
viajes y custodia Cloud (subida de contenido, diario y confirmación de la
versión), y la liberación del turno. Este módulo reparte el tiempo de pared
de la operación entre esas etapas sin cambiar ningún comportamiento.

Tiempo **exclusivo**: una etapa anidada en otra se descuenta de la de
afuera (p. ej. la subida a Cloud del informe cuenta en ``custodia_cloud``, no
en ``reporte``). Así las etapas no se solapan y suman el total medido.

Las subetapas se nombran ``etapa.detalle`` (``custodia_cloud.alinear``,
``custodia_cloud.diario``, ``custodia_cloud.confirmar``): el resumen las suma
en su etapa y las conserva en ``detalle``.

Fuera de :func:`medir` (PULL, CLIs, pruebas) :func:`etapa` no acumula nada.
No escribe archivos ni estado: el resumen viaja en la respuesta del canal.
"""
from __future__ import annotations

import contextlib
import functools
import threading
import time

ETAPAS = ("espera_turno", "aplicacion", "reporte", "custodia_cloud", "liberacion_turno", "otros")

_local = threading.local()


class Medicion:
    def __init__(self, raiz: str) -> None:
        self.raiz = raiz
        self.segundos: dict[str, float] = {}
        self.veces: dict[str, int] = {}
        self._pila: list[list] = []  # [nombre, inicio, hijos]
        self.total = 0.0

    def _entrar(self, nombre: str) -> None:
        self._pila.append([nombre, time.perf_counter(), 0.0])

    def _salir(self) -> None:
        nombre, inicio, hijos = self._pila.pop()
        transcurrido = time.perf_counter() - inicio
        self.segundos[nombre] = self.segundos.get(nombre, 0.0) + max(0.0, transcurrido - hijos)
        self.veces[nombre] = self.veces.get(nombre, 0) + 1
        if self._pila:
            self._pila[-1][2] += transcurrido
        else:
            self.total += transcurrido

    def resumen(self) -> dict:
        etapas = dict.fromkeys(ETAPAS, 0.0)
        for n, s in self.segundos.items():  # etapas no previstas, igual visibles
            etapas[n.split(".", 1)[0]] = etapas.get(n.split(".", 1)[0], 0.0) + s
        return {"total": round(self.total, 3), "etapas": {n: round(s, 3) for n, s in etapas.items()},
                "detalle": {n: round(s, 3) for n, s in sorted(self.segundos.items()) if "." in n},
                "veces": {n: v for n, v in sorted(self.veces.items()) if n != self.raiz}}


def actual() -> Medicion | None:
    return getattr(_local, "medicion", None)


@contextlib.contextmanager
def medir(raiz: str = "otros"):
    """Mide la operación completa; lo no atribuido a otra etapa queda en ``raiz``."""
    anterior = actual()
    m = Medicion(raiz)
    _local.medicion = m
    m._entrar(raiz)
    try:
        yield m
    finally:
        m._salir()
        _local.medicion = anterior


@contextlib.contextmanager
def etapa(nombre: str):
    m = actual()
    if m is None or not m._pila:
        yield
        return
    m._entrar(nombre)
    try:
        yield
    finally:
        m._salir()


def en_etapa(nombre: str):
    """Decorador: la llamada cuenta como ``nombre`` (sin efecto fuera de :func:`medir`)."""
    def decorar(funcion):
        @functools.wraps(funcion)
        def envuelta(*args, **kwargs):
            with etapa(nombre):
                return funcion(*args, **kwargs)
        return envuelta
    return decorar
