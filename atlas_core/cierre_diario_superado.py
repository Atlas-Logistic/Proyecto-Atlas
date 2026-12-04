"""Cierre administrativo, sin aplicar contenido del diario a la raiz operacional."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from atlas_core.aislamiento_empresas import empresa_de_raiz
from atlas_core.estado_confirmado import (CARPETA_DIARIOS, ClienteEstado, EstadoNoVerificado,
                                          interpretar_diario, operacionales)
from atlas_core.escritor_operativo import lease_desde_entorno

PREFIJO = '.atlas_custodia/cierres_administrativos'


def _hash(datos):
    return hashlib.sha256(datos).hexdigest()


def previsualizar(cliente, diario_rel, empresa):
    marca = cliente.manifiesto()
    version = int(marca['version'])
    archivos = {r: s for r, s, _ in marca['archivos']}
    sha = archivos.get(diario_rel)
    if not diario_rel.startswith(CARPETA_DIARIOS + '/') or not sha:
        raise EstadoNoVerificado('Diario abierto inexistente')
    datos = cliente.descargar(sha)
    diario = interpretar_diario(diario_rel, datos, sha)
    if diario['empresa_id'] != empresa:
        raise EstadoNoVerificado('El diario pertenece a otra empresa')
    if diario['formato'] != 2 or diario['version_base'] > version or diario['pendientes'] or diario['cierra'] or diario['recuperacion']:
        raise EstadoNoVerificado('Diario incompleto o con recuperaciones dependientes')
    actuales = operacionales(archivos)
    rutas = []
    for rel in diario['rutas']:
        actual, base, contenido = actuales.get(rel), diario['huellas_base'][rel], diario['contenido'][rel]
        accion = 'YA_APLICADO' if actual == contenido else 'APLICAR' if actual == base else 'VERSION_POSTERIOR'
        rutas.append({'ruta': rel, 'base': base, 'actual': actual, 'contenido': contenido, 'estado': accion})
    if not any(r['estado'] == 'VERSION_POSTERIOR' for r in rutas):
        raise EstadoNoVerificado('La recuperación no está bloqueada por una versión posterior')
    evidencias = sorted({s for s in (*diario['contenido'].values(), *diario['huellas_base'].values()) if s})
    if len(evidencias) > 197:
        raise EstadoNoVerificado('Demasiadas evidencias para un cierre atómico')
    for huella in evidencias:
        if _hash(cliente.descargar(huella)) != huella:
            raise EstadoNoVerificado('Evidencia corrupta')
    previa = {'diario': diario_rel, 'sha256_diario': sha, 'empresa': empresa, 'version': version,
              'version_base': diario['version_base'], 'rutas': rutas, 'evidencias': evidencias}
    previa['huella_previa'] = _hash(json.dumps(previa, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode())
    return previa


class _CustodiaSinAlineacion:
    """Solo adquiere la exclusión local y Cloud; nunca alinea ni escribe la raíz."""
    def __init__(self, raiz, cliente):
        self.raiz, self.cliente = Path(raiz), cliente
    def alinear(self, lease):
        marca = self.cliente.manifiesto()
        if int(marca['version']) != int(lease.marca['version']):
            raise EstadoNoVerificado('La marca cambió al adquirir')
        from atlas_core.actualizacion_atlas import exigir_compatibilidad
        exigir_compatibilidad({r: s for r, s, _ in marca['archivos']}, self.cliente.descargar)
    def iniciar(self, lease):
        pass


def cerrar(lease, previa, *, autorizado_por, confirmacion):
    from atlas_core.acciones_operacionales import _confirmante_humano
    if not _confirmante_humano(autorizado_por) or confirmacion != 'AUTORIZO CIERRE ADMINISTRATIVO':
        raise EstadoNoVerificado('Autorización humana explícita requerida')
    if not lease.vigente or not lease.renovar():
        raise EstadoNoVerificado('Turno no vigente')
    cliente = lease.custodia.cliente
    nueva = previsualizar(cliente, previa['diario'], previa['empresa'])
    if nueva['huella_previa'] != previa['huella_previa']:
        raise EstadoNoVerificado('Vista previa obsoleta')
    previa = nueva
    marca = cliente.manifiesto()
    if int(marca['version']) != previa['version']:
        raise EstadoNoVerificado('Versión superada')
    clave = previa['sha256_diario']
    raiz = f'{PREFIJO}/{clave}'
    existentes = {r for r, _, _ in marca['archivos']}
    evidencia = [[f'{raiz}/evidencia/{sha}', sha] for sha in previa['evidencias']]
    archivo = f'{raiz}/diario.json'
    auditoria = f'{raiz}/auditoria.json'
    pares = [[previa['diario'], None], [archivo, clave], *evidencia]
    if any(r in existentes for r, _ in pares[1:]) or auditoria in existentes:
        raise EstadoNoVerificado('Ya existe archivo de cierre')
    registro = {'tipo': 'CIERRE_ADMINISTRATIVO_VERSION_POSTERIOR', 'previa': previa,
                'autorizado_por': autorizado_por.strip(), 'confirmacion': confirmacion,
                'escritor_id': lease.escritor_id, 'epoca': lease.epoca,
                'fecha_utc': datetime.now(timezone.utc).isoformat()}
    datos = json.dumps(registro, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()
    sha_auditoria = _hash(datos)
    cliente.subir(sha_auditoria, datos, lease.lease_token)
    pares.append([auditoria, sha_auditoria])
    version = cliente.confirmar(lease.lease_token, previa['version'], pares)
    return {'estado': 'CERRADO', 'version': version, 'auditoria': auditoria, 'diario_preservado': archivo}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raiz-atlas', required=True)
    p.add_argument('--diario', required=True)
    p.add_argument('--huella-previa')
    p.add_argument('--autorizado-por')
    p.add_argument('--confirmacion')
    args = p.parse_args()
    lease = lease_desde_entorno()
    if lease is None:
        p.error('Falta credencial Cloud')
    cliente = ClienteEstado(lease.base_url, lease.token_motor, lease.timeout)
    empresa = empresa_de_raiz(args.raiz_atlas)
    previa = previsualizar(cliente, args.diario, empresa)
    if not args.huella_previa:
        print(json.dumps(previa, ensure_ascii=False))
        return
    if previa['huella_previa'] != args.huella_previa:
        raise EstadoNoVerificado('Vista previa obsoleta')
    lease.custodia = _CustodiaSinAlineacion(args.raiz_atlas, cliente)
    with lease:
        if not lease.adquirir():
            raise EstadoNoVerificado('No se pudo adquirir el turno: ' + lease.motivo)
        resultado = cerrar(lease, previa, autorizado_por=args.autorizado_por or '', confirmacion=args.confirmacion or '')
    print(json.dumps(resultado, ensure_ascii=False))


if __name__ == '__main__':
    main()
