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


class RecuperadorEntregas:
    """Recuperacion adicional por entrega, con evidencia y sin escribir fuentes."""

    def __init__(self, raiz_atlas, indice):
        import csv
        from collections import defaultdict
        from atlas_core.catalogo_destinos import CatalogoDestinos

        self.indice = indice
        self.filas = defaultdict(list)
        self.catalogo = defaultdict(list)
        self.ledger = None
        raiz = Path(raiz_atlas)
        try:
            with (raiz / 'operacion/actual/analisis_completo_guias.csv').open(encoding='utf-8-sig', newline='') as f:
                for fila in csv.DictReader(f, delimiter=';'):
                    self.filas[(str(fila.get('archivo') or '').strip(), str(fila.get('numero_guia') or '').strip())].append(fila)
            with (raiz / 'operacion/actual/decisiones_aplicadas.json').open(encoding='utf-8-sig') as f:
                ledger = json.load(f)
            if isinstance(ledger, dict) and isinstance(ledger.get('aplicaciones'), list):
                self.ledger = ledger
        except (OSError, ValueError, csv.Error):
            self.filas.clear()
            self.ledger = None
        try:
            destinos = CatalogoDestinos(raiz / 'catalogos_privados/destinos_maestros.json').listar()
            for d in destinos:
                if d.estado_vigencia != 'ACTIVO' or d.estado_calidad != 'CONFIRMADO':
                    continue
                parte = _descomponer(d.direccion)
                comuna = comuna_oficial(d.comuna)
                if not parte or not comuna or comuna == _CIUDAD_GENERICA:
                    continue
                sufijo = comunas_en_sufijo(parte[2])
                if sufijo is None or _comunas_efectivas(sufijo | {comuna}) != {comuna}:
                    continue
                self.catalogo[parte[:2]].append(d)
        except (OSError, ValueError):
            self.catalogo.clear()

    def resolver(self, entrega, docs):
        from atlas_core.destino_operacional import destino_vigente
        from atlas_core.rutas.direccion_operable import direccion_operable

        guias = {str(g).strip() for g in entrega.get('numeros_guia', []) if str(g).strip()}
        if not guias or guias != {str(d.get('numero_guia') or '').strip() for d in docs}:
            return None
        if self.ledger is None or str(entrega.get('localidad_entrega') or '').strip():
            return None
        if str(entrega.get('estado_ruta') or '').upper().strip() not in {'', 'RUTA_CALCULADA', 'SIN_CONEXION', 'PROVEEDOR_NO_DISPONIBLE'}:
            return None
        if str(entrega.get('motivo_ruta') or '').upper().strip() not in {'', 'SIN_CONEXION', 'PROVEEDOR_NO_DISPONIBLE'}:
            return None
        preparados, fuentes, localidades = [], [], set()
        for doc in docs:
            guia, archivo = str(doc.get('numero_guia') or '').strip(), str(doc.get('archivo') or '').strip()
            filas = self.filas.get((archivo, guia), [])
            if not archivo or len(filas) != 1 or destino_vigente(filas[0], self.ledger):
                return None
            # Una correccion documental de destino/comuna tambien es una
            # decision humana y no debe sustituirse por una inferencia.
            if any(isinstance(a, dict) and isinstance(a.get('documento'), dict)
                   and str(a['documento'].get('archivo') or '').strip() == archivo
                   and (a.get('campo') in {'despachar_a_crudo', 'direccion_entrega', 'localidad_entrega'}
                        or a.get('accion') == 'NORMALIZAR_COMUNA_DESTINO')
                   for a in self.ledger['aplicaciones']):
                return None
            if str(doc.get('direccion_operacional') or '').strip() or str(doc.get('comuna_operacional') or '').strip():
                return None
            localidad = comuna_oficial(str(filas[0].get('localidad_entrega') or ''))
            if localidad and localidad != _CIUDAD_GENERICA:
                localidades.add(localidad)
            original = str(doc.get('despachar_a_crudo') or '').strip()
            if not original:
                return None
            operable = direccion_operable(original)
            if evaluar_credibilidad_direccion(operable).nivel != NivelCredibilidad.CONFIABLE:
                return None
            copia = dict(doc, despachar_a_crudo=operable)
            preparados.append(copia)
            fuentes.append({'guia': guia, 'archivo': archivo, 'direccion_documental': original, 'direccion_operable': operable})
        partes = [_descomponer(d['despachar_a_crudo']) for d in preparados]
        if not partes or any(p is None or comunas_en_sufijo(p[2]) is None for p in partes):
            return None
        parcial = {'localidad_entrega': '', 'entregas': json.dumps([entrega]), 'documentos_operacionales': json.dumps(preparados)}
        comuna = comuna_recuperable(parcial, self.indice)
        if comuna and localidades <= {comuna} and any(f['direccion_documental'] != f['direccion_operable'] for f in fuentes):
            return {'comuna': comuna, 'metodo': 'DIRECCION_DOCUMENTAL_OPERABLE', 'documentos': fuentes}
        # El catalogo solo aporta una comuna cuando TODAS las lecturas tienen
        # exactamente calle y numero; no se usa similitud, cliente ni cercania.
        if len({p[:2] for p in partes}) != 1:
            return None
        candidatos = self.catalogo.get(partes[0][:2], [])
        comunas = {comuna_oficial(d.comuna) for d in candidatos}
        if len(comunas) != 1:
            return None
        comuna = next(iter(comunas))
        if not localidades <= {comuna}:
            return None
        preparados = [dict(d, comuna_operacional=comuna) for d in preparados]
        parcial['documentos_operacionales'] = json.dumps(preparados)
        if comuna_recuperable(parcial, self.indice) != comuna:
            return None
        return {'comuna': comuna, 'metodo': 'DESTINO_CONFIRMADO_EXACTO', 'documentos': fuentes,
                'destinos_confirmados': [{'destino_id': d.destino_id, 'direccion': d.direccion, 'comuna': d.comuna} for d in candidatos]}


def proyectar_entregas(viajes, raiz_atlas):
    """Proyecta solo entregas con evidencia adicional, sin modificar el viaje fuente."""
    if raiz_atlas is None:
        return viajes
    indice = IndiceIdentidadDestinos.desde_carpeta(Path(raiz_atlas) / 'catalogos_privados')
    recuperador = RecuperadorEntregas(raiz_atlas, indice)
    salida = []
    for viaje in viajes:
        entregas = _lista(viaje.get('entregas'))
        docs = _lista(viaje.get('documentos_operacionales'))
        nuevas, cambio = [], False
        for entrega in entregas:
            guias = [str(g).strip() for g in entrega.get('numeros_guia', []) if str(g).strip()]
            unicas = [g for g in guias if sum(g in [str(x).strip() for x in e.get('numeros_guia', [])] for e in entregas) == 1
                      and sum(str(d.get('numero_guia') or '').strip() == g for d in docs) == 1]
            asociados = [d for d in docs if str(d.get('numero_guia') or '').strip() in unicas]
            parcial = {'localidad_entrega': '', 'entregas': json.dumps([entrega]),
                       'documentos_operacionales': json.dumps(asociados)}
            previa = comuna_recuperable(parcial, indice) if guias and len(unicas) == len(guias) else ''
            if not previa and len(entregas) == 1:
                previa = comuna_recuperable({**viaje, 'localidad_entrega': ''}, indice)
            declarada = comuna_oficial(str(entrega.get('localidad_entrega') or ''))
            ya_resuelta = previa or (declarada and declarada != _CIUDAD_GENERICA)
            resultado = recuperador.resolver(entrega, asociados) if not ya_resuelta and guias and len(unicas) == len(guias) else None
            consolidada = comuna_oficial(str(viaje.get('localidad_entrega') or '')) if len(entregas) == 1 else ''
            if resultado and consolidada and consolidada != _CIUDAD_GENERICA and consolidada != resultado['comuna']:
                resultado = None
            if resultado:
                nuevas.append({**entrega, 'localidad_entrega': resultado['comuna'], 'comuna_recuperacion': resultado})
                cambio = True
            else:
                nuevas.append(entrega)
        salida.append({**viaje, 'entregas': json.dumps(nuevas, ensure_ascii=False)} if cambio else viaje)
    return salida
