"""Proyeccion conservadora de comunas ausentes del listado B1; sin escritura."""
from __future__ import annotations

import json
from pathlib import Path

from atlas_core.credibilidad_campos import NivelCredibilidad, evaluar_credibilidad_direccion
from atlas_core.direccion_equivalente import _CIUDAD_GENERICA, _descomponer, _comunas_efectivas, comuna_oficial, comunas_en_sufijo
from atlas_core.identidad_destino import IndiceIdentidadDestinos
from atlas_core.territorio_chile import normalizar_comuna, region_valida


def _lista(valor):
    try:
        datos = json.loads(str(valor or ''))
    except (ValueError, TypeError):
        return []
    return datos if isinstance(datos, list) and all(isinstance(x, dict) for x in datos) else []


def comuna_recuperable(viaje, indice):
    """Solo una entrega, evidencias de todas sus guias y sin conflicto geografico."""
    if str(viaje.get('localidad_entrega') or '').strip():
        return ''
    entregas = _lista(viaje.get('entregas'))
    docs = _lista(viaje.get('documentos_operacionales'))
    if not entregas or not docs:
        return ''
    if len(entregas) > 1:
        # Cada destino debe resolver su propia comuna; nunca se presta una
        # comuna de otra entrega. Solo se consolida si todas coinciden.
        por_guia = {str(d.get('numero_guia') or '').strip(): d for d in docs}
        if '' in por_guia or len(por_guia) != len(docs):
            return ''
        usadas, comunas = set(), set()
        for entrega in entregas:
            guias = {str(g).strip() for g in entrega.get('numeros_guia', []) if str(g).strip()}
            if not guias or guias & usadas or not guias <= por_guia.keys():
                return ''
            usadas |= guias
            parcial = {'localidad_entrega': '', 'entregas': json.dumps([entrega]),
                       'documentos_operacionales': json.dumps([por_guia[g] for g in guias])}
            comuna = comuna_recuperable(parcial, indice)
            if not comuna:
                return ''
            comunas.add(comuna)
        return next(iter(comunas)) if usadas == set(por_guia) and len(comunas) == 1 else ''
    entrega = entregas[0]
    guias = {str(x).strip() for x in entrega.get('numeros_guia', []) if str(x).strip()}
    if not guias or guias != {str(d.get('numero_guia') or '').strip() for d in docs}:
        return ''
    estado = str(entrega.get('estado_ruta') or '').upper().strip()
    motivo = str(entrega.get('motivo_ruta') or '').upper().strip()
    if estado not in {'', 'RUTA_CALCULADA', 'SIN_CONEXION', 'PROVEEDOR_NO_DISPONIBLE'}:
        return ''
    if motivo and motivo not in {'SIN_CONEXION', 'PROVEEDOR_NO_DISPONIBLE'}:
        return ''
    claves, comunas, identidades = [], set(), []
    texto_comuna_entrega = str(entrega.get('localidad_entrega') or '').strip()
    comuna_entrega = comuna_oficial(texto_comuna_entrega)
    if texto_comuna_entrega and not comuna_entrega:
        return ''
    if comuna_entrega == _CIUDAD_GENERICA:
        return ''
    if comuna_entrega:
        comunas.add(comuna_entrega)
    for doc in docs:
        textos = [str(doc.get(k) or '').strip() for k in ('despachar_a_crudo', 'direccion_operacional')]
        textos = [t for t in textos if t and t.upper() not in {'NO ENCONTRADO', 'REVISAR', 'ILEGIBLE', 'NO DISPONIBLE'}]
        if not textos or any(evaluar_credibilidad_direccion(t).nivel != NivelCredibilidad.CONFIABLE for t in textos):
            return ''
        texto_conocida = str(doc.get('comuna_operacional') or '').strip()
        conocida = comuna_oficial(texto_conocida)
        if texto_conocida and not conocida:
            return ''
        if conocida == _CIUDAD_GENERICA:
            return ''
        partes = [_descomponer(t) for t in textos]
        identidad = indice.identificar(textos, comunas_conocidas={conocida, comuna_entrega} - {''})
        if identidad:
            identidades.append(identidad.clave)
            comunas.add(comuna_oficial(identidad.comuna))
        else:
            identidades.append(None)
        claves_doc = set()
        for parte in partes:
            if parte is None:
                if not identidad:
                    return ''
                continue
            calle, numero, sufijo = parte
            candidatas = comunas_en_sufijo(sufijo)
            if candidatas is None:
                if not identidad:
                    return ''
                continue
            claves_doc.add((calle, numero))
            comunas.update(_comunas_efectivas(candidatas))
        if len(claves_doc) > 1 and not identidad:
            return ''
        claves.append(next(iter(claves_doc)) if len(claves_doc) == 1 else None)
        if conocida:
            comunas.add(conocida)
    comunas = _comunas_efectivas(comunas)
    if len(comunas) != 1 or _CIUDAD_GENERICA in comunas or '' in comunas:
        return ''
    region = str(entrega.get('region_entrega') or '').strip()
    region_oficial = region_valida(region) if region else ''
    region_comuna = normalizar_comuna(next(iter(comunas))).region or ''
    if region and (not region_oficial or (region_comuna and region_oficial.casefold() != region_comuna.casefold())):
        return ''
    if not (all(identidades) and len(set(identidades)) == 1):
        if None in claves or len(set(claves)) != 1:
            return ''
    return next(iter(comunas))


def proyectar_comunas(viajes, raiz_atlas):
    """Devuelve nuevas filas; nunca modifica el reporte ni las fuentes."""
    if raiz_atlas is None:
        return viajes
    indice = IndiceIdentidadDestinos.desde_carpeta(Path(raiz_atlas) / 'catalogos_privados')
    salida = []
    for viaje in viajes:
        comuna = comuna_recuperable(viaje, indice)
        salida.append({**viaje, 'localidad_entrega': comuna} if comuna else viaje)
    return salida
