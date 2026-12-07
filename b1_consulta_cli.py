"""Entrada B1 exclusivamente lectora, sin confirmaciones ni persistencia.

Con ``--lectura-confirmada`` (P0 07/12) la consulta no lee la raíz viva: lee
una instantánea del último estado confirmado en Cloud, verificada byte a byte
contra la marca local de la custodia (``atlas_core.instantanea_b1``). Así
responde mientras PULL tiene el escritor, sin ver datos a medio publicar.
"""
import argparse
import json
import os
import sys
import traceback
from atlas_core.b1_operador import OperadorB1

# Desktop corre este CLI bajo SOLO CONSULTA y muestra el stderr de un proceso
# fallido: un error inesperado se responde como turno FALLIDA comprensible;
# la traza queda en stderr y en `diagnostico` (no se muestra en el mensaje).
MENSAJE_FALLA = 'B1 no pudo procesar esta consulta por un error interno. No se modificó nada.'
MENSAJE_NO_VERIFICADO = ('B1 no pudo comprobar el último estado confirmado y no muestra datos sin verificar. '
                         'Vuelve a consultar en unos segundos. No se modificó nada.')


class _Vigilancia:
    """Ninguna lectura de la consulta puede salir de la instantánea hacia una
    raíz viva (publicada o de trabajo): se impide y la respuesta se descarta."""

    def __init__(self, raices):
        self.raices = [os.path.normcase(os.path.abspath(r)).rstrip('\\/') + os.sep for r in raices if r]
        self.activa = False
        self.fuera = []
        sys.addaudithook(self._gancho)

    def _gancho(self, evento, argumentos):
        if not self.activa or evento != 'open' or not isinstance(argumentos[0], (str, bytes, os.PathLike)):
            return
        ruta = os.path.normcase(os.path.abspath(os.fsdecode(argumentos[0])))
        if any((ruta + os.sep).startswith(r) for r in self.raices):
            self.fuera.append(ruta)
            raise PermissionError('B1: lectura fuera del estado confirmado')


def _configuracion_publicacion():
    from atlas_core.estado_confirmado import configuracion_publicacion
    return configuracion_publicacion() or {}


def _raices_vivas(raiz_atlas):
    raices = [raiz_atlas]
    try:
        configuracion = _configuracion_publicacion()
        raices += [configuracion.get('raiz_trabajo'), configuracion.get('raiz_publicada')]
    except Exception:  # noqa: BLE001 -- sin configuración: sólo la raíz recibida
        pass
    return [r for r in raices if r]


def _en_publicacion_aislada():
    try:
        return bool(_configuracion_publicacion())
    except Exception:  # noqa: BLE001 -- ambigua: se trata como custodiada (falla cerrada)
        return True


def _no_verificado(motivo, **extra):
    return {'estado': 'RECHAZADA', 'codigo': 'ESTADO_NO_VERIFICADO', 'mensaje': MENSAJE_NO_VERIFICADO,
            'lectura': {**extra, 'origen': 'NINGUNA', 'motivo': motivo}}


def consultar(raiz_atlas, texto, *, derivar_operacionales=False, lectura_confirmada=False):
    if not lectura_confirmada:
        return OperadorB1(raiz_atlas).consultar(texto, derivar_operacionales=derivar_operacionales)
    from atlas_core.estado_confirmado import EstadoNoVerificado
    from atlas_core.instantanea_b1 import SinCustodiaLocal, preparar_lectura_confirmada
    try:
        lectura = preparar_lectura_confirmada(raiz_atlas)
    except SinCustodiaLocal:
        if _en_publicacion_aislada():
            return _no_verificado('SIN_MARCA_LOCAL')
        # Equipo sin custodia (modo anterior): no hay otro estado que leer.
        respuesta = OperadorB1(raiz_atlas).consultar(texto, derivar_operacionales=derivar_operacionales)
        return {**respuesta, 'lectura': {'origen': 'DIRECTA', 'motivo': 'SIN_CUSTODIA'}}
    except EstadoNoVerificado as error:
        return _no_verificado(str(error)[:300])
    vigilancia = _Vigilancia(_raices_vivas(raiz_atlas))
    vigilancia.activa = True
    try:
        respuesta = OperadorB1(str(lectura['raiz'])).consultar(texto, derivar_operacionales=derivar_operacionales)
    finally:
        vigilancia.activa = False
    meta = {'origen': 'CONFIRMADA', 'version': lectura['version'], 'version_confirmada': lectura['version_confirmada'],
            'vigente': lectura['vigente'], 'reutilizada': lectura['reutilizada'], 'reporte': lectura['reporte'],
            'preparacion_s': lectura['segundos']}
    if vigilancia.fuera:
        return _no_verificado('LECTURA_FUERA_DE_INSTANTANEA', version=lectura['version'], rutas=vigilancia.fuera[:5])
    return {**respuesta, 'lectura': meta}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raiz-atlas', required=True)
    parser.add_argument('--texto', required=True)
    parser.add_argument('--derivar-operacionales', action='store_true')
    parser.add_argument('--lectura-confirmada', action='store_true',
                        help='leer la instantánea verificada del último estado confirmado, nunca la raíz viva')
    args = parser.parse_args()
    try:
        respuesta = consultar(args.raiz_atlas, args.texto, derivar_operacionales=args.derivar_operacionales,
                              lectura_confirmada=args.lectura_confirmada)
    except Exception as error:  # noqa: BLE001 -- el turno siempre devuelve un JSON
        traza = traceback.format_exc()
        print(traza, file=sys.stderr)
        respuesta = {'estado': 'FALLIDA', 'mensaje': MENSAJE_FALLA,
                     'diagnostico': {'tipo': type(error).__name__, 'detalle': str(error)[:500], 'traza': traza[-4000:]}}
    print(json.dumps(respuesta, ensure_ascii=True))

if __name__ == '__main__':
    main()
