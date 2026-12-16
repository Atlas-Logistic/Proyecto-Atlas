"""Doble de transporte para las pruebas históricas con CloudFalsa."""
from atlas_core.actualizacion_atlas import RUTA_DESCRIPTOR


def transporte(cloud):
    def post(url, token, cuerpo, timeout):
        if url == "https://firma.test":
            assert token == "f"
            return 200, {"firma": "A" * 86}
        assert url == "https://cloud.test/api/motor/estado/promover" and token == "t"
        assert cloud._vigente(cuerpo["lease_token"]) and cuerpo["version_base"] == cloud.marca["version"]
        cloud.marca["version"] += 1
        cloud.archivos.append((RUTA_DESCRIPTOR, cloud.marca["version"], cuerpo["descriptor_sha256"]))
        return 200, dict(estado="CONFIRMADO", version=cloud.marca["version"], epoca=cloud.lease["epoca"])
    return post
