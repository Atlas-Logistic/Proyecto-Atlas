"""Construcción experimental de una copia de la marca confirmada.

No está conectada a Desktop ni autoriza confirmaciones. El llamador debe
proveer una carpeta nueva y privada y comprobar identidad antes de invocarla.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from atlas_core.estado_confirmado import EstadoNoVerificado


def _rutas(datos: dict) -> dict[str, str]:
    resultado = {}
    normalizadas = set()
    for fila in datos.get('archivos', []):
        if not isinstance(fila, (list, tuple)) or len(fila) != 3:
            raise EstadoNoVerificado('manifiesto invalido')
        ruta, huella, _version = fila
        if not isinstance(ruta, str):
            raise EstadoNoVerificado('ruta invalida')
        if ruta.startswith('.atlas_custodia/'):
            continue
        p = PurePosixPath(ruta)
        win = PureWindowsPath(ruta)
        if (not ruta or '\\' in ruta or ':' in ruta or p.is_absolute() or win.is_absolute()
                or any(x in ('', '.', '..') or x.endswith((' ', '.')) for x in ruta.split('/'))):
            raise EstadoNoVerificado('ruta insegura en manifiesto')
        normal = ruta.casefold()
        if normal in normalizadas:
            raise EstadoNoVerificado('rutas duplicadas en manifiesto')
        normalizadas.add(normal)
        if huella is None:
            continue
        if not isinstance(huella, str) or not re.fullmatch(r'[0-9a-f]{64}', huella):
            raise EstadoNoVerificado('huella invalida en manifiesto')
        resultado[ruta] = huella
    return resultado


def construir(cliente, origen: Path, destino: Path, *, verificar_empresa=False) -> dict:
    """Copia bytes verificados, deteniéndose si la marca cambia en el proceso.

    Los archivos locales sirven solo como caché y nunca como autoridad. Un
    archivo sin huella remota no entra en la copia. Ante error el destino queda
    incompleto y el llamador no debe utilizarlo.
    """
    origen, destino = Path(origen).resolve(), Path(destino).resolve()
    if destino == origen or destino.is_relative_to(origen) or origen.is_relative_to(destino):
        raise EstadoNoVerificado('destino no aislado')
    if destino.exists():
        raise EstadoNoVerificado('destino ya existe')
    marca = cliente.manifiesto()
    rutas = _rutas(marca)
    if verificar_empresa:
        from atlas_core.aislamiento_empresas import verificar_manifiesto_empresa
        verificacion = verificar_manifiesto_empresa(origen, rutas, cliente.descargar)
        if verificacion['estado'] != 'COINCIDE':
            raise EstadoNoVerificado('custodia de empresa sin identidad verificable')
    if not isinstance(marca.get('version'), int):
        raise EstadoNoVerificado('version invalida')
    destino.mkdir(parents=True, exist_ok=False)
    for rel, huella in rutas.items():
        local = origen.joinpath(*rel.split('/'))
        datos = None
        try:
            # No seguir enlaces que conduzcan fuera de la raíz de la empresa.
            if local.resolve().is_relative_to(origen):
                datos = local.read_bytes()
        except OSError:
            pass
        if datos is None or hashlib.sha256(datos).hexdigest() != huella:
            datos = cliente.descargar(huella)
        if hashlib.sha256(datos).hexdigest() != huella:
            raise EstadoNoVerificado('contenido no coincide con huella confirmada')
        archivo = destino.joinpath(*rel.split('/'))
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_bytes(datos)
    final = cliente.manifiesto()
    if final.get('version') != marca['version'] or _rutas(final) != rutas:
        raise EstadoNoVerificado('marca cambio durante la lectura')
    return {'version': marca['version'], 'archivos': len(rutas)}
