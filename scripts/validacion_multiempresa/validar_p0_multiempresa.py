"""P0 con varias empresas: MBT con raíz publicada + raíz de trabajo y Andes COEXISTIENDO (09/12/2026).

Reproduce el conflicto RAIZ_DE_OTRA_EMPRESA (Atlas_empresas junto a la raíz
publicada de MBT, identidad activa, raíz de trabajo P0) y valida su corrección
sin apartar Atlas_empresas:

- inicio de sesión (MBT en P0 y Andes);
- verificación de custodia (ambas);
- alta de chofer con asignación de vehículos desde el Desktop EMPAQUETADO (MBT, P0);
- publicación (la publicada recibe lo confirmado) y PULL de ambas empresas con un envío Mobile real de cada una;
- rechazo de acceso cruzado entre empresas (raíz publicada y de trabajo, en ambos sentidos).

    python scripts/validacion_multiempresa/validar_p0_multiempresa.py <mundo> <checkout cloud> <checkout desktop> <carpeta del exe>

Mundo sintético, Worker real en proceso (D1/R2 locales, TLS local). Nunca toca
G:, el LOCALAPPDATA real ni Cloudflare. Escribe <mundo>/../evidencia/validacion_p0_multiempresa.json.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validar_alta_chofer_desktop as base  # noqa: E402  (mundo con vehículos; extrae <exe> de sys.argv)

va, vi, vc = base.va, base.vi, base.vc
registrar = vi.registrar
TRABAJO = va.MUNDO / "trabajo" / "Atlas"
RUT = base.RUT_NUEVO_MBT
OPERACIONALES = ("catalogos_privados/choferes.json", "catalogos_privados/vehiculos.json",
                 "operacion/actual/acciones_operacionales.json")
ENVIO_MBT, ENVIO_ANDES = "guia-p0-mbt-1", "guia-p0-andes-1"


def huellas(raiz: Path, rutas=OPERACIONALES) -> dict[str, str | None]:
    return {r: vc.huella_archivo(raiz / r) for r in rutas}


def arbol(raiz: Path) -> dict[str, str]:
    return va.inventario(raiz)


def ultimo_json(texto: str) -> dict:
    for linea in reversed(texto.strip().splitlines()):
        try:
            return json.loads(linea)
        except ValueError:
            continue
    inicio = texto.find("{")
    try:
        return json.loads(texto[inicio:]) if inicio >= 0 else {}
    except ValueError:
        return {}


def entorno(empresa: str) -> dict:
    env = va.env_mbt() if empresa == "mbt" else va.env_empresa(va.ANDES_ID, va.ANDES)
    env["ATLAS_CLOUD_MOBILE_URL"] = vi.W.url
    return env


def motor(empresa: str, *args: str) -> subprocess.CompletedProcess:
    return va.correr([va.PY, "-B", *args], entorno(empresa))


def usuario_mobile(usuario: str, chofer: str, nombre: str, clave: str) -> None:
    """Cuenta Mobile sintética de MBT en la D1 local (POST /__prueba/d1, mismo hash que el servidor de prueba)."""
    sal = os.urandom(16)
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    hash_ = f"pbkdf2_sha256$200000${b64(sal)}${b64(hashlib.pbkdf2_hmac('sha256', clave.encode(), sal, 200000, 32))}"
    s, b = vi.W.json("POST", "/__prueba/d1", cuerpo={
        "sql": "INSERT INTO mobile_usuarios_cloud (usuario_id, empresa_id, chofer_id, nombre_usuario, nombre_chofer, password_hash, "
               "activo, creado_en) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
        "params": [f"u-{usuario}", va.CLOUD_MBT, chofer, usuario, nombre, hash_, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())]})
    if s != 200:
        raise RuntimeError(f"no se pudo sembrar la cuenta Mobile: {s} {b}")


def enviar(usuario: str, clave: str, envio_id: str, marcador: str) -> tuple[int, int]:
    com = f"GUIA SINTETICA {marcador}".encode()
    jpeg = (b"\xff\xd8\xff\xfe" + (len(com) + 2).to_bytes(2, "big") + com + bytes.fromhex("ffdb004300") + bytes(range(1, 65))
            + bytes.fromhex("ffc0000b080001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffda0008010100003f00d2cf20ffd9"))
    s, b = vi.W.json("POST", "/api/mobile/login", cuerpo={"usuario": usuario, "password": clave})
    limite = "----atlas" + uuid.uuid4().hex
    campos = {"envio_id": envio_id, "observacion": f"obs {marcador}", "planta_origen_informada": "AZA_COLINA",
              "capturado_en": "2026-12-09T10:00:00Z"}
    cuerpo = b"".join([f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in campos.items()]
                      + [f'--{limite}\r\nContent-Disposition: form-data; name="imagen"; filename="g.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode()
                         + jpeg + b"\r\n", f"--{limite}--\r\n".encode()])
    s2, _ = vi.W.pedir("POST", "/api/mobile/envios", b.get("token") if isinstance(b, dict) else None, cuerpo,
                       f"multipart/form-data; boundary={limite}")
    return s, s2


def pull(empresa: str, raiz: Path, consumidor: str) -> tuple[int, dict, str]:
    r = motor(empresa, str(va.MOTOR / "sincronizar_mobile_cloud.py"), "--raiz-atlas", str(raiz), "--sin-procesar",
              "--base-url", vi.W.url, "--consumidor", consumidor)
    return r.returncode, ultimo_json(r.stdout), (r.stdout + r.stderr)[-1500:]


def rechazado(r: subprocess.CompletedProcess) -> bool:
    texto = r.stdout + r.stderr
    return r.returncode != 0 and any(c in texto for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS"))


def main() -> int:
    va.EVIDENCIA.mkdir(parents=True, exist_ok=True)
    antes_reales = vc.reales()
    vi.preparar()
    evidencia_desktop = va.EVIDENCIA / "validacion_p0_multiempresa_empaquetado.json"
    try:
        sa = vi.fase_plataforma()
        s = vi.fase_arranque(sa)
        # MBT en P0 (como CASA) y Andes coexistiendo: Atlas_empresas queda junto a la raíz publicada de MBT.
        r = va.correr([va.PY, "-B", "-m", "atlas_core.estado_confirmado", "--raiz-atlas", str(TRABAJO),
                       "--preparar-raiz-trabajo", str(va.MBT)], entorno("mbt"))
        registrar("mundo", "MBT en P0 (raiz_publicada.json) con Andes coexistiendo: Atlas_empresas presente junto a la publicada",
                  r.returncode == 0 and (va.LOCAL / "Atlas" / "raiz_publicada.json").is_file()
                  and (va.DRIVE / "Atlas_empresas" / va.ANDES_ID).is_dir() and (TRABAJO / "catalogos_privados").is_dir(),
                  (r.stdout[-300:], r.stderr[-300:]))

        # 1. Inicio de sesión.
        rc_m, r_m = vi.ua("mbt", "iniciar-sesion", "--usuario", "mbt.admin", clave=base.CLAVE["mbt.admin"])
        rc_a, r_a = vi.ua("andes", "iniciar-sesion", "--usuario", "andes.admin", clave=base.CLAVE["andes.admin"])
        rc_q, r_q = vi.ua("mbt", "quien-soy", sesion=r_m.get("sesion"))
        registrar("sesion", "inicio de sesión de mbt.admin (MBT en P0) y de andes.admin (Andes); quien-soy en MBT",
                  rc_m == 0 and rc_a == 0 and rc_q == 0 and r_q.get("usuario") == "mbt.admin", (r_m.get("codigo"), r_a.get("codigo"), r_q))

        # 2. Custodia.
        c_m0, c_a0 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "verificación de custodia de MBT en P0 (raíz de trabajo) y de Andes: distintos 0",
                  c_m0.get("distintos") == 0 and c_a0.get("distintos") == 0, {"mbt": c_m0, "andes": c_a0})

        # 3. Alta de chofer con vehículos desde el Desktop empaquetado (MBT, P0).
        antes_pub, antes_trab = huellas(va.MBT), huellas(TRABAJO)
        andes_antes = arbol(va.ANDES)
        choferes_antes = base.leer(va.MBT / "catalogos_privados" / "choferes.json")
        cfg = {"exe": str(base.EXE_DIR / "Atlas Viajes.exe"), "mundo": str(va.MUNDO), "motor": str(va.MOTOR), "python": va.PY,
               "worker": vi.W.url, "cert": str(va.MUNDO / "tls" / "cert.pem"), "evidencia": str(evidencia_desktop),
               "cloud": {"mbt": va.CLOUD_MBT, "andes": va.ANDES_CLOUD}, "modo": "p0", "trabajo": str(TRABAJO),
               "tokens": {"mbt": va.TOKEN_MBT, "andes": json.loads(va.CREDENCIALES.read_text(encoding="utf-8"))[
                   f"ATLAS_CLOUD_MOTOR_TOKEN__{va.ANDES_ID.upper().replace('-', '_')}"]},
               "claves": {k: base.CLAVE[k] for k in ("mbt.admin", "andes.admin", "andes.sup")}}
        script = va.DESKTOP / "scripts" / "validacion_alta_chofer" / "validar_empaquetado.js"
        # El arnés JS reescribe la configuración de equipo de Andes sin `modo_escritor`; la del alta
        # (lease_cloud) se restituye después para que el PULL de Andes use su autorización real.
        config_andes = va.LOCAL / "Atlas" / "empresas" / va.ANDES_ID / "desktop_operacion.json"
        config_andes_bytes = config_andes.read_bytes()
        with open(va.EVIDENCIA / "validacion_p0_multiempresa_empaquetado.log", "w", encoding="utf-8") as salida:
            p = subprocess.run(["node", str(script)], env={**os.environ, "ALTA_CONFIG": json.dumps(cfg)},
                               stdout=salida, stderr=subprocess.STDOUT, timeout=1800, cwd=va.DESKTOP)
        config_andes.write_bytes(config_andes_bytes)
        desk = json.loads(evidencia_desktop.read_text(encoding="utf-8")) if evidencia_desktop.exists() else {}
        for paso in desk.get("evidencia", []):
            registrar("desktop", paso["paso"], True, {k: v for k, v in paso.items() if k != "paso"})
        registrar("desktop", "alta con TRAC11/RAMP22 desde el Desktop empaquetado en MBT P0 con Andes presente",
                  p.returncode == 0 and desk.get("ok") is True, desk.get("error", "")[-1500:])
        trab = base.leer(TRABAJO / "catalogos_privados" / "choferes.json")
        asoc = base.asociaciones(TRABAJO)
        registrar("alta", "raíz de trabajo: chofer nuevo, TRAC11/RAMP22 asociados por mbt:mbt.admin, auditoría y ficha",
                  trab == {**choferes_antes, RUT: {"nombre": "PEDRO NUEVO ROJAS", "activo": True}}
                  and asoc["TRAC11"] == [(RUT, "mbt:mbt.admin")] and asoc["RAMP22"] == [(RUT, "mbt:mbt.admin")]
                  and sorted(base.auditoria_acciones(TRABAJO)) == sorted([("CHOFER_ASIGNAR_VEHICULO", "mbt:mbt.admin", ["TRAC11"]),
                                                                         ("CHOFER_ASIGNAR_VEHICULO", "mbt:mbt.admin", ["RAMP22"])])
                  and RUT in base.fichas(TRABAJO), {"choferes": sorted(trab), "asociaciones": asoc})

        # 4. Publicación.
        despues_pub, despues_trab = huellas(va.MBT), huellas(TRABAJO)
        registrar("publicacion", "la publicada recibió exactamente lo confirmado (idéntica a la de trabajo) y la ficha",
                  all(despues_trab[k] != antes_trab[k] for k in OPERACIONALES) and despues_pub == despues_trab
                  and RUT in base.fichas(va.MBT), {"antes": antes_pub, "publicada": despues_pub, "trabajo": despues_trab})
        registrar("aislamiento", "el alta de MBT no tocó nada de Andes", arbol(va.ANDES) == andes_antes)

        # 5. PULL de ambas empresas, cada una con un envío Mobile real.
        usuario_mobile("mbt.luis", "123456785", "LUIS MBTMARCA REYES", "clave-mbt-1")
        e_m = enviar("mbt.luis", "clave-mbt-1", ENVIO_MBT, "MBTMARCA")
        e_a = enviar("andes.luis", va.CLAVES["andes.luis"], ENVIO_ANDES, "ANDESMARCA")
        registrar("pull", "un envío Mobile de cada empresa aceptado por Cloud", e_m == (200, 200) and e_a == (200, 200), (e_m, e_a))
        cod_m, res_m, sal_m = pull("mbt", va.MBT, "pc-casa-sintetico")
        envio_m = Path("operacion") / "mobile" / "envios" / ENVIO_MBT
        registrar("pull", "PULL de MBT (recibe la raíz publicada, como la tarea de CASA): código 0, envío aterrizado en la de trabajo",
                  cod_m == 0 and (TRABAJO / envio_m).is_dir() and not (va.ANDES / envio_m).exists(), sal_m)
        registrar("publicacion", "tras el PULL, la publicada recibió el envío de MBT confirmado",
                  (va.MBT / envio_m / "envio.json").is_file()
                  and vc.huella_archivo(va.MBT / envio_m / "envio.json") == vc.huella_archivo(TRABAJO / envio_m / "envio.json"),
                  sorted(str(x.relative_to(va.MBT)) for x in (va.MBT / envio_m).rglob("*")) if (va.MBT / envio_m).is_dir() else "ausente")
        cod_a, res_a, sal_a = pull("andes", va.ANDES, "pc-andes-sintetico")
        envio_a = Path("operacion") / "mobile" / "envios" / ENVIO_ANDES
        registrar("pull", "PULL de Andes: código 0, sólo su envío en su raíz; nada en las raíces de MBT",
                  cod_a == 0 and (va.ANDES / envio_a).is_dir() and not (TRABAJO / envio_a).exists() and not (va.MBT / envio_a).exists()
                  and not (va.ANDES / envio_m).exists(), sal_a)
        c_m1, c_a1 = base.custodia("mbt", va.MBT), base.custodia("andes", va.ANDES)
        registrar("custodia", "custodia tras alta y PULL: MBT y Andes con distintos 0 y versión nueva",
                  c_m1.get("distintos") == 0 and c_a1.get("distintos") == 0
                  and (c_m1.get("version") or 0) > (c_m0.get("version") or 0) and (c_a1.get("version") or 0) > (c_a0.get("version") or 0),
                  {"mbt": c_m1, "andes": c_a1})

        # 6. Acceso cruzado.
        mbt_pub, mbt_trab, andes_raiz = arbol(va.MBT), arbol(TRABAJO), arbol(va.ANDES)
        cruces = {
            "andes→mbt trabajo (custodia)": motor("andes", "-m", "atlas_core.estado_confirmado", "--verificar", "--raiz-atlas", str(TRABAJO)),
            "andes→mbt publicada (custodia)": motor("andes", "-m", "atlas_core.estado_confirmado", "--verificar", "--raiz-atlas", str(va.MBT)),
            "andes→mbt trabajo (PULL)": motor("andes", str(va.MOTOR / "sincronizar_mobile_cloud.py"), "--raiz-atlas", str(TRABAJO),
                                             "--sin-procesar", "--base-url", vi.W.url, "--consumidor", "pc-andes-sintetico"),
            "mbt→andes (custodia)": motor("mbt", "-m", "atlas_core.estado_confirmado", "--verificar", "--raiz-atlas", str(va.ANDES)),
            "mbt→andes (PULL)": motor("mbt", str(va.MOTOR / "sincronizar_mobile_cloud.py"), "--raiz-atlas", str(va.ANDES),
                                     "--sin-procesar", "--base-url", vi.W.url, "--consumidor", "pc-casa-sintetico"),
        }
        registrar("cruce", "acceso cruzado rechazado en ambos sentidos (raíz publicada y de trabajo; custodia y PULL)",
                  all(rechazado(x) for x in cruces.values()),
                  {k: (x.returncode, next((c for c in ("RAIZ_DE_OTRA_EMPRESA", "ACCESO_ENTRE_EMPRESAS") if c in x.stdout + x.stderr), "")
                       or (x.stdout + x.stderr)[-300:]) for k, x in cruces.items()})
        registrar("cruce", "los intentos cruzados no cambiaron nada en ninguna raíz",
                  arbol(va.MBT) == mbt_pub and arbol(TRABAJO) == mbt_trab and arbol(va.ANDES) == andes_raiz)
        sobrantes = sorted(str(x.relative_to(va.MBT)) for x in va.MBT.rglob("*")
                           if x.is_file() and (x.name.startswith(".atlas_lock_") or x.suffix == ".tmp"))
        registrar("publicacion", "sin locks ni temporales en la raíz publicada", not sobrantes, sobrantes)
    finally:
        vi.W.cerrar()
    registrar("preservacion", "registros y Desktop REALES (G:, asar instalado) idénticos antes y después (sólo lectura)",
              vc.reales() == antes_reales, {k: (v or "")[:12] for k, v in antes_reales.items()})
    fallas = [x for x in vi.resultados if not x["ok"]]
    git = lambda d: subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    estado = lambda d: subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=d).stdout.strip()  # noqa: E731
    (va.EVIDENCIA / "validacion_p0_multiempresa.json").write_text(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "motor": git(va.MOTOR), "motor_sin_commit": estado(va.MOTOR),
        "cloud": git(va.CLOUD), "desktop": git(va.DESKTOP), "desktop_sin_commit": estado(va.DESKTOP),
        "asar_candidato": vc.huella_archivo(base.EXE_DIR / "resources" / "app.asar"),
        "total": len(vi.resultados), "fallas": len(fallas), "resultados": vi.resultados}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    print(f"\n{len(vi.resultados) - len(fallas)}/{len(vi.resultados)} OK")
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
