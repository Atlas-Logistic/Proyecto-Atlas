"""P-028 -- ubicar en el mapa el destino que una persona ya confirmó.

Las tarjetas de ruta de un destino confirmado («el destino está confirmado,
pero falta una ubicación precisa») no tenían cómo recibir el punto: la frase
«la coordenada del destino X es …» exige el nombre exacto de un registro del
catálogo, y muchos destinos confirmados no tienen registro o lo tienen
escrito de otra forma (casos 17/12: CATEDRAL 758 Cauquenes, CAMINO LONQUÉN
15388, CAMINO EL NOVICIADO).

`DOCUMENTO_UBICAR_DESTINO` recibe el punto que la persona verificó (una
coordenada o un enlace de Google Maps) para el destino VIGENTE de la guía:

* nunca cambia la dirección ni la comuna confirmadas;
* se rechaza si la base territorial dice que el punto está fuera de esa
  comuna, o si el catálogo ya tiene varias ubicaciones para ese destino (eso
  se decide eligiendo una, no agregando otra);
* calcula la ruta de TODAS las guías cuyo destino vigente es ese mismo
  destino y que hoy no tienen ruta (las muestra antes de confirmar); las que
  ya tienen ruta no cambian;
* deja el punto en el catálogo como coordenada canónica confirmada, para
  que los documentos futuros con ese destino lo reutilicen sin preguntar.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Mapping

METODO_UBICACION = "UBICACION_CONFIRMADA_POR_PERSONA"
RADIO_TERRITORIAL_M = 1500.0
TERRITORIO_DENTRO = "DENTRO"
TERRITORIO_FUERA = "FUERA"
TERRITORIO_SIN_COBERTURA = "SIN_COBERTURA"

_NUMERO = r"-?\d{1,3}(?:[.,]\d+)?"
# «-33.4565, -70.5700», «-33.4565 -70.5700», «(-33.4565, -70.5700)»
_PAR = re.compile(rf"(?P<lat>-\d{{1,2}}\.\d{{3,}})\s*[,;\s]\s*(?P<lon>-\d{{2,3}}\.\d{{3,}})")
# Enlaces de Google Maps: …/@-33.45,-70.57,17z · ?q=-33.45,-70.57 · ll= · /place/-33.45,-70.57
_ENLACE = re.compile(r"(?:@|[?&](?:q|ll|query|destination)=|/place/|/search/)\s*(?P<lat>-\d{1,2}\.\d+)\s*(?:,|%2C)\s*(?P<lon>-\d{2,3}\.\d+)",
                     re.I)
# Coordenada de un marcador en la URL de un lugar: !3d-33.45!4d-70.57
_ENLACE_MARCADOR = re.compile(r"!3d(?P<lat>-\d{1,2}\.\d+)!4d(?P<lon>-\d{2,3}\.\d+)")
_LATITUD_CHILE = (-56.5, -17.0)
_LONGITUD_CHILE = (-76.0, -66.0)


def coordenada_escrita(texto: str) -> tuple[float, float] | None:
    """(latitud, longitud) de una coordenada o de un enlace de Google Maps
    escrito por una persona, o None. Con un enlace se prefiere el marcador
    del lugar (`!3d…!4d…`) sobre el centro de la vista (`@…`)."""
    texto = str(texto or "")
    for patron in (_ENLACE_MARCADOR, _ENLACE, _PAR):
        m = patron.search(texto)
        if m:
            try:
                return float(m.group("lat").replace(",", ".")), float(m.group("lon").replace(",", "."))
            except ValueError:
                return None
    return None


def en_chile(latitud: float, longitud: float) -> bool:
    return _LATITUD_CHILE[0] <= latitud <= _LATITUD_CHILE[1] and _LONGITUD_CHILE[0] <= longitud <= _LONGITUD_CHILE[1]


def enlace_google_maps(latitud: float | str, longitud: float | str) -> str:
    return f"https://www.google.com/maps/search/?api=1&query={float(latitud):.6f},{float(longitud):.6f}"


def enlace_busqueda_google_maps(direccion: str, comuna: str) -> str:
    from urllib.parse import quote
    return "https://www.google.com/maps/search/?api=1&query=" + quote(f"{direccion}, {comuna}, Chile")


def territorio(raiz_atlas: str | Path, comuna: str, latitud: float, longitud: float) -> str:
    """¿El punto está en la comuna? Evidencia de la base territorial INE
    (Región Metropolitana). Fuera de su cobertura no se afirma nada."""
    try:
        from atlas_core.geografia.base_local import cargar_base_geografica_local_ine
        base = cargar_base_geografica_local_ine(raiz=raiz_atlas)
    except Exception:  # noqa: BLE001 -- sin base no hay evidencia, nunca un bloqueo propio
        base = None
    if base is None:
        return TERRITORIO_SIN_COBERTURA
    cubre = base.comuna_cubre_punto(comuna=comuna, latitud=latitud, longitud=longitud, radio_m=RADIO_TERRITORIAL_M)
    if cubre is None:
        return TERRITORIO_SIN_COBERTURA
    return TERRITORIO_DENTRO if cubre else TERRITORIO_FUERA


def _clave(direccion: str, comuna: str) -> tuple[str, str]:
    from atlas_core.catalogo_destinos import forma_comparable_direccion
    from atlas_core.direccion_equivalente import comuna_oficial
    return forma_comparable_direccion(direccion), comuna_oficial(comuna) or forma_comparable_direccion(comuna)


def guias_mismo_destino(filas: Iterable[Mapping[str, str]], ledger: Mapping[str, object], *,
                        direccion: str, comuna: str) -> tuple[list[dict], list[dict]]:
    """(sin ruta, con ruta): documentos cuyo destino humano VIGENTE es este
    mismo destino (misma dirección comparable y comuna oficial)."""
    from atlas_core.destino_operacional import (
        RUTA_CALCULADA, archivos_con_destino_decidido, destino_vigente, proyectar_destino,
    )
    objetivo = _clave(direccion, comuna)
    decididos = archivos_con_destino_decidido(ledger)
    pendientes, calculadas = [], []
    for fila in filas:
        vigente = destino_vigente(fila, ledger, archivos_con_decision=decididos)
        if not vigente or _clave(vigente["direccion"], vigente["comuna"]) != objetivo:
            continue
        efectiva = proyectar_destino(fila, ledger, archivos_con_decision=decididos)
        destino = {"archivo": str(fila.get("archivo") or ""), "guia": str(fila.get("numero_guia") or ""),
                   "transporte": str(fila.get("numero_transporte") or ""), "vigente": vigente, "fila": dict(fila)}
        if efectiva.get("estado_ruta") == RUTA_CALCULADA and str(efectiva.get("distancia_km") or "").strip():
            calculadas.append({**destino, "km": str(efectiva.get("distancia_km") or "")})
        else:
            pendientes.append(destino)
    return pendientes, calculadas


def ubicacion_para(comuna: str, latitud: float, longitud: float, territorio_verificado: str) -> dict[str, str]:
    """Ubicación con los códigos oficiales de la comuna (igual que una
    ubicación del catálogo) y su procedencia humana."""
    from atlas_core.geografia import EstadoNormalizacion, cargar_geografia
    ubicacion = {"latitud_entrega": str(float(latitud)), "longitud_entrega": str(float(longitud)),
                 "region_entrega": "", "codigo_pais": "", "codigo_unidad": "", "codigo_contexto": "",
                 "metodo_ubicacion": METODO_UBICACION, "territorio_verificado": territorio_verificado}
    geografia = cargar_geografia("CL")
    normalizada = geografia.normalizar(comuna)
    if normalizada.estado == EstadoNormalizacion.EXACTA and normalizada.unidad is not None:
        contexto = geografia.parametros_geocodificacion(normalizada.unidad)
        ubicacion.update(region_entrega=contexto.nombre_contexto, codigo_pais=contexto.codigo_pais,
                         codigo_unidad=contexto.codigo_unidad, codigo_contexto=contexto.codigo_contexto)
    return ubicacion


def puntos_registrados(carpeta_catalogos: str | Path, direccion: str, comuna: str) -> list:
    """Puntos que el catálogo ya confirma para este destino (consolidados)."""
    from atlas_core.identidad_destino import IndiceIdentidadDestinos
    puntos = IndiceIdentidadDestinos.desde_carpeta(carpeta_catalogos).puntos_confirmados(direccion, comuna)
    return list(puntos or [])


MISMO_PUNTO_M = 150.0


def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from math import asin, cos, radians, sin, sqrt
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371000.0 * asin(sqrt(a))


_PAR_IMPRECISO = re.compile(r"-\d{1,2}(?:[.,]\d{0,3})?\s*[,;\s]\s*-\d{2,3}(?:[.,]\d{0,3})?\b")


def coordenada_imprecisa(texto: str) -> bool:
    """Un par latitud/longitud con menos de 4 decimales (más de ~100 m de
    incertidumbre): no se acepta como ubicación de entrega."""
    return coordenada_escrita(texto) is None and _PAR_IMPRECISO.search(str(texto or "")) is not None


# ------------------------------------------------- bloqueo de una tarjeta de ruta

BLOQUEO_UBICACIONES = "UBICACIONES_CONTRADICTORIAS"
BLOQUEO_ORIGEN = "ORIGEN"
BLOQUEO_UBICACION = "UBICACION"
BLOQUEO_TECNICO = "TECNICO"
_MOTIVOS_ORIGEN = frozenset({"PLANTA_ORIGEN_DESCONOCIDA", "PLANTA_SIN_COORDENADAS_EN_CATALOGO",
                             "ORIGEN_MODIFICADO_RUTA_PENDIENTE", "ORIGEN_NO_CONFIRMADO", "ORIGEN_IGUAL_DESTINO"})


def _base(motivo: str) -> str:
    return str(motivo or "").split("(", 1)[0].split(":", 1)[0].strip().upper()


def clasificar_bloqueo_ruta(fila: Mapping[str, object], vigente: Mapping[str, object], motivo: str, *,
                            carpeta_catalogos, intento: Mapping[str, object] | None = None) -> dict:
    """Qué impide la ruta de un destino YA confirmado y qué puede hacer la
    persona DESDE la tarjeta. Nunca decide: describe.

    * UBICACIONES_CONTRADICTORIAS -- el catálogo tiene varios puntos para el
      destino: candidatos con su enlace de Google Maps; se elige uno.
    * ORIGEN -- la planta de origen es desconocida, no tiene punto o cambió.
    * TECNICO -- fallo transitorio del proveedor con reintentos automáticos
      pendientes: no es una decisión operativa (`decision_operacional` False).
    * UBICACION -- falta el punto del destino: buscarlo en Google Maps y pegar
      el enlace o la coordenada.
    """
    from atlas_core.reintento_rutas_pendientes import MAX_INTENTOS_TRANSITORIOS, _transitorio
    direccion, comuna = str(vigente.get("direccion") or ""), str(vigente.get("comuna") or "")
    guia = str(fila.get("numero_guia") or "")
    busqueda = enlace_busqueda_google_maps(direccion, comuna)
    try:
        puntos = puntos_registrados(carpeta_catalogos, direccion, comuna)
    except Exception:  # noqa: BLE001 -- sin catálogo legible no hay candidatos que mostrar
        puntos = []
    base = _base(motivo)
    if len(puntos) > 1:
        candidatos = [{"numero": i, "destino_id": str(getattr(p, "destino_id", "") or ""),
                       "nombre": str(getattr(p, "nombre_destino", "") or getattr(p, "direccion", "") or ""),
                       "latitud": float(p.latitud), "longitud": float(p.longitud),
                       "enlace": enlace_google_maps(p.latitud, p.longitud)} for i, p in enumerate(puntos, 1)]
        return {"bloqueo": BLOQUEO_UBICACIONES, "decision_operacional": True, "candidatos": candidatos,
                "enlace_busqueda": busqueda, "recalcular_disponible": False,
                "explicacion": (f"{direccion} ({comuna}) tiene {len(candidatos)} ubicaciones registradas y Atlas no "
                                "elige entre ellas. Compáralas en el mapa y elige la correcta."),
                "acciones": [f"es la {c['numero']}" for c in candidatos]
                + ["pega el enlace de Google Maps del punto correcto si no es ninguna"]}
    planta_igual = _planta_en_destino(carpeta_catalogos, fila, direccion, comuna)
    if base in _MOTIVOS_ORIGEN or not str(fila.get("planta_origen_id") or "").strip() or planta_igual:
        transporte = str(fila.get("numero_transporte") or "").strip()
        sin_transporte = not re.fullmatch(r"\d{10}", transporte)
        if planta_igual:
            explicacion = (f"El destino confirmado {direccion} ({comuna}) parece ser la misma planta de origen "
                           f"({planta_igual}): una ruta de la planta a sí misma no tiene sentido. Revisa en el original "
                           "de qué planta salió la carga o a dónde se entregó.")
        elif sin_transporte:
            explicacion = ("El destino está confirmado, pero la guía no tiene número de transporte y por eso Atlas no "
                           "puede determinar la planta de origen. Escribe el transporte que se lee en el original.")
        else:
            explicacion = "El destino está confirmado, pero falta una planta de origen válida para calcular la ruta."
        return {"bloqueo": BLOQUEO_ORIGEN, "decision_operacional": True, "candidatos": [],
                "enlace_busqueda": busqueda, "recalcular_disponible": False, "explicacion": explicacion,
                "acciones": ([f"El transporte de la guía {guia} es <10 dígitos>"] if sin_transporte else [])
                + [f"la planta de origen de la guía {guia} es <planta>"]
                + (["o corrige la dirección: «la dirección es CALLE 123, COMUNA»"] if planta_igual else [])}
    intentos = int((intento or {}).get("intentos_transitorios") or 0) if isinstance(intento, Mapping) else 0
    if _transitorio(motivo):
        agotado = intentos >= MAX_INTENTOS_TRANSITORIOS
        return {"bloqueo": BLOQUEO_TECNICO, "decision_operacional": agotado, "candidatos": [],
                "enlace_busqueda": busqueda, "recalcular_disponible": True,
                "reintento": {"intentos": intentos, "maximo": MAX_INTENTOS_TRANSITORIOS, "agotado": agotado},
                "explicacion": ("El servicio de rutas no respondió; Atlas lo reintenta automáticamente. No necesitas hacer nada."
                                if not agotado else
                                f"El servicio de rutas falló {intentos} veces seguidas. Recalcula cuando haya conexión."),
                "acciones": ["Recalcular ruta"] if agotado else []}
    propuestas = [] if puntos else propuestas_misma_calle(carpeta_catalogos, direccion, comuna)
    acciones_propuestas = [p["frase"] for p in propuestas]
    return {"bloqueo": BLOQUEO_UBICACION, "decision_operacional": True, "propuestas": propuestas, "candidatos": [
                {"numero": 1, "destino_id": str(getattr(p, "destino_id", "") or ""), "latitud": float(p.latitud),
                 "longitud": float(p.longitud), "enlace": enlace_google_maps(p.latitud, p.longitud)} for p in puntos],
            "enlace_busqueda": busqueda, "recalcular_disponible": bool(puntos),
            "explicacion": (f"Atlas no tiene un punto confiable para {direccion} ({comuna}). Búscalo en Google Maps, "
                            "verifica que sea el lugar de entrega y pega aquí el enlace o la coordenada."
                            if not puntos else
                            f"El catálogo ya ubica {direccion} ({comuna}); recalcula la ruta o, si el punto es "
                            "incorrecto, pega el enlace de Google Maps del punto correcto.")
            + ("" if not propuestas else
               " En la misma calle el catálogo tiene confirmado " + " y ".join(
                   f"{p['direccion']}" for p in propuestas)
               + f" (número distinto del confirmado). Compáralo con el original y, si corresponde, úsalo."),
            "acciones": acciones_propuestas + (["Recalcular ruta"] if puntos else [])
            + ["pega el enlace de Google Maps o la coordenada del punto verificado",
               "o corrige la dirección: «la dirección es CALLE 123, COMUNA»"]}


def _numero_y_comuna(direccion: str, comuna: str) -> tuple[str, str] | None:
    from atlas_core.direccion_equivalente import comuna_oficial
    numeros = re.findall(r"\b\d{2,6}\b", str(direccion or ""))
    oficial = comuna_oficial(comuna)
    return (numeros[-1], oficial) if numeros and oficial else None


def _planta_en_destino(carpeta_catalogos, fila: Mapping[str, object], direccion: str, comuna: str) -> str:
    """Nombre de la planta de origen de la guía si el destino confirmado es,
    muy probablemente, esa misma planta (mismo número de calle y misma
    comuna oficial que su dirección registrada; p. ej. «PANAMERICANA NORTE
    18500» y «AV. PDTE. EDUARDO FREI MONTALVA 18500», COLINA). Es una
    señal para la persona, nunca una corrección."""
    import json
    planta_id = str(fila.get("planta_origen_id") or "").strip()
    destino = _numero_y_comuna(direccion, comuna)
    if not planta_id or destino is None or carpeta_catalogos is None:
        return ""
    try:
        plantas = json.loads((Path(carpeta_catalogos) / "plantas.json").read_text(encoding="utf-8-sig")).get("plantas", [])
    except (OSError, ValueError, AttributeError):
        return ""
    planta = next((p for p in plantas if isinstance(p, Mapping) and str(p.get("planta_id")) == planta_id), None)
    if planta is None or _numero_y_comuna(str(planta.get("direccion") or ""), str(planta.get("comuna") or "")) != destino:
        return ""
    return str(planta.get("nombre") or planta_id)


# ------------------------------------- propuesta: misma calle, otro número

_VIAS = frozenset({"AVENIDA", "CALLE", "PASAJE", "CAMINO"})


def _via_y_numero(texto: str, comuna: str) -> tuple[str, str] | None:
    """(nombre de la vía comparable, número) de una dirección, o None."""
    from atlas_core.catalogo_destinos import forma_comparable_direccion
    from atlas_core.identidad_destino import _calle_de_registro
    tokens = forma_comparable_direccion(_calle_de_registro(texto, comuna)).split()
    numeros = [i for i, t in enumerate(tokens) if t.isdigit()]
    if not numeros:
        return None
    i = numeros[-1]
    via = [t for t in tokens[:i] if t not in _VIAS]
    return (" ".join(via), tokens[i]) if via else None


def propuestas_misma_calle(carpeta_catalogos, direccion: str, comuna: str, *, limite: int = 3) -> list[dict]:
    """Destinos CONFIRMADOS y ubicados del catálogo en la MISMA vía y la misma
    comuna oficial que un destino confirmado sin punto, con otro número.
    Caso 464653: la persona confirmó «PDETE RIESCO 2903», la guía imprime
    «PDTE. RIESCO 6903» y el catálogo ubica «PDTE. RIESCO 5903»: Atlas lo
    PROPONE (nunca lo aplica) con su número a la vista. Un punto por número."""
    from atlas_core.catalogo_destinos import CatalogoDestinos
    from atlas_core.direccion_equivalente import comuna_oficial
    from atlas_core.identidad_destino import _comuna_de_destino
    oficial = comuna_oficial(comuna)
    propia = _via_y_numero(direccion, oficial)
    ruta = Path(carpeta_catalogos) / "destinos_maestros.json" if carpeta_catalogos else None
    if not oficial or propia is None or ruta is None or not ruta.is_file():
        return []
    try:
        destinos = CatalogoDestinos(ruta).listar()
    except (OSError, ValueError):
        return []
    por_numero: dict[str, dict] = {}
    for d in destinos:
        if getattr(d, "estado_vigencia", "ACTIVO") != "ACTIVO" or getattr(d, "estado_calidad", "") != "CONFIRMADO":
            continue
        try:
            lat, lon = float(d.latitud), float(d.longitud)
        except (TypeError, ValueError):
            continue
        if not en_chile(lat, lon) or _comuna_de_destino(d) != oficial:
            continue
        # Sólo puntos que la base territorial confirma DENTRO de la comuna
        # (caso CATEDRAL 759: registrado en Cauquenes, punto cerca de Parral).
        if territorio(Path(carpeta_catalogos).parent, oficial, lat, lon) != TERRITORIO_DENTRO:
            continue
        otra = _via_y_numero(d.direccion, oficial)
        if otra is None or otra[0] != propia[0] or otra[1] == propia[1] or otra[1] in por_numero:
            continue
        legible = re.split(r",", str(d.direccion))[0].strip()
        por_numero[otra[1]] = {"direccion": legible, "comuna": oficial, "numero": otra[1], "latitud": lat,
                               "longitud": lon, "destino_id": d.destino_id, "enlace": enlace_google_maps(lat, lon),
                               "frase": f"la dirección es {legible}, {oficial}"}
    if not por_numero or len(por_numero) > limite:
        return []  # demasiados números en la misma vía: no es una propuesta, es una calle
    return sorted(por_numero.values(), key=lambda p: abs(int(p["numero"]) - int(propia[1])))
