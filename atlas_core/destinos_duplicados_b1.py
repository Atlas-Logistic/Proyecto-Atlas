"""Resolución de destinos duplicados mediante B1 (P0 11/12/2026).

Casos reales (docs/RECUPERACION_AGRUPADA_RUTAS_20261211.md):

* SANTA ISABEL 585, LAMPA: dos registros CONFIRMADOS de la misma dirección a
  535 m. Ninguna ruta nueva puede elegir uno; B1 resolvía «SANTA ISABEL 585»
  como ambiguo y el registro corto era inalcanzable.
* GALVARINO 8501, QUILICURA: un registro pendiente (punto a ~3 km, en
  GALVARINO 441) y uno confirmado por Javier; tres guías con 13,18 km hacia el
  punto equivocado.
* PDTE. RIESCO 5903, LAS CONDES: dos registros confirmados del MISMO punto.

Aquí B1 sólo agrupa, presenta y propone; toda escritura es una acción oficial
de :mod:`atlas_core.acciones_operacionales`, ejecutada como UN lote atómico
(:func:`atlas_core.edicion_ficha_b1.confirmar_lote`):

1. ``DESTINO_CONSOLIDAR_DUPLICADO`` por cada otro registro de la misma
   dirección: queda INACTIVO, con su ID, fuente, coordenada e historial. Con
   puntos a más de 150 m se exige la ubicación elegida por la persona
   (``ubicacion_elegida``); otra calle, número o comuna nunca se fusiona.
2. ``DESTINO_CONFIRMAR_COORDENADA`` del registro conservado sólo si la
   ubicación elegida es la de un registro que no era el confirmado.
3. ``OBRA_VINCULAR_DESTINO`` para la obra cuya única relación confirmada
   apuntaba a un registro retirado.
4. ``DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL`` (``recalcular_ruta``) para cada
   guía cuya ruta se puede atribuir con certeza a un punto retirado: destino
   confirmado por una persona con su punto guardado, decisión que cita un
   registro retirado, o ruta confirmada aún pendiente. La decisión anterior
   queda en el historial.

Lo que no se puede atribuir no se toca: una ruta calculada sólo desde el
documento no guarda su punto de llegada, así que se conserva y se informa
(agrupada por kilómetros). Las rutas pendientes sin destino humano las
recupera el reintento automático del PULL (el catálogo cambió). Nunca se
agrupan destinos por parecido de nombre: sólo la misma calle y numeración.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from types import SimpleNamespace

from atlas_core.catalogo_destinos import DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M

# Consultas reales al proveedor de rutas por minuto durante una confirmación
# (su límite por minuto). P-028 (17/12/2026): ya NO limita cuántas guías
# admite una decisión -- SANTA ISABEL 585, ubicación 2, mueve 97 rutas --: la
# persona ve el impacto completo y confirma una sola vez; el lote atómico se
# aplica entero (o nada) y las consultas se espacian en tramos de este tamaño.
MAXIMO_RECALCULOS = 60
TIPO_PENDIENTE = "DESTINO_DUPLICADO"
ACCION_PENDIENTE = "FICHA_EDITAR"  # el lote atómico de B1 confirma con «sí»

_N = r"(?:N(?:UMERO|RO|O)?\.?\s*)?(?P<n>\d{1,2})"
_DIR = r"(?:(?:EL|LA)\s+)?(?:DESTINO\s+|DIRECCION\s+)?(?P<dir>.+?)"
_CONSULTA = re.compile(
    r"^(?:(?:MUESTRA(?:ME)?|MOSTRAR|VER|REVISA(?:R)?|CONSULTA(?:R)?|LISTA(?:R)?|DAME|CUALES\s+SON|HAY)\s+)?"
    r"(?:LOS\s+|LAS\s+)?(?:DESTINOS?\s+DUPLICADOS?|DUPLICADOS?(?:\s+DE\s+DESTINOS?)?|"
    r"UBICACIONES(?:\s+CONTRADICTORIAS)?(?:\s+REGISTRADAS)?)"
    r"(?:\s+(?:DE|DEL|PARA|EN)\s+" + _DIR + r")?$")
_ELECCION = [
    re.compile(r"^(?:LA\s+)?UBICACION(?:\s+(?:CORRECTA|REAL|VALIDA|BUENA))?\s+(?:DE|DEL|PARA)\s+" + _DIR
               + r"\s+ES\s+(?:LA\s+)?(?:UBICACION\s+)?" + _N + r"$"),
    re.compile(r"^(?:PARA|EN)\s+" + _DIR + r"\s*,?\s+(?:USA|USAR|ELIJO|ELIGE|DEJA|DEJAR|CONSERVA|CONSERVAR|QUEDA)"
               r"\s+(?:CON\s+)?(?:LA\s+)?UBICACION\s+" + _N + r"$"),
    re.compile(r"^(?:FUSIONA|FUSIONAR|UNIFICA|UNIFICAR|CONSOLIDA|CONSOLIDAR|RESUELVE|RESOLVER)\s+"
               r"(?:LOS\s+)?(?:(?:REGISTROS\s+)?DUPLICADOS\s+(?:DE|DEL)\s+|DESTINOS\s+)?" + _DIR
               + r"\s+(?:EN|CON|A)\s+(?:LA\s+)?UBICACION\s+" + _N + r"$"),
    re.compile(r"^" + _DIR + r"\s+(?:ESTA|QUEDA)\s+EN\s+LA\s+UBICACION\s+" + _N + r"$"),
]


def _limpio(texto: str) -> tuple[str, str]:
    from atlas_core.b1_operador import _limpio as limpio
    return limpio(texto)


def interpretar_consulta(texto: str) -> str | None:
    """Mención de la dirección («» = todos los duplicados), o None."""
    original, plano = _limpio(texto)
    m = _CONSULTA.match(plano)
    if m is None:
        return None
    return original[m.start("dir"):m.end("dir")].strip(" ,:") if m.group("dir") else ""


def interpretar_eleccion(texto: str) -> tuple[str, int] | None:
    original, plano = _limpio(texto)
    for patron in _ELECCION:
        m = patron.match(plano)
        if m:
            return original[m.start("dir"):m.end("dir")].strip(" ,:"), int(m.group("n"))
    return None


def es_frase_destinos_duplicados(texto: str) -> bool:
    return interpretar_consulta(texto) is not None or interpretar_eleccion(texto) is not None


# ------------------------------------------------------------ análisis

@dataclass
class Ubicacion:
    numero: int
    registros: list
    latitud: float | None = None
    longitud: float | None = None

    @property
    def con_punto(self) -> bool:
        return self.latitud is not None


@dataclass
class GuiaAfectada:
    fila: dict
    archivo: str
    guia: str
    estado: str           # CALCULADA / PENDIENTE
    km: str
    punto: tuple[float, float] | None
    humana: bool          # destino confirmado por persona vigente
    citada: bool          # una decisión o convergencia cita un registro del grupo
    ubicacion: int | None = None   # ubicación a <=150 m de su punto
    distancia_m: float | None = None
    ids_citados: frozenset = frozenset()  # registros del grupo que cita
    planta: str = ""      # planta de origen de su ruta
    huella: str = ""      # guía con punto guardado cuya ruta tiene los mismos km desde la misma planta


@dataclass
class Analisis:
    direccion: str        # calle y número legibles
    comuna: str
    registros: list
    ubicaciones: list[Ubicacion]
    sin_punto: list       # registros sin coordenada
    distintos: list       # misma calle y número, otra comuna (otro destino)
    guias: list[GuiaAfectada] = field(default_factory=list)
    otra_comuna: list[str] = field(default_factory=list)
    evidencia_ine: dict = field(default_factory=dict)


def _distancia(a, b) -> float:
    from atlas_core.catalogo_destinos import _distancia_metros
    return _distancia_metros(a, b)


def _punto(destino) -> tuple[float, float] | None:
    try:
        return float(destino.latitud), float(destino.longitud)
    except (TypeError, ValueError):
        return None


def _clave_mencion(mencion: str) -> tuple[tuple[str, ...], str]:
    """(calle y numeración normalizadas, comuna oficial nombrada o '')."""
    from atlas_core.catalogo_destinos import _RUIDO_TERRITORIAL_FINAL, forma_comparable_direccion
    from atlas_core.direccion_equivalente import comuna_oficial
    partes = [p.strip() for p in str(mencion or "").split(",")]
    comuna = next((comuna_oficial(p) for p in partes[1:] if comuna_oficial(p)), "")
    tokens = forma_comparable_direccion(partes[0]).split()
    while len(tokens) > 1:
        cola = next((largo for largo in (3, 2, 1) if len(tokens) > largo
                     and any(t.isdigit() for t in tokens[:-largo])
                     and comuna_oficial(" ".join(tokens[-largo:]))), 0)
        if cola:
            comuna = comuna or comuna_oficial(" ".join(tokens[-cola:]))
            tokens = tokens[:-cola]
        elif tokens[-1] in _RUIDO_TERRITORIAL_FINAL and any(t.isdigit() for t in tokens[:-1]):
            tokens = tokens[:-1]
        else:
            break
    return tuple(tokens), comuna


def _clave_registro(destino) -> tuple[str, ...]:
    from atlas_core.catalogo_destinos import _clave_fisica_destino
    return _clave_fisica_destino(destino)[0]


def _orden_registro(destino) -> tuple:
    return (destino.estado_calidad != "CONFIRMADO", str(destino.fecha_creacion or ""), destino.destino_id)


def _ubicaciones(registros: list) -> tuple[list[Ubicacion], list]:
    ubicaciones: list[Ubicacion] = []
    sin_punto = []
    for destino in sorted(registros, key=_orden_registro):
        punto = _punto(destino)
        if punto is None:
            sin_punto.append(destino)
            continue
        for ubicacion in ubicaciones:
            if _distancia(punto, (ubicacion.latitud, ubicacion.longitud)) <= DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M:
                ubicacion.registros.append(destino)
                break
        else:
            ubicaciones.append(Ubicacion(len(ubicaciones) + 1, [destino], punto[0], punto[1]))
    return ubicaciones, sin_punto


def _comuna_de_texto(texto: str) -> str:
    """Comuna nombrada sin ambigüedad DESPUÉS de la calle y el número."""
    from atlas_core.direccion_equivalente import _comunas_efectivas, _descomponer, comunas_en_sufijo
    partes = _descomponer(str(texto or ""))
    if partes is None:
        return ""
    sufijo = [t for t in partes[2] if t not in {"CHILE", "RM", "REGION", "METROPOLITANA"}]
    for inicio in range(len(sufijo)):
        comunas = comunas_en_sufijo(sufijo[inicio:])
        if comunas is not None:
            efectivas = _comunas_efectivas(comunas)
            return next(iter(efectivas)) if len(efectivas) == 1 else ""
    return ""


def _guias(ctx, analisis: Analisis, ids: set[str]) -> None:
    from atlas_core.acciones_operacionales import _leer_json
    from atlas_core.destino_operacional import destino_vigente, proyectar_destino, ubicacion_confirmada
    from atlas_core.direccion_equivalente import calle_numero_normalizado, comuna_oficial
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    citados: dict[str, set[str]] = {}
    for entrada in ledger.get("aplicaciones") or []:
        if isinstance(entrada, dict) and str(entrada.get("destino_id") or "") in ids:
            documento = entrada.get("documento") or {}
            llave = str(documento.get("archivo") or "") or f"#{documento.get('numero_guia')}"
            citados.setdefault(llave, set()).add(str(entrada["destino_id"]))
    clave = calle_numero_normalizado(analisis.direccion)
    for fila in ctx.filas():
        archivo = str(fila.get("archivo") or "").strip()
        guia = str(fila.get("numero_guia") or "").strip()
        proyectada = proyectar_destino(fila, ledger)
        texto = str(proyectada.get("direccion_entrega") or "").strip()
        crudo = str(fila.get("despachar_a_crudo") or "").strip()
        try:
            convergencia = json.loads(fila.get("metricas_procesamiento_json") or "{}").get(
                "convergencia_destino_confirmado") or {}
        except (ValueError, AttributeError):
            convergencia = {}
        ids_citados = set(citados.get(archivo, set())) | set(citados.get(f"#{guia}", set()))
        if isinstance(convergencia, dict) and str(convergencia.get("destino_id") or "") in ids:
            ids_citados.add(str(convergencia["destino_id"]))
        citada = bool(ids_citados)
        coincide = clave is not None and clave in {calle_numero_normalizado(t) for t in (texto, crudo) if t}
        if not (coincide or citada):
            continue
        vigente = destino_vigente(fila, ledger)
        comuna = (comuna_oficial(str(proyectada.get("localidad_entrega") or ""))
                  or comuna_oficial(str((vigente or {}).get("comuna") or ""))
                  or _comuna_de_texto(texto) or _comuna_de_texto(crudo))
        if comuna and comuna != analisis.comuna and not citada:
            analisis.otra_comuna.append(guia)
            continue
        if not comuna and not citada:
            continue  # sin comuna conocida: no se atribuye a este destino
        punto = None
        if vigente:
            ubicada = ubicacion_confirmada(fila, vigente)
            if ubicada is not None:
                punto = (float(ubicada["latitud_entrega"]), float(ubicada["longitud_entrega"]))
        calculada = (str(proyectada.get("estado_ruta") or "") == "RUTA_CALCULADA"
                     and bool(str(proyectada.get("distancia_km") or "").strip()))
        afectada = GuiaAfectada(fila=fila, archivo=archivo, guia=guia,
                                estado="CALCULADA" if calculada else "PENDIENTE",
                                km=str(proyectada.get("distancia_km") or "") if calculada else "",
                                punto=punto if calculada or punto else None, humana=vigente is not None,
                                citada=citada, ids_citados=frozenset(ids_citados),
                                planta=str(proyectada.get("planta_origen_id") or fila.get("planta_origen_id") or ""))
        if punto is not None:
            for ubicacion in analisis.ubicaciones:
                distancia = _distancia(punto, (ubicacion.latitud, ubicacion.longitud))
                if afectada.distancia_m is None or distancia < afectada.distancia_m:
                    afectada.distancia_m = distancia
                    if distancia <= DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M:
                        afectada.ubicacion = ubicacion.numero
        analisis.guias.append(afectada)
    analisis.guias.sort(key=lambda g: g.guia)
    _atribuir_por_huella(analisis)


def _km_huella(km: str) -> str:
    try:
        return f"{float(km):.4f}"
    except (TypeError, ValueError):
        return ""


def _atribuir_por_huella(analisis: Analisis) -> None:
    """Las rutas calculadas desde el documento no guardan su punto de
    llegada. Pero el proveedor de rutas es determinista: si desde la MISMA
    planta tienen exactamente los MISMOS km que la ruta de una guía cuyo punto
    sí está guardado en una ubicación del grupo, llegan a esa ubicación
    (GALVARINO 8501: 53 guías con 13,1788 km = ruta hacia el punto
    equivocado, igual que 483576). Si esos km corresponden a más de una
    ubicación, no se atribuye nada. Nunca se compara por nombres."""
    referencias: dict[tuple[str, str], dict[int, str]] = {}
    for g in analisis.guias:
        if g.estado == "CALCULADA" and g.punto is not None and g.ubicacion is not None and g.planta:
            clave = (g.planta, _km_huella(g.km))
            if clave[1]:
                referencias.setdefault(clave, {}).setdefault(g.ubicacion, g.guia)
    for g in analisis.guias:
        if g.estado != "CALCULADA" or g.punto is not None or not g.planta:
            continue
        candidatas = referencias.get((g.planta, _km_huella(g.km))) or {}
        if len(candidatas) == 1:
            (g.ubicacion, g.huella), = candidatas.items()


def _evidencia_ine(ctx, analisis: Analisis) -> None:
    from atlas_core.direccion_equivalente import _descomponer
    from atlas_core.geografia.base_local import cargar_base_geografica_local_ine
    partes = _descomponer(analisis.direccion)
    try:
        base = cargar_base_geografica_local_ine(raiz=ctx.raiz)
    except Exception:  # noqa: BLE001 -- evidencia opcional
        base = None
    if base is None or partes is None:
        analisis.evidencia_ine = {"resultado": "SIN_DATO"}
        return
    calle, numero, _ = partes
    try:
        evidencia = base.consultar(comuna=analisis.comuna, calle=calle, numero=numero)
    except Exception:  # noqa: BLE001
        analisis.evidencia_ine = {"resultado": "SIN_DATO"}
        return
    datos = {"resultado": evidencia.resultado}
    if evidencia.numero_confirmado and evidencia.candidatos[0].coordenadas:
        lon, lat = evidencia.candidatos[0].coordenadas
        datos.update(latitud=lat, longitud=lon,
                     direccion=f"{evidencia.candidatos[0].calle_canonica} {evidencia.candidatos[0].numero}")
    analisis.evidencia_ine = datos


def analizar(ctx, mencion: str) -> tuple[Analisis | None, str]:
    """(análisis, mensaje de rechazo). Agrupa SÓLO registros ACTIVOS con la
    misma calle y numeración que la mención; nunca por parecido de nombre."""
    from atlas_core.direccion_equivalente import comuna_oficial
    clave, comuna_mencion = _clave_mencion(mencion)
    if not clave or not any(any(c.isdigit() for c in t) for t in clave):
        return None, (f"Indica la dirección con su número, por ejemplo «destinos duplicados de SANTA ISABEL 585». "
                      f"«{mencion}» no trae numeración.")
    activos = [d for d in ctx.catalogo_destinos().listar() if d.estado_vigencia == "ACTIVO"]
    mismos = [d for d in activos if _clave_registro(d) == clave]
    if not mismos:
        return None, f"No hay destinos activos registrados como «{mencion}». No se cambió nada."
    por_comuna: dict[str, int] = {}
    for d in mismos:
        c = comuna_oficial(d.comuna) or str(d.comuna or "").upper()
        por_comuna[c] = por_comuna.get(c, 0) + 1
    comunas = sorted(por_comuna)
    repetidas = [c for c in comunas if por_comuna[c] > 1]
    if comuna_mencion:
        comuna = comuna_mencion
    elif len(comunas) == 1:
        comuna = comunas[0]
    elif len(repetidas) == 1:
        # Sólo una comuna tiene más de un registro: es el único duplicado
        # posible; los de otras comunas se informan como destinos distintos.
        comuna = repetidas[0]
    elif not repetidas:
        return None, (f"«{mencion}» tiene un solo registro activo en cada comuna ({', '.join(comunas)}); son "
                      "destinos distintos y no hay duplicados que resolver. No se cambió nada.")
    else:
        return None, (f"«{mencion}» está registrada en {len(comunas)} comunas distintas ({', '.join(comunas)}); "
                      "son destinos distintos. Indica la comuna, por ejemplo "
                      f"«destinos duplicados de {mencion}, {comunas[0]}». No se cambió nada.")
    registros = [d for d in mismos if (comuna_oficial(d.comuna) or str(d.comuna or "").upper()) == comuna]
    distintos = [d for d in mismos if d not in registros]
    if not registros:
        return None, f"No hay destinos activos «{mencion}» en {comuna}. No se cambió nada."
    ubicaciones, sin_punto = _ubicaciones(registros)
    principal = sorted(registros, key=_orden_registro)[0]
    direccion = str(principal.direccion or principal.nombre_destino or "").split(",")[0].strip()
    analisis = Analisis(direccion=direccion, comuna=comuna, registros=registros, ubicaciones=ubicaciones,
                        sin_punto=sin_punto, distintos=distintos)
    _guias(ctx, analisis, {d.destino_id for d in registros})
    _evidencia_ine(ctx, analisis)
    return analisis, ""


# ------------------------------------------------------------ presentación

_FUENTES = (
    ("DECISION_HUMANA_R6", "decisión humana en Revisión"),
    ("CONFIRMACION_HUMANA", "confirmación de Javier"),
    ("CONFIRMACION_DESTINOS_D3", "confirmación de destinos con evidencia documental"),
    ("COORDENADA_CANONICA_CONFIRMADA", "coordenada confirmada por persona"),
    ("REVERSION_DESTINOS", "revertido a pendiente: sin evidencia de entrega"),
    ("MIGRACION_EXCEL", "migración de planilla"),
)


def _fuente_legible(destino) -> str:
    fuente = str(destino.fuente or "")
    texto = next((t for clave, t in _FUENTES if clave in fuente), "origen no documentado")
    fecha = str(destino.fecha_creacion or "")[:10]
    if len(fecha) == 10:
        texto += f", {fecha[8:10]}/{fecha[5:7]}/{fecha[:4]}"
    return texto


def _calidad(destino) -> str:
    return {"CONFIRMADO": "confirmado", "PENDIENTE": "pendiente"}.get(destino.estado_calidad,
                                                                    str(destino.estado_calidad).lower())


def _obras_de(ctx, destino_id: str) -> list[str]:
    try:
        obras = {o.obra_id: o for o in ctx.catalogo_obras().listar_obras()}
        return sorted({obras[r.obra_id].nombre_canonico for r in ctx.catalogo_obras().listar_relaciones()
                       if r.destino_id == destino_id and r.estado == "CONFIRMADA" and r.obra_id in obras})
    except Exception:  # noqa: BLE001 -- dato informativo
        return []


def _metros(valor: float | None) -> str:
    if valor is None:
        return ""
    return f"{valor / 1000:.1f} km".replace(".", ",") if valor >= 1000 else f"{valor:.0f} m"


def _km(valor: str) -> str:
    try:
        return f"{float(valor):.2f} km".replace(".", ",")
    except (TypeError, ValueError):
        return "sin km"


def _coordenada(lat, lon) -> str:
    return f"{lat:.6f}, {lon:.6f}" if lat is not None else "sin coordenada"


def _evidencia_ubicacion(analisis: Analisis, ubicacion: Ubicacion) -> str:
    ine = analisis.evidencia_ine
    if ine.get("latitud") is not None:
        distancia = _distancia((ubicacion.latitud, ubicacion.longitud), (ine["latitud"], ine["longitud"]))
        return f"a {_metros(distancia)} de {ine['direccion']} según la base territorial INE"
    if ine.get("resultado") == "CALLE_CONOCIDA_NUMERO_NO_EN_BASE":
        return f"la base INE conoce la calle en {analisis.comuna.title()}, pero no el número"
    return "sin evidencia territorial INE"


def _registro_legible(ctx, destino) -> str:
    obras = _obras_de(ctx, destino.destino_id)
    return (f"«{destino.direccion or destino.nombre_destino}» · {_calidad(destino)} · {_fuente_legible(destino)}"
            + (f" · obra {', '.join(obras)}" if obras else ""))


def _guias_por_ubicacion(analisis: Analisis, numero: int) -> list[GuiaAfectada]:
    return [g for g in analisis.guias if g.ubicacion == numero]


def _lista(guias: list[str], maximo: int = 12) -> str:
    return ", ".join(guias[:maximo]) + (f" y {len(guias) - maximo} más" if len(guias) > maximo else "")


def _tabla(tipo: str, columnas: list[str], filas: list[list[str]], resumen: str = "") -> dict:
    return {"tipo": tipo, "resumen": resumen, "columnas": columnas, "filas": filas}


def _tablas_consulta(ctx, analisis: Analisis) -> list[dict]:
    ubicaciones = [[f"Ubicación {u.numero}", _coordenada(u.latitud, u.longitud),
                    " / ".join(_registro_legible(ctx, d) for d in u.registros),
                    _evidencia_ubicacion(analisis, u),
                    str(len(_guias_por_ubicacion(analisis, u.numero)))] for u in analisis.ubicaciones]
    ubicaciones += [["Sin coordenada", "sin coordenada", _registro_legible(ctx, d), "", "0"]
                    for d in analisis.sin_punto]
    tablas = [_tabla("destino_duplicado_ubicaciones",
                     ["Ubicación", "Coordenada", "Registros", "Evidencia", "Guías con ruta a este punto"],
                     ubicaciones)]
    filas = []
    for g in analisis.guias:
        if g.estado == "PENDIENTE":
            situacion = "ruta pendiente"
        elif g.huella and not g.citada:
            continue  # se resume aparte, agrupada por km
        elif g.huella:
            situacion = f"ubicación {g.ubicacion} (mismos km desde la misma planta que la guía {g.huella})"
        elif g.ubicacion is not None:
            situacion = f"ubicación {g.ubicacion}"
        elif g.punto is not None:
            situacion = f"otro punto, a {_metros(g.distancia_m)} de la ubicación más cercana"
        elif g.citada:
            situacion = "punto no registrado; su decisión cita uno de estos registros"
        else:
            continue  # calculada sin punto registrado: se resume aparte
        filas.append([g.guia, _km(g.km) if g.km else "sin km", situacion,
                      "confirmado por persona" if g.humana else
                      "decisión que cita el registro" if g.citada else "desde el documento"])
    if filas:
        tablas.append(_tabla("destino_duplicado_guias", ["Guía", "Ruta actual", "Llega a", "Destino"], filas))
    resumen = [[_km(km), str(len(gs)), f"ubicación {numero} (mismos km desde la misma planta que la guía {ref})",
                _lista(gs, 8)] for (km, numero, ref), gs in _por_huella(analisis)]
    resumen += [[_km(km), str(len(gs)), "no se puede saber: no se modifica", _lista(gs, 8)]
                for km, gs in _sin_ubicacion_registrada(analisis)]
    if resumen:
        tablas.append(_tabla(
            "destino_duplicado_sin_ubicacion", ["Km actuales", "Guías", "Llega a", "Ejemplos"], resumen,
            resumen="Rutas calculadas desde el documento (no guardan su punto de llegada). Se atribuyen a una "
                    "ubicación sólo si tienen exactamente los mismos km, desde la misma planta, que una ruta con "
                    "punto guardado."))
    return tablas


def _por_huella(analisis: Analisis) -> list[tuple[tuple[str, int, str], list[str]]]:
    grupos: dict[tuple[str, int, str], list[str]] = {}
    for g in analisis.guias:
        if g.huella and not g.citada:
            grupos.setdefault((g.km, g.ubicacion, g.huella), []).append(g.guia)
    return sorted(grupos.items(), key=lambda kv: (-len(kv[1]), kv[0][0]))


def _sin_ubicacion_registrada(analisis: Analisis) -> list[tuple[str, list[str]]]:
    grupos: dict[str, list[str]] = {}
    for g in analisis.guias:
        if g.estado == "CALCULADA" and g.punto is None and not g.citada and not g.huella:
            grupos.setdefault(g.km, []).append(g.guia)
    return sorted(grupos.items(), key=lambda kv: (-len(kv[1]), kv[0]))


def _titulo(analisis: Analisis) -> str:
    return f"{analisis.direccion} ({analisis.comuna.title()})"


def responder_consulta(ctx, mencion: str) -> dict:
    if not mencion:
        return listar_duplicados(ctx)
    analisis, rechazo = analizar(ctx, mencion)
    if analisis is None:
        return {"estado": "ACLARACION_REQUERIDA", "accion": "DESTINO_DUPLICADO_CONSULTAR", "candidatos": [],
                "mensaje": rechazo}
    n_reg = len(analisis.registros)
    if n_reg == 1:
        mensaje = (f"{_titulo(analisis)} tiene un solo registro activo; no hay duplicados que resolver.")
    elif len(analisis.ubicaciones) <= 1 and not analisis.sin_punto:
        mensaje = (f"{_titulo(analisis)} está registrada {n_reg} veces en el mismo punto: es un duplicado real. "
                   f"Para dejar un solo registro escribe «la ubicación correcta de {analisis.direccion} es la 1».")
    else:
        puntos = [u for u in analisis.ubicaciones]
        separacion = (f" a {_metros(_distancia((puntos[0].latitud, puntos[0].longitud), (puntos[1].latitud, puntos[1].longitud)))}"
                      if len(puntos) == 2 else "")
        mensaje = (f"{_titulo(analisis)} tiene {len(puntos)} ubicaciones registradas{separacion} para la misma "
                   f"calle, número y comuna. Atlas no elige: indica la correcta con «la ubicación correcta de "
                   f"{analisis.direccion} es la N». Antes de cambiar nada te mostraré la propuesta completa.")
    if analisis.distintos:
        mensaje += (" No se incluyen (misma calle y número en otra comuna, destino distinto): "
                    + "; ".join(f"{d.direccion} ({d.comuna})" for d in analisis.distintos) + ".")
    if analisis.otra_comuna:
        mensaje += f" Guías con la misma calle y número en otra comuna, no incluidas: {_lista(analisis.otra_comuna)}."
    return {"estado": "RESULTADO_LECTURA", "accion": "DESTINO_DUPLICADO_CONSULTAR",
            "tablas": _tablas_consulta(ctx, analisis), "mensaje": mensaje}


def listar_duplicados(ctx) -> dict:
    from atlas_core.direccion_equivalente import comuna_oficial
    grupos: dict[tuple, list] = {}
    for d in ctx.catalogo_destinos().listar():
        clave = _clave_registro(d)
        if d.estado_vigencia == "ACTIVO" and any(any(c.isdigit() for c in t) for t in clave):
            grupos.setdefault((clave, comuna_oficial(d.comuna) or str(d.comuna or "").upper()), []).append(d)
    filas = []
    for (clave, comuna), registros in sorted(grupos.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if len(registros) < 2:
            continue
        ubicaciones, sin_punto = _ubicaciones(registros)
        puntos = [(u.latitud, u.longitud) for u in ubicaciones]
        maxima = max((_distancia(a, b) for i, a in enumerate(puntos) for b in puntos[i + 1:]), default=0.0)
        direccion = str(sorted(registros, key=_orden_registro)[0].direccion or "").split(",")[0].strip()
        filas.append([direccion, comuna.title(), str(len(registros)),
                      "mismo punto" if len(ubicaciones) <= 1 and not sin_punto else
                      f"{len(ubicaciones)} ubicaciones" + (f" (hasta {_metros(maxima)})" if maxima else "")
                      + (" + sin coordenada" if sin_punto else "")])
    if not filas:
        return {"estado": "RESULTADO_LECTURA", "accion": "DESTINO_DUPLICADO_CONSULTAR", "tablas": [],
                "mensaje": "No hay direcciones registradas más de una vez en el catálogo de destinos."}
    return {"estado": "RESULTADO_LECTURA", "accion": "DESTINO_DUPLICADO_CONSULTAR",
            "tablas": [_tabla("destinos_duplicados", ["Dirección", "Comuna", "Registros", "Ubicaciones"], filas)],
            "mensaje": (f"{len(filas)} direcciones están registradas más de una vez (misma calle, número y comuna). "
                        "Para ver sus ubicaciones y guías escribe «destinos duplicados de <dirección>».")}


# ------------------------------------------------------------ propuesta

def _plan_guias(analisis: Analisis, elegida: Ubicacion) -> dict[str, list[GuiaAfectada]]:
    plan = {"recalcular": [], "ya_en_ubicacion": [], "reintento": [], "sin_ubicacion": []}
    for g in analisis.guias:
        if g.estado == "PENDIENTE":
            plan["recalcular" if g.humana or g.citada else "reintento"].append(g)
        elif g.punto is not None:
            cerca = _distancia(g.punto, (elegida.latitud, elegida.longitud)) <= DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M
            plan["ya_en_ubicacion" if cerca else "recalcular"].append(g)
        elif g.huella:
            plan["ya_en_ubicacion" if g.ubicacion == elegida.numero else "recalcular"].append(g)
        elif g.citada:
            # Sin punto guardado, la cita no prueba a qué punto se calculó la
            # ruta (GALVARINO: cita el registro correcto y tiene los km del
            # punto equivocado). Sólo si todo el grupo es un único punto que no
            # se mueve (PDTE. RIESCO) cualquier ruta del grupo ya llega ahí.
            un_punto = (len(analisis.ubicaciones) == 1 and not analisis.sin_punto
                        and any(d.estado_calidad == "CONFIRMADO" for d in elegida.registros))
            plan["ya_en_ubicacion" if un_punto else "recalcular"].append(g)
        else:
            plan["sin_ubicacion"].append(g)
    return plan


def _items(operador, analisis: Analisis, elegida: Ubicacion, canonico, plan: dict, referencia: str,
           *, actor: str, origen: str) -> tuple[list[dict], list[str], list[str]]:
    """(items con su token de vista previa, errores, registros excluidos por
    ser destinos distintos). Con cualquier error no queda ningún token."""
    from atlas_core.catalogo_destinos import (
        MOTIVOS_RESOLUBLES_POR_ELECCION, destino_consolidado_en, motivo_destinos_no_consolidables,
    )
    from atlas_core.edicion_ficha_b1 import _valor_visible
    pedidos: list[dict] = []
    excluidos: list[str] = []
    retirados = []
    for destino in sorted(analisis.registros, key=_orden_registro):
        if destino.destino_id == canonico.destino_id or destino_consolidado_en(destino) == canonico.destino_id:
            continue
        motivo = motivo_destinos_no_consolidables(canonico, destino)
        if motivo and motivo not in MOTIVOS_RESOLUBLES_POR_ELECCION:
            excluidos.append(f"«{destino.direccion}» ({destino.comuna}): destino distinto ({motivo})")
            continue
        retirados.append(destino)
        pedidos.append({"accion": "DESTINO_CONSOLIDAR_DUPLICADO", "guia": "", "archivo": "",
                        "etiqueta": "Registro duplicado",
                        "detalle": f"Retirar «{destino.direccion}» ({_calidad(destino)}, {_fuente_legible(destino)})",
                        "visible_antes": f"activo en {_coordenada(*(_punto(destino) or (None, None)))}",
                        "visible_despues": "inactivo, conserva su historial",
                        "parametros": {"destino_canonico_id": canonico.destino_id, "destino_duplicado_id": destino.destino_id,
                                       **({"ubicacion_elegida": True} if motivo else {}), "referencia": referencia}})
    punto_canonico = _punto(canonico)
    if punto_canonico is None or _distancia(punto_canonico, (elegida.latitud, elegida.longitud)) > \
            DISTANCIA_MAXIMA_DESTINOS_EQUIVALENTES_M:
        pedidos.append({"accion": "DESTINO_CONFIRMAR_COORDENADA", "guia": "", "archivo": "",
                        "etiqueta": "Ubicación del destino",
                        "detalle": f"«{canonico.direccion}» queda en la ubicación {elegida.numero}",
                        "visible_antes": _coordenada(*(punto_canonico or (None, None))),
                        "visible_despues": _coordenada(elegida.latitud, elegida.longitud),
                        "parametros": {"destino_id": canonico.destino_id, "latitud": elegida.latitud,
                                       "longitud": elegida.longitud, "referencia": referencia}})
    ids_retirados = {d.destino_id for d in retirados}
    try:
        catalogo_obras = operador.capa._ctx.catalogo_obras()
        obras = {o.obra_id: o for o in catalogo_obras.listar_obras()}
        relaciones = catalogo_obras.listar_relaciones()
    except Exception:  # noqa: BLE001
        obras, relaciones = {}, []
    for obra_id in sorted({r.obra_id for r in relaciones if r.destino_id in ids_retirados and r.estado == "CONFIRMADA"}):
        if any(r.obra_id == obra_id and r.destino_id == canonico.destino_id and r.estado == "CONFIRMADA"
               for r in relaciones) or obra_id not in obras:
            continue
        pedidos.append({"accion": "OBRA_VINCULAR_DESTINO", "guia": "", "archivo": "",
                        "etiqueta": "Obra", "detalle": f"Obra {obras[obra_id].nombre_canonico} → registro conservado",
                        "visible_antes": "vinculada al registro retirado", "visible_despues": "vinculada al registro conservado",
                        "parametros": {"obra_id": obra_id, "destino_id": canonico.destino_id, "referencia": referencia}})
    for g in plan["recalcular"]:
        pedidos.append({"accion": "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", "guia": g.guia, "archivo": g.archivo,
                        "etiqueta": "Ruta", "detalle": f"Guía {g.guia}: recalcular la ruta hacia la ubicación {elegida.numero}"
                        + (f" (sus km son los de la ruta hacia la ubicación {g.ubicacion}, como la guía {g.huella})"
                           if g.huella else ""),
                        "visible_antes": _km(g.km) if g.km else "pendiente", "visible_despues": "se recalcula al confirmar",
                        "km_antes": g.km,
                        "parametros": {"numero_guia": g.guia, "archivo": g.archivo, "direccion": analisis.direccion,
                                       "comuna": analisis.comuna, "recalcular_ruta": True, "referencia": referencia}})
    items: list[dict] = []
    errores: list[str] = []
    with operador.capa.previews_agrupados() as agrupados:
        for pedido in pedidos:
            preview = operador.capa.previsualizar(pedido["accion"], pedido["parametros"], actor=actor, origen=origen,
                                                  referencia=referencia)
            if preview.get("estado") == "SIN_CAMBIOS":
                continue
            if preview.get("estado") != "PREVIEW":
                errores.append(f"{pedido['detalle']}: {preview.get('mensaje') or preview.get('codigo') or 'no se puede preparar'}")
                continue
            items.append({**pedido, "token": preview["token"], "campos": [],
                          "antes": _valor_visible(preview.get("valor_actual")),
                          "despues": _valor_visible(preview.get("valor_propuesto")),
                          "consecuencias": list(preview.get("consecuencias") or [])})
        vigentes = set() if errores else {i["token"] for i in items}
        for token in [t for t in agrupados if t not in vigentes]:
            del agrupados[token]
    return ([] if errores else items), errores, excluidos


def proponer(operador, estado: dict, conversacion_id: str, mencion: str, numero: int, texto: str, *,
             actor: str, origen: str) -> dict:
    ctx = operador.capa._ctx
    analisis, rechazo = analizar(ctx, mencion)
    if analisis is None:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "ACLARACION_REQUERIDA", "accion": "DESTINO_DUPLICADO_RESOLVER", "candidatos": [],
                "mensaje": rechazo}
    if len(analisis.registros) < 2:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "SIN_CAMBIOS", "accion": "DESTINO_DUPLICADO_RESOLVER",
                "mensaje": f"{_titulo(analisis)} tiene un solo registro activo; no hay nada que fusionar."}
    elegida = next((u for u in analisis.ubicaciones if u.numero == numero), None)
    if elegida is None:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "ACLARACION_REQUERIDA", "accion": "DESTINO_DUPLICADO_RESOLVER", "candidatos": [],
                "tablas": _tablas_consulta(ctx, analisis),
                "mensaje": (f"{_titulo(analisis)} tiene {len(analisis.ubicaciones)} "
                            f"{'ubicación' if len(analisis.ubicaciones) == 1 else 'ubicaciones'} con coordenada; "
                            f"no existe la ubicación {numero}. No se cambió nada.")}
    confirmados = [d for d in sorted(analisis.registros, key=_orden_registro) if d.estado_calidad == "CONFIRMADO"]
    if not confirmados:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "ACLARACION_REQUERIDA", "accion": "DESTINO_DUPLICADO_RESOLVER", "candidatos": [],
                "mensaje": (f"Ningún registro de {_titulo(analisis)} está confirmado; B1 no fusiona registros sin "
                            "confirmar. Confirma primero la coordenada del destino. No se cambió nada.")}
    # Se conserva el registro confirmado de la ubicación elegida; si ella no
    # tiene ninguno, el confirmado más antiguo, movido a la ubicación elegida.
    canonico = next((d for d in elegida.registros if d.estado_calidad == "CONFIRMADO"), confirmados[0])
    plan = _plan_guias(analisis, elegida)
    referencia = " ".join(str(texto).split())[:500]
    items, errores, excluidos = _items(operador, analisis, elegida, canonico, plan, referencia,
                                       actor=actor, origen=origen)
    if errores:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "RECHAZADA", "accion": "DESTINO_DUPLICADO_RESOLVER", "codigo": "LOTE_CON_ERRORES",
                "tablas": [_tabla("destino_duplicado_errores", ["Paso", "Motivo"],
                                  [e.split(": ", 1) if ": " in e else [e, ""] for e in errores])],
                "mensaje": (f"No preparé ningún cambio: {len(errores)} "
                            f"{'paso no es válido' if len(errores) == 1 else 'pasos no son válidos'} (ver tabla). "
                            "No se cambió nada.")}
    if not items:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "SIN_CAMBIOS", "accion": "DESTINO_DUPLICADO_RESOLVER",
                "mensaje": f"{_titulo(analisis)} ya está en la ubicación {numero}; no hay nada que confirmar."}
    operador._fijar_pendiente(estado, conversacion_id, {
        "accion": ACCION_PENDIENTE, "tipo": TIPO_PENDIENTE, "items": items, "referencia": referencia,
        "destino": {"direccion": analisis.direccion, "comuna": analisis.comuna, "ubicacion": numero,
                    "latitud": elegida.latitud, "longitud": elegida.longitud},
        "creado_en": operador.reloj().isoformat()})
    retirar = [i for i in items if i["accion"] == "DESTINO_CONSOLIDAR_DUPLICADO"]
    recalcular = [i["guia"] for i in items if i["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"]
    partes = [f"Propuesta para {_titulo(analisis)}: ubicación {numero} ({_coordenada(elegida.latitud, elegida.longitud)}).",
              f"Se conserva «{canonico.direccion}» y se retiran {len(retirar)} "
              f"{'registro duplicado' if len(retirar) == 1 else 'registros duplicados'}; quedan inactivos con su "
              "historial, y las confirmaciones y decisiones anteriores no se borran."]
    if recalcular:
        partes.append(f"Se recalcula la ruta de {len(recalcular)} "
                      f"{'guía' if len(recalcular) == 1 else 'guías'}: {_lista(recalcular, 20)}.")
        if len(recalcular) > MAXIMO_RECALCULOS:
            tramos = -(-len(recalcular) // MAXIMO_RECALCULOS)
            partes.append(f"Con una sola confirmación se aplica todo junto o nada: Atlas consulta el servicio de rutas "
                          f"en {tramos} tramos de hasta {MAXIMO_RECALCULOS} por minuto y publica el resultado sólo "
                          "si el lote completo queda validado.")
        por_huella = [g for g in plan["recalcular"] if g.huella]
        if por_huella:
            partes.append(f"De ellas, {len(por_huella)} no guardan su punto de llegada, pero su ruta tiene exactamente "
                          "los mismos km, desde la misma planta, que una ruta hacia otra ubicación del grupo.")
    if plan["ya_en_ubicacion"]:
        partes.append(f"Ya llegan a esta ubicación y no cambian: {_lista([g.guia for g in plan['ya_en_ubicacion']])}.")
    if plan["reintento"]:
        partes.append(f"Rutas pendientes sin destino confirmado ({_lista([g.guia for g in plan['reintento']])}): "
                      "las recalcula el reintento automático en el próximo ciclo.")
    sin_ubicacion = sum(len(g) for _, g in _sin_ubicacion_registrada(analisis))
    if sin_ubicacion:
        partes.append(f"{sin_ubicacion} guías con ruta calculada desde el documento no guardan su punto de llegada "
                      "ni coinciden con una ruta conocida: se conservan sin cambios.")
    if excluidos:
        partes.append("No se incluyen: " + "; ".join(excluidos) + ".")
    partes.append("Ningún otro destino ni kilómetro cambia. ¿Confirmas? (sí / no)")
    filas = [[i["etiqueta"], i["detalle"], i["visible_antes"], i["visible_despues"]] for i in items]
    return {"estado": "PREVIEW_PENDIENTE", "accion": "DESTINO_DUPLICADO_RESOLVER",
            "preview": {"tipo": TIPO_PENDIENTE, "destino": analisis.direccion, "comuna": analisis.comuna,
                        "ubicacion": numero, "pasos": len(items), "guias_recalcular": recalcular,
                        "guias_sin_cambio": [g.guia for g in plan["ya_en_ubicacion"]],
                        "guias_reintento": [g.guia for g in plan["reintento"]]},
            "tablas": [_tabla("destino_duplicado_propuesta", ["Paso", "Detalle", "Antes", "Después"], filas)],
            "mensaje": " ".join(partes)}


class _RutasDelLote:
    """Todas las guías del lote van de la misma planta al mismo punto: el
    recorrido se pide una vez al proveedor real y se reutiliza (sin esto, un
    lote de 60 guías haría 60 consultas y el límite por minuto del proveedor
    dejaría rutas pendientes). Sólo se reutilizan rutas calculadas; todo lo
    demás (geocodificación, nombre) se delega al proveedor real."""

    def __init__(self, proveedor, *, maximo_por_minuto: int = MAXIMO_RECALCULOS, reloj=None, dormir=None):
        import time
        self._proveedor = proveedor
        self._rutas: dict = {}
        self.consultas = 0
        # Tramos de consultas reales: nunca más de `maximo_por_minuto` en 60 s.
        self._maximo = max(1, int(maximo_por_minuto))
        self._reloj = reloj or time.monotonic
        self._dormir = dormir or time.sleep
        self._instantes: list[float] = []
        self.esperas = 0

    def _esperar_turno(self) -> None:
        ahora = self._reloj()
        self._instantes = [t for t in self._instantes if ahora - t < 60.0]
        if len(self._instantes) >= self._maximo:
            self.esperas += 1
            self._dormir(max(0.0, 60.0 - (ahora - self._instantes[0])) + 0.05)  # margen ante redondeos
            ahora = self._reloj()
            self._instantes = [t for t in self._instantes if ahora - t < 60.0]
        self._instantes.append(ahora)

    def calcular_ruta(self, origen, destino, perfil="driving-hgv", *args, **kwargs):
        from atlas_core.rutas.modelos import EstadoRuta
        clave = (repr(origen), repr(destino), perfil, repr(args), repr(sorted(kwargs.items())))
        if clave in self._rutas:
            return self._rutas[clave]
        self._esperar_turno()
        self.consultas += 1
        resultado = self._proveedor.calcular_ruta(origen, destino, perfil, *args, **kwargs)
        if getattr(resultado, "estado", None) == EstadoRuta.RUTA_CALCULADA:
            self._rutas[clave] = resultado
        return resultado

    def __getattr__(self, nombre):
        return getattr(self._proveedor, nombre)


def confirmar(operador, estado: dict, conversacion_id: str, pendiente: dict, *, actor: str, origen: str) -> dict:
    """Lote atómico oficial; agrega la ruta resultante de cada guía."""
    from atlas_core.acciones_operacionales import _leer_json
    from atlas_core.destino_operacional import TIPO
    from atlas_core.edicion_ficha_b1 import confirmar_lote
    ctx = operador.capa._ctx
    previo, previo_fallback = ctx.proveedor_rutas, ctx.proveedor_rutas_fallback
    if previo is None or previo_fallback is None:
        from atlas_core.revalidacion_documental import (
            _proveedor_rutas_fallback_predeterminado, _proveedor_rutas_ors_predeterminado)
    ctx.proveedor_rutas = _RutasDelLote(previo if previo is not None
                                        else _proveedor_rutas_ors_predeterminado(raiz_atlas=ctx.catalogos.parent))
    if previo_fallback is None:
        ctx.proveedor_rutas_fallback = _proveedor_rutas_fallback_predeterminado(raiz_atlas=ctx.catalogos.parent)
    try:
        respuesta = confirmar_lote(operador, estado, conversacion_id, pendiente, actor=actor, origen=origen)
    finally:
        ctx.proveedor_rutas, ctx.proveedor_rutas_fallback = previo, previo_fallback
    respuesta["accion"] = "DESTINO_DUPLICADO_RESOLVER"
    if respuesta.get("estado") != "EJECUTADA":
        return respuesta
    recalculos = [i for i in pendiente["items"] if i["accion"] == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"]
    ledger = _leer_json(operador.capa._ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    filas = []
    for item in recalculos:
        ruta = next((e.get("ruta_operacional") or {} for e in reversed(ledger.get("aplicaciones") or [])
                     if isinstance(e, dict) and e.get("tipo") == TIPO
                     and str((e.get("documento") or {}).get("archivo") or "") == item["archivo"]), {})
        nuevo = (_km(ruta.get("distancia_km")) if str(ruta.get("estado_ruta") or "") == "RUTA_CALCULADA"
                 else f"pendiente ({ruta.get('motivo') or 'sin ruta'})")
        filas.append([item["guia"], _km(item.get("km_antes")) if item.get("km_antes") else "pendiente", nuevo])
    destino = pendiente.get("destino") or {}
    respuesta["mensaje"] = (f"Listo: {destino.get('direccion')} ({str(destino.get('comuna') or '').title()}) quedó con "
                            f"un solo registro vigente en la ubicación {destino.get('ubicacion')}. "
                            + str(respuesta.get("mensaje") or ""))
    if filas:
        respuesta.setdefault("tablas", []).append(
            _tabla("destino_duplicado_rutas", ["Guía", "Km antes", "Km después"], filas))
    return respuesta
