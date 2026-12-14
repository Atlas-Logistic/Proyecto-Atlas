"""Derivación genérica de ENTREGAS/PARADAS de un viaje (Bloque VIAJE
MULTIENTREGA V1).

Un viaje agrupa ``1..N`` documentos por ``numero_transporte``. Compartir
transporte demuestra relación de VIAJE, nunca que dos documentos vayan a la
misma entrega/parada -- un mismo camión puede dejar carga en varias comunas
el mismo día (caso real que lo motivó: transporte ``0000352376``, guías
``464698`` + ``464699`` a una comuna y ``464700`` a otra).

Este módulo deriva -- sin modelo persistente ``Entrega``, sin tocar el
dataset -- cuántas entregas distintas ya son inferibles desde los datos por
documento existentes. Sólo agrupa dos documentos cuando hay evidencia
operacional POSITIVA de que van al mismo destino:

* identidad territorial por código opaco
  (``codigo_pais`` / ``codigo_unidad`` / ``codigo_contexto``), o
* dirección de entrega ya resuelta/geocodificada por el Motor
  (``direccion_entrega`` + ``localidad_entrega``), o
* ``DESPACHAR A`` documental (``despachar_a_crudo``).

y además cliente y obra no se contradicen (ambos presentes y distintos).

Nunca agrupa sólo por ``numero_transporte``. Ante ambigüedad real (un
documento sin ninguna señal de destino utilizable) ese documento forma su
propia entrega -- nunca se fusiona "por descarte". El resultado es
determinista: N puede ser 1, 2, 5 o cualquier cantidad.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING, Sequence

from atlas_core.credibilidad_campos import (
    NivelCredibilidad,
    evaluar_credibilidad_direccion,
    evaluar_credibilidad_entidad_nombre,
    valor_publicable,
)
from atlas_core.catalogo_destinos import _limite_tolerancia_ocr_direccion
from atlas_core.direccion_equivalente import (
    _descomponer,
    comuna_oficial,
    comuna_por_codigo,
    comunas_en_sufijo,
    direcciones_equivalentes_por_sufijo_geografico,
)

from atlas_core.territorio_chile import (
    ESTADO_COMUNA_NORMALIZADA_SEGURA, normalizar_comuna,
)

if TYPE_CHECKING:  # pragma: no cover - sólo para anotaciones
    from atlas_core.gestor_viajes import DocumentoViaje


_AUSENTES = {"", "no encontrado", "revisar", "ilegible", "no disponible"}


def _presente(valor: object) -> bool:
    texto = str(valor or "").strip()
    return bool(texto) and texto.casefold() not in _AUSENTES


def _clave(valor: object) -> str:
    import unicodedata

    texto = " ".join(str(valor or "").strip().casefold().split())
    sin_acentos = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_acentos if not unicodedata.combining(c))


def _evidencia(documento: "DocumentoViaje", campo: str) -> str:
    evidencia = getattr(documento, "evidencia", None)
    if isinstance(evidencia, dict):
        return str(evidencia.get(campo, "") or "").strip()
    return ""


def _codigo_territorial(documento: "DocumentoViaje") -> str:
    partes = [
        _evidencia(documento, "codigo_pais"),
        _evidencia(documento, "codigo_unidad"),
        _evidencia(documento, "codigo_contexto"),
    ]
    if all(_presente(p) for p in partes):
        return "|".join(_clave(p) for p in partes)
    return ""


# Caso real 0000368939 (chofer JOSÉ LAZCANO, guías 484139/484140, SODIMAC
# RENCA BOD 209): una guía trae el RUT de cliente impreso y la otra no (OCR
# "No encontrado"). La identidad anterior era "rut:..." para una y
# "nombre:..." para la otra, y compararlas como texto declaraba
# contradicción entre el MISMO cliente: la entrega física única se partía en
# dos. Se compara en el nivel más fuerte que AMBAS guías traen: RUT con RUT;
# si a alguna le falta, nombre publicable con nombre publicable. Sin un nivel
# común no hay evidencia (ni de igualdad ni de contradicción). Compartir
# cliente nunca basta para agrupar: el destino sigue siendo obligatorio.
def _comparar_clientes(a: "DocumentoViaje", b: "DocumentoViaje") -> bool | None:
    """True = mismo cliente; False = contradicción; None = sin nivel común."""
    def niveles(documento: "DocumentoViaje") -> tuple[str, str]:
        rut = _evidencia(documento, "rut_cliente")
        nombre = valor_publicable(getattr(documento, "cliente", ""), evaluar_credibilidad_entidad_nombre)
        return (
            _clave(rut).replace(".", "").replace("-", "") if _presente(rut) else "",
            _clave(nombre) if _presente(nombre) else "",
        )

    rut_a, nombre_a = niveles(a)
    rut_b, nombre_b = niveles(b)
    if rut_a and rut_b:
        return rut_a == rut_b
    if nombre_a and nombre_b:
        return nombre_a == nombre_b
    return None


def _obra_identidad(documento: "DocumentoViaje") -> str:
    """Una etiqueta del formulario capturada como obra (caso real
    0000368327, "NRO.TRANSPORTE") no es identidad y nunca contradice a la
    obra real de una guía hermana."""
    from atlas_core.extractor import es_etiqueta_formulario

    obra = valor_publicable(
        getattr(documento, "obra_destino", ""), evaluar_credibilidad_entidad_nombre
    )
    if not _presente(obra) or es_etiqueta_formulario(obra):
        return ""
    return _clave(obra)


def _niveles_destino(documento: "DocumentoViaje") -> list[tuple[str, str]]:
    """Señales de destino del documento, de más fuerte a más débil. Cada
    entrada es ``(nombre_nivel, clave_comparable)`` -- sólo se incluyen las
    que traen dato real."""
    niveles: list[tuple[str, str]] = []
    territorial = _codigo_territorial(documento)
    if territorial:
        niveles.append(("territorial", territorial))
    direccion = getattr(documento, "direccion_entrega", "")
    if _presente(direccion):
        localidad = getattr(documento, "localidad_entrega", "")
        clave = _clave(direccion)
        if _presente(localidad):
            clave += "@" + _clave(localidad)
        niveles.append(("direccion_entrega", clave))
    despachar = getattr(documento, "despachar_a_crudo", "")
    if _presente(despachar):
        niveles.append(("despachar_a", _clave(despachar)))
    return niveles


# Bloque VIAJE MULTIENTREGA V1.1 -- caso real 0000359510 (chofer SALOMÓN
# PIZARRO, guías 474285/474286/474287): las tres imprimen el mismo destino
# operacional ("SANTA ISABEL 585 SANTIAGO LAMPA"), pero el OCR de 474285
# leyó "SANTA ISADEL..." (B/D confundidas, visualmente parecidas). Antes
# de este bloque, la comparación de nivel "direccion_entrega"/"despachar_a"
# exigía igualdad EXACTA tras `_clave()` (sólo case/espacios/acentos) --
# ese único carácter bastaba para que Atlas tratara dos documentos del
# MISMO destino como si fueran destinos distintos y dividiera el viaje en
# entregas que no corresponden (DIRECTO -> REPARTO falso).
#
# Reutiliza EXACTAMENTE la misma tolerancia ya usada y aprobada para
# reconocer un destino ya confirmado pese a un typo de OCR
# (`catalogo_destinos.direccion_confirmada_coincide`): sólo sustitución de
# caracteres en la MISMA posición/longitud (nunca inserción ni
# eliminación), escalada por longitud (1 cada ~25 caracteres, tope 2).
# Aplicada aquí de forma SIMÉTRICA entre dos documentos hermanos del mismo
# viaje (en vez de "documento nuevo" contra "calle ya confirmada" del
# catálogo) -- mismo criterio, nunca fuzzy matching abierto: con longitudes
# distintas no hay tolerancia (podría ser una calle realmente distinta,
# más corta o más larga -- no un typo de un solo carácter), y el código
# territorial opaco (nivel "territorial") nunca lleva tolerancia, porque
# no es texto OCR de una dirección sino un identificador exacto.
def _claves_equivalentes_por_tolerancia_ocr(clave_a: str, clave_b: str) -> bool:
    if clave_a == clave_b:
        return True
    if len(clave_a) != len(clave_b):
        return False
    limite = _limite_tolerancia_ocr_direccion(len(clave_a))
    if limite <= 0:
        return False
    distancia = sum(1 for x, y in zip(clave_a, clave_b) if x != y)
    return distancia <= limite


def _comunas_conocidas(documento: "DocumentoViaje") -> set[str]:
    """Comunas oficiales ya establecidas para el documento (localidad
    resuelta y código territorial opaco); vacío si no son comunas."""
    return {
        comuna for comuna in (
            comuna_oficial(getattr(documento, "localidad_entrega", "")),
            comuna_por_codigo(_evidencia(documento, "codigo_unidad")),
        ) if comuna
    }


# Caso real 0000362325 -- la misma dirección impresa leída una vez sin su
# sufijo de comuna/ciudad ("CAMINO LO RUIZ 2901" / "... 2901 SANTIAGO
# RENCA") cambia la longitud de la clave y la tolerancia OCR de arriba
# nunca la reconoce. Respaldo sólo para direccion_entrega/despachar_a:
# mismo núcleo calle + número (calle con la misma tolerancia OCR, número
# exacto) y un sufijo puramente geográfico sin comunas en conflicto -- ver
# `atlas_core.direccion_equivalente`.
#
# Caso real 0000368092 (guías 483891/483892/483894): las tres imprimen
# "CAMINO A MELIPILLA 10800 SANTIAGO MAIPU", pero el OCR de 483891 omitió
# un espacio ("CAMINOA MELIPILLA"). Sólo el NOMBRE de la calle admite
# además espacios insertados u omitidos (mismas letras y dígitos en el
# mismo orden); el número sigue exacto y el sufijo sólo geográfico.
def _calles_equivalentes(calle_a: str, calle_b: str) -> bool:
    if _claves_equivalentes_por_tolerancia_ocr(calle_a, calle_b):
        return True
    compacta_a = _clave(calle_a).replace(" ", "")
    return bool(compacta_a) and compacta_a == _clave(calle_b).replace(" ", "")


#
# Caso real 0000368327 (483939): RETIRA ("PATRICK ORTIZ") va impreso en la
# misma fila que DESPACHAR A y el OCR lo antepuso a la calle. Sólo para
# comparar se ignora un prefijo de palabras completas idéntico al chofer
# documental de ESA guía; la dirección almacenada no cambia.
def _calle_sin_chofer_propio(calle: str, documento: "DocumentoViaje") -> str:
    chofer = _clave(getattr(documento, "chofer_original", "")).split()
    palabras = str(calle or "").split()
    if (chofer and _presente(" ".join(chofer)) and len(palabras) > len(chofer)
            and [_clave(p) for p in palabras[:len(chofer)]] == chofer):
        return " ".join(palabras[len(chofer):])
    return str(calle or "")


def _direcciones_equivalentes(
    a: "DocumentoViaje", b: "DocumentoViaje", campo: str,
) -> bool:
    def calles_equivalentes(calle_a: str, calle_b: str) -> bool:
        return _calles_equivalentes(_calle_sin_chofer_propio(calle_a, a), _calle_sin_chofer_propio(calle_b, b))

    return direcciones_equivalentes_por_sufijo_geografico(
        getattr(a, campo, ""), getattr(b, campo, ""),
        calles_equivalentes=calles_equivalentes,
        comunas_conocidas_a=_comunas_conocidas(a),
        comunas_conocidas_b=_comunas_conocidas(b),
    )


# Caso real 0000366871 (guías 483490/483491): ambas imprimen "PANAMERICANA
# NORTE 22650 SANTIAGO LAMPA", pero en 483490 una firma tapa el "22" y el
# OCR pega la "A" de la etiqueta "DESPACHAR A" ("APANAMERICANA NORTE 650
# ..."); 483491 trae "RUTCHOFER ..." de la etiqueta vecina. El administrador
# confirmó por B1 el destino de 483491. Una guía hermana sin confirmación
# sólo se reúne con esa entrega si su PROPIO texto documental es compatible
# con el destino humano: misma calle (admitiendo sólo ese residuo de
# etiqueta), número igual o con dígitos perdidos a la izquierda (al menos
# 3 restantes), sufijo sólo geográfico, comuna conocida igual a la
# confirmada y mismo cliente. Nunca por transporte, comuna o código
# territorial solos, y nunca entre dos documentos sin confirmación.
_RESIDUO_ETIQUETA = re.compile(r"^(?:RUT ?CHOFER|DESPACHAR ?A|A)\s*")


def _calles_compatibles_con_confirmada(calle_documental: str, calle_confirmada: str) -> bool:
    confirmada = _clave(calle_confirmada)
    return any(
        _calles_equivalentes(_clave(candidata), confirmada)
        for candidata in (calle_documental, _RESIDUO_ETIQUETA.sub("", calle_documental, count=1))
        if candidata
    )


def _numero_compatible_con_confirmado(numero_documental: str, numero_confirmado: str) -> bool:
    if numero_documental == numero_confirmado:
        return True
    return len(numero_documental) >= 3 and numero_confirmado.endswith(numero_documental)


def _comunas_sufijo_con_normalizacion_segura(tokens: Sequence[str]) -> set[str] | None:
    """Acepta una sola lectura OCR segura y exige cubrir todo el sufijo."""
    alternativas = []
    for inicio in range(len(tokens)):
        for fin in range(inicio + 1, len(tokens) + 1):
            resultado = normalizar_comuna(" ".join(tokens[inicio:fin]))
            if resultado.estado != ESTADO_COMUNA_NORMALIZADA_SEGURA:
                continue
            oficial = comuna_oficial(resultado.comuna or "")
            if not oficial:
                continue
            comunas = comunas_en_sufijo([*tokens[:inicio], *oficial.split(), *tokens[fin:]])
            if comunas is not None:
                alternativas.append(comunas)
    # Diferentes interpretaciones del sufijo no son evidencia segura.
    if not alternativas or any(c != alternativas[0] for c in alternativas[1:]):
        return None
    return alternativas[0]


def _documento_compatible_con_destino_confirmado(
    documento: "DocumentoViaje", confirmado: "DocumentoViaje",
) -> bool:
    if _comparar_clientes(documento, confirmado) is not True:
        return False
    comuna = comuna_oficial(getattr(confirmado, "localidad_entrega", ""))
    destino = _descomponer(getattr(confirmado, "direccion_entrega", ""))
    if not comuna or destino is None:
        return False
    calle_confirmada, numero_confirmado, _ = destino
    comunas = set(_comunas_conocidas(documento))
    compatibles = 0
    for campo in ("direccion_entrega", "despachar_a_crudo"):
        texto = getattr(documento, campo, "")
        if not _presente(texto):
            continue
        partes = _descomponer(texto)
        if partes is None:
            continue
        calle, numero, sufijo = partes
        comunas_sufijo = comunas_en_sufijo(sufijo)
        if comunas_sufijo is None and numero == numero_confirmado:
            comunas_sufijo = _comunas_sufijo_con_normalizacion_segura(sufijo)
        if (comunas_sufijo is None
                or not _numero_compatible_con_confirmado(numero, numero_confirmado)
                or not _calles_compatibles_con_confirmada(calle, calle_confirmada)):
            return False
        comunas |= comunas_sufijo
        compatibles += 1
    # "SANTIAGO" acompaña a la comuna real en los documentos AZA.
    comunas = {c for c in comunas if c != "SANTIAGO"} or comunas
    return compatibles > 0 and comunas == {comuna}


def _clave_identidad(documento: "DocumentoViaje") -> str:
    identidad = getattr(documento, "identidad_destino", None)
    return str(identidad[0]) if identidad else ""


def representacion_canonica(documentos) -> str:
    """Texto que representa el destino común de `documentos` cuando sus
    lecturas no coinciden y ninguna es mayoría: todos deben compartir la
    misma identidad física. Se prefiere una lectura documental confiable
    que ya contenga literal la dirección canónica; si ninguna la trae, la
    dirección canónica del catálogo. '' sin identidad común."""
    documentos = list(documentos)
    claves = {_clave_identidad(d) for d in documentos}
    if not documentos or len(claves) != 1 or "" in claves:
        return ""
    canonica = str(documentos[0].identidad_destino[1] or "").strip()
    from atlas_core.catalogo_destinos import normalizar_nombre_destino

    canonica_n = normalizar_nombre_destino(canonica)
    for documento in documentos:
        texto = str(getattr(documento, "direccion_entrega", "") or "").strip()
        if (_presente(texto) and canonica_n
                and evaluar_credibilidad_direccion(texto).nivel == NivelCredibilidad.CONFIABLE
                and re.search(rf"(?<![A-Z0-9]){re.escape(canonica_n)}(?![A-Z0-9])",
                              normalizar_nombre_destino(texto))):
            return texto
    return canonica


def _destino_compatible(a: "DocumentoViaje", b: "DocumentoViaje") -> bool:
    """True sólo si ambos documentos comparten al menos un nivel de señal
    de destino poblado y coinciden (con tolerancia a un typo de OCR de un
    solo carácter, o a un sufijo sólo geográfico tras calle + número, sólo
    para direccion_entrega/despachar_a -- ver bloques arriba) en el más
    fuerte de esos niveles compartidos. Sin ningún nivel compartido -> NO
    compatible (nunca se agrupa "por descarte")."""
    # La identidad del cat?logo s?lo participa en comparaci?n, nunca en ruta.
    identidad_a = getattr(a, "identidad_entrega_confirmada", None)
    identidad_b = getattr(b, "identidad_entrega_confirmada", None)
    if identidad_a or identidad_b:
        def destino_confirmado(d, identidad):
            if identidad:
                return _clave(identidad[0]), _clave(identidad[1])
            if getattr(d, "destino_operacional_confirmado", False):
                return _clave(d.direccion_entrega), _clave(d.localidad_entrega)
            return None
        da, db = destino_confirmado(a, identidad_a), destino_confirmado(b, identidad_b)
        if da and db:
            if all(da) and da == db:
                return True
            # Caso real 0000370628: 484835 trae la identidad de catálogo
            # que confirmó Javier ("CERRO SAN LUIS 9890 B SANTIAGO") y
            # 484834 un destino humano escrito de otra forma ("CERRO SAN
            # LUIS 9890"). Con textos distintos, la guía con identidad se
            # evalúa como documental frente al destino humano -- la misma
            # regla que ya decide su ruta (`Viaje._entregas_para_ruta`) --:
            # la identidad sólo agrega evidencia, nunca separa lo que su
            # propio texto ya reúne. Dos identidades (o dos destinos
            # humanos) distintas siguen sin coincidir.
            if identidad_a and not identidad_b and getattr(b, "destino_operacional_confirmado", False):
                return _documento_compatible_con_destino_confirmado(a, b)
            if identidad_b and not identidad_a and getattr(a, "destino_operacional_confirmado", False):
                return _documento_compatible_con_destino_confirmado(b, a)
            return False
        # Sin segunda confirmaci?n se conserva la regla documental anterior.
    # Un destino humano no hereda ni comparte ruta con un documento que
    # no tenga su propia confirmacion operacional. Dos confirmaciones solo
    # coinciden si direccion y comuna declaradas son exactamente iguales.
    confirmado_a = bool(getattr(a, "destino_operacional_confirmado", False))
    confirmado_b = bool(getattr(b, "destino_operacional_confirmado", False))
    if confirmado_a or confirmado_b:
        if not (confirmado_a and confirmado_b):
            confirmado, documental = (a, b) if confirmado_a else (b, a)
            return _documento_compatible_con_destino_confirmado(documental, confirmado)
        direccion_a = _clave(getattr(a, "direccion_entrega", ""))
        direccion_b = _clave(getattr(b, "direccion_entrega", ""))
        comuna_a = _clave(getattr(a, "localidad_entrega", ""))
        comuna_b = _clave(getattr(b, "localidad_entrega", ""))
        return bool(direccion_a and comuna_a and direccion_a == direccion_b and comuna_a == comuna_b)
    # Caso real 0000371984 (485458/485459): "SANTA ISABEL S85 ..." y
    # "SANTAISABEL 585 ..." son la misma dirección impresa con dos errores
    # OCR distintos. La identidad física (`atlas_core.identidad_destino`:
    # destino confirmado del catálogo con la equivalencia vigente, número
    # como ancla y misma comuna) ya los reconoce como un solo lugar; el
    # texto sólo es su representación. Sólo agrega evidencia positiva:
    # sin identidad común se aplica la regla documental de siempre.
    clave_a, clave_b = _clave_identidad(a), _clave_identidad(b)
    if clave_a and clave_a == clave_b:
        return True
    # Un codigo territorial comun no puede prevalecer sobre dos destinos
    # operacionales distintos. Comparar calle y localidad antes de agrupar;
    # conservar la tolerancia OCR solo cuando el numero coincide.
    direccion_a = str(getattr(a, "direccion_entrega", "") or "").strip()
    direccion_b = str(getattr(b, "direccion_entrega", "") or "").strip()
    if (evaluar_credibilidad_direccion(direccion_a).nivel == NivelCredibilidad.CONFIABLE
            and evaluar_credibilidad_direccion(direccion_b).nivel == NivelCredibilidad.CONFIABLE):
        import re
        numeros_a = re.findall(r"\b\d+\b", direccion_a)
        numeros_b = re.findall(r"\b\d+\b", direccion_b)
        if numeros_a and numeros_b and numeros_a != numeros_b:
            return False
        localidad_a = str(getattr(a, "localidad_entrega", "") or "").strip()
        localidad_b = str(getattr(b, "localidad_entrega", "") or "").strip()
        if _presente(localidad_a) and _presente(localidad_b):
            comuna_a = comuna_oficial(localidad_a) or _clave(localidad_a)
            comuna_b = comuna_oficial(localidad_b) or _clave(localidad_b)
            if _clave(comuna_a) != _clave(comuna_b):
                return False
        if not (_claves_equivalentes_por_tolerancia_ocr(_clave(direccion_a), _clave(direccion_b))
                or _direcciones_equivalentes(a, b, "direccion_entrega")):
            return False
    niveles_a = dict(_niveles_destino(a))
    niveles_b = dict(_niveles_destino(b))
    campos = {"direccion_entrega": "direccion_entrega", "despachar_a": "despachar_a_crudo"}
    for nombre in ("territorial", "direccion_entrega", "despachar_a"):
        if nombre in niveles_a and nombre in niveles_b:
            if nombre == "territorial":
                return niveles_a[nombre] == niveles_b[nombre]
            return _claves_equivalentes_por_tolerancia_ocr(
                niveles_a[nombre], niveles_b[nombre]
            ) or _direcciones_equivalentes(a, b, campos[nombre])
    return False


def _contradice(valor_a: str, valor_b: str) -> bool:
    return bool(valor_a) and bool(valor_b) and valor_a != valor_b


# Caso real 0000366871: la misma obra impresa "AGF ACEROS DE CHILE SPA" se
# leyó "AGE ..." en una guía. Misma tolerancia OCR que las direcciones, pero
# sólo letra por letra: un dígito distinto ("TORRE 1"/"TORRE 2") sigue
# siendo otra obra.
def _obras_equivalentes_por_ocr(obra_a: str, obra_b: str) -> bool:
    if not _claves_equivalentes_por_tolerancia_ocr(obra_a, obra_b):
        return False
    return all(x == y or (x.isalpha() and y.isalpha()) for x, y in zip(obra_a, obra_b))


def _misma_entrega(a: "DocumentoViaje", b: "DocumentoViaje") -> bool:
    if not _destino_compatible(a, b):
        return False
    if _comparar_clientes(a, b) is False:
        return False
    obra_a, obra_b = _obra_identidad(a), _obra_identidad(b)
    identidad_a = getattr(a, "identidad_entrega_confirmada", None)
    identidad_b = getattr(b, "identidad_entrega_confirmada", None)
    ambas_confirmadas = (identidad_a or getattr(a, "destino_operacional_confirmado", False)) and (identidad_b or getattr(b, "destino_operacional_confirmado", False))
    if ambas_confirmadas and identidad_a:
        obra_a = _clave(identidad_a[2])
    if ambas_confirmadas and identidad_b:
        obra_b = _clave(identidad_b[2])
    if _contradice(obra_a, obra_b) and not _obras_equivalentes_por_ocr(obra_a, obra_b):
        return False
    return True


def _primer_presente(valores: Sequence[str]) -> str:
    for valor in valores:
        if _presente(valor):
            return str(valor).strip()
    return ""


def _consolidar_unico(valores: Sequence[str]) -> str:
    presentes = {_clave(v): str(v).strip() for v in valores if _presente(v)}
    if len(presentes) == 1:
        return next(iter(presentes.values()))
    return ""


def _lista_publicable(documentos, campo: str) -> list[str]:
    vistos: dict[str, str] = {}
    for documento in documentos:
        valor = valor_publicable(
            getattr(documento, campo, ""), evaluar_credibilidad_entidad_nombre
        )
        if _presente(valor):
            vistos.setdefault(_clave(valor), str(valor).strip())
    return sorted(vistos.values(), key=_clave)


def _routing_consolidado(documentos) -> dict[str, str]:
    """Misma idea que ``Viaje._bloque_routing_consolidado`` pero acotada a
    los documentos de UNA entrega: si todos los que informan ruta coinciden,
    se usa ese bloque; si sólo hay un modo de fallo coherente, se conserva
    el diagnóstico sin km/tiempo; ante contradicción real, todo vacío."""
    campos = ("distancia_km", "duracion_min", "proveedor_ruta", "estado_ruta", "motivo_ruta")
    bloques = [
        {campo: str(getattr(d, campo, "") or "").strip() for campo in campos}
        for d in documentos
    ]
    informados = [b for b in bloques if any(b.values())]
    if not informados:
        return {campo: "" for campo in campos}
    firmas = {tuple(b[campo] for campo in campos) for b in informados}
    if len(firmas) == 1:
        return dict(informados[0])
    fallos = {
        (b["estado_ruta"], b["motivo_ruta"])
        for b in informados
        if _clave(b["estado_ruta"]) != "ruta_calculada"
    }
    if len(fallos) == 1:
        estado, motivo = next(iter(fallos))
        return {
            "distancia_km": "", "duracion_min": "", "proveedor_ruta": "",
            "estado_ruta": estado, "motivo_ruta": motivo,
        }
    # Bloque VIAJE MULTIENTREGA V1.1 -- caso real 0000359510: varios
    # documentos calcularon EXITOSAMENTE una ruta (todos RUTA_CALCULADA),
    # pero con resultados numéricos distintos -- porque se calcularon
    # ANTES de reconocerse como la misma entrega (un typo de OCR en la
    # dirección de uno de ellos -- ya tolerado en la identidad de la
    # entrega, ver `_claves_equivalentes_por_tolerancia_ocr` -- generó una
    # geocodificación independiente y ligeramente distinta del MISMO
    # destino real). Nunca se promedia ni se inventa un punto intermedio
    # (NO centroide, NUNCA): si una ruta YA calculada es compartida por la
    # MAYORÍA ESTRICTA de los documentos exitosos de la entrega, se
    # reutiliza esa -- es la que más evidencia independiente ya confirma,
    # nunca una ruta nueva. Ante empate real (ninguna mayoría estricta),
    # Atlas se abstiene igual que siempre: ambigüedad geográfica genuina,
    # nunca se adivina cuál de las rutas ya calculadas es la correcta.
    if not fallos:
        conteo = Counter(tuple(b[campo] for campo in campos) for b in informados)
        firma_mayoritaria, votos = conteo.most_common(1)[0]
        otros_votos = len(informados) - votos
        if votos > otros_votos:
            return dict(zip(campos, firma_mayoritaria))
    return {campo: "" for campo in campos}


# Bloque VIAJE MULTIENTREGA V1.1 -- caso real 0000359510: `_primer_presente`
# toma literalmente el primer documento de la entrega en el orden en que
# llegó -- que resultó ser justo el que trae el typo de OCR ("SANTA
# ISADEL..."), mostrando como destino operacional de la PARADA un valor
# minoritario mientras el resto de la consolidación (ruta/`direccion_
# entrega` a nivel de viaje, ver `_routing_consolidado` arriba y
# `Viaje._campo_ruta_consolidado`) ya presenta la dirección real compartida
# por la mayoría. Mismo criterio en los tres lugares, nunca una regla
# paralela distinta: con MAYORÍA ESTRICTA se presenta ese valor exacto
# (nunca uno inventado ni promediado); sin mayoría estricta (empate o un
# único documento), se conserva el comportamiento previo -- el primer valor
# presente -- para no dejar de mostrar un destino que sí existe.
#
# P0 D2 -- INVARIANTE: un candidato de destino rechazado, de baja
# confianza o contradictorio nunca puede reaparecer como destino
# operacional por consolidación/mayoría entre documentos. La versión
# original de este bloque votaba sobre el texto crudo de TODOS los
# `direccion_entrega` presentes sin filtrar por credibilidad -- dos
# documentos agrupados en la misma entrega por evidencia territorial
# fuerte (código opaco, `_destino_compatible`) pueden traer un
# `direccion_entrega` DUDOSO/INVÁLIDO (fragmento truncado o contaminado
# por otra sección, ver `credibilidad_campos.evaluar_credibilidad_
# direccion`) que nunca debería ganar sólo por aparecer más veces. Se
# vota únicamente entre los valores CONFIABLES (mismo criterio ya usado
# por `Viaje.despachar_a`); un valor rechazado/dudoso jamás entra a la
# cuenta, gane o no la mayoría.
def _destino_operacional_consolidado(documentos) -> str:
    valores_presentes = [
        str(v).strip() for v in (getattr(d, "direccion_entrega", "") for d in documentos)
        if _presente(v)
    ]
    valores_confiables = [
        v for v in valores_presentes
        if evaluar_credibilidad_direccion(v).nivel == NivelCredibilidad.CONFIABLE
    ]
    if valores_confiables:
        conteo = Counter(_clave(v) for v in valores_confiables)
        clave_mayoritaria, votos = conteo.most_common(1)[0]
        if votos > len(valores_confiables) - votos:
            return next(v for v in valores_confiables if _clave(v) == clave_mayoritaria)
        # Sin mayoría (p. ej. 0000371984: una lectura de cada variante OCR)
        # la identidad física común decide qué se muestra.
        return representacion_canonica(documentos) or valores_confiables[0]
    return _primer_presente([getattr(d, "despachar_a_crudo", "") for d in documentos])


def documentos_de_destino(documentos) -> list:
    """Documentos que fijan destino y ruta de una entrega: los de destino
    confirmado por un humano si los hay (una hermana documental reunida
    con ellos nunca aporta su propia ruta), si no todos."""
    confirmados = [d for d in documentos if getattr(d, "destino_operacional_confirmado", False)]
    return confirmados or list(documentos)


def _entrega_a_dict(documentos) -> dict[str, object]:
    destino = documentos_de_destino(documentos)
    routing = _routing_consolidado(documentos if any(getattr(d, "identidad_entrega_confirmada", None) for d in documentos) else destino)
    return {
        "numeros_guia": sorted(
            {d.numero_guia.strip() for d in documentos if _presente(d.numero_guia)}
        ),
        "clientes": _lista_publicable(documentos, "cliente"),
        "obras_destino": _lista_publicable(documentos, "obra_destino"),
        "destino_operacional": _destino_operacional_consolidado(destino),
        "localidad_entrega": _consolidar_unico(
            [getattr(d, "localidad_entrega", "") for d in destino]
        ),
        "region_entrega": _consolidar_unico(
            [getattr(d, "region_entrega", "") for d in destino]
        ),
        "distancia_km": routing["distancia_km"],
        "duracion_min": routing["duracion_min"],
        "proveedor_ruta": routing["proveedor_ruta"],
        "estado_ruta": routing["estado_ruta"],
        "motivo_ruta": routing["motivo_ruta"],
    }


def derivar_entregas(documentos: Sequence["DocumentoViaje"]) -> list[dict[str, object]]:
    """Deriva la lista de entregas/paradas de un viaje a partir de sus
    documentos. Devuelve al menos una entrega por cada viaje con documentos;
    con un solo destino inferible, la lista tiene un único elemento (el
    llamador mantiene entonces la presentación compacta de siempre)."""
    documentos = list(documentos)
    if not documentos:
        return []

    grupos: list[list["DocumentoViaje"]] = []
    for documento in documentos:
        for grupo in grupos:
            if all(_misma_entrega(documento, miembro) for miembro in grupo):
                grupo.append(documento)
                break
        else:
            grupos.append([documento])

    return [_entrega_a_dict(grupo) for grupo in grupos]
