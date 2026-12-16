# Accesos bloqueados por el arnés P-023 (suite completa, *suite3*)

Fuente: registro JSONL de la corrida definitiva. Cada bloqueo hizo fallar la operación con `PermissionError("P-023 …")`; la prueba pudo fallar o caer a su respaldo.

| Tipo | Intentos |
|---|---:|
| ARCHIVO | 15 |
| INSTALACION | 5 |
| RED | 257 |

## Red por destino

| Destino | Intentos |
|---|---:|
| `nominatim.openstreetmap.org` | 249 |
| `github.com` | 3 |
| `atlas-p023.invalid` | 2 |
| `cloud.test` | 1 |
| `192.0.2.1` | 1 |
| `registro-p023.invalid` | 1 |

## Archivos bloqueados

| Evento | Ruta | Veces |
|---|---|---:|
| `open` | `g:\mi unidad\atlas\operacion\actual\estado_operacion.json` | 2 |
| `_winapi.CopyFile2` | `g:\mi unidad\atlas\operacion\actual\analisis_completo_guias.csv` | 2 |
| `_winapi.CopyFile2` | `c:\users\corte\appdata\local\atlas\escritor_operativo_id.txt` | 2 |
| `shutil.copyfile` | `c:\users\corte\appdata\local\atlas\escritor_operativo_id.txt` | 2 |
| `open` | `g:\mi unidad\atlas\operacion\actual\analisis_completo_guias.csv` | 2 |
| `open` | `c:\t\apt\20261216-161044-4336\bt\test_pytest_aisla_coleccion_fa0\usuario_real_simulado\appdata\local\atlas\desktop_operacion.json` | 1 |
| `open` | `c:\users\corte\appdata\local\atlas\escritor_operativo_relevo.json` | 1 |
| `os.listdir` | `c:\users\corte\appdata\local\atlas` | 1 |
| `open` | `c:\users\corte\appdata\local\atlas\x.json` | 1 |
| `open` | `c:\users\corte\appdata\local\atlas\escritor_operativo_id.txt` | 1 |

## ARCHIVO por prueba

| Prueba | Intentos |
|---|---:|
| `tests/test_p023_aislamiento_entorno.py::test_copia_desde_ruta_protegida_bloqueada_tambien_con_copyfile2` | 3 |
| `tests/test_p023_aislamiento_entorno.py::test_lectura_del_perfil_real_bloqueada_en_proceso` | 2 |
| `tests/test_p023_aislamiento_entorno.py::test_hijo_bloquea_perfil_real_red_e_instalacion` | 2 |
| `(fuera de prueba: recolección o cierre)` | 1 |
| `test_perfil.py::test_rutas_absolutas_no_pueden_tocar_configuracion_heredada` | 1 |
| `tests/test_origen_v3_categoria_sin_candidato.py::test_regresion_real_lote_2_convergen_a_aza_colina_sin_preguntar` | 1 |
| `tests/test_p023_aislamiento_entorno.py::test_ruta_larga_con_prefijo_tambien_se_bloquea` | 1 |
| `tests/test_p023_aislamiento_entorno.py::test_drive_bloqueado_en_proceso` | 1 |
| `tests/test_r2_3_origen_eliminacion_categoria.py::test_regresion_real_464479_y_464170_quedaron_resueltos_a_aza_colina` | 1 |
| `tests/test_r2_coherencia_revision_accionable.py::test_regresion_real_lote_post_limpieza_genera_las_decisiones_esperadas` | 1 |
| `tests/test_r2_coherencia_revision_accionable.py::test_regresion_real_viaje_170_493_pendientes_tecnicos_479_511_confirmados` | 1 |

## INSTALACION por prueba

| Prueba | Intentos |
|---|---:|
| `tests/test_p023_aislamiento_entorno.py::test_instalacion_bloqueada_en_proceso` | 2 |
| `tests/test_expediente_digital_desktop.py::test_escritor_custodia_el_original` | 1 |
| `tests/test_mobile_guias_v1.py::test_e2e_http_real_con_procesamiento_automatico_y_reintento_sin_duplicar` | 1 |
| `tests/test_p023_aislamiento_entorno.py::test_hijo_bloquea_perfil_real_red_e_instalacion` | 1 |

## RED por prueba

| Prueba | Intentos |
|---|---:|
| `tests/test_parches_territoriales_catalogo.py::test_parche_1_la_comuna_del_destino_confirmado_viaja_al_calculo` | 21 |
| `tests/test_blindaje_historial_cliente_origen.py::test_a_trece_de_trece_colina_sin_contradiccion_resuelve_colina` | 14 |
| `tests/test_blindaje_historial_cliente_origen.py::test_c_regla_documental_actual_gana_al_historial_de_cliente` | 14 |
| `tests/test_blindaje_historial_cliente_origen.py::test_f_historial_nunca_reinvestiga_un_origen_ya_confirmado_distinto` | 14 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_destino_confirmado_con_coordenadas_calcula_ruta_directo_sin_geocodificar` | 14 |
| `tests/test_blindaje_historial_cliente_origen.py::test_b_historial_en_desacuerdo_se_abstiene` | 13 |
| `tests/test_blindaje_historial_cliente_origen.py::test_d_evidencia_gps_propia_real_gana_al_historial_de_cliente` | 13 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_dos_destinos_confirmados_coinciden_se_abstiene` | 13 |
| `tests/test_parches_territoriales_catalogo.py::test_parche_2_coordenadas_fuera_de_su_comuna_no_se_usan` | 10 |
| `tests/test_parches_territoriales_catalogo.py::test_parche_2_coordenadas_coherentes_se_siguen_usando` | 10 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_no_geocodifica_de_nuevo_cuando_ya_tiene_coordenadas_confirmadas` | 7 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_respeta_guias_objetivo` | 6 |
| `tests/test_r2_4_coherencia_ruta_reactiva.py::test_routing_falla_permanece_pendiente_nunca_ok` | 6 |
| `tests/test_r2_4_coherencia_ruta_reactiva.py::test_recuperacion_posterior_confirma_automaticamente` | 6 |
| `tests/test_r2_5_propagacion_verdad_operacional.py::test_A_destino_cambia_y_geocodificacion_falla_invalida_km_tiempo_de_inmediato` | 6 |
| `tests/test_capability_suite_origen.py::test_m_no_genera_origen_no_confirmado_si_alguna_capacidad_puede_resolver` | 5 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_direccion_documental_distinta_a_la_confirmada_marca_contradiccion_nunca_la_oculta` | 5 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_contradiccion_produce_decision_accionable_nunca_queda_atrapada` | 5 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_contradiccion_es_idempotente_no_reescribe_en_cada_pasada` | 5 |
| `tests/test_plan_impacto_agrupado_v2.py::test_475523_obra_mas_destino_mismo_viaje_un_solo_cierre_motor` | 5 |
| `tests/test_plan_impacto_agrupado_v2.py::test_comuna_editable_preservada_destino_no_resuelto_no_aplicado_no_se_toca` | 5 |
| `tests/test_revalidar_ruta_sin_destino_r410.py::test_usa_proveedor_real_por_defecto_sin_lanzar_sin_credencial` | 5 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_destino_confirmado_sin_coordenadas_y_proveedor_sigue_sin_ubicarla_no_inventa_nada` | 4 |
| `tests/test_cierre_estados_no_terminales_origen.py::test_3_evidencia_automatica_posterior_resuelve_sin_preguntar` | 4 |
| `tests/test_resolucion_r19.py::test_registrar_direccion_con_evidencia_externa_queda_trazable` | 4 |
| `tests/test_capability_suite_origen.py::test_j_material_desconocido_con_historial_de_cliente_unanime_resuelve` | 3 |
| `tests/test_cierre_precedencia_origen_categoria_gps.py::test_5_regla_documental_no_es_reemplazada_por_patron_de_vecinos_debil` | 3 |
| `tests/test_capability_suite_origen.py::test_f_deteccion_real_fuera_de_geocerca_nunca_se_pisa_por_historial` | 2 |
| `tests/test_capability_suite_origen.py::test_g_documento_hermano_del_mismo_transporte_ya_resuelto` | 2 |
| `tests/test_capability_suite_origen.py::test_n_idempotencia` | 2 |
| `tests/test_cierre_convergencia_destinos_catalogo.py::test_destino_confirmado_sin_coordenadas_reintenta_geocodificar_direccion_canonica` | 2 |
| `tests/test_cierre_precedencia_origen_categoria_gps.py::test_6_no_reaparecen_revisiones_espurias_tras_resolver_por_categoria` | 2 |
| `tests/test_p023_aislamiento_entorno.py::test_red_externa_bloqueada_y_bucle_local_permitido` | 2 |
| `tests/test_alineacion_orquestadores_origen.py::test_ambos_entrypoints_resuelven_el_mismo_origen` | 1 |
| `tests/test_blindaje_historial_cliente_origen.py::test_e_historial_insuficiente_se_abstiene` | 1 |
| `tests/test_capability_suite_origen.py::test_a_barras_hormigon_resuelve_colina` | 1 |
| `tests/test_capability_suite_origen.py::test_b_angulos_resuelve_renca` | 1 |
| `tests/test_capability_suite_origen.py::test_d_gps_conflictivo_real_con_regla_documental_resuelve` | 1 |
| `tests/test_capability_suite_origen.py::test_e_gps_empate_en_cero_con_regla_documental_resuelve` | 1 |
| `tests/test_capability_suite_origen.py::test_g_transporte_no_encontrado_nunca_hace_hermanas` | 1 |
| `tests/test_capability_suite_origen.py::test_h_correlatividad_de_guias_nunca_se_usa_como_evidencia_de_origen` | 1 |
| `tests/test_capability_suite_origen.py::test_i_conflicto_gps_propio_prevalece_sobre_hermano_de_transporte` | 1 |
| `tests/test_capability_suite_origen.py::test_l_origen_ya_confirmado_no_se_reinvestiga` | 1 |
| `tests/test_capability_suite_origen.py::test_o_viaje_ajeno_intacto` | 1 |
| `tests/test_cierre_precedencia_origen_categoria_gps.py::test_1_barras_hormigon_con_gps_0_0_resuelve_colina_automatico` | 1 |
| `tests/test_cierre_precedencia_origen_categoria_gps.py::test_2_barras_hormigon_con_gps_conflictivo_real_resuelve_antes_de_preguntar` | 1 |
| `tests/test_cierre_precedencia_origen_categoria_gps.py::test_3_angulos_resuelve_renca` | 1 |
| `tests/test_confirmacion_d2_reevaluacion_ambiguedad.py::test_multiples_ubicaciones_dispersas_se_corrige_a_coordenada_no_confirmada_tras_confirmacion` | 1 |
| `tests/test_confirmacion_d2_reevaluacion_ambiguedad.py::test_multiples_ubicaciones_dispersas_sin_confirmacion_se_mantiene_estable` | 1 |
| `tests/test_destino_no_resuelto_r6.py::test_registrar_direccion_sigue_ambigua_no_inventa_una_ruta_pero_si_aprende_la_direccion` | 1 |
| `tests/test_lease_multiequipo.py::test_manual_y_pull_nunca_escriben_a_la_vez` | 1 |
| `tests/test_mobile_guias_v1.py::test_e2e_http_real_con_procesamiento_automatico_y_reintento_sin_duplicar` | 1 |
| `tests/test_ocr_provider.py::test_paddleocr_provider_no_disponible_si_runtime_no_se_pudo_preparar` | 1 |
| `tests/test_ocr_provider.py::test_paddleocr_provider_no_disponible_si_python_del_runtime_no_existe` | 1 |
| `tests/test_p023_aislamiento_entorno.py::test_bloqueos_quedan_registrados_con_la_prueba` | 1 |
| `tests/test_p023_aislamiento_entorno.py::test_hijo_bloquea_perfil_real_red_e_instalacion` | 1 |
| `tests/test_resolucion_r16.py::test_revalidacion_retroactiva_construye_proveedor_restringido_a_chile` | 1 |
| `tests/test_resolucion_r19.py::test_geocodificacion_fuera_de_chile_se_reintenta_y_refresca` | 1 |
