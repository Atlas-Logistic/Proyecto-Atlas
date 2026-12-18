"""Cloud HTTPS falso para validar.ps1 (nunca el Cloud real): manifiesto de custodia con o sin
descriptor de versión y objetos por huella, desde una carpeta local.

    python -I cloud_falso.py servir <puerto> <cert.pem> <clave.pem> <carpeta>
    python -I cloud_falso.py descriptor <carpeta> <version> <rama> <commit> <fecha> <drive_id> <sha_manifiesto>
"""
import hashlib
import http.server
import json
import ssl
import sys
from pathlib import Path

RUTA_DESCRIPTOR = ".atlas_custodia/version/vigente.json"


def servir(puerto, cert, clave, carpeta):
    class Manejador(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/motor/estado/manifiesto":
                sha = carpeta / "descriptor.sha"
                archivos = [[RUTA_DESCRIPTOR, sha.read_text().strip(), 1]] if sha.exists() else []
                cuerpo = json.dumps({"version": 1, "archivos": archivos}).encode()
            else:
                nombre = self.path.rsplit("/", 1)[-1]
                objeto = carpeta / nombre
                if not (self.path.startswith("/api/motor/estado/objetos/") and len(nombre) == 64 and objeto.is_file()):
                    self.send_response(404)
                    self.end_headers()
                    return
                cuerpo = objeto.read_bytes()
            self.send_response(200)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *args):
            with (carpeta / "accesos.log").open("a", encoding="utf-8") as f:
                f.write(self.requestline + "\n")

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(cert, clave)
    servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
    servidor.serve_forever()


def descriptor(carpeta, version, rama, commit, fecha, drive_id, sha_manifiesto):
    """Descriptor con el formato de publicar_version (serialización de actualizacion_atlas._serializar)."""
    d = {"tipo": "ATLAS_VERSION", "formato": 1, "version": version, "nivel_custodia_minimo": 1,
         "motor": {"rama": rama, "commit": commit},
         "desktop": {"paquete_sha256": "0" * 64, "bytes": 1},
         "distribucion": {"fecha": fecha, "drive_id": drive_id, "sha256": sha_manifiesto},
         "publicado_por": "validar-sintetico", "publicado_en": "2026-12-18T00:00:00+00:00"}
    datos = json.dumps(d, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    sha = hashlib.sha256(datos).hexdigest()
    (carpeta / sha).write_bytes(datos)
    (carpeta / "descriptor.sha").write_text(sha)
    print(sha)


if __name__ == "__main__":
    if sys.argv[1] == "servir":
        servir(int(sys.argv[2]), sys.argv[3], sys.argv[4], Path(sys.argv[5]))
    else:
        descriptor(Path(sys.argv[2]), *sys.argv[3:9])
