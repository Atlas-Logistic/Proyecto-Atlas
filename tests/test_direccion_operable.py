"""P1.6 -- lectura operable de DESPACHAR A (casos reales de la copia del 30/11)."""
import unittest
from dataclasses import replace

from atlas_core.rutas.direccion_operable import comuna_ocr_en_cola, direccion_operable, recortar_campos_pegados


class CamposPegados(unittest.TestCase):
    def test_recorta_fecha_y_rut_al_final(self):
        self.assertEqual(direccion_operable("SANTA ISABEL 585 SANTIAGO LAMPA FECHA 10833150-K 15-10-2026"),
                         "SANTA ISABEL 585 SANTIAGO LAMPA")
        self.assertEqual(direccion_operable("LOS MAITENES SUR 9800 SANTIAGO PUDAHUEL :18626166-6 FECHA :03-09-2026"),
                         "LOS MAITENES SUR 9800 SANTIAGO PUDAHUEL")
        self.assertEqual(direccion_operable("INTERIOR NUEVA 01148 SAN BERNARDO SAN BERNAR :10833150-X"),
                         "INTERIOR NUEVA 01148 SAN BERNARDO SAN BERNAR")

    def test_recorta_prefijos_de_otros_campos(self):
        self.assertEqual(direccion_operable("15489424-1 AVENIDA 0 HIGGINS 2086 CHILLAN"), "AVENIDA 0 HIGGINS 2086 CHILLAN")
        self.assertEqual(direccion_operable("PATENTE:KN5439 CARRO:JF6468 GALVARINO 8501 QUILICURA FECHA"),
                         "GALVARINO 8501 QUILICURA")
        self.assertEqual(direccion_operable("RUTCHOFER PANAMERICANA NORTE 22650 SANTIAGO LAMPA"),
                         "PANAMERICANA NORTE 22650 SANTIAGO LAMPA")

    def test_recorta_chofer_intercalado(self):
        self.assertEqual(direccion_operable("LAESTERA 222 RETRA RENE GARCIA RUTCHOFER 9701225-1"), "LAESTERA 222")

    def test_no_toca_lo_que_no_queda_legible(self):
        for texto in ("PATRICIO VILLAGRA 18098153-", "NETO$", "3.812,00", "7814310-K FECHA", "RETIRA LUIS REYES",
                      "PANAMERICANA NORTE 2Z&SO SANTIAGO LAMPA"):
            self.assertEqual(recortar_campos_pegados(texto), texto)

    def test_direccion_limpia_no_cambia(self):
        for texto in ("CAMINO A MELIPILLA 10800 SANTIAGO MAIPU", "HELSINSKI 5810 LA REINA SANTIAGO",
                      "AV.VICUNA MACKENNA 3451 SAN JOAQUIN SAN JOA", "GALVARINO 8501 QUILICURA"):
            self.assertEqual(direccion_operable(texto), texto)


class ComunaOcr(unittest.TestCase):
    def test_repara_confusiones_ocr_en_la_cola(self):
        casos = {
            "SAN LUIS 1201 OUILICURA": "SAN LUIS 1201 QUILICURA",
            "SAN LUIS 1201 QUTLICURA": "SAN LUIS 1201 QUILICURA",
            "VISTA CLARA 235I CERAILLOS": "VISTA CLARA 235I CERRILLOS",
            "AV. FORESTAL - MANZANA 1 1014 CORONSL CORONE": "AV. FORESTAL - MANZANA 1 1014 CORONEL CORONE",
        }
        for texto, esperado in casos.items():
            self.assertEqual(direccion_operable(texto), esperado, texto)

    def test_comuna_tras_etiqueta_santiago_queda_a_su_mecanismo(self):
        # 482661: repararla saltaría el rechazo del punto genérico "Santiago".
        for texto in ("SANTA ISABEL 585 SANTIAGO LANPA", "CAMINO A MELIPILLA 10SOO SANTIAGO NAIPU"):
            self.assertEqual(direccion_operable(texto), texto)
        self.assertEqual(direccion_operable("SANTA ISABEL 585 SANTIAGO LAMPA FECHA 10833150-K 15-10-2026"),
                         "SANTA ISABEL 585 SANTIAGO LAMPA")

    def test_nunca_insercion_ni_palabras_de_direccion(self):
        self.assertEqual(direccion_operable("EANTA ISABEL S85 SANTIAGO LAPA"), "EANTA ISABEL S85 SANTIAGO LAPA")
        self.assertEqual(direccion_operable("CALLE D LOTE 27 Y 28 PARQUE INDRUSTRIAL"),
                         "CALLE D LOTE 27 Y 28 PARQUE INDRUSTRIAL")

    def test_nunca_en_el_nombre_de_la_calle_ni_con_comuna_exacta(self):
        self.assertEqual(comuna_ocr_en_cola("OUILICURA 1201"), ("", ""))
        self.assertEqual(comuna_ocr_en_cola("CATEDRAL 758 CAUQUBNES CAUQUENES"), ("", ""))
        self.assertEqual(comuna_ocr_en_cola("SAN LUIS 1201"), ("", ""))


class ResolucionConservaTextoDocumental(unittest.TestCase):
    def test_resuelve_con_lectura_operable_y_conserva_original(self):
        from atlas_core.rutas.destino_entrega import resolver_destino_entrega_validado
        from atlas_core.rutas.modelos import CandidatoGeocodificacion, Coordenadas, EstadoRuta, ResultadoGeocodificacion
        from atlas_core.rutas.proveedor import ProveedorRutasSimulado

        consultas = []

        class Proveedor(ProveedorRutasSimulado):
            def geocodificar(self, direccion):
                consultas.append(direccion)
                if "QUILICURA" in direccion.upper():
                    return ResultadoGeocodificacion(EstadoRuta.REQUIERE_REVISION, (CandidatoGeocodificacion(
                        Coordenadas(-70.715, -33.366), "San Luis 1201, Quilicura", 0.95, "Quilicura",
                        "Metropolitana"),), "")
                return ResultadoGeocodificacion(EstadoRuta.DIRECCION_NO_ENCONTRADA, (), "")

        original = "SAN LUIS 1201 OUILICURA FECHA 15-10-2026"
        resultado = resolver_destino_entrega_validado(original, Proveedor())
        self.assertEqual(resultado.despachar_a_crudo, original)
        self.assertTrue(all("FECHA" not in c and "OUILICURA" not in c for c in consultas))
        self.assertEqual(resultado.localidad, "Quilicura")


if __name__ == "__main__":
    unittest.main()
