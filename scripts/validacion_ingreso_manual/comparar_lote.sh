#!/bin/bash
# Uso: comparar_lote.sh <ronda> <orden: base-nuevo|nuevo-base> <guia>...
# Por guía: dos copias frescas idénticas, un ingreso con cada Motor, comparación
# de resultados (comparar_resultados.py) y retiro de las copias.
# Ajustar P (carpeta de la prueba: motor/, motor_base/, raiz_base/, local_base/, imagenes/, scripts/) y PY.
P=${P:-/c/Atlas/pruebas/p0-ingreso-manual-20261214}; PY=${PY:-/c/Atlas/Proyecto-Atlas/.venv/Scripts/python.exe}
W=$(cygpath -w "$P")
ronda=$1; orden=$2; shift 2
versiones="base nuevo"; [ "$orden" = nuevo-base ] && versiones="nuevo base"
for g in "$@"; do
  for v in $versiones; do
    m=$P/motor; [ $v = base ] && m=$P/motor_base
    d="$W\\corridas\\${ronda}_${v}_$g"
    $PY $P/scripts/preparar.py "$W\\raiz_base" "$W\\local_base" "$d" $g > /dev/null || { echo "PREP FALLO $v $g"; continue; }
    PYTHONHASHSEED=0 env -u ATLAS_CLOUD_MOTOR_TOKEN -u ATLAS_CLOUD_MOTOR_URL $PY $P/scripts/medir.py "$m" "$d" "$P/evidencia/mediciones" "${ronda}_${v}_$g" "$P/imagenes/$g.jpeg" > "$P/evidencia/${ronda}_${v}_$g.log" 2>&1
    echo "$v $g $(tail -n1 $P/evidencia/${ronda}_${v}_$g.log | cut -c1-140)"
  done
  $PY $P/scripts/comparar_resultados.py "$P/corridas/${ronda}_base_$g" "$P/corridas/${ronda}_nuevo_$g" $g > "$P/evidencia/${ronda}_comparacion_$g.txt" 2>&1
  echo "comparacion $g $(tail -n1 $P/evidencia/${ronda}_comparacion_$g.txt)"
  rm -rf "$P/corridas/${ronda}_base_$g" "$P/corridas/${ronda}_nuevo_$g"
done
echo FIN
