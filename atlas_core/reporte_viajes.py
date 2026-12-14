"""Reportes de viajes compatibles con CSV masivos Atlas de 15 y 21 columnas.

Contrato de entrada:

* ``COLUMNAS_OFICIALES``: las 15 columnas productivas de
  :mod:`atlas_core.procesamiento_masivo`; todas son obligatorias.
* ``COLUMNAS_HISTORICAS``: seis columnas opcionales de trazabilidad usadas por
  el runtime histórico. Se preservan si están presentes.
* Otras columnas adicionales se aceptan y se preservan en
  ``documentos_sin_transporte.csv``. Nunca se inventan valores ausentes.

Los campos se leen siempre como texto, por lo que números de transporte y
guías conservan sus ceros iniciales.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from atlas_core.aplicacion_decisiones import resolver_patentes_confirmadas_por_ledger
from atlas_core.catalogo_clientes import (
    CatalogoClientes,
    EstadoVigenciaCliente,
    normalizar_nombre_cliente,
)
from atlas_core.catalogos import (
    cargar_catalogo_json,
    resolver_nombre_chofer_difuso,
)
from atlas_core.gestor_viajes import EstadoViaje, agrupar_viajes
from atlas_core.procesamiento_masivo import COLUMNAS as COLUMNAS_PROCESAMIENTO


# Bloque G1-C: codigo_pais/codigo_unidad/codigo_contexto (identidad
# territorial del destino por código opaco, ver
# atlas_core.geografia.ContextoGeocodificacion) son columnas NUEVAS de
# `procesamiento_masivo.COLUMNAS` -- el dataset real de producción no las
# tiene todavía (sin migración masiva, mismo criterio que el resto de
# este bloque) y `COLUMNAS_OBLIGATORIAS` exige que TODA columna de
# `COLUMNAS_OFICIALES` esté presente (`_validar_esquema`, más abajo).
# Tratarlas como obligatorias rompería la generación de reporte contra
# el dataset real hasta que algo más lo migre -- se excluyen de lo
# obligatorio y se preservan como opcionales, igual que `COLUMNAS_
# HISTORICAS` (nunca se inventa un valor si faltan).
COLUMNAS_OPCIONALES_G1C = ("codigo_pais", "codigo_unidad", "codigo_contexto")
COLUMNAS_OFICIALES = tuple(
    c for c in COLUMNAS_PROCESAMIENTO if c not in COLUMNAS_OPCIONALES_G1C
)
COLUMNAS_HISTORICAS = (
    "numero_guia_fuente",
    "numero_guia_motivo",
    "rut_chofer_estado_validacion",
    "cliente_fuente",
    "obra_destino_fuente",
    "chofer_fuente",
)
COLUMNAS_OBLIGATORIAS = COLUMNAS_OFICIALES
# Alias conservado para consumidores anteriores.
COLUMNAS_ESPERADAS = list(COLUMNAS_OFICIALES + COLUMNAS_HISTORICAS)

ARCHIVOS_SALIDA = (
    "viajes.csv",
    "documentos_sin_transporte.csv",
    "clientes_no_reconocidos.csv",
    "resumen_viajes.md",
    "manifest_reporte_viajes.json",
)
COLUMNAS_CLIENTES_NO_RECONOCIDOS = (
    "cliente",
    "cantidad_apariciones",
    "archivos",
)
COLUMNAS_VIAJES = (
    "viaje_id",
    "numero_transporte",
    "fecha",
    "estado",
    "motivos_revision",
    "cantidad_documentos",
    "documentos",
    "numeros_guia",
    "clientes",
    "obras_destino",
    "origenes",
    "choferes",
    "ruts_chofer",
    "patentes_tracto",
    "patentes_rampla",
    "materiales",
    "tipos_carga",
    "evidencias_documentos",
    # Bloque P1.1 (BLOQUEANTE 1): representación PUBLICABLE por
    # documento (cliente/obra_destino/material/destino ya filtrados por
    # credibilidad, nunca el crudo de `evidencias_documentos`) -- ver
    # `Viaje.documentos_operacionales`. Agregada al final del bloque
    # existente -- backward-compatible, un reporte generado antes de
    # este bloque simplemente no tenía esta columna.
    "documentos_operacionales",
    # Bloque VIAJE MULTIENTREGA V1: derivación (no persistente) de las
    # 1..N entregas/paradas ya inferibles desde los documentos del viaje
    # -- ver `Viaje.entregas`/`atlas_core.entregas`. Agregada al final del
    # bloque existente -- backward-compatible: un reporte generado antes de
    # este bloque simplemente no tenía esta columna, y Desktop la deriva
    # entonces desde `evidencias_documentos`/`documentos_operacionales`.
    "entregas",
    "fecha_creacion",
    # Bloque RUTAS R1: enriquecimiento logístico opcional (planta origen +
    # destino canónico + ORS). Agregadas al final -- backward-compatible:
    # sin `calculador_rutas`, quedan vacías y el reporte es idéntico al de
    # antes de este bloque.
    "planta_origen_id",
    "planta_origen_nombre",
    "destino_id",
    "destino_nombre",
    "distancia_km",
    "duracion_min",
    "proveedor_ruta",
    "estado_ruta",
    "motivo_ruta",
    "origen_determinado_por",
    "evidencia_origen",
    # Bloque O1: peso y horarios operacionales consolidados a nivel de
    # viaje. Agregadas al final -- backward-compatible, se calculan
    # siempre a partir de `Viaje.a_dict()` (sin callback opcional, a
    # diferencia de las columnas de ruta) pero un reporte generado antes
    # de este bloque simplemente no tenía estas columnas.
    "peso_total_viaje_kg",
    "hora_entrada_aza",
    "hora_salida_aza",
    "permanencia_minutos",
    # Bloque E2E R1: DESPACHAR A (regla de negocio: la ruta termina en
    # DESPACHAR A, nunca en DIRECCION/COMUNA del sitio registrado) y su
    # geocodificación -- consolidados desde el/los documento(s) del viaje,
    # calculados en `procesamiento_masivo.procesar_archivo` (no en este
    # módulo, que ya no necesita red para producir el reporte -- ver
    # `_fila_viaje`). `despachar_a` es el nombre que ya lee Atlas Desktop
    # (`atlas_viajes.html::normalizarFila`) para "Destino entrega".
    "despachar_a",
    "direccion_entrega",
    "localidad_entrega",
    "region_entrega",
    "estado_entrega",
    # Bloque TELEMETRÍA T2: enriquecimiento GPS opcional, resumen (sin
    # breadcrumbs -- viven en la caché de telemetría). Agregadas al
    # final -- backward-compatible; sin telemetría conectada, quedan
    # vacías y el reporte es idéntico al de antes de este bloque.
    "proveedor_telemetria",
    "estado_telemetria",
    "origen_gps",
    "planta_gps_id",
    "planta_gps_nombre",
    "hora_entrada_gps",
    "hora_salida_gps",
    "distancia_gps_km",
    "evidencia_telemetria",
    # Bloque TELEMETRÍA T3: detención GPS real (Fase C) -- poblados solo
    # en ORIGEN_GPS_ESTADIA_SIN_PLANTA.
    "motivo_origen_gps",
    "latitud_estadia_gps",
    "longitud_estadia_gps",
    "duracion_estadia_gps_min",
    # Bloque P0 CASO B ("ingresadas hoy"): timestamp real de ingesta a
    # Atlas (UTC ISO-8601, la más temprana entre los documentos del
    # viaje) -- ver `Viaje.fecha_ingesta`/`DocumentoViaje.fecha_ingesta_
    # utc`. Nunca `fecha` (documental). Agregada al final --
    # backward-compatible: un reporte generado antes de este bloque
    # simplemente no tenía esta columna.
    "fecha_ingesta",
    # Viaje físico multitransporte (agrupación confirmada por un humano,
    # `atlas_core.agrupacion_viajes`): TODOS los transportes AZA del viaje,
    # separados por " | ". Un viaje normal lista sólo su `numero_transporte`.
    # Agregada al final -- backward-compatible.
    "transportes_aza",
)


def _sha256_archivo(ruta: Path) -> str:
    digest = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def _validar_rutas(origen: Path, salida: Path) -> None:
    if not origen.exists():
        raise FileNotFoundError(f"El CSV de entrada no existe: {origen}")
    if not origen.is_file():
        raise ValueError(f"La entrada no es un archivo: {origen}")
    if salida.exists():
        if not salida.is_dir():
            raise ValueError(f"La salida no es un directorio: {salida}")
        existentes = [nombre for nombre in ARCHIVOS_SALIDA if (salida / nombre).exists()]
        if existentes:
            raise FileExistsError(
                "El directorio de salida ya contiene un reporte anterior: "
                f"{', '.join(existentes)}. Use un directorio nuevo."
            )


def _validar_esquema(columnas: list[str]) -> None:
    repetidas = sorted(c for c, cantidad in Counter(columnas).items() if cantidad > 1)
    if repetidas:
        raise ValueError(
            "Esquema CSV incompatible; columnas repetidas: " + ", ".join(repetidas)
        )
    faltantes = [c for c in COLUMNAS_OBLIGATORIAS if c not in columnas]
    if faltantes:
        raise ValueError(
            "Esquema CSV incompatible; faltan columnas obligatorias: "
            + ", ".join(faltantes)
        )


def _leer_csv_solo_lectura(
    ruta_csv: Path,
) -> tuple[list[dict[str, str]], list[str]]:
    with ruta_csv.open("r", newline="", encoding="utf-8-sig") as archivo:
        lector = csv.reader(archivo, delimiter=";")
        columnas = next(lector, None)
        if not columnas:
            raise ValueError("El CSV está vacío y no contiene encabezado")
        _validar_esquema(columnas)
        filas: list[dict[str, str]] = []
        for valores in lector:
            if len(valores) != len(columnas):
                raise ValueError(
                    f"La fila {lector.line_num} tiene {len(valores)} valores; "
                    f"se esperaban {len(columnas)}"
                )
            filas.append(dict(zip(columnas, valores)))
    return filas, columnas


def _escribir_csv(
    ruta: Path,
    columnas: tuple[str, ...] | list[str],
    filas: list[dict[str, object]],
) -> None:
    with ruta.open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(
            archivo, fieldnames=list(columnas), delimiter=";", extrasaction="ignore"
        )
        escritor.writeheader()
        escritor.writerows(filas)


_CAMPOS_RUTA_VACIOS = {
    "planta_origen_id": "", "planta_origen_nombre": "",
    "destino_id": "", "destino_nombre": "",
    "distancia_km": "", "duracion_min": "",
    "proveedor_ruta": "", "estado_ruta": "", "motivo_ruta": "",
    "origen_determinado_por": "", "evidencia_origen": "",
}


def _fila_viaje(
    viaje, calculador_rutas: Callable[[object], dict[str, str]] | None = None
) -> dict[str, object]:
    datos = viaje.a_dict()
    # Bloque E2E R1: planta_origen_id/nombre, distancia_km, duracion_min,
    # proveedor_ruta, estado_ruta, motivo_ruta, origen_determinado_por y
    # evidencia_origen ya vienen calculados por documento (Bloque
    # `procesamiento_masivo.procesar_archivo` -> ORS driving-hgv, con
    # caché implícita: solo se recalculan para archivos nuevos, ver
    # `_archivos_ya_procesados`) y consolidados a nivel de viaje --
    # `generar_reporte_viajes` ya no necesita red para producir estas
    # columnas. `destino_id`/`destino_nombre` (Bloque RUTAS R1, catálogo de
    # destinos) siguen vacías salvo que se entregue `calculador_rutas`
    # explícito -- comportamiento anterior sin cambios.
    campos_ruta = dict(_CAMPOS_RUTA_VACIOS)
    for clave in _CAMPOS_RUTA_VACIOS:
        if clave in datos and datos[clave]:
            campos_ruta[clave] = datos[clave]
    if calculador_rutas is not None:
        resultado = calculador_rutas(viaje)
        if resultado:
            campos_ruta.update(
                {clave: resultado.get(clave, "") or campos_ruta[clave] for clave in _CAMPOS_RUTA_VACIOS}
            )
    return {
        "viaje_id": datos["viaje_id"],
        "numero_transporte": datos["numero_transporte"],
        "fecha": datos["fecha"],
        "estado": datos["estado"],
        "motivos_revision": " | ".join(datos["motivos_revision"]),
        "cantidad_documentos": len(datos["documentos"]),
        "documentos": " | ".join(datos["documentos"]),
        "numeros_guia": " | ".join(datos["numeros_guia"]),
        "clientes": " | ".join(datos["clientes"]),
        "obras_destino": " | ".join(datos["obras_destino"]),
        "origenes": " | ".join(datos["origenes"]),
        "choferes": " | ".join(datos["choferes"]),
        "ruts_chofer": " | ".join(datos["ruts_chofer"]),
        "patentes_tracto": " | ".join(datos["patentes_tracto"]),
        "patentes_rampla": " | ".join(datos["patentes_rampla"]),
        "materiales": " | ".join(datos["materiales"]),
        "tipos_carga": " | ".join(datos["tipos_carga"]),
        "evidencias_documentos": json.dumps(
            datos["evidencias_documentos"], ensure_ascii=False, sort_keys=True
        ),
        "documentos_operacionales": json.dumps(
            datos["documentos_operacionales"], ensure_ascii=False, sort_keys=True
        ),
        "entregas": json.dumps(
            datos["entregas"], ensure_ascii=False, sort_keys=True
        ),
        "fecha_creacion": datos["fecha_creacion"],
        "peso_total_viaje_kg": datos["peso_total_viaje_kg"],
        "hora_entrada_aza": datos["hora_entrada_aza"],
        "hora_salida_aza": datos["hora_salida_aza"],
        "permanencia_minutos": datos["permanencia_minutos"],
        "despachar_a": datos["despachar_a"],
        "direccion_entrega": datos["direccion_entrega"],
        "localidad_entrega": datos["localidad_entrega"],
        "region_entrega": datos["region_entrega"],
        "estado_entrega": datos["estado_entrega"],
        "proveedor_telemetria": datos["proveedor_telemetria"],
        "estado_telemetria": datos["estado_telemetria"],
        "origen_gps": datos["origen_gps"],
        "planta_gps_id": datos["planta_gps_id"],
        "planta_gps_nombre": datos["planta_gps_nombre"],
        "hora_entrada_gps": datos["hora_entrada_gps"],
        "hora_salida_gps": datos["hora_salida_gps"],
        "distancia_gps_km": datos["distancia_gps_km"],
        "evidencia_telemetria": datos["evidencia_telemetria"],
        "motivo_origen_gps": datos["motivo_origen_gps"],
        "latitud_estadia_gps": datos["latitud_estadia_gps"],
        "longitud_estadia_gps": datos["longitud_estadia_gps"],
        "duracion_estadia_gps_min": datos["duracion_estadia_gps_min"],
        "fecha_ingesta": datos["fecha_ingesta"],
        "transportes_aza": " | ".join(datos["transportes_aza"]),
        **campos_ruta,
    }


def _nombres_conocidos(carpeta_catalogos: Path) -> set[str]:
    conocidos: set[str] = set()
    empresas = cargar_catalogo_json(carpeta_catalogos / "empresas.json")
    for registro in empresas.values():
        nombre = registro.get("nombre") if isinstance(registro, dict) else None
        if isinstance(nombre, str) and nombre.strip():
            conocidos.add(normalizar_nombre_cliente(nombre))
    for cliente in CatalogoClientes(carpeta_catalogos / "clientes.json").listar():
        if cliente.estado_vigencia != EstadoVigenciaCliente.ACTIVO.value:
            continue
        conocidos.add(normalizar_nombre_cliente(cliente.razon_social))
        conocidos.update(normalizar_nombre_cliente(alias) for alias in cliente.aliases)
    return conocidos


def _construir_clientes_no_reconocidos(
    filas: list[dict[str, str]], carpeta_catalogos: Path
) -> list[dict[str, object]]:
    conocidos = _nombres_conocidos(carpeta_catalogos)
    grupos: dict[str, dict[str, object]] = {}
    for fila in filas:
        texto = fila.get("cliente", "").strip()
        if not texto or texto.casefold() == "no encontrado":
            continue
        clave = normalizar_nombre_cliente(texto)
        if not clave or clave in conocidos:
            continue
        grupo = grupos.setdefault(clave, {"variantes": Counter(), "archivos": []})
        grupo["variantes"][texto] += 1
        grupo["archivos"].append(fila.get("archivo", ""))
    resultado = [
        {
            "cliente": sorted(
                grupo["variantes"],
                key=lambda variante: (
                    -grupo["variantes"][variante],
                    _clave_cliente_orden(variante),
                    variante,
                ),
            )[0],
            "cantidad_apariciones": sum(grupo["variantes"].values()),
            "archivos": " | ".join(sorted(grupo["archivos"])),
        }
        for grupo in grupos.values()
    ]
    return sorted(
        resultado, key=lambda item: (-item["cantidad_apariciones"], item["cliente"])
    )


def _clave_cliente_orden(valor: str) -> str:
    return normalizar_nombre_cliente(valor)


def _normalizador_chofer_desde_catalogo(catalogo):
    """Aplica exactamente el fuzzy conservador aprobado, sin cambiar umbrales."""

    # Un normalizador por generación del informe y por catálogo ya cargado:
    # el mismo nombre documental da siempre el mismo resultado.
    resueltos: dict[str, str] = {}

    def normalizar(valor: str) -> str:
        if valor not in resueltos:
            decision = resolver_nombre_chofer_difuso(catalogo, valor)
            resueltos[valor] = (
                decision.valor_resultado
                if decision.estado == "COINCIDENCIA_SEGURA"
                else valor
            )
        return resueltos[valor]

    return normalizar


def _resolver_patente_desde_ledger(
    ledger_patentes: Mapping[tuple[str, str, str], str],
) -> Callable[[str, str, str], str]:
    """Bloque VEHÍCULO D1 (cierre, G1) -- traduce una patente documental a su
    canónica operacional cuando existe una decisión humana ya aplicada y
    confirmada para esa guía/campo/valor exactos (ver
    `atlas_core.aplicacion_decisiones.resolver_patentes_confirmadas_por_ledger`).
    Sin decisión para esa combinación exacta, devuelve el valor documental
    sin cambios -- mismo comportamiento que sin ningún resolver."""

    def resolver(numero_guia: str, campo: str, valor_documental: str) -> str:
        return ledger_patentes.get((numero_guia, campo, valor_documental), valor_documental)

    return resolver


def _resolver_patente_contextual(
    *, filas: list[Mapping[str, object]], carpeta_catalogos: Path,
    ledger_patentes: Mapping[tuple[str, str, str], str],
    resolutor_equipo=None,
) -> Callable[[str, str, str], str]:
    """Resuelve el valor operacional, preservando siempre la evidencia OCR.

    El ledger tiene prioridad. Luego el equipo operacional del documento
    (`atlas_core.equipo_operacional`: error documental AZA confirmado o
    asignación vigente única de un chofer inequívoco). Sin eso, una
    asociación humana única del chofer absorbe una lectura OCR incierta; dos
    candidatos plausibles se conservan sin resolver.
    """
    from atlas_core.atlas_ia.convergencia import RESOLVER_SILENCIOSO
    from atlas_core.atlas_ia.evidencia_dominios import _cargar_decisiones_aplicadas, convergencia_vehiculo
    from atlas_core.catalogo_vehiculos import cargar_catalogo_vehiculos
    from atlas_core.catalogos import normalizar_rut

    por_clave: dict[tuple[str, str, str], Mapping[str, object]] = {}
    repetidas: set[tuple[str, str, str]] = set()
    for fila in filas:
        guia = str(fila.get("numero_guia", "")).strip()
        for campo in ("patente_tracto", "patente_rampla"):
            valor = str(fila.get(campo, "")).strip()
            if (guia, campo, valor) in por_clave:
                repetidas.add((guia, campo, valor))
            por_clave.setdefault((guia, campo, valor), fila)
    cache: dict[tuple[str, str, str], str] = {}
    # P0 informe: el resolver vive UNA generación del informe. El catálogo de
    # vehículos, el ledger y las filas agrupadas por RUT se leen una vez, la
    # primera vez que hace falta la convergencia, en vez de en cada patente
    # (antes: ~1400 lecturas del ledger por informe). La convergencia sólo
    # mira las filas del mismo RUT normalizado, así que entregarle ese
    # subconjunto da exactamente el mismo resultado. Nada sobrevive a la
    # generación: el siguiente informe vuelve a leer todo.
    contexto: dict[str, object] = {}

    def _contexto_convergencia() -> dict[str, object]:
        if not contexto:
            try:
                vehiculos = tuple(cargar_catalogo_vehiculos(Path(carpeta_catalogos) / "vehiculos.json").homologables())
            except (OSError, ValueError):
                vehiculos = None  # convergencia_vehiculo lo leerá y se abstendrá como siempre
            por_rut: dict[str, list[Mapping[str, object]]] = {}
            for fila_rut in filas:
                por_rut.setdefault(normalizar_rut(str(fila_rut.get("rut_chofer", ""))), []).append(fila_rut)
            # La convergencia sólo usa del ledger las decisiones humanas de
            # VEHICULO_DESCONOCIDO (`_patentes_por_decision_humana_de_rut`).
            decisiones = tuple(a for a in _cargar_decisiones_aplicadas(Path(carpeta_catalogos))
                               if str(a.get("tipo", "")) == "VEHICULO_DESCONOCIDO")
            contexto.update(vehiculos=vehiculos, decisiones=decisiones, por_rut=por_rut)
        return contexto

    def resolver(numero_guia: str, campo: str, valor_documental: str) -> str:
        clave = (numero_guia, campo, valor_documental)
        if clave in cache:
            return cache[clave]
        if not _valor_patente_presente(valor_documental):
            # P0 patentes por asignación vigente: una patente ausente sólo se
            # completa con la asignación vigente del chofer de ESE documento
            # (nunca por convergencia ni con un documento homónimo).
            fila = por_clave.get(clave) if clave not in repetidas else None
            operacional = (resolutor_equipo.patente_operacional(fila, campo)
                           if fila is not None and resolutor_equipo is not None else None)
            cache[clave] = operacional or valor_documental
            return cache[clave]
        if canonica_ledger := ledger_patentes.get(clave):
            cache[clave] = canonica_ledger
            return canonica_ledger
        fila = por_clave.get(clave)
        if fila is not None and resolutor_equipo is not None and (
                operacional := resolutor_equipo.patente_operacional(fila, campo)):
            cache[clave] = operacional
            return operacional
        if fila is None:
            cache[clave] = valor_documental
            return valor_documental
        try:
            preparado = _contexto_convergencia() if carpeta_catalogos else None
            resultado = convergencia_vehiculo(
                campo=campo, valor_documental=valor_documental,
                rut_chofer=str(fila.get("rut_chofer", "")),
                numero_transporte=str(fila.get("numero_transporte", "")),
                filas=(preparado["por_rut"].get(normalizar_rut(str(fila.get("rut_chofer", ""))), ())
                       if preparado else filas),
                carpeta_catalogos=carpeta_catalogos,
                vehiculos_homologables=preparado["vehiculos"] if preparado else None,
                decisiones_aplicadas=preparado["decisiones"] if preparado else None,
            )
        except (OSError, ValueError):
            resultado = None
        valor = (
            resultado.valor_canonico
            if resultado is not None and resultado.decision == RESOLVER_SILENCIOSO
            else valor_documental
        )
        cache[clave] = valor
        return valor

    resolver.resuelve_ausentes = True  # gestor_viajes también le pide las patentes ausentes
    return resolver


def _valor_patente_presente(valor: object) -> bool:
    texto = str(valor or "").strip()
    return bool(texto) and texto.casefold() not in {"no encontrado", "no encontrada", "revisar", "ilegible"}


def _resumen_markdown(
    viajes,
    sin_transporte,
    clientes_no_reconocidos,
    origen: Path,
    fecha_generacion: str,
) -> str:
    confirmados = [v for v in viajes if v.estado == EstadoViaje.CONFIRMADO]
    revision = [v for v in viajes if v.estado == EstadoViaje.REQUIERE_REVISION]
    tecnicos = [v for v in viajes if v.estado == EstadoViaje.INCOMPLETO_TECNICO]
    motivos = Counter(m.value for viaje in revision for m in viaje.motivos_revision)
    lineas = [
        "# Reporte de viajes",
        "",
        f"Origen: `{origen}`",
        f"Fecha de generación: {fecha_generacion}",
        "",
        "## Resumen",
        "",
        f"- Viajes identificados: {len(viajes)}",
        f"- Viajes confirmados: {len(confirmados)}",
        f"- Viajes que requieren revisión: {len(revision)}",
        f"- Viajes pendientes por causa técnica: {len(tecnicos)}",
        f"- Documentos sin transporte: {len(sin_transporte)}",
        f"- Clientes no reconocidos: {len(clientes_no_reconocidos)}",
        "",
    ]
    if motivos:
        lineas.extend(["## Motivos de revisión", ""])
        lineas.extend(f"- {motivo}: {cantidad}" for motivo, cantidad in sorted(motivos.items()))
        lineas.append("")
    lineas.append(
        "El reporte conserva las evidencias originales y no elige silenciosamente "
        "entre valores contradictorios."
    )
    return "\n".join(lineas) + "\n"


from atlas_core.medicion_etapas import en_etapa as _en_etapa  # P0 14/12: sólo mide (sin efecto fuera de medir())
@_en_etapa('reporte.viajes')
def generar_reporte_viajes(
    ruta_csv: str | Path,
    directorio_salida: str | Path,
    *,
    carpeta_catalogos: str | Path = "catalogos",
    ruta_ledger: str | Path | None = None,
    reloj: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    calculador_rutas: Callable[[object], dict[str, str]] | None = None,
) -> dict[str, object]:
    """Agrupa viajes sin modificar la entrada ni sobrescribir otro reporte.

    `calculador_rutas` (Bloque RUTAS R1, opcional): función que recibe un
    `Viaje` y devuelve el enriquecimiento de ruta (ver
    `atlas_core.rutas.calcular_ruta_para_viaje`/`ResultadoEnriquecimientoRuta.a_dict`).
    Sin este parámetro (comportamiento por defecto, sin cambios), las
    columnas de ruta quedan vacías -- 100% compatible con reportes previos
    a este bloque.

    `ruta_ledger` (Bloque VEHÍCULO D1 -- cierre, G1 -- opcional): ruta a
    `decisiones_aplicadas.json`. Si se entrega y contiene confirmaciones
    `USAR_PATENTE_EXISTENTE`/`SELECCIONAR_OTRA_PATENTE` ya aplicadas, el
    VALOR OPERACIONAL de `patentes_tracto`/`patentes_rampla` en `viajes.csv`
    usa la patente canónica ya decidida por Javier en vez de la variante
    documental cruda -- sin tocar nunca `ruta_csv` (la evidencia original
    permanece intacta ahí y en `evidencias_documentos` de cada viaje). Sin
    este parámetro (comportamiento por defecto, sin cambios), o sin ninguna
    confirmación aplicable, el comportamiento es idéntico al de siempre.
    """
    origen = Path(ruta_csv)
    salida = Path(directorio_salida)
    _validar_rutas(origen, salida)
    sha_antes = _sha256_archivo(origen)
    filas, columnas_entrada = _leer_csv_solo_lectura(origen)
    sha_despues = _sha256_archivo(origen)
    if sha_antes != sha_despues:
        raise RuntimeError("El CSV cambió durante la lectura; se aborta el reporte")

    catalogos = Path(carpeta_catalogos)
    normalizador = _normalizador_chofer_desde_catalogo(
        cargar_catalogo_json(catalogos / "choferes.json")
    )
    ledger_patentes = (
        resolver_patentes_confirmadas_por_ledger(ruta_ledger) if ruta_ledger is not None else {}
    )
    from atlas_core.equipo_operacional import ResolutorEquipoOperacional
    resolver_patente = _resolver_patente_contextual(
        filas=filas, carpeta_catalogos=catalogos, ledger_patentes=ledger_patentes,
        resolutor_equipo=ResolutorEquipoOperacional(
            carpeta_catalogos=catalogos, ruta_ledger=origen.parent / "decisiones_aplicadas.json"),
    )
    instante = reloj()
    guias_revision_humana: set[str] = set()
    ruta_decisiones = origen.parent / "decisiones_pendientes.json"
    try:
        decisiones = json.loads(ruta_decisiones.read_text(encoding="utf-8")).get("decisiones", [])
        guias_revision_humana = {
            str((d.get("documento") or {}).get("numero_guia", "")).strip()
            for d in decisiones if d.get("estado") == "PENDIENTE"
        }
        guias_revision_humana.discard("")
    except (OSError, ValueError, TypeError):
        # Sin bandeja canónica no se inventa una clasificación nueva:
        # agrupar_viajes conserva la semántica histórica binaria.
        guias_revision_humana = None
    # Agrupaciones de viaje físico confirmadas por humano (misma carpeta que
    # el dataset y la bandeja); sin registro, agrupamiento histórico.
    from atlas_core.agrupacion_viajes import agrupaciones_activas, mapa_transporte_a_grupo
    from atlas_core.chofer_operacional import indice_choferes_operacionales
    from atlas_core.gestor_viajes import pesos_viaje_confirmados_por_ledger
    try:
        ledger_decisiones = json.loads((origen.parent / "decisiones_aplicadas.json").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        ledger_decisiones = {}
    except (OSError, ValueError) as error:
        raise RuntimeError("No se puede leer el ledger; no se publica el reporte") from error
    # La decision humana es una proyeccion operacional, nunca una edicion del CSV documental.
    from atlas_core.destino_operacional import archivos_con_destino_decidido, proyectar_destino
    from atlas_core.identidad_entrega_confirmada import identidades_confirmadas
    from atlas_core.campos_documentales import material_confirmado_vigente
    ledger_material = ledger_decisiones
    if ruta_ledger is not None and Path(ruta_ledger) != origen.parent / "decisiones_aplicadas.json":
        try:
            ledger_material = json.loads(Path(ruta_ledger).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            # El ledger opcional externo ya admite ausencia o corrupci?n.
            ledger_material = {}
    identidades_entrega = identidades_confirmadas(filas, ledger_decisiones, catalogos)
    from atlas_core.identidad_destino import IndiceIdentidadDestinos, identidad_de_fila
    indice_destinos = IndiceIdentidadDestinos.desde_carpeta(catalogos)
    filas_operacionales = []
    archivos_con_destino = archivos_con_destino_decidido(ledger_decisiones)
    for fila in filas:
        proyectada = proyectar_destino(fila, ledger_decisiones, archivos_con_decision=archivos_con_destino)
        documental = proyectada == fila
        if not documental:
            proyectada["_evidencia_documental_original"] = dict(fila)
        clave_entrega = tuple(str(fila.get(c) or "").strip() for c in ("archivo", "numero_guia", "numero_transporte"))
        if clave_entrega in identidades_entrega and documental:
            proyectada["_identidad_entrega_confirmada"] = identidades_entrega[clave_entrega]
        # Identidad física sólo de la lectura documental: un destino
        # proyectado por una decisión humana conserva su propia regla.
        if documental and (identidad := identidad_de_fila(fila, indice_destinos)) is not None:
            proyectada["_identidad_destino"] = (identidad.clave, identidad.direccion, identidad.comuna)
        if material_confirmado_vigente(ledger_material, fila) is not None:
            proyectada["_material_humano_confirmado"] = True
        filas_operacionales.append(proyectada)
    viajes, sin_transporte = agrupar_viajes(
        filas_operacionales, normalizador_chofer=normalizador, resolver_patente=resolver_patente,
        guias_revision_humana=guias_revision_humana, reloj=lambda: instante,
        agrupaciones_transporte=mapa_transporte_a_grupo(agrupaciones_activas(origen.parent)),
        pesos_viaje_confirmados=pesos_viaje_confirmados_por_ledger(ledger_decisiones),
        choferes_operacionales=indice_choferes_operacionales(ledger_decisiones),
    )
    no_reconocidos = _construir_clientes_no_reconocidos(filas, catalogos)
    fecha_generacion = instante.isoformat()

    salida.mkdir(parents=True, exist_ok=True)
    _escribir_csv(
        salida / "viajes.csv",
        COLUMNAS_VIAJES,
        [_fila_viaje(viaje, calculador_rutas) for viaje in viajes],
    )
    _escribir_csv(
        salida / "documentos_sin_transporte.csv",
        columnas_entrada,
        sin_transporte,
    )
    _escribir_csv(
        salida / "clientes_no_reconocidos.csv",
        COLUMNAS_CLIENTES_NO_RECONOCIDOS,
        no_reconocidos,
    )
    (salida / "resumen_viajes.md").write_text(
        _resumen_markdown(
            viajes, sin_transporte, no_reconocidos, origen, fecha_generacion
        ),
        encoding="utf-8",
    )

    confirmados = [v for v in viajes if v.estado == EstadoViaje.CONFIRMADO]
    revision = [v for v in viajes if v.estado == EstadoViaje.REQUIERE_REVISION]
    tecnicos = [v for v in viajes if v.estado == EstadoViaje.INCOMPLETO_TECNICO]
    manifest = {
        "version_reporte": "reporte-viajes-v2",
        "fecha_generacion": fecha_generacion,
        "origen": {"ruta": str(origen), "sha256": sha_despues},
        "esquema_entrada": {
            "columnas": columnas_entrada,
            "tipo": (
                "HISTORICO_21"
                if all(c in columnas_entrada for c in COLUMNAS_HISTORICAS)
                else "OFICIAL_15"
            ),
        },
        "totales": {
            "filas_leidas": len(filas),
            "viajes": len(viajes),
            "viajes_confirmados": len(confirmados),
            "viajes_requieren_revision": len(revision),
            "viajes_incompletos_tecnicos": len(tecnicos),
            "documentos_sin_transporte": len(sin_transporte),
            "clientes_no_reconocidos": len(no_reconocidos),
        },
        "salidas": list(ARCHIVOS_SALIDA[:-1]),
    }
    (salida / "manifest_reporte_viajes.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest
