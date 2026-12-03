"""Aplicación transaccional y auditable de decisiones R3.3/R3.4 (obras y destinos)."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from atlas_core.alcance_revalidacion import alcance_decision_persistida, guias_en_alcance

from atlas_core.investigacion_documental import decision_en_investigacion
from atlas_core.almacenamiento_portable import bloqueo_sesion, escribir_json_atomico
from atlas_core.catalogo_clientes import (
    CatalogoClientes, ClienteDuplicadoError, ClienteNoEncontradoError, ErrorCatalogoClientes,
    EstadoBusquedaCliente, EstadoCalidadCliente, normalizar_nombre_cliente, normalizar_rut_cliente,
)
from atlas_core.catalogo_destinos import (
    CatalogoDestinos, DestinoDuplicadoError, ErrorCatalogoDestinos, EstadoBusquedaDestino, EstadoCalidadDestino,
)
from atlas_core.catalogo_obras_destinos import (
    CatalogoObrasDestinos, ErrorCatalogoObrasDestinos, EstadoVigencia,
    Evidencia, ResultadoEvidencia, TipoEvidencia,
)
from atlas_core.catalogo_plantas import CatalogoPlantas, ErrorCatalogoPlantas
from atlas_core.catalogo_vehiculos import (
    ErrorCatalogoVehiculos, TipoVehiculo, cargar_catalogo_vehiculos,
    confirmar_vehiculo, normalizar_patente_vehiculo,
)
from atlas_core.decisiones_pendientes import (
    _decisiones_obra_para_cliente, actualizar_contrato_vehiculos_persistidos,
    decision_destino_para_obra_registrada, generar_artefacto,
    regenerar_decisiones_persistidas, rut_documental_de_decision_cliente,
)
from atlas_core.evidencia_entidades import AlmacenEvidenciaEntidades
from atlas_core.incidencias_documentales import (
    AlmacenIncidenciasDocumentales, EstadoIncidencia,
    TIPO_CAMPO_DOCUMENTAL_INCORRECTO, TIPO_IDENTIDAD_CLIENTE_INCONSISTENTE,
    TIPO_OBRA_DOCUMENTAL_INCONSISTENTE, TIPO_PATENTE_DOCUMENTAL_INCORRECTA,
)
from atlas_core.catalogos import buscar_chofer_por_rut, cargar_catalogo_json, normalizar_rut, registrar_alias_seguro
from atlas_core.validadores import EstadoValidacion, validar_rut_chileno
from atlas_core.procesamiento_masivo import MOTIVOS_NO_BLOQUEANTES
from atlas_core.rutas.modelos import EstadoRuta

# Bloque CONSISTENCIA OPERACIONAL -- único uso: dejar diagnóstico
# explícito cuando el revert de campos propios del dataset (ver
# `_revertir_dataset_por_campos`) se abstiene porque otra operación ya
# avanzó la fila -- `aplicar_decision_obra` relanza la excepción original
# de todos modos (esto nunca la enmascara), pero sin esto no quedaría
# ningún rastro de que el revert del dataset específicamente se saltó.
_LOGGER = logging.getLogger(__name__)

# Bloque ORIGEN D1: fuente de origen que representa una confirmación humana
# explícita para UN documento/viaje -- máxima precedencia posible (ver
# `atlas_core.gestor_viajes._JERARQUIA_FUENTE_ORIGEN`). Se define aquí (no
# sólo en gestor_viajes) porque es este módulo el que la escribe.
FUENTE_ORIGEN_CONFIRMACION_HUMANA = "CONFIRMACION_HUMANA"

ACCIONES = frozenset({
    "REGISTRAR", "NO_REGISTRAR", "CONFIRMAR", "NO_CONFIRMAR", "POSPONER",
    "CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA", "NO_PUEDO_DETERMINAR",
    # Bloque VEHÍCULO D1: patrón documental->canónico para vehículos --
    # reutiliza REGISTRAR/NO_REGISTRAR/POSPONER ya existentes (una patente
    # sin ninguna sugerencia se sigue tratando exactamente igual que
    # antes); estas dos son nuevas, análogas a CONFIRMAR_PLANTA/
    # SELECCIONAR_OTRA_PLANTA pero para vehículos.
    "USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE",
    # MOTOR DE EVIDENCIA FASE 3: primera aplicación real para
    # CLIENTE_DESCONOCIDO/ALIAS_CANDIDATO -- hasta este bloque ninguna de
    # las dos tenía backend, sólo UX preparatoria (ver
    # ACCIONES_POR_TIPO/rama final `else` más abajo). REGISTRAR/
    # NO_REGISTRAR/POSPONER se reutilizan tal cual para CLIENTE_DESCONOCIDO
    # (mismo patrón que OBRA_DESCONOCIDA); CONFIRMAR_ALIAS/RECHAZAR son
    # nuevas.
    "CONFIRMAR_ALIAS", "RECHAZAR",
    # Bloque R6 A/B/E: única acción nueva de DESTINO_NO_RESUELTO -- las
    # otras dos (NO_PUEDO_DETERMINAR/POSPONER) ya existen arriba.
    "REGISTRAR_DIRECCION",
    # Bloque R9: única acción nueva de CLIENTE_AUSENTE.
    "REGISTRAR_CLIENTE_MANUAL",
    # PESO_VIAJE_IMPLAUSIBLE: peso real escrito por un humano.
    "CORREGIR_PESO",
})
LEDGER = "decisiones_aplicadas.json"

_TIPOS_IDENTIDAD_CLIENTE = frozenset({
    "CLIENTE_AUSENTE", "CLIENTE_DESCONOCIDO", "CLIENTE_CANDIDATO", "ALIAS_CANDIDATO",
})


def _codigo_cliente_vigente(dataset: Path, archivo: str) -> str:
    """Bloque P0 CÓDIGO CLIENTE -- `codigo_cliente` de la fila VIGENTE de
    `archivo` en el dataset (nunca `cod_destinatario`: columna y semántica
    distintas, ver `codigo_cliente_destinatario.py`). Import diferido de
    `_leer_filas` -- `revalidacion_documental` ya importa este módulo a
    nivel de módulo, así que el import inverso a nivel de módulo crearía
    un ciclo (mismo patrón ya usado en este archivo para
    `revalidar_chofer_sin_corroborar_por_catalogo_sin_ocr`)."""
    if not archivo:
        return ""
    from atlas_core.revalidacion_documental import _leer_filas
    try:
        filas = _leer_filas(dataset)
    except (OSError, ValueError):
        return ""
    for fila in filas:
        if str(fila.get("archivo", "")).strip() == archivo:
            valor = str(fila.get("codigo_cliente", "")).strip()
            return valor if valor not in {"", "No encontrado", "REVISAR", "Ilegible"} else ""
    return ""


def _confirma_discrepancia_documental(aplicacion: dict[str, object]) -> bool:
    """Sólo una confirmación documental explícita acusa a la guía.

    Elegir un canónico resuelve operación, pero no demuestra qué imprimió la
    guía. Los ledgers previos sin esta marca siguen auditables, no confirmados.
    """
    return bool(aplicacion.get("discrepancia_documental_confirmada"))


def _emitir_incidencia_documental_confirmada(
    *, aplicacion: dict[str, object], ruta_incidencias: Path, reloj,
) -> object | None:
    """Emite sólo discrepancias documentales explícitamente confirmadas.

    La marca no se deriva de OCR, similitud, catálogo ni historial: debe ser
    puesta por la rama que recibió la confirmación humana. Así una corrección
    de lectura/foto nunca se convierte accidentalmente en Incidencia.
    """
    if not _confirma_discrepancia_documental(aplicacion):
        return None
    if str(aplicacion.get("actor", "")) == "ATLAS_AUTOMATICO":
        return None
    documental = str(aplicacion.get("valor_documental") or "").strip()
    canonico = str(aplicacion.get("valor_canonico") or aplicacion.get("patente_canonica") or "").strip()
    campo = str(aplicacion.get("campo") or "").strip()
    documento = aplicacion.get("documento") or {}
    if not documental or not canonico or not campo or documental == canonico:
        return None
    tipo = {
        "patente_tracto": TIPO_PATENTE_DOCUMENTAL_INCORRECTA,
        "patente_rampla": TIPO_PATENTE_DOCUMENTAL_INCORRECTA,
        "cliente": TIPO_IDENTIDAD_CLIENTE_INCONSISTENTE,
        "obra_destino": TIPO_OBRA_DOCUMENTAL_INCONSISTENTE,
    }.get(campo, TIPO_CAMPO_DOCUMENTAL_INCORRECTO)
    try:
        return AlmacenIncidenciasDocumentales(ruta_incidencias).registrar(
            contexto=str(aplicacion.get("contexto_incidencia") or canonico),
            numero_guia=str(documento.get("numero_guia") or ""),
            numero_transporte=str(documento.get("numero_transporte") or ""),
            campo=campo, valor_documental=documental, valor_canonico=canonico,
            tipo_incidencia=tipo,
            evidencia=(
                "DISCREPANCIA_DOCUMENTAL_CONFIRMADA_POR_HUMANO",
                f"DECISION:{aplicacion.get('decision_id', '')}",
                f"ACCION:{aplicacion.get('accion', '')}",
            ),
            fecha=reloj(), estado=EstadoIncidencia.CONFIRMADA,
            fuente_resolucion="DECISION_HUMANA_DISCREPANCIA_DOCUMENTAL",
            actor=str(aplicacion.get("actor") or ""), decision_id=str(aplicacion.get("decision_id") or ""),
            clasificacion="DOCUMENTAL_CONFIRMADA",
            procedencia=(f"DECISION:{aplicacion.get('decision_id', '')}",),
        )
    except (OSError, ValueError):
        # La decisión operacional ya fue validada; una falla de su proyección
        # documental no puede revertir ni bloquear el valor canónico.
        _LOGGER.exception("No se pudo emitir Incidencia Documental confirmada")
        return None


def reconciliar_incidencias_documentales_confirmadas_desde_ledger(
    *, ruta_ledger: str | Path, ruta_incidencias: str | Path, reloj=lambda: datetime.now(timezone.utc),
) -> dict[str, int]:
    """Proyecta decisiones humanas históricas sin tocar dataset ni OCR."""
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"decisiones_compatibles": 0, "incidencias_reconciliadas": 0}
    compatibles = 0
    reconciliadas = 0
    for aplicacion in ledger.get("aplicaciones", []):
        if not _confirma_discrepancia_documental(aplicacion):
            continue
        compatibles += 1
        if _emitir_incidencia_documental_confirmada(
            aplicacion=aplicacion, ruta_incidencias=Path(ruta_incidencias), reloj=reloj,
        ) is not None:
            reconciliadas += 1
    return {"decisiones_compatibles": compatibles, "incidencias_reconciliadas": reconciliadas}

# Bloque P0 RECUPERACIÓN TRANSACCIONAL -- caso real 0000359449: el lock
# `aplicar_decision_obra` usaba el default de `bloqueo_sesion` (6 horas),
# pensado para operaciones legítimamente largas -- pero una aplicación de
# decisión real completa en segundos (incluida su propia `revalidar_y_
# regenerar_reporte` interna, ~40-60s según el perfilado de `aplicacion_
# multiple.py`). Un proceso que muere a mitad (cierre forzado de Desktop,
# corte de energía, OOM) deja el lock huérfano hasta que alguien lo
# investigue y lo borre a mano -- 6 horas es una espera injustificable para
# un flujo que un humano está mirando en pantalla en ese mismo momento.
# 10 minutos da margen generoso sobre la duración real observada sin
# obligar a intervención manual: un lock genuinamente huérfano se
# autorepara solo, y uno activo de verdad (una revalidación agregada larga
# de un lote grande) sigue muy por debajo del umbral.
TIEMPO_EXPIRACION_LOCK_APLICAR_DECISION_SEGUNDOS = 600

# R3.4: qué acciones son válidas para cada tipo de decisión -- una acción de
# un tipo nunca se aplica a una decisión de otro tipo, aunque comparta el
# mismo código POSPONER.
ACCIONES_POR_TIPO = {
    "OBRA_DESCONOCIDA": frozenset({"REGISTRAR", "NO_REGISTRAR", "POSPONER"}),
    "DESTINO_SIN_CONFIRMAR": frozenset({"CONFIRMAR", "NO_CONFIRMAR", "POSPONER"}),
    "VEHICULO_DESCONOCIDO": frozenset({
        "REGISTRAR", "NO_REGISTRAR", "POSPONER",
        "USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE",
    }),
    "CHOFER_DESCONOCIDO": frozenset({"REGISTRAR", "NO_REGISTRAR", "POSPONER"}),
    "CHOFER_CANDIDATO": frozenset({"CONFIRMAR", "NO_CONFIRMAR", "POSPONER"}),
    "CLIENTE_DESCONOCIDO": frozenset({"REGISTRAR", "NO_REGISTRAR", "POSPONER"}),
    "CLIENTE_CANDIDATO": frozenset({"CONFIRMAR", "NO_CONFIRMAR", "POSPONER"}),
    "ALIAS_CANDIDATO": frozenset({"CONFIRMAR_ALIAS", "RECHAZAR", "POSPONER"}),
    "ORIGEN_NO_CONFIRMADO": frozenset({
        "CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA", "NO_PUEDO_DETERMINAR", "POSPONER",
    }),
    "DESTINO_NO_RESUELTO": frozenset({
        "REGISTRAR_DIRECCION", "NO_PUEDO_DETERMINAR", "POSPONER",
    }),
    "CLIENTE_AUSENTE": frozenset({
        "REGISTRAR_CLIENTE_MANUAL", "NO_PUEDO_DETERMINAR", "POSPONER",
    }),
    "PESO_VIAJE_IMPLAUSIBLE": frozenset({"CONFIRMAR", "CORREGIR_PESO", "POSPONER"}),
}

# Bloque P0 REVISIÓN V2 -- PLANIMPACTO AGRUPADO: tipos auditados para los
# que un caller de lote puede pedir `diferir_revalidacion_global=True` (ver
# ese kwarg en `aplicar_decision_obra`). Deliberadamente acotado -- ampliar
# esta lista exige releer y auditar la rama correspondiente del tipo nuevo
# (qué escribe directo vs qué depende de `revalidar_y_regenerar_reporte`)
# antes de agregarla, nunca "por si acaso".
TIPOS_ELEGIBLES_DIFERIR_REVALIDACION_GLOBAL = frozenset({"OBRA_DESCONOCIDA", "DESTINO_NO_RESUELTO"})


def _es_fila_de_documento(fila: Mapping[str, object], documento: Mapping[str, object]) -> bool:
    """Fila del documento de una decisión: misma guía y, si la decisión trae
    archivo, misma ruta relativa completa (una guía puede tener varias filas;
    todas las capturas Mobile se llaman original.jpg)."""
    archivo = str(documento.get("archivo") or "").replace("\\", "/").strip("/")
    return (str(fila.get("numero_guia", "")) == str(documento.get("numero_guia") or "")
            and (not archivo or str(fila.get("archivo", "")).replace("\\", "/").strip("/") == archivo))


def _filas_de_documento(filas: list[dict[str, str]], documento: Mapping[str, object]) -> list[dict[str, str]]:
    """Filas del documento: guía + ruta completa; si la decisión no trae un
    archivo que exista, sólo la guía y únicamente cuando es UNA fila. Nunca
    se elige la primera de varias (el llamador se abstiene si no hay una)."""
    exactas = [f for f in filas if _es_fila_de_documento(f, documento)]
    if exactas:
        return exactas
    por_guia = [f for f in filas if str(f.get("numero_guia", "")) == str(documento.get("numero_guia") or "")]
    return por_guia

class ErrorAplicacionDecision(ValueError): pass
class DecisionObsoletaError(ErrorAplicacionDecision): pass


# Rechazos de DOMINIO de los catálogos (duplicado, ambigüedad, entidad
# inexistente...): esperables al aplicar una decisión, nunca un error de
# programación. `aplicar_decision_obra` ya revirtió su transacción cuando
# llegan aquí; el CLI/lote los convierte en un aviso operacional.
ERRORES_CATALOGO_ESPERABLES: tuple[type[Exception], ...] = (
    ErrorCatalogoDestinos, ErrorCatalogoObrasDestinos, ErrorCatalogoClientes,
    ErrorCatalogoVehiculos, ErrorCatalogoPlantas,
)


def mensaje_operacional_error_catalogo(error: Exception) -> str:
    """Texto para Revisión de Atlas -- sin traceback ni nombres internos."""
    if isinstance(error, DestinoDuplicadoError):
        causa = "esta dirección coincide con otro destino ya registrado en el catálogo"
    else:
        causa = f"el catálogo rechazó el cambio ({error})"
    return f"No se pudo aplicar: {causa}. La decisión no se aplicó y sigue pendiente."


def normalizar_rut_cliente_o_vacio(rut: str) -> str:
    """Igual que `normalizar_rut_cliente`, pero nunca lanza -- un RUT
    documental inválido nunca debe interrumpir la aplicación de una
    decisión, sólo tratarse como ausente (ver
    `atlas_core.motor_evidencia_clientes`: RUT inválido nunca es verdad)."""
    try:
        return normalizar_rut_cliente(rut)
    except ValueError:
        return ""


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest().upper()


def _restaurar(ruta: Path, contenido: bytes | None) -> None:
    if contenido is None:
        ruta.unlink(missing_ok=True); return
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(dir=ruta.parent, prefix=f".{ruta.name}.", suffix=".tmp", delete=False) as archivo:
            temporal = Path(archivo.name); archivo.write(contenido); archivo.flush(); os.fsync(archivo.fileno())
        os.replace(temporal, ruta)
    finally:
        if temporal is not None: temporal.unlink(missing_ok=True)


def _calcular_revert_dataset(
    *, numero_guia: str, snapshot_antes: dict[str, str], snapshot_despues: dict[str, str],
) -> dict[str, object]:
    """Bloque CONSISTENCIA OPERACIONAL -- calcula el delta EXACTO que una
    de las 3 escrituras directas del dataset acaba de aplicar (comparando
    la fila antes/después de mutarla), para un revert de CAMPOS PROPIOS
    -- nunca una restauración de bytes completos del archivo -- si algo
    falla DESPUÉS. `campos_nuevos` es lo que se acaba de escribir;
    `campos_anteriores` es a qué revertir esos MISMOS campos si hace
    falta. Nunca incluye columnas que esta escritura no tocó -- un revert
    basado en esto nunca puede pisar un campo que otra operación haya
    cambiado en el ínterin."""
    campos_nuevos = {k: v for k, v in snapshot_despues.items() if snapshot_antes.get(k) != v}
    return {
        "numero_guia": numero_guia,
        "campos_anteriores": {k: snapshot_antes.get(k, "") for k in campos_nuevos},
        "campos_nuevos": campos_nuevos,
    }


def _revertir_dataset_por_campos(dataset: Path, actual: Path, revert_dataset_info: dict[str, object] | None) -> None:
    """Bloque CONSISTENCIA OPERACIONAL -- contraparte de `_calcular_revert_
    dataset`: relee la fila FRESCA bajo el lock común del dataset y sólo
    revierte los campos propios si TODOS siguen siendo, exactamente, los
    que esta operación escribió -- si otra operación ya avanzó la fila
    (aunque sea un solo campo de los que tocamos), se abstiene por
    completo y deja un diagnóstico explícito en el log: jamás pisa
    trabajo ajeno más nuevo con datos viejos."""
    if not revert_dataset_info:
        return
    numero_guia = str(revert_dataset_info["numero_guia"])
    campos_nuevos = revert_dataset_info["campos_nuevos"]
    campos_anteriores = revert_dataset_info["campos_anteriores"]
    # `_leer_filas`/`_escribir_filas_completas` se importan localmente en
    # cada rama de `aplicar_decision_obra` (evita el ciclo de import a
    # nivel de módulo con `revalidacion_documental`) -- esta función,
    # definida fuera de esas ramas, nunca las tenía en su propio scope.
    # Hallazgo Codex (cierre de orquestación 472477): al dejar que
    # `revalidar_y_regenerar_reporte` corra para REGISTRAR_DIRECCION, una
    # excepción real dentro de esa batería (p. ej. un proveedor de rutas
    # que falla al geocodificar la guía hermana de otra decisión) ya podía
    # llegar hasta acá -- y el `NameError` resultante enmascaraba el error
    # original en vez de intentar el revert.
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas
    try:
        with bloqueo_sesion(actual, "revalidacion_dataset"):
            filas = _leer_filas(dataset)
            fila = next((f for f in filas if str(f.get("numero_guia", "")) == numero_guia), None)
            if fila is None:
                _LOGGER.warning(
                    "Revert de dataset abstenido para guía %r: la fila ya no existe en el dataset vigente.",
                    numero_guia,
                )
                return
            if not all(fila.get(k) == v for k, v in campos_nuevos.items()):
                _LOGGER.warning(
                    "Revert de dataset abstenido para guía %r: otra operación ya modificó la fila -- "
                    "no se pisa ese cambio más nuevo con datos viejos.", numero_guia,
                )
                return
            fila.update(campos_anteriores)
            _escribir_filas_completas(dataset, filas)
    except Exception:
        _LOGGER.exception("Revert de dataset falló para guía %r (best-effort -- no enmascara el error original).", numero_guia)


def _instante_iso(valor: object) -> datetime | None:
    try:
        instante = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        return instante if instante.tzinfo is not None else instante.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _reconciliar_bandeja_legacy_publicada(
    *, raiz: Path, actual: Path, catalogos: Path, dataset: Path,
    artefacto_ruta: Path, artefacto: dict[str, object], ledger: dict[str, object], reloj,
) -> dict[str, object]:
    """R3.5.1: repara exclusivamente la ventana legacy R3.4 demostrable.

    R3.4 publicaba la bandeja y luego revalidaba dataset/reporte. Para no
    debilitar la barrera de obsolescencia, no basta con que el hash difiera:
    estado_operacion + manifest del reporte deben acreditar el dataset actual,
    los catálogos deben seguir iguales a la bandeja y el ledger debe enlazar
    cronológicamente una CONFIRMAR de destino contra el hash anterior.
    Cualquier cambio externo posterior hace fallar al menos una condición y
    se conserva el rechazo normal.
    """
    hash_actual = _sha(dataset)
    hash_artefacto = str(artefacto.get("dataset_sha256") or "").upper()
    if not hash_artefacto or hash_actual == hash_artefacto:
        return artefacto

    for clave, nombre in {
        "clientes": "clientes.json", "vehiculos": "vehiculos.json",
        "obras_destinos": "obras_destinos.json", "destinos_maestros": "destinos_maestros.json",
    }.items():
        ruta = catalogos / nombre
        actual_hash = _sha(ruta) if ruta.is_file() else None
        if artefacto.get("catalogos_sha256", {}).get(clave) != actual_hash:
            return artefacto

    try:
        estado = json.loads((actual / "estado_operacion.json").read_text(encoding="utf-8"))
        dataset_estado = (raiz / str(estado["dataset_operacional"])).resolve()
        decisiones_estado = (raiz / str(estado["decisiones_pendientes"])).resolve()
        reporte = (raiz / str(estado["reporte_vigente"])).resolve()
        manifest = json.loads((reporte / "manifest_reporte_viajes.json").read_text(encoding="utf-8"))
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return artefacto
    if dataset_estado != dataset.resolve() or decisiones_estado != artefacto_ruta.resolve():
        return artefacto
    try:
        reporte.relative_to((raiz / "reportes").resolve())
    except ValueError:
        return artefacto
    if not reporte.name.startswith("reporte_revalidacion_"):
        return artefacto
    origen = manifest.get("origen") or {}
    try:
        origen_ruta = Path(str(origen.get("ruta"))).resolve()
    except (OSError, ValueError):
        return artefacto
    if origen_ruta != dataset.resolve() or str(origen.get("sha256") or "").upper() != hash_actual:
        return artefacto

    generado_bandeja = _instante_iso(artefacto.get("generado_en"))
    generado_reporte = _instante_iso(manifest.get("fecha_generacion"))
    if generado_bandeja is None or generado_reporte is None or generado_reporte <= generado_bandeja:
        return artefacto
    aplicaciones_legacy = [
        item for item in ledger.get("aplicaciones", [])
        if item.get("tipo") == "DESTINO_SIN_CONFIRMAR"
        and item.get("accion") == "CONFIRMAR"
        and str(item.get("dataset_sha256") or "").upper() == hash_artefacto
        and (_instante_iso(item.get("fecha")) or generado_reporte) <= generado_bandeja
    ]
    if not aplicaciones_legacy:
        return artefacto

    restantes = regenerar_decisiones_persistidas(
        decisiones=artefacto.get("decisiones", []), carpeta_catalogos=catalogos,
    )
    return generar_artefacto(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, decisiones=restantes,
        ruta_salida=artefacto_ruta, reloj=reloj,
    )


def _destinos_confirmados_de_obra(
    *, catalogos: Path, catalogo_obras_ruta: Path, catalogo_destinos_ruta: Path, obra_canonica: str,
) -> tuple[str, ...]:
    """IDs de destino con relación CONFIRMADA hacia la obra (contexto de obra
    para reutilizar un destino equivalente). Vacío si la obra no existe o es
    ambigua -- nunca bloquea la decisión."""
    if not str(obra_canonica or "").strip():
        return ()
    try:
        catalogo_obras = CatalogoObrasDestinos(
            ruta=catalogo_obras_ruta, ruta_clientes=catalogos / "clientes.json",
            ruta_destinos=catalogo_destinos_ruta,
        )
        return tuple(d.destino_id for d in catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=obra_canonica))
    except (OSError, ValueError, ErrorCatalogoObrasDestinos):
        return ()


def _identidad_destino_para_obra(
    *, catalogos: Path, catalogo_obras_ruta: Path, catalogo_destinos_ruta: Path, dataset: Path,
    numero_guia: str, obra_canonica: str, comuna: str, region: str,
) -> tuple[str, str, tuple[str, ...]]:
    """Comuna/región validadas y contexto de obra con que se busca o crea el
    destino de una obra -- la misma identidad en la verificación previa y en
    la escritura."""
    # Una comuna declarada mal escrita (variante OCR/tipeo) no se aprende si
    # la evidencia documental de ESTA guía trae la comuna válida; la región
    # se deriva siempre de una comuna válida (caso real 475484).
    from atlas_core.registro_obra_destino import comuna_region_validadas
    comuna_destino, region_destino = comuna_region_validadas(
        dataset=dataset, numero_guia=numero_guia, comuna=comuna, region=region,
    )
    destinos_obra = _destinos_confirmados_de_obra(
        catalogos=catalogos, catalogo_obras_ruta=catalogo_obras_ruta,
        catalogo_destinos_ruta=catalogo_destinos_ruta, obra_canonica=obra_canonica,
    )
    return comuna_destino, region_destino, destinos_obra


def _exigir_destino_no_ambiguo(
    *, catalogos: Path, catalogo_obras_ruta: Path, catalogo_destinos_ruta: Path, dataset: Path,
    numero_guia: str, obra_canonica: str, destino_texto: str, comuna: str, region: str,
    latitud: float | None, longitud: float | None,
) -> None:
    """Verificación previa SIN escrituras: si crear/reutilizar el destino
    va a abstenerse (varios equivalentes, comuna incierta, coordenada no
    verificable), la decisión se rechaza ANTES de tocar el dataset y la
    tarjeta queda pendiente. Nunca elige un destino."""
    comuna_destino, region_destino, destinos_obra = _identidad_destino_para_obra(
        catalogos=catalogos, catalogo_obras_ruta=catalogo_obras_ruta,
        catalogo_destinos_ruta=catalogo_destinos_ruta, dataset=dataset, numero_guia=numero_guia,
        obra_canonica=obra_canonica, comuna=comuna, region=region,
    )
    busqueda = CatalogoDestinos(catalogo_destinos_ruta, ruta_clientes=catalogos / "clientes.json").buscar_reutilizable_global(
        destino_texto, comuna=comuna_destino, region=region_destino,
        latitud=latitud, longitud=longitud, destinos_obra=destinos_obra,
    )
    if busqueda.estado == EstadoBusquedaDestino.AMBIGUA:
        raise ErrorAplicacionDecision(
            "La dirección corresponde a más de un destino del catálogo, o a uno cuya comuna o coordenada no "
            f"puede verificarse ({busqueda.motivo or 'AMBIGUA'}). No se crea otro destino: requiere revisión "
            "o consolidación del catálogo antes de confirmar."
        )


def _confirmar_destino_para_obra(
    *, catalogos: Path, catalogo_obras_ruta: Path, catalogo_destinos_ruta: Path, dataset: Path,
    decision_id: str, documento: dict, cliente_id: str, cliente_canonico: str,
    obra_canonica: str, destino_texto: str, comuna: str, region: str,
    latitud: float | None, longitud: float | None, fuente: str, actor: str, reloj,
):
    """Confirma el destino de una obra ya identificada: crea/reutiliza el
    destino global CONFIRMADO y deja CONFIRMADA la relación obra<->destino.

    Única implementación de esta escritura -- la usan `DESTINO_SIN_CONFIRMAR`/
    `CONFIRMAR` y el registro conjunto obra+destino (`OBRA_DESCONOCIDA`/
    `REGISTRAR` con `confirmar_destino_conjunto`), así ambas vías aplican
    exactamente las mismas validaciones geográficas."""
    numero_guia = str(documento.get("numero_guia") or "")
    comuna_destino, region_destino, destinos_obra = _identidad_destino_para_obra(
        catalogos=catalogos, catalogo_obras_ruta=catalogo_obras_ruta,
        catalogo_destinos_ruta=catalogo_destinos_ruta, dataset=dataset, numero_guia=numero_guia,
        obra_canonica=obra_canonica, comuna=comuna, region=region,
    )
    destino = CatalogoDestinos(catalogo_destinos_ruta, ruta_clientes=catalogos/"clientes.json").crear_o_reutilizar_global(
        nombre_destino=destino_texto, direccion=destino_texto, fuente=fuente,
        comuna=comuna_destino,
        region=region_destino,
        latitud=latitud, longitud=longitud,
        estado_calidad=EstadoCalidadDestino.CONFIRMADO,
        destinos_obra=destinos_obra,
    )
    # Reutiliza la obra global existente (por nombre canónico, nunca crea una
    # segunda) y crea/reutiliza la relación obra<->destino, dejándola
    # CONFIRMADA -- eso promueve también la obra a CONFIRMADA (API canónica
    # `confirmar_relacion`, evidencia humana auditable).
    evidencia = Evidencia(
        tipo=TipoEvidencia.GUIA.value,
        identificador_fuente=str(numero_guia or documento.get("archivo")),
        referencia_hash=decision_id,
        campos_observados={
            "obra": obra_canonica, "destino": destino_texto, "decision_id": decision_id,
            "cliente_id_observado": cliente_id,
            "cliente_canonico_observado": cliente_canonico,
            "numero_guia": numero_guia,
        },
        fecha=reloj().astimezone(timezone.utc).isoformat(), actor_proceso=actor, resultado=ResultadoEvidencia.SOPORTA.value,
    )
    catalogo_obras = CatalogoObrasDestinos(ruta=catalogo_obras_ruta, ruta_clientes=catalogos/"clientes.json", ruta_destinos=catalogo_destinos_ruta)
    resultado_obs = catalogo_obras.registrar_observacion(
        cliente_id=cliente_id, nombre_obra=obra_canonica, destino_id=destino.destino_id, evidencia=evidencia,
    )
    relacion = resultado_obs.relacion
    if relacion is None:
        raise ErrorAplicacionDecision("No se pudo determinar la relación obra-destino.")
    if relacion.estado == "PENDIENTE":
        relacion = catalogo_obras.confirmar_relacion(
            relacion.relacion_id, actor=actor, identificador_fuente=decision_id,
        )
    return destino, relacion


def _revalidar_documentos_registro_conjunto(
    *, dataset: Path, catalogos: Path, ledger_ruta: Path, numero_guia: str, nombres_obra,
    relacion_id: str = "", proveedor_rutas: object = None, proveedor_rutas_fallback: object = None,
) -> dict[str, object]:
    """Revalidación FOCAL tras confirmar una relación obra/destino: sólo
    la guía de la decisión, las guías de esa obra y las demás guías de sus
    mismos transportes (el viaje). Mismos revalidadores de obra/destino que
    la batería global, restringidos a ese alcance -- sin OCR; sólo consulta
    ruta para las guías focales cuya ruta sigue pendiente.

    La usan tanto el registro conjunto de una obra nueva como la confirmación
    individual ``DESTINO_SIN_CONFIRMAR/CONFIRMAR``. El ledger ya está escrito
    antes de entrar, por lo que ambas rutas conservan exactamente la misma
    fuente auditable de la relación confirmada.
    """
    from atlas_core.registro_obra_destino import claves_obra_de_relacion, guias_afectadas_por_registro
    from atlas_core.revalidacion_documental import (
        _leer_filas, guias_ruta_calculada_reanclables_por_numeracion_b_ocho,
        revalidar_indicadores_documentales_sin_ocr, revalidar_obra_destino_por_decision_aplicada_sin_ocr,
        revalidar_obra_destino_sin_ocr, revalidar_ruta_con_destino_confirmado_en_catalogo_sin_ocr,
    )

    # Las guías de esa obra escritas con un alias, en cualquier transporte,
    # son las mismas que la batería global reconoce: el alcance focal usa
    # sus mismas claves (canónico + aliases de la obra confirmada).
    guias, transportes = guias_afectadas_por_registro(
        ruta_dataset=dataset, numero_guia=numero_guia,
        nombres_obra=(*nombres_obra, *claves_obra_de_relacion(carpeta_catalogos=catalogos, relacion_id=relacion_id)),
    )
    canonico = revalidar_obra_destino_por_decision_aplicada_sin_ocr(
        ruta_dataset=dataset, ruta_ledger=ledger_ruta, carpeta_catalogos=catalogos,
        numeros_transporte=transportes,
    )
    corroboracion = revalidar_obra_destino_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos, ruta_ledger=ledger_ruta,
        guias_objetivo=guias,
    )
    # La relación recién confirmada también es un destino CONFIRMADO de
    # catálogo para las rutas aún pendientes de esas mismas guías: mismo
    # revalidador y mismo filtro que la reconciliación (ruta no calculada,
    # o re-anclable sólo por la regla B->8), acotado al alcance focal.
    try:
        guias_ruta = {
            str(f.get("numero_guia", "")).strip() for f in _leer_filas(dataset)
            if str(f.get("estado_ruta", "")).strip() != EstadoRuta.RUTA_CALCULADA.value
        } | set(guias_ruta_calculada_reanclables_por_numeracion_b_ocho(
            ruta_dataset=dataset, carpeta_catalogos=catalogos,
        ))
    except (OSError, ValueError):
        guias_ruta = set(guias)
    ruta_catalogo = revalidar_ruta_con_destino_confirmado_en_catalogo_sin_ocr(
        ruta_dataset=dataset, carpeta_catalogos=catalogos,
        proveedor_rutas=proveedor_rutas, proveedor_rutas_fallback=proveedor_rutas_fallback,
        guias_objetivo=guias_ruta & set(guias),
    )
    # Convergencia final de indicador/estado documental/estado operacional
    # de esas guías (los revalidadores de arriba sólo retiran motivos).
    indicadores = revalidar_indicadores_documentales_sin_ocr(ruta_dataset=dataset, guias_objetivo=guias)
    return {
        "alcance": "FOCAL", "guias": sorted(guias), "transportes": sorted(transportes),
        "nombre_canonico": canonico, "obra_destino": corroboracion,
        "ruta_destino_catalogo": ruta_catalogo, "indicadores": indicadores,
    }


def aplicar_decision_obra(*, raiz_atlas: str | Path, decision_id: str, accion: str, tipo_vehiculo: str | None = None, planta_id_elegida: str | None = None, patente_elegida: str | None = None, motivo_rechazo: str | None = None, direccion_manual: str | None = None, comuna_manual: str | None = None, razon_social_manual: str | None = None, rut_manual: str | None = None, nombre_obra_manual: str | None = None, cliente_correccion_manual: str | None = None, rut_chofer_elegido: str | None = None, peso_corregido: str | None = None, proveedor_rutas: object = None, proveedor_rutas_fallback: object = None, actor: str = "JAVIER_DESKTOP", reloj=lambda: datetime.now(timezone.utc), diferir_revalidacion_global: bool = False, confirmar_destino_conjunto: bool = False, huella_vista_previa: str | None = None, base_geografica_local=None) -> dict[str, object]:
    raiz = Path(raiz_atlas); actual = raiz / "operacion" / "actual"; catalogos = raiz / "catalogos_privados"
    artefacto_ruta = actual / "decisiones_pendientes.json"; ledger_ruta = actual / LEDGER
    dataset = actual / "analisis_completo_guias.csv"
    catalogo_obras_ruta = catalogos / "obras_destinos.json"
    catalogo_destinos_ruta = catalogos / "destinos_maestros.json"
    catalogo_vehiculos_ruta = catalogos / "vehiculos.json"
    catalogo_plantas_ruta = catalogos / "plantas.json"
    catalogo_clientes_ruta = catalogos / "clientes.json"
    catalogo_choferes_ruta = catalogos / "choferes.json"
    evidencia_entidades_ruta = catalogos / "evidencia_entidades.json"
    incidencias_documentales_ruta = catalogos / "incidencias_documentales.json"
    estado_operacion_ruta = actual / "estado_operacion.json"
    accion = str(accion).upper(); decision_id = str(decision_id).strip()
    if accion not in ACCIONES or not decision_id: raise ErrorAplicacionDecision("Solicitud de decisión inválida.")
    with bloqueo_sesion(
        actual, "aplicar_decision_obra",
        tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_APLICAR_DECISION_SEGUNDOS,
    ), alcance_decision_persistida(raiz, decision_id, accion=accion,nombres_adicionales={
        'obra_destino':nombre_obra_manual,'cliente':cliente_correccion_manual,
    }):
        try: ledger = json.loads(ledger_ruta.read_text(encoding="utf-8"))
        except FileNotFoundError: ledger = {"schema_version": 1, "aplicaciones": []}
        except (OSError, json.JSONDecodeError) as error: raise ErrorAplicacionDecision("El historial de decisiones no se puede leer.") from error
        previas = [x for x in ledger.get("aplicaciones", []) if x.get("decision_id") == decision_id]
        if previas:
            incidencia_confirmada = _emitir_incidencia_documental_confirmada(
                aplicacion=previas[-1], ruta_incidencias=incidencias_documentales_ruta, reloj=reloj,
            )
            resultado = {"ok": True, "idempotente": True, "accion": previas[-1]["accion"], "mensaje": "Esta decisión ya fue aplicada."}
            if incidencia_confirmada is not None:
                resultado["incidencia_documental_id"] = incidencia_confirmada.incidencia_id
            return resultado
        # Cuarentena EN_INVESTIGACION: una decisión retenida nunca se aplica
        # (ni aprendizaje ni respuesta humana) mientras siga activa.
        if decision_en_investigacion(raiz, decision_id) is not None:
            raise ErrorAplicacionDecision("El documento de esta decisión está en investigación; no se puede aplicar.")
        try: artefacto = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error: raise ErrorAplicacionDecision("No se pudo leer la bandeja vigente.") from error
        coincidencias = [d for d in artefacto.get("decisiones", []) if d.get("decision_id") == decision_id]
        if len(coincidencias) != 1: raise ErrorAplicacionDecision("La decisión ya no está pendiente.")
        artefacto = _reconciliar_bandeja_legacy_publicada(
            raiz=raiz, actual=actual, catalogos=catalogos, dataset=dataset,
            artefacto_ruta=artefacto_ruta, artefacto=artefacto, ledger=ledger, reloj=reloj,
        )
        coincidencias = [d for d in artefacto.get("decisiones", []) if d.get("decision_id") == decision_id]
        if len(coincidencias) != 1: raise ErrorAplicacionDecision("La decisión ya no está pendiente.")
        decision = coincidencias[0]
        tipo = decision.get("tipo")
        acciones_validas_tipo = ACCIONES_POR_TIPO.get(tipo)
        if acciones_validas_tipo is None or decision.get("estado") != "PENDIENTE" or accion not in acciones_validas_tipo:
            raise ErrorAplicacionDecision("Esta decisión no puede aplicarse en este bloque.")
        if accion not in decision.get("acciones_permitidas", []): raise ErrorAplicacionDecision("La acción no está permitida para esta decisión.")
        # Registro completo de obra nueva (caso real 475629): sólo
        # REGISTRAR de una OBRA_DESCONOCIDA puede confirmar también su
        # destino, y sólo con la huella de la vista previa que Javier vio.
        if confirmar_destino_conjunto and (tipo != "OBRA_DESCONOCIDA" or accion != "REGISTRAR"):
            raise ErrorAplicacionDecision("Sólo el registro de una obra nueva puede confirmar también su destino.")
        if confirmar_destino_conjunto and not str(huella_vista_previa or "").strip():
            raise ErrorAplicacionDecision("Revise la vista previa de obra y destino antes de confirmar.")
        if accion == "POSPONER": return {"ok": True, "idempotente": False, "accion": accion, "mensaje": "La decisión permanece pendiente."}
        if _sha(dataset) != artefacto.get("dataset_sha256"):
            # Bloque R11 -- causa raíz de "la decisión quedó obsoleta porque
            # cambió el dataset" reapareciendo indefinidamente incluso
            # después de "Refrescar datos" (Desktop sólo relee archivos,
            # nunca revalida): el hash del dataset a nivel de ARCHIVO
            # COMPLETO puede cambiar por un motivo ajeno a ESTA decisión --
            # p. ej. otra guía revalidada por separado (caso real: catch-up
            # de R10 aplicado directo contra producción). La protección en
            # sí es correcta (nunca se aplica sobre datos que no vio); lo
            # que faltaba era reconciliar la bandeja aquí mismo, en vez de
            # dejar al usuario atrapado con una tarjeta muerta. Se
            # revalida/republica la bandeja contra el dataset actual (mismo
            # mecanismo que ya usa `revalidar_y_regenerar_reporte`, sin
            # memoria paralela) y se reevalúa ESTA decisión exacta contra el
            # resultado fresco:
            #   - si sigue idéntica y ya vigente -> el cambio era ajeno,
            #     se continúa aplicándola tal cual, sin exigir un segundo
            #     intento;
            #   - si ya no está o cambió de verdad -> se rechaza igual que
            #     antes (nunca se aplica la decisión vieja), pero la bandeja
            #     ya quedó fresca para que Revisión de Atlas muestre la
            #     pregunta vigente (o la ausencia de ella) en el siguiente
            #     refresco, sin que Atlas vuelva a quedarse atascado.
            from atlas_core.revalidacion_documental import revalidar_y_regenerar_reporte
            try:
                revalidar_y_regenerar_reporte(
                    raiz_atlas=raiz,
                    guias_objetivo=guias_en_alcance(dataset),
                    nombre_carpeta_reporte=f"reporte_revalidacion_{reloj().strftime('%Y%m%d_%H%M%S_%f')}",
                    reloj=reloj,
                )
                artefacto_fresco = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            except (OSError, ValueError, json.JSONDecodeError):
                # El propio intento de reconciliar falló (dataset realmente
                # corrupto/incompatible, catálogo ilegible, etc.) -- nunca
                # se enmascara con un error distinto ni se deja a medio
                # escribir; se conserva el mensaje original de siempre.
                raise DecisionObsoletaError("La decisión quedó obsoleta porque cambió el dataset.")
            coincidencias_frescas = [d for d in artefacto_fresco.get("decisiones", []) if d.get("decision_id") == decision_id]
            sigue_identica = (
                len(coincidencias_frescas) == 1
                and coincidencias_frescas[0] == decision
                and _sha(dataset) == artefacto_fresco.get("dataset_sha256")
            )
            if not sigue_identica:
                mensaje = (
                    "La decisión quedó obsoleta porque cambió el dataset. Atlas ya actualizó Revisión de Atlas -- "
                    + ("revise la tarjeta vigente." if coincidencias_frescas else "esta pregunta ya no aplica.")
                )
                raise DecisionObsoletaError(mensaje)
            artefacto = artefacto_fresco
        for clave, nombre in {"clientes":"clientes.json","choferes":"choferes.json","vehiculos":"vehiculos.json","obras_destinos":"obras_destinos.json","destinos_maestros":"destinos_maestros.json"}.items():
            esperado = artefacto.get("catalogos_sha256", {}).get(clave)
            ruta = catalogos / nombre
            actual_hash = _sha(ruta) if ruta.is_file() else None
            if esperado != actual_hash: raise DecisionObsoletaError("La decisión quedó obsoleta porque cambiaron los catálogos.")

        # R3.6.1: las bandejas creadas antes del contrato estructurado de
        # vehículos pueden tener hashes vigentes pero carecer de clasificación
        # de tipo. Sólo después de superar la barrera de obsolescencia se
        # actualiza el contrato desde las decisiones/documentos ya persistidos,
        # sin OCR ni lectura de imágenes.
        regeneradas_contrato = actualizar_contrato_vehiculos_persistidos(
            artefacto.get("decisiones", []),
        )
        if regeneradas_contrato != artefacto.get("decisiones", []):
            artefacto = generar_artefacto(
                ruta_dataset=dataset, carpeta_catalogos=catalogos,
                decisiones=regeneradas_contrato, ruta_salida=artefacto_ruta, reloj=reloj,
            )
            coincidencias = [d for d in artefacto.get("decisiones", []) if d.get("decision_id") == decision_id]
            if len(coincidencias) != 1:
                raise ErrorAplicacionDecision("La decisión ya no está pendiente.")
            decision = coincidencias[0]
            tipo = decision.get("tipo")

        contexto = decision.get("contexto") or {}
        cliente_id = str(contexto.get("cliente_id", ""))
        respaldos = {
            ruta: ruta.read_bytes() if ruta.exists() else None
            for ruta in (
                catalogo_obras_ruta, catalogo_destinos_ruta, ledger_ruta,
                catalogo_vehiculos_ruta, artefacto_ruta, dataset, estado_operacion_ruta,
                catalogo_clientes_ruta, catalogo_choferes_ruta, evidencia_entidades_ruta, incidencias_documentales_ruta,
            )
        }
        # Bloque CONSISTENCIA OPERACIONAL, Fase 2 -- lock físico PROPIO de
        # cada catálogo de identidad (mismo nombre que sus propios
        # escritores normales -- ver `catalogo_obras_destinos.py`/
        # `catalogo_vehiculos.py`/`evidencia_entidades.py`/
        # `incidencias_documentales.py`/`catalogo_clientes.py`/
        # `catalogo_destinos.py`): el revert de más abajo lo adquiere
        # antes de restaurar, para nunca competir con una escritura
        # normal concurrente de ese mismo catálogo.
        NOMBRES_LOCK_CATALOGOS = {
            catalogo_obras_ruta: "obras_destinos", catalogo_destinos_ruta: "catalogo_destinos",
            catalogo_vehiculos_ruta: "catalogo_vehiculos", catalogo_clientes_ruta: "catalogo_clientes",
            catalogo_choferes_ruta: "catalogo_choferes",
            evidencia_entidades_ruta: "evidencia_entidades",
            incidencias_documentales_ruta: "incidencias_documentales",
        }
        resultado_extra: dict[str, object] = {}
        reporte_salida: Path | None = None
        reporte_salida_existia = False
        decision_siguiente: dict[str, object] | None = None
        # Registro completo de obra nueva: la confirmación del destino que
        # REGISTRAR habría encadenado como tarjeta aparte, ya aplicada en
        # esta misma operación (segunda entrada del ledger).
        aplicacion_destino_conjunto: dict[str, object] | None = None
        evaluacion_registro_conjunto: dict[str, object] | None = None
        # Bloque CONSISTENCIA OPERACIONAL -- si alguna de las 3 ramas de
        # escritura directa del dataset llega a escribir, deja acá el
        # delta exacto (`_calcular_revert_dataset`) para que, si algo
        # falla DESPUÉS, el revert del dataset sea por campos propios
        # verificados -- nunca una restauración ciega de bytes (Regla
        # absoluta, Fase 2: el dataset NUNCA se restaura por snapshot
        # completo, ni siquiera cuando el cambio vino de la cascada
        # `revalidar_y_regenerar_reporte` de esta misma llamada -- esas
        # revalidaciones son canónicas y atómicas, siempre seguras de
        # conservar, igual que en `reconciliar_estado_derivado`).
        revert_dataset_info: dict[str, object] | None = None
        # Bloque CONSISTENCIA OPERACIONAL, Fase 2 -- checkpoint de los
        # catálogos de identidad justo DESPUÉS del ledger (más abajo):
        # `None` mientras el fallo pueda haber ocurrido ANTES de ese
        # punto (nada más tuvo tiempo de tocarlos todavía -- restaurar
        # tal cual sigue siendo seguro); poblado después, para que el
        # revert compare contra "lo que ESTA decisión ya dejó" y nunca
        # pise un cambio de otra operación real posterior.
        snapshot_despues_catalogos: dict[Path, bytes | None] | None = None
        try:
            if tipo == "OBRA_DESCONOCIDA":
                obra_texto = str(decision.get("valor_documental", "")).strip()
                if not cliente_id or not obra_texto:
                    raise ErrorAplicacionDecision("La decisión no contiene identidad suficiente para aplicar la obra.")
                if accion == "REGISTRAR" and confirmar_destino_conjunto:
                    # Se vuelve a evaluar con los datos vigentes (bajo el
                    # mismo lock): si algo cambió desde la vista previa, no
                    # se confirma nada que Javier no haya visto.
                    from atlas_core.registro_obra_destino import evaluar_registro_obra_destino
                    if base_geografica_local is None:
                        from atlas_core.geografia.base_local import cargar_base_geografica_local_ine
                        base_geografica_local = cargar_base_geografica_local_ine(raiz=raiz)
                    evaluacion_registro_conjunto = evaluar_registro_obra_destino(
                        decision=decision, carpeta_catalogos=catalogos, ruta_dataset=dataset,
                        nombre_obra_manual=nombre_obra_manual, base_geografica_local=base_geografica_local,
                    )
                    # ErrorAplicacionDecision (no DecisionObsoletaError): la
                    # bandeja no está obsoleta, sólo la vista previa -- el CLI
                    # no debe reconciliar nada, Desktop la vuelve a pedir.
                    if evaluacion_registro_conjunto["huella"] != str(huella_vista_previa).strip():
                        raise ErrorAplicacionDecision(
                            "La obra o su destino cambiaron desde la vista previa. Vuelva a revisarla antes de confirmar."
                        )
                    if not evaluacion_registro_conjunto["confirmacion_conjunta_disponible"]:
                        raise ErrorAplicacionDecision(
                            "Esta obra no admite confirmar su destino en la misma acción: "
                            + str(evaluacion_registro_conjunto["motivo_no_disponible"])
                        )
                if accion == "REGISTRAR":
                    # Bloque 472339/CASA HELSINSKI -- si el motor de
                    # evidencia ya clasificó esta OBRA_DESCONOCIDA como
                    # RESUELTO_AUTOMATICAMENTE (evidencia externa OFICIAL/
                    # CORPORATIVO cuya dirección corrobora exactamente la
                    # dirección documental ya resuelta -- ver
                    # `evaluar_evidencia_obra`, marcador
                    # "DIRECCION_DOCUMENTAL_CORROBORADA"), REGISTRAR usa el
                    # nombre CANÓNICO de esa evidencia -- nunca el texto OCR
                    # aproximado -- y conserva ese texto documental como
                    # alias (`registrar_observacion(alias_documental=...)`,
                    # mecanismo ya existente). Fuera de esa clasificación
                    # exacta (SUGERENCIA_HUMANA/CONTRADICCION_DOCUMENTAL/
                    # sin evidencia), el comportamiento es IDÉNTICO al de
                    # siempre: se registra tal cual el texto documental.
                    evaluacion_evidencia_obra = decision.get("evaluacion_evidencia") or {}
                    candidatos_evidencia_obra = decision.get("candidatos_evidencia") or []
                    candidato_obra_resuelta = None
                    if evaluacion_evidencia_obra.get("resultado") == "RESUELTO_AUTOMATICAMENTE":
                        candidato_obra_resuelta = next(
                            (
                                c for c in candidatos_evidencia_obra
                                if "DIRECCION_DOCUMENTAL_CORROBORADA" in (c.get("evidencias") or [])
                            ),
                            None,
                        )
                    # La corrección humana identifica una obra concreta; no
                    # fusiona por similitud. El OCR original queda como alias
                    # documental y en la evidencia de esta guía.
                    nombre_obra_confirmada = str(nombre_obra_manual or "").strip()
                    nombre_obra_registro = nombre_obra_confirmada or obra_texto
                    alias_documental_registro = ""
                    if nombre_obra_confirmada and nombre_obra_confirmada != obra_texto:
                        alias_documental_registro = obra_texto
                    if candidato_obra_resuelta is not None and not nombre_obra_confirmada:
                        canonico_evidencia = str(candidato_obra_resuelta.get("valor_canonico") or "").strip()
                        if canonico_evidencia and canonico_evidencia != obra_texto:
                            nombre_obra_registro = canonico_evidencia
                            alias_documental_registro = obra_texto
                        else:
                            candidato_obra_resuelta = None  # nada que corregir: no hay Incidencia que registrar

                    # R3.3.1: la evidencia guarda quién observó la obra en esta
                    # guía (cliente_id_observado/cliente_canonico_observado) como
                    # dato operacional del documento -- NO como propiedad de la
                    # obra. `registrar_observacion` busca/crea la obra
                    # GLOBALMENTE por nombre; si ya existe (para este u otro
                    # cliente) la reutiliza en vez de duplicarla.
                    numero_guia = str(decision.get("documento", {}).get("numero_guia") or "")
                    numero_transporte_obra = str(decision.get("documento", {}).get("numero_transporte") or "")
                    # Bloque HOMOLOGACIÓN OBRA -> OPERACIÓN (caso real
                    # 0000359449/474381): `registrar_observacion` (abajo)
                    # deja el nombre canónico + alias documental
                    # persistidos en el CATÁLOGO -- pero la ficha
                    # operacional (Viaje/Entrega/B1) lee directamente
                    # `obra_destino` del documento ya persistido en el
                    # dataset; nunca resuelve contra catálogo en tiempo de
                    # lectura. Sin este write-back, el texto documental
                    # crudo ("LINSAS MONTAJES Y SERVICIOS") seguía
                    # mostrándose como OBRA indefinidamente, incluso
                    # después de revalidar -- la corrección humana quedaba
                    # invisible en toda superficie operacional. Mismo
                    # patrón ya usado por `DESTINO_SIN_CONFIRMAR` más abajo
                    # (`despachar_a_crudo`): escritura directa de la fila
                    # que ORIGINÓ la decisión, bajo el mismo lock
                    # (`revalidacion_dataset`), nunca un segundo mecanismo
                    # paralelo. Sólo escribe si el canónico difiere de
                    # verdad del texto documental, y sólo si la fila sigue
                    # mostrando exactamente el texto que originó la
                    # decisión (nunca pisa un cambio real posterior de
                    # otra fuente) -- nunca toca otras filas/guías.
                    if nombre_obra_registro and nombre_obra_registro != obra_texto and numero_guia:
                        from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas
                        with bloqueo_sesion(actual, "revalidacion_dataset"):
                            filas_dataset_obra = _leer_filas(dataset)
                            fila_objetivo_obra = next(
                                (f for f in filas_dataset_obra if str(f.get("numero_guia", "")) == numero_guia), None,
                            )
                            if (
                                fila_objetivo_obra is not None
                                and str(fila_objetivo_obra.get("obra_destino", "")).strip() == obra_texto
                            ):
                                fila_objetivo_obra["obra_destino"] = nombre_obra_registro
                                _escribir_filas_completas(dataset, filas_dataset_obra)
                    evidencia = Evidencia(
                        tipo=TipoEvidencia.GUIA.value,
                        identificador_fuente=str(decision.get("documento", {}).get("numero_guia") or decision.get("documento", {}).get("archivo")),
                        referencia_hash=decision_id,
                        campos_observados={
                            "obra": nombre_obra_registro, "decision_id": decision_id,
                            "obra_documental": obra_texto,
                            "cliente_id_observado": cliente_id,
                            "cliente_canonico_observado": str(contexto.get("cliente_canonico", "")),
                            "numero_guia": numero_guia,
                        },
                        fecha=reloj().astimezone(timezone.utc).isoformat(), actor_proceso=actor, resultado=ResultadoEvidencia.SOPORTA.value,
                    )
                    catalogo_obras_destinos = CatalogoObrasDestinos(ruta=catalogo_obras_ruta, ruta_clientes=catalogos/"clientes.json", ruta_destinos=catalogo_destinos_ruta)
                    # Bloque 472339/CASA HELSINSKI -- cuando la evidencia ya
                    # resolvió la obra Y hay una dirección documental
                    # capturada, la relación obra<->destino se crea y
                    # confirma en la MISMA aplicación (nunca deja una
                    # pregunta pendiente redundante sobre algo que la
                    # evidencia ya demostró) -- mismo mecanismo que
                    # DESTINO_SIN_CONFIRMAR/CONFIRMAR más abajo, reutilizado
                    # tal cual.
                    destino_texto_obra = str(contexto.get("destino_documental", "")).strip()
                    destino_id_resuelto = None
                    destino_automatico_ambiguo = False
                    if candidato_obra_resuelta is not None and destino_texto_obra and destino_texto_obra != "No encontrado":
                        # Bloque P0 DESTINO EQUIVALENTE -- este aprendizaje
                        # es automático: si el destino sería ambiguo (varios
                        # equivalentes, comuna incierta, coordenada no
                        # verificable) no se elige ni se crea otro; la obra
                        # se registra igual y el destino queda como pregunta
                        # (R3.4.2, más abajo).
                        destino_automatico_ambiguo = CatalogoDestinos(
                            catalogo_destinos_ruta, ruta_clientes=catalogos / "clientes.json",
                        ).buscar_reutilizable_global(
                            destino_texto_obra,
                            comuna=str((candidato_obra_resuelta.get("metadatos") or {}).get("comuna") or ""),
                        ).estado == EstadoBusquedaDestino.AMBIGUA
                    if (
                        candidato_obra_resuelta is not None and destino_texto_obra
                        and destino_texto_obra != "No encontrado" and not destino_automatico_ambiguo
                    ):
                        metadatos_evidencia = candidato_obra_resuelta.get("metadatos") or {}
                        destino_obj = CatalogoDestinos(catalogo_destinos_ruta, ruta_clientes=catalogos / "clientes.json").crear_o_reutilizar_global(
                            nombre_destino=destino_texto_obra, direccion=destino_texto_obra,
                            comuna=str(metadatos_evidencia.get("comuna") or ""),
                            fuente=f"ATLAS_AUTOMATICO_EVIDENCIA_EXTERNA:{decision_id}",
                            estado_calidad=EstadoCalidadDestino.CONFIRMADO,
                        )
                        destino_id_resuelto = destino_obj.destino_id
                        resultado_obs = catalogo_obras_destinos.registrar_observacion(
                            cliente_id=cliente_id, nombre_obra=nombre_obra_registro, evidencia=evidencia,
                            destino_id=destino_id_resuelto, alias_documental=alias_documental_registro,
                        )
                        relacion_obra_destino = resultado_obs.relacion
                        if relacion_obra_destino is not None and relacion_obra_destino.estado == "PENDIENTE":
                            catalogo_obras_destinos.confirmar_relacion(
                                relacion_obra_destino.relacion_id, actor=actor, identificador_fuente=decision_id,
                                fuente_confirmacion="EVIDENCIA_EXTERNA_DIRECCION_CORROBORADA",
                            )
                    else:
                        resultado_obs = catalogo_obras_destinos.registrar_observacion(
                            cliente_id=cliente_id, nombre_obra=nombre_obra_registro, evidencia=evidencia,
                            alias_documental=alias_documental_registro,
                        )
                    resultado_extra["obra_id"] = resultado_obs.obra.obra_id
                    if candidato_obra_resuelta is not None:
                        # Conserva RELSINSKI como evidencia OCR/contextual --
                        # nunca como entidad canónica aparte -- vía el mismo
                        # mecanismo ya usado para RUT/patente documentales.
                        metadatos_evidencia = candidato_obra_resuelta.get("metadatos") or {}
                        AlmacenIncidenciasDocumentales(incidencias_documentales_ruta).registrar(
                            contexto=str(contexto.get("cliente_canonico", "")), numero_guia=numero_guia,
                            numero_transporte=numero_transporte_obra, campo="obra_destino",
                            valor_documental=obra_texto, valor_canonico=nombre_obra_registro,
                            tipo_incidencia=TIPO_OBRA_DOCUMENTAL_INCONSISTENTE,
                            evidencia=(
                                f"EVIDENCIA_EXTERNA:{metadatos_evidencia.get('fuente', '')}",
                                "DIRECCION_DOCUMENTAL_CORROBORADA",
                            ),
                            fecha=reloj(), fuente_resolucion="EVIDENCIA_EXTERNA_DIRECCION_CORROBORADA", actor="", decision_id=decision_id,
                        )
                    # R3.4.2: registrar la obra responde "¿qué obra es?", pero
                    # no "¿a qué destino corresponde?". Si ese destino todavía
                    # no puede corroborarse sin intervención humana (CASO A) y
                    # el documento sí trajo un destino (CASO B), Atlas debe
                    # generar esa siguiente pregunta accionable -- si no hay
                    # destino documental capturado (CASO C), se abstiene: no
                    # inventa. Ver decision_destino_para_obra_registrada. Si
                    # la relación ya quedó CONFIRMADA arriba, esta función
                    # devuelve None por su propio CASO A -- no hay pregunta
                    # redundante que encadenar.
                    decision_siguiente = decision_destino_para_obra_registrada(
                        obra=resultado_obs.obra, cliente_id=cliente_id,
                        cliente_canonico=str(contexto.get("cliente_canonico", "")),
                        destino_documental=contexto.get("destino_documental", ""),
                        documento=decision.get("documento"),
                        catalogo_obras=catalogo_obras_destinos,
                    )
                    # Registro completo de obra nueva (caso real 475629): la
                    # pregunta de destino que R3.4.2 acaba de construir se
                    # responde aquí mismo con lo que Javier confirmó en la
                    # vista previa -- misma escritura que DESTINO_SIN_
                    # CONFIRMAR/CONFIRMAR (`_confirmar_destino_para_obra`),
                    # nunca una tarjeta aparte.
                    if evaluacion_registro_conjunto is not None and decision_siguiente is not None:
                        ubicacion_conjunta = evaluacion_registro_conjunto.get("ubicacion") or {}
                        destino_conjunto = evaluacion_registro_conjunto["destino"]
                        destino_obj, relacion_conjunta = _confirmar_destino_para_obra(
                            catalogos=catalogos, catalogo_obras_ruta=catalogo_obras_ruta,
                            catalogo_destinos_ruta=catalogo_destinos_ruta, dataset=dataset,
                            decision_id=str(decision_siguiente["decision_id"]),
                            documento=decision.get("documento") or {},
                            cliente_id=cliente_id, cliente_canonico=str(contexto.get("cliente_canonico", "")),
                            obra_canonica=resultado_obs.obra.nombre_canonico,
                            destino_texto=str(destino_conjunto["direccion"]),
                            comuna=str(destino_conjunto["comuna"]), region=str(destino_conjunto["region"]),
                            latitud=ubicacion_conjunta.get("latitud"), longitud=ubicacion_conjunta.get("longitud"),
                            fuente=f"DECISION_HUMANA_REGISTRO_CONJUNTO:{decision_id}", actor=actor, reloj=reloj,
                        )
                        resultado_extra["destino_id"] = destino_obj.destino_id
                        resultado_extra["relacion_id"] = relacion_conjunta.relacion_id
                        resultado_extra["destino_confirmado_conjunto"] = True
                        aplicacion_destino_conjunto = {
                            "decision_id": str(decision_siguiente["decision_id"]),
                            "tipo": "DESTINO_SIN_CONFIRMAR", "accion": "CONFIRMAR", "actor": actor,
                            "fecha": reloj().astimezone(timezone.utc).isoformat(),
                            "documento": decision.get("documento"),
                            "valor_documental": str(destino_conjunto["direccion"]),
                            "cliente_id": cliente_id, "obra_id": resultado_obs.obra.obra_id,
                            "destino_id": destino_obj.destino_id, "relacion_id": relacion_conjunta.relacion_id,
                            "origen": "REGISTRO_CONJUNTO_OBRA_DESTINO", "decision_origen_id": decision_id,
                            "comuna": str(destino_conjunto["comuna"]), "region": str(destino_conjunto["region"]),
                            "ubicacion": dict(ubicacion_conjunta) or None,
                            "huella_vista_previa": evaluacion_registro_conjunto["huella"],
                            "dataset_sha256": artefacto.get("dataset_sha256"),
                            "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                        }
                        decision_siguiente = None
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "valor_documental": obra_texto, "cliente_id": cliente_id, "obra_id": resultado_extra.get("obra_id"),
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
                if aplicacion_destino_conjunto is not None:
                    aplicacion["registro_conjunto"] = {
                        "decision_destino_id": aplicacion_destino_conjunto["decision_id"],
                        "destino_id": aplicacion_destino_conjunto["destino_id"],
                        "relacion_id": aplicacion_destino_conjunto["relacion_id"],
                    }
            elif tipo == "DESTINO_SIN_CONFIRMAR":
                identidad_obra = decision.get("identidad_resuelta") or {}
                obra_id = str(identidad_obra.get("entidad_id", ""))
                obra_canonica = str(contexto.get("obra_canonica") or identidad_obra.get("valor_canonico") or "")
                destino_leido = str(contexto.get("destino_documental") or decision.get("valor_documental", "")).strip()
                # Bloque CONFIRMACIÓN/CORRECCIÓN DE DESTINO -- caso real
                # 0000356848 ("ING. EDUARDO DOMINGUEZ 920 MAIPU MAIPU"):
                # al confirmar, Javier puede corregir el texto leído (aquí
                # quitar la comuna repetida dentro de la calle) antes de
                # aplicar. El valor CORREGIDO -- nunca el crudo -- es el
                # que se aprende como dirección canónica; la comuna/región
                # viajan aparte (`comuna_manual`, nunca incrustada en la
                # calle), igual que en REGISTRAR_DIRECCION.
                correccion_destino = str(direccion_manual or "").strip()
                comuna_correccion = str(comuna_manual or "").strip()
                destino_texto = correccion_destino or destino_leido
                destino_corregido = bool(correccion_destino) and correccion_destino != destino_leido
                if not obra_id or not obra_canonica or not destino_texto or not cliente_id:
                    raise ErrorAplicacionDecision("La decisión no contiene identidad suficiente para confirmar el destino.")
                if accion == "CONFIRMAR":
                    # A. Resolver/crear el destino global (nunca duplica: misma
                    # dirección normalizada => mismo destino_id).
                    numero_guia = str(decision.get("documento", {}).get("numero_guia") or "")
                    fuente = f"DECISION_HUMANA_R3_4:{decision_id}"
                    # Bloque DESTINOS CONFIRMADOS COMPLETOS -- si la fila de
                    # ESTA guía YA tiene ruta calculada, sus lat/lon/comuna/
                    # región validadas se persisten junto con la
                    # confirmación: un destino CONFIRMADO nunca debe quedar
                    # con `lat/lon` None cuando las coordenadas ya se
                    # obtuvieron y validaron (caso 464781). Sin corrección
                    # (`destino_corregido` False) y con ruta ya calculada,
                    # es exactamente el mismo punto que la confirmación
                    # avala -- nunca se inventa nada.
                    lat_fila = lon_fila = None
                    comuna_fila = region_fila = ""
                    if not destino_corregido:
                        try:
                            from atlas_core.revalidacion_documental import _leer_filas as _leer_filas_dest
                            _fila_dest = next(
                                (f for f in _leer_filas_dest(dataset)
                                 if str(f.get("numero_guia", "")) == numero_guia), None,
                            )
                        except (OSError, ValueError):
                            _fila_dest = None
                        if _fila_dest is not None and str(_fila_dest.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                            try:
                                lat_fila = float(_fila_dest.get("latitud_entrega") or "")
                                lon_fila = float(_fila_dest.get("longitud_entrega") or "")
                            except (TypeError, ValueError):
                                lat_fila = lon_fila = None
                            comuna_fila = str(_fila_dest.get("localidad_entrega") or "").strip()
                            region_fila = str(_fila_dest.get("region_entrega") or "").strip()
                    # Bloque P0 DESTINO EQUIVALENTE -- si la escritura de
                    # abajo va a abstenerse (dirección equivalente a varios
                    # destinos, comuna incierta o coordenada no verificable),
                    # se rechaza AHORA, antes de corregir el dataset: nunca
                    # queda una aplicación a medias ni se crea otro destino.
                    _exigir_destino_no_ambiguo(
                        catalogos=catalogos, catalogo_obras_ruta=catalogo_obras_ruta,
                        catalogo_destinos_ruta=catalogo_destinos_ruta, dataset=dataset,
                        numero_guia=numero_guia, obra_canonica=obra_canonica, destino_texto=destino_texto,
                        comuna=comuna_correccion or comuna_fila, region=region_fila,
                        latitud=lat_fila, longitud=lon_fila,
                    )
                    # Bloque CONFIRMACIÓN/CORRECCIÓN DE DESTINO -- si el
                    # texto leído se corrigió, el dato SUCIO no debe
                    # sobrevivir en la fila: se reemplaza `despachar_a_
                    # crudo`/`direccion_entrega` por el corregido y se
                    # invalidan los derivados de ruta (km/tiempo/comuna/
                    # región dependían de la dirección anterior). El
                    # recálculo lo hace `revalidar_y_regenerar_reporte` al
                    # final de `aplicar_decision_obra` (esta combinación
                    # tipo/acción ya cae en esa rama) -- nunca se inventa
                    # km/tiempo; si no geocodifica, la próxima
                    # reconciliación natural lo reintenta y el aprendizaje
                    # canónico de abajo no se pierde (mismo criterio R13).
                    if destino_corregido:
                        from atlas_core.revalidacion_documental import (
                            _escribir_filas_completas, _leer_filas, invalidar_derivados_ruta,
                        )
                        with bloqueo_sesion(actual, "revalidacion_dataset"):
                            filas_dataset = _leer_filas(dataset)
                            fila_objetivo = next(
                                (f for f in filas_dataset if str(f.get("numero_guia", "")) == numero_guia), None,
                            )
                            if fila_objetivo is not None:
                                fila_objetivo.update(invalidar_derivados_ruta())
                                fila_objetivo["despachar_a_crudo"] = destino_texto
                                _escribir_filas_completas(dataset, filas_dataset)
                    # Bloque RESOLUCIÓN R16 -- una confirmación humana
                    # explícita ("CONFIRMAR") es exactamente la evidencia
                    # que `estado_calidad=CONFIRMADO` representa; antes de
                    # este bloque el destino quedaba en PENDIENTE para
                    # siempre (nunca promovido en ningún otro lugar),
                    # dejando la Vía A de desambiguación
                    # (`resolver_destino_ambiguo_con_evidencia_inequivoca`)
                    # sin ningún destino real que pudiera usar.
                    # Una comuna declarada mal escrita (variante OCR/tipeo)
                    # no se aprende si la evidencia documental de ESTA guía
                    # trae la comuna válida; ante ambigüedad se conserva tal
                    # cual (nunca se inventa).
                    destino, relacion = _confirmar_destino_para_obra(
                        catalogos=catalogos, catalogo_obras_ruta=catalogo_obras_ruta,
                        catalogo_destinos_ruta=catalogo_destinos_ruta, dataset=dataset,
                        decision_id=decision_id, documento=decision.get("documento") or {},
                        cliente_id=cliente_id, cliente_canonico=str(contexto.get("cliente_canonico", "")),
                        obra_canonica=obra_canonica, destino_texto=destino_texto,
                        comuna=comuna_correccion or comuna_fila, region=region_fila,
                        latitud=lat_fila, longitud=lon_fila, fuente=fuente, actor=actor, reloj=reloj,
                    )
                    resultado_extra["destino_id"] = destino.destino_id
                    resultado_extra["relacion_id"] = relacion.relacion_id
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "valor_documental": destino_texto, "cliente_id": cliente_id, "obra_id": obra_id,
                    "destino_id": resultado_extra.get("destino_id"), "relacion_id": resultado_extra.get("relacion_id"),
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo == "VEHICULO_DESCONOCIDO":
                patente = normalizar_patente_vehiculo(str(decision.get("valor_documental") or ""))
                resolucion = decision.get("tipo_resolucion")
                propuesto = decision.get("tipo_vehiculo_propuesto")
                recibido = str(tipo_vehiculo or "").strip().upper()
                if accion != "REGISTRAR" and recibido:
                    raise ErrorAplicacionDecision("El tipo de vehículo sólo corresponde al registrar.")
                tipo_final = None
                vehiculo_id = None
                patente_canonica_elegida = None
                motivo_rechazo_final = None
                # Bloque VEHÍCULO D1 -- patrón documental->canónico: NUNCA
                # modifica el valor documental (`patente`, arriba, sigue
                # siendo exactamente lo que leyó OCR) ni escribe el CSV --
                # sólo el catálogo (ya existente, sin cambios) y el ledger,
                # que es lo que preserva de forma auditable la asociación
                # documento->vehículo canónico. La operación de "usar
                # operacionalmente" esa patente para el viaje queda para un
                # consumidor futuro del ledger (fuera de alcance de este
                # bloque, ver bitácora).
                if accion in ("USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE"):
                    candidatos_decision = decision.get("candidatos") or []
                    if accion == "USAR_PATENTE_EXISTENTE":
                        if len(candidatos_decision) != 1:
                            raise ErrorAplicacionDecision(
                                "Esta decisión tiene más de una candidata -- use SELECCIONAR_OTRA_PATENTE para indicar cuál."
                            )
                        patente_objetivo = normalizar_patente_vehiculo(str(candidatos_decision[0].get("patente") or ""))
                    else:
                        patente_objetivo = normalizar_patente_vehiculo(str(patente_elegida or ""))
                        if not patente_objetivo:
                            raise ErrorAplicacionDecision("Indique la patente canónica elegida.")
                    cargado = cargar_catalogo_vehiculos(catalogo_vehiculos_ruta)
                    vehiculo_canonico = next(
                        (
                            v for v in cargado.homologables()
                            if v.patente_canonica == patente_objetivo
                        ),
                        None,
                    )
                    if vehiculo_canonico is None:
                        raise ErrorAplicacionDecision("La patente indicada no existe o no está confirmada/activa.")
                    vehiculo_id = vehiculo_canonico.vehiculo_id
                    patente_canonica_elegida = vehiculo_canonico.patente_canonica
                    tipo_final = vehiculo_canonico.tipo
                    resultado_extra.update({
                        "vehiculo_id": vehiculo_id, "patente_canonica": patente_canonica_elegida,
                        "tipo_vehiculo": tipo_final,
                    })
                elif accion == "NO_REGISTRAR":
                    # Preserva, si se entrega, el motivo humano del rechazo
                    # (p. ej. "ERROR_DOCUMENTAL_MANDANTE") -- puramente
                    # informativo en el ledger, nunca obligatorio (no rompe
                    # la firma ya usada por Desktop hoy).
                    motivo_rechazo_final = str(motivo_rechazo).strip() if motivo_rechazo else None
                if accion == "REGISTRAR":
                    if resolucion == "INEQUIVOCO" and propuesto in {"TRACTO", "CARRO"}:
                        if recibido and recibido != propuesto:
                            raise ErrorAplicacionDecision("El tipo recibido contradice el tipo documental inequívoco.")
                        tipo_final = str(propuesto)
                    elif resolucion == "REQUIERE_CONFIRMACION_HUMANA":
                        if recibido not in {"TRACTO", "CAMION_RIGIDO"}:
                            raise ErrorAplicacionDecision("Seleccione Tracto o Camión rígido para registrar esta patente.")
                        tipo_final = recibido
                    else:
                        raise ErrorAplicacionDecision("La decisión no contiene una clasificación de vehículo segura.")
                    cargado = cargar_catalogo_vehiculos(catalogo_vehiculos_ruta)
                    existente = next((v for v in cargado.homologables() if v.patente_canonica == patente), None)
                    if existente is not None:
                        if existente.tipo != tipo_final:
                            raise ErrorAplicacionDecision("La patente ya existe con un tipo diferente.")
                        vehiculo = existente
                    else:
                        vehiculo = confirmar_vehiculo(
                            catalogo_vehiculos_ruta, patente=patente,
                            tipo=TipoVehiculo(tipo_final), actor="JAVIER_MBT",
                            fuente_decision=f"DECISION_HUMANA_R3_6:{decision_id}",
                            fecha=reloj(), referencia_hash=decision_id,
                            observaciones=f"Guía {(decision.get('documento') or {}).get('numero_guia', '')}; campo {decision.get('campo', '')}",
                        )
                    vehiculo_id = vehiculo.vehiculo_id
                    resultado_extra.update({"vehiculo_id": vehiculo_id, "tipo_vehiculo": tipo_final})
                # Bloque VEHÍCULO E3 -- el RUT del chofer del documento se
                # persiste en el ledger para que una decisión humana
                # aplicada aquí pueda reconocerse después como evidencia
                # de "qué vehículo es de este chofer" en otra guía del
                # mismo RUT (`_patentes_por_decision_humana_de_rut`).
                rut_chofer_ledger = ""
                try:
                    from atlas_core.revalidacion_documental import _leer_filas as _leer_filas_veh

                    _numero_guia_veh = str((decision.get("documento") or {}).get("numero_guia", ""))
                    _fila_veh = next(
                        (f for f in _leer_filas_veh(dataset) if str(f.get("numero_guia", "")) == _numero_guia_veh),
                        None,
                    )
                    if _fila_veh is not None:
                        rut_chofer_ledger = str(_fila_veh.get("rut_chofer", "") or "")
                except (OSError, ValueError, ImportError):
                    rut_chofer_ledger = ""
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion,
                    # El histórico de este bloque siempre registró `JAVIER_MBT`
                    # para las confirmaciones humanas de vehículo; se conserva
                    # ese contrato, pero una auto-aplicación de Atlas
                    # (`ATLAS_AUTOMATICO`) queda distinguible en el ledger.
                    "actor": "ATLAS_AUTOMATICO" if actor == "ATLAS_AUTOMATICO" else "JAVIER_MBT",
                    "fecha": reloj().astimezone(timezone.utc).isoformat(),
                    "documento": decision.get("documento"), "campo": decision.get("campo"),
                    "valor_documental": patente, "vehiculo_id": vehiculo_id,
                    "patente_canonica": patente_canonica_elegida,
                    # Esta marca expresa una confirmación HUMANA de que el
                    # valor impreso/documental y el vehículo operacional son
                    # distintos. No se marca en auto-resolución: OCR !=
                    # canónico por sí solo jamás genera una incidencia.
                    "discrepancia_documental_confirmada": bool(
                        actor != "ATLAS_AUTOMATICO"
                        and accion in ("USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE")
                        and patente_canonica_elegida
                        and patente != patente_canonica_elegida
                    ),
                    "tipo_vehiculo": tipo_final, "motivo_rechazo": motivo_rechazo_final,
                    "rut_chofer": rut_chofer_ledger,
                    "candidatos_previos": decision.get("candidatos") or None,
                    "dataset_sha256": artefacto.get("dataset_sha256"),
                    "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo == "ORIGEN_NO_CONFIRMADO":
                # Bloque ORIGEN D1 -- confirmación humana AUDITABLE de la
                # planta de origen de UN documento/viaje. Nunca modifica
                # plantas.json (sólo lo lee para validar); nunca aprende una
                # asociación chofer->planta ni vehículo->planta. Preserva
                # siempre la evidencia anterior (GPS/documento) -- sólo
                # cambia cuál queda como origen CANÓNICO.
                documento_decision = decision.get("documento") or {}
                numero_guia_decision = str(documento_decision.get("numero_guia") or "")
                if not numero_guia_decision:
                    raise ErrorAplicacionDecision("La decisión no contiene identidad suficiente para confirmar el origen.")

                planta_id_objetivo = None
                if accion == "CONFIRMAR_PLANTA":
                    candidatos_decision = decision.get("candidatos") or []
                    if len(candidatos_decision) != 1:
                        raise ErrorAplicacionDecision(
                            "Esta decisión tiene más de un candidato -- use SELECCIONAR_OTRA_PLANTA para indicar cuál."
                        )
                    planta_id_objetivo = str(candidatos_decision[0].get("planta_id") or "")
                elif accion == "SELECCIONAR_OTRA_PLANTA":
                    planta_id_objetivo = str(planta_id_elegida or "").strip()
                    if not planta_id_objetivo:
                        raise ErrorAplicacionDecision("Debe indicar qué planta corresponde.")

                valor_anterior = None
                planta_confirmada_id = None
                planta_confirmada_nombre = None
                if accion in ("CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA"):
                    plantas_vigentes = CatalogoPlantas(catalogo_plantas_ruta).listar()
                    planta_confirmada = next(
                        (
                            p for p in plantas_vigentes
                            if p.planta_id == planta_id_objetivo
                            and p.estado_calidad == "CONFIRMADA" and p.estado_vigencia == "ACTIVA"
                        ),
                        None,
                    )
                    if planta_confirmada is None:
                        raise ErrorAplicacionDecision("La planta indicada no existe o no está confirmada/activa.")
                    from atlas_core.revalidacion_documental import (
                        _escribir_filas_completas, _leer_filas,
                        derivar_estado_ruta_tras_cambio_origen,
                        invalidar_derivados_ruta,
                        revalidar_ruta_sin_destino_calculado_sin_ocr,
                    )
                    # Microcorrección (Codex, lock común del dataset) -- la
                    # lectura + modificación + reemplazo DIRECTO del
                    # dataset corre bajo el MISMO lock ("revalidacion_
                    # dataset") que ya usan las 23 revalidaciones `_sin_ocr`
                    # y el reproceso persistido Mobile -- nunca uno propio
                    # por operación (ver `mobile.NOMBRE_LOCK_DATASET_
                    # OPERACIONAL`). Se libera ANTES de llamar a
                    # `revalidar_ruta_sin_destino_calculado_sin_ocr` (más
                    # abajo), que adquiere ese MISMO lock por su cuenta --
                    # es un lock de archivo NO reentrante: mantenerlo
                    # tomado ahí adentro haría fallar esa llamada en seco.
                    # El lock EXTERIOR ("aplicar_decision_obra", ver arriba)
                    # no cambia: sigue protegiendo la transacción lógica
                    # completa de la decisión; orden de adquisición siempre
                    # el mismo (aplicar_decision_obra por fuera,
                    # revalidacion_dataset por dentro, en ventanas
                    # acotadas) -- nunca al revés en ningún caller conocido.
                    with bloqueo_sesion(actual, "revalidacion_dataset"):
                        filas_dataset = _leer_filas(dataset)
                        fila_objetivo = next(
                            (f for f in filas_dataset if str(f.get("numero_guia", "")) == numero_guia_decision), None,
                        )
                        if fila_objetivo is None:
                            raise ErrorAplicacionDecision("No se encontró el documento de esta decisión en el dataset vigente.")
                        # Bloque CONSISTENCIA OPERACIONAL -- snapshot COMPLETO
                        # de la fila ANTES de mutarla: si algo falla después
                        # de escribir, el revert (ver el `except` general más
                        # abajo) ya no restaura los 10 archivos de `respaldos`
                        # a ciegas para el dataset -- calcula el delta EXACTO
                        # de columnas que ESTA rama cambió (comparando este
                        # snapshot contra la fila ya escrita) y sólo las
                        # revierte si, releyendo fresco, siguen siendo
                        # exactamente lo que esta rama escribió.
                        snapshot_fila_antes = dict(fila_objetivo)
                        valor_anterior = {
                            "planta_origen_id": fila_objetivo.get("planta_origen_id", ""),
                            "planta_origen_nombre": fila_objetivo.get("planta_origen_nombre", ""),
                            "origen_determinado_por": fila_objetivo.get("origen_determinado_por", ""),
                            "evidencia_origen": fila_objetivo.get("evidencia_origen", ""),
                        }
                        # Bloque R2.5 -- INVARIANTE DE INVALIDACIÓN (misma regla
                        # que la rama DESTINO_NO_RESUELTO, aplicada al ORIGEN):
                        # si la planta canónica realmente CAMBIA de valor y ya
                        # existía una ruta calculada con la planta ANTERIOR, ese
                        # km/tiempo/proveedor describe un origen que ya no es el
                        # vigente y deja de ser publicable de inmediato --
                        # `derivar_estado_ruta_tras_cambio_origen` (abajo) sólo
                        # cubre el caso en que el origen se determina por
                        # primera vez (nunca invalida un valor ya calculado), así
                        # que un cambio de planta real necesita este paso
                        # adicional, con el mismo mecanismo determinista ya
                        # usado por la rama de destino para recalcular.
                        planta_realmente_cambia = (
                            str(valor_anterior["planta_origen_id"]).strip()
                            and str(valor_anterior["planta_origen_id"]).strip() != planta_confirmada.planta_id
                        )
                        habia_ruta_calculada = bool(str(fila_objetivo.get("distancia_km", "")).strip())
                        if planta_realmente_cambia and habia_ruta_calculada:
                            fila_objetivo.update(invalidar_derivados_ruta())
                        # La evidencia GPS/documental original NUNCA se borra --
                        # queda íntegra en `motivo_origen_gps`/`evidencia_telemetria`/
                        # etc., columnas que este bloque no toca. Sólo cambian
                        # las 4 columnas de origen canónico.
                        fila_objetivo["planta_origen_id"] = planta_confirmada.planta_id
                        fila_objetivo["planta_origen_nombre"] = planta_confirmada.nombre
                        fila_objetivo["origen_determinado_por"] = FUENTE_ORIGEN_CONFIRMACION_HUMANA
                        fila_objetivo["evidencia_origen"] = f"DECISION_HUMANA:{decision_id}"
                        # Bloque OBSERVABILIDAD D1 -- si el destino de este
                        # mismo documento sigue sin resolver, `estado_ruta`/
                        # `motivo_ruta` dejan de describir el origen que
                        # acaba de confirmarse (caso real 464717) y pasan a
                        # expresar el bloqueo de destino vigente. Nunca llama
                        # ORS/geocodificación, nunca fuerza RUTA_CALCULADA.
                        fila_objetivo.update(derivar_estado_ruta_tras_cambio_origen(fila_objetivo))
                        revert_dataset_info = _calcular_revert_dataset(
                            numero_guia=numero_guia_decision,
                            snapshot_antes=snapshot_fila_antes, snapshot_despues=fila_objetivo,
                        )
                        _escribir_filas_completas(dataset, filas_dataset)
                    if planta_realmente_cambia and habia_ruta_calculada:
                        # Mismo patrón que la rama de destino: con la
                        # dependencia base ya reemplazada y los derivados ya
                        # invalidados, se intenta recalcular de inmediato con
                        # el mecanismo determinista ya existente -- nunca
                        # inventa, nunca fuerza RUTA_CALCULADA; si no puede,
                        # la fila queda genuinamente vacía (nunca con un
                        # valor stale) hasta el próximo ciclo de
                        # reconciliación.
                        try:
                            revalidar_ruta_sin_destino_calculado_sin_ocr(
                                ruta_dataset=dataset, carpeta_catalogos=catalogos,
                                proveedor_rutas=proveedor_rutas, proveedor_rutas_fallback=proveedor_rutas_fallback,
                                guias_objetivo={numero_guia_decision},
                            )
                        except (OSError, ValueError):
                            # El recálculo inmediato es una mejora aditiva --
                            # si falla, el origen/la invalidación ya quedaron
                            # persistidos arriba; el próximo ciclo de
                            # reconciliación natural lo reintenta.
                            pass
                    planta_confirmada_id = planta_confirmada.planta_id
                    planta_confirmada_nombre = planta_confirmada.nombre
                    resultado_extra["planta_id"] = planta_confirmada_id
                    resultado_extra["planta_nombre"] = planta_confirmada_nombre
                # NO_PUEDO_DETERMINAR: no se toca el dataset -- sólo queda
                # registrado en el ledger (ver más abajo), lo que basta para
                # que `generar_artefacto` no vuelva a preguntar lo mismo
                # mientras la evidencia no cambie (acción terminal, ver
                # `decisiones_pendientes.generar_artefacto`).

                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(),
                    "documento": decision.get("documento"),
                    "planta_id": planta_confirmada_id, "planta_nombre": planta_confirmada_nombre,
                    "valor_anterior": valor_anterior, "evidencia_previa": decision.get("evidencias"),
                    "candidatos_previos": decision.get("candidatos"),
                    "fuente": FUENTE_ORIGEN_CONFIRMACION_HUMANA if planta_confirmada_id else None,
                    "dataset_sha256": artefacto.get("dataset_sha256"),
                    "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo == "DESTINO_NO_RESUELTO":
                # Bloque R6 A/B/E -- con origen ya resuelto, el documento
                # nunca trajo una dirección de entrega utilizable (o
                # geocodificaba de forma contradictoria/ambigua/genérica).
                # Un humano escribe la dirección real; se valida con el
                # MISMO mecanismo determinista ya existente
                # (`revalidar_ruta_sin_destino_calculado_sin_ocr`, con su
                # rechazo de comuna contradicha/resultado genérico/
                # múltiples ubicaciones intacto) -- nunca se acepta a
                # ciegas lo que el humano escribió. Si la ruta SÍ se
                # calcula, la relación obra<->destino queda registrada y
                # CONFIRMADA en el catálogo ya existente -- documentos
                # futuros de la misma obra resuelven solos, sin volver a
                # preguntar (ver `resolver_obra_destino_confirmada_global`,
                # ya usado por `decision_destino_para_obra_registrada`).
                documento_decision = decision.get("documento") or {}
                numero_guia_decision = str(documento_decision.get("numero_guia") or "")
                if not numero_guia_decision:
                    raise ErrorAplicacionDecision("La decisión no contiene identidad suficiente para resolver el destino.")
                ruta_resuelta = False
                relacion_id_nueva = None
                destino_id_nuevo = None
                obra_id_nuevo = None
                if accion == "REGISTRAR_DIRECCION":
                    direccion_final = str(direccion_manual or "").strip()
                    if not direccion_final:
                        raise ErrorAplicacionDecision("Debe indicar la dirección de entrega.")
                    # Bloque OBRA AUSENTE (Codex 472477) -- `nombre_obra_
                    # manual` sólo tiene sentido cuando ESTA decisión marcó
                    # `contexto.obra_ausente` (el propio campo de obra
                    # nunca se extrajo -- ver `_obra_esta_ausente`). Un
                    # texto de obra documental REAL, por raro que sea,
                    # sigue su propio camino (`OBRA_DESCONOCIDA`) -- nunca
                    # se relaja ni se corrige "de paso" aquí.
                    obra_ausente_decision = bool((decision.get("contexto") or {}).get("obra_ausente"))
                    nombre_obra_final = str(nombre_obra_manual or "").strip()
                    if nombre_obra_final and not obra_ausente_decision:
                        raise ErrorAplicacionDecision(
                            "nombre_obra_manual sólo aplica cuando la obra está ausente en esta decisión "
                            "-- un texto de obra documental existente se corrige vía OBRA_DESCONOCIDA."
                        )
                    # Bloque REGISTRO_DIRECCION CONTEXTO -- caso real 472640
                    # (LAS VIOLETAS 55, DSI UNDERGROUND CHILE SPA): la
                    # comuna/localidad NUNCA se escribe dentro de este mismo
                    # campo (mezclaría calle con sector/comuna, ver
                    # `resolver_destino_entrega`) -- viaja aparte, opcional,
                    # sólo cuando Atlas no pudo resolverla sola. Bloque
                    # COMUNA/LOCALIDAD EDITABLE (caso real 473545): Desktop
                    # pide el campo SIEMPRE -- precargado con `decision.
                    # contexto.comuna_sugerida` cuando existe, editable, para
                    # que una sugerencia incorrecta de Atlas nunca quede
                    # inmutable frente a evidencia documental contraria. Si
                    # el humano la escribe, tiene prioridad
                    # sobre la resolución automática, pero nunca la
                    # reemplaza si viene vacía -- `revalidar_ruta_sin_
                    # destino_calculado_sin_ocr` resuelve sola en ese caso.
                    comuna_final = str(comuna_manual or "").strip()
                    # Caso real 482909: «CAUTIN» (una provincia) quedó como
                    # comuna CONFIRMADA de un destino del catálogo. Sólo una
                    # comuna oficial puede confirmarse.
                    if comuna_final:
                        from atlas_core.territorio_chile import normalizar_comuna
                        if normalizar_comuna(comuna_final).estado not in ("EXACTA", "NORMALIZADA_SEGURA"):
                            raise ErrorAplicacionDecision(
                                f"«{comuna_final}» no es una comuna oficial de Chile; indique la comuna "
                                "(no la provincia, región o ciudad genérica).")
                    from atlas_core.revalidacion_documental import (
                        _escribir_filas_completas, _leer_filas,
                        invalidar_derivados_ruta,
                        revalidar_ruta_sin_destino_calculado_sin_ocr,
                    )
                    # Microcorrección (Codex, lock común del dataset) --
                    # mismo patrón que la rama de origen más arriba: la
                    # escritura DIRECTA corre bajo "revalidacion_dataset",
                    # liberado ANTES de `revalidar_ruta_sin_destino_
                    # calculado_sin_ocr` (que lo adquiere por su cuenta --
                    # lock no reentrante).
                    with bloqueo_sesion(actual, "revalidacion_dataset"):
                        filas_dataset = _leer_filas(dataset)
                        coincidentes = _filas_de_documento(filas_dataset, documento_decision)
                        if len(coincidentes) != 1:
                            # Identidad de fila (fix 38ac3dc): nunca "la primera" de varias.
                            raise ErrorAplicacionDecision(
                                "No se encontró el documento de esta decisión en el dataset vigente."
                                if not coincidentes else
                                "La decisión coincide con más de un documento del dataset; no se aplica.")
                        fila_objetivo = coincidentes[0]
                        # Las lecturas posteriores siguen EXACTAMENTE esta fila.
                        documento_decision = {**documento_decision, "archivo": str(fila_objetivo.get("archivo", ""))}
                        # Bloque CONSISTENCIA OPERACIONAL -- snapshot antes de
                        # mutar (ver la rama de origen, arriba, para el
                        # detalle completo del mecanismo de revert).
                        snapshot_fila_antes = dict(fila_objetivo)
                        # Bloque R2.5 -- INVARIANTE DE INVALIDACIÓN: la dirección
                        # nueva reemplaza la que faltaba/contradecía, así que
                        # TODO lo que dependía de la dirección ANTERIOR (km,
                        # tiempo, proveedor, etiqueta geocodificada, comuna/
                        # región -- no sólo estado_ruta/motivo_ruta/estado_
                        # entrega, como antes de este bloque) deja de ser
                        # publicable de inmediato -- caso real 464264: sin esto,
                        # 546,8 km / 10 h 22 min calculados para el destino
                        # ANTERIOR sobrevivían indefinidamente si la
                        # geocodificación del destino nuevo quedaba ambigua/
                        # pendiente. `revalidar_ruta_sin_destino_calculado_
                        # sin_ocr` decide desde cero, con la dependencia ya
                        # limpia, si esta dirección sí geocodifica de forma
                        # confiable -- nunca inventa un resultado.
                        fila_objetivo.update(invalidar_derivados_ruta())
                        fila_objetivo["despachar_a_crudo"] = direccion_final
                        revert_dataset_info = _calcular_revert_dataset(
                            numero_guia=numero_guia_decision,
                            snapshot_antes=snapshot_fila_antes, snapshot_despues=fila_objetivo,
                        )
                        _escribir_filas_completas(dataset, filas_dataset)
                    resultado_revalidacion = revalidar_ruta_sin_destino_calculado_sin_ocr(
                        ruta_dataset=dataset, carpeta_catalogos=catalogos, proveedor_rutas=proveedor_rutas,
                        proveedor_rutas_fallback=proveedor_rutas_fallback,
                        comuna_manual_por_guia=(
                            {numero_guia_decision: comuna_final} if comuna_final else None
                        ),
                        # Bloque P0 EVITAR SEGUNDO INTENTO -- caso real
                        # 473545/473880: sin esto, este intento INLINE
                        # barre el dataset COMPLETO (todas las filas sin
                        # `RUTA_CALCULADA`) -- en un lote de varias
                        # decisiones, el inline de la SEGUNDA decisión
                        # volvía a intentar la guía que el inline de la
                        # PRIMERA ya había resuelto/intentado segundos
                        # antes, sin que ningún `guias_excluir_reintento`
                        # lo supiera (esa exclusión sólo protege a la
                        # batería DIFERIDA, no a otros intentos inline del
                        # mismo lote). El propósito documentado de este
                        # intento es dar feedback inmediato sobre ESTA
                        # decisión (`resultado["ruta_resuelta"]`) -- nunca
                        # barrer otras guías (eso es trabajo exclusivo de
                        # la batería diferida/`revalidar_y_regenerar_
                        # reporte`, que sí sigue sin acotar).
                        guias_objetivo={numero_guia_decision},
                    )
                    # Bloque P0 EVITAR SEGUNDO INTENTO -- caso real 473545:
                    # este intento INLINE (arriba) es una consulta externa
                    # real siempre que la fila tenía `planta_origen_id`
                    # (de lo contrario `revalidar_ruta_sin_destino_
                    # calculado_sin_ocr` la salta sola -- ver sus guards --
                    # y esta guía SÍ debe tener su primera oportunidad real
                    # más abajo, en la batería). Se lee `guias_intentadas`
                    # (no `guias_actualizadas`: un RESULTADO_AMBIGUO/fallo
                    # también pagó la consulta externa, aunque no cambie
                    # nada persistido) en vez de inferirlo indirectamente
                    # de `planta_origen_id` -- explícito, no depende de
                    # reconstruir la lógica interna de esa función.
                    guia_con_intento_ruta_en_esta_operacion = numero_guia_decision in (
                        resultado_revalidacion.get("guias_intentadas") or []
                    )
                    # La confirmación humana responde cuál es la dirección,
                    # incluso cuando el proveedor no puede convertirla en
                    # coordenadas. La revalidación limpia sus derivados ante
                    # un fallo técnico; por ello se restaura explícitamente
                    # el valor canónico humano (y su comuna separada) sin
                    # fabricar latitud, longitud, km ni tiempo.
                    # `ruta_resuelta` real ANTES de escribir los campos que
                    # dependen de él (antes se leía el False inicial y se
                    # vaciaban dirección/comuna confirmadas).
                    filas_antes_confirmacion = _leer_filas(dataset)
                    fila_antes_confirmacion = next(
                        (f for f in filas_antes_confirmacion if _es_fila_de_documento(f, documento_decision)), None,
                    )
                    ruta_resuelta = (
                        fila_antes_confirmacion is not None
                        and str(fila_antes_confirmacion.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
                    )
                    with bloqueo_sesion(actual, "revalidacion_dataset"):
                        filas_confirmacion_humana = _leer_filas(dataset)
                        fila_confirmacion_humana = next(
                            (
                                f for f in filas_confirmacion_humana
                                if _es_fila_de_documento(f, documento_decision)
                            ),
                            None,
                        )
                        if fila_confirmacion_humana is None:
                            raise ErrorAplicacionDecision(
                                "No se encontró el documento tras revalidar su dirección confirmada."
                            )
                        fila_confirmacion_humana["direccion_entrega"] = direccion_final if ruta_resuelta else ""
                        if comuna_final:
                            # La comuna confirmada por el humano es identidad del
                            # destino, no un derivado de la ruta: se conserva
                            # aunque la ruta quede pendiente.
                            fila_confirmacion_humana["localidad_entrega"] = comuna_final
                        _escribir_filas_completas(dataset, filas_confirmacion_humana)
                    # Bloque LOGÍSTICA L1 -- `guias_actualizadas` ya NO es un
                    # proxy fiable de "ruta resuelta": desde este bloque
                    # también incluye filas cuyo intento falló pero cuyo
                    # motivo se refrescó (nunca se deja un "No disponible"
                    # silencioso, ver `revalidar_ruta_sin_destino_calculado_
                    # sin_ocr`). `ruta_resuelta` se verifica directo contra el
                    # estado real de la fila tras el intento.
                    filas_tras_intento = _leer_filas(dataset)
                    fila_tras_intento = next(
                        (f for f in filas_tras_intento if _es_fila_de_documento(f, documento_decision)), None,
                    )
                    ruta_resuelta = (
                        fila_tras_intento is not None
                        and str(fila_tras_intento.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value
                    )
                    resultado_extra["ruta_resuelta"] = ruta_resuelta
                    if not ruta_resuelta:
                        resultado_extra["motivo_ruta_tras_intento"] = (
                            fila_tras_intento.get("motivo_ruta", "") if fila_tras_intento is not None else ""
                        )
                    # Bloque R13 -- causa raíz real de "Atlas vuelve a preguntar
                    # un destino que Javier ya confirmó" (casos reales 472099/
                    # VISTA CLARA 2351 CERRILLOS y 472163/VIA MORADA 6480
                    # VITACURA): esta persistencia SÓLO corría dentro de
                    # `else: (ruta_resuelta)` -- si el proveedor de rutas no
                    # podía geocodificar la dirección (una limitación externa,
                    # de terceros), la confirmación humana de la dirección se
                    # perdía por completo: nunca quedaba un Destino/Relación
                    # reutilizable en el catálogo, así que la MISMA dirección
                    # en otra guía (misma u otra obra/cliente) volvía a
                    # preguntarse desde cero. "¿Es correcta esta dirección?"
                    # (una confirmación humana) y "¿el proveedor externo puede
                    # ubicarla?" (una limitación de geocodificación) son dos
                    # preguntas distintas -- la primera debe persistir
                    # siempre que un humano confirme explícitamente, la
                    # segunda sigue gobernando sólo km/tiempo/estado_ruta
                    # (nunca inventados). Se corre siempre que hay dirección
                    # manual, geocodifique o no.
                    contexto_decision = decision.get("contexto") or {}
                    obra_canonica = str(contexto_decision.get("obra_canonica", "")).strip()
                    cliente_canonico_decision = str(contexto_decision.get("cliente_canonico", "")).strip()
                    try:
                        filas_confirmadas = _leer_filas(dataset)
                        fila_confirmada = next(
                            (f for f in filas_confirmadas if _es_fila_de_documento(f, documento_decision)), None,
                        )
                        cliente_objetivo = next(
                            (
                                c for c in CatalogoClientes(catalogo_clientes_ruta).listar()
                                if c.razon_social == cliente_canonico_decision
                            ),
                            None,
                        ) if cliente_canonico_decision else None
                        catalogo_obras = CatalogoObrasDestinos(
                            ruta=catalogo_obras_ruta, ruta_clientes=catalogo_clientes_ruta,
                            ruta_destinos=catalogo_destinos_ruta,
                        )
                        obra_objetivo = next(
                            (
                                o for o in catalogo_obras.listar_obras()
                                if o.nombre_canonico == obra_canonica and o.estado_vigencia == EstadoVigencia.ACTIVO.value
                            ),
                            None,
                        ) if obra_canonica else None
                        if fila_confirmada is not None and cliente_objetivo is not None and obra_objetivo is not None:
                            # Bloque RESOLUCIÓN R16 -- causa raíz de que Vía A
                            # (`resolver_destino_ambiguo_con_evidencia_
                            # inequivoca`, catálogo confirmado) nunca pudiera
                            # actuar en la práctica: esta confirmación NUNCA
                            # persistía latitud/longitud, aunque la fila ya
                            # las tuviera resueltas (revalidada arriba, línea
                            # ~666) -- el destino quedaba "confirmado" sin
                            # ningún punto reutilizable. Sólo se persiste si
                            # la ruta quedó efectivamente calculada (nunca un
                            # centroide degradado ni una coordenada a medias).
                            latitud_confirmada = longitud_confirmada = None
                            if str(fila_confirmada.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                                try:
                                    latitud_confirmada = float(fila_confirmada.get("latitud_entrega") or "")
                                    longitud_confirmada = float(fila_confirmada.get("longitud_entrega") or "")
                                except (TypeError, ValueError):
                                    latitud_confirmada = longitud_confirmada = None
                            destino_creado = CatalogoDestinos(
                                catalogo_destinos_ruta, ruta_clientes=catalogo_clientes_ruta,
                            ).crear_o_reutilizar_global(
                                nombre_destino=fila_confirmada.get("direccion_entrega") or direccion_final,
                                direccion=fila_confirmada.get("direccion_entrega") or direccion_final,
                                comuna=fila_confirmada.get("localidad_entrega", ""),
                                region=fila_confirmada.get("region_entrega", ""),
                                latitud=latitud_confirmada, longitud=longitud_confirmada,
                                fuente=f"DECISION_HUMANA_R6:{decision_id}",
                                estado_calidad=EstadoCalidadDestino.CONFIRMADO,
                                # Contexto de obra: entre destinos equivalentes
                                # desempata sólo una relación ya CONFIRMADA.
                                destinos_obra=tuple(
                                    d.destino_id for d in
                                    catalogo_obras.listar_destinos_confirmados_para_obra(nombre_obra=obra_canonica)
                                ),
                            )
                            evidencia_destino = Evidencia(
                                tipo=TipoEvidencia.GUIA.value,
                                identificador_fuente=numero_guia_decision, referencia_hash=decision_id,
                                campos_observados={
                                    "obra": obra_canonica, "destino": direccion_final,
                                    "decision_id": decision_id, "cliente_id_observado": cliente_objetivo.cliente_id,
                                    "cliente_canonico_observado": cliente_canonico_decision,
                                    "numero_guia": numero_guia_decision,
                                },
                                fecha=reloj().astimezone(timezone.utc).isoformat(),
                                actor_proceso=actor, resultado=ResultadoEvidencia.SOPORTA.value,
                            )
                            resultado_obs = catalogo_obras.registrar_observacion(
                                cliente_id=cliente_objetivo.cliente_id, nombre_obra=obra_canonica,
                                destino_id=destino_creado.destino_id, evidencia=evidencia_destino,
                            )
                            if resultado_obs.relacion is not None:
                                relacion = resultado_obs.relacion
                                if relacion.estado == "PENDIENTE":
                                    relacion = catalogo_obras.confirmar_relacion(
                                        relacion.relacion_id, actor=actor, identificador_fuente=decision_id,
                                    )
                                relacion_id_nueva = relacion.relacion_id
                            destino_id_nuevo = destino_creado.destino_id
                        elif (
                            fila_confirmada is not None and cliente_objetivo is not None
                            and obra_ausente_decision and nombre_obra_final
                        ):
                            # Bloque OBRA AUSENTE (Codex 472477) -- misma
                            # obra_objetivo=None de arriba, pero por la
                            # razón OPUESTA: no es que el nombre no calce
                            # con catálogo, es que nunca hubo nombre
                            # (`obra_canonica` placeholder). Una sola
                            # interacción humana resuelve AMBOS
                            # aprendizajes: registra/canoniza la obra con
                            # el MISMO mecanismo seguro de OBRA_DESCONOCIDA/
                            # REGISTRAR (`registrar_observacion` busca/crea
                            # GLOBALMENTE por nombre -- reutiliza si ya
                            # existe, nunca duplica) y la asocia al destino
                            # de esta misma dirección en un solo paso.
                            # Nunca alía "No encontrado" (placeholder, no
                            # texto documental real) a la obra nueva.
                            latitud_confirmada = longitud_confirmada = None
                            if str(fila_confirmada.get("estado_ruta", "")).strip() == EstadoRuta.RUTA_CALCULADA.value:
                                try:
                                    latitud_confirmada = float(fila_confirmada.get("latitud_entrega") or "")
                                    longitud_confirmada = float(fila_confirmada.get("longitud_entrega") or "")
                                except (TypeError, ValueError):
                                    latitud_confirmada = longitud_confirmada = None
                            destino_creado = CatalogoDestinos(
                                catalogo_destinos_ruta, ruta_clientes=catalogo_clientes_ruta,
                            ).crear_o_reutilizar_global(
                                nombre_destino=fila_confirmada.get("direccion_entrega") or direccion_final,
                                direccion=fila_confirmada.get("direccion_entrega") or direccion_final,
                                comuna=fila_confirmada.get("localidad_entrega", ""),
                                region=fila_confirmada.get("region_entrega", ""),
                                latitud=latitud_confirmada, longitud=longitud_confirmada,
                                fuente=f"DECISION_HUMANA_R6:{decision_id}",
                                estado_calidad=EstadoCalidadDestino.CONFIRMADO,
                            )
                            evidencia_obra_ausente = Evidencia(
                                tipo=TipoEvidencia.GUIA.value,
                                identificador_fuente=numero_guia_decision, referencia_hash=decision_id,
                                campos_observados={
                                    "obra": nombre_obra_final, "obra_documental": obra_canonica,
                                    "destino": direccion_final, "decision_id": decision_id,
                                    "cliente_id_observado": cliente_objetivo.cliente_id,
                                    "cliente_canonico_observado": cliente_canonico_decision,
                                    "numero_guia": numero_guia_decision,
                                },
                                fecha=reloj().astimezone(timezone.utc).isoformat(),
                                actor_proceso=actor, resultado=ResultadoEvidencia.SOPORTA.value,
                            )
                            resultado_obs = catalogo_obras.registrar_observacion(
                                cliente_id=cliente_objetivo.cliente_id, nombre_obra=nombre_obra_final,
                                destino_id=destino_creado.destino_id, evidencia=evidencia_obra_ausente,
                            )
                            if resultado_obs.relacion is not None:
                                relacion = resultado_obs.relacion
                                if relacion.estado == "PENDIENTE":
                                    relacion = catalogo_obras.confirmar_relacion(
                                        relacion.relacion_id, actor=actor, identificador_fuente=decision_id,
                                    )
                                relacion_id_nueva = relacion.relacion_id
                            destino_id_nuevo = destino_creado.destino_id
                            obra_id_nuevo = resultado_obs.obra.obra_id
                            # Bloque OBRA AUSENTE -- la fila documental
                            # nunca traía ningún texto de obra ("No
                            # encontrado", nunca un dato real): rellenar
                            # `obra_destino` con el nombre que el propio
                            # humano acaba de escribir no sobrescribe
                            # ninguna evidencia OCR (no existía) -- mismo
                            # patrón ya usado por `revalidar_obra_destino_
                            # sin_ocr` al reemplazar el texto documental por
                            # el nombre canónico resuelto.
                            with bloqueo_sesion(actual, "revalidacion_dataset"):
                                filas_obra_ausente = _leer_filas(dataset)
                                fila_obra_ausente = next(
                                    (
                                        f for f in filas_obra_ausente
                                        if _es_fila_de_documento(f, documento_decision)
                                    ),
                                    None,
                                )
                                if fila_obra_ausente is not None:
                                    fila_obra_ausente["obra_destino"] = nombre_obra_final
                                    _escribir_filas_completas(dataset, filas_obra_ausente)
                    except (OSError, ValueError, ErrorCatalogoObrasDestinos, ClienteDuplicadoError, DestinoDuplicadoError):
                        # El aprendizaje reutilizable es una mejora
                        # aditiva -- si falla, la ruta de ESTE
                        # documento ya quedó calculada y persistida
                        # arriba; nunca se revierte por esto.
                        pass
                    resultado_extra["destino_id"] = destino_id_nuevo
                    resultado_extra["relacion_id"] = relacion_id_nueva
                    resultado_extra["obra_id"] = obra_id_nuevo
                # NO_PUEDO_DETERMINAR/POSPONER: no tocan el dataset -- el
                # ledger basta para que no vuelva a preguntarse lo mismo
                # mientras la evidencia no cambie.
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "direccion_manual": str(direccion_manual or "").strip() if accion == "REGISTRAR_DIRECCION" else None,
                    "comuna_manual": str(comuna_manual or "").strip() if accion == "REGISTRAR_DIRECCION" else None,
                    # Bloque CORRECCIÓN HUMANA TRANSVERSAL -- trazabilidad de
                    # lo que Atlas tenía ANTES de esta aplicación: el texto
                    # documental (`valor_documental`, normalmente vacío para
                    # este tipo) y, cuando la decisión traía una propuesta
                    # B1 confirmable (`contexto.b1_propuesta`), esa propuesta
                    # -- para poder distinguir siempre "Javier confirmó tal
                    # cual" de "Javier corrigió, esto es lo que Atlas había
                    # propuesto" sin depender de que el humano recuerde
                    # escribirlo en ningún otro lado. `None` cuando no había
                    # nada que preceder (dirección nunca antes propuesta).
                    "valor_documental_anterior": str(decision.get("valor_documental") or "").strip() or None,
                    "b1_propuesta_anterior": (
                        str((decision.get("contexto") or {}).get("b1_propuesta") or "").strip() or None
                    ),
                    # Bloque OBRA AUSENTE (Codex 472477) -- sólo distinto de
                    # `None` cuando esta misma aplicación registró la obra
                    # (nunca para una guía cuya obra ya venía resuelta).
                    "nombre_obra_manual": (
                        str(nombre_obra_manual or "").strip() if accion == "REGISTRAR_DIRECCION" else None
                    ) or None,
                    "ruta_resuelta": ruta_resuelta, "destino_id": destino_id_nuevo,
                    "relacion_id": relacion_id_nueva, "obra_id": obra_id_nuevo,
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo == "CLIENTE_AUSENTE":
                # Bloque R9 -- el campo cliente está genuinamente vacío
                # (nada que corroborar ni comparar, a diferencia de
                # CLIENTE_DESCONOCIDO/CLIENTE_CANDIDATO/ALIAS_CANDIDATO,
                # que siempre parten de un texto documental). Un humano
                # mirando el documento físico escribe la razón social
                # real -- se confía igual que en CLIENTE_DESCONOCIDO/
                # REGISTRAR (mismo nivel de autoridad: una acción humana
                # explícita, no una inferencia).
                documento_decision = decision.get("documento") or {}
                numero_guia_decision = str(documento_decision.get("numero_guia") or "")
                if not numero_guia_decision:
                    raise ErrorAplicacionDecision("La decisión no contiene identidad suficiente para registrar el cliente.")
                cliente_id_nuevo = None
                if accion == "REGISTRAR_CLIENTE_MANUAL":
                    razon_social_final = str(razon_social_manual or "").strip()
                    if not razon_social_final:
                        raise ErrorAplicacionDecision("Debe indicar la razón social del cliente.")
                    # Bloque URGENTE (atomicidad) -- validaciones de sólo
                    # LECTURA (nunca escriben nada) primero, ANTES de
                    # tocar el catálogo -- así, si el documento de esta
                    # decisión ya no existe en el dataset vigente, la
                    # excepción se lanza sin haber creado ningún cliente
                    # nuevo. No elimina por completo la ventana entre
                    # "catálogo ya escrito" y "CSV/ledger todavía no" (la
                    # mutación de la fila necesita el cliente ya creado),
                    # pero sí evita la escritura de catálogo cuando la
                    # falla es detectable de antemano -- corrección
                    # mínima, no un framework de transacciones.
                    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas
                    # Microcorrección (Codex, lock común del dataset) -- sin
                    # ningún revalidador `_sin_ocr` anidado en esta rama, se
                    # envuelve toda la lectura+modificación+reemplazo (la
                    # creación del cliente, entre medio, es un recurso
                    # distinto -- catálogo, no dataset -- y queda protegida
                    # igual, sin riesgo de reentrada).
                    with bloqueo_sesion(actual, "revalidacion_dataset"):
                        filas_dataset = _leer_filas(dataset)
                        fila_objetivo = next(
                            (f for f in filas_dataset if str(f.get("numero_guia", "")) == numero_guia_decision), None,
                        )
                        if fila_objetivo is None:
                            raise ErrorAplicacionDecision("No se encontró el documento de esta decisión en el dataset vigente.")
                        # Bloque CONSISTENCIA OPERACIONAL -- snapshot antes de
                        # mutar (ver la rama de origen, más arriba, para el
                        # detalle completo del mecanismo de revert).
                        snapshot_fila_antes = dict(fila_objetivo)
                        rut_valido = normalizar_rut_cliente_o_vacio(rut_manual or "")
                        catalogo_clientes = CatalogoClientes(catalogo_clientes_ruta)
                        try:
                            cliente_creado = catalogo_clientes.crear(
                                razon_social=razon_social_final, fuente=f"DECISION_HUMANA_R9:{decision_id}",
                                rut=rut_valido, estado_calidad=EstadoCalidadCliente.CONFIRMADO,
                            )
                        except ClienteDuplicadoError:
                            cliente_creado = next(
                                (
                                    c for c in catalogo_clientes.listar()
                                    if c.nombre_normalizado == normalizar_nombre_cliente(razon_social_final)
                                ),
                                None,
                            )
                            if cliente_creado is None:
                                raise
                        cliente_id_nuevo = cliente_creado.cliente_id
                        resultado_extra["cliente_id"] = cliente_id_nuevo
                        fila_objetivo["cliente"] = cliente_creado.razon_social
                        motivos_fila = {
                            m.strip() for m in str(fila_objetivo.get("motivos_revision_documento", "")).split("|") if m.strip()
                        }
                        motivos_fila.discard("CLIENTE_AUSENTE")
                        fila_objetivo["motivos_revision_documento"] = " | ".join(sorted(motivos_fila))
                        fila_objetivo["indicador_revision"] = "REVISAR" if any(
                            m not in MOTIVOS_NO_BLOQUEANTES for m in motivos_fila
                        ) else "OK"
                        fila_objetivo["estado_documental"] = "REQUIERE_REVISION" if fila_objetivo["indicador_revision"] == "REVISAR" else "OK"
                        revert_dataset_info = _calcular_revert_dataset(
                            numero_guia=numero_guia_decision,
                            snapshot_antes=snapshot_fila_antes, snapshot_despues=fila_objetivo,
                        )
                        _escribir_filas_completas(dataset, filas_dataset)
                # NO_PUEDO_DETERMINAR/POSPONER: no tocan el dataset.
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "razon_social_manual": str(razon_social_manual or "").strip() if accion == "REGISTRAR_CLIENTE_MANUAL" else None,
                    "cliente_id": cliente_id_nuevo,
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo in {"CHOFER_DESCONOCIDO", "CHOFER_CANDIDATO"}:
                # Resolver humano de identidad de chofer. El catálogo simple
                # es la fuente que ya consume el revalidador automático; esta
                # rama sólo agrega evidencia humana explícita, jamás elige un
                # candidato por similitud ni modifica el texto documental.
                nombre_documental = str(decision.get("valor_documental", "")).strip()
                evidencia_rut = next(
                    (str(e.get("valor", "")).strip() for e in decision.get("evidencias", [])
                     if isinstance(e, dict) and e.get("tipo") == "RUT_DOCUMENTAL"),
                    "",
                )
                rut_documental = evidencia_rut or str(rut_manual or "").strip()
                validacion = validar_rut_chileno(rut_documental)
                if not nombre_documental:
                    raise ErrorAplicacionDecision("La decisión no contiene nombre documental de chofer.")
                chofer_confirmado = None
                if tipo == "CHOFER_DESCONOCIDO" and accion == "REGISTRAR":
                    if validacion.estado != EstadoValidacion.VALIDO:
                        raise ErrorAplicacionDecision("Registrar un chofer nuevo exige un RUT documental válido.")
                    catalogo_choferes = cargar_catalogo_json(catalogo_choferes_ruta)
                    clave = normalizar_rut(validacion.valor)
                    existente = buscar_chofer_por_rut(catalogo_choferes, validacion.valor)
                    if existente is not None:
                        nombre_existente = str(existente.get("nombre", "")).strip()
                        if nombre_existente != nombre_documental:
                            raise ErrorAplicacionDecision("El RUT ya pertenece a otro chofer del catálogo.")
                    else:
                        catalogo_choferes[clave] = {
                            "nombre": nombre_documental, "rut": validacion.valor,
                            "aliases": [], "activo": True,
                            "fuente": f"DECISION_HUMANA:{decision_id}",
                        }
                        escribir_json_atomico(catalogo_choferes_ruta, catalogo_choferes)
                    chofer_confirmado = {"rut": validacion.valor, "nombre": nombre_documental}
                elif tipo == "CHOFER_CANDIDATO" and accion == "CONFIRMAR":
                    seleccionado = str(rut_chofer_elegido or "").strip()
                    candidatos = decision.get("candidatos") or []
                    if not seleccionado and len(candidatos) == 1:
                        seleccionado = str(candidatos[0].get("rut", "")).strip()
                    if not seleccionado:
                        raise ErrorAplicacionDecision("Indique el RUT del chofer candidato confirmado.")
                    catalogo_choferes = cargar_catalogo_json(catalogo_choferes_ruta)
                    elegido = buscar_chofer_por_rut(catalogo_choferes, seleccionado)
                    if elegido is None or elegido.get("activo", True) is not True:
                        raise ErrorAplicacionDecision("El chofer candidato indicado no existe o no está activo.")
                    chofer_confirmado = {"rut": seleccionado, "nombre": str(elegido.get("nombre", "")).strip()}
                    if chofer_confirmado["nombre"] and chofer_confirmado["nombre"] != nombre_documental:
                        for clave, registro in catalogo_choferes.items():
                            if registro is elegido:
                                registrar_alias_seguro(catalogo_choferes_ruta, str(clave), nombre_documental)
                                break
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "campo": "chofer", "valor_documental": nombre_documental,
                    "rut_documental": rut_documental,
                    "chofer_confirmado": chofer_confirmado,
                    "candidatos_previos": decision.get("candidatos") or [],
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
                if chofer_confirmado:
                    resultado_extra["chofer"] = chofer_confirmado
            elif tipo == "CLIENTE_DESCONOCIDO":
                # MOTOR DE EVIDENCIA FASE 3 -- primera aplicación real para
                # este tipo (antes sólo UX preparatoria). Mismo patrón que
                # OBRA_DESCONOCIDA: REGISTRAR crea la entidad; el valor
                # documental (`cliente` en el CSV) nunca se toca.
                razon_social_doc = str(decision.get("valor_documental", "")).strip()
                rut_doc = rut_documental_de_decision_cliente(decision)
                if not razon_social_doc:
                    raise ErrorAplicacionDecision("La decisión no contiene una razón social documental.")
                cliente_id_nuevo = None
                if accion == "REGISTRAR":
                    rut_valido = normalizar_rut_cliente_o_vacio(rut_doc)
                    catalogo_clientes = CatalogoClientes(catalogo_clientes_ruta)
                    try:
                        cliente_creado = catalogo_clientes.crear(
                            razon_social=razon_social_doc, fuente=f"DECISION_HUMANA:{decision_id}",
                            rut=rut_valido, estado_calidad=EstadoCalidadCliente.CONFIRMADO,
                        )
                    except ClienteDuplicadoError as error:
                        raise ErrorAplicacionDecision(str(error)) from error
                    cliente_id_nuevo = cliente_creado.cliente_id
                    resultado_extra["cliente_id"] = cliente_id_nuevo
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "valor_documental": razon_social_doc, "rut_documental": rut_doc, "cliente_id": cliente_id_nuevo,
                    "motivo_rechazo": (str(motivo_rechazo).strip() if motivo_rechazo and accion == "NO_REGISTRAR" else None),
                    "evaluacion_evidencia_previa": decision.get("evaluacion_evidencia"),
                    "candidatos_evidencia_previos": decision.get("candidatos_evidencia"),
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo == "CLIENTE_CANDIDATO":
                # R4.8 -- primera aplicación real para este tipo (reservado
                # desde R3.1, sin backend hasta ahora). A diferencia de
                # ALIAS_CANDIDATO/CONFIRMAR_ALIAS, aquí el texto documental
                # ya coincide (difuso o por alias) con el nombre canónico --
                # no hay ningún alias nuevo que aprender, sólo una identidad
                # SIN RUT que un humano corrobora o rechaza. CONFIRMAR nunca
                # escribe el catálogo de clientes (nada que registrar: la
                # entidad ya existe tal cual) -- sólo deja constancia
                # auditable en el ledger, consumida después por
                # `revalidar_cliente_sin_corroborar_sin_ocr` (retira el
                # motivo documental) y por
                # `detectar_decisiones_obra_para_cliente_confirmado_sin_ocr`
                # (encadena, sin OCR, la pregunta de obra/destino que
                # `detectar_decisiones_documento` no pudo generar en su
                # momento por falta de identidad de cliente confirmada --
                # mismo patrón ya usado por R3.4.2 para OBRA_DESCONOCIDA).
                identidad_candidata = decision.get("identidad_resuelta") or {}
                cliente_id_candidato = str(identidad_candidata.get("entidad_id", ""))
                valor_canonico_candidato = str(identidad_candidata.get("valor_canonico", ""))
                valor_documental_cliente = str(decision.get("valor_documental", "")).strip()
                # Bloque CORRECCIÓN HUMANA TRANSVERSAL -- CLIENTE_CANDIDATO
                # tenía el mismo defecto estructural que DESTINO_NO_RESUELTO
                # con propuesta B1: "puedo confirmar/rechazar, pero no
                # indicar el valor correcto". Si Javier escribe el nombre de
                # OTRO cliente (uno que ya existe en el catálogo -- nunca se
                # crea uno nuevo aquí, para eso ya existe CLIENTE_AUSENTE/
                # CLIENTE_DESCONOCIDO), se busca por nombre/alias exacto
                # (`CatalogoClientes.buscar`, el mismo mecanismo ya usado en
                # convergencia) y esa identidad reemplaza al candidato
                # sugerido -- nunca una coincidencia ambigua ni inventada.
                cliente_id_final = cliente_id_candidato
                valor_canonico_final = valor_canonico_candidato
                correccion_cliente = str(cliente_correccion_manual or "").strip()
                if accion == "CONFIRMAR" and correccion_cliente:
                    busqueda_correccion = CatalogoClientes(catalogo_clientes_ruta).buscar(correccion_cliente)
                    if busqueda_correccion.estado != EstadoBusquedaCliente.COINCIDENCIA:
                        raise ErrorAplicacionDecision(
                            "No se encontró un único cliente existente que coincida con el nombre escrito "
                            "-- verifique la razón social, o regístrelo primero como cliente nuevo si de "
                            "verdad no existe todavía."
                        )
                    cliente_id_final = busqueda_correccion.cliente.cliente_id
                    valor_canonico_final = busqueda_correccion.cliente.razon_social
                if accion == "CONFIRMAR" and not cliente_id_final:
                    raise ErrorAplicacionDecision("La decisión no contiene una identidad de cliente candidata.")
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "campo": decision.get("campo"), "valor_documental": valor_documental_cliente,
                    "cliente_id": cliente_id_final if accion == "CONFIRMAR" else None,
                    "valor_canonico": valor_canonico_final if accion == "CONFIRMAR" else None,
                    "discrepancia_documental_confirmada": bool(
                        actor != "ATLAS_AUTOMATICO" and accion == "CONFIRMAR"
                        and valor_documental_cliente and valor_canonico_final
                        and valor_documental_cliente != valor_canonico_final
                    ),
                    "contexto_incidencia": valor_canonico_final if accion == "CONFIRMAR" else None,
                    "motivo_rechazo": (str(motivo_rechazo).strip() if motivo_rechazo and accion == "NO_CONFIRMAR" else None),
                    # Trazabilidad: qué candidato proponía Atlas ANTES de
                    # esta aplicación, y qué escribió Javier si corrigió.
                    "cliente_id_candidato_anterior": cliente_id_candidato or None,
                    "cliente_correccion_manual": correccion_cliente or None,
                    "candidatos_previos": decision.get("candidatos"),
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
                if accion == "CONFIRMAR":
                    resultado_extra["cliente_id"] = cliente_id_final
                    # R4.8 -- encadena, sin OCR, la pregunta de obra/destino
                    # que `detectar_decisiones_documento` no pudo generar en
                    # su momento por falta de identidad de cliente confirmada
                    # (mismo patrón ya usado por OBRA_DESCONOCIDA/REGISTRAR
                    # más arriba, vía `decision_siguiente`): ahora que un
                    # humano confirmó la identidad, se relee ÚNICAMENTE la
                    # fila ya persistida de ESTE documento (numero_guia) --
                    # nunca OCR -- y se reutiliza el mismo motor de
                    # `_decisiones_obra_para_cliente` (Bloque OBRA_DESCONOCIDA/
                    # DESTINO_SIN_CONFIRMAR) que ya usa la detección inicial.
                    numero_guia_doc = str((decision.get("documento") or {}).get("numero_guia") or "")
                    if numero_guia_doc:
                        from atlas_core.revalidacion_documental import _leer_filas
                        try:
                            candidato_confirmado = CatalogoClientes(catalogo_clientes_ruta).obtener(cliente_id_final)
                        except ClienteNoEncontradoError:
                            candidato_confirmado = None
                        fila_guia = next(
                            (f for f in _leer_filas(dataset) if str(f.get("numero_guia", "")) == numero_guia_doc), None,
                        )
                        if candidato_confirmado is not None and fila_guia is not None:
                            siguientes = _decisiones_obra_para_cliente(
                                carpeta=catalogos, cliente_id=candidato_confirmado.cliente_id,
                                cliente_razon_social=candidato_confirmado.razon_social,
                                cliente_aliases=candidato_confirmado.aliases,
                                obra_texto=str(fila_guia.get("obra_destino", "")).strip(),
                                despachar_a_documental=str(fila_guia.get("despachar_a_crudo", "")).strip(),
                                comunes={
                                    "archivo": str((decision.get("documento") or {}).get("archivo", "")),
                                    "numero_guia": numero_guia_doc,
                                    "numero_transporte": str((decision.get("documento") or {}).get("numero_transporte", "")),
                                },
                            )
                            decision_siguiente = siguientes[0] if siguientes else None
            elif tipo == "ALIAS_CANDIDATO":
                # MOTOR DE EVIDENCIA FASE 3: CONFIRMAR_ALIAS ahora hace 3
                # cosas donde antes no hacía ninguna (era sólo UX
                # preparatoria) -- (1) vincula el alias documental al
                # cliente ya identificado por RUT exacto (mismo mecanismo
                # ya usado por confirmaciones manuales anteriores,
                # `CatalogoClientes.agregar_alias`); (2) registra una
                # `ConfirmacionIdentidad` (aprendizaje operacional --
                # FASE 4); (3) como un humano acaba de confirmar
                # explícitamente que el texto documental NO es la entidad
                # real, registra una Incidencia Documental -- el documento
                # nunca se toca, sólo queda auditado.
                identidad = decision.get("identidad_resuelta") or {}
                if str(identidad.get("catalogo", "")) == "empresas.json":
                    raise ErrorAplicacionDecision(
                        "Esta variante de alias (identidad resuelta contra empresas.json, sin registro "
                        "formal en clientes.json) todavía no se puede confirmar en este bloque."
                    )
                cliente_id_alias = str(identidad.get("entidad_id", ""))
                valor_canonico = str(identidad.get("valor_canonico", ""))
                valor_documental_alias = str(decision.get("valor_documental", "")).strip()
                if accion == "CONFIRMAR_ALIAS":
                    if not cliente_id_alias or not valor_canonico or not valor_documental_alias:
                        raise ErrorAplicacionDecision("La decisión no contiene identidad suficiente para confirmar el alias.")
                    catalogo_clientes = CatalogoClientes(catalogo_clientes_ruta)
                    catalogo_clientes.agregar_alias(cliente_id_alias, valor_documental_alias, modificacion_manual=True)
                    documento_decision = decision.get("documento") or {}
                    rut_ctx = rut_documental_de_decision_cliente(decision) or str(identidad.get("rut", ""))
                    rut_normalizado_ctx = normalizar_rut_cliente_o_vacio(rut_ctx)
                    if rut_normalizado_ctx:
                        AlmacenEvidenciaEntidades(evidencia_entidades_ruta).registrar_confirmacion(
                            dominio="CLIENTE", contexto_clave=rut_normalizado_ctx,
                            valor_documental=valor_documental_alias, valor_confirmado=valor_canonico,
                            identificador_confirmado=cliente_id_alias,
                            numero_guia=str(documento_decision.get("numero_guia", "")),
                            numero_transporte=str(documento_decision.get("numero_transporte", "")),
                            actor=actor, fuente_decision=f"CONFIRMAR_ALIAS:{decision_id}", fecha=reloj(),
                        )
                    incidencia = AlmacenIncidenciasDocumentales(incidencias_documentales_ruta).registrar(
                        contexto=valor_canonico, numero_guia=str(documento_decision.get("numero_guia", "")),
                        numero_transporte=str(documento_decision.get("numero_transporte", "")), campo="cliente",
                        valor_documental=valor_documental_alias, valor_canonico=valor_canonico,
                        tipo_incidencia=TIPO_IDENTIDAD_CLIENTE_INCONSISTENTE,
                        evidencia=("RUT_EXACTO_COINCIDE", f"CONFIRMADO_POR_HUMANO:{decision_id}"),
                        fecha=reloj(), fuente_resolucion="CONFIRMAR_ALIAS", actor=actor, decision_id=decision_id,
                    )
                    resultado_extra["cliente_id"] = cliente_id_alias
                    resultado_extra["incidencia_id"] = incidencia.incidencia_id
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": decision.get("documento"),
                    "valor_documental": valor_documental_alias, "cliente_id": cliente_id_alias if accion == "CONFIRMAR_ALIAS" else None,
                    "valor_canonico": valor_canonico if accion == "CONFIRMAR_ALIAS" else None,
                    # MOTOR DE EVIDENCIA FASE 4 -- trazabilidad completa
                    # exigida por Javier: la evidencia y el nivel de
                    # resultado que motivaron esta aplicación quedan en el
                    # ledger, nunca sólo en la bandeja transitoria. Permite
                    # reconstruir "qué decía la guía" vs "qué usó Atlas" vs
                    # "por qué", incluso mucho después de que la decisión
                    # ya no esté pendiente.
                    "evaluacion_evidencia_previa": decision.get("evaluacion_evidencia"),
                    "candidatos_evidencia_previos": decision.get("candidatos_evidencia"),
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            elif tipo == "PESO_VIAJE_IMPLAUSIBLE":
                # CONFIRMAR: el peso documental es real -- se deja en el
                # ledger y `gestor_viajes` deja de marcar ese mismo total.
                # CORREGIR_PESO: Javier escribe el peso real del documento
                # ancla; se reescribe `peso_kg` de ESA fila (mismo patrón de
                # escritura directa con revert por campos que CLIENTE_AUSENTE).
                documento_decision = decision.get("documento") or {}
                archivo_decision = str(documento_decision.get("archivo") or "")
                numero_guia_decision = str(documento_decision.get("numero_guia") or "")
                peso_nuevo = None
                if accion == "CORREGIR_PESO":
                    texto_peso = str(peso_corregido or "").strip().replace(".", "").replace(" ", "")
                    if not texto_peso.isdigit() or int(texto_peso) <= 0:
                        raise ErrorAplicacionDecision("Indique el peso real en kilos, sólo con números (p. ej. 26940).")
                    peso_nuevo = str(int(texto_peso))
                    from atlas_core.credibilidad_campos import NivelCredibilidad, evaluar_credibilidad_peso
                    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas
                    with bloqueo_sesion(actual, "revalidacion_dataset"):
                        filas_dataset = _leer_filas(dataset)
                        fila_objetivo = next(
                            (f for f in filas_dataset if str(f.get("archivo", "")) == archivo_decision), None,
                        )
                        if fila_objetivo is None:
                            raise ErrorAplicacionDecision("No se encontró el documento de esta decisión en el dataset vigente.")
                        snapshot_fila_antes = dict(fila_objetivo)
                        fila_objetivo["peso_kg"] = peso_nuevo
                        motivos_fila = {
                            m.strip() for m in str(fila_objetivo.get("motivos_revision_documento", "")).split("|") if m.strip()
                        }
                        if evaluar_credibilidad_peso(peso_nuevo).nivel == NivelCredibilidad.CONFIABLE:
                            motivos_fila.discard("PESO_OPERACIONALMENTE_ATIPICO")
                        fila_objetivo["motivos_revision_documento"] = " | ".join(sorted(motivos_fila))
                        fila_objetivo["indicador_revision"] = "REVISAR" if any(
                            m not in MOTIVOS_NO_BLOQUEANTES for m in motivos_fila
                        ) else "OK"
                        fila_objetivo["estado_documental"] = "REQUIERE_REVISION" if fila_objetivo["indicador_revision"] == "REVISAR" else "OK"
                        revert_dataset_info = _calcular_revert_dataset(
                            numero_guia=numero_guia_decision,
                            snapshot_antes=snapshot_fila_antes, snapshot_despues=fila_objetivo,
                        )
                        _escribir_filas_completas(dataset, filas_dataset)
                contexto_peso = decision.get("contexto") or {}
                aplicacion = {
                    "decision_id": decision_id, "tipo": tipo, "accion": accion, "actor": actor,
                    "fecha": reloj().astimezone(timezone.utc).isoformat(), "documento": documento_decision,
                    "numero_transporte_viaje": str(documento_decision.get("numero_transporte") or ""),
                    "peso_total_viaje_kg": str(contexto_peso.get("peso_total_viaje_kg") or ""),
                    "peso_documental": str(decision.get("valor_documental", "")),
                    "peso_corregido": peso_nuevo,
                    "dataset_sha256": artefacto.get("dataset_sha256"), "catalogos_sha256_antes": artefacto.get("catalogos_sha256"),
                }
            else:
                raise ErrorAplicacionDecision("Esta decisión no puede aplicarse en este bloque.")

            ledger.setdefault("aplicaciones", []).append(aplicacion)
            if aplicacion_destino_conjunto is not None:
                # Misma escritura atómica: la pregunta de destino queda
                # respondida en el ledger con su propio decision_id, así
                # `generar_artefacto` nunca la vuelve a publicar.
                ledger["aplicaciones"].append(aplicacion_destino_conjunto)
            escribir_json_atomico(ledger_ruta, ledger)
            # Bloque P0 CÓDIGO CLIENTE -- punto ÚNICO y común de TODA
            # confirmación humana de identidad de CLIENTE: las cuatro
            # ramas (CLIENTE_AUSENTE/CLIENTE_DESCONOCIDO/CLIENTE_CANDIDATO/
            # ALIAS_CANDIDATO) ya convergieron aquí, en el `aplicacion`
            # recién escrito en el ledger -- nunca se duplica esta lógica
            # dentro de cada rama. Sólo aprende si (a) esta aplicación
            # SÍ fijó un `cliente_id` (nunca con NO_REGISTRAR/RECHAZAR/
            # POSPONER, que dejan `cliente_id=None` en `aplicacion`) y
            # (b) el documento vigente trae `codigo_cliente` documental
            # válido -- nunca aprende de una guía sin código. El ledger
            # ya escrito arriba sigue siendo la autoridad y la
            # trazabilidad real: esto sólo persiste una PROYECCIÓN
            # derivada de ese mismo hecho ya auditado, nunca al revés.
            # Nunca falla la aplicación ya confirmada por un problema
            # de este paso puramente complementario.
            if tipo in _TIPOS_IDENTIDAD_CLIENTE:
                cliente_id_confirmado = aplicacion.get("cliente_id")
                if cliente_id_confirmado:
                    codigo_cliente_vigente = _codigo_cliente_vigente(
                        dataset, str((decision.get("documento") or {}).get("archivo", "")),
                    )
                    if codigo_cliente_vigente:
                        from atlas_core.codigo_cliente_destinatario import CatalogoCodigosCliente
                        try:
                            CatalogoCodigosCliente(catalogos / "codigos_cliente.json").confirmar(
                                codigo=codigo_cliente_vigente, cliente_id=str(cliente_id_confirmado),
                                actor=actor, fuente=f"{tipo}:{accion}", reloj=reloj,
                            )
                        except Exception as error:
                            _LOGGER.warning(
                                "No se pudo registrar codigo_cliente->cliente_id (%s): %s: %s",
                                decision_id, type(error).__name__, error,
                            )
            # El revalidador general es deliberadamente conservador y sólo
            # consume catálogo. Después de registrar/confirmar un chofer,
            # ejecutarlo aquí elimina de inmediato el motivo técnico de la
            # guía y evita una tarjeta/estado operacional obsoleto hasta el
            # próximo ciclo masivo.
            if tipo in {"CHOFER_DESCONOCIDO", "CHOFER_CANDIDATO"} and aplicacion.get("chofer_confirmado"):
                from atlas_core.revalidacion_documental import revalidar_chofer_sin_corroborar_por_catalogo_sin_ocr
                resultado_extra["revalidacion_chofer"] = revalidar_chofer_sin_corroborar_por_catalogo_sin_ocr(
                    raiz_atlas=raiz,
                )
            incidencia_confirmada = _emitir_incidencia_documental_confirmada(
                aplicacion=aplicacion, ruta_incidencias=incidencias_documentales_ruta,
                reloj=reloj,
            )
            if incidencia_confirmada is not None:
                resultado_extra["incidencia_documental_id"] = incidencia_confirmada.incidencia_id

            # R3.5/R3.6.2: cualquier revalidación que cambie el dataset debe
            # ocurrir ANTES de publicar la nueva bandeja. Así el artefacto
            # restante nace con los hashes finales del flujo canónico y la
            # siguiente decisión puede aplicarse inmediatamente, sin
            # debilitar la comprobación de obsolescencia realizada al
            # entrar. R3.6.2 añade el disparo cuando REGISTRAR confirma
            # canónicamente una patente -- puede resolver PATENTE_SIN_HOMOLOGAR
            # en cualquier fila del dataset, no sólo en la guía de origen de
            # la decisión (misma política ya vigente para obra/destino).
            # Bloque CIERRE OPERACIONAL D1 -- USAR_PATENTE_EXISTENTE/
            # SELECCIONAR_OTRA_PATENTE también confirman una canónica (sin
            # tocar el valor documental) y ahora `revalidar_patente_sin_homologar_sin_ocr`
            # sabe reconocerlas vía el ledger -- caso real que lo motivó:
            # 464265 (VP6521->VP8521, confirmado por Javier) seguía
            # mostrando PATENTE_SIN_HOMOLOGAR después de confirmarse.
            # P0: cerrar una decision ejecuta la bateria canonica dentro del
            # alcance causal activo (documentos, entidad y viajes afectados).
            # Filtrar cada regla por motivo NO protege las demas guias.
            ACCIONES_TERMINALES_SIN_EFECTO_EN_DATASET = ("POSPONER", "NO_PUEDO_DETERMINAR")
            TIPOS_CON_REGENERACION_DIRECTA = {
                ("ORIGEN_NO_CONFIRMADO", "CONFIRMAR_PLANTA"), ("ORIGEN_NO_CONFIRMADO", "SELECCIONAR_OTRA_PLANTA"),
                ("CLIENTE_AUSENTE", "REGISTRAR_CLIENTE_MANUAL"),
                # Confirmar una relación obra/destino ya identificada sólo
                # puede afectar sus documentos/viaje relacionados. Se
                # revalida focalmente y se publica el reporte versionado en
                # la rama directa de abajo; nunca se abre la batería global.
                ("DESTINO_SIN_CONFIRMAR", "CONFIRMAR"),
                # Peso ya dejó el documento/ledger canónicos; el reporte
                # directo recalcula el viaje sin ejecutar la batería global.
                ("PESO_VIAJE_IMPLAUSIBLE", "CONFIRMAR"),
                ("PESO_VIAJE_IMPLAUSIBLE", "CORREGIR_PESO"),
            }
            requiere_revalidacion_focal = (
                accion not in ACCIONES_TERMINALES_SIN_EFECTO_EN_DATASET
                and (tipo, accion) not in TIPOS_CON_REGENERACION_DIRECTA
                # Registro completo de obra nueva: sólo cambian la obra y su
                # destino -- se revalidan únicamente los documentos/viajes
                # afectados (rama de regeneración directa, más abajo).
                and aplicacion_destino_conjunto is None
            )
            # Bloque P0 REVISIÓN V2 -- PLANIMPACTO AGRUPADO: un caller de
            # LOTE (`aplicar_decisiones_multiples`) puede pedir que ESTA
            # decisión NO dispare su propia pasada completa de
            # `revalidar_y_regenerar_reporte` (~40-60s contra el dataset
            # real, perfilado real del bloque -- ver
            # `atlas_core.aplicacion_multiple`) cuando el caller sabe que va
            # a agregar los mismos insumos (comuna humana / guía a excluir
            # de reintento) de VARIAS decisiones del mismo lote y correr la
            # batería UNA sola vez al final -- nunca N veces por N
            # decisiones. Alcance deliberadamente acotado a los 2 tipos ya
            # auditados para este bloque (`TIPOS_ELEGIBLES_DIFERIR_
            # REVALIDACION_GLOBAL`, ver constante al inicio del módulo):
            # fuera de esos tipos, o si nadie pide diferir
            # (`diferir_revalidacion_global=False`, default), el
            # comportamiento es IDÉNTICO a siempre -- ningún caller
            # existente (Desktop aplicando una tarjeta, cualquier test)
            # puede notar la diferencia. Nunca se salta la escritura
            # canónica (catálogo/dataset directo de la rama del tipo, más
            # arriba) ni el cierre de ledger/bandeja de más abajo -- sólo
            # se difiere la batería de revalidadores globales, que el
            # caller queda obligado a correr (agregada) antes de considerar
            # el lote cerrado.
            diferir_esta_revalidacion = (
                diferir_revalidacion_global
                and requiere_revalidacion_focal
                and tipo in TIPOS_ELEGIBLES_DIFERIR_REVALIDACION_GLOBAL
            )
            if diferir_esta_revalidacion:
                # `numero_guia_decision` sólo existe en el scope de las
                # ramas ORIGEN_NO_CONFIRMADO/DESTINO_NO_RESUELTO/
                # CLIENTE_AUSENTE -- OBRA_DESCONOCIDA (el otro tipo
                # elegible) usa su propia variable local `numero_guia`. Se
                # relee directo desde `decision` (disponible en cualquier
                # rama) para no depender de cuál branch la definió.
                numero_guia_para_plan_impacto = str((decision.get("documento") or {}).get("numero_guia") or "")
                resultado_extra["plan_impacto_diferido"] = {
                    "numero_guia": numero_guia_para_plan_impacto,
                    "comuna_manual": (
                        comuna_final
                        if tipo == "DESTINO_NO_RESUELTO" and accion == "REGISTRAR_DIRECCION" and comuna_final
                        else None
                    ),
                    # Bloque P0 EVITAR SEGUNDO INTENTO -- reemplaza la
                    # condición anterior (inferir del `planta_origen_id`
                    # ANTES de la decisión) por la señal EXPLÍCITA de si
                    # el intento inline de arriba de verdad pagó una
                    # consulta externa para esta guía -- misma intención,
                    # menos frágil (no depende de reconstruir cuándo
                    # `revalidar_ruta_sin_destino_calculado_sin_ocr` se
                    # abstiene internamente).
                    "excluir_reintento_ruta": bool(
                        tipo == "DESTINO_NO_RESUELTO" and accion == "REGISTRAR_DIRECCION"
                        and guia_con_intento_ruta_en_esta_operacion
                    ),
                }
            elif requiere_revalidacion_focal:
                from atlas_core.revalidacion_documental import revalidar_y_regenerar_reporte
                instante = reloj()
                nombre_carpeta = f"reporte_revalidacion_{instante.strftime('%Y%m%d_%H%M%S_%f')}"
                from atlas_core.publicacion_reportes import ruta_reporte_automatico
                reporte_salida = ruta_reporte_automatico(raiz, nombre_carpeta)
                reporte_salida_existia = reporte_salida.exists()
                # Bloque CIERRE DE ORQUESTACIÓN -- si ESTA decisión acaba
                # de escribir una comuna humana (REGISTRAR_DIRECCION), esa
                # misma comuna se reenvía a esta pasada: sin esto, la
                # revalidación de ruta que corre adentro reintentaría
                # geocodificar la MISMA guía sin saber que un candidato ya
                # fue rechazado explícitamente por contradecirla -- ver
                # docstring de `revalidar_y_regenerar_reporte`. Ningún otro
                # tipo/acción tiene una comuna humana que reenviar aquí.
                comuna_manual_por_guia_decision = (
                    {numero_guia_decision: comuna_final}
                    if tipo == "DESTINO_NO_RESUELTO" and accion == "REGISTRAR_DIRECCION" and comuna_final
                    else None
                )
                # Bloque CIERRE DE ORQUESTACIÓN -- caso real "Puerta del Sol
                # 83"/Uruguay 15: si ESTA guía YA tenía `planta_origen_id`
                # antes de esta decisión, el intento inline de arriba (unas
                # líneas más arriba en este mismo bloque) ya fue un intento
                # REAL de ruta con ese mismo origen -- reintentarlo de
                # inmediato aquí, sin evidencia nueva, no es idempotente
                # (ver docstring de `revalidar_ruta_sin_destino_calculado_
                # sin_ocr`: el destino recién CONFIRMADO en catálogo por
                # esta misma decisión puede sesgar la comuna auto-resuelta
                # de forma distinta la segunda vez, reemplazando en
                # silencio un rechazo ya definitivo). Si en cambio la
                # planta seguía VACÍA (caso real 472477: el destino nunca
                # se pudo intentar rutear porque el origen aún no se
                # resolvía), no hay ningún intento previo que proteger --
                # esta guía sí debe tener su primera oportunidad real aquí,
                # justo si la resolución de origen de esta misma pasada
                # acaba de completarla.
                # Bloque P0 EVITAR SEGUNDO INTENTO -- misma señal explícita
                # que el camino diferido (ver `plan_impacto_diferido`
                # arriba): `guia_con_intento_ruta_en_esta_operacion` viene
                # de `guias_intentadas` (consulta externa REALMENTE hecha),
                # no de inferir `planta_origen_id` antes/después.
                guias_excluir_reintento_ruta_decision = (
                    {numero_guia_decision}
                    if (
                        tipo == "DESTINO_NO_RESUELTO" and accion == "REGISTRAR_DIRECCION"
                        and guia_con_intento_ruta_en_esta_operacion
                    )
                    else None
                )
                from atlas_core.progreso_operacion import emitir as _emitir_progreso
                _emitir_progreso("ACTUALIZANDO_INFORME")
                resultado_extra["revalidacion"] = revalidar_y_regenerar_reporte(
                    raiz_atlas=raiz, nombre_carpeta_reporte=nombre_carpeta, reloj=reloj,
                    guias_objetivo=guias_en_alcance(dataset),
                    proveedor_rutas=proveedor_rutas,
                    comuna_manual_por_guia=comuna_manual_por_guia_decision,
                    guias_excluir_reintento_ruta=guias_excluir_reintento_ruta_decision,
                )
                # Bloque CIERRE DE ORQUESTACIÓN -- red de seguridad general:
                # `guias_excluir_reintento_ruta_decision` sólo protege contra
                # un SEGUNDO intento del propio `revalidar_ruta_sin_destino_
                # calculado_sin_ocr`, pero otros revalidadores de la misma
                # batería que también leen `direccion_entrega`/`localidad_
                # entrega`/`estado_ruta` YA persistidos (p. ej. `revalidar_
                # destino_contra_comuna_documental_sin_ocr`, limpieza
                # retroactiva de destinos degradados/absurdos, Bloque F)
                # pueden alcanzar, para la MISMA guía, un veredicto distinto
                # al que el intento inline de arriba ya dejó como resultado
                # definitivo -- caso real "LAS VIOLETAS 55": el intento
                # inline deja `CONFIANZA_INSUFICIENTE`, pero sin localidad
                # ni región (nunca hubo candidato suficiente), esa misma
                # combinación es EXACTAMENTE lo que Bloque F reconoce como
                # `GEOCODIFICACION_DEMASIADO_GENERICA` -- dos clasificadores
                # legítimos, cada uno correcto para su propio propósito
                # (en vivo vs. limpieza retroactiva de datos viejos), en
                # desacuerdo sobre el MISMO resultado fresco. Cuando ya
                # hubo un intento real (mismo criterio que arriba: `planta_
                # origen_id` ya existía antes de esta decisión), el
                # resultado de ESE intento -- no una reinterpretación
                # posterior en la misma respiración -- es la resolución
                # automática ya agotada para esta guía; se restaura tal
                # cual, salvo que la batería haya llegado a completar
                # `RUTA_CALCULADA` (una mejora real, nunca revertida).
                # Nunca toca otros campos (origen, material, motivos
                # documentales) -- sólo los campos derivados de ruta/
                # destino de ESTA guía.
                if guias_excluir_reintento_ruta_decision:
                    from atlas_core.revalidacion_documental import (
                        CAMPOS_DERIVADOS_RUTA,
                        SEPARADOR_MOTIVOS,
                        _escribir_filas_completas as _escribir_filas_post_bateria,
                        _indicadores_documentales_coherentes,
                        _leer_filas as _leer_filas_post_bateria,
                    )
                    with bloqueo_sesion(actual, "revalidacion_dataset"):
                        filas_post_bateria = _leer_filas_post_bateria(dataset)
                        fila_post_bateria = next(
                            (f for f in filas_post_bateria if str(f.get("numero_guia", "")) == numero_guia_decision),
                            None,
                        )
                        if (
                            fila_post_bateria is not None
                            and str(fila_post_bateria.get("estado_ruta", "")).strip() != EstadoRuta.RUTA_CALCULADA.value
                            and fila_tras_intento is not None
                        ):
                            for campo in CAMPOS_DERIVADOS_RUTA:
                                fila_post_bateria[campo] = fila_tras_intento.get(campo, "")
                            motivos_post_bateria = [
                                m for m in str(fila_post_bateria.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS)
                                if m
                            ]
                            indicador_r, documental_r, operacional_r = _indicadores_documentales_coherentes(
                                motivos_post_bateria, str(fila_post_bateria.get("estado_ruta", "")).strip(),
                            )
                            fila_post_bateria["indicador_revision"] = indicador_r
                            fila_post_bateria["estado_documental"] = documental_r
                            fila_post_bateria["estado_operacional"] = operacional_r
                            _escribir_filas_post_bateria(dataset, filas_post_bateria)
            elif (
                (tipo == "ORIGEN_NO_CONFIRMADO" and accion in ("CONFIRMAR_PLANTA", "SELECCIONAR_OTRA_PLANTA"))
                # Bloque R9 -- mismo caso: REGISTRAR_CLIENTE_MANUAL ya
                # escribió el dataset arriba (cliente + motivos_revision_
                # documento/indicador_revision).
                or (tipo == "CLIENTE_AUSENTE" and accion == "REGISTRAR_CLIENTE_MANUAL")
                or (tipo == "PESO_VIAJE_IMPLAUSIBLE" and accion in ("CONFIRMAR", "CORREGIR_PESO"))
                or aplicacion_destino_conjunto is not None
                or (tipo == "DESTINO_SIN_CONFIRMAR" and accion == "CONFIRMAR")
            ):
                if aplicacion_destino_conjunto is not None or (
                    tipo == "DESTINO_SIN_CONFIRMAR" and accion == "CONFIRMAR"
                ):
                    identidad_obra_focal = decision.get("identidad_resuelta") or {}
                    contexto_focal = decision.get("contexto") or {}
                    resultado_extra["revalidacion_focal"] = _revalidar_documentos_registro_conjunto(
                        dataset=dataset, catalogos=catalogos, ledger_ruta=ledger_ruta,
                        numero_guia=str((decision.get("documento") or {}).get("numero_guia") or ""),
                        relacion_id=str(resultado_extra.get("relacion_id") or ""),
                        proveedor_rutas=proveedor_rutas, proveedor_rutas_fallback=proveedor_rutas_fallback,
                        nombres_obra=(
                            # En DESTINO_SIN_CONFIRMAR el valor documental es
                            # la DIRECCIÓN, nunca un nombre de obra.
                            "" if tipo == "DESTINO_SIN_CONFIRMAR" else str(decision.get("valor_documental", "")),
                            str(
                                (evaluacion_registro_conjunto or {}).get("obra", {}).get("nombre", "")
                                or contexto_focal.get("obra_canonica", "")
                                or identidad_obra_focal.get("valor_canonico", "")
                            ),
                        ),
                    )
                # Bloque ORIGEN D1 -- a diferencia de DESTINO_SIN_CONFIRMAR/
                # VEHICULO_DESCONOCIDO, aquí ya sabemos que el dataset
                # cambió (se acaba de escribir arriba, en el bloque de
                # aplicación) -- no hace falta una revalidación condicional
                # que decida si algo cambió, sólo regenerar el reporte con
                # el mecanismo canónico ya existente.
                from atlas_core.almacenamiento_portable import escribir_estado_operacion
                from atlas_core.reporte_viajes import generar_reporte_viajes
                instante = reloj()
                nombre_carpeta = f"reporte_revalidacion_{instante.strftime('%Y%m%d_%H%M%S_%f')}"
                from atlas_core.publicacion_reportes import ruta_reporte_automatico
                reporte_salida = ruta_reporte_automatico(raiz, nombre_carpeta)
                reporte_salida_existia = reporte_salida.exists()
                # Bloque CONSISTENCIA OPERACIONAL, Sección 3 -- publicación
                # VERSIONADA: se captura la huella del dataset justo ANTES
                # de generar el reporte y se vuelve a comprobar justo
                # DESPUÉS -- si otra operación real cambió el dataset
                # mientras `generar_reporte_viajes` corría, este reporte
                # YA NO corresponde al dataset vigente: nunca se publica
                # como `reporte_vigente`. La decisión en sí ya quedó
                # aplicada correctamente (eso no depende de esto); el
                # próximo ciclo natural de reconciliación converge con el
                # dataset ya estable.
                huella_antes_de_reporte = _sha(dataset)
                from atlas_core.progreso_operacion import emitir as _emitir_progreso
                _emitir_progreso("ACTUALIZANDO_INFORME")
                generar_reporte_viajes(
                    dataset, reporte_salida, carpeta_catalogos=catalogos, reloj=lambda: instante,
                    ruta_ledger=ledger_ruta,
                )
                if _sha(dataset) == huella_antes_de_reporte:
                    _emitir_progreso("SINCRONIZANDO_CAMBIOS")
                    ruta_decisiones_operacion = actual / "decisiones_pendientes.json"
                    escribir_estado_operacion(
                        reporte_vigente=reporte_salida, dataset_operacional=dataset,
                        decisiones_pendientes=(ruta_decisiones_operacion if ruta_decisiones_operacion.is_file() else None),
                        raiz=raiz, dataset_sha256=huella_antes_de_reporte,
                    )
                    resultado_extra["reporte_regenerado"] = True
                else:
                    if not reporte_salida_existia and reporte_salida.exists():
                        shutil.rmtree(reporte_salida)
                    resultado_extra["reporte_regenerado"] = False
                    resultado_extra["reporte_no_publicado_motivo"] = "DATASET_AVANZO_DURANTE_GENERACION"

            # Bloque CIERRE DE ORQUESTACIÓN (caso real 472477) --
            # convergencia final tras registrar una dirección de destino:
            # si el documento de ESTA decisión sigue con `MATERIAL_
            # AUSENTE`, se intenta el reproceso focal YA existente
            # (`reprocesar_material_focal_desde_imagen_original` --
            # guiado por guía, abstiene sola si la imagen no existe o el
            # material sigue siendo irrecuperable, nunca inventa nada).
            # Si de verdad recupera material (categoría antes
            # desconocida), se corre la batería completa UNA vez más --
            # una categoría nueva es exactamente lo que puede faltarle a
            # la resolución de origen por categoría para dejar de
            # abstenerse, lo que a su vez puede desbloquear la ruta.
            # Nunca un OCR masivo: sólo esta imagen, sólo si el motivo
            # sigue vigente en el dataset ya escrito arriba.
            # Sólo registrar una dirección aporta la evidencia que justifica
            # reintentar material para la convergencia origen/ruta. Un
            # MATERIAL_AUSENTE coexistente no autoriza OCR para cliente,
            # origen ni otras decisiones ajenas al material.
            numero_guia_para_material = str((decision.get("documento") or {}).get("numero_guia") or "")
            requiere_reproceso_material = (
                tipo == "DESTINO_NO_RESUELTO" and accion == "REGISTRAR_DIRECCION"
            )
            if (
                requiere_reproceso_material
                and numero_guia_para_material
                and accion not in ACCIONES_TERMINALES_SIN_EFECTO_EN_DATASET
            ):
                from atlas_core.procesamiento_masivo import MotivoRevisionDocumento
                from atlas_core.revalidacion_documental import SEPARADOR_MOTIVOS, _leer_filas as _leer_filas_material
                try:
                    filas_para_material = _leer_filas_material(dataset)
                except (OSError, ValueError):
                    filas_para_material = []
                fila_para_material = next(
                    (
                        f for f in filas_para_material
                        if str(f.get("numero_guia", "")).strip() == numero_guia_para_material
                    ),
                    None,
                )
                motivo_material_ausente = MotivoRevisionDocumento.MATERIAL_AUSENTE.value
                if fila_para_material is not None and motivo_material_ausente in [
                    m.strip() for m in str(fila_para_material.get("motivos_revision_documento", "")).split(SEPARADOR_MOTIVOS)
                    if m.strip()
                ]:
                    from atlas_core.revalidacion_documental import reprocesar_material_focal_desde_imagen_original
                    resultado_material_focal = reprocesar_material_focal_desde_imagen_original(
                        raiz_atlas=raiz, numero_guia=numero_guia_para_material,
                    )
                    resultado_extra["material_focal"] = resultado_material_focal
                    if resultado_material_focal.get("aplicado"):
                        from atlas_core.revalidacion_documental import revalidar_y_regenerar_reporte as _revalidar_convergencia
                        instante_convergencia = reloj()
                        nombre_carpeta_convergencia = (
                            f"reporte_convergencia_material_{instante_convergencia.strftime('%Y%m%d_%H%M%S_%f')}"
                        )
                        resultado_extra["revalidacion_tras_material"] = _revalidar_convergencia(
                            raiz_atlas=raiz, nombre_carpeta_reporte=nombre_carpeta_convergencia, reloj=reloj,
                            guias_objetivo=guias_en_alcance(dataset),
                            proveedor_rutas=proveedor_rutas,
                        )

            # Bloque CONSISTENCIA OPERACIONAL, Fase 2 -- checkpoint: los
            # catálogos de identidad ya quedaron en el estado que ESTA
            # decisión -- dispatch directo MÁS toda la cascada de arriba
            # (R11/regeneración directa de reporte, ambas legítimas y
            # canónicas) -- les dejó. Sólo falta la última operación que
            # todavía puede fallar (`generar_artefacto`, justo abajo); si
            # eso falla, el revert compara contra ESTE snapshot -- nunca
            # contra el "antes" del inicio -- para saber si alguno de
            # estos archivos cambió por OTRA operación real DURANTE esa
            # última ventana, y nunca pisarla si así fue.
            snapshot_despues_catalogos = {
                ruta: (ruta.read_bytes() if ruta.exists() else None)
                for ruta in NOMBRES_LOCK_CATALOGOS
            }

            # Bloque REGENERACIÓN B1 -- causa raíz real de que 472037/
            # 472044 perdieran el contexto B1 enriquecido: `artefacto` es
            # la bandeja leída al PRINCIPIO de esta función (antes de
            # aplicar nada) -- si la rama de arriba ya llamó a
            # `revalidar_y_regenerar_reporte` (que republica
            # `decisiones_pendientes.json` en disco, con cualquier
            # hallazgo B1 fresco de OTRAS decisiones), regenerar aquí
            # sobre ese `artefacto` VIEJO y volver a escribir con
            # `generar_artefacto` más abajo descartaba silenciosamente lo
            # que el disco ya tenía -- "usa snapshot/artefacto anterior",
            # exactamente el síntoma reportado. Se relee el archivo justo
            # antes de regenerar -- nunca opera sobre una copia en memoria
            # que pudo quedar desactualizada por una escritura propia de
            # esta misma llamada.
            try:
                artefacto = json.loads(artefacto_ruta.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass  # conserva la copia en memoria si el disco no se puede leer justo ahora
            restantes = regenerar_decisiones_persistidas(
                decisiones=artefacto.get("decisiones", []),
                carpeta_catalogos=catalogos,
                ids_resueltos={decision_id},
                ruta_dataset=dataset,
            )
            if decision_siguiente is not None:
                # R3.4.2: la nueva pregunta de destino entra a la bandeja
                # igual que cualquier otra -- `generar_artefacto` la
                # deduplica/filtra contra el ledger como a cualquier decisión
                # (idempotente; nunca resucita una ya decidida terminalmente).
                restantes.append(decision_siguiente)
            if "revalidacion_focal" in resultado_extra:
                # Sin reconciliación global posterior: las tarjetas que la
                # confirmación focal cambió se publican con el mismo
                # enriquecimiento que `reconciliar_bandeja_decisiones`.
                from atlas_core.revalidacion_documental import enriquecer_decisiones_bandeja
                try:
                    aplicadas_ledger = [
                        a for a in (json.loads(ledger_ruta.read_text(encoding="utf-8")).get("aplicaciones") or [])
                        if isinstance(a, dict)
                    ]
                except (OSError, json.JSONDecodeError, AttributeError):
                    aplicadas_ledger = []
                restantes = enriquecer_decisiones_bandeja(
                    decisiones=restantes, carpeta_catalogos=catalogos, ruta_dataset=dataset,
                    decisiones_aplicadas=aplicadas_ledger,
                )
            bandeja = generar_artefacto(
                ruta_dataset=dataset, carpeta_catalogos=catalogos,
                decisiones=restantes, ruta_salida=artefacto_ruta, reloj=reloj,
            )
            resultado_extra["decisiones_pendientes"] = len(bandeja["decisiones"])
        except Exception:
            # Bloque CONSISTENCIA OPERACIONAL, Fase 2 -- Regla absoluta:
            # NUNCA restaurar una copia completa vieja de un archivo si,
            # desde el snapshot, otro escritor real pudo haberlo
            # modificado -- ni siquiera cuando ese "otro escritor" es la
            # propia cascada de ESTA llamada (`revalidar_y_regenerar_
            # reporte`/la publicación directa de reporte de arriba): sus
            # escrituras son revalidaciones canónicas y atómicas, siempre
            # seguras de conservar (misma filosofía que
            # `reconciliar_estado_derivado`).
            #
            # - dataset: NUNCA se restaura por bytes. El único revert es
            #   por campos propios verificados, para las 3 escrituras
            #   DIRECTAS de esta función (`_revertir_dataset_por_campos`,
            #   no-op si esta llamada no llegó a escribir directo).
            # - `artefacto_ruta` (decisiones_pendientes.json) y
            #   `estado_operacion_ruta`: NUNCA se restauran por bytes --
            #   ya están protegidas por su propio mecanismo desde Fase 1/
            #   la publicación versionada de arriba (o nunca llegaron a
            #   publicarse, atómico).
            # - `ledger_ruta`: único escritor real es esta misma función
            #   (bajo su lock exterior) -- se restaura tal cual, sin lock
            #   adicional.
            # - catálogos de identidad (obras/destinos/vehículos/
            #   clientes/evidencia/incidencias): SÍ son escrituras
            #   DIRECTAS y primarias de esta operación -- se revierten,
            #   bajo el lock PROPIO de cada catálogo, y sólo si su
            #   contenido sigue siendo EXACTAMENTE el que esta operación
            #   dejó justo después del ledger (`snapshot_despues_
            #   catalogos`). Si `snapshot_despues_catalogos` sigue en
            #   `None`, el fallo ocurrió ANTES de ese checkpoint (durante
            #   el propio dispatch) -- nada más tuvo tiempo de tocarlos
            #   todavía, así que restaurar tal cual sigue siendo seguro.
            for ruta, nombre_lock in NOMBRES_LOCK_CATALOGOS.items():
                if snapshot_despues_catalogos is not None:
                    actual_bytes = ruta.read_bytes() if ruta.exists() else None
                    if actual_bytes != snapshot_despues_catalogos.get(ruta):
                        _LOGGER.warning(
                            "Revert abstenido para %s: otra operación lo modificó "
                            "después de esta decisión -- no se pisa ese cambio más nuevo.", ruta,
                        )
                        continue
                with bloqueo_sesion(ruta.parent, nombre_lock):
                    _restaurar(ruta, respaldos[ruta])
            _restaurar(ledger_ruta, respaldos[ledger_ruta])
            _revertir_dataset_por_campos(dataset, actual, revert_dataset_info)
            if reporte_salida is not None and not reporte_salida_existia and reporte_salida.exists():
                shutil.rmtree(reporte_salida)
            raise

        # Bloque REGISTRO_DIRECCION CONTEXTO -- caso real 472640: el
        # mensaje genérico ("revise el detalle del motivo") no le decía a
        # Javier QUÉ faltaba. Estos motivos concretos se corrigen
        # agregando comuna/localidad (campo separado, ver Desktop) --
        # nunca reescribiendo la dirección; el resto de motivos (comuna
        # documental contradicha, fuera de Chile, sin acceso vial) son
        # evidencia real/inmutable y no se resuelven agregando comuna, así
        # que conservan el mensaje genérico.
        MOTIVOS_RUTA_CORREGIBLES_CON_COMUNA = {
            "CONFIANZA_INSUFICIENTE", "GEOCODIFICACION_DEMASIADO_GENERICA",
            "MULTIPLES_UBICACIONES_DISPERSAS", "GEOCODIFICACION_DIRECCION_NO_ENCONTRADA",
        }
        motivo_tras_intento_base = str(
            resultado_extra.get("motivo_ruta_tras_intento", "") or ""
        ).split(":", 1)[0].split("(", 1)[0].strip()
        mensaje_direccion_sin_ruta = (
            "Dirección registrada. Atlas no pudo ubicarla con confianza suficiente "
            "sin conocer la comuna/localidad -- indíquela en el campo separado "
            "\"Comuna/localidad\" y vuelva a confirmar; el resto de la dirección "
            "no hace falta reescribirlo."
            if motivo_tras_intento_base in MOTIVOS_RUTA_CORREGIBLES_CON_COMUNA
            else "Dirección registrada, pero sigue sin poder calcularse una ruta confiable con ella -- revise el detalle del motivo."
        )
        mensajes = {
            ("OBRA_DESCONOCIDA", "REGISTRAR"): "Obra registrada. Atlas podrá reconocerla en documentos futuros.",
            ("OBRA_DESCONOCIDA", "NO_REGISTRAR"): "Decisión guardada. Atlas no registrará esta observación como obra.",
            ("DESTINO_SIN_CONFIRMAR", "CONFIRMAR"): "Destino confirmado. Atlas podrá reconocer esta obra y destino en documentos futuros.",
            ("DESTINO_SIN_CONFIRMAR", "NO_CONFIRMAR"): "Decisión guardada. Atlas no confirmará esta observación como destino.",
            ("VEHICULO_DESCONOCIDO", "REGISTRAR"): "Vehículo registrado. Atlas reconocerá esta patente en documentos futuros.",
            ("VEHICULO_DESCONOCIDO", "NO_REGISTRAR"): "Decisión guardada. Atlas no registrará esta observación como vehículo.",
            ("ORIGEN_NO_CONFIRMADO", "CONFIRMAR_PLANTA"): "Origen confirmado. La planta elegida queda como origen canónico de este viaje.",
            ("ORIGEN_NO_CONFIRMADO", "SELECCIONAR_OTRA_PLANTA"): "Origen confirmado con la planta indicada. Queda como origen canónico de este viaje.",
            ("ORIGEN_NO_CONFIRMADO", "NO_PUEDO_DETERMINAR"): "Decisión guardada. Atlas no volverá a preguntar por este origen mientras la evidencia no cambie.",
            ("VEHICULO_DESCONOCIDO", "USAR_PATENTE_EXISTENTE"): "Patente canónica confirmada. Queda registrada en el historial de este documento sin modificar el valor documental leído.",
            ("VEHICULO_DESCONOCIDO", "SELECCIONAR_OTRA_PATENTE"): "Patente canónica confirmada con la elegida. Queda registrada en el historial de este documento sin modificar el valor documental leído.",
            ("CLIENTE_DESCONOCIDO", "REGISTRAR"): "Cliente registrado. Atlas podrá reconocerlo en documentos futuros.",
            ("CLIENTE_DESCONOCIDO", "NO_REGISTRAR"): "Decisión guardada. Atlas no registrará esta observación como cliente.",
            ("ALIAS_CANDIDATO", "CONFIRMAR_ALIAS"): "Alias confirmado. Atlas reconocerá este texto como la misma entidad en documentos futuros, y queda registrada una Incidencia Documental.",
            ("ALIAS_CANDIDATO", "RECHAZAR"): "Decisión guardada. Atlas no vinculará este texto documental a la entidad sugerida.",
            ("CLIENTE_CANDIDATO", "CONFIRMAR"): "Identidad de cliente confirmada. Atlas dejará de pedir revisión por falta de RUT en este documento.",
            ("CLIENTE_CANDIDATO", "NO_CONFIRMAR"): "Decisión guardada. Atlas no vinculará este documento a la identidad sugerida.",
            ("DESTINO_NO_RESUELTO", "REGISTRAR_DIRECCION"): (
                "Dirección registrada. Ruta calculada y km/tiempo actualizados; Atlas reconocerá esta obra en documentos futuros."
                if resultado_extra.get("ruta_resuelta")
                else mensaje_direccion_sin_ruta
            ),
            ("DESTINO_NO_RESUELTO", "NO_PUEDO_DETERMINAR"): "Decisión guardada. Atlas no volverá a preguntar por este destino mientras la evidencia no cambie.",
            ("CLIENTE_AUSENTE", "REGISTRAR_CLIENTE_MANUAL"): "Cliente registrado. Atlas reconocerá esta razón social en documentos futuros.",
            ("CLIENTE_AUSENTE", "NO_PUEDO_DETERMINAR"): "Decisión guardada. Atlas no volverá a preguntar por este cliente mientras la evidencia no cambie.",
        }
        mensaje = mensajes.get((tipo, accion), "Decisión aplicada.")
        return {"ok": True, "idempotente": False, "accion": accion, **resultado_extra,
                "guias_afectadas":sorted(guias_en_alcance(dataset) or ()), "mensaje": mensaje}


def resolver_patentes_confirmadas_por_ledger(
    ruta_ledger: str | Path,
) -> dict[tuple[str, str, str], str]:
    """Bloque VEHÍCULO D1 (cierre, G1) -- índice de solo lectura del ledger:
    ``(numero_guia, campo, valor_documental)`` -> ``patente_canonica``, sólo
    para aplicaciones ``VEHICULO_DESCONOCIDO`` con ``accion`` en
    {``USAR_PATENTE_EXISTENTE``, ``SELECCIONAR_OTRA_PATENTE``} -- las dos
    acciones que confirman una canónica SIN modificar el valor documental
    leído (ver rama ``VEHICULO_DESCONOCIDO`` de `aplicar_decision_obra`,
    arriba, y su comentario "queda para un consumidor futuro del ledger").

    Este índice ES ese consumidor: quien genera el reporte de viajes
    (`atlas_core.reporte_viajes.generar_reporte_viajes`, vía
    `atlas_core.gestor_viajes.agrupar_viajes(resolver_patente=...)`) lo usa
    para que el VALOR OPERACIONAL consolidado de un viaje sea la patente
    canónica ya decidida, sin tocar nunca el dataset documental
    (`analisis_completo_guias.csv` conserva la evidencia original tal
    cual, igual que `evidencias_documentos` por viaje).

    Nunca incluye `NO_REGISTRAR` (rechazo explícito, sin canónica -- p. ej.
    un error documental del mandante, caso real 464036: ese caso queda
    deliberadamente sin resolución operacional aquí, es responsabilidad de
    un estado terminal todavía no implementado -- ver G2, fuera de
    alcance) ni `REGISTRAR` (esa patente pasa a ser la propia canónica vía
    catálogo -- ya resuelto directamente por la homologación normal, sin
    necesitar este índice). Ausencia/corrupción del ledger se trata como
    "sin confirmaciones" -- nunca bloquea nada aguas abajo."""
    indice: dict[tuple[str, str, str], str] = {}
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return indice
    for aplicacion in ledger.get("aplicaciones", []):
        if aplicacion.get("tipo") != "VEHICULO_DESCONOCIDO":
            continue
        if aplicacion.get("accion") not in ("USAR_PATENTE_EXISTENTE", "SELECCIONAR_OTRA_PATENTE"):
            continue
        patente_canonica = str(aplicacion.get("patente_canonica") or "").strip()
        if not patente_canonica:
            continue
        clave = (
            str((aplicacion.get("documento") or {}).get("numero_guia", "")),
            str(aplicacion.get("campo", "")),
            str(aplicacion.get("valor_documental", "")),
        )
        indice[clave] = patente_canonica
    return indice


def resolver_clientes_confirmados_por_ledger(
    ruta_ledger: str | Path,
) -> dict[str, str]:
    """R4.8 -- índice de solo lectura del ledger análogo a
    `resolver_patentes_confirmadas_por_ledger`: ``numero_guia`` ->
    ``valor_canonico``, sólo para aplicaciones `CLIENTE_CANDIDATO` con
    ``accion=CONFIRMAR``. Único consumidor hoy:
    `atlas_core.revalidacion_documental.revalidar_cliente_sin_corroborar_sin_ocr`,
    para retirar el motivo `CLIENTE_SIN_CORROBORAR` de la fila exacta que
    un humano ya confirmó -- nunca de otras filas con el mismo texto
    documental (la confirmación es por documento, no por texto suelto).
    Ausencia/corrupción del ledger se trata como "sin confirmaciones"."""
    indice: dict[str, str] = {}
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return indice
    for aplicacion in ledger.get("aplicaciones", []):
        if aplicacion.get("tipo") != "CLIENTE_CANDIDATO" or aplicacion.get("accion") != "CONFIRMAR":
            continue
        valor_canonico = str(aplicacion.get("valor_canonico") or "").strip()
        numero_guia = str((aplicacion.get("documento") or {}).get("numero_guia", ""))
        if not valor_canonico or not numero_guia:
            continue
        indice[numero_guia] = valor_canonico
    return indice


def resolver_choferes_confirmados_por_ledger(
    ruta_ledger: str | Path,
) -> dict[str, tuple[str, str]]:
    """Caso real 482136 -- índice de solo lectura del ledger análogo a
    `resolver_clientes_confirmados_por_ledger`: ``numero_guia`` ->
    ``(valor_documental, rut_confirmado)`` para las aplicaciones
    `CHOFER_CANDIDATO`/`CHOFER_DESCONOCIDO` que fijaron un
    ``chofer_confirmado`` (CONFIRMAR/REGISTRAR). Único consumidor:
    `revalidar_chofer_sin_corroborar_por_catalogo_sin_ocr`, para que la
    confirmación humana de ESE documento prevalezca sobre un RUT documental
    mal extraído (482136: "10800-6" salió de la dirección y, por tener DV
    válido, bloqueaba la corroboración como contradicción). La confirmación
    es por documento y por la lectura que el humano vio, nunca por texto
    suelto. Ausencia/corrupción del ledger = sin confirmaciones."""
    indice: dict[str, tuple[str, str]] = {}
    try:
        ledger = json.loads(Path(ruta_ledger).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return indice
    for aplicacion in ledger.get("aplicaciones", []):
        if aplicacion.get("tipo") not in ("CHOFER_CANDIDATO", "CHOFER_DESCONOCIDO"):
            continue
        confirmado = aplicacion.get("chofer_confirmado")
        if not isinstance(confirmado, dict):
            continue
        rut = str(confirmado.get("rut") or "").strip()
        valor_documental = str(aplicacion.get("valor_documental") or "").strip()
        numero_guia = str((aplicacion.get("documento") or {}).get("numero_guia", "")).strip()
        if not rut or not valor_documental or not numero_guia:
            continue
        indice[numero_guia] = (valor_documental, rut)
    return indice
