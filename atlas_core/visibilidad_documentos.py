"""P0 18/12 (guía 494023) -- ninguna guía ingresada queda invisible.

Caso real: 494023 se procesó y se guardó, pero el OCR leyó su transporte con
un dígito de menos («000037729»). La regla P-028 lo descartó (bien: nunca se
completa una lectura) y la fila quedó «No encontrado». Desde ahí la guía no
estaba en ningún viaje, no tenía tarjeta en Revisión (no existía una para
TRANSPORTE_AUSENTE), Incidencias sólo cubre el transporte NO impreso y la
pestaña «Sin número de transporte» de Desktop ya no existe: invisible.

Regla general de este módulo (requisitos 1, 2, 3 y 6 de Javier):

1. Toda guía vigente (procesada, con folio, no SUPERADA) sin un transporte
   canónico de 10 dígitos tiene una tarjeta ``TRANSPORTE_INVALIDO`` en
   Revisión, sin corte de fecha: ausente, incompleto, lectura descartada o
   no impreso. La tarjeta conserva y muestra lo que el OCR leyó (también la
   lectura descartada y el texto OCR junto a las etiquetas), sugiere viajes
   candidatos explicados (``sugerencias_transporte``) y se corrige con B1 en
   la propia tarjeta. Nunca asocia ni completa nada por sí misma.
2. Guías correlativas (folios a ±3) del mismo tracto cuyos transportes
   difieren en un solo dígito, o cuyas fechas se contradicen, publican
   ``LECTURA_INCONSISTENTE`` en la guía cuyo valor no está respaldado por
   una persona. Se cierra corrigiendo con B1 o confirmando la lectura
   (``DOCUMENTO_CONFIRMAR_LECTURA``, ledger ``CONFIRMACION_LECTURA_OPERADOR``).
3. ``documentos_sin_representacion`` es el invariante verificable: toda fila
   que requiere revisión está en un viaje visible o tiene una tarjeta.

Una guía histórica recibe su tarjeta igual (el corte del 28/10 no aplica a
documentos invisibles); la tarjeta lo advierte, y nada se incorpora a un
informe ni a un período sin la corrección confirmada por una persona.
"""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Mapping

logger = logging.getLogger(__name__)

TIPO_TRANSPORTE = "TRANSPORTE_INVALIDO"
MOTIVO_TRANSPORTE_INCOMPLETO = "TRANSPORTE_INCOMPLETO"
MOTIVO_TRANSPORTE_DESCARTADO = "TRANSPORTE_LECTURA_DESCARTADA"
MOTIVO_TRANSPORTE_NO_LEIDO = "TRANSPORTE_NO_LEIDO"
MOTIVO_TRANSPORTE_SIN_ETIQUETA = "TRANSPORTE_SIN_ETIQUETA"
MOTIVOS_TRANSPORTE = (MOTIVO_TRANSPORTE_INCOMPLETO, MOTIVO_TRANSPORTE_DESCARTADO,
                      MOTIVO_TRANSPORTE_NO_LEIDO, MOTIVO_TRANSPORTE_SIN_ETIQUETA)

TIPO_INCONSISTENCIA = "LECTURA_INCONSISTENTE"
MOTIVO_TRANSPORTE_UN_DIGITO = "TRANSPORTE_DIFIERE_UN_DIGITO"
MOTIVO_FECHA_CORRELATIVA = "FECHA_CONTRADICE_CORRELATIVA"
DISTANCIA_FOLIO_CORRELATIVO = 3

TIPO_LEDGER_CONFIRMACION = "CONFIRMACION_LECTURA_OPERADOR"
TIPO_LEDGER_CORRECCION = "CORRECCION_DOCUMENTAL_OPERADOR"
ACCION_CONFIRMAR = "DOCUMENTO_CONFIRMAR_LECTURA"
# P-036 fase 2 (requisito 5): la guía no trae el transporte impreso y una
# persona lo deja pendiente de información externa (no es un error OCR). La
# tarjeta sigue visible -- la guía no está en ningún viaje -- pero marcada
# como «en espera», y se cierra cuando alguien escribe el transporte.
TIPO_LEDGER_ESPERA = "ESPERA_INFORMACION_EXTERNA_OPERADOR"
ACCION_ESPERA = "DOCUMENTO_ESPERA_INFORMACION_EXTERNA"
ACCION_RETIRAR_ESPERA = "RETIRAR_ESPERA_INFORMACION_EXTERNA"
CAMPOS_CONFIRMABLES = ("numero_transporte", "fecha")

# Tipos cuya tarjeta se reconstruye desde el dataset (nunca se pierde).
TIPOS_VISIBILIDAD = frozenset({TIPO_TRANSPORTE, TIPO_INCONSISTENCIA, "DOCUMENTO_SIN_LECTURA"})
# Más antigua que esto (por ingreso o fecha) = guía de un período anterior.
DIAS_HISTORICA = 30

_AUSENTES = {"", "NO ENCONTRADO", "REVISAR", "ILEGIBLE", "NO_ENCONTRADO", "SIN FOLIO"}
_ACCIONES = ("POSPONER",)


def _texto(fila: Mapping[str, object], campo: str) -> str:
    return str(fila.get(campo, "") or "").strip()


def _motivos(fila: Mapping[str, object]) -> set[str]:
    return {m.strip() for m in _texto(fila, "motivos_revision_documento").split("|") if m.strip()}


def _metricas(fila: Mapping[str, object]) -> dict:
    try:
        valor = json.loads(_texto(fila, "metricas_procesamiento_json") or "{}")
    except (ValueError, TypeError):
        return {}
    return valor if isinstance(valor, dict) else {}


def _fecha(valor: str) -> date | None:
    try:
        return datetime.strptime(valor.strip(), "%d-%m-%Y").date()
    except ValueError:
        return None


def documento_vigente(fila: Mapping[str, object]) -> bool:
    """Guía procesada con folio y no superada (las filas ERROR o sin folio
    son de ``DOCUMENTO_SIN_LECTURA``)."""
    return (_texto(fila, "estado_procesamiento") == "OK" and bool(_texto(fila, "archivo"))
            and _texto(fila, "numero_guia").isdigit())


# ------------------------------------------------------------ transporte


def aviso_transporte(fila: Mapping[str, object]) -> dict | None:
    """Por qué esta guía vigente no tiene un transporte confiable (o None).

    ``{"motivo", "valor_documental", "lectura_ocr"}``: ``lectura_ocr`` es lo
    que el OCR leyó para el campo, aunque una regla lo haya descartado."""
    from atlas_core.numero_transporte import es_canonico

    if not documento_vigente(fila):
        return None
    valor = _texto(fila, "numero_transporte")
    if es_canonico(valor):
        return None
    if valor.upper() not in _AUSENTES:
        # Mismo criterio que P-028: sólo lecturas NUMÉRICAS incompletas. El OCR
        # sólo lee dígitos y B1/la capa rechazan letras, así que un valor con
        # letras no llega desde la operación (sólo existe en datos sintéticos).
        numerico = re.sub(r"[\s.\-]", "", valor)
        if not (numerico.isdigit() and numerico.isascii()):
            return None
        return {"motivo": MOTIVO_TRANSPORTE_INCOMPLETO, "valor_documental": valor, "lectura_ocr": valor}
    descartada = str(_metricas(fila).get("transporte_leido_no_valido") or "").strip()
    if descartada:
        return {"motivo": MOTIVO_TRANSPORTE_DESCARTADO, "valor_documental": descartada, "lectura_ocr": descartada}
    if "TRANSPORTE_AUSENTE_SIN_ETIQUETA" in _motivos(fila):
        return {"motivo": MOTIVO_TRANSPORTE_SIN_ETIQUETA, "valor_documental": "", "lectura_ocr": ""}
    return {"motivo": MOTIVO_TRANSPORTE_NO_LEIDO, "valor_documental": "", "lectura_ocr": ""}


# ------------------------------------------------- lectura OCR conservada

_ETIQUETAS_OCR = {
    "numero_transporte": re.compile(r"N[RU]?[O0]?TRANSPORTE"),
    "fecha": re.compile(r"FECHADEEMISION|FECHAEMISION"),
    "chofer": re.compile(r"^RETIRA$|RUTCHOFER|CHOFER"),
}


# Rótulos impresos del formulario AZA: no son valores leídos.
_ROTULOS = re.compile(
    r"^(?:ORDENDECOMPRA|SOLICITANTE|TELEFONO|PATENTE|FECHA|FECHASALIDA|FECHALLEGADA|LLEGADA|CANTIDAD|"
    r"EMPRESATRANSPORTE|INDICADORTRASLADO|SENORES|RETIRA|RUT|RUTCHOFER|GIRO|DIRECCION|COMUNA|CIUDAD|"
    r"OBRADESTINO|CODDESTINATARIO|HORAENTRADA|HORASALIDA|NUMEROSAP|CODIGOCLIENTE|DESPACHARA)$")


def _plano(texto: str) -> str:
    import unicodedata
    sin_tilde = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Z0-9]", "", sin_tilde.upper())


def _caja(bloque: Mapping[str, object]):
    caja = bloque.get("bounding_box")
    try:
        xs = [float(p[0]) for p in caja]
        ys = [float(p[1]) for p in caja]
    except (TypeError, ValueError, IndexError):
        return None
    return min(xs), max(xs), min(ys), max(ys)


def _traza_de(raiz: Path, archivo: str) -> dict | None:
    from atlas_core.trazabilidad_ocr import ruta_traza_ocr

    carpeta = Path(raiz) / "operacion" / "trazas_ocr"
    candidatas = [ruta_traza_ocr(carpeta, archivo)]
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(archivo.replace("\\", "/")).stem).strip("-")
    if stem and carpeta.is_dir():
        candidatas += sorted(carpeta.glob(f"{stem}--*.json"))
    for ruta in candidatas:
        try:
            traza = json.loads(Path(ruta).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        referencia = str(((traza.get("imagen") or {}).get("referencia")) or "").replace("\\", "/")
        if referencia == archivo.replace("\\", "/"):
            return traza
    return None


def lectura_ocr_documento(raiz: str | Path | None, archivo: str) -> dict[str, list[str]]:
    """Texto que el OCR vio junto a las etiquetas de transporte, fecha y
    chofer, tal cual (sin corregir). Vacío si no hay traza. Sólo lee."""
    if raiz is None or not archivo:
        return {}
    try:
        traza = _traza_de(Path(raiz), archivo)
    except OSError:
        return {}
    if not traza:
        return {}
    ocr = traza.get("ocr") or {}
    bloques = [b for b in (ocr.get("bloques") or []) if isinstance(b, dict) and _caja(b)]
    lineas = [str(l if not isinstance(l, dict) else l.get("texto", "")) for l in (ocr.get("lineas") or [])]
    salida: dict[str, list[str]] = {}
    for campo, patron in _ETIQUETAS_OCR.items():
        textos: list[str] = []
        if bloques:
            for etiqueta in bloques:
                if not patron.search(_plano(str(etiqueta.get("texto", "")))):
                    continue
                x0, x1, y0, y1 = _caja(etiqueta)
                centro, alto = (y0 + y1) / 2, max(y1 - y0, 1.0)
                # Mismo renglón: centro vertical a menos de media altura de la etiqueta.
                derecha = [b for b in bloques if b is not etiqueta and _caja(b)[0] >= x1 - 5
                           and abs((_caja(b)[2] + _caja(b)[3]) / 2 - centro) <= alto * 0.5]
                derecha.sort(key=lambda b: _caja(b)[0])
                textos += [str(b.get("texto", "")) for b in derecha[:2]]
        else:
            for i, linea in enumerate(lineas):
                if patron.search(_plano(linea)):
                    textos += [l for l in lineas[i + 1:i + 3] if l.strip()]
        vistos = []
        for t in textos:
            if t.strip() and t not in vistos and not _ROTULOS.match(_plano(t)):
                vistos.append(t)
        if vistos:
            salida[campo] = vistos[:4]
    return salida


def _es_historica(fila: Mapping[str, object], hoy: date) -> bool:
    ingreso = _texto(fila, "fecha_ingesta_utc")[:10]
    fecha = _fecha(_texto(fila, "fecha"))
    try:
        ingresada = date.fromisoformat(ingreso) if ingreso else None
    except ValueError:
        ingresada = None
    limite = hoy - timedelta(days=DIAS_HISTORICA)
    return bool((ingresada and ingresada < limite) or (fecha and fecha < limite))


# ------------------------------------------------- respaldo por persona


def _humano(aplicacion: Mapping[str, object]) -> bool:
    from atlas_core.decisiones_pendientes import _actor_es_humano

    confirmante = str(aplicacion.get("confirmado_por") or "").strip()
    actor = str(aplicacion.get("actor") or "").strip()
    return bool((confirmante and _actor_es_humano(confirmante)) or (not confirmante and actor and _actor_es_humano(actor)))


def _iguales(campo: str, a: str, b: str) -> bool:
    if campo == "numero_transporte":
        from atlas_core.numero_transporte import equivalentes
        return equivalentes(a, b)
    return a.strip() == b.strip()


def respaldado_por_persona(aplicaciones: Iterable[Mapping[str, object]], archivo: str, campo: str, valor: str) -> bool:
    """El valor VIGENTE de ``campo`` lo escribió o lo confirmó una persona."""
    for aplicacion in aplicaciones:
        if not isinstance(aplicacion, Mapping):
            continue
        documento = aplicacion.get("documento") if isinstance(aplicacion.get("documento"), Mapping) else {}
        if str(documento.get("archivo") or "").strip() != archivo or aplicacion.get("campo") != campo:
            continue
        if aplicacion.get("tipo") == TIPO_LEDGER_CORRECCION:
            escrito = str(aplicacion.get("valor_corregido") or "")
        elif aplicacion.get("tipo") == TIPO_LEDGER_CONFIRMACION:
            escrito = str(aplicacion.get("valor_confirmado") or "")
        else:
            continue
        if _iguales(campo, escrito, valor) and _humano(aplicacion):
            return True
    return False


def espera_informacion_externa(aplicaciones: Iterable[Mapping[str, object]], archivo: str) -> dict | None:
    """Última decisión humana VIGENTE de dejar el transporte de ``archivo``
    pendiente de información externa (o None si nunca se tomó o se retiró)."""
    vigente = None
    for aplicacion in aplicaciones:
        if not isinstance(aplicacion, Mapping) or aplicacion.get("tipo") != TIPO_LEDGER_ESPERA:
            continue
        documento = aplicacion.get("documento") if isinstance(aplicacion.get("documento"), Mapping) else {}
        if str(documento.get("archivo") or "").strip() != archivo or not _humano(aplicacion):
            continue
        vigente = None if aplicacion.get("accion") == ACCION_RETIRAR_ESPERA else {
            "fecha": str(aplicacion.get("fecha") or ""), "motivo": str(aplicacion.get("motivo") or ""),
            "confirmado_por": str(aplicacion.get("confirmado_por") or aplicacion.get("actor") or ""),
            "referencia": str(aplicacion.get("referencia") or "")}
    return vigente


# ---------------------------------------------- correlativas inconsistentes


def _clave_equipo(fila: Mapping[str, object]) -> str:
    patente = _plano(_texto(fila, "patente_tracto"))
    return patente if patente and patente not in {"NOENCONTRADO", "REVISAR"} else ""


def inconsistencias_correlativas(filas: Iterable[Mapping[str, object]],
                                 aplicaciones: Iterable[Mapping[str, object]] = ()) -> list[dict]:
    """Una DISCREPANCIA por grupo de guías correlativas (±3 folios, mismo
    tracto) cuyos transportes difieren en un dígito, o cuyas fechas se
    contradicen, y donde al menos una de las dos lecturas de cada
    contradicción no la respaldó una persona.

    P-036 fase 2 (482263/482264): la discrepancia es UNA pregunta sobre
    VARIAS guías -- no se asume cuál tiene el error. Antes se publicaba una
    tarjeta por guía no respaldada (dos tarjetas para una sola pregunta) y
    su botón «Corregir» apuntaba siempre a la guía de la tarjeta. Ahora el
    aviso nombra todas las guías involucradas (``documentos``) y la tarjeta
    se ancla en la de menor folio, de modo que su identidad no cambia al
    confirmar una de las lecturas. Si ambas lecturas de cada contradicción
    están respaldadas por una persona, no hay aviso."""
    from atlas_core.numero_transporte import es_canonico

    aplicaciones = list(aplicaciones)
    por_equipo: dict[str, list[Mapping[str, object]]] = defaultdict(list)
    for fila in filas:
        if documento_vigente(fila) and _clave_equipo(fila):
            por_equipo[_clave_equipo(fila)].append(fila)
    avisos: list[dict] = []

    for grupo in por_equipo.values():
        grupo.sort(key=lambda f: (int(_texto(f, "numero_guia")), _texto(f, "archivo")))
        for campo, motivo in (("numero_transporte", MOTIVO_TRANSPORTE_UN_DIGITO), ("fecha", MOTIVO_FECHA_CORRELATIVA)):
            respaldo = {_texto(f, "archivo"): respaldado_por_persona(
                aplicaciones, _texto(f, "archivo"), campo, _texto(f, campo)) for f in grupo}
            padre = {_texto(f, "archivo"): _texto(f, "archivo") for f in grupo}

            def raiz(x: str) -> str:
                while padre[x] != x:
                    padre[x] = padre[padre[x]]
                    x = padre[x]
                return x

            contradicciones: list[tuple[str, str]] = []
            for i, a in enumerate(grupo):
                for b in grupo[i + 1:]:
                    if int(_texto(b, "numero_guia")) - int(_texto(a, "numero_guia")) > DISTANCIA_FOLIO_CORRELATIVO:
                        break
                    if campo == "numero_transporte":
                        ta, tb = _texto(a, campo), _texto(b, campo)
                        contradice = (es_canonico(ta) and es_canonico(tb) and len(ta) == len(tb)
                                      and sum(x != y for x, y in zip(ta, tb)) == 1)
                    else:
                        fa, fb = _fecha(_texto(a, campo)), _fecha(_texto(b, campo))
                        contradice = bool(fa and fb and fa != fb)
                    aa, ab = _texto(a, "archivo"), _texto(b, "archivo")
                    if not contradice or (respaldo[aa] and respaldo[ab]):
                        continue
                    contradicciones.append((aa, ab))
                    padre[raiz(aa)] = raiz(ab)
            if not contradicciones:
                continue
            componentes: dict[str, list[Mapping[str, object]]] = defaultdict(list)
            involucrados = {x for par in contradicciones for x in par}
            for fila in grupo:
                if _texto(fila, "archivo") in involucrados:
                    componentes[raiz(_texto(fila, "archivo"))].append(fila)
            for miembros in componentes.values():
                titular = miembros[0]
                documentos = [{
                    "archivo": _texto(f, "archivo"), "numero_guia": _texto(f, "numero_guia"),
                    "numero_transporte": _texto(f, "numero_transporte"), "fecha": _texto(f, "fecha"),
                    "valor": _texto(f, campo), "respaldada_por_persona": respaldo[_texto(f, "archivo")],
                } for f in miembros]
                archivos = {d["archivo"] for d in documentos}
                avisos.append({
                    "archivo": _texto(titular, "archivo"), "numero_guia": _texto(titular, "numero_guia"),
                    "numero_transporte": _texto(titular, "numero_transporte"), "campo": campo,
                    "valor": _texto(titular, campo), "motivo": motivo, "documentos": documentos,
                    "correlativas": [{k: d[k] for k in ("archivo", "numero_guia", "valor", "respaldada_por_persona")}
                                     for d in documentos[1:]],
                    "contradicciones": [
                        {"guias": sorted((next(d["numero_guia"] for d in documentos if d["archivo"] == x)
                                          for x in par), key=int)}
                        for par in contradicciones if set(par) <= archivos],
                })
    return avisos


# ------------------------------------------------------------- tarjetas


def detectar_tarjetas(filas: Iterable[Mapping[str, object]], *, aplicaciones: Iterable[Mapping[str, object]] = (),
                      raiz: str | Path | None = None, hoy: date | None = None,
                      archivos: Iterable[str] | None = None) -> list[dict[str, object]]:
    """Tarjetas TRANSPORTE_INVALIDO y LECTURA_INCONSISTENTE (sólo para
    ``archivos`` si se indica). No escribe nada."""
    from collections import Counter
    from atlas_core.decisiones_pendientes import crear_decision
    from atlas_core.sugerencias_transporte import candidatos_viaje

    filas = list(filas)
    aplicaciones = list(aplicaciones)
    hoy = hoy or datetime.now(timezone.utc).date()
    repetidos = Counter(_texto(f, "archivo") for f in filas)
    objetivo = None if archivos is None else set(archivos)
    decisiones: list[dict[str, object]] = []
    for fila in filas:
        archivo = _texto(fila, "archivo")
        if repetidos[archivo] != 1 or (objetivo is not None and archivo not in objetivo):
            continue
        aviso = aviso_transporte(fila)
        if aviso is None:
            continue
        guia, transporte = _texto(fila, "numero_guia"), _texto(fila, "numero_transporte")
        contexto = {
            "lectura_ocr": {"numero_transporte": aviso["lectura_ocr"]},
            "texto_ocr_junto_a_etiquetas": lectura_ocr_documento(raiz, archivo),
            "candidatos_viaje": candidatos_viaje(fila, filas, lectura_ocr=aviso["lectura_ocr"]),
            "guia_historica": _es_historica(fila, hoy),
            "fecha_documento": _texto(fila, "fecha"),
            "chofer_leido": _texto(fila, "chofer"), "patente_leida": _texto(fila, "patente_tracto"),
            "cliente_leido": _texto(fila, "cliente"),
            # P-036 fase 2: transporte no impreso, pendiente de información
            # externa por decisión de una persona (no cambia la identidad).
            "espera_informacion_externa": espera_informacion_externa(aplicaciones, archivo),
            "transporte_no_impreso": aviso["motivo"] in (MOTIVO_TRANSPORTE_SIN_ETIQUETA, MOTIVO_TRANSPORTE_NO_LEIDO),
        }
        if aviso["motivo"] == MOTIVO_TRANSPORTE_INCOMPLETO:
            # Misma identidad de tarjeta que P-028 (480728): no reaparece como nueva.
            evidencias = [{"tipo": "TRANSPORTE_LEIDO_NO_VALIDO", "valor": aviso["valor_documental"]}]
        else:
            evidencias = [{"tipo": "DOCUMENTO_ORIGINAL", "archivo": archivo}]
            if aviso["lectura_ocr"]:
                evidencias.append({"tipo": "LECTURA_OCR_DESCARTADA", "valor": aviso["lectura_ocr"]})
        decisiones.append(crear_decision(
            tipo=TIPO_TRANSPORTE, entidad="DOCUMENTO", archivo=archivo, numero_guia=guia,
            numero_transporte=transporte, campo="numero_transporte",
            valor_documental=aviso["valor_documental"], valor_normalizado="", identidad_resuelta=None,
            candidatos=[], motivos=[aviso["motivo"]], evidencias=evidencias, acciones_permitidas=_ACCIONES,
            contexto=contexto))
    for aviso in inconsistencias_correlativas(filas, aplicaciones):
        if objetivo is not None and not any(d["archivo"] in objetivo for d in aviso["documentos"]):
            continue
        correlativas = sorted(aviso["correlativas"], key=lambda c: c["numero_guia"])
        if any(repetidos[d["archivo"]] != 1 for d in aviso["documentos"]):
            continue
        decisiones.append(crear_decision(
            tipo=TIPO_INCONSISTENCIA, entidad="DOCUMENTO", archivo=aviso["archivo"],
            numero_guia=aviso["numero_guia"], numero_transporte=aviso["numero_transporte"],
            campo=aviso["campo"], valor_documental=aviso["valor"], valor_normalizado="", identidad_resuelta=None,
            candidatos=[{"numero_guia": c["numero_guia"], "valor": c["valor"]} for c in correlativas],
            motivos=[aviso["motivo"]],
            evidencias=[{"tipo": "GUIA_CORRELATIVA", "numero_guia": c["numero_guia"], "valor": c["valor"]}
                        for c in correlativas],
            acciones_permitidas=_ACCIONES, contexto={
                "correlativas": correlativas,
                # P-036 fase 2: TODAS las guías de la discrepancia (también la
                # de la tarjeta), para ver cada original y corregir cualquiera.
                "documentos_involucrados": aviso["documentos"],
                "contradicciones": aviso["contradicciones"],
                "guias_sin_respaldo": [d["numero_guia"] for d in aviso["documentos"]
                                       if not d["respaldada_por_persona"]],
            }))
    return decisiones


def _leer_ledger(ruta_dataset: Path) -> list[dict]:
    try:
        ledger = json.loads((Path(ruta_dataset).parent / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [a for a in (ledger.get("aplicaciones") or []) if isinstance(a, dict)] if isinstance(ledger, dict) else []


_CACHE_FILAS: dict[str, tuple[tuple[int, int], list[dict[str, str]]]] = {}


def leer_filas_completas(ruta_dataset: Path) -> list[dict[str, str]]:
    """Todas las filas del dataset (sin alcance), memorizadas por mtime/tamaño."""
    from atlas_core.revalidacion_documental import _leer_filas

    ruta = Path(ruta_dataset)
    estado = ruta.stat()
    firma = (estado.st_mtime_ns, estado.st_size)
    previo = _CACHE_FILAS.get(str(ruta))
    if previo and previo[0] == firma:
        return [dict(f) for f in previo[1]]
    filas = _leer_filas(ruta, completas=True)
    _CACHE_FILAS[str(ruta)] = (firma, filas)
    return [dict(f) for f in filas]


def deduplicar(decisiones: Iterable[Mapping[str, object]]) -> list[dict[str, object]]:
    """Una sola tarjeta por ``decision_id`` para los tipos de visibilidad."""
    salida, vistos = [], set()
    for decision in decisiones:
        if decision.get("tipo") in TIPOS_VISIBILIDAD:
            clave = decision.get("decision_id")
            if clave in vistos:
                continue
            vistos.add(clave)
        salida.append(decision)
    return salida


def guias_de_tarjeta(decision: Mapping[str, object]) -> set[str]:
    """Guía de la tarjeta más las involucradas en su discrepancia."""
    guias = {str((decision.get("documento") or {}).get("numero_guia") or "").strip()}
    for documento in ((decision.get("contexto") or {}).get("documentos_involucrados") or []):
        if isinstance(documento, Mapping):
            guias.add(str(documento.get("numero_guia") or "").strip())
    guias.discard("")
    return guias


def ampliar_alcance(guias: Iterable[str], decisiones: Iterable[Mapping[str, object]]):
    """``guias`` más las demás guías de toda discrepancia que toque alguna."""
    alcance = {str(g).strip() for g in guias}
    for decision in decisiones:
        if decision.get("tipo") == TIPO_INCONSISTENCIA:
            involucradas = guias_de_tarjeta(decision)
            if involucradas & alcance:
                alcance |= involucradas
    return type(guias)(alcance) if isinstance(guias, (set, frozenset)) else alcance


def completar_regeneracion(resultado: list[dict[str, object]], *, ruta_dataset: Path,
                           guias: Iterable[str] | None, archivos_excluidos: Iterable[str] = (),
                           ajenas: Iterable[Mapping[str, object]] = ()) -> list[dict[str, object]]:
    """Paso de ``regenerar_decisiones_persistidas``: reconstruye desde el
    dataset las tarjetas de transporte y de lectura inconsistente de las
    guías en alcance (todas si no hay alcance), y retira las que ya no
    corresponden. Fuera de alcance no toca nada."""
    try:
        filas = leer_filas_completas(Path(ruta_dataset))
    except (OSError, ValueError) as error:
        logger.warning("Visibilidad de guías: dataset ilegible (%s); se conservan las tarjetas.", error)
        return resultado
    excluidos = set(archivos_excluidos or ())
    alcance = None if guias is None else {str(g).strip() for g in guias}
    tipos = {TIPO_TRANSPORTE, TIPO_INCONSISTENCIA}

    guias_de = guias_de_tarjeta
    if alcance is not None:
        # P-036 fase 2: una discrepancia está en alcance si lo está CUALQUIERA
        # de sus guías (corregir 482264 debe retirar la tarjeta anclada en 482263).
        alcance = ampliar_alcance(alcance, resultado)

    def en_alcance(numero_guia: str) -> bool:
        return alcance is None or numero_guia in alcance

    archivos = {_texto(f, "archivo") for f in filas
                if _texto(f, "archivo") not in excluidos and en_alcance(_texto(f, "numero_guia"))}
    conservadas = [d for d in resultado if not (
        d.get("tipo") in tipos and any(en_alcance(g) for g in guias_de(d)))]
    nuevas = detectar_tarjetas(filas, aplicaciones=_leer_ledger(Path(ruta_dataset)),
                               raiz=Path(ruta_dataset).parent.parent.parent, archivos=archivos)
    ids_ajenas = {d.get("decision_id") for d in ajenas}
    return deduplicar([*conservadas, *[d for d in nuevas if d.get("decision_id") not in ids_ajenas]])


# --------------------------------------------------------------- invariante


def documentos_sin_representacion(filas: Iterable[Mapping[str, object]],
                                  decisiones: Iterable[Mapping[str, object]],
                                  excluidos: Iterable[str] = ()) -> list[dict[str, str]]:
    """Filas que requieren revisión y que ninguna pantalla muestra ni deja
    corregir: ni están en un viaje (transporte utilizable) ni tienen una
    tarjeta pendiente. Debe ser siempre vacío (requisito 9). ``excluidos``:
    documentos retirados por una decisión registrada (en investigación o
    excluidos de la operación, ``investigacion_documental``), que siguen
    visibles en ese registro y se reincorporan desde B1."""
    from atlas_core.gestor_viajes import transporte_valido

    con_tarjeta = {str((d.get("documento") or {}).get("archivo") or "").strip()
                   for d in decisiones if str(d.get("estado") or "PENDIENTE") == "PENDIENTE"}
    retirados = set(excluidos or ())
    huerfanas = []
    for fila in filas:
        estado = _texto(fila, "estado_procesamiento")
        if estado == "SUPERADO" or not _texto(fila, "archivo"):
            continue
        requiere = (estado != "OK" or "REQUIERE_REVISION" in (_texto(fila, "estado_documental"),
                                                               _texto(fila, "estado_operacional"))
                    or not transporte_valido(_texto(fila, "numero_transporte")))
        if not requiere:
            continue
        en_viaje = estado == "OK" and transporte_valido(_texto(fila, "numero_transporte"))
        if en_viaje or _texto(fila, "archivo") in con_tarjeta or _texto(fila, "archivo") in retirados:
            continue
        huerfanas.append({"archivo": _texto(fila, "archivo"), "numero_guia": _texto(fila, "numero_guia"),
                          "numero_transporte": _texto(fila, "numero_transporte"), "estado_procesamiento": estado})
    return huerfanas


# ------------------------------------------------------------ publicación


def reconciliar_bandeja(*, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc)) -> dict[str, object]:
    """Red de seguridad SIN alcance (como P-026): bajo el lock de la bandeja,
    toda guía invisible recibe su tarjeta (sin lectura, transporte o lectura
    inconsistente) y se retiran las que ya no corresponden. Sin OCR ni red;
    sólo reescribe la bandeja si algo cambió."""
    from atlas_core import documentos_sin_lectura as dsl
    from atlas_core.almacenamiento_portable import bloqueo_sesion
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES, _generar_artefacto_sin_lock,
    )
    from atlas_core.investigacion_documental import archivos_en_investigacion

    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO
    try:
        filas = leer_filas_completas(dataset)
    except (OSError, ValueError):
        return {"cambio": False, "motivo": "SIN_DATASET"}
    try:
        excluidos = set(archivos_en_investigacion(raiz))
    except Exception:  # noqa: BLE001 -- sin registro legible no se excluye nada
        excluidos = set()
    vigentes_filas = [f for f in filas if _texto(f, "archivo") not in excluidos]
    candidatas = dsl.detectar_decisiones(vigentes_filas) + detectar_tarjetas(
        vigentes_filas, aplicaciones=_leer_ledger(dataset), raiz=raiz)
    ids = {d["decision_id"] for d in candidatas}
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            pendientes = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
        except (OSError, ValueError):
            pendientes = []
        vigentes = [d for d in pendientes if d.get("tipo") not in TIPOS_VISIBILIDAD or d.get("decision_id") in ids
                    or str((d.get("documento") or {}).get("archivo") or "") in excluidos]
        presentes = {d.get("decision_id") for d in vigentes}
        nuevas = [d for d in candidatas if d["decision_id"] not in presentes]
        # El contexto (candidatos, lectura OCR) se refresca aunque la tarjeta siga.
        por_id = {d["decision_id"]: d for d in candidatas}
        refrescadas = [({**d, "contexto": por_id[d["decision_id"]]["contexto"]}
                        if d.get("decision_id") in por_id and d.get("contexto") != por_id[d["decision_id"]]["contexto"]
                        else d) for d in vigentes]
        cambio = bool(nuevas) or len(vigentes) != len(pendientes) or refrescadas != vigentes
        if not cambio:
            return {"cambio": False, "tarjetas": len(candidatas)}
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=raiz / "catalogos_privados",
            decisiones=deduplicar([*refrescadas, *nuevas]), ruta_salida=artefacto_ruta, reloj=reloj)
    return {"cambio": True, "tarjetas": len(candidatas), "agregadas": [d["decision_id"] for d in nuevas],
            "retiradas": len(pendientes) - len(vigentes), "decisiones_publicadas": len(bandeja["decisiones"])}


def reconciliar_bandeja_segura(*, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc)) -> dict:
    """``reconciliar_bandeja`` para el cierre de un ingreso: si la bandeja
    está ocupada o algo falla, se registra y el ingreso sigue (la próxima
    reconciliación publica las tarjetas)."""
    try:
        return reconciliar_bandeja(raiz_atlas=raiz_atlas, reloj=reloj)
    except Exception as error:  # noqa: BLE001 -- nunca invalida un ingreso ya guardado
        logger.warning("Visibilidad de guías: no se pudo publicar ahora (%s); queda para la próxima "
                       "reconciliación.", error)
        return {"cambio": False, "motivo": f"{type(error).__name__}: {error}"[:300]}
