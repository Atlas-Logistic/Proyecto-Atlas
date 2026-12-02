"""Corrección del DESTINO con alcance documental: una o varias guías, un viaje
o un transporte (P0 02/12/2026).

Casos reales que B1 no entendía:

* «el destino de la guia 488742, 488744, 488745 es ALBERTO PEPPER 1610, RENCA»
  (identificaba las guías, pero no la acción);
* «el destino del viaje 0000373648 es ALBERTO PEPPER 1610, RENCA» (se leía
  como asignación de chofer).

Aquí sólo se reconoce la intención y se resuelven los documentos. La
escritura es la acción oficial ``DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL``,
una por documento, mediante el lote de :mod:`atlas_core.edicion_ficha_b1`:

* el preview completo se muestra antes de confirmar, con la guía, el valor
  anterior y el nuevo;
* si algún documento no es válido, no queda nada pendiente;
* el «sí» ejecuta cada token con auditoría, respaldo y ledger.

Destinos distintos se preservan:

* con guías nombradas, sólo cambian esas guías y las demás del mismo viaje se
  muestran como «no cambian»;
* con un viaje o transporte, si alguna guía tiene hoy una dirección conocida
  distinta (otra calle o número), no se prepara nada. B1 lista cada guía con
  su destino actual y pide nombrar las guías, para no unir entregas
  distintas.

Variantes de formato del mismo destino («1610RENCA», «1610 RENCA SANTIAGO»)
y destinos sin número se consideran el mismo destino. El criterio es
``calle_numero_normalizado``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAXIMO_DOCUMENTOS = 60

_VERBO = (r"(?:CORRIGE|CORRIJE|CORREGIR|CAMBIA|CAMBIAR|ASIGNA|ASIGNAR|REGISTRA|REGISTRAR|PON|PONER|PONLE|PONLES|"
          r"FIJA|FIJAR|ACTUALIZA|ACTUALIZAR|DEJA|DEJAR|DEJALE|DEJALES|ESTABLECE|ESTABLECER|MODIFICA|MODIFICAR)")
_CAMPO = (r"(?:(?:EL|LA|LOS|LAS|SU|SUS)\s+)?(?:DESTINOS?(?:\s+(?:OPERACIONAL|CORRECTO|REAL))?"
          r"|DIRECCION(?:ES)?(?:\s+DE\s+(?:ENTREGA|DESTINO|DESPACHO))?(?:\s+CORRECTA)?|LUGAR\s+DE\s+ENTREGA)")
_UNION = r"(?:DE\s+LAS|DE\s+LOS|DE\s+LA|DEL|DE|PARA\s+LAS|PARA\s+LOS|PARA\s+LA|PARA\s+EL|EN\s+LAS|EN\s+LOS|EN\s+LA|EN\s+EL)"
_CLAVE_GUIA = re.compile(r"^GUIAS?$")
_CLAVE_VIAJE = re.compile(r"^(?:VIAJES?|TRANSPORTES?)$")
# Palabras que pueden ir entre las referencias del alcance.
_RELLENO = {"Y", "E", "LA", "LAS", "EL", "LOS", "DE", "DEL", "N", "NO", "NRO", "NUM", "NUMERO", "NUMEROS", "FOLIO",
            "FOLIOS", "MISMO", "MISMA"}
# Marcadores entre el alcance y la dirección.
_ASIGNA = re.compile(
    r"^\s*[,;]?\s*(?:"
    r"(?:ES|SON|SERA|SERAN|DEBE\s+SER|DEBEN\s+SER|DEBERIA\s+SER|DEBERIAN\s+SER|CORRESPONDE\s+A|CORRESPONDEN\s+A|"
    r"QUEDA\s+EN|QUEDAN\s+EN|QUEDA\s+COMO|QUEDAN\s+COMO)(?:\s*:)?"
    r"|:|=|->|A|POR|COMO|EN|HACIA)(?=\s|$)\s*")
_MOVIMIENTO = re.compile(
    r"^\s*[,;]?\s*(?:VA|VAN|IBA|IBAN|FUE|FUERON|SE\s+ENTREGA|SE\s+ENTREGAN|SE\s+ENTREGO|SE\s+ENTREGARON|"
    r"SE\s+DESPACHA|SE\s+DESPACHAN|SE\s+DESPACHO|SE\s+DESPACHARON|DEBE\s+IR|DEBEN\s+IR)\s+(?:A|EN|HACIA)(?=\s)\s*")
_CAMPO_TRAS_ALCANCE = re.compile(rf"^\s*[,;]?\s*{_CAMPO}(?=\s|:|$)")
_PREFIJO_CAMPO = re.compile(rf"^(?:{_VERBO}\s+)?{_CAMPO}\s+(?:{_UNION}\s+)?$")
_PREFIJO_PARA = re.compile(rf"^(?:{_VERBO}\s+)?(?:PARA|EN)\s+(?:(?:LA|LAS|EL|LOS)\s+)?$")
_PREFIJO_SOLO = re.compile(r"^(?:(?:LA|LAS|EL|LOS|TODAS\s+LAS|TODOS\s+LOS)\s+)?$")
_PREFIJO_VERBO = re.compile(rf"^{_VERBO}\s+(?:(?:LA|LAS|EL|LOS|TODAS\s+LAS|TODOS\s+LOS)\s+)?$")
_INICIO_ALCANCE = re.compile(r"\b(?:GUIAS?|VIAJES?|TRANSPORTES?)\b")
_PREGUNTA = re.compile(r"^(?:CUAL|CUALES|QUE|DONDE|A\s+DONDE|ADONDE|MUESTRA|MUESTRAME|DAME|VER|CONSULTA|CONSULTAR|"
                       r"LISTA|LISTAR|HAY|COMO|POR\s+QUE)\b")
_COLA = re.compile(r"(?:\s*[,;.]\s*|\s+)(?:POR\s+FAVOR|PORFA|GRACIAS|(?:Y\s+)?(?:CORRIGELO|CORRIGELOS|CAMBIALO|"
                   r"CAMBIALOS|ACTUALIZALO|ACTUALIZALOS|APLICALO|HAZLO))\s*[.!]*$")
_COMUNA_EXPLICITA = re.compile(r"^(?P<dir>.+?)\s*,?\s+COMUNA\s+(?:DE\s+)?(?P<comuna>[A-Z ]+)$")


@dataclass
class AlcanceDestino:
    guias: list[str] = field(default_factory=list)
    transportes: list[str] = field(default_factory=list)
    guias_de_viaje: list[str] = field(default_factory=list)  # «el viaje de la guía N»
    direccion: str = ""
    comuna: str = ""
    referencia: str = ""

    @property
    def por_viaje(self) -> bool:
        return not self.guias and bool(self.transportes or self.guias_de_viaje)


class ErrorAlcanceDestino(ValueError):
    pass


def _alcance(plano: str, inicio: int) -> tuple[int, list[tuple[str, str]]]:
    """(fin, referencias) desde `inicio`. Cada referencia es (tipo, número),
    con tipo GUIA, VIAJE o VIAJE_DE_GUIA. Termina en la primera palabra que no
    es referencia, conector ni número."""
    clave, viaje_pendiente, numeros_en_clave, fin, refs = "", False, 0, inicio, []
    for m in re.finditer(r"[A-Z]+|\d+|[,;°º#.]", plano[inicio:]):
        token, pos = m.group(0), inicio + m.end()
        if _CLAVE_GUIA.match(token):
            # «el viaje de la guía N»: VIAJE sin número propio antes de GUIA.
            viaje_pendiente = clave == "VIAJE" and numeros_en_clave == 0
            clave, numeros_en_clave = "GUIA", 0
        elif _CLAVE_VIAJE.match(token):
            clave, viaje_pendiente, numeros_en_clave = "VIAJE", False, 0
        elif token.isdigit():
            if not clave or not 3 <= len(token) <= 12:
                break
            refs.append(("VIAJE_DE_GUIA" if clave == "GUIA" and viaje_pendiente else clave, token))
            numeros_en_clave += 1
            fin = pos
        elif token in _RELLENO or token in ",;°º#.":
            continue
        else:
            break
    return fin, refs


def interpretar(texto: str) -> AlcanceDestino | None:
    """Alcance y destino de una instrucción, o None si no es una corrección de
    destino con alcance. Una sola guía sin otra referencia también se
    reconoce; el llamador decide si la deriva al camino individual.
    `ErrorAlcanceDestino` = la forma es de destino, pero falta algo esencial."""
    from atlas_core.b1_operador import _limpio
    crudo = str(texto or "").strip()
    if not crudo or crudo.endswith("?") or crudo.startswith("¿"):
        return None
    original, plano = _limpio(crudo)
    if _PREGUNTA.match(plano):
        return None
    m = _INICIO_ALCANCE.search(plano)
    if m is None:
        return None
    prefijo = plano[:m.start()]
    fin, refs = _alcance(plano, m.start())
    if not refs:
        return None
    resto = plano[fin:]
    con_campo = bool(_PREFIJO_CAMPO.match(prefijo))
    if not con_campo and not (_PREFIJO_PARA.match(prefijo) or _PREFIJO_SOLO.match(prefijo)
                              or _PREFIJO_VERBO.match(prefijo)):
        return None
    if not con_campo:
        campo = _CAMPO_TRAS_ALCANCE.match(resto)
        if campo is not None:
            fin, resto, con_campo = fin + campo.end(), resto[campo.end():], True
    marcador = _ASIGNA.match(resto) if con_campo else None
    if marcador is None:
        marcador = _MOVIMIENTO.match(resto)
        if marcador is None:
            return None
    inicio_dir = fin + marcador.end()
    direccion = original[inicio_dir:].strip(" ,;:.")
    direccion = _COLA.sub("", direccion).strip(" ,;:.")
    if not direccion or not re.search(r"[A-ZÑ]", direccion):
        raise ErrorAlcanceDestino("Indica la dirección de destino, por ejemplo «el destino del viaje 0000373648 "
                                  "es ALBERTO PEPPER 1610, RENCA». No se cambió nada.")
    comuna = ""
    explicita = _COMUNA_EXPLICITA.match(direccion)
    if explicita:
        direccion, comuna = explicita.group("dir").strip(" ,"), explicita.group("comuna").strip()
    elif "," in direccion:
        direccion, comuna = (v.strip(" ,") for v in direccion.rsplit(",", 1))
    if len(direccion) > 200 or len(comuna) > 80:
        raise ErrorAlcanceDestino("La dirección o la comuna son demasiado largas. No se cambió nada.")
    alcance = AlcanceDestino(direccion=direccion, comuna=comuna, referencia=" ".join(crudo.split())[:500])
    for tipo, numero in refs:
        destino = {"GUIA": alcance.guias, "VIAJE": alcance.transportes, "VIAJE_DE_GUIA": alcance.guias_de_viaje}[tipo]
        if numero not in destino:
            destino.append(numero)
    return alcance


def es_destino_con_alcance(texto: str) -> bool:
    try:
        return interpretar(texto) is not None
    except ErrorAlcanceDestino:
        return True


def _mismo_transporte(a: str, b: str) -> bool:
    return a == b or (a.lstrip("0") and a.lstrip("0") == b.lstrip("0"))


def _destino_actual(fila, ledger) -> tuple[str, str]:
    from atlas_core.destino_operacional import proyectar_destino
    from atlas_core.ficha_consulta_b1 import ausente
    vigente = proyectar_destino(fila, ledger)
    direccion = str(vigente.get("direccion_entrega") or "").strip()
    if not direccion or ausente(direccion):
        direccion = str(vigente.get("despachar_a_crudo") or "").strip()
    comuna = str(vigente.get("localidad_entrega") or "").strip()
    return ("" if ausente(direccion) else direccion), ("" if ausente(comuna) else comuna)


def _visible(direccion: str, comuna: str) -> str:
    return " · ".join(v for v in (direccion, comuna) if v) or "(sin destino)"


def _rechazo(mensaje: str, **extra) -> dict:
    return {"estado": "RECHAZADA", "accion": "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", "mensaje": mensaje, **extra}


def previsualizar(operador, estado: dict, conversacion_id: str, alcance: AlcanceDestino, *,
                  actor: str, origen: str) -> dict:
    """Resuelve los documentos del alcance y prepara el lote de destino."""
    from atlas_core.acciones_operacionales import _leer_json
    from atlas_core.direccion_equivalente import calle_numero_normalizado
    from atlas_core.edicion_ficha_b1 import previsualizar_cambios
    ctx = operador.capa._ctx
    filas = ctx.filas()
    ledger = _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []})
    por_guia: dict[str, list] = {}
    por_transporte: dict[str, list] = {}
    for fila in filas:
        por_guia.setdefault(str(fila.get("numero_guia") or "").strip(), []).append(fila)
        por_transporte.setdefault(str(fila.get("numero_transporte") or "").strip(), []).append(fila)

    def unica(guia: str):
        candidatas = por_guia.get(guia) or []
        if not candidatas:
            raise ErrorAlcanceDestino(f"La guía {guia} no está en la extracción vigente.")
        if len(candidatas) > 1:
            transportes = ", ".join(sorted({str(f.get("numero_transporte") or "?") for f in candidatas}))
            raise ErrorAlcanceDestino(f"La guía {guia} aparece en {len(candidatas)} documentos (transportes "
                                      f"{transportes}); indícala con su transporte: «guía {guia}, transporte T: …».")
        return candidatas[0]

    def del_transporte(numero: str) -> tuple[str, list]:
        if numero in por_transporte and numero:
            return numero, por_transporte[numero]
        parecidos = [t for t in por_transporte if t and _mismo_transporte(t, numero)]
        if len(parecidos) == 1:
            return parecidos[0], por_transporte[parecidos[0]]
        raise ErrorAlcanceDestino(f"El viaje o transporte {numero} no está en la extracción vigente.")

    try:
        transportes: dict[str, list] = {}
        for numero in alcance.transportes:
            clave, lista = del_transporte(numero)
            transportes[clave] = lista
        for guia in alcance.guias_de_viaje:
            clave, lista = del_transporte(str(unica(guia).get("numero_transporte") or "").strip())
            transportes[clave] = lista
        if alcance.guias:
            objetivo = [unica(g) for g in alcance.guias]
            if transportes:
                fuera = [str(f.get("numero_guia")) for f in objetivo
                         if str(f.get("numero_transporte") or "").strip() not in transportes]
                if fuera:
                    raise ErrorAlcanceDestino(f"La guía {', '.join(fuera)} no pertenece al viaje "
                                              f"{', '.join(transportes)}. No se cambió nada.")
        else:
            objetivo = [f for lista in transportes.values() for f in lista]
    except ErrorAlcanceDestino as error:
        return _rechazo(f"{error} No se cambió nada." if "No se cambió" not in str(error) else str(error))
    if len(objetivo) > MAXIMO_DOCUMENTOS:
        return _rechazo(f"El alcance incluye {len(objetivo)} documentos (máximo {MAXIMO_DOCUMENTOS} por "
                        "instrucción). No se cambió nada.")
    objetivo = sorted(objetivo, key=lambda f: (str(f.get("numero_transporte") or ""), str(f.get("numero_guia") or "")))
    archivos = {str(f.get("archivo") or "") for f in objetivo}
    actuales = {str(f.get("archivo") or ""): _destino_actual(f, ledger) for f in objetivo}

    if alcance.por_viaje:
        # Destinos distintos dentro del viaje: nunca se unen sin nombrar guías.
        nuevo = calle_numero_normalizado(alcance.direccion)
        distintos = []
        for fila in objetivo:
            direccion, comuna = actuales[str(fila.get("archivo") or "")]
            clave = calle_numero_normalizado(direccion) if direccion else None
            if clave and clave != nuevo:
                distintos.append(fila)
        if distintos:
            filas_tabla = [[str(f.get("numero_guia") or ""), str(f.get("numero_transporte") or ""),
                            _visible(*actuales[str(f.get("archivo") or "")]),
                            "distinto" if f in distintos else "mismo destino o sin destino"] for f in objetivo]
            return _rechazo(
                f"El viaje {', '.join(transportes)} tiene {len(distintos)} "
                f"{'guía' if len(distintos) == 1 else 'guías'} con otro destino conocido "
                f"({', '.join(str(f.get('numero_guia')) for f in distintos)}). Para no unir entregas distintas no "
                "preparé ningún cambio. Si todas van al mismo lugar, nómbralas: «el destino de las guías "
                f"{', '.join(str(f.get('numero_guia')) for f in objetivo)} es {alcance.direccion}"
                f"{', ' + alcance.comuna if alcance.comuna else ''}». No se cambió nada.",
                codigo="DESTINOS_DISTINTOS_EN_VIAJE",
                tablas=[{"tipo": "destino_alcance_actual", "resumen": "",
                         "columnas": ["Guía", "Transporte", "Destino actual", "Comparación"], "filas": filas_tabla}])

    cambios = []
    for fila in objetivo:
        base = {"archivo": str(fila.get("archivo") or ""), "numero_guia": str(fila.get("numero_guia") or "").strip()}
        cambios.append({**base, "campo": "direccion_entrega", "valor": alcance.direccion})
        if alcance.comuna:
            cambios.append({**base, "campo": "localidad_entrega", "valor": alcance.comuna})
    transportes_objetivo = sorted({str(f.get("numero_transporte") or "").strip() for f in objetivo})
    otras = [f for t in transportes_objetivo for f in por_transporte.get(t, []) if str(f.get("archivo") or "") not in archivos]

    def presentar(respuesta: dict, items: list, sin_cambios: list) -> dict:
        guias = [str(f.get("numero_guia") or "") for f in objetivo]
        con_cambio = sorted({i["guia"] for i in items})
        texto = (f"Corregir el destino a {_visible(alcance.direccion, alcance.comuna)} en "
                 f"{len(con_cambio)} {'guía' if len(con_cambio) == 1 else 'guías'} "
                 f"({', '.join(con_cambio)}) del transporte {', '.join(transportes_objetivo)}.")
        if len(con_cambio) < len(guias):
            ya = [g for g in guias if g not in con_cambio]
            texto += f" Ya tienen ese destino: {', '.join(ya)}."
        if otras:
            texto += (" No cambian (mismo viaje, no incluidas): "
                      + "; ".join(f"{f.get('numero_guia')} ({_visible(*_destino_actual(f, ledger))})" for f in otras) + ".")
        texto += (" Cada guía se corrige con la acción oficial de destino, con auditoría; se recalculan la ruta, "
                  "el viaje y las revisiones afectadas. El documento original y el OCR no cambian. ¿Confirmas? (sí / no)")
        respuesta["mensaje"] = texto
        respuesta["preview"] = {**respuesta.get("preview", {}), "tipo": "DESTINO_ALCANCE",
                                "alcance": {"guias": guias, "transportes": transportes_objetivo,
                                            "no_incluidas": [str(f.get("numero_guia") or "") for f in otras]}}
        return respuesta

    respuesta = previsualizar_cambios(operador, estado, conversacion_id, cambios, actor=actor, origen=origen,
                                      referencia=alcance.referencia, presentar=presentar)
    if respuesta.get("estado") == "SIN_CAMBIOS":
        respuesta["mensaje"] = (f"{'La guía' if len(objetivo) == 1 else 'Las guías'} "
                                f"{', '.join(str(f.get('numero_guia')) for f in objetivo)} ya "
                                f"{'tiene' if len(objetivo) == 1 else 'tienen'} el destino "
                                f"{_visible(alcance.direccion, alcance.comuna)}; no hay nada que confirmar.")
    elif respuesta.get("codigo") == "LOTE_CON_ERRORES":
        respuesta["mensaje"] = (f"No preparé ningún cambio: {len(respuesta.get('errores') or [])} "
                                "documento(s) no admiten este destino (ver tabla). No se cambió nada.")
    return respuesta
