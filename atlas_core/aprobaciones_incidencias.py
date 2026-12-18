"""Aprobaciones de incidencias desde B1 (P1.4).

No es un sistema paralelo: cada aprobación vive en la MISMA incidencia del
viaje que ya existe en ``eventos_operacionales.json`` (``TIENE_ESTADIA``,
``DOBLE_VUELTA``, ``DEVOLUCION_*`` o una línea canónica de adicional de la
``OBSERVACION_OPERACIONAL``). Este módulo:

- deriva, con reglas configurables por empresa, qué incidencias requieren la
  decisión del mandante y en qué estado están (PENDIENTE / APROBADO /
  RECHAZADO);
- responde el listado de B1 (filtros por estado, fecha, chofer y tipo);
- define la acción canónica ``INCIDENCIA_RESOLVER_APROBACION`` (vista previa
  + «sí» por el canal B1), que registra la decisión con responsable, fecha,
  observación opcional e historial, sin tocar la observación original.

Reglas de evidencia: sólo cuenta como resuelto un estado REGISTRADO (la
decisión de B1 o el estado de gestión que ya fijó una persona en Desktop o el
chofer con «Tiene estadía (confirmada)» en Mobile). Una nota libre, por
explícita que parezca, nunca se convierte en aprobación: queda Pendiente y se
muestra como antecedente. Aprobado no significa pagado ni facturado.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

from atlas_core.registro_eventos_operacionales import (
    APROBACION_APROBADO,
    APROBACION_PENDIENTE,
    APROBACION_RECHAZADO,
    ESTADO_ACTIVO,
    GESTION_APROBADA,
    GESTION_RECHAZADA,
    TIPOS_CON_GESTION_DE_APROBACION,
    _fecha_operacional_iso,
    leer_eventos_operacionales,
)

ACCION = "INCIDENCIA_RESOLVER_APROBACION"
POLITICA_AUTORIZACION = "REQUIERE_AUTORIZACION"
POLITICA_SIEMPRE_APROBADA = "SIEMPRE_APROBADA"
POLITICAS = frozenset({POLITICA_AUTORIZACION, POLITICA_SIEMPRE_APROBADA})
ARCHIVO_REGLAS = Path("catalogos_privados") / "reglas_aprobacion_incidencias.json"
PREFIJO_LISTADO = "@aprobaciones:"
PREFIJO_DECISION = "@aprobacion-decision:"
TIPO_OBSERVACION = "OBSERVACION_OPERACIONAL"

ORIGEN_B1 = "B1"
ORIGEN_REGISTRO_PREVIO = "REGISTRO_PREVIO"
ORIGEN_REGLA = "REGLA"
ORIGEN_SIN_DECISION = "SIN_DECISION"

# Reglas por empresa. MBT (encargo de Javier, 30/11/2026): estadías y dobles
# vueltas sujetas a autorización; devoluciones y cargas en Versalles o
# Portezuelo siempre aprobadas (fuera de los pendientes); una doble vuelta
# puede compensarse mediante la estadía del mismo viaje (un solo cobro).
# Otra empresa sin archivo propio: sólo estadía y doble vuelta, sin
# aprobaciones automáticas ni compensación (lo conservador).
_REGLAS_MBT = {
    "ESTADIA": {"etiqueta": "Estadía", "politica": POLITICA_AUTORIZACION,
                "tipos_evento": ["TIENE_ESTADIA"]},
    "DOBLE_VUELTA": {"etiqueta": "Doble vuelta", "politica": POLITICA_AUTORIZACION,
                     "tipos_evento": ["DOBLE_VUELTA"], "motivos_adicional": ["SEGUNDA VUELTA", "DOBLE VUELTA"],
                     "compensable_con": "ESTADIA"},
    "DEVOLUCION": {"etiqueta": "Devolución", "politica": POLITICA_SIEMPRE_APROBADA,
                   "tipos_evento": ["DEVOLUCION_TOTAL", "DEVOLUCION_PARCIAL"]},
    "CARGA_VERSALLES_PORTEZUELO": {"etiqueta": "Carga en Versalles o Portezuelo",
                                   "politica": POLITICA_SIEMPRE_APROBADA,
                                   "motivos_adicional": ["VERSALLES", "VERSALLE", "PORTEZUELO"]},
    # Sólo el retiro de materiales fuera de AZA (frases exactas del motivo
    # canónico); ningún otro adicional ni el «FUERA DE AZA» suelto.
    "RETIRO_FUERA_DE_AZA": {"etiqueta": "Retiro de materiales fuera de AZA",
                            "politica": POLITICA_SIEMPRE_APROBADA,
                            "motivos_adicional": ["RETIRO DE MATERIALES FUERA DE AZA",
                                                  "RETIRO DE MATERIAL FUERA DE AZA", "RETIRO FUERA DE AZA"]},
}
_REGLAS_GENERICAS = {
    "ESTADIA": {"etiqueta": "Estadía", "politica": POLITICA_AUTORIZACION, "tipos_evento": ["TIENE_ESTADIA"]},
    "DOBLE_VUELTA": {"etiqueta": "Doble vuelta", "politica": POLITICA_AUTORIZACION, "tipos_evento": ["DOBLE_VUELTA"]},
}
REGLAS_POR_EMPRESA = {"mbt": _REGLAS_MBT}

_ETIQUETA_ESTADO = {APROBACION_PENDIENTE: "Pendiente", APROBACION_APROBADO: "Aprobado",
                    APROBACION_RECHAZADO: "Rechazado"}


class ReglasAprobacionInvalidas(ValueError):
    """El archivo de reglas de la empresa existe pero no se entiende: nunca se
    usa en su lugar otra regla en silencio."""


def _normalizar(texto: object) -> str:
    plano = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "").upper())
                    if not unicodedata.combining(c))
    return " ".join(plano.split())


# ------------------------------------------------------------------ reglas


def _validar_reglas(categorias: object, origen: str) -> dict[str, dict]:
    if not isinstance(categorias, dict) or not categorias:
        raise ReglasAprobacionInvalidas(f"{origen}: 'categorias' debe ser un objeto no vacío")
    salida: dict[str, dict] = {}
    for clave, regla in categorias.items():
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,40}", str(clave)) or not isinstance(regla, dict):
            raise ReglasAprobacionInvalidas(f"{origen}: categoría inválida {clave!r}")
        politica = regla.get("politica")
        if politica not in POLITICAS:
            raise ReglasAprobacionInvalidas(f"{origen}: política desconocida en {clave}")
        tipos = regla.get("tipos_evento") or []
        motivos = regla.get("motivos_adicional") or []
        if not isinstance(tipos, list) or not isinstance(motivos, list) or not (tipos or motivos):
            raise ReglasAprobacionInvalidas(f"{origen}: {clave} necesita tipos_evento o motivos_adicional")
        salida[str(clave)] = {
            "etiqueta": str(regla.get("etiqueta") or clave.replace("_", " ").capitalize()),
            "politica": politica,
            "tipos_evento": [str(t) for t in tipos],
            "motivos_adicional": [_normalizar(m) for m in motivos if _normalizar(m)],
            "compensable_con": str(regla.get("compensable_con") or ""),
        }
    for clave, regla in salida.items():
        destino = regla["compensable_con"]
        if destino and (destino not in salida or salida[destino]["politica"] != POLITICA_AUTORIZACION
                        or regla["politica"] != POLITICA_AUTORIZACION):
            raise ReglasAprobacionInvalidas(f"{origen}: compensación inválida en {clave}")
    return salida


def cargar_reglas(raiz: str | Path) -> dict:
    """Reglas vigentes de la empresa de ``raiz``: su archivo propio
    (``catalogos_privados/reglas_aprobacion_incidencias.json``) o las de
    fábrica de la empresa."""
    from atlas_core.aislamiento_empresas import empresa_de_raiz
    raiz = Path(raiz)
    try:
        empresa = empresa_de_raiz(raiz)
    except Exception:  # noqa: BLE001 -- raíz sin marca: la empresa histórica
        empresa = "mbt"
    ruta = raiz / ARCHIVO_REGLAS
    if ruta.is_file():
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise ReglasAprobacionInvalidas(f"{ruta.name} ilegible: {error}") from error
        if not isinstance(datos, dict) or datos.get("schema_version") != 1:
            raise ReglasAprobacionInvalidas(f"{ruta.name}: schema_version 1 requerido")
        return {"empresa": empresa, "fuente": str(ARCHIVO_REGLAS).replace("\\", "/"),
                "categorias": _validar_reglas(datos.get("categorias"), ruta.name)}
    base = REGLAS_POR_EMPRESA.get(empresa, _REGLAS_GENERICAS)
    return {"empresa": empresa, "fuente": "FABRICA", "categorias": _validar_reglas(base, "fábrica")}


# ------------------------------------------------------------ clasificación

# Forma canónica que escribe la acción de adicional (antes de P1.3 sin «$»:
# «… ADICIONAL DE 30.000 POR RETIRO FUERA DE AZA»).
_LINEA_ADICIONAL = re.compile(
    r"ESTE VIAJE TIENE ADICIONAL DE \$?\d{1,3}(?:[.]\d{3})* (?:POR|DEBIDO A|CORRESPONDIENTE A) (?P<motivo>.+)")


def _categoria_de_linea(linea: str, reglas: Mapping[str, dict]) -> str | None:
    """Sólo la línea canónica de adicional (la que escriben B1/Desktop) se
    clasifica; el texto libre del chofer nunca crea una incidencia. Un motivo
    que coincide con dos categorías no se clasifica (no se adivina)."""
    m = _LINEA_ADICIONAL.fullmatch(_normalizar(linea))
    if not m:
        return None
    motivo = f" {m.group('motivo')} "
    hallados = [clave for clave, r in reglas.items()
                if any(re.search(rf"\b{re.escape(p)}\b", motivo) for p in r["motivos_adicional"])]
    return hallados[0] if len(hallados) == 1 else None


def _categoria_de_tipo(tipo: str, reglas: Mapping[str, dict]) -> str | None:
    hallados = [clave for clave, r in reglas.items() if tipo in r["tipos_evento"]]
    return hallados[0] if len(hallados) == 1 else None


def _antecedente(evento: Mapping[str, object]) -> str:
    """Texto previo que sugiere una decisión, sin serlo (se muestra, no cuenta)."""
    nota = _normalizar(evento.get("nota"))
    if "FIRMADA" in nota and ("ESTADIA" in nota or "DOBLE VUELTA" in nota):
        return "La observación menciona una guía firmada, pero no hay decisión registrada."
    return ""


def _procedencia_estado(evento: Mapping[str, object]) -> str:
    """Quién fijó el estado de gestión vigente (para el registro previo)."""
    for entrada in reversed(evento.get("historial") or []):
        if entrada.get("accion") == "GESTION_ACTUALIZADA" and "estado_gestion" in (entrada.get("detalle") or {}):
            return str(entrada.get("origen") or "")
        if entrada.get("accion") == "ESTADO_ESTADIA_ACTUALIZADO":
            return str(entrada.get("origen") or "")
    procedencias = evento.get("procedencias") or []
    return str((procedencias[0] or {}).get("origen") or "") if procedencias else ""


def _agrupaciones(raiz: Path) -> dict[str, str]:
    from atlas_core.agrupacion_viajes import agrupaciones_activas
    try:
        grupos = agrupaciones_activas(raiz / "operacion" / "actual")
    except (OSError, ValueError):
        return {}
    principal_de: dict[str, str] = {}
    for grupo in grupos:
        principal = str(grupo.get("transporte_principal") or "").strip()
        miembros = [str(t).strip() for t in grupo.get("transportes") or [] if str(t).strip()]
        if principal and principal in miembros:
            principal_de.update({t: principal for t in miembros})
    return principal_de


def _viajes_vigentes(raiz: Path) -> dict[str, dict]:
    """Fila de viajes.csv por transporte (sólo para completar chofer/fecha/guías
    que el evento no trae). Tolerante: sin reporte, vacío."""
    from atlas_core.almacenamiento_portable import leer_estado_operacion
    try:
        estado = leer_estado_operacion(raiz=raiz) or {}
        ruta = raiz / str(estado.get("reporte_vigente", "")).strip() / "viajes.csv"
        if not str(estado.get("reporte_vigente", "")).strip() or not ruta.is_file():
            return {}
        from atlas_core.consultas_atlas import cargar_viajes
        return {str(f.get("numero_transporte", "")).strip(): f for f in cargar_viajes(ruta)}
    except Exception:  # noqa: BLE001 -- lectura de apoyo, nunca bloquea el listado
        return {}


def listar_aprobaciones(raiz: str | Path, *, reglas: Mapping[str, object] | None = None,
                        eventos: Sequence[Mapping[str, object]] | None = None) -> list[dict]:
    """Una fila por incidencia del viaje (transporte, categoría) gestionada por
    las reglas, con su estado vigente. Sólo lectura."""
    raiz = Path(raiz)
    reglas = reglas or cargar_reglas(raiz)
    categorias: Mapping[str, dict] = reglas["categorias"]
    if eventos is None:
        eventos = leer_eventos_operacionales(raiz=raiz).get("eventos", [])
    activos = [e for e in eventos if isinstance(e, dict) and e.get("estado") == ESTADO_ACTIVO]
    principal_de = _agrupaciones(raiz)
    viajes = _viajes_vigentes(raiz)
    items: dict[tuple[str, str], dict] = {}

    def base(evento: Mapping[str, object], categoria: str) -> dict:
        transporte = str(evento.get("numero_transporte", "")).strip()
        fila = viajes.get(transporte) or {}
        snapshot = evento.get("snapshot") if isinstance(evento.get("snapshot"), dict) else {}
        guias = list(evento.get("numeros_guia") or []) or [
            g.strip() for g in str(fila.get("numeros_guia", "")).split("|") if g.strip()]
        return {
            "id": f"{transporte}|{categoria}", "numero_transporte": transporte,
            "viaje": principal_de.get(transporte, transporte), "guias": guias,
            "fecha": _fecha_operacional_iso(evento.get("fecha_operacional") or fila.get("fecha")
                                            or evento.get("fecha_evento")),
            "chofer": str(snapshot.get("chofer") or fila.get("choferes") or "").strip(),
            "categoria": categoria, "etiqueta": categorias[categoria]["etiqueta"],
            "politica": categorias[categoria]["politica"],
            "evento_id": str(evento.get("evento_id", "")), "fuente": str(evento.get("tipo_evento", "")),
            "observaciones": [], "antecedente": "",
        }

    # 1) Incidencias tipadas: el hecho mismo es la incidencia.
    for evento in activos:
        tipo = str(evento.get("tipo_evento", ""))
        if tipo == TIPO_OBSERVACION:
            continue
        categoria = _categoria_de_tipo(tipo, categorias)
        if categoria is None:
            continue
        clave = (str(evento.get("numero_transporte", "")).strip(), categoria)
        if clave in items:
            continue
        item = base(evento, categoria)
        nota = str(evento.get("nota") or "").strip()
        if nota:
            item["observaciones"].append(nota)
        item["_evento"] = evento
        items[clave] = item
    # 2) Líneas canónicas de adicional de la observación del viaje.
    for evento in activos:
        if evento.get("tipo_evento") != TIPO_OBSERVACION:
            continue
        for linea in str(evento.get("nota") or "").splitlines():
            categoria = _categoria_de_linea(linea, categorias)
            if categoria is None:
                continue
            clave = (str(evento.get("numero_transporte", "")).strip(), categoria)
            if clave not in items:
                item = base(evento, categoria)
                item["_evento"] = evento
                items[clave] = item
            if linea.strip() not in items[clave]["observaciones"]:
                items[clave]["observaciones"].append(linea.strip())

    salida = []
    for item in items.values():
        evento = item.pop("_evento")
        resolucion = ((evento.get("aprobaciones") or {}).get(item["categoria"])) or None
        if item["politica"] == POLITICA_SIEMPRE_APROBADA:
            estado, origen = APROBACION_APROBADO, ORIGEN_REGLA
        elif evento.get("tipo_evento") in TIPOS_CON_GESTION_DE_APROBACION:
            # El estado de gestión del hecho es la única fuente: la decisión de
            # B1 lo mantiene sincronizado y Desktop/Mobile también lo fijan.
            gestion = evento.get("estado_gestion")
            estado = (APROBACION_APROBADO if gestion == GESTION_APROBADA else
                      APROBACION_RECHAZADO if gestion == GESTION_RECHAZADA else APROBACION_PENDIENTE)
            if resolucion and resolucion.get("estado") == estado:
                origen = ORIGEN_B1
            elif estado != APROBACION_PENDIENTE:
                origen, resolucion = ORIGEN_REGISTRO_PREVIO, None
            else:
                origen, resolucion = ORIGEN_SIN_DECISION, None
        else:
            estado = (resolucion or {}).get("estado") or APROBACION_PENDIENTE
            origen = ORIGEN_B1 if resolucion else ORIGEN_SIN_DECISION
        item.update(estado=estado, etiqueta_estado=_ETIQUETA_ESTADO[estado], origen_estado=origen,
                    decidible=item["politica"] == POLITICA_AUTORIZACION,
                    compensable_con=reglas["categorias"][item["categoria"]]["compensable_con"])
        if origen == ORIGEN_REGISTRO_PREVIO:
            item["registrado_por"] = _procedencia_estado(evento)
        if estado == APROBACION_PENDIENTE:
            item["antecedente"] = _antecedente(evento)
        if resolucion:
            item["resolucion"] = {k: resolucion.get(k) for k in (
                "estado", "observacion", "resuelto_por", "resuelto_en", "resolucion_id", "compensacion", "compensa")
                if resolucion.get(k) not in (None, "")}
            item["historial"] = [{k: h.get(k) for k in ("estado", "observacion", "resuelto_por", "resuelto_en")}
                                 for h in resolucion.get("historial") or []]
        salida.append(item)
    salida.sort(key=lambda i: (i["fecha"] or "", i["numero_transporte"], i["categoria"]), reverse=True)
    return salida


def filtrar(items: Sequence[dict], *, estado: str | None = None, desde: str | None = None,
            hasta: str | None = None, chofer: str | None = None, categoria: str | None = None) -> list[dict]:
    buscado = _normalizar(chofer) if chofer else ""
    return [i for i in items
            if (not estado or i["estado"] == estado)
            and (not categoria or i["categoria"] == categoria)
            and (not desde or (i["fecha"] and i["fecha"] >= desde))
            and (not hasta or (i["fecha"] and i["fecha"] <= hasta))
            and (not buscado or buscado in _normalizar(i["chofer"]))]


def conteos(items: Sequence[dict]) -> dict[str, int]:
    salida = {APROBACION_PENDIENTE: 0, APROBACION_APROBADO: 0, APROBACION_RECHAZADO: 0}
    for item in items:
        salida[item["estado"]] += 1
    return salida


# ---------------------------------------------------------------- B1: lista

_PATRON_LISTADO = re.compile(
    r"\bAPROBACION(?:ES)?\b|\bAUTORIZACION(?:ES)?\b|\bPOR APROBAR\b|\bPENDIENTES? DE (?:APROBAR|AUTORIZAR)\b")
_PATRON_NUMERO = re.compile(r"\b\d{6,}\b")
_ESTADOS_TEXTO = ((APROBACION_PENDIENTE, re.compile(r"\bPENDIENTES?\b|\bPOR APROBAR\b|\bSIN (?:APROBAR|RESPUESTA)\b")),
                  (APROBACION_RECHAZADO, re.compile(r"\bRECHAZAD[OA]S?\b")),
                  (APROBACION_APROBADO, re.compile(r"\bAPROBAD[OA]S?\b")))
_CATEGORIAS_TEXTO = (("ESTADIA", re.compile(r"\bESTADIAS?\b")),
                     ("DOBLE_VUELTA", re.compile(r"\bDOBLES? VUELTAS?\b|\bSEGUNDAS? VUELTAS?\b")),
                     ("DEVOLUCION", re.compile(r"\bDEVOLUCION(?:ES)?\b")),
                     ("CARGA_VERSALLES_PORTEZUELO", re.compile(r"\bVERSALLES?\b|\bPORTEZUELO\b|\bCARGAS?\b")))


_PATRON_ESTADO_DECISION = re.compile(r"\bPENDIENTES?\b|\bAPROBAD[OA]S?\b|\bRECHAZAD[OA]S?\b")
_PATRON_TIPO_AUTORIZABLE = re.compile(r"\bESTADIAS?\b|\bDOBLES? VUELTAS?\b")


def es_pedido_de_listado(normalizado: str) -> bool:
    """«aprobaciones pendientes», «autorizaciones», «por aprobar» o un estado
    de decisión junto a un tipo autorizable («estadías aprobadas»)."""
    return bool(_PATRON_LISTADO.search(normalizado)
                or (_PATRON_ESTADO_DECISION.search(normalizado) and _PATRON_TIPO_AUTORIZABLE.search(normalizado)))


def _decodificar(texto: str, prefijo: str) -> dict | None:
    cuerpo = str(texto or "").strip()
    if not cuerpo.startswith(prefijo):
        return None
    try:
        datos = json.loads(base64.b64decode(cuerpo[len(prefijo):], validate=True).decode("utf-8"))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return {}
    return datos if isinstance(datos, dict) else {}


def es_decision(texto: str) -> bool:
    return str(texto or "").strip().startswith(PREFIJO_DECISION)


def _filtros_de_texto(texto: str, items: Sequence[dict], *, hoy: date | None = None) -> dict:
    from atlas_core.gestion_incidencias_conversacional import (
        _rango_periodo_mencionado, _resolver_chofer_mencionado,
    )
    normalizado = _normalizar(texto)
    estado = None
    for valor, patron in _ESTADOS_TEXTO:
        if patron.search(normalizado):
            estado = valor
            break
    categoria = next((c for c, patron in _CATEGORIAS_TEXTO if patron.search(normalizado)), None)
    rango = _rango_periodo_mencionado(normalizado, texto, hoy=hoy)
    choferes = sorted({i["chofer"] for i in items if i["chofer"]})
    chofer, _ = _resolver_chofer_mencionado(texto, choferes)
    return {"estado": estado or APROBACION_PENDIENTE, "categoria": categoria,
            "desde": rango[0] if rango else None, "hasta": rango[1] if rango else None, "chofer": chofer}


def responder_aprobaciones(raiz: str | Path, texto: str, *, hoy: date | None = None) -> dict | None:
    """Listado de aprobaciones para B1, o None si el texto no lo pide.
    Sólo lectura: no toca la conversación ni escribe nada."""
    if es_decision(texto) or str(texto or "").lstrip().startswith("@"):
        if not str(texto or "").strip().startswith(PREFIJO_LISTADO):
            return None  # otros turnos estructurados (decisión, lote de ficha)
    estructurado = _decodificar(texto, PREFIJO_LISTADO)
    normalizado = _normalizar(texto)
    if estructurado is None and (not es_pedido_de_listado(normalizado) or _PATRON_NUMERO.search(normalizado)):
        return None
    try:
        reglas = cargar_reglas(raiz)
        todos = listar_aprobaciones(raiz, reglas=reglas)
    except ReglasAprobacionInvalidas as error:
        return {"estado": "RECHAZADA", "mensaje": f"Las reglas de aprobación de la empresa no son válidas: {error}"}
    if estructurado is not None:
        filtros = {k: (str(estructurado.get(k)).strip() or None) if estructurado.get(k) else None
                   for k in ("estado", "categoria", "desde", "hasta", "chofer")}
        if filtros["estado"] not in (None, *_ETIQUETA_ESTADO):
            filtros["estado"] = APROBACION_PENDIENTE
    else:
        filtros = _filtros_de_texto(texto, todos, hoy=hoy)
    sin_estado = filtrar(todos, **{**filtros, "estado": None})
    visibles = filtrar(sin_estado, estado=filtros["estado"])
    etiqueta = _ETIQUETA_ESTADO.get(filtros["estado"] or "", "Todas").lower()
    partes = [f"{len(visibles)} incidencia(s) {etiqueta}s" if filtros["estado"] else f"{len(visibles)} incidencia(s)"]
    if filtros["categoria"]:
        partes.append(f"tipo {reglas['categorias'].get(filtros['categoria'], {}).get('etiqueta', filtros['categoria'])}")
    if filtros["chofer"]:
        partes.append(f"chofer {filtros['chofer']}")
    if filtros["desde"] or filtros["hasta"]:
        partes.append(f"del {filtros['desde'] or '…'} al {filtros['hasta'] or '…'}")
    return {
        "estado": "APROBACIONES",
        # La regla (devoluciones y cargas aprobadas; aprobado no es pago) la
        # muestra el panel junto al listado.
        "mensaje": ", ".join(partes) + ".",
        "aprobaciones": {
            "filtros": filtros, "items": visibles, "conteos": conteos(sin_estado),
            "categorias": [{"id": c, "etiqueta": r["etiqueta"], "politica": r["politica"]}
                           for c, r in reglas["categorias"].items()],
            "choferes": sorted({i["chofer"] for i in todos if i["chofer"]}),
            "empresa": reglas["empresa"], "fuente_reglas": reglas["fuente"],
        },
    }


# ------------------------------------------------------------ acción canónica


def parametros_de_decision(texto: str) -> dict:
    datos = _decodificar(texto, PREFIJO_DECISION) or {}
    parametros = {k: datos.get(k) for k in ("numero_transporte", "categoria", "decision", "observacion")
                  if datos.get(k) not in (None, "")}
    if datos.get("compensar_con_estadia"):
        parametros["compensar_con_estadia"] = True
    return parametros


def _error(codigo: str, mensaje: str):
    from atlas_core.acciones_operacionales import ErrorAccionOperacional
    return ErrorAccionOperacional(codigo, mensaje)


def _transportes_pedidos(p: Mapping[str, object]) -> list[str]:
    unico = str(p.get("numero_transporte") or "").strip()
    lista = [str(t).strip() for t in p.get("transportes") or [] if str(t).strip()]
    if unico and lista:
        raise _error("PARAMETRO_INVALIDO", "indica numero_transporte o transportes, no ambos")
    pedidos = list(dict.fromkeys([unico] if unico else lista))
    if not pedidos or len(pedidos) > 10:
        raise _error("PARAMETRO_INVALIDO", "indica de 1 a 10 transportes")
    if any(not re.fullmatch(r"\d{4,15}", t) for t in pedidos):
        raise _error("PARAMETRO_INVALIDO", "número de transporte inválido")
    # P-028: con o sin ceros iniciales es el mismo transporte.
    from atlas_core.numero_transporte import canonico
    return list(dict.fromkeys(canonico(t) or t for t in pedidos))


def planificar(ctx, p: dict):
    """Plan de la decisión del mandante sobre una o varias incidencias
    EXISTENTES de la misma categoría (una sola escritura atómica)."""
    from atlas_core.acciones_operacionales import Plan
    raiz = Path(ctx.raiz)
    try:
        reglas = cargar_reglas(raiz)
    except ReglasAprobacionInvalidas as error:
        raise _error("PRECONDICION_FALLIDA", f"reglas de aprobación inválidas: {error}") from None
    transportes, categoria = _transportes_pedidos(p), str(p["categoria"])
    decision = str(p["decision"])
    observacion = " ".join(str(p.get("observacion") or "").split())
    compensar = bool(p.get("compensar_con_estadia"))
    if compensar and len(transportes) != 1:
        raise _error("PARAMETRO_INVALIDO", "la compensación se decide de a una doble vuelta")
    documento = leer_eventos_operacionales(raiz=raiz)
    eventos = documento.get("eventos", [])
    items = listar_aprobaciones(raiz, reglas=reglas, eventos=eventos)
    por_id = {str(e.get("evento_id")): e for e in eventos}
    seleccion = []
    for transporte in transportes:
        item = next((i for i in items if i["numero_transporte"] == transporte and i["categoria"] == categoria), None)
        if item is None:
            raise _error("ENTIDAD_NO_ENCONTRADA",
                         f"el transporte {transporte} no tiene una incidencia de {categoria.replace('_', ' ').lower()} "
                         "registrada; no se crea una nueva desde aquí")
        if not item["decidible"]:
            raise _error("PRECONDICION_FALLIDA", f"{item['etiqueta']} queda aprobada por regla de la empresa; "
                                                 "no requiere decisión del mandante")
        if (item.get("resolucion") or {}).get("compensa"):
            raise _error("PRECONDICION_FALLIDA",
                         f"la estadía del transporte {transporte} compensa la doble vuelta del transporte "
                         f"{item['resolucion']['compensa'].get('numero_transporte')}; cambia la decisión de esa doble vuelta")
        seleccion.append(item)
    resoluciones: list[dict] = []
    filas_preview: list[list[str]] = []
    cambios = 0
    estadia = None
    for item in seleccion:
        transporte = item["numero_transporte"]
        resolucion = item.get("resolucion") or {}
        propia = {"evento_id": item["evento_id"], "categoria": categoria, "estado": decision, "observacion": observacion}
        resoluciones.append(propia)
        if compensar:
            destino = item["compensable_con"]
            if not destino:
                raise _error("PARAMETRO_INVALIDO", f"{item['etiqueta']} no se compensa con otra incidencia")
            if decision != APROBACION_APROBADO:
                raise _error("PARAMETRO_INVALIDO", "una compensación es una aprobación: usa «Aprobado»")
            candidatas = [i for i in items if i["categoria"] == destino and i["viaje"] == item["viaje"]]
            if not candidatas:
                raise _error("PRECONDICION_FALLIDA",
                             f"el viaje {item['viaje']} no tiene una {reglas['categorias'][destino]['etiqueta'].lower()} "
                             "registrada con la que compensar; no se crea una")
            if len(candidatas) > 1:
                raise _error("ENTIDAD_AMBIGUA", "el viaje tiene más de una estadía; no se elige una por ti")
            estadia = candidatas[0]
            if estadia["estado"] == APROBACION_RECHAZADO:
                raise _error("PRECONDICION_FALLIDA", "la estadía de ese viaje está rechazada; no puede compensar")
            compensa_otra = (estadia.get("resolucion") or {}).get("compensa") or {}
            if compensa_otra and compensa_otra.get("evento_id") != item["evento_id"]:
                raise _error("PRECONDICION_FALLIDA", "esa estadía ya compensa otra doble vuelta")
            propia["compensacion"] = {"numero_transporte": estadia["numero_transporte"], "categoria": destino,
                                      "evento_id": estadia["evento_id"]}
            resoluciones.append({"evento_id": estadia["evento_id"], "categoria": destino,
                                 "estado": APROBACION_APROBADO,
                                 "observacion": observacion or f"Compensa la doble vuelta del transporte {transporte}",
                                 "compensa": {"numero_transporte": transporte, "categoria": categoria,
                                              "evento_id": item["evento_id"]}})
        anterior_comp = resolucion.get("compensacion") or {}
        if anterior_comp and not compensar:
            # Deja de estar compensada: la estadía conserva su decisión sin el vínculo.
            resoluciones.append({"evento_id": anterior_comp.get("evento_id"),
                                 "categoria": anterior_comp.get("categoria"), "retirar_compensa": True})
        misma = (item["estado"] == decision and item["origen_estado"] == ORIGEN_B1 and not observacion
                 and bool(anterior_comp) == compensar
                 and (not compensar or anterior_comp.get("evento_id") == (estadia or {}).get("evento_id")))
        if misma:
            resoluciones.remove(propia)
        else:
            cambios += 1
        filas_preview.append([transporte, item["etiqueta"], item["etiqueta_estado"],
                              ("Sin cambios (ya registrada así)" if misma else _ETIQUETA_ESTADO[decision]
                               + (" (compensada mediante la estadía: sin cobro aparte)" if compensar else "")),
                              observacion or "—"])
        if estadia is not None:
            filas_preview.append([estadia["numero_transporte"], estadia["etiqueta"], estadia["etiqueta_estado"],
                                  f"Aprobado (compensa la doble vuelta del transporte {transporte})",
                                  observacion or "—"])
    consecuencias = [
        "Se registra la decisión del mandante con responsable y fecha; la observación original y el historial "
        "de cada incidencia se conservan.",
        "Aprobar no registra pago ni facturación.",
    ]
    if any(r.get("retirar_compensa") for r in resoluciones):
        consecuencias.append("La estadía que compensaba esta doble vuelta conserva su decisión, sin el vínculo.")
    afectados_ids = sorted({str(r["evento_id"]) for r in resoluciones} | {i["evento_id"] for i in seleccion})
    return Plan(
        entidad={"tipo": "INCIDENCIA_APROBACION", "id": "|".join(i["id"] for i in seleccion),
                 "transportes": transportes, "categoria": categoria},
        valor_actual={"estados": {i["numero_transporte"]: i["estado"] for i in seleccion},
                      "origenes": {i["numero_transporte"]: i["origen_estado"] for i in seleccion}},
        valor_propuesto={"estado": decision, "observacion": observacion, "compensacion": bool(compensar),
                         "filas": filas_preview},
        estado_base={"eventos": [por_id.get(i) for i in afectados_ids]},
        sin_cambios=cambios == 0,
        afectados={"transportes": sorted({i["numero_transporte"] for i in seleccion}
                                         | ({estadia["numero_transporte"]} if estadia else set())),
                   "guias": sorted({g for i in seleccion for g in i["guias"]})},
        consecuencias=consecuencias,
        revalidaciones=[],
        archivos=("eventos_operacionales",),
        datos={"resoluciones": resoluciones},
    )


def aplicar(ctx, p: dict, plan, actor: str) -> dict:
    from atlas_core.registro_eventos_operacionales import registrar_resoluciones_aprobacion
    responsable = str(getattr(ctx, "confirmado_por", "") or "").strip()
    if not responsable:
        raise _error("CONFIRMACION_REQUERIDA", "la decisión necesita a la persona que la confirma")
    resultado = registrar_resoluciones_aprobacion(
        raiz=ctx.raiz, resoluciones=plan.datos["resoluciones"], resuelto_por=responsable,
        origen=f"B1:{actor}", referencia=str(getattr(ctx, "token", "") or ""), reloj=ctx.reloj)
    # Verificación: se relee y la decisión vigente de cada una debe ser la pedida.
    items = {i["id"]: i for i in listar_aprobaciones(ctx.raiz)}
    vigentes = {}
    for transporte in _transportes_pedidos(p):
        vigente = items.get(f"{transporte}|{p['categoria']}") or {}
        if vigente.get("estado") != p["decision"] or vigente.get("origen_estado") != ORIGEN_B1:
            raise _error("VERIFICACION_FALLIDA", f"la decisión del transporte {transporte} no quedó registrada")
        vigentes[transporte] = {"estado": vigente["estado"], "resolucion": vigente.get("resolucion")}
    return {"despues": {"incidencias": vigentes, "resolucion_id": resultado["resolucion_id"]}}


# ------------------------------------------------ decisiones en lenguaje natural
# «Aprueba la estadía del viaje X», «Rechaza la doble vuelta de la guía X»,
# «Aprueba las estadías de las guías X e Y». Determinista: verbo + tipo
# autorizable + viaje(s)/guía(s), con observación y compensación opcionales.
# Termina en la MISMA acción INCIDENCIA_RESOLVER_APROBACION (vista previa +
# «sí»); lo que no identifica una única incidencia pide aclaración.

_ORDEN = re.compile(
    r"^(?:POR FAVOR,?\s+)?(?P<verbo>APRUEBA|APRUEBE|APRUEBO|APROBAR|RECHAZA|RECHACE|RECHAZO|RECHAZAR)\s+"
    r"(?:(?:LA|LAS|EL|LOS)\s+)?(?P<categoria>ESTADIAS?|DOBLES?\s+VUELTAS?)\b(?P<resto>.*)$")
_OBJETIVO = re.compile(
    r"^\s*(?:DEL?|DE\s+(?:LA|LAS|LOS|EL))\s+(?P<tipo>VIAJES?|TRANSPORTES?|GUIAS?)\s+"
    r"(?P<numeros>\d+(?:\s*(?:,|\bY\b|\bE\b)\s*\d+)*)(?P<cola>.*)$")
_OBSERVACION = re.compile(r"[\s,.;:]*(?:CON\s+(?:LA\s+)?)?(?:OBSERVACION|MOTIVO|NOTA)\b\s*:?\s*", re.IGNORECASE)
_COMPENSACION = re.compile(r"[\s,.;:]*\b(?:COMPENSAD[AO]S?|SE\s+COMPENSA)\s+(?:CON|MEDIANTE|POR)\s+(?:LA\s+)?ESTADIA\b")


def _plano(texto: str) -> str:
    """Mayúsculas sin acentos conservando la longitud (para recortar el original)."""
    return "".join((unicodedata.normalize("NFKD", c)[0] if unicodedata.normalize("NFKD", c) else c)
                   for c in str(texto or "")).upper()


def interpretar_decision(texto: str) -> dict | None:
    """None si el texto no es una orden de aprobar/rechazar una incidencia."""
    original = str(texto or "").strip()
    if not original or original.startswith("@"):
        return None
    plano = _plano(original)
    m = _ORDEN.match(plano)
    if not m:
        return None
    decision = APROBACION_APROBADO if m.group("verbo").startswith("APR") else APROBACION_RECHAZADO
    categoria = "ESTADIA" if m.group("categoria").startswith("ESTADIA") else "DOBLE_VUELTA"
    orden = {"decision": decision, "categoria": categoria, "tipo": None, "numeros": [], "observacion": "",
             "compensar": False, "problema": ""}
    resto_inicio = m.start("resto")
    # La observación conserva lo escrito (mayúsculas, acentos).
    obs = _OBSERVACION.search(plano, resto_inicio)
    fin = len(plano)
    if obs:
        orden["observacion"] = " ".join(original[obs.end():].split()).strip(" .")
        fin = obs.start()
    resto = plano[resto_inicio:fin]
    comp = _COMPENSACION.search(resto)
    if comp:
        orden["compensar"] = True
        resto = resto[:comp.start()] + resto[comp.end():]
    objetivo = _OBJETIVO.match(resto)
    if not objetivo:
        orden["problema"] = "indica el viaje o la guía (por ejemplo «del viaje 0000367477» o «de la guía 483732»)"
        return orden
    cola = objetivo.group("cola").strip(" .,;")
    if cola:
        orden["problema"] = f"no entendí «{cola.lower()}»; usa una orden por tipo de incidencia"
        return orden
    orden["tipo"] = "GUIA" if objetivo.group("tipo").startswith("GUIA") else "VIAJE"
    orden["numeros"] = list(dict.fromkeys(re.findall(r"\d+", objetivo.group("numeros"))))
    if len(orden["numeros"]) > 10:
        orden["problema"] = "a lo más 10 viajes o guías por orden"
    if orden["compensar"] and (categoria != "DOBLE_VUELTA" or decision != APROBACION_APROBADO
                               or len(orden["numeros"]) != 1):
        orden["problema"] = "sólo se aprueba UNA doble vuelta compensada mediante la estadía de su viaje"
    return orden


def resolver_objetivos(raiz: str | Path, orden: Mapping[str, object], filas: Sequence[Mapping[str, object]]) -> dict:
    """Identifica una única incidencia por cada viaje o guía nombrados.
    Devuelve {"transportes": [...], "problemas": [...], "detalle": [...]}."""
    reglas = cargar_reglas(raiz)
    categoria = str(orden["categoria"])
    regla = reglas["categorias"].get(categoria)
    if regla is None:
        return {"transportes": [], "problemas": [f"la empresa no gestiona {categoria.replace('_', ' ').lower()}"],
                "detalle": []}
    items = [i for i in listar_aprobaciones(raiz, reglas=reglas) if i["categoria"] == categoria]
    principal_de = _agrupaciones(Path(raiz))
    sin_ceros = lambda t: str(t or "").lstrip("0")  # noqa: E731
    transportes_de_guia: dict[str, set[str]] = {}
    for fila in filas:
        guia = str(fila.get("numero_guia", "")).strip()
        transporte = str(fila.get("numero_transporte", "")).strip()
        if guia and transporte:
            transportes_de_guia.setdefault(guia, set()).add(transporte)
    etiqueta = regla["etiqueta"].lower()
    transportes: list[str] = []
    problemas: list[str] = []
    detalle: list[dict] = []
    for numero in orden["numeros"]:
        candidatos: list[dict] = []
        nombre = f"{'la guía' if orden['tipo'] == 'GUIA' else 'el viaje'} {numero}"
        if orden["tipo"] == "VIAJE":
            candidatos = [i for i in items if sin_ceros(i["numero_transporte"]) == sin_ceros(numero)
                          or sin_ceros(i["viaje"]) == sin_ceros(numero)]
        if not candidatos:
            # «viaje 483732» con el número de una guía: se resuelve por la guía.
            del_documento = transportes_de_guia.get(numero, set())
            viajes = {principal_de.get(t, t) for t in del_documento}
            candidatos = [i for i in items if i["numero_transporte"] in del_documento or i["viaje"] in viajes
                          or numero in i["guias"]]
            if orden["tipo"] == "VIAJE" and candidatos:
                nombre = f"el viaje de la guía {numero}"
        candidatos = list({i["id"]: i for i in candidatos}.values())
        if not candidatos:
            problemas.append(f"{nombre} no tiene una {etiqueta} registrada (no se crea una desde aquí)")
            continue
        if len(candidatos) > 1:
            problemas.append(f"{nombre} corresponde a más de una {etiqueta} "
                             f"({', '.join(i['numero_transporte'] for i in candidatos)}); indica el transporte")
            continue
        item = candidatos[0]
        if not item["decidible"]:
            problemas.append(f"la {etiqueta} de {nombre} queda aprobada por regla; no requiere decisión")
            continue
        detalle.append({"indicado": nombre, "numero_transporte": item["numero_transporte"]})
        if item["numero_transporte"] not in transportes:
            transportes.append(item["numero_transporte"])
    return {"transportes": transportes, "problemas": problemas, "detalle": detalle}
