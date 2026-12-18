"""P-026 (guía 493836) -- ningún documento que Atlas no pudo leer desaparece
en silencio.

Un documento queda "sin lectura" cuando el procesamiento falló (fila
`estado_procesamiento=ERROR`, sin folio ni campos) o cuando se leyó sin folio
(`GUIA_AUSENTE`). Ninguno de los dos puede buscarse por guía en B1, así que:

- `normalizar_estados_sin_lectura`: una fila ERROR nunca queda "OK" por un
  recálculo desde sus motivos (no tiene ninguno).
- Revisión publica una tarjeta `DOCUMENTO_SIN_LECTURA` por documento,
  identificada por su archivo, con el error y el original como evidencia.
- La acción `DOCUMENTO_IDENTIFICAR_SIN_LECTURA` (B1, confirmación humana, sin
  OCR) recibe el folio que una persona lee en el original:
  * si ese folio ya está vigente en otro documento (caso 493836: la guía
    entró después por Mobile), la fila ERROR pasa a SUPERADO: no se borra,
    conserva su error y su original, y deja de figurar como pendiente;
  * si el folio está libre, la fila toma ese folio y queda en revisión con
    `DOCUMENTO_NO_PROCESADO` hasta completar sus datos con la ficha B1.

Nunca se inventa un valor ni se elimina evidencia.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

TIPO_DECISION = "DOCUMENTO_SIN_LECTURA"
MOTIVO_NO_PROCESADO = "DOCUMENTO_NO_PROCESADO"
MOTIVO_SIN_FOLIO = "GUIA_AUSENTE"
ESTADO_ERROR = "ERROR"
ESTADO_SUPERADO = "SUPERADO"
ACCIONES_PERMITIDAS = ("POSPONER",)
ACCION = "DOCUMENTO_IDENTIFICAR_SIN_LECTURA"
MODO_SUPERAR = "SUPERAR"
MODO_IDENTIFICAR = "IDENTIFICAR"
_FOLIO = re.compile(r"^[1-9][0-9]{5}$")


class ErrorDocumentoSinLectura(ValueError):
    pass


def _texto(fila: Mapping[str, object], campo: str) -> str:
    return str(fila.get(campo, "") or "").strip()


def _motivos(fila: Mapping[str, object]) -> list[str]:
    return [m.strip() for m in _texto(fila, "motivos_revision_documento").split("|") if m.strip()]


def normalizar_estados_sin_lectura(filas: Iterable[dict[str, str]]) -> None:
    """Una fila ERROR siempre queda en revisión (en su lugar, sin otro cambio)."""
    for fila in filas:
        if _texto(fila, "estado_procesamiento") == ESTADO_ERROR:
            fila["indicador_revision"] = "REVISAR"
            fila["estado_documental"] = "REQUIERE_REVISION"
            fila["estado_operacional"] = "REQUIERE_REVISION"


_FOLIOS_AUSENTES = frozenset({"", "NO ENCONTRADO", "REVISAR", "ILEGIBLE", "NO_ENCONTRADO", "SIN FOLIO"})


def motivo_sin_lectura(fila: Mapping[str, object]) -> str | None:
    """Motivo de la tarjeta para esta fila, o None si no la necesita."""
    estado = _texto(fila, "estado_procesamiento")
    if not _texto(fila, "archivo") or estado == ESTADO_SUPERADO:
        return None
    if estado == ESTADO_ERROR:
        return MOTIVO_NO_PROCESADO
    if estado != "OK":
        return None
    # Sin folio = el OCR no entregó ninguno (marcadores de ausencia). Un folio
    # con forma inesperada no es «sin lectura»: lo revisan sus propias reglas.
    if _texto(fila, "numero_guia").upper() in _FOLIOS_AUSENTES:
        return MOTIVO_SIN_FOLIO
    if MOTIVO_NO_PROCESADO in _motivos(fila):
        return MOTIVO_NO_PROCESADO  # identificado por una persona; faltan sus datos
    return None


def detectar_decisiones(filas: Iterable[Mapping[str, str]]) -> list[dict[str, object]]:
    """Una tarjeta por documento sin lectura. Nunca propone un valor."""
    from atlas_core.decisiones_pendientes import crear_decision

    decisiones = []
    for fila in filas:
        motivo = motivo_sin_lectura(fila)
        if motivo is None:
            continue
        archivo = _texto(fila, "archivo")
        evidencias: list[dict[str, object]] = [{"tipo": "DOCUMENTO_ORIGINAL", "archivo": archivo}]
        error = _texto(fila, "error")
        if error:
            evidencias.append({"tipo": "ERROR_PROCESAMIENTO", "valor": error[:500]})
        decisiones.append(crear_decision(
            tipo=TIPO_DECISION, entidad="DOCUMENTO", archivo=archivo,
            numero_guia=str(fila.get("numero_guia", "") or ""),
            numero_transporte=str(fila.get("numero_transporte", "") or ""),
            campo="numero_guia", valor_documental=str(fila.get("numero_guia", "") or ""), valor_normalizado="",
            identidad_resuelta=None, candidatos=(), motivos=(motivo,), evidencias=tuple(evidencias),
            acciones_permitidas=ACCIONES_PERMITIDAS,
        ))
    return decisiones


def detectar_decisiones_dataset(dataset: Path, *, archivos_excluidos=()) -> list[dict[str, object]]:
    """`detectar_decisiones` sobre el dataset en disco (vacío si no se lee)."""
    from atlas_core.revalidacion_documental import _leer_filas
    try:
        filas = _leer_filas(Path(dataset))
    except (OSError, ValueError):
        return []
    excluidos = set(archivos_excluidos or ())
    return detectar_decisiones(f for f in filas if _texto(f, "archivo") not in excluidos)


def reconciliar_decisiones(
    *, raiz_atlas: str | Path, reloj=lambda: datetime.now(timezone.utc),
    cache_memoizacion: dict | None = None,
) -> dict[str, object]:
    """Publica y retira sólo las tarjetas `DOCUMENTO_SIN_LECTURA`, sin
    depender del alcance por guía (estos documentos no tienen folio). Sin
    OCR ni red; sólo (re)escribe la bandeja si algo cambió."""
    from atlas_core.decisiones_pendientes import (
        NOMBRE_ARTEFACTO, NOMBRE_LOCK_DECISIONES_PENDIENTES, _generar_artefacto_sin_lock,
        regenerar_decisiones_persistidas,
    )
    from atlas_core.almacenamiento_portable import bloqueo_sesion
    from atlas_core.revalidacion_documental import _leer_filas

    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    artefacto_ruta = actual / NOMBRE_ARTEFACTO
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return {"decisiones_candidatas": 0, "motivo": "SIN_DATASET"}
    candidatas = detectar_decisiones(filas)
    ids_candidatas = {d["decision_id"] for d in candidatas}
    with bloqueo_sesion(artefacto_ruta.parent, NOMBRE_LOCK_DECISIONES_PENDIENTES):
        try:
            pendientes_actuales = json.loads(artefacto_ruta.read_text(encoding="utf-8")).get("decisiones", [])
        except (OSError, json.JSONDecodeError):
            pendientes_actuales = []
        vigentes = [d for d in pendientes_actuales
                    if d.get("tipo") != TIPO_DECISION or d.get("decision_id") in ids_candidatas]
        ids_vigentes = {d.get("decision_id") for d in vigentes}
        nuevas = [d for d in candidatas if d["decision_id"] not in ids_vigentes]
        if not nuevas and len(vigentes) == len(pendientes_actuales):
            return {"decisiones_candidatas": len(candidatas), "cambio": False}
        regeneradas = regenerar_decisiones_persistidas(
            decisiones=[*vigentes, *nuevas], carpeta_catalogos=raiz / "catalogos_privados",
            ruta_dataset=dataset, cache_memoizacion=cache_memoizacion,
        )
        # Una tarjeta de este tipo se identifica por archivo; si la
        # regeneración genérica no la reconoce, se conserva igual.
        ids_regeneradas = {d.get("decision_id") for d in regeneradas}
        regeneradas += [d for d in [*vigentes, *nuevas]
                        if d.get("tipo") == TIPO_DECISION and d.get("decision_id") not in ids_regeneradas]
        bandeja = _generar_artefacto_sin_lock(
            ruta_dataset=dataset, carpeta_catalogos=raiz / "catalogos_privados",
            decisiones=regeneradas, ruta_salida=artefacto_ruta, reloj=reloj,
        )
    return {"decisiones_candidatas": len(candidatas), "cambio": True,
            "decisiones_publicadas": len(bandeja["decisiones"])}


def planificar_identificacion(filas: list[Mapping[str, str]], *, archivo: str, folio: str) -> dict[str, object]:
    """Qué hará `DOCUMENTO_IDENTIFICAR_SIN_LECTURA`: {modo, fila, valores, vigente}."""
    folio = str(folio).strip()
    if not _FOLIO.fullmatch(folio):
        raise ErrorDocumentoSinLectura("el folio debe tener 6 dígitos")
    objetivo = [f for f in filas if _texto(f, "archivo") == archivo]
    if len(objetivo) != 1:
        raise ErrorDocumentoSinLectura(f"el documento {archivo} no es único en el dataset ({len(objetivo)})")
    fila = objetivo[0]
    if _texto(fila, "estado_procesamiento") != ESTADO_ERROR:
        raise ErrorDocumentoSinLectura(
            "sólo se identifican así documentos que no se pudieron leer (ERROR); un folio ausente se corrige "
            "con «el folio es N»")
    otros = [f for f in filas if f is not fila and _texto(f, "numero_guia") == folio]
    vigentes = [f for f in otros if _texto(f, "estado_procesamiento") == "OK"]
    if len(otros) > 1 or (otros and not vigentes):
        raise ErrorDocumentoSinLectura(f"el folio {folio} no identifica un único documento vigente")
    error = _texto(fila, "error")
    if vigentes:
        vigente = vigentes[0]
        valores = {
            "estado_procesamiento": ESTADO_SUPERADO,
            "error": f"SUPERADO_POR {_texto(vigente, 'archivo')} (guía {folio}); antes: {error}"[:2000],
            "indicador_revision": "OK", "estado_documental": ESTADO_SUPERADO, "estado_operacional": ESTADO_SUPERADO,
        }
        return {"modo": MODO_SUPERAR, "fila": dict(fila), "valores": valores, "vigente": dict(vigente)}
    valores = {
        "numero_guia": folio, "estado_procesamiento": "OK", "motivos_revision_documento": MOTIVO_NO_PROCESADO,
        "indicador_revision": "REVISAR", "estado_documental": "REQUIERE_REVISION",
        "estado_operacional": "REQUIERE_REVISION",
    }
    return {"modo": MODO_IDENTIFICAR, "fila": dict(fila), "valores": valores, "vigente": None}


def aplicar_en_dataset(dataset: Path, *, archivo: str, fila_base: Mapping[str, str], valores: Mapping[str, str],
                       modo: str, folio: str) -> None:
    """Escribe sólo `valores` en la fila `archivo`, bajo el lock del dataset,
    si la fila y el folio siguen como en la vista previa."""
    from atlas_core.almacenamiento_portable import bloqueo_sesion
    from atlas_core.recuperacion_numero_guia import NOMBRE_LOCK_DATASET
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas

    with bloqueo_sesion(dataset.parent, NOMBRE_LOCK_DATASET):
        filas = _leer_filas(dataset)
        objetivo = [f for f in filas if _texto(f, "archivo") == archivo]
        if len(objetivo) != 1 or dict(objetivo[0]) != dict(fila_base):
            raise ErrorDocumentoSinLectura("el documento cambió desde la vista previa; no se escribe")
        plan = planificar_identificacion(filas, archivo=archivo, folio=folio)
        if plan["modo"] != modo:
            raise ErrorDocumentoSinLectura("el folio cambió de dueño desde la vista previa; no se escribe")
        objetivo[0].update(valores)
        _escribir_filas_completas(dataset, filas)
