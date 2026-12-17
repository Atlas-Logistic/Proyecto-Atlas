#!/bin/bash
# uso: consultar.sh <salida.txt>  -- SOLO LECTURA (SELECT). El hash nunca se imprime: solo sha256[:16].
D=/c/Atlas/pruebas/p027-cuenta-mobile-20261217
W=/c/Atlas/Atlas-Mobile-Cloud/node_modules/.bin/wrangler
cd $D
SQL=$(grep -v '^--' $D/estado.sql | tr '\n' ' ')
echo "$SQL" | grep -q -i -E '\b(update|insert|delete|drop|alter|create|replace)\b' && { echo "ABORTO: sentencia no SELECT"; exit 2; }
timeout 120 "$W" d1 execute atlas-mobile-recepcion-prueba --remote --json --command "$SQL" > "$1.raw.json" 2>"$1.err"
python -I -c "
import json,sys,hashlib
t=open(sys.argv[1],encoding='utf-8').read()
d=json.loads(t[t.index('['):])
for r in d:
  for x in r['results']:
    if x.get('k')=='hash':
      print({'k':'hash_huella','usuario_id':x['usuario_id'],'sha256_16':hashlib.sha256(x['h'].encode()).hexdigest()[:16]}); continue
    print(x)
" "$1.raw.json" | tee "$1"
rm -f "$1.raw.json"; cat "$1.err" | grep -v -i '^npm\|update available' | tail -3; rm -f "$1.err"
