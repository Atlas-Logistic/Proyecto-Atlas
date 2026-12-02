"""Validación sobre una COPIA del estado real (P0 02/12, guía 488781).

Uso: python validar_488781_copia.py <raiz_copia> <token> <modo> <salida.json>
  modo = base       -> sólo comprueba el bloqueo y el reintento del mismo token
         cli        -> completar-publicacion previa + --aplicar (JAVIER)
         tarjeta    -> el flujo de la tarjeta: «si» en la conversación B1
                       revision-<decision> que conserva el token pendiente

Nunca usa credenciales ni el lease real: escritor simulado, sin
ATLAS_CLOUD_MOTOR_TOKEN/URL y sin red (proxy inválido)."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
from pathlib import Path


def main() -> int:
    raiz, token, modo, salida = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
    if any(k in os.environ for k in ("ATLAS_CLOUD_MOTOR_TOKEN", "ATLAS_CLOUD_MOTOR_URL")):
        print("ERROR: quite ATLAS_CLOUD_MOTOR_TOKEN/URL del entorno.")
        return 2
    if "AtlasTrabajo" in str(raiz) or str(raiz).upper().startswith("G:"):
        print("ERROR: sólo sobre copias.")
        return 2
    csv.field_size_limit(2**31 - 1)

    class EscritorSimulado:
        vigente = True

        def adquirir(self):
            return True

        def cerrar(self):
            pass

    from atlas_core.acciones_operacionales import CapaAccionesOperacionales, publicacion_documental_incompleta
    from atlas_core.b1_operador import OperadorB1
    actual = raiz / "operacion" / "actual"
    dataset = actual / "analisis_completo_guias.csv"

    def filas():
        with dataset.open(encoding="utf-8-sig", newline="") as f:
            return {r["archivo"]: r for r in csv.DictReader(f, delimiter=";")}

    def asientos():
        ledger = json.loads((actual / "decisiones_aplicadas.json").read_text(encoding="utf-8"))
        return [a for a in ledger["aplicaciones"] if a.get("decision_id") == f"ACCION_OPERACIONAL:{token}"]

    capa = CapaAccionesOperacionales(raiz, fabrica_escritor=lambda: EscritorSimulado())
    b1 = OperadorB1(raiz, usuario="JAVIER_DESKTOP", capa=capa)
    checks: list[tuple[str, bool]] = []
    informe: dict = {"modo": modo}

    def check(nombre, ok):
        checks.append((nombre, bool(ok)))
        print(("OK    " if ok else "FALLA ") + nombre)

    antes = filas()
    ajenas_antes = {k: v for k, v in antes.items() if v.get("numero_transporte") != "0000374183"}
    check("copia bloqueada por la marca", publicacion_documental_incompleta(raiz))
    consulta = b1.consultar("ficha de la guía 488781")
    informe["consulta_antes"] = consulta
    check("B1 lectura detenida antes", consulta.get("codigo") == "PUBLICACION_INCOMPLETA")
    check("un asiento antes", len(asientos()) == 1)

    if modo == "base":
        r = capa.ejecutar(token, actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")
        informe["reintento"] = r
        check("reintento rechazado (defecto reproducido)", r.get("codigo") == "PUBLICACION_INCOMPLETA")
    elif modo == "cli":
        previa = capa.completar_publicacion_asentada(token)
        informe["previa"] = previa
        check("previa verificable", previa.get("estado") == "COMPLECION_VERIFICABLE")
        check("previa no escribe", publicacion_documental_incompleta(raiz) and filas() == antes)
        r = capa.completar_publicacion_asentada(token, confirmado_por="JAVIER", aplicar=True)
        informe["aplicar"] = r
        check("compleción aplicada", r.get("estado") == "APLICADA" and r.get("recuperada_tras_corte"))
    elif modo == "tarjeta":
        conv = next(c for c, v in json.loads((actual / "b1_operador_conversaciones.json").read_text(encoding="utf-8"))
                    ["conversaciones"].items() if (v.get("pendiente") or {}).get("token") == token)
        informe["conversacion"] = conv
        r = b1.atender(conv, "si")
        informe["aplicar"] = r
        check("tarjeta: «si» completa la corrección", r.get("estado") in ("EJECUTADA", "APLICADA"))
    if modo != "base":
        despues = filas()
        objetivo = [v for v in despues.values() if v.get("numero_guia") == "488781"]
        check("peso 17510 en dataset", len(objetivo) == 1 and objetivo[0]["peso_kg"] == "17510")
        check("filas ajenas intactas",
              {k: v for k, v in despues.items() if v.get("numero_transporte") != "0000374183"} == ajenas_antes)
        check("un solo asiento", len(asientos()) == 1)
        check("marca cerrada", not publicacion_documental_incompleta(raiz))
        estado = json.loads((actual / "estado_operacion.json").read_text(encoding="utf-8"))
        viajes = raiz / estado["reporte_vigente"] / "viajes.csv"
        with viajes.open(encoding="utf-8-sig", newline="") as f:
            fila = [x for x in csv.DictReader(f, delimiter=";") if x.get("numero_transporte") == "0000374183"]
        informe["reporte"] = {"vigente": estado["reporte_vigente"], "fila": fila[0] if fila else None}
        check("reporte vigente publica 17510", bool(fila) and "17510" in json.dumps(fila[0], ensure_ascii=False))
        auditoria = [a for a in capa.auditoria() if a["token"] == token]
        check("auditada una vez con la confirmación original",
              len(auditoria) == 1 and auditoria[0]["confirmado_por"] == "JAVIER_DESKTOP")
        consulta = b1.consultar("ficha de la guía 488781")
        informe["consulta_despues"] = consulta
        check("B1 responde la ficha", consulta.get("codigo") != "PUBLICACION_INCOMPLETA"
              and "17510" in json.dumps(consulta, ensure_ascii=False))
        r2 = capa.ejecutar(token, actor="B1", origen="B1", confirmado_por="JAVIER_DESKTOP")
        check("reintento idempotente", r2.get("idempotente") is True)
    informe["checks"] = checks
    salida.write_text(json.dumps(informe, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    ok = sum(1 for _n, v in checks if v)
    print(f"{ok}/{len(checks)}")
    return 0 if ok == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
