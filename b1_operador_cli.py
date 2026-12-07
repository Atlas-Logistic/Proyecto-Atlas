"""CLI estrecho de B1 OPERADOR: un turno de conversación.

    b1_operador_cli.py --raiz-atlas R --conversacion ID --texto "Pizarro usa JF9575"
    b1_operador_cli.py --raiz-atlas R --conversacion ID --texto "sí"

El estado del preview pendiente vive en el Motor (por conversación); el
llamador sólo reenvía texto. Salida JSON ASCII (mismo criterio que los
demás CLIs usados por Desktop).

P0 07/12 (vistas previas sin turno, ``atlas_core.vista_previa_b1``):
``--vista-previa-confirmada --sesion S`` calcula la vista previa sobre la
lectura confirmada y guarda la propuesta fuera de la raíz, sin escritor;
responde ``REQUIERE_TURNO`` si el texto necesita el canal con turno. Con
``--sesion S`` y turno, la confirmación importa antes la propuesta de este
usuario y sesión y la revalida contra los datos vigentes."""
import argparse
import json

from atlas_core.almacenamiento_portable import resolver_raiz_atlas
from atlas_core.b1_operador import OperadorB1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raiz-atlas")
    parser.add_argument("--conversacion", required=True)
    parser.add_argument("--texto", required=True)
    parser.add_argument("--usuario", default="JAVIER")
    parser.add_argument("--sesion", help="sesión Desktop dueña de las propuestas sin turno")
    parser.add_argument("--vista-previa-confirmada", action="store_true",
                        help="vista previa sobre el estado confirmado, sin escritor ni turno (requiere --sesion)")
    args = parser.parse_args(argv)
    from atlas_core.identidad import actor_operacion
    actor = actor_operacion(args.usuario)
    raiz = resolver_raiz_atlas(args.raiz_atlas)
    if args.vista_previa_confirmada:
        if not args.sesion:
            parser.error("--vista-previa-confirmada requiere --sesion")
        from atlas_core.estado_confirmado import EstadoNoVerificado
        from atlas_core.vista_previa_b1 import previsualizar
        try:
            respuesta = previsualizar(raiz, args.conversacion, args.texto, actor=actor, sesion=args.sesion)
        except EstadoNoVerificado as error:
            # Sin estado confirmado verificable: el canal con turno decide.
            respuesta = {"estado": "REQUIERE_TURNO", "motivo": "ESTADO_NO_VERIFICADO", "detalle": str(error)[:300]}
        print(json.dumps(respuesta, ensure_ascii=True, default=str))
        return 0
    operador = OperadorB1(raiz, usuario=actor)
    propia = None
    if args.sesion:
        from atlas_core.vista_previa_b1 import importar_propuesta
        propia = importar_propuesta(operador, args.conversacion, args.texto, sesion=args.sesion)
    if propia is not None and propia.get("obsoleta"):
        # Revalidada bajo turno sin escribir: los valores originales cambiaron.
        from atlas_core.vista_previa_b1 import rechazo_obsoleta
        respuesta = rechazo_obsoleta(propia["obsoleta"])
    else:
        respuesta = operador.atender(args.conversacion, args.texto)
    if propia is not None and not propia.get("obsoleta"):
        from atlas_core.vista_previa_b1 import cerrar_importada
        respuesta = cerrar_importada(operador, args.conversacion, propia, respuesta, sesion=args.sesion)
    print(json.dumps(respuesta, ensure_ascii=True, default=str))
    # Siempre 0 si hubo respuesta: el `estado` (RECHAZADA/FALLIDA incluidos)
    # ES el resultado del turno; Desktop descarta la salida de un proceso
    # que termina con código distinto de 0.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
