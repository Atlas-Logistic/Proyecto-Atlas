"""Reintento automático y acotado de rutas pendientes (P0 11/12/2026).

Diagnóstico en CASA (Motor ce969ed): 94 guías sin ruta efectiva; 20 se
calculaban con el código vigente con sólo volver a intentarlo, pero ninguna
vía automática lo hacía:

1. Cola técnica (``pendientes_tecnicos.json``). Los reintentos por tiempo
   (transitorios con cooldown vencido, agotables bajo su máximo, primer
   intento de los deterministas) sólo ocurren en una reconciliación GLOBAL
   (``guias_objetivo=None``): una focal nunca barre pendientes ajenos a su
   alcance. Desde que Desktop dejó de reconciliar al abrir (19/10/2026) y el
   PULL reconcilia sólo focal, nadie corre la global: 7 guías llevaban
   semanas con su próxima oportunidad vencida (SIN_CONEXION,
   PROVEEDOR_NO_DISPONIBLE...) y 17 nunca tuvieron su primer intento.
2. Destino confirmado por un humano. Su ruta vive en el ledger
   (``ruta_operacional`` de DESTINO_OPERACIONAL_DOCUMENTO) y la proyección la
   publica; si falló al confirmar (sin conexión, base territorial ausente en
   la copia del lote B1, una regla geográfica posterior) quedaba PENDIENTE
   para siempre: el reintento de la cola re-geocodifica el texto OCR, que la
   decisión ya reemplaza, y el recálculo explícito sólo admite plantas o
   destinos del catálogo.

Este módulo, sin tocar el ledger ni crear tarjetas:

- elige las guías de la cola técnica a las que ya les corresponde reintento
  según la MISMA política de la reconciliación y las reconcilia en foco
  (dentro del alcance la reconciliación aplica su regla de siempre);
- recalcula la ruta de cada destino humano sin ruta vigente con el MISMO
  cálculo de la confirmación (``calcular_ruta_operacional``: destino del
  catálogo o geocodificación con la comuna confirmada como control) y, si es
  válida, la deja en ``metricas_procesamiento_json`` ligada a la decisión
  (``recalculo_ruta_planta.CLAVE_RUTA_OPERACIONAL``), que la proyección ya
  publica. Un intento fallido queda registrado: un motivo transitorio se
  reintenta con cooldown y máximo; uno determinista, sólo cuando cambia el
  entorno (catálogo de destinos o plantas, capacidades geográficas, base
  territorial). Se abstiene si el catálogo da más de un punto para esa
  dirección (confirmados, o confirmados y pendientes a más de 150 m): eso lo
  resuelve una persona, nunca el reintento.

Se ejecuta desde el ciclo PULL (``ejecutar_en_ciclo_pull``) como máximo una
vez cada ``INTERVALO_PULL_SEGUNDOS`` por equipo, con presupuesto de guías.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping

# 2 (14/12/2026): la calle de las direcciones del catálogo ya no se corta en la
# primera coma y el catálogo se consulta con la dirección confirmada antes del
# texto recortado; los intentos fallidos con la normalización anterior se
# repiten una vez (la huella del entorno incluye esta versión).
# 3 (17/12/2026, P-028): la identidad de un destino confirmado tolera la comuna
# impresa al final de la dirección del catálogo y la numeración OCR mixta
# («INTERIOR NUEVA O1148 SAN BERNARDO» = «INTERIOR NUEVA 01148»): se repite una
# vez cada intento fallido para que use el punto confirmado del catálogo.
VERSION = 3
CLAVE_INTENTOS = "reintento_ruta_destino_humano"
METODO = "REINTENTO_AUTOMATICO_DESTINO_HUMANO"
INTERVALO_PULL_SEGUNDOS = 30 * 60
COOLDOWN_TRANSITORIO = timedelta(minutes=30)
MAX_INTENTOS_TRANSITORIOS = 5
LIMITE_TECNICAS_POR_PASADA = 25
LIMITE_HUMANAS_POR_PASADA = 20
# Actividad Mobile continua: la pasada no espera más de esto (ver
# `ejecutar_en_ciclo_pull`) y, en un ciclo con envíos, va con menos guías.
MAXIMA_POSTERGACION_SEGUNDOS = 2 * 3600
LIMITE_TECNICAS_CON_ENVIOS = 8
LIMITE_HUMANAS_CON_ENVIOS = 6
_CAPACIDADES_RUTA = ("GEOGRAFIA", "DESTINO", "ROUTING")
ABSTENCION_AMBIGUO = "DESTINO_CATALOGO_AMBIGUO"
ABSTENCION_CONTRADICTORIO = "DESTINO_CATALOGO_CONTRADICTORIO"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _leer_json(ruta: Path, defecto):
    try:
        return json.loads(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return defecto


def _fecha(valor) -> datetime | None:
    try:
        fecha = datetime.fromisoformat(str(valor))
    except (TypeError, ValueError):
        return None
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------ cola técnica
def guias_tecnicas_vencidas(raiz_atlas: str | Path, *, instante: datetime | None = None,
                            excluir: Iterable[str] = ()) -> list[str]:
    """Guías de ``pendientes_tecnicos.json`` cuyo reintento ya corresponde
    según la política de ``reconciliar_estado_derivado`` (sin migración ni
    avance de capacidad, que la reconciliación detecta sola): transitorio o
    agotable bajo su máximo con cooldown vencido, o determinista sin ningún
    intento. Nunca las de dirección confirmada por un humano (su reintento
    útil es otro) ni las de ``excluir``."""
    from atlas_core.decisiones_pendientes import clase_de_registro_tecnico
    from atlas_core.reconciliacion_estado_derivado import (
        COOLDOWN_REINTENTO_TRANSITORIO, INTERVALO_REINTENTO, MAX_REINTENTOS_POR_CLASE,
        NOMBRE_PENDIENTES_TECNICOS, _guias_con_direccion_confirmada_por_humano,
    )
    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    instante = (instante or _ahora()).astimezone(timezone.utc)
    contenido = _leer_json(actual / NOMBRE_PENDIENTES_TECNICOS, {})
    registros = contenido.get("pendientes", []) if isinstance(contenido, dict) else []
    confirmadas = set(_guias_con_direccion_confirmada_por_humano(actual / "decisiones_aplicadas.json"))
    excluidas = {str(g).strip() for g in excluir}
    salida: list[str] = []
    for registro in registros if isinstance(registros, list) else []:
        if not isinstance(registro, dict):
            continue
        guia = str(registro.get("numero_guia") or "").strip()
        if not guia or guia in confirmadas or guia in excluidas:
            continue
        clase = clase_de_registro_tecnico(registro)
        try:
            intentos = int(registro.get("intentos_misma_evidencia") or 0)
        except (TypeError, ValueError):
            intentos = 0
        if clase == "DETERMINISTA":
            if intentos == 0:
                salida.append(guia)
            continue
        cooldown = COOLDOWN_REINTENTO_TRANSITORIO if clase == "TRANSITORIO" else INTERVALO_REINTENTO
        ultimo = _fecha(registro.get("ultimo_intento"))
        vencido = ultimo is None or instante - ultimo >= cooldown
        if intentos < MAX_REINTENTOS_POR_CLASE.get(clase, 0) and vencido:
            salida.append(guia)
    return sorted(dict.fromkeys(salida))


# ------------------------------------------------------- destino humano
def _sha_archivo(ruta: Path) -> str:
    try:
        return hashlib.sha256(ruta.read_bytes()).hexdigest()
    except OSError:
        return ""


def huella_entorno(raiz_atlas: str | Path) -> str:
    """Lo que puede hacer que el MISMO cálculo dé otro resultado: catálogo de
    destinos y de plantas, capacidades geográficas y base territorial."""
    from atlas_core.capacidades_reevaluacion import versiones_actuales
    from atlas_core.geografia.base_local import ruta_base_ine_predeterminada
    raiz = Path(raiz_atlas)
    catalogos = raiz / "catalogos_privados"
    try:
        base = ruta_base_ine_predeterminada(raiz=raiz).stat()
        firma_base = f"{base.st_size}:{int(base.st_mtime)}"
    except OSError:
        firma_base = ""
    versiones = versiones_actuales()
    contenido = {
        "version": VERSION,
        "destinos": _sha_archivo(catalogos / "destinos_maestros.json"),
        "plantas": _sha_archivo(catalogos / "plantas.json"),
        "capacidades": {k: versiones.get(k) for k in _CAPACIDADES_RUTA},
        "base_ine": firma_base,
    }
    return hashlib.sha256(json.dumps(contenido, sort_keys=True).encode("utf-8")).hexdigest()


class _ComoConfirmado:
    """Vista de un destino PENDIENTE como si estuviera confirmado: sólo para
    medir si el catálogo ubica la misma dirección en otro punto."""
    estado_calidad = "CONFIRMADO"

    def __init__(self, destino) -> None:
        self._destino = destino

    def __getattr__(self, nombre):
        return getattr(self._destino, nombre)


class _Catalogo:
    def __init__(self, carpeta: Path) -> None:
        from atlas_core.catalogo_destinos import CatalogoDestinos
        from atlas_core.identidad_destino import IndiceIdentidadDestinos
        try:
            destinos = list(CatalogoDestinos(carpeta / "destinos_maestros.json",
                                             ruta_clientes=carpeta / "clientes.json").listar())
        except (OSError, ValueError):
            destinos = []
        self.confirmados = IndiceIdentidadDestinos(destinos)
        self.todos = IndiceIdentidadDestinos(
            d if getattr(d, "estado_calidad", "") == "CONFIRMADO"
            else _ComoConfirmado(d) if getattr(d, "estado_calidad", "") == "PENDIENTE" else d
            for d in destinos)

    def abstencion(self, direccion: str, comuna: str) -> str:
        puntos = self.confirmados.puntos_confirmados(direccion, comuna)
        if puntos is not None and len(puntos) > 1:
            return ABSTENCION_AMBIGUO
        puntos = self.todos.puntos_confirmados(direccion, comuna)
        if puntos is not None and len(puntos) > 1:
            return ABSTENCION_CONTRADICTORIO
        return ""


def direccion_geocodificable(direccion: str, comuna: str) -> str:
    """Texto que se geocodifica para una dirección confirmada: sin la
    etiqueta de ciudad «SANTIAGO» ni la comuna confirmada repetidas al final,
    después de la numeración (casos reales 492251/492252 «PANAMERICANA NORTE
    22650 SANTIAGO» LAMPA, 484834 «CERRO SAN LUIS 9890 B SANTIAGO»
    QUILICURA, 464699 «CATEDRAL 758 CAUQUENES CAUQUENES»). Es la misma
    equivalencia que la ficha B1 ya aplica (``_sin_comuna_final``) y la que
    la geocodificación documental aplica cuando el texto trae la comuna
    (``_texto_geocodificable_sin_etiqueta_ciudad_santiago``); aquí la comuna
    viene aparte. Nunca cambia el ledger: sólo la consulta al proveedor."""
    from atlas_core.direccion_equivalente import comuna_oficial
    palabras = str(direccion or "").split()
    con_numero = [i for i, p in enumerate(palabras) if any(c.isdigit() for c in p)]
    if not con_numero:
        return " ".join(palabras)
    minimo = con_numero[-1] + 1
    confirmada = comuna_oficial(comuna)
    santiago = comuna_oficial("SANTIAGO")
    cambio = True
    while cambio and len(palabras) > minimo:
        cambio = False
        for largo in range(min(4, len(palabras) - minimo), 0, -1):
            cola = " ".join(palabras[-largo:])
            oficial = comuna_oficial(cola)
            if (oficial and oficial == confirmada) or (
                    oficial == santiago and confirmada and confirmada != santiago):
                palabras = palabras[:-largo]
                cambio = True
                break
    return " ".join(palabras)


def _transitorio(motivo: str) -> bool:
    from atlas_core.decisiones_pendientes import CLASE_FALLO_TRANSITORIO, clasificar_fallo_tecnico
    texto = str(motivo or "")
    return texto.startswith("ERROR_PROVEEDOR") or clasificar_fallo_tecnico(texto) == CLASE_FALLO_TRANSITORIO


def _metricas(fila: Mapping[str, object]) -> dict:
    try:
        valor = json.loads(str(fila.get("metricas_procesamiento_json") or "") or "{}")
    except ValueError:
        return {}
    return valor if isinstance(valor, dict) else {}


def _candidato(fila, ledger, archivos, catalogo: _Catalogo, plantas: set[str], huella: str,
               instante: datetime, *, manual=False) -> tuple[dict | None, str]:
    """(datos del intento o None, motivo de no intentar)."""
    from atlas_core.destino_operacional import RUTA_CALCULADA, destino_vigente, proyectar_destino
    vigente = destino_vigente(fila, ledger, archivos_con_decision=archivos)
    if not vigente:
        return None, "SIN_DESTINO_HUMANO"
    if proyectar_destino(fila, ledger, archivos_con_decision=archivos).get("estado_ruta") == RUTA_CALCULADA:
        return None, "RUTA_VIGENTE"
    if str(fila.get("planta_origen_id") or "").strip() not in plantas:
        return None, "PLANTA_ORIGEN_DESCONOCIDA"
    # La identidad se evalúa con la dirección confirmada y con su forma
    # geocodificable: basta que una de las dos sea ambigua para abstenerse.
    abstencion = (catalogo.abstencion(vigente["direccion"], vigente["comuna"])
                  or catalogo.abstencion(direccion_geocodificable(vigente["direccion"], vigente["comuna"]), vigente["comuna"]))
    if abstencion:
        return None, abstencion
    identidad = (vigente["decision_id"], vigente["direccion"], vigente["comuna"])
    previo = _metricas(fila).get(CLAVE_INTENTOS)
    previo = previo if isinstance(previo, dict) and (
        previo.get("decision_id"), previo.get("direccion"), previo.get("comuna")) == identidad else None
    if previo is not None and not manual:
        if _transitorio(str(previo.get("ultimo_motivo") or "")):
            ultimo = _fecha(previo.get("ultimo_intento"))
            if int(previo.get("intentos_transitorios") or 0) >= MAX_INTENTOS_TRANSITORIOS:
                return None, "TRANSITORIO_AGOTADO"
            if ultimo is not None and instante - ultimo < COOLDOWN_TRANSITORIO:
                return None, "EN_COOLDOWN"
        elif previo.get("huella_entorno") == huella:
            return None, "SIN_EVIDENCIA_NUEVA"
    return {"vigente": vigente, "previo": previo}, ""


def reintentar_rutas_destino_humano(
    *, raiz_atlas: str | Path, proveedor_rutas=None, proveedor_rutas_fallback=None,
    reloj: Callable[[], datetime] = _ahora, limite: int = LIMITE_HUMANAS_POR_PASADA,
    comprobar: Callable[[], None] | None = None, aplicar: bool = True,
    objetivos_manuales: dict[str, dict] | None = None,
) -> dict[str, object]:
    """Recalcula la ruta de cada documento con destino humano vigente y sin
    ruta publicada que admita un intento (ver el docstring del módulo).

    Devuelve ``recalculadas`` (guía, km, decisión), ``fallidas`` (guía,
    motivo), ``abstenciones`` (guía, motivo) y ``guias_actualizadas``. Con
    ``aplicar=False`` calcula sin escribir (simulación)."""
    from atlas_core.almacenamiento_portable import bloqueo_sesion
    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.destino_operacional import (
        archivos_con_destino_decidido, calcular_ruta_operacional, destino_vigente, ruta_valida,
    )
    from atlas_core.recalculo_ruta_planta import CLAVE_AUDITORIA, CLAVE_RUTA_OPERACIONAL
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas

    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"
    carpeta = raiz / "catalogos_privados"
    resultado: dict[str, object] = {"recalculadas": [], "fallidas": [], "abstenciones": [],
                                    "guias_actualizadas": [], "omitidas_por_limite": 0}
    if not dataset.is_file():
        return resultado
    ledger = _leer_json(actual / "decisiones_aplicadas.json", {})
    if not isinstance(ledger, dict) or not isinstance(ledger.get("aplicaciones"), list):
        return resultado
    archivos = archivos_con_destino_decidido(ledger)
    if not archivos:
        return resultado
    instante = reloj().astimezone(timezone.utc)
    try:
        plantas = {p.planta_id for p in CatalogoPlantas(carpeta / "plantas.json").listar()}
    except (OSError, ValueError):
        plantas = set()
    catalogo = _Catalogo(carpeta)
    huella = huella_entorno(raiz)
    filas = [f for f in _leer_filas(dataset, completas=True) if str(f.get("archivo") or "").strip() in archivos]
    conteo: dict[str, int] = {}
    for fila in filas:
        archivo = str(fila.get("archivo") or "").strip()
        conteo[archivo] = conteo.get(archivo, 0) + 1

    # 1) Cálculo con el proveedor real, fuera del lock del dataset.
    calculos: dict[str, dict] = {}
    for fila in filas:
        archivo = str(fila.get("archivo") or "").strip()
        guia = str(fila.get("numero_guia") or "").strip()
        if objetivos_manuales is not None and fila != objetivos_manuales.get(archivo):
            continue
        if conteo.get(archivo, 0) != 1:
            continue
        datos, motivo = _candidato(fila, ledger, archivos, catalogo, plantas, huella, instante, manual=objetivos_manuales is not None)
        if datos is None:
            if motivo in (ABSTENCION_AMBIGUO, ABSTENCION_CONTRADICTORIO, "PLANTA_ORIGEN_DESCONOCIDA",
                          "TRANSITORIO_AGOTADO"):
                resultado["abstenciones"].append({"numero_guia": guia, "archivo": archivo, "motivo": motivo})
            continue
        if len(calculos) >= max(0, int(limite)):
            resultado["omitidas_por_limite"] += 1
            continue
        if comprobar is not None:
            comprobar()
        vigente = datos["vigente"]
        try:
            ruta = calcular_ruta_operacional(
                fila, vigente["direccion"], vigente["comuna"], carpeta_catalogos=carpeta,
                proveedor_rutas=proveedor_rutas, proveedor_rutas_fallback=proveedor_rutas_fallback,
                texto_geocodificable=direccion_geocodificable(vigente["direccion"], vigente["comuna"]))
        except Exception as error:  # noqa: BLE001 -- un fallo del proveedor nunca corta la pasada
            ruta = {"estado_ruta": "PENDIENTE", "motivo": f"ERROR_PROVEEDOR: {type(error).__name__}"}
        calculos[archivo] = {"guia": guia, "vigente": vigente, "previo": datos["previo"], "ruta": ruta,
                             "valida": ruta_valida(ruta, vigente["comuna"])}
    for archivo, calculo in calculos.items():
        if calculo["valida"]:
            resultado["recalculadas"].append({"numero_guia": calculo["guia"], "archivo": archivo,
                                              "distancia_km": calculo["ruta"].get("distancia_km"),
                                              "decision_destino_id": calculo["vigente"]["decision_id"]})
        else:
            resultado["fallidas"].append({"numero_guia": calculo["guia"], "archivo": archivo,
                                          "motivo": str(calculo["ruta"].get("motivo")
                                                        or calculo["ruta"].get("estado_ruta") or "")})
    if not calculos or not aplicar:
        return resultado

    # 2) Escritura bajo el lock común del dataset, re-verificando la decisión.
    fecha = instante.isoformat()
    with bloqueo_sesion(actual, "revalidacion_dataset"):
        ledger = _leer_json(actual / "decisiones_aplicadas.json", {})
        archivos = archivos_con_destino_decidido(ledger) if isinstance(ledger, dict) else frozenset()
        filas = _leer_filas(dataset, completas=True)
        if objetivos_manuales is not None:
            if comprobar is not None:
                comprobar()
            from atlas_core.destino_operacional import proyectar_destino
            for nombre, original in objetivos_manuales.items():
                actuales = [f for f in filas if f.get("archivo") == nombre]
                if (actuales != [original] or nombre not in calculos
                        or destino_vigente(original, ledger) != calculos[nombre]["vigente"]
                        or proyectar_destino(original, ledger).get("estado_ruta") == "RUTA_CALCULADA"):
                    raise ValueError("Cambió la guía o su destino. Actualiza Revisión.")
        cambios = False
        for fila in filas:
            archivo = str(fila.get("archivo") or "").strip()
            calculo = calculos.get(archivo)
            if calculo is None:
                continue
            vigente = destino_vigente(fila, ledger, archivos_con_decision=archivos) if archivos else None
            if not vigente or (vigente["decision_id"], vigente["direccion"], vigente["comuna"]) != (
                    calculo["vigente"]["decision_id"], calculo["vigente"]["direccion"], calculo["vigente"]["comuna"]):
                resultado["abstenciones"].append({"numero_guia": calculo["guia"], "archivo": archivo,
                                                  "motivo": "CAMBIO_DURANTE_CALCULO"})
                continue
            metricas = _metricas(fila)
            ruta = calculo["ruta"]
            if calculo["valida"]:
                metricas[CLAVE_RUTA_OPERACIONAL] = {
                    "decision_id": vigente["decision_id"], "direccion": vigente["direccion"],
                    "comuna": vigente["comuna"], "ruta": dict(ruta), "calculado_en": fecha, "metodo": METODO,
                }
                auditoria = metricas.get(CLAVE_AUDITORIA)
                auditoria = list(auditoria) if isinstance(auditoria, list) else []
                auditoria.append({"fecha": fecha, "metodo": METODO, "decision_destino_id": vigente["decision_id"],
                                  "ruta_anterior": vigente.get("ruta"), "ruta_nueva": dict(ruta)})
                metricas[CLAVE_AUDITORIA] = auditoria
                metricas.pop(CLAVE_INTENTOS, None)
            else:
                previo = calculo["previo"] or {}
                motivo = str(ruta.get("motivo") or ruta.get("estado_ruta") or "")
                transitorio = _transitorio(motivo)
                metricas[CLAVE_INTENTOS] = {
                    "decision_id": vigente["decision_id"], "direccion": vigente["direccion"],
                    "planta_origen_id": fila.get("planta_origen_id"),
                    "comuna": vigente["comuna"], "ultimo_intento": fecha, "ultimo_motivo": motivo,
                    "intentos": int(previo.get("intentos") or 0) + 1,
                    "intentos_transitorios": (int(previo.get("intentos_transitorios") or 0) + 1) if transitorio else 0,
                    "huella_entorno": huella, "version": VERSION,
                }
            fila["metricas_procesamiento_json"] = json.dumps(metricas, ensure_ascii=False)
            cambios = True
            resultado["guias_actualizadas"].append(calculo["guia"])
        if cambios:
            _escribir_filas_completas(dataset, filas)
    return resultado


# ----------------------------------------------------------------- pasada
def _dataset_sin_publicar(actual: Path) -> bool:
    estado = _leer_json(actual / "estado_operacion.json", {})
    publicado = str(estado.get("dataset_sha256") or "").lower() if isinstance(estado, dict) else ""
    actual_sha = _sha_archivo(actual / "analisis_completo_guias.csv")
    return bool(publicado and actual_sha and publicado != actual_sha.lower())


def reintentar_rutas_pendientes(
    *, raiz_atlas: str | Path, proveedor_rutas=None, proveedor_rutas_fallback=None,
    reloj: Callable[[], datetime] = _ahora, comprobar: Callable[[], None] | None = None,
    limite_tecnicas: int = LIMITE_TECNICAS_POR_PASADA, limite_humanas: int = LIMITE_HUMANAS_POR_PASADA,
    reconciliar: bool = True,
) -> dict[str, object]:
    """Una pasada: destinos humanos y cola técnica vencida, y UNA
    reconciliación focal sobre esas guías (reintenta la cola con su política
    de siempre, proyecta y republica el reporte)."""
    from atlas_core.destino_operacional import archivos_con_destino_decidido
    raiz = Path(raiz_atlas)
    actual = raiz / "operacion" / "actual"
    instante = reloj().astimezone(timezone.utc)
    humanas = reintentar_rutas_destino_humano(
        raiz_atlas=raiz, proveedor_rutas=proveedor_rutas, proveedor_rutas_fallback=proveedor_rutas_fallback,
        reloj=lambda: instante, limite=limite_humanas, comprobar=comprobar)
    # Una guía con destino humano publica la ruta de la decisión: reintentar
    # su texto documental no cambia lo publicado.
    ledger = _leer_json(actual / "decisiones_aplicadas.json", {})
    con_destino_humano: set[str] = set()
    if isinstance(ledger, dict) and archivos_con_destino_decidido(ledger):
        from atlas_core.destino_operacional import destino_vigente
        from atlas_core.revalidacion_documental import _leer_filas
        archivos = archivos_con_destino_decidido(ledger)
        dataset = actual / "analisis_completo_guias.csv"
        if dataset.is_file():
            con_destino_humano = {
                str(f.get("numero_guia") or "").strip() for f in _leer_filas(dataset)
                if str(f.get("archivo") or "").strip() in archivos
                and destino_vigente(f, ledger, archivos_con_decision=archivos)}
    tecnicas = guias_tecnicas_vencidas(raiz, instante=instante, excluir=con_destino_humano)
    omitidas_tecnicas = max(0, len(tecnicas) - max(0, int(limite_tecnicas)))
    tecnicas = tecnicas[:max(0, int(limite_tecnicas))]
    resultado: dict[str, object] = {
        "version": VERSION, "en": instante.isoformat(),
        "destino_humano": humanas, "tecnicas_reintentadas": tecnicas,
        "tecnicas_omitidas_por_limite": omitidas_tecnicas, "reconciliacion": None,
    }
    actualizadas = set(humanas.get("guias_actualizadas") or [])
    objetivo = set(tecnicas) | actualizadas
    # Una pasada anterior detenida (lease perdido, turno cedido) después de
    # escribir y antes de reconciliar deja el reporte atrás del dataset: un
    # foco vacío sólo republica con la huella nueva.
    pendiente_publicar = _dataset_sin_publicar(actual)
    if reconciliar and (objetivo or pendiente_publicar):
        if comprobar is not None:
            comprobar()
        from atlas_core.reconciliacion_estado_derivado import reconciliar_estado_derivado
        reconciliacion = reconciliar_estado_derivado(
            raiz_atlas=raiz, guias_objetivo=objetivo, guias_excluir_reintento_ruta=actualizadas,
            proveedor_rutas=proveedor_rutas, proveedor_rutas_fallback=proveedor_rutas_fallback,
            reloj=lambda: instante,
        )
        resultado["reconciliacion"] = {k: reconciliacion.get(k) for k in ("reconciliado", "motivo", "version")}
    return resultado


def _marca_pull_local() -> Path:
    from atlas_core.recuperacion_incremental import _base_local
    return _base_local() / "cache" / "reintento_rutas_pendientes_ultima_pasada.json"


class ReintentoCedido(PermissionError):
    """El operador Desktop pidió el turno: la pasada se detiene sin escribir
    y no consume su intervalo (se retoma en el ciclo siguiente)."""


def ejecutar_en_ciclo_pull(
    *, raiz_atlas: str | Path, comprobar: Callable[[], None], marca: Path | None = None,
    ahora: Callable[[], float] | None = None, intervalo_segundos: float = INTERVALO_PULL_SEGUNDOS,
    hubo_envios: bool = False, maxima_postergacion_segundos: float = MAXIMA_POSTERGACION_SEGUNDOS,
) -> dict[str, object]:
    """Pasada acotada para el ciclo PULL: como máximo una cada `intervalo`
    por equipo (marca local, fuera de la custodia). Devuelve {} si no
    corresponde ejecutar.

    Un ciclo con envíos Mobile nuevos (`hubo_envios`) cede la pasada a los
    ciclos tranquilos, pero sólo hasta `maxima_postergacion_segundos` desde la
    última: con actividad Mobile continua la pasada se haría esperar para
    siempre. Pasado ese plazo corre igual, AL FINAL del ciclo (los envíos ya
    se recibieron y procesaron) y con presupuesto reducido, para no demorar
    el ciclo siguiente."""
    ahora = ahora or time.time
    marca = marca or _marca_pull_local()
    try:
        ultima = float(json.loads(marca.read_text(encoding="utf-8")).get("en_epoch", 0))
    except (OSError, ValueError, AttributeError):
        ultima = 0.0
    transcurrido = ahora() - ultima
    if transcurrido < intervalo_segundos:
        return {}
    if hubo_envios and transcurrido < maxima_postergacion_segundos:
        return {}
    marca.parent.mkdir(parents=True, exist_ok=True)
    marca.write_text(json.dumps({"en_epoch": ahora()}), encoding="utf-8")
    limites = ({"limite_tecnicas": LIMITE_TECNICAS_CON_ENVIOS, "limite_humanas": LIMITE_HUMANAS_CON_ENVIOS}
               if hubo_envios else {})
    try:
        resultado = reintentar_rutas_pendientes(raiz_atlas=raiz_atlas, comprobar=comprobar, **limites)
    except ReintentoCedido:
        marca.write_text(json.dumps({"en_epoch": ultima}), encoding="utf-8")
        raise
    return {**resultado, "forzada_por_postergacion": bool(hubo_envios)}
