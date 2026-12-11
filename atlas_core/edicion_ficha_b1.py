"""Edición integral de la ficha B1 por el canal oficial de B1.

Desktop envía los cambios de la ficha como UN turno de conversación B1 con un
marcador interno (``@ficha-lote:<base64 JSON>``, nunca visible), por el mismo
IPC que cualquier corrección. Aquí cada cambio se traduce a la acción canónica
que ya corrige ese campo (``DOCUMENTO_CORREGIR_CAMPO``,
``DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL``, ``DOCUMENTO_ASIGNAR_OBRA``,
``DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL``, ``DOCUMENTO_CORREGIR_PLANTA_ORIGEN``,
``DOCUMENTO_CORREGIR_NUMERO_GUIA``): la capa de acciones hace el preview, guarda
la auditoría, exige la confirmación humana, respalda, protege el valor en el
ledger y recalcula lo derivado (bandeja, ruta, reporte). No hay otro camino de
escritura.

El lote se previsualiza completo antes de confirmar: si algún cambio no es
válido no queda nada pendiente. Al confirmar, cada acción se ejecuta con su
token en una copia aislada; si una corrección anterior del mismo documento
dejó obsoleto el preview de otra, ésta sólo se ejecuta si su valor anterior y
su valor nuevo son exactamente los que la persona vio. El lote completo se
valida y se publica en un único punto de confirmación: todo o nada
(:mod:`atlas_core.transaccion_lote`).
"""
from __future__ import annotations

import base64
import binascii
import contextlib
import json
import logging
import re
import time

log = logging.getLogger(__name__)
MARCADOR = "@ficha-lote:"
VERSION_LOTE = 1
MAXIMO_CAMBIOS = 200

# Campo de la ficha -> etiqueta visible. Son los campos operacionales que la
# ficha permite editar; los demás (RUT, región, tipo de carga, estados,
# permanencia) se derivan de éstos.
CAMPOS_EDITABLES = {
    "numero_guia": "N° de guía",
    "numero_transporte": "Transporte",
    "fecha": "Fecha",
    "cliente": "Cliente",
    "rut_cliente": "RUT cliente",
    "rut_chofer": "RUT chofer",
    "obra_destino": "Obra",
    "direccion_entrega": "Dirección de entrega",
    "localidad_entrega": "Comuna de entrega",
    "descripcion_material": "Materiales",
    "peso_kg": "Peso",
    "chofer": "Chofer",
    "patente_tracto": "Patente tracto",
    "patente_rampla": "Patente rampla",
    "planta_origen_nombre": "Planta de origen",
    "hora_entrada_aza": "Hora de entrada",
    "hora_salida_aza": "Hora de salida",
}
_CAMPO_DOCUMENTAL = {"rut_chofer", "rut_cliente", "numero_transporte", "fecha", "cliente", "descripcion_material", "peso_kg",
                     "patente_tracto", "patente_rampla", "hora_entrada_aza", "hora_salida_aza"}
# Orden de ejecución: la identidad del documento (transporte y folio) al
# final, para que las demás correcciones sigan citando el folio vigente.
_ORDEN = {"numero_transporte": 8, "numero_guia": 9, "DESTINO": 5}


class ErrorLoteFicha(ValueError):
    pass


def opciones_edicion(ctx) -> dict[str, list[str]]:
    """Valores válidos de los campos con catálogo, para elegir en la ficha.
    Una lista vacía (catálogo ilegible) no impide escribir el valor: el
    preview oficial lo valida igual."""
    from atlas_core.direccion_equivalente import _COMUNAS
    opciones: dict[str, list[str]] = {"localidad_entrega": sorted(_COMUNAS)}
    from atlas_core.catalogo_plantas import CatalogoCorruptoError, CatalogoPlantas
    try:
        ruta = ctx.catalogos / "plantas.json"
        opciones["planta_origen_nombre"] = sorted(
            p.nombre for p in (CatalogoPlantas(ruta).listar() if ruta.is_file() else [])
            if p.estado_calidad == "CONFIRMADA" and p.estado_vigencia == "ACTIVA")
    except (OSError, ValueError, CatalogoCorruptoError):
        opciones["planta_origen_nombre"] = []
    try:
        opciones["obra_destino"] = sorted({o.nombre_canonico for o in ctx.catalogo_obras().listar_obras()
                                           if o.estado_vigencia == "ACTIVO" and o.estado not in {"RECHAZADA", "INACTIVA"}})
    except (OSError, ValueError):
        opciones["obra_destino"] = []
    try:
        opciones["chofer"] = sorted({str(r.get("nombre") or "").strip() for r in ctx.choferes().values()
                                     if isinstance(r, dict) and r.get("activo", True) and str(r.get("nombre") or "").strip()})
    except (OSError, ValueError, AttributeError):
        opciones["chofer"] = []
    try:
        from atlas_core.catalogo_clientes import CatalogoClientes
        opciones["cliente"] = sorted({c.razon_social for c in CatalogoClientes(ctx.archivos["clientes"]).listar()
                                      if c.estado_vigencia == "ACTIVO"})
    except (OSError, ValueError):
        opciones["cliente"] = []
    return opciones


def identidades_edicion(ctx) -> dict:
    """Solo identidades activas con RUT valido, sin elegir nombres ambiguos."""
    from atlas_core.catalogos import rut_canonico_de_registro_chofer
    from atlas_core.catalogo_clientes import CatalogoClientes
    from atlas_core.validadores import validar_rut_chileno
    from atlas_core.modelos import EstadoValidacion
    choferes, clientes = [], []
    try:
        for clave, registro in ctx.choferes().items():
            if isinstance(registro, dict) and registro.get("activo", True) is True:
                nombre = str(registro.get("nombre") or "").strip()
                rut = rut_canonico_de_registro_chofer(clave, registro)
                if nombre and rut:
                    choferes.append({"nombre": nombre, "rut": rut})
    except (OSError, ValueError, AttributeError):
        pass
    try:
        for cliente in CatalogoClientes(ctx.archivos["clientes"]).listar():
            validado = validar_rut_chileno(cliente.rut)
            if cliente.estado_vigencia == "ACTIVO" and validado.estado == EstadoValidacion.VALIDO:
                clientes.append({"nombre": cliente.razon_social, "rut": validado.valor})
    except (OSError, ValueError, AttributeError):
        pass
    return {"chofer": choferes, "cliente": clientes}


def es_lote_ficha(texto: str) -> bool:
    return str(texto or "").lstrip().startswith(MARCADOR)


def codificar_lote(cambios: list[dict]) -> str:
    """Inverso de :func:`decodificar_lote` (Desktop hace lo mismo en JS)."""
    datos = json.dumps({"version": VERSION_LOTE, "cambios": cambios}, ensure_ascii=False).encode("utf-8")
    return MARCADOR + base64.urlsafe_b64encode(datos).decode("ascii")


def decodificar_lote(texto: str) -> list[dict[str, str]]:
    crudo = str(texto or "").strip()[len(MARCADOR):].strip()
    try:
        datos = json.loads(base64.urlsafe_b64decode(crudo + "=" * (-len(crudo) % 4)).decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise ErrorLoteFicha("El lote de cambios de la ficha no es legible.") from error
    if not isinstance(datos, dict) or datos.get("version") != VERSION_LOTE or not isinstance(datos.get("cambios"), list):
        raise ErrorLoteFicha("El lote de cambios de la ficha no tiene el formato esperado.")
    cambios, vistos = [], set()
    for cambio in datos["cambios"]:
        if not isinstance(cambio, dict):
            raise ErrorLoteFicha("Cada cambio de la ficha debe indicar documento, campo y valor.")
        archivo = str(cambio.get("archivo") or "").strip()
        guia = str(cambio.get("numero_guia") or "").strip()
        campo = str(cambio.get("campo") or "").strip()
        bruto = str(cambio.get("valor") or "")
        if campo == "descripcion_material":
            from atlas_core.campos_documentales import MAXIMO_MATERIAL, normalizar_material
            try:
                valor = normalizar_material(bruto)
            except ValueError as error:
                raise ErrorLoteFicha(str(error)) from error
            limite = MAXIMO_MATERIAL
        else:
            valor = " ".join(bruto.split())
            limite = 200
        if not archivo or len(archivo) > 260 or campo not in CAMPOS_EDITABLES or not valor or len(valor) > limite:
            raise ErrorLoteFicha(f"Cambio inválido en la ficha ({campo or 'sin campo'}).")
        if re.search(r"[\x00-\x1f\x7f]", valor):
            raise ErrorLoteFicha("Un valor de la ficha contiene caracteres de control.")
        if (archivo, campo) in vistos:
            raise ErrorLoteFicha(f"El campo {CAMPOS_EDITABLES[campo]} aparece dos veces para el mismo documento.")
        vistos.add((archivo, campo))
        cambios.append({"archivo": archivo, "numero_guia": guia, "campo": campo, "valor": valor})
    if not cambios:
        raise ErrorLoteFicha("No hay cambios que revisar en la ficha.")
    if len(cambios) > MAXIMO_CAMBIOS:
        raise ErrorLoteFicha(f"Demasiados cambios en un solo lote (máximo {MAXIMO_CAMBIOS}).")
    return cambios


def _valor_visible(valor: object) -> str:
    from atlas_core.ficha_consulta_b1 import ausente
    if isinstance(valor, dict):
        valor = {k: ("" if isinstance(v, str) and ausente(v) else v) for k, v in valor.items()}
        partes = [str(v) for k, v in valor.items() if v not in (None, "") and k in {
            "direccion", "comuna", "obra_destino", "obra", "chofer", "planta_origen", "planta",
            "numero_guia", "numero_transporte", "fecha", "peso_kg", "descripcion_material", "cliente",
            "patente_tracto", "patente_rampla", "hora_entrada_aza", "hora_salida_aza", "nombre", "rut_chofer", "rut_cliente"}]
        if partes:
            return " · ".join(partes)
        return " · ".join(str(v) for v in valor.values() if isinstance(v, (str, int, float)) and str(v))
    return "" if valor is None or (isinstance(valor, str) and ausente(valor)) else str(valor)


def traducir_cambios(operador, cambios: list[dict[str, str]], *,
                     referencia: str = "Edición integral de la ficha B1") -> tuple[list[dict], list[dict]]:
    """(acciones, errores). Cada acción: accion, parametros, campos, guia,
    archivo, etiqueta y el valor pedido. Nada se escribe."""
    from atlas_core.b1_operador import resolver_obra, resolver_planta, resolver_chofer
    ctx = operador.capa._ctx
    filas = ctx.filas()
    por_archivo: dict[str, list[dict]] = {}
    for fila in filas:
        por_archivo.setdefault(str(fila.get("archivo") or ""), []).append(fila)
    acciones: list[dict] = []
    errores: list[dict] = []
    destinos: dict[str, dict] = {}
    por_campo = {(c["archivo"], c["campo"]): c for c in cambios}
    pares_chofer: set[str] = set()

    def error(cambio, mensaje):
        errores.append({"numero_guia": cambio["numero_guia"], "campo": CAMPOS_EDITABLES[cambio["campo"]],
                        "valor": cambio["valor"], "mensaje": mensaje})

    for cambio in sorted(cambios, key=lambda c: c["campo"] == "rut_chofer"):
        candidatas = por_archivo.get(cambio["archivo"]) or []
        if len(candidatas) != 1:
            error(cambio, "el documento ya no está (o no es único) en la extracción vigente; vuelve a abrir la ficha")
            continue
        fila = candidatas[0]
        guia = str(fila.get("numero_guia") or "").strip()
        if cambio["numero_guia"] and cambio["numero_guia"] != guia:
            error(cambio, f"el folio del documento cambió a {guia}; vuelve a abrir la ficha")
            continue
        base = {"numero_guia": guia, "archivo": cambio["archivo"], "referencia": referencia}
        campo, valor = cambio["campo"], cambio["valor"]
        accion = {"guia": guia, "archivo": cambio["archivo"], "campos": [campo], "pedido": {campo: valor}}
        if campo == "rut_chofer" and cambio["archivo"] in pares_chofer:
            continue
        if campo == "chofer" and (cambio["archivo"], "rut_chofer") in por_campo:
            from atlas_core.catalogos import rut_canonico_de_registro_chofer, normalizar_rut
            resolucion = resolver_chofer(ctx.choferes(), valor, incluir_inactivos=False)
            rut_pedido = por_campo[(cambio["archivo"], "rut_chofer")]["valor"]
            registro = ctx.choferes().get(resolucion.get("chofer"), {})
            rut_catalogo = rut_canonico_de_registro_chofer(resolucion.get("chofer", ""), registro)
            if resolucion.get("estado") == "RESUELTO" and rut_catalogo and normalizar_rut(rut_pedido) == normalizar_rut(rut_catalogo):
                accion.update(accion="DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER",
                              parametros={**base, "chofer": resolucion["nombre"], "rut_chofer": rut_pedido},
                              campos=["chofer", "rut_chofer"], pedido={"chofer": resolucion["nombre"], "rut_chofer": rut_pedido})
                pares_chofer.add(cambio["archivo"])
                acciones.append(accion)
                continue
        if campo in _CAMPO_DOCUMENTAL:
            if campo in {"patente_tracto", "patente_rampla"}:
                valor = re.sub(r"[\s.\-]", "", valor).upper()
            accion.update(accion="DOCUMENTO_CORREGIR_CAMPO", parametros={**base, "campo": campo, "valor": valor})
        elif campo in {"direccion_entrega", "localidad_entrega"}:
            # Dirección y comuna del mismo documento son UN destino operacional.
            destino = destinos.get(cambio["archivo"])
            if destino is None:
                destino = destinos[cambio["archivo"]] = {
                    "guia": guia, "archivo": cambio["archivo"], "campos": [], "pedido": {},
                    "accion": "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL", "parametros": {**base}}
                acciones.append(destino)
            destino["campos"].append(campo)
            destino["pedido"][campo] = valor
            destino["parametros"]["direccion" if campo == "direccion_entrega" else "comuna"] = valor
            continue
        elif campo == "obra_destino":
            resolucion = resolver_obra(ctx.catalogo_obras().listar_obras(), valor, "")
            if resolucion["estado"] != "RESUELTO":
                candidatos = "; ".join(c["nombre"] for c in resolucion.get("candidatos") or [])
                error(cambio, (f"«{valor}» coincide con varias obras: {candidatos}" if resolucion["estado"] == "AMBIGUO"
                               else f"«{valor}» no es una obra del catálogo"
                               + (f" (¿{candidatos}?)" if candidatos else "")
                               + "; regístrala primero desde B1 («registra la obra … para el cliente …»)"))
                continue
            accion.update(accion="DOCUMENTO_ASIGNAR_OBRA", parametros={**base, "obra_id": resolucion["obra_id"]})
            accion["pedido"] = {campo: resolucion["nombre"]}
        elif campo == "chofer":
            resolucion = resolver_chofer(ctx.choferes(), valor, incluir_inactivos=False)
            if resolucion["estado"] != "RESUELTO":
                nombres = "; ".join(str(c.get("nombre")) for c in resolucion.get("candidatos") or [])
                error(cambio, (f"«{valor}» coincide con varios choferes: {nombres}" if nombres
                               else f"«{valor}» no es un chofer activo del catálogo"))
                continue
            accion.update(accion="DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL",
                          parametros={**base, "chofer": resolucion["chofer"]})
            accion["pedido"] = {campo: str(resolucion.get("nombre") or valor)}
        elif campo == "planta_origen_nombre":
            from atlas_core.catalogo_plantas import CatalogoCorruptoError, CatalogoPlantas
            ruta = ctx.catalogos / "plantas.json"
            try:
                plantas = CatalogoPlantas(ruta).listar() if ruta.is_file() else []
            except (OSError, ValueError, CatalogoCorruptoError):
                error(cambio, "el catálogo de plantas no se puede leer; no se corrige el origen")
                continue
            planta = resolver_planta(plantas, valor)
            if planta["estado"] != "RESUELTO":
                listado = "; ".join(c["nombre"] for c in planta.get("candidatos") or [])
                error(cambio, f"«{valor}» no es una planta confirmada única del catálogo"
                              + (f" ({listado})" if listado else ""))
                continue
            accion.update(accion="DOCUMENTO_CORREGIR_PLANTA_ORIGEN", parametros={**base, "planta_id": planta["planta_id"]})
            accion["pedido"] = {campo: planta["nombre"]}
        elif campo == "numero_guia":
            # La persona tiene el original a la vista en la ficha.
            accion.update(accion="DOCUMENTO_CORREGIR_NUMERO_GUIA", parametros={
                **base, "numero_guia_corregido": valor, "confirmado_contra_original": True})
        acciones.append(accion)
    for destino in destinos.values():
        if "comuna" not in destino["parametros"]:
            # Sólo cambió la dirección: se conserva la comuna vigente.
            from atlas_core.destino_operacional import proyectar_destino
            from atlas_core.acciones_operacionales import _leer_json
            fila = por_archivo[destino["archivo"]][0]
            vigente = proyectar_destino(fila, _leer_json(ctx.archivos["ledger_decisiones"], {"aplicaciones": []}))
            comuna = str(vigente.get("localidad_entrega") or "").strip()
            if not comuna:
                errores.append({"numero_guia": destino["guia"], "campo": CAMPOS_EDITABLES["direccion_entrega"],
                                "valor": destino["pedido"]["direccion_entrega"],
                                "mensaje": "la guía no tiene comuna de entrega; indícala junto con la dirección"})
                acciones.remove(destino)
                continue
            destino["parametros"]["comuna"] = comuna
    acciones.sort(key=lambda a: _ORDEN.get(a["campos"][0], _ORDEN["DESTINO"] if a["accion"].endswith("DESTINO_OPERACIONAL") else 0))
    return acciones, errores


def _fila_tabla(item: dict) -> list[str]:
    return [item["guia"] or item["archivo"], " + ".join(CAMPOS_EDITABLES[c] for c in item["campos"]),
            item["antes"] or "(sin dato)", item["despues"]]


def previsualizar_lote(operador, estado: dict, conversacion_id: str, texto: str, *, actor: str, origen: str) -> dict:
    try:
        cambios = decodificar_lote(texto)
    except ErrorLoteFicha as error:
        return {"estado": "RECHAZADA", "accion": "FICHA_EDITAR", "mensaje": f"{error} No se cambió nada."}
    return previsualizar_cambios(operador, estado, conversacion_id, cambios, actor=actor, origen=origen)


def _preparar_items(operador, acciones, items, sin_cambios, errores, *, actor: str, origen: str) -> None:
    for accion in acciones:
        preview = operador.capa.previsualizar(accion["accion"], accion["parametros"], actor=actor, origen=origen,
                                              referencia=accion["parametros"]["referencia"])
        etiqueta = " + ".join(CAMPOS_EDITABLES[c] for c in accion["campos"])
        if preview.get("estado") == "SIN_CAMBIOS":
            sin_cambios.append(f"{accion['guia']} · {etiqueta}")
            continue
        if preview.get("estado") != "PREVIEW":
            errores.append({"numero_guia": accion["guia"], "campo": etiqueta,
                            "valor": " · ".join(accion["pedido"].values()),
                            "mensaje": str(preview.get("mensaje") or preview.get("codigo") or "no se puede preparar")})
            continue
        propuesto = preview.get("valor_propuesto") or {}
        if accion["accion"] == "DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL" and propuesto.get("discrepancia_rut"):
            errores.append({"numero_guia": accion["guia"], "campo": etiqueta, "valor": accion["pedido"]["chofer"],
                            "mensaje": "el RUT impreso contradice al chofer propuesto: corrígelo con lenguaje natural "
                                       "para confirmar la discrepancia de forma explícita"})
            continue
        actual = preview.get("valor_actual") or {}
        if accion["accion"] == "DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER":
            accion["campos"] = [c for c in accion["campos"] if str(actual.get(c, "")).strip() != str(propuesto.get(c, "")).strip()]
        mostrar_campos = accion["accion"] in {"DOCUMENTO_CORREGIR_IDENTIDAD_CHOFER", "DOCUMENTO_CORREGIR_CHOFER_OPERACIONAL"}
        antes = {c: actual.get(c) for c in accion["campos"]} if mostrar_campos else actual
        despues = {c: propuesto.get(c) for c in accion["campos"]} if mostrar_campos else propuesto
        items.append({"accion": accion["accion"], "parametros": accion["parametros"], "token": preview["token"],
                      "guia": accion["guia"], "archivo": accion["archivo"], "campos": accion["campos"],
                      "antes": _valor_visible(antes), "despues": _valor_visible(despues),
                      "consecuencias": list(preview.get("consecuencias") or [])})


def previsualizar_cambios(operador, estado: dict, conversacion_id: str, cambios: list[dict[str, str]], *,
                          actor: str, origen: str, referencia: str = "Edición integral de la ficha B1",
                          presentar=None) -> dict:
    """Preview de un lote ya decodificado (ficha o lenguaje natural). Cada
    cambio pasa por la acción canónica de su campo; nada queda pendiente si
    alguno no es válido. ``presentar(respuesta, items, sin_cambios)`` permite
    al llamador ajustar el mensaje sin cambiar el contrato del lote."""
    acciones, errores = traducir_cambios(operador, cambios, referencia=referencia)
    items, sin_cambios = [], []
    # P0 redundancia: los previews del lote se registran en UNA escritura (y
    # ninguna si el lote se rechaza), no una por acción.
    with operador.capa.previews_agrupados() as agrupados:
        _preparar_items(operador, acciones, items, sin_cambios, errores, actor=actor, origen=origen)
        vigentes = set() if errores else {i["token"] for i in items}
        for token in [t for t in agrupados if t not in vigentes]:
            del agrupados[token]
    if errores:
        operador._fijar_pendiente(estado, conversacion_id, None)
        filas = [[e["numero_guia"], e["campo"], e["valor"], e["mensaje"]] for e in errores]
        return {"estado": "RECHAZADA", "accion": "FICHA_EDITAR", "codigo": "LOTE_CON_ERRORES",
                "errores": errores,
                "tablas": [{"tipo": "ficha_lote_errores", "resumen": "",
                            "columnas": ["Guía", "Campo", "Valor", "Motivo"], "filas": filas}],
                "mensaje": (f"No preparé ningún cambio: {len(errores)} "
                            f"{'cambio no es válido' if len(errores) == 1 else 'cambios no son válidos'}. "
                            "Corrígelos en la ficha y vuelve a revisar. No se cambió nada.")}
    if not items:
        operador._fijar_pendiente(estado, conversacion_id, None)
        return {"estado": "SIN_CAMBIOS", "accion": "FICHA_EDITAR",
                "mensaje": "Los valores de la ficha ya están así; no hay nada que confirmar."}
    operador._fijar_pendiente(estado, conversacion_id, {
        "accion": "FICHA_EDITAR", "items": items, "referencia": referencia,
        "creado_en": operador.reloj().isoformat()})
    guias = sorted({i["guia"] for i in items})
    publico = {"tipo": "FICHA_EDITAR", "cambios": [
        {"numero_guia": i["guia"], "archivo": i["archivo"], "campos": i["campos"], "antes": i["antes"],
         "despues": i["despues"], "accion": i["accion"], "consecuencias": i["consecuencias"]} for i in items],
        **({"sin_cambios": sin_cambios} if sin_cambios else {})}
    respuesta = {"estado": "PREVIEW_PENDIENTE", "accion": "FICHA_EDITAR", "preview": publico,
            "tablas": [{"tipo": "ficha_lote", "resumen": "",
                        "columnas": ["Guía", "Campo", "Valor anterior", "Valor nuevo"],
                        "filas": [_fila_tabla(i) for i in items]}],
            "mensaje": (f"Revisa {len(items)} {'cambio' if len(items) == 1 else 'cambios'} en "
                        f"{len(guias)} {'guía' if len(guias) == 1 else 'guías'} "
                        "(valor anterior y nuevo). Al confirmar se aplican por el canal oficial, con auditoría, "
                        "y se recalculan el viaje, la ruta y las revisiones afectadas. ¿Confirmas? (sí / no)"
                        + (f" Sin cambios: {', '.join(sin_cambios)}." if sin_cambios else ""))}
    return presentar(respuesta, items, sin_cambios) if presentar else respuesta


def _ejecutar_items(capa, items: list[dict], *, actor: str, origen: str, usuario: str):
    """Ejecuta el lote sobre ``capa`` (la copia aislada de la transacción).
    Devuelve (filas, aplicados, tokens aplicados, índice detenido, motivo)."""
    filas, aplicados, tokens = [], 0, []
    for indice, item in enumerate(items):
        resultado = capa.ejecutar(item["token"], actor=actor, origen=origen,
                                  confirmado_por=usuario, accion_esperada=item["accion"])
        token = item["token"]
        if resultado.get("estado") == "PREVIEW_OBSOLETO":
            # Otra corrección del lote cambió el mismo documento: sólo se sigue
            # si este cambio es exactamente el que la persona vio.
            nuevo = resultado.get("preview_nuevo") or {}
            if (nuevo.get("estado") == "PREVIEW" and _valor_visible(nuevo.get("valor_actual")) == item["antes"]
                    and _valor_visible(nuevo.get("valor_propuesto")) == item["despues"]):
                token = nuevo["token"]
                resultado = capa.ejecutar(token, actor=actor, origen=origen,
                                          confirmado_por=usuario, accion_esperada=item["accion"])
            elif nuevo.get("estado") == "SIN_CAMBIOS" and _valor_visible(nuevo.get("valor_actual")) == item["despues"]:
                # El valor que la persona pidió ya está (p. ej. un lote
                # incierto anterior se acaba de recuperar): nada que aplicar.
                resultado = {"estado": "SIN_CAMBIOS"}
        elif resultado.get("codigo") == "TOKEN_DESCONOCIDO" and item.get("parametros"):
            # Reintento tras un lote ya confirmado: el token pudo consumirse
            # vía un preview renovado. Si el valor ya está, no hay nada que
            # aplicar (nunca se reaplica).
            vigente = capa.previsualizar(item["accion"], item["parametros"], actor=actor, origen=origen,
                                         referencia=item["parametros"].get("referencia", ""))
            if vigente.get("estado") == "SIN_CAMBIOS":
                resultado = {"estado": "SIN_CAMBIOS"}
        if resultado.get("estado") in {"APLICADA", "SIN_CAMBIOS"}:
            if resultado.get("estado") == "APLICADA" and resultado.get("idempotente"):
                filas.append("Ya estaba aplicado")  # reintento del mismo token: no se reescribe
            elif resultado.get("estado") == "APLICADA":
                aplicados += 1
                tokens.append(token)
                filas.append("Aplicado")
            else:
                filas.append("Ya estaba así")
            continue
        motivo = str(resultado.get("mensaje") or resultado.get("codigo") or resultado.get("estado"))
        return filas, aplicados, tokens, indice, motivo
    return filas, aplicados, tokens, None, None


def _escritor_del_lote(capa, items: list[dict]):
    """(escritor prestado para la copia, escritor propio a cerrar). Dentro de
    la sesión Desktop, el de la sesión. Fuera de ella sólo se pide uno si el
    lote trae acciones que exigen el escritor global (igual que antes por
    acción, pero UNO para todo el lote, vinculado a la raíz real)."""
    from atlas_core.acciones_operacionales import CapaAccionesOperacionales, _EscritorPrestado
    from atlas_core.desktop_operacion import escritor_de_sesion
    de_sesion = escritor_de_sesion()
    if de_sesion is not None:
        return _EscritorPrestado(de_sesion), None
    if not any(CapaAccionesOperacionales._definicion(i["accion"]).escritor_global for i in items):
        return None, None
    escritor = capa._fabrica_escritor()
    if escritor is None:
        raise RuntimeError("falta ATLAS_CLOUD_MOTOR_TOKEN: sin escritor global no se ejecuta")
    if hasattr(escritor, "vincular_raiz"):
        escritor.vincular_raiz(capa.raiz)
    if not escritor.adquirir() or not escritor.vigente:
        escritor.cerrar()
        raise RuntimeError("otro proceso (p. ej. el PULL) tiene el escritor global; reintenta")
    return _EscritorPrestado(escritor), escritor


def _rutas_pendientes_del_lote(operador, items, resultados, tokens) -> list[tuple[str, str]]:
    """(guía, causa) de cada destino del lote aplicado cuya ruta quedó sin calcular."""
    import json
    from atlas_core.b1_operador import ruta_pendiente_de_destino
    destinos = [i for posicion, i in enumerate(items) if i.get("accion") == "DOCUMENTO_CORREGIR_DESTINO_OPERACIONAL"
                and posicion < len(resultados) and str(resultados[posicion][-1]).startswith("Aplicado")]
    if not destinos:
        return []
    try:
        ledger = json.loads(operador.capa._ctx.archivos["ledger_decisiones"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    salida = []
    for item in destinos:
        causa = ruta_pendiente_de_destino(ledger, str(item["guia"]), str(item.get("archivo") or ""), set(tokens or []))
        if causa:
            salida.append((str(item["guia"]), causa))
    return salida


def _fila_resultado(item: dict) -> list[str]:
    """Guía, campo, valor anterior y nuevo de un ítem del lote. Los ítems de
    catálogo (destinos duplicados) traen su propia etiqueta y valores legibles."""
    if item.get("etiqueta"):
        return [item["guia"] or item.get("detalle", ""), item["etiqueta"],
                item.get("visible_antes") or item["antes"] or "(sin dato)", item.get("visible_despues") or item["despues"]]
    return [item["guia"], " + ".join(CAMPOS_EDITABLES[c] for c in item["campos"]),
            item["antes"] or "(sin dato)", item["despues"]]


def confirmar_lote(operador, estado: dict, conversacion_id: str, pendiente: dict, *, actor: str, origen: str) -> dict:
    """Todo o nada (P0 atomicidad B1): el lote se ejecuta y valida completo en
    una copia aislada y se publica en un solo punto de confirmación (ver
    :mod:`atlas_core.transaccion_lote`). Si algo falla antes de ese punto, la
    raíz queda exactamente como estaba; después, el lote queda confirmado
    entero aunque el proceso se corte."""
    from atlas_core.transaccion_lote import (ErrorTransaccion, TransaccionLote, completar_pendientes,
                                             resolver_inciertos)
    items = pendiente["items"]
    total = len(items)
    filas, aplicados, detenido, indice, publicacion, tokens = [], 0, None, None, None, []
    escritor_propio = None
    transaccion = TransaccionLote(operador.capa.raiz, documentos={i["archivo"] for i in items},
                                  reloj=operador.capa._reloj)
    # P0 10/12: tiempo real de la confirmación por etapa, en la respuesta.
    tiempos: dict[str, float] = {}
    inicio = time.perf_counter()

    @contextlib.contextmanager
    def etapa(nombre: str):
        t0 = time.perf_counter()
        try:
            yield
        finally:
            tiempos[nombre] = round(tiempos.get(nombre, 0.0) + time.perf_counter() - t0, 2)

    try:
        with etapa("recuperacion_previa"):
            completar_pendientes(operador.capa.raiz)
            resolver_inciertos(operador.capa.raiz)
        with etapa("escritor"):
            prestado, escritor_propio = _escritor_del_lote(operador.capa, items)
        with etapa("preparar_copia"):
            transaccion.preparar()
        capa = transaccion.capa(operador.capa, escritor=prestado)
        with transaccion.aislada(), capa.derivados_diferidos() as diferidos:
            with etapa("acciones"):
                filas, aplicados, tokens, indice, detenido = _ejecutar_items(
                    capa, items, actor=actor, origen=origen, usuario=operador.usuario)
            if detenido is None:
                # P0 redundancia: reconciliación, revalidación, Mobile y reporte
                # UNA vez sobre el estado final conjunto del lote.
                with etapa("derivados_y_reporte"):
                    derivados = capa.completar_derivados_diferidos(diferidos)
                reporte = derivados.get("reporte")
                if isinstance(reporte, dict) and not reporte.get("regenerado"):
                    detenido = f"el reporte del lote no se pudo generar ({reporte.get('error') or 'sin detalle'})"
        if detenido is None:
            with etapa("validar"):
                problemas = transaccion.validar(tokens)
            if problemas:
                detenido = "la validación del lote completo falló (" + "; ".join(problemas[:3]) + ")"
        if detenido is None:
            with etapa("confirmar_y_publicar"):
                publicacion = transaccion.publicar()
    except ErrorTransaccion as error:
        detenido = str(error)
        if error.codigo == "CONFIRMACION_INCIERTA":
            from atlas_core.estado_confirmado import EstadoNoVerificado
            try:
                # Tras un resultado incierto la custodia del turno no admite más
                # escrituras (falla cerrado): no ocultar el aviso por eso.
                operador._fijar_pendiente(estado, conversacion_id, None)
            except EstadoNoVerificado:
                pass
            return {"estado": "FALLIDA", "accion": FICHA_EDITAR, "codigo": error.codigo,
                    "resultado": {"aplicados": None, "tiempos_s": tiempos},
                    "tablas": [{"tipo": "ficha_lote_resultado", "resumen": "",
                                "columnas": ["Guía", "Campo", "Valor anterior", "Valor nuevo", "Resultado"],
                                "filas": [[*_fila_resultado(i), "Sin confirmar (todo o nada)"] for i in items]}],
                    "mensaje": f"{detenido}."}
    except Exception as error:  # noqa: BLE001 -- antes del punto de confirmación: nada aplicado
        if transaccion.publicada:
            raise
        detenido = f"{type(error).__name__}: {error}"
    finally:
        transaccion.descartar()
        if escritor_propio is not None:
            escritor_propio.cerrar()
        tiempos["total"] = round(time.perf_counter() - inicio, 2)
        log.info("Lote de ficha %s: %s en %s", transaccion.id[:12], "publicado" if detenido is None else "detenido",
                 tiempos)
    operador._fijar_pendiente(estado, conversacion_id, None)
    resultados = []
    for posicion, item in enumerate(items):
        if detenido is None:
            texto = filas[posicion]
        elif indice is not None and posicion == indice:
            texto = f"No aplicado: {detenido}"
        elif indice is not None and posicion > indice:
            texto = "No aplicado (lote detenido)"
        else:
            texto = "No aplicado (el lote se revirtió completo)"
        resultados.append([*_fila_resultado(item), texto])
    tabla = [{"tipo": "ficha_lote_resultado", "resumen": "",
              "columnas": ["Guía", "Campo", "Valor anterior", "Valor nuevo", "Resultado"], "filas": resultados}]
    if detenido is None:
        pendientes = (publicacion or {}).get("pendientes_locales") or []
        if aplicados == 0:
            return {"estado": "EJECUTADA", "accion": FICHA_EDITAR, "tablas": tabla,
                    "resultado": {"aplicados": 0, "publicacion": publicacion, "tiempos_s": tiempos},
                    "mensaje": "Esos cambios ya estaban aplicados; no se volvió a escribir nada."}
        # P0 10/12 (493358/493364): una dirección confirmada cuya ruta no se
        # pudo calcular se dice, con su causa; nunca «se recalculó la ruta».
        rutas = _rutas_pendientes_del_lote(operador, items, resultados, tokens)
        recalculo = ("se recalcularon el viaje, la ruta y las revisiones afectadas." if not rutas else
                     "se recalcularon el viaje y las revisiones afectadas, pero "
                     + " ".join(f"la ruta de la guía {g} no se pudo calcular: {causa}" for g, causa in rutas)
                     + " Ese viaje queda sin km hasta corregir la dirección.")
        return {"estado": "EJECUTADA", "accion": FICHA_EDITAR, "tablas": tabla,
                "resultado": {"aplicados": aplicados, "publicacion": publicacion, "tiempos_s": tiempos,
                              "rutas_pendientes": [{"numero_guia": g, "explicacion": c} for g, c in rutas]},
                "mensaje": (f"Listo: {aplicados} de {total} {'cambio aplicado' if total == 1 else 'cambios aplicados'} "
                            f"y verificados, publicados juntos. Quedaron registrados y protegidos; {recalculo}"
                            + (" La copia local termina de alinearse en el próximo turno." if pendientes else ""))}
    return {"estado": "FALLIDA", "accion": FICHA_EDITAR, "tablas": tabla, "resultado": {"aplicados": 0, "tiempos_s": tiempos},
            "mensaje": (f"No apliqué ningún cambio: {detenido}. El lote se aplica completo o no se aplica; los datos "
                        "quedaron exactamente como estaban. Revisa la ficha y vuelve a confirmar.")}


FICHA_EDITAR = "FICHA_EDITAR"
