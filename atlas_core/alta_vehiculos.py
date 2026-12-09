"""Alta autónoma de vehículos (Atlas Desktop, Catálogos › Vehículos).

Validación pura, sin escritura, compartida por la acción oficial
``VEHICULO_REGISTRAR`` (atlas_core.acciones_operacionales) y por la revisión
previa de ``alta_vehiculo.py --solo-validar``: la misma regla decide antes y
bajo el turno.

* Patente con formato chileno: ``AA9999`` (antiguo) o ``AAAA99`` (actual); se
  aceptan espacios, puntos y guiones al escribirla.
* Tipo: tracto (``TRACTO``), rampla (``CARRO``) o camión rígido (``CAMION_RIGIDO``).
* Duplicados dentro del catálogo de la empresa: la patente no puede existir ni
  como patente canónica ni como alias, en ningún estado. Un vehículo observado
  por OCR se confirma por su flujo de revisión; uno inactivo se reactiva, nunca
  se vuelve a dar de alta.
* Patentes que difieren sólo por una confusión OCR conocida se informan como
  ``similares`` (no bloquean: hay vehículos reales que difieren en un carácter).
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from atlas_core.catalogo_vehiculos import (
    CatalogoVehiculosCargado,
    ErrorCatalogoVehiculos,
    cargar_catalogo_vehiculos,
    es_confusion_ocr_de_patente,
)

TIPOS = {"TRACTO": "tracto", "CARRO": "rampla", "CAMION_RIGIDO": "camión rígido"}
_SINONIMOS_TIPO = {"TRACTO": "TRACTO", "CARRO": "CARRO", "RAMPLA": "CARRO", "CAMION_RIGIDO": "CAMION_RIGIDO",
                   "CAMION RIGIDO": "CAMION_RIGIDO", "CAMION-RIGIDO": "CAMION_RIGIDO"}
_FORMATO = re.compile(r"[A-Z]{2}\d{4}|[A-Z]{4}\d{2}")


class ErrorAltaVehiculo(ValueError):
    def __init__(self, codigo: str, detalle: str) -> None:
        super().__init__(detalle)
        self.codigo, self.detalle = codigo, detalle


def normalizar_patente_alta(valor: object) -> str:
    patente = re.sub(r"[\s.\-]", "", str(valor or "")).upper()
    if not _FORMATO.fullmatch(patente):
        raise ErrorAltaVehiculo("PATENTE_INVALIDA", "Patente inválida: use el formato AB1234 o BCDF12.")
    return patente


def normalizar_tipo_alta(valor: object) -> str:
    texto = "".join(c for c in unicodedata.normalize("NFKD", str(valor or "")) if not unicodedata.combining(c))
    tipo = _SINONIMOS_TIPO.get(" ".join(texto.split()).upper())
    if tipo is None:
        raise ErrorAltaVehiculo("TIPO_INVALIDO", "Tipo inválido: tracto, rampla o camión rígido.")
    return tipo


def validar_alta(catalogo: CatalogoVehiculosCargado, patente: object, tipo: object) -> dict[str, object]:
    """Patente y tipo normalizados más las patentes similares; rechaza duplicados."""
    patente, tipo = normalizar_patente_alta(patente), normalizar_tipo_alta(tipo)
    if catalogo.formato != "V1":
        raise ErrorAltaVehiculo("CATALOGO_NO_V1", "El catálogo de vehículos de la empresa no admite altas (formato antiguo).")
    for vehiculo in catalogo.vehiculos:
        if patente != vehiculo.patente_canonica and patente not in vehiculo.aliases:
            continue
        if vehiculo.estado_vigencia == "INACTIVO":
            raise ErrorAltaVehiculo("PATENTE_INACTIVA", f"La patente {patente} ya existe como vehículo inactivo de la empresa.")
        if vehiculo.estado_calidad == "CONFIRMADO":
            raise ErrorAltaVehiculo("PATENTE_DUPLICADA", f"La patente {patente} ya está registrada en la empresa.")
        if vehiculo.estado_calidad == "RECHAZADO":
            raise ErrorAltaVehiculo("PATENTE_RECHAZADA", f"La patente {patente} fue descartada antes en la empresa.")
        raise ErrorAltaVehiculo("PATENTE_EN_REVISION",
                                f"La patente {patente} ya fue detectada en guías y espera revisión en vehículos pendientes.")
    similares = sorted(v.patente_canonica for v in catalogo.vehiculos
                       if v.estado_vigencia == "ACTIVO" and es_confusion_ocr_de_patente(patente, v.patente_canonica))
    return {"patente": patente, "tipo": tipo, "tipo_texto": TIPOS[tipo], "similares": similares}


def validar_alta_en_ruta(ruta: str | Path, patente: object, tipo: object) -> dict[str, object]:
    patente, tipo = normalizar_patente_alta(patente), normalizar_tipo_alta(tipo)
    try:
        catalogo = cargar_catalogo_vehiculos(Path(ruta))
    except (ErrorCatalogoVehiculos, OSError, ValueError) as error:  # ausente o ilegible: no se da de alta a ciegas
        raise ErrorAltaVehiculo("CATALOGO_NO_DISPONIBLE", "No se pudo leer el catálogo de vehículos de la empresa.") from error
    return validar_alta(catalogo, patente, tipo)
