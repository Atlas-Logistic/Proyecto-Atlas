"""Bloque R7 -- Registro universal de tipos de problema elegibles para
Atlas IA B1.

Causa raíz que este módulo corrige: `procesamiento_masivo._ejecutar_ia_
operacional` escalaba a B1 sólo para 4 motivos hardcodeados
(`OBRA_DESTINO_SIN_CORROBORAR`, `CHOFER_SIN_CORROBORAR`,
`PATENTE_SIN_HOMOLOGAR`, `CLIENTE_SIN_CORROBORAR`) -- cualquier otro
problema (destino/ruta, origen, peso, lo que sea) nunca llegaba a B1,
sin importar cuánta evidencia hubiera. El orquestador (`orquestador.py`)
y los contratos (`contratos.py`) YA eran genéricos por diseño (`campo` es
texto libre); el cuello de botella vivía enteramente en ese diccionario
fijo del punto de entrada.

Este módulo reemplaza ese diccionario por un REGISTRO: cada tipo de
problema es un `TipoProblemaIA` (código(s) de motivo que lo activan,
dominio/campo, recolector de evidencia propio, herramientas relevantes,
si puede aplicarse solo o sólo asistir). Agregar un tipo de problema
nuevo es agregar UNA entrada aquí -- nunca tocar el bucle que despacha
(`atlas_core.procesamiento_masivo._escalar_problemas_elegibles_a_b1`).

Ningún tipo de problema aquí ESCRIBE nada directamente -- `aplicar`, si
existe, sólo sabe mutar la `fila` en memoria que ya trae quien llama
(mismo patrón que el código que reemplaza); persistir esa fila sigue
siendo responsabilidad de `procesamiento_masivo`."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Callable, Mapping, MutableMapping

from atlas_core.atlas_ia.contratos import ContextoRazonamiento, EvidenciaIA
from atlas_core.extractor import patente_tiene_formato_chileno_estandar

# Bloque M3 -- código de evidencia general (nunca ligado a una patente o
# guía en particular): expone el hecho determinista "esta forma calza
# con una patente chilena real" como evidencia CONTEXTUAL adicional --
# ver `atlas_core.extractor.patente_tiene_formato_chileno_estandar` para
# la causa raíz completa (472623/472624, confusión OCR B/3 real, nunca
# un bug de extracción/normalización/selección).
FORMATO_PATENTE_CHILENA_ESTANDAR = "FORMATO_PATENTE_CHILENA_ESTANDAR"

# `carpeta_catalogos` (keyword, opcional): la mayoría de los recolectores
# la ignoran (evidencia ya persistida en `filas` les basta); el de planta
# origen la necesita para resolver los `planta_id` candidatos contra el
# catálogo real de plantas -- se pasa siempre, cada recolector decide si
# la usa.
RecolectorEvidencia = Callable[..., "tuple[EvidenciaIA, ...]"]
AplicadorPropuesta = Callable[[MutableMapping[str, object], str], None]


def _normalizar_texto(texto: object) -> str:
    valor = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in valor if unicodedata.category(c) != "Mn").upper()


@dataclass(frozen=True)
class TipoProblemaIA:
    """Un tipo de problema operacional elegible para B1 -- por CONTRATO,
    nunca por instancia hardcodeada en el dispatcher.

    `fuente`: dónde vive el código que activa este tipo --
    "MOTIVO_DOCUMENTAL" (columna `motivos_revision_documento`),
    "MOTIVO_RUTA" (columna `motivo_ruta`, ya normalizada sin el detalle
    parentético/después de ":") u "OTRO" (activador propio, ver
    `activador` opcional más abajo -- p. ej. un motivo compuesto).
    `codigos`: los valores exactos de esa columna que activan este tipo.
    `campo`: el campo de `ContextoRazonamiento`/`EvidenciaIA` -- el mismo
    vocabulario que ya usa el resto de Atlas (nombre de columna del CSV o
    de decisión, nunca uno nuevo inventado aquí).
    `aplicable_automaticamente`: si una hipótesis clase A puede escribirse
    sola en la fila (campos de identidad ya así de hoy); si es False, la
    propuesta sólo alimenta como evidencia adicional una decisión humana
    ya existente (planta origen/destino: nunca se auto-aplica una
    dirección o una planta sin confirmación humana, ver Bloque R5/R6)."""

    codigos: frozenset[str]
    fuente: str
    campo: str
    dominio: str  # etiqueta legible para telemetría, p. ej. "CLIENTE"/"DESTINO"/"PLANTA_ORIGEN"
    herramientas: tuple[str, ...]
    aplicable_automaticamente: bool
    recopilar_evidencia: RecolectorEvidencia
    aplicar: AplicadorPropuesta | None = None


_MOTIVO_RUTA_BASE_SEPARADORES = (":", "(", "[")


def motivo_ruta_base(motivo_ruta: str) -> str:
    """`motivo_ruta` persistido a veces trae detalle después de ':', '(' o
    '[' (p. ej. `GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL: San !=
    Angol`, `MULTIPLES_UBICACIONES_DISPERSAS(5)`,
    `CONTRADICCION_OPERACIONAL_ORIGEN[DOCUMENTO=AZA_RENCA:INCOMPATIBLE]`)
    -- el código base es lo único que identifica el TIPO de problema; el
    detalle es evidencia, no identidad. Mismo criterio ya usado en
    `atlas_core.decisiones_pendientes.detectar_decision_destino_no_resuelto`.

    Bloque SIMPLIFICAR/AVANZAR A B1 -- causa raíz real (472648): cortar
    secuencialmente en CADA separador (versión anterior) rompía un motivo
    cuyo detalle entre corchetes contiene a su vez un ':' interno
    (`CONTRADICCION_OPERACIONAL_ORIGEN[DOCUMENTO=AZA_RENCA:INCOMPATIBLE]`)
    -- el corte por ':' ocurría PRIMERO y dejaba
    `CONTRADICCION_OPERACIONAL_ORIGEN[DOCUMENTO=AZA_RENCA`, nunca el
    código base limpio, así que este motivo real nunca podía registrarse
    en `REGISTRO_PROBLEMAS_IA`. Ahora se corta en el separador que
    aparece PRIMERO en el texto (el que sea), nunca en un orden fijo
    arbitrario -- correcto para cualquier combinación futura."""
    texto = str(motivo_ruta or "").strip()
    posiciones = [texto.index(separador) for separador in _MOTIVO_RUTA_BASE_SEPARADORES if separador in texto]
    if posiciones:
        texto = texto[:min(posiciones)].strip()
    return texto


# ---------------------------------------------------------------------
# Recolectores de evidencia -- cada uno lee SÓLO lo ya persistido (sin
# OCR, sin red), igual que el resto de los mecanismos "sin_ocr" de Atlas.
# ---------------------------------------------------------------------


def recopilar_evidencia_documentos_relacionados(
    campo: str, señales_minimas: int = 3,
) -> RecolectorEvidencia:
    """Generaliza (Bloque R7) la única fuente de evidencia que
    `_ejecutar_ia_operacional` ya tenía hardcodeada para los 4 motivos
    documentales de siempre: otro documento del MISMO LOTE que comparte
    al menos `señales_minimas` de {fecha, transporte, chofer, patente
    tracto, obra destino} aporta su valor de `campo` como evidencia
    HISTORICA -- nunca copia un valor sin esas señales de vecindad real."""

    def recolectar(
        fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
    ) -> tuple[EvidenciaIA, ...]:
        evidencias: list[EvidenciaIA] = []
        # Bloque B1 OPERACIONAL V1 -- caso real guía 472593: al REVALIDAR/
        # REPROCESAR un documento ya persistido (mismo mecanismo que
        # `atlas_core.mobile.procesar_envio_mobile` reutiliza para
        # correcciones focales), la propia fila anterior de ESTE
        # documento ya vive en `filas` (el historial que arma
        # `escalar_resultado_ia_en_memoria`) -- como un dict RECONSTRUIDO
        # a partir del CSV, nunca el mismo objeto que `fila` (`is` nunca
        # lo detecta). Comparte exactamente las mismas señales consigo
        # mismo, así que sin este chequeo terminaba contando como
        # "documento histórico independiente" la lectura anterior del
        # PROPIO documento -- evidencia circular, nunca corroboración
        # real. Se excluye también por `numero_guia` cuando está
        # presente (misma guía = mismo documento físico, mismo criterio
        # que ya usa `documento_ya_existe` en
        # `atlas_core.mobile.asociar_documento`).
        guia_actual = str(fila.get("numero_guia", "")).strip()
        for otra in filas:
            if otra is fila or otra.get(campo) in {"", "No encontrado"}:
                continue
            if guia_actual and str(otra.get("numero_guia", "")).strip() == guia_actual:
                continue
            señales = sum((
                otra.get("fecha") == fila.get("fecha"),
                # Un transporte ausente en ambas no es señal (caso 482179).
                fila.get("numero_transporte") not in {None, "", "No encontrado"}
                and otra.get("numero_transporte") == fila.get("numero_transporte"),
                _normalizar_texto(otra.get("chofer")) == _normalizar_texto(fila.get("chofer")),
                otra.get("patente_tracto") == fila.get("patente_tracto"),
                _normalizar_texto(otra.get("obra_destino")) == _normalizar_texto(fila.get("obra_destino")),
            ))
            if señales >= señales_minimas:
                # Bloque M3 -- caso real 472623/472624: sólo para los
                # campos de patente, agrega la evidencia CONTEXTUAL de
                # formato (nunca decide sola, ver `patente_tiene_
                # formato_chileno_estandar`) -- un hecho general sobre
                # la estructura real de una patente chilena, no una
                # regla sobre esta guía en particular.
                a_favor = (
                    (FORMATO_PATENTE_CHILENA_ESTANDAR,)
                    if campo in ("patente_tracto", "patente_rampla")
                    and patente_tiene_formato_chileno_estandar(str(otra.get(campo)))
                    else ()
                )
                evidencias.append(EvidenciaIA(
                    identificador=f"documento:{otra.get('archivo')}", campo=campo,
                    valor=str(otra.get(campo)), tipo_fuente="HISTORICO", nivel="DOCUMENTO_RELACIONADO",
                    a_favor=a_favor,
                    independencia=1, procedencia="atlas_ia.registro_problemas.documentos_relacionados",
                    referencias_fuente=(str(otra.get("archivo", "")),),
                ))
        return tuple(evidencias)

    return recolectar


def recopilar_evidencia_catalogo_obras_destinos(campo: str) -> RecolectorEvidencia:
    """Bloque DESTINOS INTERNOS V1 -- expone, como evidencia estructurada
    para B1, las relaciones obra<->destino que `CatalogoObrasDestinos`
    YA conoce para el nombre de obra documental -- catálogo interno
    ANTES de Internet (Sección 2/9 del bloque).

    Nunca intenta resolver por sí sola (eso ya lo hizo, determinística y
    primero, `atlas_core.procesamiento_masivo._corroborar_obra_destino_
    confirmada` -- si esta función corre, es porque esa resolución
    estricta+redundante YA NO alcanzó): sólo empaqueta lo que el
    catálogo sabe (candidatos con relación confirmada, aunque sean más
    de uno -- p. ej. una obra con destinos en distintas comunas
    legítimamente) para que B1 lo lea, lo cruce con la dirección
    documental y decida.

    Rol de cada evidencia (Sección 8, sin taxonomía nueva -- reutiliza
    `TIPOS_FUENTE_IA`/`nivel` ya existentes de `EvidenciaIA`):
    - relación con `fuente` que empieza con CONFIRMACION_HUMANA/
      DECISION_HUMANA -> `tipo_fuente="DECISION_HUMANA"`,
      `es_decision_humana=True`, `nivel="CANONICO_CONFIRMADO"`
      (CONCEPTUAL: "CANONICO_CONFIRMADO" del bloque).
    - cualquier otra relación confirmada -> `tipo_fuente="CATALOGO"`,
      `nivel="CATALOGO_CONFIRMADO"` (CONCEPTUAL: "OBSERVADO_REPETIDO"/
      "OBSERVADO_UNICO" según corresponda -- el propio catálogo ya
      decide cuándo una relación pasa a CONFIRMADA)."""

    def recolectar(
        fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
    ) -> tuple[EvidenciaIA, ...]:
        if campo != "obra_destino" or not carpeta_catalogos:
            return ()
        nombre_obra = str(fila.get("obra_destino", "")).strip()
        if nombre_obra in {"", "No encontrado"}:
            return ()
        from pathlib import Path as _Path

        from atlas_core.catalogo_obras_destinos import CatalogoObrasDestinos, ErrorCatalogoObrasDestinos

        carpeta = _Path(carpeta_catalogos)
        try:
            catalogo = CatalogoObrasDestinos(
                ruta=carpeta / "obras_destinos.json",
                ruta_clientes=carpeta / "clientes.json",
                ruta_destinos=carpeta / "destinos_maestros.json",
            )
            destinos = catalogo.listar_destinos_confirmados_para_obra(nombre_obra=nombre_obra)
        except (OSError, ValueError, ErrorCatalogoObrasDestinos):
            return ()

        evidencias: list[EvidenciaIA] = []
        for destino in destinos:
            fuente = str(destino.fuente or "").upper()
            es_humana = fuente.startswith("CONFIRMACION_HUMANA") or fuente.startswith("DECISION_HUMANA")
            evidencias.append(EvidenciaIA(
                identificador=f"catalogo_destino:{destino.destino_id}", campo=campo,
                valor=str(destino.direccion or destino.nombre_destino),
                tipo_fuente="DECISION_HUMANA" if es_humana else "CATALOGO",
                nivel="CANONICO_CONFIRMADO" if es_humana else "CATALOGO_CONFIRMADO",
                independencia=1, es_decision_humana=es_humana,
                procedencia="atlas_ia.registro_problemas.catalogo_obras_destinos",
                referencias_fuente=(
                    f"destino_id={destino.destino_id}",
                    f"comuna={destino.comuna}" if destino.comuna else "",
                    f"region={destino.region}" if destino.region else "",
                    f"estado_calidad={destino.estado_calidad}",
                    f"fuente={destino.fuente}",
                ),
            ))
        return tuple(evidencias)

    return recolectar


def recopilar_evidencia_obra_destino(campo: str) -> RecolectorEvidencia:
    """Bloque DESTINOS INTERNOS V1 + AUTORIDAD OPERACIONAL -- combina, en
    el orden de prioridad del bloque (interno antes que nada):
    - `recopilar_evidencia_catalogo_obras_destinos` (relación obra↔destino
      confirmada, coincidencia EXACTA de nombre);
    - `evidencia_obra_interna` (Bloque AUTORIDAD): la obra conocida que
      corresponde a una VARIANTE OCR del nombre, corroborada por contexto
      (cliente por RUT canónico + destino confirmado que calza con la
      dirección de entrega documental) -- lo que faltaba para el caso
      "INMOB CASA HELSINSKI SPA" (evidencias internas vacías);
    - `recopilar_evidencia_documentos_relacionados` (documentos hermanos
      del mismo lote, ya existente, sin cambios).
    Nunca reemplaza a ninguna, las junta para que B1 vea todo lo interno
    disponible antes de pedir Internet."""
    recolector_catalogo = recopilar_evidencia_catalogo_obras_destinos(campo)
    recolector_historial = recopilar_evidencia_documentos_relacionados(campo)

    def recolectar(
        fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
    ) -> tuple[EvidenciaIA, ...]:
        internas: tuple[EvidenciaIA, ...] = ()
        if campo == "obra_destino":
            from atlas_core.atlas_ia.evidencia_dominios import evidencia_obra_interna

            internas = evidencia_obra_interna(
                nombre_documental=str(fila.get("obra_destino", "")),
                cliente_documental=str(fila.get("cliente", "")),
                rut_cliente_documental=str(fila.get("rut_cliente", "")),
                despachar_a_documental=str(
                    fila.get("despachar_a_crudo") or fila.get("direccion_entrega") or ""
                ),
                carpeta_catalogos=carpeta_catalogos,
            )
        return (
            *recolector_catalogo(fila, filas, carpeta_catalogos=carpeta_catalogos),
            *internas,
            *recolector_historial(fila, filas, carpeta_catalogos=carpeta_catalogos),
        )

    return recolectar


def recopilar_evidencia_cliente(campo: str) -> RecolectorEvidencia:
    """Bloque AUTORIDAD OPERACIONAL -- evidencia interna de identidad de
    cliente (RUT canónico, coincidencia difusa/alias contra clientes
    CONFIRMADO/ACTIVO, confirmaciones humanas de identidad acumuladas)
    ANTES que nada, más los documentos hermanos del mismo lote. Causa raíz
    corregida: los cuatro tipos CLIENTE_* sólo miraban documentos del
    mismo lote -- B1 recibía `evidencias: []` aunque el cliente estuviera
    canónico y confirmado en `clientes.json` (caso PRODALAM SA con RUT no
    extraído)."""
    recolector_historial = recopilar_evidencia_documentos_relacionados(campo)

    def recolectar(
        fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
    ) -> tuple[EvidenciaIA, ...]:
        from atlas_core.atlas_ia.evidencia_dominios import evidencia_cliente_interna

        internas = evidencia_cliente_interna(
            nombre_documental=str(fila.get("cliente", "")),
            rut_documental=str(fila.get("rut_cliente", "")),
            numero_guia=str(fila.get("numero_guia", "")),
            numero_transporte=str(fila.get("numero_transporte", "")),
            carpeta_catalogos=carpeta_catalogos,
        )
        return (
            *internas,
            *recolector_historial(fila, filas, carpeta_catalogos=carpeta_catalogos),
        )

    return recolectar


def recopilar_evidencia_vehiculo(campo: str) -> RecolectorEvidencia:
    """Bloque AUTORIDAD OPERACIONAL -- evidencia interna de vehículo
    (`evaluar_evidencia_patente`: patentes CONFIRMADAS asociadas por un
    humano a este RUT, variantes históricas en transportes independientes,
    confusiones OCR calibradas del catálogo) ANTES que nada, más los
    documentos hermanos del mismo lote. Causa raíz corregida: PATENTE_* /
    CHOFER_* sólo miraban documentos del mismo lote -- B1 recibía
    `evidencias: []` aunque hubiera una confirmación humana previa
    vinculando la rampla a ese chofer/RUT (caso JD8629 -> JD8659, Carlos
    Simón). La diferencia 2↔5 NO se agrega a la tabla de confusiones OCR
    globales: lo que hace resoluble el caso es esa confirmación humana
    como evidencia contextual."""
    recolector_historial = recopilar_evidencia_documentos_relacionados(campo)

    def recolectar(
        fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
    ) -> tuple[EvidenciaIA, ...]:
        internas: tuple[EvidenciaIA, ...] = ()
        if campo in ("patente_tracto", "patente_rampla"):
            from atlas_core.atlas_ia.evidencia_dominios import evidencia_vehiculo_interna

            internas = evidencia_vehiculo_interna(
                campo=campo, valor_documental=str(fila.get(campo, "")),
                rut_chofer=str(fila.get("rut_chofer", "")),
                numero_transporte=str(fila.get("numero_transporte", "")),
                filas=filas, carpeta_catalogos=carpeta_catalogos,
            )
        return (
            *internas,
            *recolector_historial(fila, filas, carpeta_catalogos=carpeta_catalogos),
        )

    return recolectar


# Bloque AUTORIDAD OPERACIONAL / DESTINO SIN OBRA (Codex 472623/472624) --
# métodos de extracción ya considerados confiables para otros dominios
# (ver `atlas_core.procesamiento_masivo.MetodoObtencionDocumento`): un
# valor de `despachar_a_crudo` obtenido por uno de éstos vino de leer
# geometría/posición real del documento, nunca de una heurística lineal
# frágil -- es evidencia DOCUMENTAL legítima del propio caso, con o sin
# obra resuelta.
_METODOS_EXTRACCION_DESTINO_CONFIABLES = frozenset({"GEOMETRICO", "CONTEXTUAL"})


def recopilar_evidencia_destino(
    fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
) -> tuple[EvidenciaIA, ...]:
    """Bloque R7 + Codex 472623/472624 -- dominio DESTINO, tres fuentes de
    evidencia, ninguna inventada -- todas ya calculadas por el Motor
    determinista, nunca por número de guía ni por el texto de una
    dirección en particular:

    1. Obra relacionada: otro documento de la MISMA obra y cliente que ya tiene una entrega
       resuelta (`estado_ruta == RUTA_CALCULADA`) aporta esa dirección.
    2. Extracción documental confiable de ESTA fila: causa raíz real de
       472623/472624 -- la ÚNICA vía de evidencia para DESTINO exigía una
       obra ya resuelta; sin ella, `evidencias` quedaba `[]` aunque el
       propio Motor YA hubiera leído `despachar_a_crudo` directamente del
       documento por un método confiable (GEOMETRICO/CONTEXTUAL, nunca la
       heurística lineal frágil) y B1 -- viendo la MISMA imagen -- llegara
       a la misma conclusión con alta confianza. Ese valor ya extraído ES
       evidencia real (`DOCUMENTAL`); nunca se auto-aplica solo, pero deja
       de bloquearse por "sin evidencia" cuando la evidencia ya existe.
    3. Guía hermana del MISMO `numero_transporte`: dos documentos
       independientes de un mismo envío que imprimen exactamente el mismo
       `despachar_a_crudo` (normalizado) se corroboran entre sí -- nunca
       cruza a otro transporte, una misma dirección en transportes
       distintos es coincidencia, no corroboración."""
    obra = _normalizar_texto(fila.get("obra_destino"))
    cliente = _normalizar_texto(fila.get("cliente"))
    valor_propio = str(fila.get("despachar_a_crudo", "")).strip()
    evidencias: list[EvidenciaIA] = []

    if obra:
        for otra in filas:
            if otra is fila:
                continue
            if _normalizar_texto(otra.get("obra_destino")) != obra:
                continue
            if _normalizar_texto(otra.get("cliente")) != cliente:
                continue
            if str(otra.get("estado_ruta", "")).strip() != "RUTA_CALCULADA":
                continue
            direccion = str(otra.get("direccion_entrega", "")).strip()
            if not direccion:
                continue
            evidencias.append(EvidenciaIA(
                identificador=f"documento:{otra.get('archivo')}:destino", campo="despachar_a_crudo",
                valor=direccion, tipo_fuente="HISTORICO", nivel="OBRA_RELACIONADA",
                independencia=1, procedencia="atlas_ia.registro_problemas.destino_por_obra",
                referencias_fuente=(str(otra.get("archivo", "")),),
            ))

    if valor_propio:
        metodos = {
            m.strip().upper()
            for m in str(fila.get("metodos_recuperacion_documento", "")).split("|")
        }
        if metodos & _METODOS_EXTRACCION_DESTINO_CONFIABLES:
            evidencias.append(EvidenciaIA(
                identificador=f"documento:{fila.get('archivo')}:destino_propio", campo="despachar_a_crudo",
                valor=valor_propio, tipo_fuente="DOCUMENTAL", nivel="EXTRACCION_CONFIABLE",
                independencia=1, procedencia="atlas_ia.registro_problemas.destino_extraccion_confiable",
                referencias_fuente=(str(fila.get("archivo", "")),),
            ))

        transporte = str(fila.get("numero_transporte", "")).strip()
        objetivo = _normalizar_texto(valor_propio)
        if transporte:
            for otra in filas:
                if otra is fila:
                    continue
                if str(otra.get("numero_transporte", "")).strip() != transporte:
                    continue
                valor_hermano = str(otra.get("despachar_a_crudo", "")).strip()
                if not valor_hermano or _normalizar_texto(valor_hermano) != objetivo:
                    continue
                evidencias.append(EvidenciaIA(
                    identificador=f"documento:{otra.get('archivo')}:destino_hermano", campo="despachar_a_crudo",
                    valor=valor_hermano, tipo_fuente="HISTORICO", nivel="TRANSPORTE_RELACIONADO",
                    independencia=1, procedencia="atlas_ia.registro_problemas.destino_por_transporte",
                    referencias_fuente=(str(otra.get("archivo", "")),),
                ))

    return tuple(evidencias)


def recopilar_evidencia_origen_por_conflicto_gps(
    fila: Mapping[str, object], filas: "list[Mapping[str, object]]", *, carpeta_catalogos=None,
) -> tuple[EvidenciaIA, ...]:
    """Bloque R7 -- dominio PLANTA ORIGEN: reutiliza EXACTAMENTE los
    candidatos que ya calcula `detectar_decision_origen_no_confirmado`
    (Bloque R5) a partir de `motivo_origen_gps` -- nunca vuelve a
    calcular nada. Sin catálogo de plantas o sin candidatos (evidencia
    GPS demasiado escasa), no hay evidencia para B1 -- misma abstención
    que ya aplica esa función."""
    if carpeta_catalogos is None:
        return ()
    from pathlib import Path

    from atlas_core.catalogo_plantas import CatalogoPlantas
    from atlas_core.decisiones_pendientes import detectar_decision_origen_no_confirmado

    try:
        plantas = CatalogoPlantas(Path(carpeta_catalogos) / "plantas.json").listar()
    except (OSError, ValueError):
        return ()
    decision = detectar_decision_origen_no_confirmado(
        archivo=str(fila.get("archivo", "")), fila=fila, plantas=plantas,
    )
    if decision is None:
        return ()
    return tuple(
        EvidenciaIA(
            identificador=f"planta:{c.get('planta_id')}", campo="planta_origen",
            valor=str(c.get("planta_id")), tipo_fuente="HISTORICO", nivel="GPS_CANDIDATO",
            independencia=1, procedencia="atlas_ia.registro_problemas.origen_por_conflicto_gps",
            referencias_fuente=(str(c.get("planta_nombre", "")), str(c.get("evidencia_resumen", ""))),
        )
        for c in decision.get("candidatos", [])
    )


# ---------------------------------------------------------------------
# Aplicadores -- sólo para tipos `aplicable_automaticamente=True`.
# ---------------------------------------------------------------------


def aplicar_valor_documental_directo(campo: str) -> AplicadorPropuesta:
    """Fábrica de aplicador: escribe `valor` directo en `fila[campo]` --
    mismo efecto que ya tenía `_ejecutar_ia_operacional` para los 4
    campos de identidad documental (nunca usado para planta/destino, ver
    `aplicable_automaticamente=False` en esas entradas)."""
    def aplicar(fila_objetivo: MutableMapping[str, object], valor: str) -> None:
        fila_objetivo[campo] = valor
    return aplicar


# ---------------------------------------------------------------------
# Registro -- agregar un tipo de problema nuevo es agregar UNA entrada
# aquí, nunca tocar el dispatcher.
# ---------------------------------------------------------------------

_ENTRADAS: tuple[TipoProblemaIA, ...] = (
    # Los 4 motivos documentales ya existentes desde antes de este bloque
    # -- comportamiento idéntico, ahora expresado como datos, no como un
    # diccionario fijo dentro del dispatcher.
    # Bloque VERIFICACIÓN EXTERNA B1 V1 -- `VERIFICACION_EXTERNA`
    # (búsqueda web real, `atlas_core.atlas_ia.herramientas.
    # herramienta_verificacion_externa`) ya estaba implementada,
    # credenciada (OPENROUTER_API_KEY) y registrada en el diccionario de
    # herramientas del orquestador (`_herramientas_b1_disponibles`), pero
    # NINGÚN `TipoProblemaIA` la listaba en `herramientas` -- el
    # orquestador exige `nombre in contexto.herramientas_disponibles`
    # antes de dejar usar una herramienta aunque exista (ver
    # `orquestador.py`), así que B1 nunca podía pedirla para
    # OBRA_DESTINO_SIN_CORROBORAR (caso real: guía 472593). Conectada
    # aquí -- sólo para este dominio, el mínimo necesario -- nunca puede
    # producir autonomía A por sí sola: la evidencia que aporta siempre
    # queda en nivel "EXTERNO_WEB" (ver herramientas.py), y
    # `_clasificar_propuesta` sólo otorga clasificación A a
    # "CONFIRMACION_HUMANA"/"EXTERNO_OFICIAL" -- una fuente web real
    # sigue siendo, como máximo, asistencia (B), nunca escritura directa.
    #
    # "DOCUMENTOS_RELACIONADOS" se retira de `herramientas` (aunque el
    # recolector de evidencia sigue corriendo igual, SIEMPRE, antes de
    # llamar a B1 -- ver `recopilar_evidencia` más abajo): nunca fue una
    # herramienta invocable de verdad -- `_herramientas_b1_disponibles`
    # jamás la registró en el diccionario que usa el orquestador (sólo
    # "VERIFICACION_EXTERNA" existe ahí). Listarla como "disponible"
    # dejaba a B1 con una opción prometida por el prompt (ver
    # `politica_prompt.py`, punto 13) pero inexistente en la práctica --
    # si el modelo la pedía, `orquestador.py` cortaba la ronda de
    # inmediato (`herramienta is None`) SIN darle nunca la oportunidad de
    # intentar "VERIFICACION_EXTERNA" en su lugar (confirmado con la
    # llamada real sobre 472593 antes de este ajuste: B1 pidió
    # DOCUMENTOS_RELACIONADOS -- ya disponible como evidencia, no como
    # herramienta -- y el orquestador se detuvo ahí mismo). La evidencia
    # de documentos relacionados sigue llegando exactamente igual que
    # siempre, ya reunida en `contexto.evidencias` antes de la primera
    # llamada -- lo único que cambia es que el prompt ya no ofrece pedir
    # de nuevo algo que nunca se pudo volver a pedir.
    # Bloque DESTINOS INTERNOS V1 -- `recopilar_evidencia` pasa de sólo
    # documentos relacionados a `recopilar_evidencia_obra_destino`
    # (catálogo interno + documentos relacionados juntos, catálogo
    # primero) -- agota conocimiento interno (CatalogoObrasDestinos,
    # relaciones confirmadas, confirmaciones humanas) antes de que B1
    # necesite pedir VERIFICACION_EXTERNA (Sección 2/9/11 del bloque).
    TipoProblemaIA(
        codigos=frozenset({"OBRA_DESTINO_SIN_CORROBORAR"}), fuente="MOTIVO_DOCUMENTAL",
        campo="obra_destino", dominio="OBRA_DESTINO",
        herramientas=("VERIFICACION_EXTERNA",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_obra_destino("obra_destino"),
        aplicar=aplicar_valor_documental_directo("obra_destino"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"CHOFER_SIN_CORROBORAR"}), fuente="MOTIVO_DOCUMENTAL",
        campo="rut_chofer", dominio="CHOFER", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_documentos_relacionados("rut_chofer"),
        aplicar=aplicar_valor_documental_directo("rut_chofer"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"PATENTE_SIN_HOMOLOGAR"}), fuente="MOTIVO_DOCUMENTAL",
        campo="patente_tracto", dominio="PATENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_vehiculo("patente_tracto"),
        aplicar=aplicar_valor_documental_directo("patente_tracto"),
    ),
    # Bloque R12 -- caso real 472247 (Rodrigo Nahuelñir, JE4288): el mismo
    # código `PATENTE_SIN_HOMOLOGAR` se dispara igual quando el campo roto
    # es `patente_rampla`, no `patente_tracto` -- hasta este bloque
    # `REGISTRO_PROBLEMAS_IA` sólo podía guardar UNA entrada por código
    # (colisión de clave), así que B1 nunca evaluaba la rampla en
    # absoluto. Ahora el registro admite varias entradas por código (ver
    # `detectar_problemas_elegibles`) -- agregar este segundo campo no
    # tocó el dispatcher, sólo el registro.
    TipoProblemaIA(
        codigos=frozenset({"PATENTE_SIN_HOMOLOGAR"}), fuente="MOTIVO_DOCUMENTAL",
        campo="patente_rampla", dominio="PATENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_vehiculo("patente_rampla"),
        aplicar=aplicar_valor_documental_directo("patente_rampla"),
    ),
    # Bloque R12 -- ambigüedad real de patente (>1 candidato igual de
    # plausible, ver `catalogo_vehiculos.resolver_patente`): nunca se
    # auto-aplica (la ambigüedad ya es la señal de que Motor no puede
    # elegir solo), pero B1 sí puede aportar evidencia de documentos
    # relacionados para desempatar -- cubre ambos campos por el mismo
    # motivo de colisión que PATENTE_SIN_HOMOLOGAR arriba.
    TipoProblemaIA(
        codigos=frozenset({"PATENTE_AMBIGUA"}), fuente="MOTIVO_DOCUMENTAL",
        campo="patente_tracto", dominio="PATENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_vehiculo("patente_tracto"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"PATENTE_AMBIGUA"}), fuente="MOTIVO_DOCUMENTAL",
        campo="patente_rampla", dominio="PATENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_vehiculo("patente_rampla"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"CLIENTE_SIN_CORROBORAR"}), fuente="MOTIVO_DOCUMENTAL",
        campo="cliente", dominio="CLIENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_cliente("cliente"),
        aplicar=aplicar_valor_documental_directo("cliente"),
    ),
    # Bloque R12 -- caso real 472238/472239 (CLIENTE_AUSENTE, Bloque R9):
    # tiene decisión humana accionable (`REGISTRAR_CLIENTE_MANUAL`) desde
    # R9, pero nunca tuvo entrada en este registro -- B1 nunca evaluaba
    # este dominio pese a ser plenamente accionable. Mismo patrón que
    # CLIENTE_SIN_CORROBORAR: si otro documento del mismo transporte ya
    # trae el cliente, se corrobora solo; si no hay evidencia, Javier
    # sigue viendo la pregunta tal cual.
    TipoProblemaIA(
        codigos=frozenset({"CLIENTE_AUSENTE"}), fuente="MOTIVO_DOCUMENTAL",
        campo="cliente", dominio="CLIENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_cliente("cliente"),
        aplicar=aplicar_valor_documental_directo("cliente"),
    ),
    # Bloque R12 -- CHOFER_AUSENTE (nombre de chofer ausente; distinto de
    # CHOFER_SIN_CORROBORAR, que ya cubre el RUT dudoso). Mismo patrón.
    TipoProblemaIA(
        codigos=frozenset({"CHOFER_AUSENTE"}), fuente="MOTIVO_DOCUMENTAL",
        campo="chofer", dominio="CHOFER", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_documentos_relacionados("chofer"),
        aplicar=aplicar_valor_documental_directo("chofer"),
    ),
    # Bloque R12 -- FECHA_SIN_CORROBORAR (lectura geométrica difiere de la
    # lineal, ninguna corroborada) -- otro documento del mismo transporte
    # con fecha ya resuelta es evidencia real.
    TipoProblemaIA(
        codigos=frozenset({"FECHA_SIN_CORROBORAR"}), fuente="MOTIVO_DOCUMENTAL",
        campo="fecha", dominio="FECHA", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_documentos_relacionados("fecha"),
        aplicar=aplicar_valor_documental_directo("fecha"),
    ),
    # Bloque R12 -- MATERIAL_AUSENTE (informativo/no bloqueante, pero
    # igualmente elegible para completar el campo si hay evidencia real).
    TipoProblemaIA(
        codigos=frozenset({"MATERIAL_AUSENTE"}), fuente="MOTIVO_DOCUMENTAL",
        campo="descripcion_material", dominio="MATERIAL", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_documentos_relacionados("descripcion_material"),
        aplicar=aplicar_valor_documental_directo("descripcion_material"),
    ),
    # Bloque R12 -- CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA (informativo/no
    # bloqueante): RUT válido pero identidad genuinamente no catalogada --
    # nunca se auto-aplica (sería inventar una identidad a partir de texto
    # repetido, no corroborarla), pero B1 puede aportar evidencia para que
    # un humano registre con más contexto si corresponde.
    TipoProblemaIA(
        codigos=frozenset({"CLIENTE_NUEVA_ENTIDAD_NO_CATALOGADA"}), fuente="MOTIVO_DOCUMENTAL",
        campo="cliente", dominio="CLIENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_cliente("cliente"),
    ),
    # Bloque R7 -- dominio nuevo: DESTINO (motivos ya definidos en Bloque
    # R6, `decisiones_pendientes.MOTIVOS_DESTINO_NO_RESUELTO`). Nunca se
    # auto-aplica -- sólo alimenta, como evidencia adicional, la decisión
    # DESTINO_NO_RESUELTO que ya existe (confirmación humana obligatoria).
    TipoProblemaIA(
        codigos=frozenset({
            "DESTINO_SIN_DATO", "GEOCODIFICACION_CONTRADICE_COMUNA_DOCUMENTAL",
            "GEOCODIFICACION_DEMASIADO_GENERICA", "MULTIPLES_UBICACIONES_DISPERSAS",
            # Bloque COHERENCIA DESTINO -- caso real 464653: calle
            # geocodificada sin ningún token en común con la documental.
            "GEOCODIFICACION_CALLE_DOCUMENTAL_DISTINTA",
            # Bloque R9 -- caso real 472044.
            "SIN_ACCESO_VIAL",
            # Bloque RESOLUCIÓN R16 -- caso real 472037: un candidato fuera
            # de Chile tampoco es "nada que razonar" -- un documento
            # hermano de la misma obra ya resuelto en Chile sigue siendo
            # evidencia real de dónde debería quedar el destino correcto.
            "GEOCODIFICACION_FUERA_DE_CHILE",
        }),
        fuente="MOTIVO_RUTA", campo="despachar_a_crudo", dominio="DESTINO",
        # Bloque B1 INVESTIGADOR -- "VERIFICACION_EXTERNA" (búsqueda web
        # real, ver atlas_ia.buscador_web/herramientas) declarada aquí
        # como permitida para el dominio DESTINO -- mismo mecanismo de
        # permiso por dominio ya usado para DOCUMENTOS_RELACIONADOS,
        # nunca un dispatcher nuevo. Casos reales 472008/472037/472044.
        herramientas=("DOCUMENTOS_RELACIONADOS", "VERIFICACION_EXTERNA"),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_destino,
    ),
    # Bloque R7 -- dominio nuevo: PLANTA ORIGEN (Bloque R5, `motivo_origen_
    # gps` con conflicto real entre plantas, o detención real sin planta
    # identificada -- mismos dos motivos crudos que ya reconoce
    # `detectar_decision_origen_no_confirmado`). Tampoco se auto-aplica --
    # alimenta la decisión ORIGEN_NO_CONFIRMADO existente.
    TipoProblemaIA(
        codigos=frozenset({"CONFLICTO_REAL_EN_VENTANA", "DETENCION_REAL_FUERA_DE_TODA_GEOCERCA"}),
        fuente="MOTIVO_ORIGEN_GPS",
        campo="planta_origen", dominio="PLANTA_ORIGEN",
        # Bloque SIMPLIFICAR/AVANZAR A B1 -- B1 sólo entra en juego para
        # ORIGEN cuando la evidencia DIRECTA (GPS contemporáneo, Mobile)
        # ya no alcanzó (ver `resolver_planta_origen_gps`, que resuelve
        # solo con esa evidencia y nunca llega hasta aquí si concluyó).
        # Historial y catálogo, nunca una receta fija -- B1 decide qué
        # investigar (caso real 472647/472648).
        herramientas=("EVIDENCIA_HISTORIAL_ORIGEN", "EVIDENCIA_CATALOGO_PLANTAS"),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_origen_por_conflicto_gps,
    ),
    # Bloque SIMPLIFICAR/AVANZAR A B1 -- mismo dominio PLANTA_ORIGEN,
    # activado por los motivos de `motivo_ruta` (no `motivo_origen_gps`)
    # que también dejan el origen sin determinar sin evidencia directa
    # confiable: contradicción operacional real (Mobile/Documento en
    # conflicto, Bloque ORIGEN OPERACIONAL V2) y membrete no confiable
    # (Bloque CORRECCIÓN ESTRUCTURAL DE ORIGEN DOCUMENTAL AZA -- caso
    # real 472647/472648). Reutiliza el MISMO recolector: `detectar_
    # decision_origen_no_confirmado` ya inspecciona `motivo_ruta`
    # directamente, sin importar cuál columna disparó el registro.
    TipoProblemaIA(
        codigos=frozenset({"CONTRADICCION_OPERACIONAL_ORIGEN", "ENCABEZADO_GUIA_NO_CONFIABLE"}),
        fuente="MOTIVO_RUTA",
        campo="planta_origen", dominio="PLANTA_ORIGEN",
        herramientas=("EVIDENCIA_HISTORIAL_ORIGEN", "EVIDENCIA_CATALOGO_PLANTAS"),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_origen_por_conflicto_gps,
    ),
    # ------------------------------------------------------------------
    # Bloque C1 -- capa general de credibilidad (`atlas_core.
    # credibilidad_campos`): un campo PRESENTE pero estructuralmente
    # poco creíble (contaminado por otra sección, una etiqueta genérica,
    # un fragmento truncado, un RUT crudo) escala aquí exactamente igual
    # que cualquier otro problema documental -- misma puerta común
    # (Bloque U1), nunca un camino aparte. Caso real motivador: 472624
    # (material = bloque completo cliente/fecha/RUT/dirección/
    # transportista; obra_destino/despachar_a truncados a "TRANSPORTES"/
    # "SAN"). `aplicable_automaticamente=True` para material/cliente
    # (mismo criterio que sus pares *_AUSENTE/*_SIN_CORROBORAR: si un
    # documento hermano corrobora un valor limpio, se aplica solo);
    # `False` para destino, igual que el resto de PLANTA_ORIGEN/DESTINO
    # -- nunca se auto-aplica una dirección sin confirmación humana.
    # ------------------------------------------------------------------
    TipoProblemaIA(
        codigos=frozenset({"MATERIAL_POSIBLEMENTE_CONTAMINADO"}), fuente="MOTIVO_DOCUMENTAL",
        campo="descripcion_material", dominio="MATERIAL", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_documentos_relacionados("descripcion_material"),
        aplicar=aplicar_valor_documental_directo("descripcion_material"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"OBRA_DESTINO_POSIBLEMENTE_INVALIDA"}), fuente="MOTIVO_DOCUMENTAL",
        campo="obra_destino", dominio="OBRA_DESTINO",
        herramientas=("DOCUMENTOS_RELACIONADOS", "VERIFICACION_EXTERNA"),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_obra_destino("obra_destino"),
        aplicar=aplicar_valor_documental_directo("obra_destino"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"CLIENTE_POSIBLEMENTE_INVALIDO"}), fuente="MOTIVO_DOCUMENTAL",
        campo="cliente", dominio="CLIENTE", herramientas=("DOCUMENTOS_RELACIONADOS",),
        aplicable_automaticamente=True,
        recopilar_evidencia=recopilar_evidencia_cliente("cliente"),
        aplicar=aplicar_valor_documental_directo("cliente"),
    ),
    TipoProblemaIA(
        codigos=frozenset({"DESTINO_FRAGMENTO_TRUNCADO", "DESTINO_CONTAMINADO_POR_OTRA_SECCION"}),
        fuente="MOTIVO_DOCUMENTAL",
        campo="despachar_a_crudo", dominio="DESTINO",
        herramientas=("DOCUMENTOS_RELACIONADOS", "VERIFICACION_EXTERNA"),
        aplicable_automaticamente=False,
        recopilar_evidencia=recopilar_evidencia_destino,
    ),
)

# Bloque R12: varias entradas pueden compartir el mismo (fuente, código)
# -- p. ej. PATENTE_SIN_HOMOLOGAR/PATENTE_AMBIGUA activan tanto para
# patente_tracto como para patente_rampla. Antes una clave sólo guardaba
# la ÚLTIMA entrada agregada (colisión silenciosa: la primera se perdía
# sin aviso -- causa raíz real de que B1 nunca evaluara patente_rampla,
# caso 472247). Ahora cada clave guarda una TUPLA de entradas.
REGISTRO_PROBLEMAS_IA: dict[tuple[str, str], tuple[TipoProblemaIA, ...]] = {}
for _entrada in _ENTRADAS:
    for _codigo in _entrada.codigos:
        _clave = (_entrada.fuente, _codigo)
        REGISTRO_PROBLEMAS_IA[_clave] = REGISTRO_PROBLEMAS_IA.get(_clave, ()) + (_entrada,)


def nombres_herramientas_declaradas() -> frozenset[str]:
    """Bloque U1 -- fuente ÚNICA y canónica de "qué nombres de
    herramienta declara el sistema, para algún dominio, como algo que
    B1 puede llegar a pedir". Deriva de `_ENTRADAS` (nunca una lista
    manual paralela que pueda desincronizarse): agregar un `TipoProblemaIA`
    nuevo con una herramienta nueva la suma aquí automáticamente, sin
    tocar esta función.

    Existe para que `atlas_core.procesamiento_masivo._herramientas_b1_
    disponibles` (la única fábrica real de herramientas, ver su
    docstring) pueda verificarse contra ella en tests -- así, "declarada
    pero nunca conectada" (bug real confirmado dos veces: bloque M2-C
    con `EVIDENCIA_HISTORIAL_ORIGEN`/`EVIDENCIA_CATALOGO_PLANTAS`, bloque
    U1 con `DOCUMENTOS_RELACIONADOS`) se vuelve una regresión de test,
    no un descubrimiento en producción meses después."""
    nombres: set[str] = set()
    for entrada in _ENTRADAS:
        nombres.update(entrada.herramientas)
    return frozenset(nombres)


# Motivos que son, por diseño, fallas puramente estructurales/externas --
# nunca hay nada que razonar (documento sin identificador, degradación
# total, proveedor de ruta caído, etc.). Explícitos, no una lista cerrada
# disfrazada de universal: cualquier motivo NO reconocido aquí NI
# registrado arriba (`REGISTRO_PROBLEMAS_IA`) se trata igual como
# "evidencia insuficiente para preguntar" (mismo criterio ya usado en
# `detectar_decision_origen_no_confirmado`), nunca como técnico por
# omisión -- ver `clasificar_motivo_no_registrado` más abajo, el único
# punto que decide esto para CUALQUIER fuente (documental/ruta/origen
# GPS), así que un motivo nuevo mañana nunca queda en silencio.
MOTIVOS_RUTA_TECNICOS_NO_ELEGIBLES = frozenset({
    "SIN_CREDENCIAL", "SIN_CONEXION", "PROVEEDOR_NO_DISPONIBLE",
    "LIMITE_CUOTA", "RESPUESTA_INVALIDA", "DIRECCION_NO_ENCONTRADA",
    "PLANTA_SIN_COORDENADAS_EN_CATALOGO",
})

# Bloque R12 -- equivalente documental de `MOTIVOS_RUTA_TECNICOS_NO_
# ELEGIBLES`: el documento carece del sustrato mínimo para que B1 razone
# nada (sin identificador que agrupar, o degradado en general) -- nunca
# "evidencia insuficiente de un campo puntual", una categoría distinta.
MOTIVOS_DOCUMENTALES_TECNICOS_NO_ELEGIBLES = frozenset({
    "GUIA_AUSENTE", "TRANSPORTE_AUSENTE", "DOCUMENTO_DEGRADADO",
    # Bloque RUT CLIENTE V1, Sección 15 del bloque: "no conectar B1 en
    # este bloque... no incluir reglas específicas en prompt de IA". La
    # evidencia estructurada (RUT documental, nombre catalogado, RUT
    # canónico) ya queda disponible para una futura conexión -- pero
    # decidir si un RUT válido que resuelve a otra empresa es un error
    # de tipeo, un tercero real, o fraude documental es exactamente el
    # tipo de juicio que este bloque decidió dejar fuera de B1 por
    # ahora, no una falla estructural sin sustrato -- se marca no
    # elegible deliberadamente, no por descuido.
    "RUT_CLIENTE_CONTRADICE_CATALOGO",
    # P-026 (17/12/2026): ningún razonamiento reconstruye una fecha de
    # emisión que el OCR no leyó; la escribe una persona mirando el original
    # desde la tarjeta FECHA_NO_LEIDA (sin IA, por diseño).
    "FECHA_EMISION_ILEGIBLE",
})


def clasificar_motivo_no_registrado(*, fuente: str, codigo: str) -> str:
    """Bloque R12 -- único punto de decisión para CUALQUIER código
    (documental, ruta u origen GPS) que `REGISTRO_PROBLEMAS_IA` todavía
    no reconoce -- incluido cualquier motivo que se agregue mañana sin
    haber sido registrado aquí todavía. Nunca un bypass silencioso: se
    clasifica como técnico/estructural (nada que razonar, por diseño) o
    como evidencia insuficiente (razonable en principio, simplemente
    todavía sin adaptador propio) -- el mismo criterio de dos niveles que
    ya usaba `motivo_ruta`, generalizado a las tres fuentes."""
    if fuente == "MOTIVO_RUTA" and codigo in MOTIVOS_RUTA_TECNICOS_NO_ELEGIBLES:
        return "FALLA_TECNICA_EXTERNA_SIN_RAZONAMIENTO_POSIBLE"
    if fuente == "MOTIVO_DOCUMENTAL" and codigo in MOTIVOS_DOCUMENTALES_TECNICOS_NO_ELEGIBLES:
        return "FALLA_ESTRUCTURAL_SIN_RAZONAMIENTO_POSIBLE"
    return "EVIDENCIA_INSUFICIENTE_PARA_FORMULAR_PREGUNTA"


def detectar_problemas_elegibles(fila: Mapping[str, object]) -> list[tuple[TipoProblemaIA, str]]:
    """Recorre TODAS las fuentes de motivo de una fila y devuelve los
    tipos de problema registrados que aplican -- `(tipo, codigo_activador)`
    por cada match (un mismo código puede producir más de una entrada,
    ver `REGISTRO_PROBLEMAS_IA`). Nunca requiere tocar este bucle para
    sumar un tipo de problema nuevo; sólo se extiende
    `REGISTRO_PROBLEMAS_IA`."""
    encontrados: list[tuple[TipoProblemaIA, str]] = []
    motivos_documentales = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}
    for codigo in motivos_documentales:
        for tipo in REGISTRO_PROBLEMAS_IA.get(("MOTIVO_DOCUMENTAL", codigo), ()):
            encontrados.append((tipo, codigo))
    codigo_ruta = motivo_ruta_base(str(fila.get("motivo_ruta", "")))
    if codigo_ruta:
        for tipo_ruta in REGISTRO_PROBLEMAS_IA.get(("MOTIVO_RUTA", codigo_ruta), ()):
            encontrados.append((tipo_ruta, codigo_ruta))
    codigo_origen = motivo_ruta_base(str(fila.get("motivo_origen_gps", "")))
    if codigo_origen:
        for tipo_origen in REGISTRO_PROBLEMAS_IA.get(("MOTIVO_ORIGEN_GPS", codigo_origen), ()):
            encontrados.append((tipo_origen, codigo_origen))
    return encontrados


def codigos_residuales_no_registrados(fila: Mapping[str, object]) -> list[tuple[str, str]]:
    """Bloque R12 -- complemento exacto de `detectar_problemas_elegibles`:
    todo código presente en CUALQUIERA de las tres fuentes que NO tiene
    ninguna entrada en `REGISTRO_PROBLEMAS_IA` -- devuelve
    `(fuente, codigo)` por cada uno. Este es el mecanismo que garantiza
    que ningún código, hoy o futuro, pase en silencio: el dispatcher
    (`procesamiento_masivo._ejecutar_ia_operacional`) registra una
    entrada explícita (`clasificar_motivo_no_registrado`) para cada uno
    de estos, en vez de simplemente omitirlos."""
    residuales: list[tuple[str, str]] = []
    motivos_documentales = {m.strip() for m in str(fila.get("motivos_revision_documento", "")).split("|") if m.strip()}
    for codigo in sorted(motivos_documentales):
        if not REGISTRO_PROBLEMAS_IA.get(("MOTIVO_DOCUMENTAL", codigo)):
            residuales.append(("MOTIVO_DOCUMENTAL", codigo))
    codigo_ruta = motivo_ruta_base(str(fila.get("motivo_ruta", "")))
    if codigo_ruta and not REGISTRO_PROBLEMAS_IA.get(("MOTIVO_RUTA", codigo_ruta)):
        residuales.append(("MOTIVO_RUTA", codigo_ruta))
    codigo_origen = motivo_ruta_base(str(fila.get("motivo_origen_gps", "")))
    if codigo_origen and not REGISTRO_PROBLEMAS_IA.get(("MOTIVO_ORIGEN_GPS", codigo_origen)):
        residuales.append(("MOTIVO_ORIGEN_GPS", codigo_origen))
    return residuales
