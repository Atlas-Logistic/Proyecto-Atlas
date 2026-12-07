"""Sustituto de `wrangler login` y `wrangler secret list|put CLOUD_MOTOR_TOKENS_JSON`
para validar_alta_guiada.py. Nunca contacta Cloudflare.

    python secreto_prueba.py list            -> JSON [{"name": ..., "type": "secret_text"}]
    python secreto_prueba.py put  < valor    -> guarda el valor (lo lee servidor_secreto.mjs)
    python secreto_prueba.py login           -> "inicia sesión" (marca junto al secreto)

Entorno: PRUEBA_SECRETO (archivo con el valor del secreto) y PRUEBA_SECRETO_LOG (una
línea por llamada, sin el valor). PRUEBA_SECRETO_FALLA=list|put simula Cloudflare
rechazando por falta de sesión; un `login` posterior la resuelve.
"""
import json
import os
import sys
from pathlib import Path

accion = sys.argv[1]
secreto = Path(os.environ["PRUEBA_SECRETO"])
sesion = secreto.with_name("sesion_cloudflare_prueba")
with open(os.environ["PRUEBA_SECRETO_LOG"], "a", encoding="utf-8") as log:
    log.write(accion + "\n")
if accion == "login":
    sesion.write_text("ok", encoding="utf-8")
    print("Successfully logged in (simulado).")
    raise SystemExit(0)
if os.environ.get("PRUEBA_SECRETO_FALLA") == accion and not sesion.is_file():
    print("✘ [ERROR] Authentication error [code: 10000] (simulado)", file=sys.stderr)
    raise SystemExit(1)
if accion == "list":
    nombres = [{"name": "CLOUD_MOTOR_AUTH_SECRET", "type": "secret_text"}]
    if secreto.is_file():
        nombres.append({"name": "CLOUD_MOTOR_TOKENS_JSON", "type": "secret_text"})
    print(json.dumps(nombres))
elif accion == "put":
    valor = sys.stdin.read().strip()
    json.loads(valor)  # Cloudflare guarda cualquier texto; el Worker lo interpreta como JSON
    secreto.write_text(valor, encoding="utf-8")
    print("✨ Success! Uploaded secret CLOUD_MOTOR_TOKENS_JSON")
else:
    raise SystemExit(2)
