"""Salida por defecto y control de rutas largas (Windows sin LongPathsEnabled)."""
import unittest
from pathlib import Path

import _integracion as I  # noqa: F401
from integracion import rutas


class TestSalidaPorDefecto(unittest.TestCase):
    def test_orden(self):
        f = "20261128-120000"
        self.assertEqual(rutas.salida_por_defecto(f, {"MLEVOL_SALIDA": "D:/x"}, largas=False, windows=True),
                         Path("D:/x") / f)
        self.assertEqual(rutas.salida_por_defecto(f, {}, largas=False, windows=True), Path("C:/mlv") / f)
        self.assertEqual(rutas.salida_por_defecto(f, {}, largas=True, windows=True), rutas.MLEVOL / "resultados" / f)
        self.assertEqual(rutas.salida_por_defecto(f, {}, largas=False, windows=False), rutas.MLEVOL / "resultados" / f)

    def test_aviso_si_la_base_es_larga(self):
        self.assertIsNone(rutas.aviso_base("C:/mlv/x", largas=False))
        self.assertIn("LongPathsEnabled", rutas.aviso_base("C:/" + "x" * 80, largas=False))
        self.assertIsNone(rutas.aviso_base("C:/" + "x" * 80, largas=True))


class TestRutaLarga(unittest.TestCase):
    def test_par_con_ruta_larga(self):
        ruta = "carpeta/" * 25 + "datos.csv"
        n, ejemplo = rutas.rutas_de_un_par("C:/mlv/x/descarga/joan_hf_cache", "C:/mlv/x/agente/cache", "J0001",
                                           "o/d", {"a" * 40: [ruta]}, {"A": {"datos": [ruta], "meta": []}})[0]
        self.assertGreater(n, rutas.LIMITE)
        self.assertTrue(rutas.ruta_demasiado_larga(n, largas=False))
        self.assertFalse(rutas.ruta_demasiado_larga(n, largas=True))

    def test_par_normal(self):
        n, _ = rutas.rutas_de_un_par("C:/mlv/x/descarga/joan_hf_cache", "C:/mlv/x/agente/cache", "J0001",
                                     "o/d", {"a" * 40: ["data/train.csv"]},
                                     {"A": {"datos": ["data/train.csv"], "meta": ["README.md"]}})[0]
        self.assertLess(n, rutas.LIMITE)


if __name__ == "__main__":
    unittest.main()
