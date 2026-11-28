"""Temporal por subtipo (18-nov): periodo, frecuencia de recolección o publicación, y muestreo."""

import unittest

from _ayuda import ConCacheTemporal

from agente.reglas.temporal import marcas_temporales, regla_temporal, subtipo_temporal


class TestTemporal(ConCacheTemporal):
    def test_un_cambio_por_subtipo(self):
        hA, hB = self.copiar_meta("P", "temporal")
        cambios = {c["subtipo"]: c for c in regla_temporal("P", hA, hB)}
        self.assertEqual(sorted(cambios), ["frecuencia", "muestreo", "periodo"])
        self.assertEqual((cambios["periodo"]["valor_A"], cambios["periodo"]["valor_B"]), ("años 2015–2020", "años 2015–2023"))
        self.assertEqual((cambios["frecuencia"]["valor_A"], cambios["frecuencia"]["valor_B"]), ("mensual", "semanal"))
        self.assertEqual((cambios["muestreo"]["valor_A"], cambios["muestreo"]["valor_B"]), ("30 fps", "60 fps"))
        self.assertTrue(all(c["origen"] == "regla" and c["archivo"] == "README.md" for c in cambios.values()))

    def test_rango_medido_no_es_frecuencia_nominal(self):
        """Solo cuenta "30 fps", no un rango medido como "29.9 – 30.1 fps"."""
        self.assertEqual(marcas_temporales({"r": ["measured 29.9 – 30.1 fps"]}), {})
        self.assertIn("muestreo: 30 fps", marcas_temporales({"r": ["recorded at 30 fps"]}))

    def test_subtipo_de_un_texto(self):
        self.assertEqual(subtipo_temporal("collected between 2015 and 2024"), "periodo")
        self.assertEqual(subtipo_temporal("the data is updated daily"), "frecuencia")
        self.assertEqual(subtipo_temporal("audio sampled at 16 kHz"), "muestreo")
        self.assertIsNone(subtipo_temporal("more episodes and hours"))

    def test_misma_frase_reescrita_sin_cambio_de_valor(self):
        self.assertEqual(marcas_temporales({"r": ["Data from 2015 to 2020."]}),
                         {"periodo: años 2015–2020": ("r", "Data from 2015 to 2020.")})


if __name__ == "__main__":
    unittest.main()
