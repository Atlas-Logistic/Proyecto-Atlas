"""Modo de publicación del reporte vigente y snapshots explícitos.

``--estado`` informa; ``--rotativo [--conservar N]`` deja de crear un
snapshot permanente por cada cambio (exige registro legible);
``--snapshots`` vuelve al comportamiento anterior; ``--snapshot`` copia el
reporte vigente como snapshot permanente bajo ``reportes/``.
``--simular-retencion [--raiz-publicada G:/...]`` informa, sin escribir nada,
cuántas publicaciones rotativas de la raíz publicada (Drive) daría de baja
la retención segura (P1 14/12) y cuánto espacio liberaría; ``--detalle``
agrega la lista por carpeta. Sin ``--raiz-publicada`` se usa la del equipo
(``raiz_publicada.json``); como todo proceso del Motor redirige a la raíz
de trabajo los argumentos que nombran la publicada, un valor redirigido se
reconoce y se reemplaza por la publicada configurada.
Código de salida: 0 correcto, 2 bloqueado.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from atlas_core.publicacion_reportes import (
    CONSERVAR_DEFECTO, MODO_ROTATIVO, MODO_SNAPSHOTS, configurar, estado_publicacion, snapshot_explicito,
)


def _raiz_publicada(indicada: str | None) -> str:
    from atlas_core.raiz_publicada import configuracion, misma_ruta
    configurada = configuracion()
    if configurada and (not indicada or misma_ruta(indicada, configurada["raiz_trabajo"])):
        return configurada["raiz_publicada"]
    if not indicada:
        raise ValueError("--simular-retencion: sin raíz publicada configurada; indicar --raiz-publicada")
    return indicada


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--raiz", required=True)
    accion = p.add_mutually_exclusive_group(required=True)
    accion.add_argument("--estado", action="store_true")
    accion.add_argument("--rotativo", action="store_true")
    accion.add_argument("--snapshots", action="store_true")
    accion.add_argument("--snapshot", action="store_true", help="Copia permanente del reporte vigente.")
    accion.add_argument("--simular-retencion", action="store_true",
                        help="Sólo lectura: bajas y espacio recuperable en la raíz publicada.")
    p.add_argument("--conservar", type=int, default=CONSERVAR_DEFECTO)
    p.add_argument("--raiz-publicada")
    p.add_argument("--detalle", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.simular_retencion:
            from atlas_core.retencion_reportes import simular
            resultado = simular(a.raiz, _raiz_publicada(a.raiz_publicada))
            if not a.detalle:
                resultado.pop("detalle_candidatas")
                resultado.pop("detalle_protegidas")
        elif a.rotativo:
            resultado = configurar(a.raiz, modo=MODO_ROTATIVO, conservar=a.conservar)
        elif a.snapshots:
            resultado = configurar(a.raiz, modo=MODO_SNAPSHOTS, conservar=a.conservar)
        elif a.snapshot:
            destino = snapshot_explicito(a.raiz)
            resultado = {"snapshot": destino.relative_to(Path(a.raiz)).as_posix()}
        else:
            resultado = estado_publicacion(a.raiz)
    except (OSError, ValueError) as error:
        print(json.dumps({"bloqueado": str(error)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
