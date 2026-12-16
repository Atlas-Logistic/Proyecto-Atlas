"""P0 16/12/2026 -- reprocesamiento de guías existentes con nuevas fotografías.

Distingue la IDENTIDAD DOCUMENTAL (la guía, ya registrada una sola vez en el
dataset) de la EVIDENCIA FOTOGRÁFICA (cada foto, identificada por sus bytes).
Caso real 493749: la guía entró por Mobile; una foto mejor ingresada desde
Desktop se descartaba por llamarse como una guía ya registrada, sin mirarla.

Este módulo no lee OCR ni decide por sí solo qué fila cambia: aporta las
piezas comunes que usan Desktop (``procesamiento_masivo``/``desktop_operacion``)
y Mobile (``mobile``), siempre sobre los mecanismos ya existentes (registro de
relecturas, ledger de decisiones, motivos de revisión del documento):

- ``huellas_evidencia_conocidas``: SHA-256 de fotos ya evaluadas -> documento
  canónico. Una foto idéntica nunca vuelve a pasar por OCR.
- ``comparar_evidencias``: compara campo a campo la extracción vigente con la
  nueva. Sólo un valor confiable (presente, sin motivo de duda, con formato,
  dígito verificador o fecha plausibles) cuenta como «correcto»; dos valores
  confiables distintos son una CONTRADICCIÓN, que nunca se resuelve sola.
- ``motivo_contradiccion`` / ``marcar_contradicciones``: la contradicción se
  envía a Revisión con un motivo por campo (``CHOFER_EVIDENCIA_CONTRADICTORIA``
  ...). Su prefijo es el mismo que ya marca ese campo «en duda», de modo que
  una tercera evidencia concluyente o una corrección humana (B1) lo cierran.
"""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable, Mapping

SUFIJO_MOTIVO_CONTRADICCION = "EVIDENCIA_CONTRADICTORIA"
# Prefijo por campo = el mismo con que ``procesamiento_masivo.
# _PREFIJOS_DUDA_POR_CAMPO`` reconoce un campo en duda (las patentes se
# distinguen por tipo, ambas siguen empezando por ``PATENTE_``).
_PREFIJO_CAMPO = {
    "numero_transporte": "TRANSPORTE_", "fecha": "FECHA_", "chofer": "CHOFER_", "rut_chofer": "RUT_CHOFER_",
    "cliente": "CLIENTE_", "rut_cliente": "RUT_CLIENTE_", "obra_destino": "OBRA_DESTINO_",
    "despachar_a_crudo": "DESTINO_", "patente_tracto": "PATENTE_TRACTO_", "patente_rampla": "PATENTE_RAMPLA_",
    "descripcion_material": "MATERIAL_", "peso_kg": "PESO_",
}
CAMPOS_CONTRASTADOS = tuple(c for c in _PREFIJO_CAMPO if c != "numero_transporte")
CAMPOS_TEXTO_LIBRE = frozenset({"chofer", "cliente", "obra_destino", "despachar_a_crudo", "descripcion_material"})
# Texto libre: misma lectura con variaciones OCR menores (puntuación,
# tildes, un carácter) no es contradicción; se conserva el valor vigente.
UMBRAL_TEXTO_EQUIVALENTE = 0.9
_AUSENTES = {"", "NO ENCONTRADO", "NO ENCONTRADA", "REVISAR", "ILEGIBLE", "NO DETERMINADO", "SIN DATO", "N/A"}
_MOTIVO_DEGRADADO = "DOCUMENTO_DEGRADADO"


def motivo_contradiccion(campo: str) -> str:
    return _PREFIJO_CAMPO[campo] + SUFIJO_MOTIVO_CONTRADICCION


MOTIVOS_CONTRADICCION = frozenset(motivo_contradiccion(c) for c in _PREFIJO_CAMPO)


def campo_de_motivo_contradiccion(motivo: str) -> str | None:
    return next((c for c in _PREFIJO_CAMPO if motivo_contradiccion(c) == motivo), None)


def motivos(fila: Mapping[str, object]) -> set[str]:
    return {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}


def ausente(valor: object) -> bool:
    return str(valor or "").strip().upper() in _AUSENTES


def _texto(valor: object) -> str:
    plano = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", plano.upper()).split())


def valor_normalizado(campo: str, valor: object) -> str:
    texto = str(valor or "").strip()
    if campo in {"rut_chofer", "rut_cliente"}:
        return re.sub(r"[^0-9K]", "", texto.upper()).lstrip("0")
    if campo in {"patente_tracto", "patente_rampla", "numero_transporte"}:
        return re.sub(r"[^0-9A-Z]", "", texto.upper())
    if campo == "peso_kg":
        digitos = re.sub(r"\D", "", texto)
        return digitos.lstrip("0") or digitos
    if campo == "fecha":
        return texto
    return _texto(texto)


def _fecha(valor: object) -> date | None:
    try:
        return datetime.strptime(str(valor or "").strip(), "%d-%m-%Y").date()
    except ValueError:
        return None


def _fecha_referencia(fila: Mapping[str, object]) -> date | None:
    """Día en que Atlas recibió la guía (recepción real o ingesta): una
    fecha de emisión posterior es imposible."""
    try:
        metricas = json.loads(str(fila.get("metricas_procesamiento_json") or "{}"))
    except ValueError:
        metricas = {}
    recepcion = metricas.get("fecha_recepcion_utc", "") if isinstance(metricas, dict) else ""
    for texto in (recepcion, fila.get("fecha_ingesta_utc", "")):
        texto = str(texto or "").strip()[:10]
        try:
            return date.fromisoformat(texto)
        except ValueError:
            continue
    return None


def _formato_valido(campo: str, valor: str, fila: Mapping[str, object]) -> bool:
    if campo == "fecha":
        emision = _fecha(valor)
        if emision is None or emision.year < 2000:
            return False
        referencia = _fecha_referencia(fila) or date.today()
        return emision <= referencia + timedelta(days=1)
    if campo in {"rut_chofer", "rut_cliente"}:
        from atlas_core.modelos import EstadoValidacion
        from atlas_core.validadores import validar_rut_chileno
        return validar_rut_chileno(valor).estado == EstadoValidacion.VALIDO
    if campo in {"patente_tracto", "patente_rampla"}:
        return bool(re.fullmatch(r"[A-Z]{2,4}\d{2,4}", valor_normalizado(campo, valor)))
    if campo == "peso_kg":
        return bool(re.fullmatch(r"\d{2,6}", str(valor).strip()))
    if campo == "numero_transporte":
        return bool(re.fullmatch(r"\d{10}", str(valor).strip()))
    return True


# Una guía se emite días antes de recibirse; una fecha muy anterior a la
# recepción es, ante otra lectura cercana, un error de OCR (año/mes mal leído).
DIAS_FECHA_PLAUSIBLE = 45


def _fecha_plausible(valor: str, referencia: date | None) -> bool:
    emision = _fecha(valor)
    return bool(emision and referencia and timedelta(days=-1) <= referencia - emision <= timedelta(days=DIAS_FECHA_PLAUSIBLE))


def campo_en_duda(fila: Mapping[str, object], campo: str) -> bool:
    from atlas_core.procesamiento_masivo import _PREFIJOS_DUDA_POR_CAMPO
    prefijos = tuple(_PREFIJOS_DUDA_POR_CAMPO.get(campo, ())) + (_PREFIJO_CAMPO.get(campo, "\0"),)
    return any(m.startswith(prefijos) for m in motivos(fila))


def valor_confiable(fila: Mapping[str, object], campo: str) -> bool:
    """El valor puede tenerse por correcto: presente, de un documento no
    degradado, sin motivo de duda propio y con formato plausible."""
    valor = str(fila.get(campo, "") or "").strip()
    if ausente(valor) or _MOTIVO_DEGRADADO in motivos(fila) or campo_en_duda(fila, campo):
        return False
    return _formato_valido(campo, valor, fila)


def equivalentes(campo: str, a: object, b: object) -> bool:
    na, nb = valor_normalizado(campo, a), valor_normalizado(campo, b)
    if na == nb:
        return True
    return campo in CAMPOS_TEXTO_LIBRE and bool(na and nb) and SequenceMatcher(None, na, nb).ratio() >= UMBRAL_TEXTO_EQUIVALENTE


@dataclass
class ComparacionEvidencias:
    # campo -> [vigente, nueva]: ambos confiables y distintos (a Revisión).
    contradicciones: dict[str, list[str]] = field(default_factory=dict)
    # vigente confiable, nueva distinta pero dudosa: no concluyente.
    no_concluyentes: dict[str, list[str]] = field(default_factory=dict)
    # texto libre equivalente: se conserva el valor vigente (no degrada).
    conservar: dict[str, str] = field(default_factory=dict)
    # vigente ausente o en duda y nueva confiable: corrección concluyente.
    corregibles: dict[str, list[str]] = field(default_factory=dict)


def comparar_evidencias(
    vigente: Mapping[str, object], nueva: Mapping[str, object], *,
    campos_con_decision_humana: Iterable[str] = (),
    nueva_estrictamente_mejor: bool = False,
) -> ComparacionEvidencias:
    """Compara dos extracciones del MISMO documento, campo a campo. Un campo
    fijado por una persona (ledger) nunca se contrasta: su valor se conserva
    siempre por el mecanismo de promoción existente.

    `nueva_estrictamente_mejor` (menos dudas y ninguna nueva, documento no
    degradado): una captura claramente mejor corrige el TEXTO LIBRE ilegible
    de la anterior (caso 474699); los campos estructurados (fecha, RUT,
    patentes, peso) siguen exigiendo concordancia o van a Revisión."""
    humanos = set(campos_con_decision_humana)
    resultado = ComparacionEvidencias()
    for campo in CAMPOS_CONTRASTADOS:
        if campo in humanos:
            continue
        anterior, nuevo = str(vigente.get(campo, "") or "").strip(), str(nueva.get(campo, "") or "").strip()
        if ausente(nuevo):
            continue  # una lectura que no ve un dato no lo contradice
        if not ausente(anterior) and equivalentes(campo, anterior, nuevo):
            if anterior != nuevo and campo in CAMPOS_TEXTO_LIBRE and valor_confiable(vigente, campo):
                resultado.conservar[campo] = anterior
            continue
        vigente_confiable, nueva_confiable = valor_confiable(vigente, campo), valor_confiable(nueva, campo)
        if vigente_confiable and nueva_confiable and campo == "fecha":
            referencia = _fecha_referencia(vigente) or _fecha_referencia(nueva)
            vigente_plausible, nueva_plausible = (_fecha_plausible(anterior, referencia),
                                                  _fecha_plausible(nuevo, referencia))
            if nueva_plausible and not vigente_plausible:
                resultado.corregibles[campo] = [anterior, nuevo]
                continue
            if vigente_plausible and not nueva_plausible:
                resultado.no_concluyentes[campo] = [anterior, nuevo]
                continue
        if vigente_confiable and nueva_confiable and nueva_estrictamente_mejor and campo in CAMPOS_TEXTO_LIBRE:
            resultado.corregibles[campo] = [anterior, nuevo]
        elif vigente_confiable and nueva_confiable:
            resultado.contradicciones[campo] = [anterior, nuevo]
        elif vigente_confiable:
            resultado.no_concluyentes[campo] = [anterior, nuevo]
        elif nueva_confiable:
            resultado.corregibles[campo] = [anterior, nuevo]
    return resultado


def contradiccion_de_transporte(
    vigente: Mapping[str, object], nueva: Mapping[str, object], *,
    identidades_existentes: Iterable[tuple[str, str]], transporte_con_decision_humana: bool,
) -> list[str] | None:
    """Misma guía, transporte distinto que el OCR no explica (``_evaluar_
    relectura`` ya rechazó la relectura por IDENTIDAD_DISTINTA): es una
    contradicción de identidad si ambos transportes son confiables y el
    nuevo no pertenece a otro documento ya registrado."""
    guia = str(vigente.get("numero_guia", "")).strip()
    anterior = str(vigente.get("numero_transporte", "")).strip()
    nuevo = str(nueva.get("numero_transporte", "")).strip()
    if (transporte_con_decision_humana or str(nueva.get("numero_guia", "")).strip() != guia or anterior == nuevo
            or not valor_confiable(vigente, "numero_transporte") or not valor_confiable(nueva, "numero_transporte")):
        return None
    if any(str(t).strip() == nuevo and str(g).strip() != guia for g, t in identidades_existentes):
        return None
    return [anterior, nuevo]


def campos_con_decision_humana(aplicaciones: list[Mapping[str, object]], fila: Mapping[str, str]) -> set[str]:
    from atlas_core.revalidacion_documental import _hay_decision_humana_para_campo
    return {c for c in _PREFIJO_CAMPO if _hay_decision_humana_para_campo(aplicaciones, fila=fila, campo=c)}


def leer_aplicaciones(dataset: Path) -> list[Mapping[str, object]]:
    try:
        contenido = json.loads((Path(dataset).parent / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    aplicaciones = contenido.get("aplicaciones", []) if isinstance(contenido, Mapping) else []
    return [a for a in aplicaciones if isinstance(a, Mapping)]


# --- Revisión de contradicciones ---------------------------------------------

def _aplicar_motivos(fila: dict[str, str], nuevos: set[str]) -> None:
    from atlas_core.revalidacion_documental import SEPARADOR_MOTIVOS, _indicadores_documentales_coherentes
    ordenados = sorted(nuevos)
    fila["motivos_revision_documento"] = SEPARADOR_MOTIVOS.join(ordenados)
    indicador, documental, operacional = _indicadores_documentales_coherentes(
        ordenados, str(fila.get("estado_ruta", "")).strip())
    fila["indicador_revision"] = indicador
    fila["estado_documental"] = documental
    fila["estado_operacional"] = operacional


def marcar_contradicciones(dataset: Path, *, archivo: str, campos: Iterable[str]) -> list[str]:
    """Envía el documento a Revisión sin tocar ningún valor: agrega un motivo
    por campo contradicho a la fila de `archivo` (única) y recalcula sus
    indicadores. Devuelve los motivos agregados (vacío si ya estaban)."""
    from atlas_core.almacenamiento_portable import bloqueo_sesion
    from atlas_core.revalidacion_documental import _escribir_filas_completas, _leer_filas
    pedidos = {motivo_contradiccion(c) for c in campos if c in _PREFIJO_CAMPO}
    if not pedidos:
        return []
    with bloqueo_sesion(Path(dataset).parent, "revalidacion_dataset"):
        filas = _leer_filas(Path(dataset))
        indices = [i for i, f in enumerate(filas) if str(f.get("archivo", "")) == archivo]
        if len(indices) != 1:
            raise ValueError(f"Contradicción de {archivo!r}: se esperaba una fila, hay {len(indices)}")
        fila = filas[indices[0]]
        actuales = motivos(fila)
        agregados = sorted(pedidos - actuales)
        if agregados:
            _aplicar_motivos(fila, actuales | pedidos)
            _escribir_filas_completas(Path(dataset), filas)
    return agregados


def retirar_contradiccion(fila: dict[str, str], campo: str) -> bool:
    """En memoria: retira el motivo de contradicción de `campo` (una persona
    lo resolvió) y recalcula los indicadores. Devuelve si había motivo."""
    actuales = motivos(fila)
    motivo = motivo_contradiccion(campo) if campo in _PREFIJO_CAMPO else ""
    if motivo not in actuales:
        return False
    _aplicar_motivos(fila, actuales - {motivo})
    return True


def tiene_contradiccion(fila: Mapping[str, object], campo: str) -> bool:
    return campo in _PREFIJO_CAMPO and motivo_contradiccion(campo) in motivos(fila)


# --- Huellas de evidencia ya evaluada ------------------------------------------

def _archivos_dataset(dataset: Path) -> set[str]:
    if not Path(dataset).is_file():
        return set()
    csv.field_size_limit(2147483647)
    with Path(dataset).open(encoding="utf-8-sig", newline="") as f:
        return {str(r.get("archivo", "")).strip() for r in csv.DictReader(f, delimiter=";")} - {""}


def huellas_evidencia_conocidas(
    raiz_atlas: str | Path, *, version_reglas: int, excluir_lote: str = "", excluir_archivo: str = "",
) -> dict[str, str]:
    """SHA-256 -> `archivo` canónico de cada foto que Atlas ya evaluó para un
    documento registrado. Sólo lee lo que ya existe:

    - ``relecturas_documentales.json``: evidencias vigentes y todas las
      relecturas evaluadas (una rechazada con reglas anteriores a
      `version_reglas` no cuenta: puede reevaluarse);
    - manifiestos de ingesta Desktop (``actual/manifiestos_ingesta``): la
      foto del lote más antiguo con el nombre de una fila es su evidencia
      original (mismo criterio que ``resolver_ruta_evidencia``);
    - envíos Mobile que crearon fila propia (``imagen_sha256``).
    """
    from atlas_core.evidencia_documental import RELECTURA_PROMOVIDA, leer_registro_relecturas
    raiz = Path(raiz_atlas)
    dataset = raiz / "operacion" / "actual" / "analisis_completo_guias.csv"
    archivos = _archivos_dataset(dataset)
    huellas: dict[str, str] = {}

    def anotar(sha: object, archivo: str) -> None:
        sha = str(sha or "").strip().lower()
        if len(sha) == 64 and archivo and archivo != excluir_archivo:
            huellas.setdefault(sha, archivo)

    for archivo, documento in leer_registro_relecturas(raiz)["documentos"].items():
        if archivo not in archivos:
            continue
        anotar((documento.get("vigente") or {}).get("sha256"), archivo)
        for entrada in documento.get("historial") or []:
            if str(entrada.get("lote", "")) == excluir_lote:
                continue
            if entrada.get("resultado") == RELECTURA_PROMOVIDA or int(entrada.get("reglas") or 1) >= version_reglas:
                anotar(entrada.get("sha256"), archivo)
            anotar((entrada.get("anterior") or {}).get("sha256"), archivo)

    carpeta_manifiestos = dataset.parent / "manifiestos_ingesta"
    if carpeta_manifiestos.is_dir():
        originales: set[str] = set()
        for manifiesto in sorted(carpeta_manifiestos.glob("*.json")):
            if manifiesto.stem == excluir_lote:
                continue
            try:
                seleccion = json.loads(manifiesto.read_text(encoding="utf-8")).get("seleccion") or []
            except (OSError, ValueError, AttributeError):
                continue
            for entrada in seleccion:
                if not isinstance(entrada, Mapping):
                    continue
                nombre = str(entrada.get("nombre_archivo", "")).strip()
                if nombre in archivos and nombre not in originales:
                    originales.add(nombre)
                    anotar(entrada.get("sha256"), nombre)

    envios = raiz / "operacion" / "mobile" / "envios"
    if envios.is_dir():
        for ruta in envios.glob("*/envio.json"):
            try:
                registro = json.loads(ruta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            propio = str(registro.get("archivo_dataset", "") or "").strip()
            if propio in archivos:
                anotar(registro.get("imagen_sha256"), propio)
    return huellas


def ruta_relativa_evidencia(raiz_atlas: str | Path, ruta: str | Path) -> str:
    """Ruta de una foto bajo ``<raiz>/operacion``, relativa a la raíz y con
    separador ``/`` (portable entre equipos), para el registro de relecturas."""
    relativa = Path(ruta).resolve().relative_to(Path(raiz_atlas).resolve())
    if not relativa.parts or relativa.parts[0] != "operacion":
        raise ValueError(f"la evidencia {ruta} no está bajo operacion/")
    return relativa.as_posix()
