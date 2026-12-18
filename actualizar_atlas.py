"""Actualización automática de Atlas (P0.5).

Al iniciar Atlas (scripts/iniciar_atlas.ps1, antes de abrir Desktop):

    python -B actualizar_atlas.py

compara Motor y Desktop instalados con la versión publicada en la custodia
Cloud de la empresa y, si difiere, actualiza con respaldo y vuelta atrás
automática (ver atlas_core/actualizacion_atlas.py). Termina con código 0 si
Desktop puede abrirse con lo instalado y con 2 (ARRANQUE_BLOQUEADO) si no debe:
transacción o recuperación pendiente, kit de instalación sin cerrar
(LOCALAPPDATA\\Atlas\\actualizacion_*.json) o par instalado distinto del sellado.

Kit de instalación, tras instalar un par certificado (sella Motor + Desktop):

    python actualizar_atlas.py --sellar-instalacion <manifiesto.json> --sha256 SHA --desktop-recursos <resources>

Validar sin publicar ni instalar (añadir --manifiesto-drive ID para cotejar la copia remota):

    python actualizar_atlas.py --validar-distribucion --version P0-20261216-A9A0342E

Publicar una versión (bajo lease, desde un equipo con la custodia alineada):

    python actualizar_atlas.py --publicar --version <version> --rama <rama> --commit <sha>
        --manifiesto-drive ID --fecha AAAA-MM-DD --sha256 SHA [--desktop-recursos "<...>\\Atlas Viajes\\resources"] --nivel-minimo 1 --raiz-atlas <raiz>
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

MOTOR = Path(__file__).resolve().parent
# Antes de leer argumentos: al importar atlas_core, una --raiz-atlas que es
# la raíz publicada (Drive) pasa a la de trabajo (P0.6).
import atlas_core  # noqa: E402,F401


def _config() -> dict:
    from atlas_core.aislamiento_empresas import base_local
    try:
        return json.loads((base_local() / "desktop_operacion.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def _recursos_por_defecto() -> Path | None:
    ruta = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Atlas Viajes" / "resources"
    return ruta if (ruta / "app.asar").is_file() else None


def _ejecutable(args, recursos: Path | None) -> Path | None:
    """Atlas Viajes.exe junto a resources (instalación de electron-builder)."""
    if args.desktop_exe:
        return Path(args.desktop_exe)
    if recursos is None:
        return None
    candidato = Path(recursos).parent / args.proceso_desktop
    return candidato if candidato.is_file() else None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     allow_abbrev=False)
    parser.add_argument("--motor", default=str(MOTOR), help="Motor instalado (repositorio git)")
    parser.add_argument("--desktop-recursos", default=None, help="Carpeta resources de Atlas Viajes")
    parser.add_argument("--sin-desktop", action="store_true", help="No gestionar Desktop")
    parser.add_argument("--desktop-exe", default=None,
                        help="Ejecutable de Atlas Viajes para la prueba de arranque real (por defecto, junto a resources)")
    parser.add_argument("--raiz-atlas", default=None, help="Raíz operacional (turno local y lease)")
    parser.add_argument("--proceso-desktop", default="Atlas Viajes.exe")
    parser.add_argument("--estado", default=None, help="Carpeta de estado (por defecto LOCALAPPDATA\\Atlas\\actualizacion)")
    modo = parser.add_mutually_exclusive_group()
    modo.add_argument("--validar-distribucion", action="store_true")
    modo.add_argument("--retorno-autorizado", metavar="SHA256", help="Permiso local certificado de un solo uso")
    modo.add_argument("--publicar", action="store_true")
    modo.add_argument("--cerrar-distribucion", action="store_true")
    modo.add_argument("--sellar-instalacion", metavar="MANIFIESTO",
                      help="Kit: sella el par instalado contra el manifiesto certificado (con --sha256)")
    parser.add_argument("--manifiesto-drive")
    parser.add_argument("--fecha")
    parser.add_argument("--sha256")
    parser.add_argument("--version")
    parser.add_argument("--rama")
    parser.add_argument("--commit")
    parser.add_argument("--nivel-minimo", type=int)
    args = parser.parse_args(argv)

    publicacion = (args.rama, args.commit, args.nivel_minimo, args.fecha)
    if not args.publicar and any(x is not None for x in publicacion):
        parser.error("Los parámetros de publicación requieren --publicar")
    if args.manifiesto_drive is not None and not (args.validar_distribucion or args.publicar):
        parser.error("--manifiesto-drive requiere validación o publicación")
    if not (args.publicar or args.cerrar_distribucion or args.sellar_instalacion) and args.sha256 is not None:
        parser.error("--sha256 requiere publicación, cierre o sellado")
    if args.version is not None and not (args.validar_distribucion or args.publicar or args.cerrar_distribucion):
        parser.error("Indicar la operación de distribución")
    from atlas_core import actualizacion_atlas as aa
    if args.validar_distribucion:
        from atlas_core.distribucion import validar_candidato
        if not args.version or args.sin_desktop:
            parser.error("Validación exige --version e incluye Desktop")
        paquete = aa.empaquetar_desktop(Path(args.desktop_recursos)) if args.desktop_recursos else None
        print(json.dumps(validar_candidato(args.version, paquete, manifiesto_drive=args.manifiesto_drive)))
        return 0
    from atlas_core.aislamiento_empresas import base_local
    from atlas_core.escritor_operativo import URL_CLOUD_POR_DEFECTO, lease_desde_entorno

    if args.cerrar_distribucion:
        from atlas_core.distribucion import cerrar
        from atlas_core.estado_confirmado import ClienteEstado
        token = os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN", "").strip()
        if not (token and args.version and args.sha256):
            parser.error("Cierre exige token Cloud, --version y --sha256 del descriptor")
        cliente = ClienteEstado(os.environ.get("ATLAS_CLOUD_MOBILE_URL", "").strip() or URL_CLOUD_POR_DEFECTO, token, 30.0)
        print(json.dumps(cerrar(cliente, args.version, args.sha256)))
        return 0
    if args.publicar and (args.sin_desktop or not (args.manifiesto_drive and args.fecha and args.sha256)):
        parser.error("Publicación exige Desktop, --manifiesto-drive, --fecha y --sha256 del manifiesto")
    config = _config()
    from atlas_core.raiz_publicada import operativa
    raiz = args.raiz_atlas or (operativa(config["raiz"]) if config.get("raiz") else None)
    recursos = Path(args.desktop_recursos) if args.desktop_recursos and not args.sin_desktop else None

    if args.publicar:
        faltan = [n for n in ("version", "rama", "commit", "nivel_minimo") if getattr(args, n) is None]
        if faltan or not raiz:
            parser.error(f"--publicar exige --version, --rama, --commit, --nivel-minimo y --raiz-atlas ({faltan})")
        lease = lease_desde_entorno(raiz=raiz)
        if lease is None:
            parser.error("Falta ATLAS_CLOUD_MOTOR_TOKEN")
        paquete = aa.empaquetar_desktop(recursos) if recursos is not None else None
        with lease:
            resultado = aa.publicar_version(lease, version=args.version, rama=args.rama, commit=args.commit,
                                            motor=Path(args.motor), adquirir_lease=True,
                                            paquete_desktop=paquete, nivel_minimo=args.nivel_minimo,
                                            distribucion={"drive_id": args.manifiesto_drive, "fecha": args.fecha,
                                                          "sha256": args.sha256})
        print(json.dumps(resultado, ensure_ascii=False))
        return 0 if resultado["publicada"] else 1

    if recursos is None and not args.sin_desktop:
        recursos = _recursos_por_defecto()
    from atlas_core import control_actualizacion as control
    if args.sellar_instalacion:
        if recursos is None or not args.sha256:
            parser.error("--sellar-instalacion exige Desktop y --sha256 del manifiesto")
        sellador = aa.Actualizador(motor=Path(args.motor), recursos=recursos, cliente=None,
                                   estado=Path(args.estado) if args.estado else base_local() / "actualizacion")
        print(json.dumps(control.sellar(sellador, args.sellar_instalacion, args.sha256)))
        return 0
    token = os.environ.get("ATLAS_CLOUD_MOTOR_TOKEN", "").strip()
    from atlas_core.estado_confirmado import ClienteEstado
    cliente = ClienteEstado(os.environ.get("ATLAS_CLOUD_MOBILE_URL", "").strip() or URL_CLOUD_POR_DEFECTO,
                            token, 30.0) if token else None
    actualizador = aa.Actualizador(motor=Path(args.motor), recursos=recursos, cliente=cliente,
                                   estado=Path(args.estado) if args.estado else base_local() / "actualizacion",
                                   python=config.get("python") or sys.executable, raiz=Path(raiz) if raiz else None,
                                   proceso_desktop=args.proceso_desktop, desktop_exe=_ejecutable(args, recursos))
    try:
        # Antes que el actualizador: un kit a medias deja un par desconocido (no se abre Desktop).
        control.kits_cerrados(base_local())
        resultado = actualizador.actualizar(retorno_autorizado=args.retorno_autorizado)
    except Exception as error:
        print(json.dumps({"estado": "ARRANQUE_BLOQUEADO", "error": type(error).__name__,
                          "detalle": str(error)[-300:]}))
        return 2
    print(json.dumps(resultado, ensure_ascii=False))
    if args.retorno_autorizado is not None and resultado["estado"] != "ACTUALIZADA":
        return 2
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        raise SystemExit(main())
    except Exception as error:
        if not {"--publicar", "--validar-distribucion", "--cerrar-distribucion"}.intersection(sys.argv):
            raise
        # Un fallo de red puede dejar una confirmación indeterminada. No imprimir secretos.
        from atlas_core.actualizacion_atlas import ErrorActualizacion
        from atlas_core.promocion_version import PromocionIncierta
        if isinstance(error, PromocionIncierta):
            print(json.dumps({"estado": "PROMOCION_INCIERTA", "detalle": str(error)}), file=sys.stderr)
            raise SystemExit(1) from None
        detalle = str(error) if isinstance(error, ErrorActualizacion) and str(error).startswith(
            "Distribución bloqueada:") else type(error).__name__
        print(json.dumps({"estado": "ERROR", "detalle": detalle}), file=sys.stderr)
        raise SystemExit(1) from None
