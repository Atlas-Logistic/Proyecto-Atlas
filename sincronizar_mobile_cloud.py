"""CLI Mobile 24/7 -- PULL desde Atlas Mobile Cloud (Worker + D1 + R2).

Mismo papel que `sincronizar_mobile.py` (receptor LAN), pero contra el
Worker de Cloudflare: el PC de Atlas INICIA la conexión (HTTPS saliente),
toma cada envío pendiente con lease, descarga y verifica hash/tamaño, lo
aterriza con `RepositorioEnviosMobile.recibir()` y sólo entonces confirma a
Cloud. Salvo `--sin-procesar`, dispara el MISMO procesamiento Mobile
(OCR/B1/reporte) para todo envío local todavía en `RECIBIDO`.

Idempotente: un envío ya aterrizado no se duplica, uno ya procesado no se
reprocesa, y un lease vencido (PC apagado a mitad) se retoma en la próxima
corrida. Pensado para el Programador de tareas o a mano, desde UN PC.

  python sincronizar_mobile_cloud.py                      # usa ATLAS_CLOUD_MOTOR_TOKEN
  python sincronizar_mobile_cloud.py --sin-procesar --raiz-atlas <dir>
"""
from __future__ import annotations

import argparse
import contextlib
import logging
import json
import os
import socket

from atlas_core.almacenamiento_portable import leer_estado_operacion, resolver_raiz_atlas
from atlas_core.cloud_asignaciones_vehiculo import publicar_asignaciones_cloud
from atlas_core.cloud_fichas_documentos import sincronizar_licencias_cloud
from atlas_core.cloud_mobile_sync_cliente import sincronizar_envios_cloud
from atlas_core.escritor_operativo import LeaseEscritorOperativo
from atlas_core.extraccion_licencias import extraer_licencias_pendientes
from atlas_core.extraccion_vencimientos_vehiculos import extraer_vencimientos_vehiculos
from atlas_core.identificacion_patentes import identificar_patentes_documentos
from atlas_core.fuente_catalogos import ErrorFuenteCatalogos, validar_fuente_catalogos
from atlas_core.mobile import RepositorioEnviosMobile
from atlas_core.ocr_provider import crear_proveedor_ocr, resolver_preferencia_ocr_desde_entorno
from atlas_core.registro_ciclo_pull import ejecutar_con_registro_de_ciclo

URL_CLOUD_POR_DEFECTO = "https://atlas-mobile-cloud-receiver.1986jaar.workers.dev"


def ejecutar_pull_con_escritor(
    *, base_url: str, token_motor: str, consumidor: str, repositorio: RepositorioEnviosMobile,
    timeout: float, procesar: bool, dataset, carpeta_catalogos, proveedor_ocr_preferido: str = "paddleocr",
    fabrica_escritor=LeaseEscritorOperativo,
) -> dict:
    """Ejecuta una pasada sólo bajo escritor global vigente.

    Si Cloud no está disponible o otro PC posee el lease, no llama al PULL:
    así no existe un fallback local que pueda escribir G: sin arbitraje.
    """
    from atlas_core.autorizacion_pull import autorizacion_vigente
    autorizacion = os.environ.get('ATLAS_PULL_AUTORIZACION')
    config = os.environ.get('ATLAS_OPERACION_CONFIG', '')

    def autorizado():
        # El CLI manual conserva su politica existente; el lanzador automatico
        # proporciona siempre el gate y se vuelve a leer antes de cada mutacion.
        return not autorizacion or autorizacion_vigente(autorizacion, config)

    if not autorizado():
        raise PermissionError('Autorizacion PULL revocada o invalida.')
    raiz = getattr(repositorio, "raiz_atlas", None)
    # P0 coexistencia: un operador Desktop que espera el turno de esta raíz
    # tiene prioridad. El PULL no empieza (ni pide el lease) mientras exista
    # la solicitud y, ya iniciado, cede en sus puntos seguros: entre envíos y
    # entre fases, nunca a mitad de un envío. Cada fase omitida se retoma en
    # el ciclo siguiente (2 min). Ceder no es un fallo del ciclo.
    from atlas_core.exclusion_local import hay_solicitud_turno
    ceder = lambda: raiz is not None and hay_solicitud_turno(raiz)
    if ceder():
        return {"escritor_operativo": "CEDIDO", "motivo": "SOLICITUD_OPERADOR",
                "encontrados": 0, "confirmados": []}
    with fabrica_escritor(base_url=base_url, token_motor=token_motor, timeout=timeout) as escritor:
        # Protocolo 2: alinear la copia local con la marca Cloud antes de
        # tomar envíos; si no coincide, el lease se libera sin consumir nada.
        if raiz is not None and hasattr(escritor, "vincular_raiz"):
            escritor.vincular_raiz(raiz)
        if not escritor.adquirir():
            return {"escritor_operativo": "NO_ADQUIRIDO", "motivo": getattr(escritor, "motivo", ""),
                    "encontrados": 0, "confirmados": []}
        # Mismo criterio que el ingreso manual: bajo lease vigente, un lock de
        # este PC cuyo PID terminó no debe bloquear la pasada durante horas.
        from atlas_core.exclusividad_equipo import recuperar_bloqueos_huerfanos
        from atlas_core.guardia_pull import proteger_escrituras
        vigente = lambda: escritor.vigente and autorizado()
        cedido = {"en": None}

        def continuar_fase(fase: str) -> bool:
            """Vigente y sin operador esperando; registra la primera fase cedida."""
            if not vigente():
                return False
            if cedido["en"] is None and ceder():
                cedido["en"] = fase
            return cedido["en"] is None
        guardia = proteger_escrituras(raiz, vigente) if raiz is not None else contextlib.nullcontext()
        with guardia:
            if raiz is not None:
                recuperar_bloqueos_huerfanos(raiz, escritor=escritor)
            # P0.4: turnos interrumpidos de cualquier equipo, recuperados desde
            # Cloud antes de las escrituras de esta pasada (que los dejarían
            # sin base). Los incompatibles quedan en revisión; nunca corta.
            recuperacion_turnos = None
            custodia = getattr(escritor, "custodia", None)
            if raiz is not None and custodia is not None and hasattr(custodia, "recuperar_automaticamente") and vigente():
                try:
                    recuperacion_turnos = custodia.recuperar_automaticamente(escritor)
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Recuperación automática de turnos no realizada: %s", error)
                    recuperacion_turnos = {"error": str(error)}
            resultado = sincronizar_envios_cloud(
                base_url=base_url, token_motor=token_motor, consumidor=consumidor,
                repositorio=repositorio, timeout=timeout, procesar=procesar,
                dataset=dataset, carpeta_catalogos=carpeta_catalogos,
                puede_continuar=vigente,
                proveedor_ocr_preferido=proveedor_ocr_preferido,
                debe_ceder=ceder,
            )
            if resultado.get("cedido"):
                cedido["en"] = "envios"
            if recuperacion_turnos is not None:
                resultado["recuperacion_turnos"] = recuperacion_turnos
            # Licencias enviadas desde Mobile: después de las guías y bajo el
            # mismo lease. Un fallo aquí no altera el resultado de las guías.
            if raiz is not None and continuar_fase("licencias_mobile"):
                try:
                    resultado["licencias_mobile"] = sincronizar_licencias_cloud(
                        base_url=base_url, token_motor=token_motor, consumidor=consumidor,
                        raiz=raiz, timeout=timeout, puede_continuar=vigente,
                    )
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Licencias Mobile no sincronizadas: %s", error)
                    resultado["licencias_mobile"] = {"error": str(error)}
            # Extracción OCR de las licencias PENDIENTE_EXTRACCION: sólo
            # propone campos para revisión humana; un fallo no corta el PULL.
            if raiz is not None and continuar_fase("extraccion_licencias"):
                def comprobar_lease() -> None:
                    if not vigente():
                        raise PermissionError("Lease PULL perdido: extracción de licencias detenida.")
                try:
                    resultado["extraccion_licencias"] = extraer_licencias_pendientes(
                        raiz, comprobar=comprobar_lease,
                        fabrica_ocr=lambda: crear_proveedor_ocr(proveedor_ocr_preferido),
                    )
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Licencias Mobile sin extracción: %s", error)
                    resultado["extraccion_licencias"] = {"error": str(error)}
            # Patente impresa en SOAP / revisión técnica / permiso: asocia al
            # vehículo sólo si es inequívoca; un fallo no corta el PULL.
            if raiz is not None and continuar_fase("identificacion_patentes"):
                def comprobar_lease_patentes() -> None:
                    if not vigente():
                        raise PermissionError("Lease PULL perdido: identificación de patentes detenida.")
                try:
                    resultado["identificacion_patentes"] = identificar_patentes_documentos(
                        raiz, comprobar=comprobar_lease_patentes,
                        fabrica_ocr=lambda: crear_proveedor_ocr(proveedor_ocr_preferido),
                    )
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Documentos de vehículo sin identificación: %s", error)
                    resultado["identificacion_patentes"] = {"error": str(error)}
            # Vencimiento impreso en SOAP / revisión técnica / permiso: sólo
            # propuesta para revisión humana; un fallo no corta el PULL.
            if raiz is not None and continuar_fase("vencimientos_vehiculo"):
                def comprobar_lease_vencimientos() -> None:
                    if not vigente():
                        raise PermissionError("Lease PULL perdido: extracción de vencimientos detenida.")
                try:
                    resultado["vencimientos_vehiculo"] = extraer_vencimientos_vehiculos(
                        raiz, comprobar=comprobar_lease_vencimientos,
                        fabrica_ocr=lambda: crear_proveedor_ocr(proveedor_ocr_preferido),
                    )
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Documentos de vehículo sin vencimiento propuesto: %s", error)
                    resultado["vencimientos_vehiculo"] = {"error": str(error)}
            # Asignación vigente confirmada -> Cloud (sólo para vincular
            # documentos de vehículo). Mismo lease; un fallo no corta el PULL.
            if raiz is not None and continuar_fase("asignaciones_vehiculo"):
                try:
                    resultado["asignaciones_vehiculo"] = publicar_asignaciones_cloud(
                        base_url=base_url, token_motor=token_motor, raiz=raiz, timeout=timeout,
                        puede_continuar=vigente,
                    )
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Asignaciones de vehículo no publicadas: %s", error)
                    resultado["asignaciones_vehiculo"] = {"error": str(error)}
            # P0 recuperación incremental de campos ausentes: sólo en ciclos
            # sin envíos nuevos (las guías nuevas tienen prioridad), con
            # presupuesto fijo de relecturas y bajo el mismo lease/guardia.
            if (raiz is not None and continuar_fase("recuperacion_campos_ausentes") and not any(
                    resultado.get(clave) for clave in ("encontrados", "confirmados", "procesados", "omitidos_por_bloqueo"))):
                def comprobar_lease_recuperacion() -> None:
                    if not vigente():
                        raise PermissionError("Lease PULL perdido: recuperación de campos detenida.")
                try:
                    from atlas_core.recuperacion_incremental import ejecutar_en_ciclo_pull
                    recuperacion = ejecutar_en_ciclo_pull(
                        raiz_atlas=raiz, comprobar=comprobar_lease_recuperacion,
                        fabrica_ocr=lambda: crear_proveedor_ocr(proveedor_ocr_preferido),
                    )
                    if recuperacion.get("dataset_escrito") or recuperacion.get("intentados"):
                        resultado["recuperacion_campos_ausentes"] = {
                            "lote": recuperacion.get("lote"), "intentados": recuperacion.get("intentados"),
                            "recuperados": len(recuperacion.get("recuperados") or []),
                            "guias": recuperacion.get("guias_actualizadas"),
                        }
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Recuperación de campos ausentes omitida: %s", error)
                    resultado["recuperacion_campos_ausentes"] = {"error": str(error)}
            # P0 rutas pendientes 11/12/2026: reintento acotado de rutas (cola
            # técnica vencida y destinos humanos sin ruta), como máximo una
            # pasada cada 30 min bajo el mismo lease/guardia. Cede a los ciclos
            # con envíos Mobile nuevos, pero no más de 2 h: con actividad
            # continua corre igual, al final del ciclo y con menos guías.
            if raiz is not None and continuar_fase("reintento_rutas_pendientes"):
                hubo_envios = any(
                    resultado.get(clave) for clave in ("encontrados", "confirmados", "procesados", "omitidos_por_bloqueo"))
                def comprobar_lease_rutas() -> None:
                    if not vigente():
                        raise PermissionError("Lease PULL perdido: reintento de rutas detenido.")
                    # Un operador Desktop que pide el turno no espera a la
                    # pasada: se detiene antes de escribir nada.
                    if ceder():
                        cedido["en"] = cedido["en"] or "reintento_rutas_pendientes"
                        raise ReintentoCedido("Turno cedido al operador Desktop: reintento de rutas detenido.")
                from atlas_core.reintento_rutas_pendientes import ReintentoCedido
                try:
                    from atlas_core.reintento_rutas_pendientes import ejecutar_en_ciclo_pull as reintentar_rutas
                    rutas = reintentar_rutas(raiz_atlas=raiz, comprobar=comprobar_lease_rutas, hubo_envios=hubo_envios)
                    if rutas:
                        humanas = rutas.get("destino_humano") or {}
                        resultado["reintento_rutas_pendientes"] = {
                            "tecnicas": rutas.get("tecnicas_reintentadas"),
                            "destino_humano_recalculadas": [r.get("numero_guia") for r in humanas.get("recalculadas") or []],
                            "destino_humano_fallidas": len(humanas.get("fallidas") or []),
                            "reconciliacion": rutas.get("reconciliacion"),
                            "forzada_por_postergacion": rutas.get("forzada_por_postergacion"),
                        }
                except ReintentoCedido:
                    # Ceder no es un fallo: la pasada se retoma en el ciclo siguiente.
                    logging.getLogger(__name__).info("Reintento de rutas cedido al operador Desktop.")
                except Exception as error:  # noqa: BLE001 -- nunca corta el PULL
                    logging.getLogger(__name__).warning("Reintento de rutas pendientes omitido: %s", error)
                    resultado["reintento_rutas_pendientes"] = {"error": str(error)}
            # P0 18/12 (494023): ninguna guía ingresada queda invisible. Red
            # de seguridad de cada ciclo: toda fila que requiere revisión y no
            # está en Viajes recibe su tarjeta en Revisión (también las ya
            # existentes al instalar). Sólo escribe la bandeja si algo cambió;
            # mismo lease y guardia; un fallo no corta el PULL.
            if raiz is not None and continuar_fase("visibilidad_documentos"):
                from atlas_core.visibilidad_documentos import reconciliar_bandeja_segura
                visibilidad = reconciliar_bandeja_segura(raiz_atlas=raiz)
                if visibilidad.get("cambio") or visibilidad.get("motivo"):
                    resultado["visibilidad_documentos"] = visibilidad
            if cedido["en"] is not None:
                resultado["cedido_a_operador"] = {"fase": cedido["en"]}
            return resultado


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default=os.environ.get("ATLAS_CLOUD_MOBILE_URL", URL_CLOUD_POR_DEFECTO))
    parser.add_argument("--token", default=os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN", ""), help="Por defecto lee ATLAS_CLOUD_MOTOR_TOKEN")
    parser.add_argument("--raiz-atlas", default=None)
    parser.add_argument("--consumidor", default=socket.gethostname(), help="Identificador de este PC (por defecto, el hostname)")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--sin-procesar", action="store_true", help="Sólo sincroniza (aterriza localmente); no dispara OCR/B1/reporte")
    args = parser.parse_args()

    # La política manual de equipo único excluye PULL también si se invoca
    # directamente, no sólo mediante el Programador de tareas.
    from atlas_core.exclusividad_equipo import politica_equipo_unico
    if politica_equipo_unico(resolver_raiz_atlas(args.raiz_atlas)):
        parser.error('PULL deshabilitado por la política explícita de escritor manual único.')

    if not args.token:
        parser.error("Falta --token (o la variable de entorno ATLAS_CLOUD_MOTOR_TOKEN)")
    try:
        proveedor_ocr_preferido = resolver_preferencia_ocr_desde_entorno()
    except ValueError as error:
        parser.error(str(error))

    raiz = resolver_raiz_atlas(args.raiz_atlas)
    from atlas_core.aislamiento_empresas import exigir_raiz_de_proceso
    exigir_raiz_de_proceso(raiz)
    estado = leer_estado_operacion(raiz=raiz) or {}
    dataset = raiz / estado.get("dataset_operacional", "operacion/actual/analisis_completo_guias.csv")
    try:
        carpeta_catalogos = validar_fuente_catalogos(None, permitir_sin_catalogos=True).ruta
    except ErrorFuenteCatalogos:
        carpeta_catalogos = None

    resultado = ejecutar_pull_con_escritor(
        base_url=args.base_url, token_motor=args.token, consumidor=args.consumidor,
        repositorio=RepositorioEnviosMobile(raiz), timeout=args.timeout,
        procesar=not args.sin_procesar, dataset=dataset, carpeta_catalogos=carpeta_catalogos,
        proveedor_ocr_preferido=proveedor_ocr_preferido,
    )
    print(json.dumps(resultado, ensure_ascii=True, indent=2))
    # Equipo en espera mientras el otro conserva prioridad: estado normal.
    if resultado.get("escritor_operativo") == "NO_ADQUIRIDO" and resultado.get("motivo") == "PRIORIDAD_OTRO_EQUIPO":
        return
    # Operador Desktop esperando el turno: el ciclo cede (estado normal).
    if resultado.get("escritor_operativo") == "CEDIDO":
        return
    if (resultado.get("escritor_operativo") == "NO_ADQUIRIDO" or resultado.get("detenido_por_escritor")
            or resultado.get("fallidos") or resultado.get("errores_procesamiento") or resultado.get("errores_recepcion")):
        raise SystemExit(1)


if __name__ == "__main__":
    # Un archivo por ciclo en %LOCALAPPDATA%\Atlas\logs\pull_ciclos: el log fijo de
    # la tarea se sobrescribe y un ciclo interrumpido perdía su evidencia.
    logging.basicConfig(level=logging.INFO)
    ejecutar_con_registro_de_ciclo(main)
