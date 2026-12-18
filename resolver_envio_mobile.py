"""Confirma manualmente la asociación de un envío Mobile pendiente.

Casos reales 492295 / 492263 (26/11/2026): la asociación sólo marcaba el
envío como ASOCIADO_MANUALMENTE; el documento de la guía seguía con
transporte «No encontrado» y quedaba fuera del viaje elegido. Si el envío ya
tiene documento en el dataset, el transporte se corrige ANTES por la capa
oficial (DOCUMENTO_CORREGIR_CAMPO: preview, confirmación humana, ledger y
reconciliación). Sin documento (lectura fallida, nunca promovida) se
conserva la asociación de antes, que no crea documentos.

Caso real 493585 (14/12/2026, Nahuelñir, envío f43c4caf): la guía pertenecía
a un transporte NUEVO (0000376322, tinta tenue, OCR «No encontrado»). Exigir
que el transporte existiera ya en la operación dejaba la guía fuera del
reporte sin salida en Revisión. Un transporte nuevo se acepta cuando el envío
tiene documento leído y el número tiene el formato AZA de 10 dígitos: la
corrección oficial crea así el viaje. Protecciones: la guía no puede estar ya
registrada en otro documento con transporte (duplicado) y, si el transporte
existe, su viaje no puede ser de otro chofer ni de otra fecha (asociación
incorrecta).

Caso real 493929 (17/12/2026, P-028): Javier escribió el transporte 377119 y
el viaje existía como 0000377119 (guía 493928, mismo chofer). La comparación
literal no lo encontraba y luego lo rechazaba por no tener 10 dígitos. Ahora
el número se compara y se guarda en su forma canónica
(``atlas_core.numero_transporte``): con o sin ceros iniciales es el mismo
transporte, y se registra siempre como 0000377119."""

from __future__ import annotations

import argparse
import hashlib
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from atlas_core import numero_transporte as transporte_aza
from atlas_core.almacenamiento_portable import bloqueo_sesion, leer_estado_operacion, resolver_raiz_atlas
from atlas_core.mobile import (
    TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS, RepositorioEnviosMobile, registrar_eventos_canonicos_mobile,
    reintentar_evidencias_firmadas_pendientes,
)

CONFIRMANTE_DESKTOP = "JAVIER_DESKTOP"


def _normalizar_rut(valor: object) -> str:
    return re.sub(r"[^0-9K]", "", str(valor or "").upper())


def _rut_valido(valor: object) -> bool:
    return bool(re.fullmatch(r"\d{7,8}[0-9K]", _normalizar_rut(valor)))


def _fecha_valida(valor: object) -> bool:
    return bool(re.fullmatch(r"\d{2}-\d{2}-\d{4}", str(valor or "").strip()))


def _guia_valida(valor: object) -> str:
    texto = str(valor or "").strip()
    return texto if re.fullmatch(r"\d{4,10}", texto) else ""


def validar_transporte_destino(filas: list[dict[str, str]], fila: dict[str, str] | None,
                               numero_transporte: str, *, archivo: str) -> bool:
    """Decide si el documento del envío puede ir al transporte indicado.
    Devuelve True cuando el transporte es NUEVO (aún sin guías). Lanza
    ValueError, sin escribir nada, ante cualquier riesgo de duplicar la guía
    o de mezclarla con el viaje de otro chofer o de otra fecha."""
    # P-028 (493929): con o sin ceros iniciales es el mismo transporte.
    escrito = numero_transporte
    numero_transporte = transporte_aza.canonico(escrito)
    if not numero_transporte:
        raise ValueError(transporte_aza.explicar_invalido(escrito))
    # El dataset guarda la forma canónica (todo canal humano la escribe así):
    # se compara EXACTO con ella. Una lectura OCR incompleta («000377119»)
    # nunca se toma como el viaje 0000377119: podría ser otro transporte.
    existentes = [f for f in filas if (f.get("numero_transporte") or "").strip() == numero_transporte
                  and f.get("archivo") != archivo]
    nuevo = not existentes
    if nuevo:
        if fila is None:
            raise ValueError(f"El transporte {numero_transporte} no existe en la operación vigente y este envío "
                             "no tiene documento leído: no hay guía que incorporar a un viaje nuevo. "
                             "Pida al chofer que reenvíe la foto.")
    if fila is None:
        return nuevo
    guia = _guia_valida(fila.get("numero_guia"))
    if guia:
        for otra in filas:
            if otra.get("archivo") == archivo or _guia_valida(otra.get("numero_guia")) != guia:
                continue
            transporte_otra = transporte_aza.canonico(otra.get("numero_transporte"))
            if transporte_otra:
                # Sin rutas internas en la tarjeta: sólo guía y transporte.
                raise ValueError(f"La guía {guia} ya está registrada en el transporte {transporte_otra}; "
                                 "no se duplica. Revísela con B1 si corresponde.")
    if not nuevo:
        # P-028: regla única de integridad, la misma de la capa oficial y de
        # la asociación automática. Aquí sólo la CONTRADICCIÓN (chofer o fecha
        # distintos), que bloquea siempre; los datos faltantes los trata
        # `advertencia_integridad` con confirmación explícita.
        from atlas_core.integridad_viaje import verificar_pertenencia
        verificacion = verificar_pertenencia(fila, existentes, numero_transporte=numero_transporte)
        if not verificacion.admitida:
            raise ValueError(verificacion.mensaje)
    return nuevo


def advertencia_integridad(filas: list[dict[str, str]], fila: dict[str, str] | None,
                           numero_transporte: str, *, archivo: str) -> str:
    """P-028: texto de la advertencia cuando el envío se uniría a un viaje
    EXISTENTE sin poder comprobar su chofer o su fecha (falta el dato en la
    guía o en el viaje, o el envío no tiene documento leído). Vacío si no
    falta nada o si el transporte es nuevo."""
    from atlas_core.integridad_viaje import verificar_pertenencia
    numero = transporte_aza.canonico(numero_transporte)
    existentes = [f for f in filas if (f.get("numero_transporte") or "").strip() == numero
                  and f.get("archivo") != archivo]
    if not numero or not existentes:
        return ""
    verificacion = verificar_pertenencia(fila, existentes, numero_transporte=numero)
    if not verificacion.faltantes:
        return ""
    prefijo = "Este envío no tiene documento leído. " if fila is None else ""
    return prefijo + verificacion.mensaje


def _firma_advertencia(numero_transporte: str, advertencia: str) -> str:
    return hashlib.sha256(f"{numero_transporte}\n{advertencia}".encode("utf-8")).hexdigest()[:16]


def _exigir_confirmacion_de_advertencia(repo, envio_id: str, numero_transporte: str, advertencia: str) -> dict:
    """La advertencia se muestra en la tarjeta (junto al original) y sólo una
    SEGUNDA confirmación con el mismo transporte, sobre la misma advertencia,
    une el envío. La primera deja constancia de la advertencia mostrada y no
    une nada. Devuelve la advertencia confirmada."""
    firma = _firma_advertencia(numero_transporte, advertencia)
    with bloqueo_sesion(
        repo.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        registro = repo.cargar(envio_id)
        pendiente = registro.get("advertencia_integridad_mostrada") or {}
        if pendiente.get("firma") == firma:
            return {"advertencia": advertencia, "mostrada_en": pendiente.get("mostrada_en"),
                    "confirmada_en": datetime.now(timezone.utc).isoformat()}
        registro["advertencia_integridad_mostrada"] = {
            "firma": firma, "numero_transporte": numero_transporte, "advertencia": advertencia,
            "mostrada_en": datetime.now(timezone.utc).isoformat(),
        }
        repo.guardar(envio_id, registro)
    raise ValueError(f"{advertencia} No se unió nada. Si revisó el original y la guía pertenece a ese viaje, "
                     f"vuelva a confirmar con el mismo transporte ({numero_transporte.lstrip('0')}): "
                     "esa segunda confirmación queda registrada como decisión suya.")


def _leer_filas(dataset: Path) -> list[dict[str, str]]:
    csv.field_size_limit(max(csv.field_size_limit(), 100_000_000))
    with dataset.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo, delimiter=";"))


def _archivo_documento(envio_id: str, registro: dict) -> str:
    return str(registro.get("archivo_dataset") or f"mobile/{envio_id}/original.jpg")


def _incorporar_documento(raiz: Path, fila: dict[str, str], numero_transporte: str, *, envio_id: str,
                          capa=None) -> dict | None:
    """Lleva el documento del envío al transporte elegido por el canal oficial."""
    actual = (fila.get("numero_transporte") or "").strip()
    if actual == numero_transporte:
        return None
    if transporte_aza.canonico(actual):
        # Nunca se mueve en silencio una guía que ya pertenece a otro viaje.
        raise ValueError(f"La guía {fila.get('numero_guia')} ya pertenece al transporte {actual}; "
                         "corríjalo con B1 si corresponde.")
    if capa is None:
        from atlas_core.acciones_operacionales import CapaAccionesOperacionales
        capa = CapaAccionesOperacionales(raiz)
    parametros = {"numero_guia": str(fila.get("numero_guia") or ""), "campo": "NUMERO_TRANSPORTE",
                  "valor": numero_transporte, "archivo": str(fila.get("archivo") or "")}
    referencia = f"Envíos Mobile: asociación manual del envío {envio_id} al transporte {numero_transporte}"
    preview = capa.previsualizar("DOCUMENTO_CORREGIR_CAMPO", parametros, actor=CONFIRMANTE_DESKTOP,
                                 referencia=referencia)
    if preview.get("estado") == "RECHAZADA":
        raise ValueError(preview.get("mensaje") or "No se pudo preparar la corrección del transporte.")
    if not preview.get("token"):
        return None
    resultado = capa.ejecutar(preview["token"], actor=CONFIRMANTE_DESKTOP, confirmado_por=CONFIRMANTE_DESKTOP,
                              accion_esperada="DOCUMENTO_CORREGIR_CAMPO")
    if resultado.get("estado") in ("RECHAZADA", "FALLIDA"):
        raise ValueError(resultado.get("mensaje") or "No se pudo corregir el transporte del documento.")
    return {"auditoria_id": resultado.get("auditoria_id"), "antes": actual, "despues": numero_transporte}


def resolver(raiz: Path, envio_id: str, numero_transporte: str, *, capa=None) -> dict:
    repo = RepositorioEnviosMobile(raiz)
    estado = leer_estado_operacion(raiz=raiz) or {}
    dataset = raiz / estado.get("dataset_operacional", "operacion/actual/analisis_completo_guias.csv")
    numero_transporte = str(numero_transporte or "").strip()
    filas = _leer_filas(dataset)
    registro = repo.cargar(envio_id)
    if registro.get("estado") != "REQUIERE_REVISION":
        raise ValueError("El envío ya no está pendiente de revisión.")
    archivo = _archivo_documento(envio_id, registro)
    fila = next((f for f in filas if f.get("archivo") == archivo), None)
    transporte_nuevo = validar_transporte_destino(filas, fila, numero_transporte, archivo=archivo)
    numero_transporte = transporte_aza.canonico(numero_transporte)
    advertencia = advertencia_integridad(filas, fila, numero_transporte, archivo=archivo)
    advertencia_confirmada = (_exigir_confirmacion_de_advertencia(repo, envio_id, numero_transporte, advertencia)
                              if advertencia else None)
    # Primero el documento: si la corrección oficial se rechaza, el envío
    # sigue pendiente de revisión y nada queda a medias.
    correccion = _incorporar_documento(raiz, fila, numero_transporte, envio_id=envio_id, capa=capa) if fila else None
    # Bloque CONSISTENCIA OPERACIONAL -- lock por envío: esta confirmación
    # manual compite por el MISMO envio.json que `procesar_envio_mobile`/
    # un reproceso podrían estar tocando concurrentemente. Se relee fresco
    # DENTRO del lock -- nunca se decide sobre una copia obsoleta.
    with bloqueo_sesion(
        repo.raiz, f"mobile_{envio_id}", tiempo_expiracion_segundos=TIEMPO_EXPIRACION_LOCK_ENVIO_SEGUNDOS,
    ):
        registro = repo.cargar(envio_id)
        # La corrección oficial reconcilia los envíos de la guía y puede
        # dejar ESTE envío en ASOCIADO antes de llegar aquí (caso 493585):
        # no es un conflicto, es el efecto de esta misma confirmación; se
        # completa su registro de asociación manual. Cualquier otro cambio
        # de estado sí es ajeno y se rechaza como siempre.
        reasociado_por_esta_correccion = bool(correccion) and registro.get("estado") == "ASOCIADO"
        if registro.get("estado") != "REQUIERE_REVISION" and not reasociado_por_esta_correccion:
            raise ValueError("El envío ya no está pendiente de revisión.")
        registro["estado"] = "ASOCIADO"
        registro["resultado_asociacion"] = {
            "estado": "ASOCIADO_MANUALMENTE", "numero_transporte": numero_transporte,
            "numero_guia": str((registro.get("datos_ocr") or {}).get("numero_guia", "")),
            "candidatos": (registro.get("resultado_asociacion") or {}).get("candidatos", []),
            "motivo": ("Confirmado por supervisor en Atlas Desktop (transporte nuevo: viaje creado)."
                       if transporte_nuevo else "Confirmado por supervisor en Atlas Desktop."),
            "documento_incorporado": bool(fila),
            "transporte_nuevo": transporte_nuevo,
        }
        if correccion:
            registro["resultado_asociacion"]["correccion_documental"] = correccion
        if advertencia_confirmada:
            registro["resultado_asociacion"]["advertencia_integridad_confirmada"] = advertencia_confirmada
        registro.pop("advertencia_integridad_mostrada", None)
        registro["asociado_manualmente_en"] = datetime.now(timezone.utc).isoformat()
        repo.guardar(envio_id, registro)
    # Bloque MOBILE CONTRATO V2 -- ya asociada a un viaje: sus incidencias
    # pasan al registro canónico y se reintentan las guías firmadas que
    # esperaban esta guía. Best-effort: nunca revierte la confirmación.
    try:
        registrar_eventos_canonicos_mobile(repo)
        reintentar_evidencias_firmadas_pendientes(repo, dataset=dataset)
    except Exception:
        pass
    return {"ok": True, "envio_id": envio_id, "numero_transporte": numero_transporte,
            "documento_incorporado": bool(fila), "transporte_nuevo": transporte_nuevo,
            "correccion_documental": correccion}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raiz-atlas", type=Path, required=True)
    parser.add_argument("--envio-id", required=True)
    parser.add_argument("--numero-transporte", required=True)
    args = parser.parse_args()
    print(json.dumps(resolver(resolver_raiz_atlas(args.raiz_atlas), args.envio_id, args.numero_transporte)))


if __name__ == "__main__":
    main()
