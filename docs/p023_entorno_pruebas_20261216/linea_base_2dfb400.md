# Línea base de la suite del Motor (`2b0785a`)

Generado 2026-12-16T16:36:34 por `scripts/pruebas_aisladas/linea_base.py clasificar`.

**54 fallidas, 1 con error, 9079 aprobadas, 3 omitidas.**

| Categoría | Casos |
|---|---:|
| NO_AMBIENTAL | 50 |
| BLOQUEO_P023_ARCHIVO | 5 |

Accesos bloqueados por el arnés durante la corrida: ARCHIVO 15, INSTALACION 5, RED 257.

De ellos, fuera de toda prueba (recolección, arranque o cierre del proceso): ARCHIVO 1.

Repetición de los fallos, uno por uno: INTERMITENTE 1, REPRODUCIDO 54.

## Casos

| Prueba | Categoría | Repetición | Causa conocida | Bloqueos durante la prueba | Error |
|---|---|---|---|---|---|
| `tests/test_b1_choferes_estado_lote.py::test_bandeja_se_reconcilia_una_sola_vez` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\acciones_operacionales.py:5837: TypeError |
| `tests/test_b1_cierre_casos_p0.py::test_cierre_de_tarjeta_sobrevive_a_reconciliacion` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (tarjeta de ruta pendiente de destino confirmado) P-017 |  | tests\test_b1_cierre_casos_p0.py:323: AssertionError |
| `tests/test_b1_destino_operacional.py::test_doble_confirmacion_y_reorden_no_duplican` | NO_AMBIENTAL | REPRODUCIDO | D introducido por 2dfb400 (idempotencia / catálogo de plantas) P-021 |  | tests\test_b1_destino_operacional.py:377: AssertionError |
| `tests/test_b1_destino_operacional.py::test_ruta_que_contradice_la_comuna_queda_pendiente` | NO_AMBIENTAL | REPRODUCIDO | D introducido por 2dfb400 (texto) P-022 |  | tests\test_b1_destino_operacional.py:351: AssertionError |
| `tests/test_b1_operador_destino.py::test_destino_por_lenguaje_natural_preview_confirmacion_y_aplicacion` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_b1_operador_destino.py:84: AssertionError |
| `tests/test_chofer_sin_corroborar_resolucion.py::test_chofer_nuevo_historico_publica_revision_y_registrar_cierra` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_chofer_sin_corroborar_resolucion.py:57: AssertionError |
| `tests/test_cierre_diario_rotativo_p0.py::test_rotacion_reduce_carpetas_sin_perder_evidencia_ni_otros_archivos` | NO_AMBIENTAL | REPRODUCIDO |  |  | E                       atlas_core.estado_confirmado.EstadoNoVerificado: renombrar directorios custodiados no es recuperable |
| `tests/test_cierre_diario_rotativo_p0.py::test_turno_caido_y_relevo_no_pierden_la_evidencia_de_una_publicacion_podable` | NO_AMBIENTAL | REPRODUCIDO |  |  | E                       atlas_core.estado_confirmado.EstadoNoVerificado: renombrar directorios custodiados no es recuperable |
| `tests/test_cierre_diario_rotativo_p0.py::test_volver_a_snapshots_es_inmediato_y_conserva_lo_rotativo` | NO_AMBIENTAL | REPRODUCIDO |  |  | E                       atlas_core.estado_confirmado.EstadoNoVerificado: renombrar directorios custodiados no es recuperable |
| `tests/test_cierre_quirurgico_revisiones.py::test_tras_registrar_direccion_sin_ruta_no_reabre_la_misma_tarjeta_y_conserva_fallo_tecnico` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_cierre_quirurgico_revisiones.py:291: AssertionError |
| `tests/test_consultas_atlas_e2e.py::<recoleccion>` | BLOQUEO_P023_ARCHIVO | REPRODUCIDO |  |  | E   PermissionError: P-023 [ARCHIVO] bloqueado por el arnés de pruebas (open): g:\mi unidad\atlas\operacion\actual\estado_operacion.json |
| `tests/test_consultas_atlas_p0_caso_b.py::test_b1_documento_antiguo_ingresado_hoy_incompleto_tecnico_incluido` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_consultas_atlas_p0_caso_b.py:105: AssertionError |
| `tests/test_consultas_atlas_p0_caso_b.py::test_b3_confirmado_ingresado_hoy_excluido_al_preguntar_pendientes_tecnicos` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_consultas_atlas_p0_caso_b.py:134: AssertionError |
| `tests/test_consultas_atlas_p0_caso_b.py::test_b4_incompleto_tecnico_historico_excluido` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_consultas_atlas_p0_caso_b.py:146: AssertionError |
| `tests/test_consultas_atlas_p0_caso_b.py::test_b5_muestramelos_conserva_filtros_del_conjunto_anterior` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_consultas_atlas_p0_caso_b.py:166: AssertionError |
| `tests/test_decisiones_pendientes.py::test_destino_sin_confirmar_sin_despachar_a_no_rompe_y_usa_obra_como_respaldo` | NO_AMBIENTAL | REPRODUCIDO |  |  | E       StopIteration |
| `tests/test_decisiones_pendientes.py::test_obra_existente_sin_relacion_confirmada_y_caso_confirmado` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_decisiones_pendientes.py:152: AssertionError |
| `tests/test_decisiones_pendientes.py::test_obra_global_reconocida_por_otro_cliente_no_genera_obra_desconocida` | NO_AMBIENTAL | REPRODUCIDO |  |  | E       StopIteration |
| `tests/test_destinos_confirmacion_r34.py::test_r35_e2e_aplica_a_focal_y_aplica_b_inmediatamente_sin_ocr` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_destinos_confirmacion_r34.py:734: AssertionError |
| `tests/test_eventos_enriquecimiento_dimensiones.py::test_consulta_real_agrupa_por_obra_desde_evento_v1_sin_snapshot` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_eventos_enriquecimiento_dimensiones.py:90: AssertionError |
| `tests/test_eventos_enriquecimiento_dimensiones.py::test_evento_historico_sin_obra_se_enriquece_y_top_obra_soporta_solo_ganador` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_eventos_enriquecimiento_dimensiones.py:44: AssertionError |
| `tests/test_eventos_enriquecimiento_dimensiones.py::test_ventana_usa_fecha_del_hecho_y_excluye_fuera_7_30_90_y_sin_viaje` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_eventos_enriquecimiento_dimensiones.py:72: AssertionError |
| `tests/test_expediente_digital_desktop.py::test_escritor_rechaza_licencia_y_archivo_falso` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_expediente_digital_desktop.py:119: AttributeError |
| `tests/test_falso_ok_obra_destino_p1.py::test_destino_pendiente_mantiene_destino_sin_confirmar_y_pide_revision` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_falso_ok_obra_destino_p1.py:369: AssertionError |
| `tests/test_lease_multiequipo.py::test_manual_y_pull_nunca_escriben_a_la_vez` | NO_AMBIENTAL | REPRODUCIDO |  | RED 1 | tests\test_lease_multiequipo.py:108: AssertionError |
| `tests/test_licencia_mobile_pendiente.py::test_pull_invoca_licencias_tras_las_guias_y_un_fallo_no_altera_su_resultado` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_licencia_mobile_pendiente.py:227: AssertionError |
| `tests/test_m2_origen_mobile_b1_decisiones.py::test_ambiguedad_real_de_origen_desde_mobile_genera_decision_visible` | NO_AMBIENTAL | REPRODUCIDO | E defecto probable desde d0f8bf2 P-020 |  | tests\test_m2_origen_mobile_b1_decisiones.py:164: AssertionError |
| `tests/test_metricas_duracion_reconciliacion.py::test_reevaluacion_retroactiva_ya_no_se_atribuye_el_costo_de_la_bateria` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_metricas_duracion_reconciliacion.py::test_tiempos_ms_expone_desglose_por_etapa` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_obra_destino_etiqueta_propietaria_474708.py::test_474708_numero_de_destino_no_se_sustituye_ni_se_inventa` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_obra_destino_etiqueta_propietaria_474708.py:177: AssertionError |
| `tests/test_origen_v3_categoria_sin_candidato.py::test_regresion_real_lote_2_convergen_a_aza_colina_sin_preguntar` | BLOQUEO_P023_ARCHIVO | REPRODUCIDO |  | ARCHIVO 1 | tests\aislamiento_entorno.py:317: PermissionError |
| `tests/test_paddle_arranque_seguro.py::test_fallo_real_de_paddle_cae_a_easyocr_rapido` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_paddle_arranque_seguro.py:174: AssertionError |
| `tests/test_procesamiento_masivo.py::test_descubre_extensiones_permitidas_en_subcarpetas_y_ordena` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (ingesta PDF) P-017 |  | tests\test_procesamiento_masivo.py:1378: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_fecha_global_valida_no_dispara_focal` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (bloques OCR para validación geométrica) P-017 |  | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_fecha_no_corrige_si_bloques_no_se_cargaron_por_otro_campo` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (bloques OCR para validación geométrica) P-017 |  | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_no_reemplaza_valores_lineales_correctos` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (bloques OCR para validación geométrica) P-017 |  | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_preserva_chofer_lineal_limpio` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (bloques OCR para validación geométrica) P-017 |  | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_procesamiento_masivo.py::test_procesar_archivo_sin_proveedor_usa_easyocr_directo_como_antes` | NO_AMBIENTAL | REPRODUCIDO | C prueba desactualizada (bloques OCR para validación geométrica) P-017 |  | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
| `tests/test_r2_3_origen_eliminacion_categoria.py::test_regresion_real_464479_y_464170_quedaron_resueltos_a_aza_colina` | BLOQUEO_P023_ARCHIVO | REPRODUCIDO |  | ARCHIVO 1 | tests\aislamiento_entorno.py:317: PermissionError |
| `tests/test_r2_coherencia_revision_accionable.py::test_regresion_real_lote_post_limpieza_genera_las_decisiones_esperadas` | BLOQUEO_P023_ARCHIVO | REPRODUCIDO |  | ARCHIVO 1 | tests\aislamiento_entorno.py:317: PermissionError |
| `tests/test_r2_coherencia_revision_accionable.py::test_regresion_real_viaje_170_493_pendientes_tecnicos_479_511_confirmados` | BLOQUEO_P023_ARCHIVO | REPRODUCIDO |  | ARCHIVO 1 | tests\aislamiento_entorno.py:317: PermissionError |
| `tests/test_reconciliacion_estado_derivado.py::test_estado_pre_r2_se_reconcilia_una_vez_sin_ocr_y_con_respaldo` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_reconciliacion_estado_derivado.py::test_fallo_no_publica_version_pero_nunca_revierte_cambios_del_dataset_ya_aplicados` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_reconciliacion_estado_derivado.py::test_las_tres_revalidaciones_corren_en_toda_reconciliacion_no_solo_en_migracion` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_reconciliacion_estado_derivado.py::test_operacion_ya_reconciliada_con_capacidades_obra_destino_viejas_se_vuelve_a_barrer` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_reconciliacion_estado_derivado.py::test_operacion_ya_reconciliada_con_ruleset_anterior_se_vuelve_a_barrer_al_subir_ruleset_version` | NO_AMBIENTAL | REPRODUCIDO |  |  | atlas_core\revalidacion_documental.py:290: ValueError |
| `tests/test_reconciliacion_global_r13.py::test_destino_no_resuelto_de_otra_guia_desaparece_cuando_la_obra_ya_tiene_relacion_confirmada` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_reconciliacion_global_r13.py:335: AssertionError |
| `tests/test_registro_direccion_contexto_territorial.py::test_r2_5_invalida_derivados_viejos_antes_de_reintentar_con_comuna_auto_resuelta` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_registro_direccion_contexto_territorial.py:474: AssertionError |
| `tests/test_resolucion_r18.py::test_decision_hermana_desaparece_sola_tras_confirmar_una_familia` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_resolucion_r18.py:206: AssertionError |
| `tests/test_resolucion_tarjetas_revision_p0.py::test_ruta_que_sigue_sin_calcularse_explica_lo_que_falta` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_resolucion_tarjetas_revision_p0.py:168: AssertionError |
| `tests/test_responder_consulta_atlas.py::test_cuantos_choferes_trabajaron_cuenta_personas_no_viajes` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_responder_consulta_atlas.py:225: AssertionError |
| `tests/test_responder_consulta_atlas.py::test_ranking_eventos_respeta_agregacion_periodo_y_soporte` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_responder_consulta_atlas.py:483: AssertionError |
| `tests/test_rut_cliente_v1.py::test_rut_cliente_es_su_propia_columna_al_final_backward_compatible` | NO_AMBIENTAL | REPRODUCIDO |  |  | tests\test_rut_cliente_v1.py:117: AssertionError |
| `tests/test_trazabilidad_ocr.py::test_traza_no_cambia_campos_finales_extraidos` | NO_AMBIENTAL | INTERMITENTE |  |  | tests\test_trazabilidad_ocr.py:266: AssertionError |
| `tests/test_trazabilidad_ocr.py::test_traza_no_dispara_lectura_de_bloques_solo_por_auditoria` | NO_AMBIENTAL | REPRODUCIDO |  |  | C:\Users\corte\AppData\Local\Programs\Python\Python312\Lib\unittest\mock.py:910: AssertionError |
