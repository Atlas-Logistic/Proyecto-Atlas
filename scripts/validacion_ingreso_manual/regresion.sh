#!/bin/bash
# Uso: regresion.sh <motor> <etiqueta>
P=${P:-/c/Atlas/pruebas/p0-ingreso-manual-20261214}; m=$1; e=$2
mkdir -p "$LOCALAPPDATA/Temp/p0im/raiz_vacia"
cd "$m" && ATLAS_DATA_DIR="$LOCALAPPDATA/Temp/p0im/raiz_vacia" PYTHONHASHSEED=0 env -u ATLAS_CLOUD_MOTOR_TOKEN -u ATLAS_CLOUD_MOTOR_URL -u OPENROUTESERVICE_API_KEY \
  .venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider -o console_output_style=classic \
  --basetemp "$LOCALAPPDATA/Temp/p0im/reg_$e" \
  --ignore=tests/test_paddle_arranque_seguro.py --ignore=tests/test_paddle_runtime.py \
  --deselect "tests/test_mobile_guias_v1.py::test_e2e_http_real_con_procesamiento_automatico_y_reintento_sin_duplicar" \
  --deselect "tests/test_expediente_digital_desktop.py::test_escritor_custodia_el_original" \
  > "$P/evidencia/regresion_$e.txt" 2>&1
echo "FIN $e $(tail -n1 $P/evidencia/regresion_$e.txt)"
