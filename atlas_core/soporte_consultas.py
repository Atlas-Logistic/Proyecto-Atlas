"""Soporte SEMÁNTICO de una respuesta de Consultas Atlas (sólo presentación).

Caso real (Desktop, 2026-10-02): "cuantos choferes tenemos confirmados en
atlas" respondía "19 choferes." y "Ver soporte" mostraba 355 filas de
viajes (fecha, guía, cliente, material, km...): no era la evidencia de la
cifra. El soporte debe mostrar las entidades que componen la respuesta:

- conteo/listado de choferes -> los choferes contados;
- conteo/listado de clientes, obras, patentes, destinos... -> esos valores;
- conteo de guías -> las guías;
- listado/conteo de viajes -> los viajes;
- agregados (kg, km, tiempo, agrupaciones) -> sólo los viajes que aportan
  al cálculo, con la columna del valor sumado.

Nunca recalcula la respuesta ni inventa filas: deriva todo de las filas ya
devueltas por el ejecutor (`viajes_soporte`) con los mismos helpers de
`consultas_atlas`. Nunca expone identificadores internos ni datos técnicos.
Devuelve None cuando no hay un soporte semántico mejor que el actual
(Desktop conserva entonces su presentación de siempre)."""
from __future__ import annotations

from collections import Counter
from typing import Mapping, Sequence

from atlas_core.consultas_atlas import (
    _CHOFERES_AUSENTES, _COLUMNA_RELACION, _COLUMNAS_MULTIVALOR, DOMINIO_ASOCIACIONES_PATENTE_CHOFER,
    DOMINIO_EVENTOS, DOMINIO_VIAJES, FILTROS_OBSERVACION, METRICA_COUNT_DISTINCT_CHOFER, METRICA_COUNT_DISTINCT_RELACION,
    METRICA_COUNT_GUIAS,
    METRICA_COUNT_PATENTES_SIN_CHOFER, METRICA_COUNT_VIAJES, METRICA_LIST_DISTINCT_CHOFER,
    METRICA_LIST_RELACION, METRICA_LISTAR_VIAJES, METRICA_SUM_KM, METRICA_SUM_PESO, METRICA_SUM_TIEMPO,
    ResultadoConsultaAtlas, _campos_presencia, _claves_agrupacion, _guias_coincidentes, _valor_metrica,
    _valores_multivalor, campos_ausentes_en_viaje, normalizar_texto_atlas, _parsear_fecha_dataset,
)

# Entidad (singular/plural) y encabezado por relación -- siempre lenguaje humano.
_ENTIDAD_RELACION = {
    "chofer": ("CHOFERES", "Chofer", "chofer", "choferes"),
    "cliente": ("CLIENTES", "Cliente", "cliente", "clientes"),
    "obra": ("OBRAS", "Obra", "obra", "obras"),
    "destino": ("DESTINOS", "Destino", "destino", "destinos"),
    "comuna": ("COMUNAS", "Comuna", "comuna", "comunas"),
    "material": ("MATERIALES", "Material", "material", "materiales"),
    "tipo_carga": ("TIPOS_CARGA", "Tipo de carga", "tipo de carga", "tipos de carga"),
    "guia": ("GUIAS", "Guía", "guía", "guías"),
    "patente_tracto": ("PATENTES", "Patente", "patente", "patentes"),
    "patente_rampla": ("PATENTES", "Patente", "patente", "patentes"),
    "vehiculo": ("PATENTES", "Patente", "patente", "patentes"),
    "transporte": ("TRANSPORTES", "Transporte", "transporte", "transportes"),
}
_COLUMNA_VALOR_AGREGADO = {
    METRICA_SUM_PESO: ("peso_total_viaje_kg", "Kg"),
    METRICA_SUM_KM: ("distancia_km", "Km calculados"),
    METRICA_SUM_TIEMPO: ("duracion_min", "Minutos"),
}


def _texto(valor: object) -> str:
    return str(valor if valor is not None else "").strip()


def _soporte(tipo: str, columnas: Sequence[str], filas: Sequence[Sequence[object]], *, resumen: str) -> dict:
    return {
        "tipo": tipo, "resumen": resumen, "columnas": list(columnas),
        "filas": [[_texto(c) for c in fila] for fila in filas],
    }


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _entidades_con_viajes(
    viajes: Sequence[Mapping[str, str]], extraer, *, excluir: frozenset[str] = frozenset(),
) -> list[tuple[str, int]]:
    """Valores distintos (por identidad normalizada, mostrando la grafía
    más frecuente) con la cantidad de viajes en que aparecen."""
    grafias: dict[str, Counter] = {}
    viajes_por_clave: Counter = Counter()
    for viaje in viajes:
        claves_viaje: set[str] = set()
        for valor in extraer(viaje):
            texto = _texto(valor)
            clave = normalizar_texto_atlas(texto)
            if not texto or clave in excluir:
                continue
            grafias.setdefault(clave, Counter())[texto] += 1
            claves_viaje.add(clave)
        viajes_por_clave.update(claves_viaje)
    filas = [(grafias[c].most_common(1)[0][0], viajes_por_clave[c]) for c in grafias]
    return sorted(filas, key=lambda f: (-f[1], f[0]))


def _fila_viaje(viaje: Mapping[str, str], *extra: str) -> list[str]:
    fecha = _texto(viaje.get("fecha"))
    if not fecha:
        fecha = "Sin fecha"
    elif _parsear_fecha_dataset(fecha) is None:
        fecha = f"Fecha no interpretable: {fecha}"
    return [
        fecha, _texto(viaje.get("numero_transporte")),
        _texto(viaje.get("numeros_guia")), _texto(viaje.get("choferes")), _texto(viaje.get("clientes")), *extra,
    ]


_COLUMNAS_VIAJE = ["Fecha", "Transporte", "Guías", "Chofer", "Cliente"]

_NOMBRE_DATO = {
    "patente_tracto": "patente del tracto", "patente_rampla": "patente de la rampla", "material": "material",
    "tipo_carga": "tipo de carga", "destino": "dirección", "obra": "obra", "cliente": "cliente", "rut": "RUT",
    "chofer": "chofer", "comuna": "comuna", "region": "región", "origen": "planta de origen", "peso": "peso",
    "numero_guia": "número de guía", "numero_transporte": "número de transporte", "fecha": "fecha",
}

_ESTADO_CONFIRMACION_LEGIBLE = {
    "APROBADA": "Confirmada",
    "REPORTADA": "Pendiente de confirmación",
    "ENVIADA": "Pendiente de confirmación",
    "PENDIENTE_RESPUESTA": "Pendiente de confirmación",
    "RECHAZADA": "Rechazada",
}


def _soporte_eventos(resultado: ResultadoConsultaAtlas) -> dict:
    """Vista operacional de eventos, sin la traza técnica persistida."""
    filas = []
    for evento in resultado.viajes_soporte:
        snapshot = evento.get("snapshot") if isinstance(evento.get("snapshot"), Mapping) else {}
        guias = evento.get("numeros_guia", ())
        guias_texto = " | ".join(str(g).strip() for g in guias if str(g).strip()) if isinstance(guias, (list, tuple, set)) else _texto(guias)
        estado = _ESTADO_CONFIRMACION_LEGIBLE.get(_texto(evento.get("estado_gestion")), "Sin confirmación registrada")
        filas.append([
            _texto(evento.get("fecha_evento") or evento.get("fecha_operacional")),
            _texto(evento.get("numero_transporte")), guias_texto,
            _texto(evento.get("chofer") or snapshot.get("chofer")), estado,
        ])
    return _soporte(
        "ESTADIAS", ["Fecha", "Transporte", "Guías", "Chofer", "Estado de confirmación"], filas,
        resumen=_plural(len(filas), "estadía", "estadías"),
    )


def _pesos(valor: str) -> str:
    return "$" + f"{int(valor):,}".replace(",", ".") if str(valor).isdigit() else ""


def _soporte_observaciones(viajes) -> dict:
    """Viajes con su adicional (confirmado o pendiente, con monto
    confirmado o declarado y su origen) y la observación que lo sustenta."""
    filas = []
    for v in viajes:
        estado = _texto(v.get("_adicional_estado"))
        montos = [m for m in _texto(v.get("_adicional_montos")).split("|") if m]
        if estado == "CONFIRMADO":
            adicional = "Confirmado"
            monto = " + ".join(_pesos(m) for m in montos)
        elif estado == "PENDIENTE":
            adicional = "Pendiente de confirmar monto"
            declarado = _texto(v.get("_adicional_declarado"))
            monto = f"{_pesos(declarado)} declarado" if declarado else "Sin monto"
        else:
            adicional, monto = "Sin adicional", ""
        filas.append(_fila_viaje(v, adicional, monto, _texto(v.get("_adicional_origen")),
                                 _texto(v.get("_observaciones_texto"))))
    return _soporte("VIAJES", [*_COLUMNAS_VIAJE, "Adicional", "Monto", "Origen", "Observación"], filas,
                    resumen=_plural(len(filas), "viaje", "viajes"))


def _observacion(viaje: Mapping[str, str]) -> str:
    """Texto ya proyectado por el Motor; elimina repeticiones sin tocar origen.
    Usa las líneas completas del viaje (cada línea escrita una vez) y, si la
    fila no las trae, el texto proyectado de siempre."""
    lineas = viaje.get("_observaciones_lineas")
    if isinstance(lineas, list):
        return " | ".join(str(l) for l in lineas if str(l).strip())
    partes, vistas = [], set()
    for parte in _texto(viaje.get("_observaciones_texto")).split(" | "):
        limpio = parte.strip()
        clave = normalizar_texto_atlas(limpio)
        if limpio and clave not in vistas:
            partes.append(limpio); vistas.add(clave)
    return " | ".join(partes)


def _filas_viaje_con_observacion(viajes, construir):
    filas = [construir(v) for v in viajes]
    observaciones = [_observacion(v) for v in viajes]
    if any(observaciones):
        return [fila + [observaciones[i]] for i, fila in enumerate(filas)], True
    return filas, False


def soporte_semantico(resultado: ResultadoConsultaAtlas) -> dict | None:
    consulta = resultado.consulta_interpretada
    viajes = list(resultado.viajes_soporte)
    metrica = consulta.metrica

    if consulta.dominio == DOMINIO_ASOCIACIONES_PATENTE_CHOFER and metrica == METRICA_COUNT_PATENTES_SIN_CHOFER:
        filas = [[r.get("patente"), r.get("transportes_soporte"), r.get("guias_soporte")] for r in viajes]
        return _soporte("PATENTES", ["Patente", "Transportes", "Guías"], filas,
                        resumen=_plural(len(filas), "patente sin chofer asociado", "patentes sin chofer asociado"))
    # Las estadías persisten trazabilidad técnica (tipo, IDs, procedencia).
    # Su vista de soporte siempre pasa por esta proyección operacional.
    if consulta.dominio == DOMINIO_EVENTOS and consulta.filtros.get("tipo_evento") == "TIENE_ESTADIA":
        return _soporte_eventos(resultado)
    if consulta.dominio != DOMINIO_VIAJES:
        return None  # incidencias/eventos ya tienen su propia vista semántica en Desktop

    if any(f in consulta.filtros for f in FILTROS_OBSERVACION):
        return _soporte_observaciones(viajes)

    if metrica in (METRICA_COUNT_DISTINCT_CHOFER, METRICA_LIST_DISTINCT_CHOFER):
        entidades = _entidades_con_viajes(
            viajes, lambda v: _valores_multivalor(v, "choferes"), excluir=_CHOFERES_AUSENTES,
        )
        return _soporte("CHOFERES", ["Chofer", "Viajes"], entidades,
                        resumen=_plural(len(entidades), "chofer", "choferes"))

    if metrica in (METRICA_LIST_RELACION, METRICA_COUNT_DISTINCT_RELACION) and consulta.relacion:
        tipo, encabezado, singular, plural = _ENTIDAD_RELACION.get(
            consulta.relacion, ("VALORES", "Valor", "valor", "valores"),
        )
        if consulta.relacion == "guia":
            filas = [
                [guia, _texto(v.get("numero_transporte")), _texto(v.get("fecha"))]
                for v in viajes for guia in _guias_coincidentes(v, consulta)
            ]
            filas = sorted({tuple(f) for f in filas}, key=lambda f: f[0])
            return _soporte("GUIAS", ["Guía", "Transporte", "Fecha"], filas,
                            resumen=_plural(len(filas), "guía", "guías"))
        if consulta.relacion == "vehiculo":
            extraer = lambda v: (*_valores_multivalor(v, "patentes_tracto"), *_valores_multivalor(v, "patentes_rampla"))  # noqa: E731
        else:
            columna = _COLUMNA_RELACION[consulta.relacion]
            extraer = (
                (lambda v, c=columna: _valores_multivalor(v, c)) if columna in _COLUMNAS_MULTIVALOR
                else (lambda v, c=columna: (_texto(v.get(c)),))
            )
        entidades = _entidades_con_viajes(viajes, extraer, excluir=frozenset({"", "NO ENCONTRADO"}))
        return _soporte(tipo, [encabezado, "Viajes"], entidades, resumen=_plural(len(entidades), singular, plural))

    if metrica == METRICA_COUNT_GUIAS and consulta.agrupacion is None:
        filas = sorted({
            (guia, _texto(v.get("numero_transporte")), _texto(v.get("fecha")))
            for v in viajes for guia in _guias_coincidentes(v, consulta) if _texto(guia)
        }, key=lambda f: f[0])
        return _soporte("GUIAS", ["Guía", "Transporte", "Fecha"], filas, resumen=_plural(len(filas), "guía", "guías"))

    if metrica in _COLUMNA_VALOR_AGREGADO:
        _, encabezado = _COLUMNA_VALOR_AGREGADO[metrica]
        usados = [(v, _valor_metrica(v, metrica, consulta)) for v in viajes]
        usados = [(v, valor) for v, valor in usados if valor]
        filas = [_fila_viaje(v, f"{valor:g}") for v, valor in usados]
        return _soporte("VIAJES", [*_COLUMNAS_VIAJE, encabezado], filas,
                        resumen=_plural(len(filas), "viaje usado en el cálculo", "viajes usados en el cálculo"))

    if metrica in (METRICA_COUNT_VIAJES, METRICA_LISTAR_VIAJES) and consulta.filtros.get("ausente_alguno"):
        # Faltantes generales: un viaje por fila con todos sus datos faltantes.
        campos = _campos_presencia(consulta.filtros["ausente_alguno"])
        filas = [
            _fila_viaje(v, ", ".join(_NOMBRE_DATO.get(c, c) for c in campos_ausentes_en_viaje(v, campos)))
            for v in viajes
        ]
        return _soporte("VIAJES", [*_COLUMNAS_VIAJE, "Datos faltantes"], filas,
                        resumen=_plural(len(filas), "viaje con datos faltantes", "viajes con datos faltantes"))

    if metrica in (METRICA_COUNT_VIAJES, METRICA_LISTAR_VIAJES) or consulta.agrupacion:
        columnas = list(_COLUMNAS_VIAJE)
        if consulta.agrupacion and consulta.agrupacion not in ("chofer", "cliente"):
            columnas.append(consulta.agrupacion.replace("_", " ").capitalize())
            filas = [_fila_viaje(v, " | ".join(_claves_agrupacion(v, consulta.agrupacion))) for v in viajes]
        else:
            filas = [_fila_viaje(v) for v in viajes]
        filas, tiene_obs = _filas_viaje_con_observacion(viajes, lambda v: _fila_viaje(v, " | ".join(_claves_agrupacion(v, consulta.agrupacion))) if consulta.agrupacion and consulta.agrupacion not in ("chofer", "cliente") else _fila_viaje(v))
        if tiene_obs: columnas.append("Observación")
        return _soporte("VIAJES", columnas, filas, resumen=_plural(len(filas), "viaje", "viajes"))
    return None
