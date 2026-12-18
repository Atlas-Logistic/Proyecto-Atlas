"""P0 18/12 (guía 494023) -- viajes candidatos para una guía sin transporte.

Una guía cuyo transporte no se pudo leer (ausente, incompleto o descartado)
queda fuera de todo viaje. Para que una persona la resuelva rápido, la
tarjeta de Revisión muestra los viajes vigentes que COMPARTEN evidencia con
ella: guías correlativas, mismo chofer, misma patente, mismo cliente,
destino o fecha, o un transporte compatible con la lectura OCR parcial.

Reglas (decisión de Javier, requisito 5):

- Es sólo una sugerencia explicada: nunca se asocia nada aquí. La persona
  escribe el transporte con B1 en la tarjeta (vista previa, confirmación y
  auditoría del canal oficial, con las protecciones de integridad del viaje).
- Cada candidato lleva sus señales Y sus contradicciones (otra patente, otro
  chofer, otra fecha). Un candidato contradicho nunca se presenta como seguro.
- Nunca se completa ni se "adivina" un dígito de una lectura parcial.

P-036 fase 2 (requisito 6, casos 480728 y 472126): cada señal pesa según
lo que prueba (guía correlativa o lectura OCR parcial > patente o chofer >
destino, fecha o cliente, que en MBT casi siempre es AZA), una lectura OCR
parcial INCOMPATIBLE con el transporte es una contradicción (antes
0000361074 encabezaba 480728 aunque su lectura «000036042» lo descarta), y
cada candidato trae su nivel (PROBABLE / POSIBLE / DUDOSO) y el detalle
concreto de cada coincidencia y contradicción (qué guía y qué valor).
Nada se aplica solo: un candidato DUDOSO se muestra como tal.

Módulo puro: no lee archivos ni escribe datos.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import Iterable, Mapping

# Folios emitidos por AZA en secuencia: ±3 son minutos de diferencia.
DISTANCIA_FOLIO_CORRELATIVO = 3
# Universo de candidatos: guías cercanas en folio o en fecha.
DISTANCIA_FOLIO_UNIVERSO = 50
DIAS_UNIVERSO = 3
MAXIMO_CANDIDATOS = 5
UMBRAL_NOMBRE_PARECIDO = 0.8

_AUSENTES = {"", "NO ENCONTRADO", "REVISAR", "ILEGIBLE", "NO_ENCONTRADO"}

SENAL_FOLIO_CORRELATIVO = "FOLIO_CORRELATIVO"
SENAL_CHOFER = "CHOFER"
SENAL_PATENTE = "PATENTE"
SENAL_CLIENTE = "CLIENTE"
SENAL_DESTINO = "DESTINO"
SENAL_FECHA = "FECHA"
SENAL_LECTURA_PARCIAL = "LECTURA_PARCIAL"

CONFLICTO_PATENTE = "OTRA_PATENTE"
CONFLICTO_CHOFER = "OTRO_CHOFER"
CONFLICTO_FECHA = "OTRA_FECHA"
CONFLICTO_LECTURA = "NO_COINCIDE_CON_LECTURA_OCR"

# Peso de cada señal y de cada contradicción en el orden de los candidatos.
PESOS = {
    SENAL_FOLIO_CORRELATIVO: 3, SENAL_LECTURA_PARCIAL: 3, SENAL_PATENTE: 2, SENAL_CHOFER: 2,
    SENAL_DESTINO: 1, SENAL_FECHA: 1, SENAL_CLIENTE: 1,
    CONFLICTO_PATENTE: -3, CONFLICTO_CHOFER: -3, CONFLICTO_FECHA: -2, CONFLICTO_LECTURA: -4,
}
# Señales que por sí solas identifican el viaje (cliente y fecha no: casi
# todas las guías de MBT son del mismo cliente y del mismo día).
SENALES_FUERTES = frozenset({SENAL_FOLIO_CORRELATIVO, SENAL_LECTURA_PARCIAL, SENAL_PATENTE, SENAL_CHOFER,
                             SENAL_DESTINO})
NIVEL_PROBABLE, NIVEL_POSIBLE, NIVEL_DUDOSO = "PROBABLE", "POSIBLE", "DUDOSO"
_ORDEN_NIVEL = {NIVEL_PROBABLE: 0, NIVEL_POSIBLE: 1, NIVEL_DUDOSO: 2}
# Dígitos significativos mínimos para que una lectura parcial descarte candidatos.
MINIMO_DIGITOS_LECTURA = 5

TEXTOS = {
    SENAL_FOLIO_CORRELATIVO: "guía correlativa",
    SENAL_CHOFER: "mismo chofer",
    SENAL_PATENTE: "misma patente",
    SENAL_CLIENTE: "mismo cliente",
    SENAL_DESTINO: "mismo destino",
    SENAL_FECHA: "misma fecha",
    SENAL_LECTURA_PARCIAL: "coincide con la lectura OCR parcial",
    CONFLICTO_PATENTE: "otra patente",
    CONFLICTO_CHOFER: "otro chofer",
    CONFLICTO_FECHA: "otra fecha",
    CONFLICTO_LECTURA: "no coincide con la lectura OCR",
}


def _texto(fila: Mapping[str, object], campo: str) -> str:
    return str(fila.get(campo, "") or "").strip()


def _presente(valor: str) -> bool:
    return valor.strip().upper() not in _AUSENTES


def _plano(valor: str) -> str:
    sin_tilde = unicodedata.normalize("NFKD", valor).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Z0-9]", "", sin_tilde.upper())


def _rut(valor: str) -> str:
    plano = _plano(valor)
    return plano.lstrip("0") if re.fullmatch(r"\d{7,8}[0-9K]", plano) else ""


def _fecha(valor: str) -> date | None:
    try:
        return datetime.strptime(valor.strip(), "%d-%m-%Y").date()
    except ValueError:
        return None


def _folio(fila: Mapping[str, object]) -> int | None:
    guia = _texto(fila, "numero_guia")
    return int(guia) if guia.isdigit() else None


def _parecido(a: str, b: str) -> bool:
    a, b = _plano(a), _plano(b)
    if not a or not b:
        return False
    return a == b or SequenceMatcher(None, a, b).ratio() >= UMBRAL_NOMBRE_PARECIDO


def digitos_lectura(valor: object) -> str:
    """Dígitos de una lectura OCR de transporte ("" si no es numérica)."""
    texto = re.sub(r"[\s.\-]", "", str(valor or ""))
    return texto if texto.isdigit() and texto.isascii() else ""


def compatible_con_lectura(lectura: str, transporte: str) -> bool:
    """Un transporte canónico es compatible con una lectura parcial cuando
    difiere de ella en a lo más UNA edición (un dígito perdido, de más o
    cambiado), comparando los dígitos significativos. Nunca la completa."""
    a = digitos_lectura(lectura).lstrip("0")
    b = digitos_lectura(transporte).lstrip("0")
    if not a or not b or a == b:
        return bool(a) and a == b
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    corto, largo = (a, b) if len(a) < len(b) else (b, a)
    return any(largo[:i] + largo[i + 1:] == corto for i in range(len(largo)))


def _es_transporte_canonico(valor: str) -> bool:
    from atlas_core.numero_transporte import es_canonico
    return es_canonico(valor)


def candidatos_viaje(
    fila: Mapping[str, object], filas: Iterable[Mapping[str, object]], *, lectura_ocr: str = "",
) -> list[dict[str, object]]:
    """Viajes vigentes que comparten evidencia con `fila`, explicados.

    Cada candidato: ``{"numero_transporte", "guias", "senales", "conflictos",
    "explicacion", "puntaje"}``. Ordenados por puntaje (señales menos
    contradicciones); se omiten los que no tienen señales suficientes."""
    archivo = _texto(fila, "archivo")
    folio = _folio(fila)
    fecha = _fecha(_texto(fila, "fecha"))
    patente = _plano(_texto(fila, "patente_tracto")) if _presente(_texto(fila, "patente_tracto")) else ""
    rut = _rut(_texto(fila, "rut_chofer"))
    chofer = _texto(fila, "chofer") if _presente(_texto(fila, "chofer")) else ""
    rut_cliente = _rut(_texto(fila, "rut_cliente"))
    cliente = _texto(fila, "cliente") if _presente(_texto(fila, "cliente")) else ""
    destino = _texto(fila, "cod_destinatario") if _presente(_texto(fila, "cod_destinatario")) else ""
    lectura = digitos_lectura(lectura_ocr)

    grupos: dict[str, list[Mapping[str, object]]] = defaultdict(list)
    for otra in filas:
        if _texto(otra, "archivo") == archivo or _texto(otra, "estado_procesamiento") != "OK":
            continue
        transporte = _texto(otra, "numero_transporte")
        if not _es_transporte_canonico(transporte):
            continue
        grupos[transporte].append(otra)

    candidatos = []
    lectura_util = len(lectura.lstrip("0")) >= MINIMO_DIGITOS_LECTURA
    for transporte, guias in grupos.items():
        cercano = any(
            (folio is not None and _folio(g) is not None and abs(_folio(g) - folio) <= DISTANCIA_FOLIO_UNIVERSO)
            or (fecha is not None and _fecha(_texto(g, "fecha")) is not None
                and abs((_fecha(_texto(g, "fecha")) - fecha).days) <= DIAS_UNIVERSO)
            for g in guias)
        parcial = bool(lectura) and compatible_con_lectura(lectura, transporte)
        if not cercano and not parcial:
            continue
        senales: dict[str, str] = {}
        conflictos: dict[str, str] = {}

        def anotar(destino: dict[str, str], clave: str, detalle: str) -> None:
            destino.setdefault(clave, detalle)

        if parcial:
            anotar(senales, SENAL_LECTURA_PARCIAL, f"lectura OCR {lectura} ≈ {transporte}")
        elif lectura_util:
            anotar(conflictos, CONFLICTO_LECTURA, f"lectura OCR {lectura} no es compatible con {transporte}")
        for g in sorted(guias, key=lambda x: abs((_folio(x) or 0) - (folio or 0))):
            guia_g = _texto(g, "numero_guia")
            folio_g = _folio(g)
            if folio is not None and folio_g is not None and 0 < abs(folio_g - folio) <= DISTANCIA_FOLIO_CORRELATIVO:
                anotar(senales, SENAL_FOLIO_CORRELATIVO, f"guía {guia_g} a {abs(folio_g - folio)} folio(s)")
            patente_g = _plano(_texto(g, "patente_tracto")) if _presente(_texto(g, "patente_tracto")) else ""
            if patente and patente_g:
                if patente == patente_g:
                    anotar(senales, SENAL_PATENTE, f"patente {patente_g} (guía {guia_g})")
                else:
                    anotar(conflictos, CONFLICTO_PATENTE, f"patente {patente_g} en la guía {guia_g}, esta dice {patente}")
            rut_g = _rut(_texto(g, "rut_chofer"))
            if rut and rut_g:
                if rut == rut_g:
                    anotar(senales, SENAL_CHOFER, f"chofer {_texto(g, 'chofer') or rut_g} (guía {guia_g})")
                else:
                    anotar(conflictos, CONFLICTO_CHOFER,
                           f"chofer {_texto(g, 'chofer') or rut_g} en la guía {guia_g}, esta dice {chofer or rut}")
            elif chofer and _presente(_texto(g, "chofer")) and _parecido(chofer, _texto(g, "chofer")):
                anotar(senales, SENAL_CHOFER, f"chofer {_texto(g, 'chofer')} (guía {guia_g})")
            rut_cliente_g = _rut(_texto(g, "rut_cliente"))
            if (rut_cliente and rut_cliente == rut_cliente_g) or (
                    cliente and _presente(_texto(g, "cliente")) and _parecido(cliente, _texto(g, "cliente"))):
                anotar(senales, SENAL_CLIENTE, f"cliente {_texto(g, 'cliente') or rut_cliente_g}")
            if destino and _plano(destino) == _plano(_texto(g, "cod_destinatario")):
                anotar(senales, SENAL_DESTINO, f"destinatario {destino} (guía {guia_g})")
            fecha_g = _fecha(_texto(g, "fecha"))
            if fecha and fecha_g and fecha == fecha_g:
                anotar(senales, SENAL_FECHA, f"fecha {_texto(g, 'fecha')}")
        if fecha and all(_fecha(_texto(g, "fecha")) not in (None, fecha) for g in guias):
            fechas = sorted({_texto(g, "fecha") for g in guias})
            anotar(conflictos, CONFLICTO_FECHA, f"el viaje es del {', '.join(fechas)}; esta guía dice {_texto(fila, 'fecha')}")
        # La patente coincide con una guía y contradice otra: no es contradicción del viaje.
        if SENAL_PATENTE in senales:
            conflictos.pop(CONFLICTO_PATENTE, None)
        if SENAL_CHOFER in senales:
            conflictos.pop(CONFLICTO_CHOFER, None)
        if not (set(senales) & SENALES_FUERTES) or (len(senales) < 2 and SENAL_LECTURA_PARCIAL not in senales):
            continue
        orden = [SENAL_FOLIO_CORRELATIVO, SENAL_LECTURA_PARCIAL, SENAL_CHOFER, SENAL_PATENTE,
                 SENAL_DESTINO, SENAL_FECHA, SENAL_CLIENTE]
        senales_ordenadas = [s for s in orden if s in senales]
        conflictos_ordenados = [c for c in (CONFLICTO_LECTURA, CONFLICTO_PATENTE, CONFLICTO_CHOFER, CONFLICTO_FECHA)
                                if c in conflictos]
        explicacion = ", ".join(TEXTOS[s] for s in senales_ordenadas)
        if conflictos_ordenados:
            explicacion += "; pero " + ", ".join(TEXTOS[c] for c in conflictos_ordenados)
        puntaje = sum(PESOS[s] for s in senales_ordenadas) + sum(PESOS[c] for c in conflictos_ordenados)
        fuertes = set(senales_ordenadas) & {SENAL_FOLIO_CORRELATIVO, SENAL_LECTURA_PARCIAL}
        nivel = (NIVEL_DUDOSO if conflictos_ordenados
                 else NIVEL_PROBABLE if fuertes and puntaje >= 5 else NIVEL_POSIBLE)
        candidatos.append({
            "numero_transporte": transporte,
            "guias": sorted({_texto(g, "numero_guia") for g in guias}),
            "senales": senales_ordenadas,
            "conflictos": conflictos_ordenados,
            "explicacion": explicacion,
            "puntaje": puntaje,
            "nivel": nivel,
            "coincidencias_detalle": [senales[s] for s in senales_ordenadas],
            "contradicciones_detalle": [conflictos[c] for c in conflictos_ordenados],
        })
    candidatos.sort(key=lambda c: (_ORDEN_NIVEL[c["nivel"]], -int(c["puntaje"]), str(c["numero_transporte"])))
    return candidatos[:MAXIMO_CANDIDATOS]
