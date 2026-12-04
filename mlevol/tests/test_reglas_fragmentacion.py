"""Fragmentación horizontal (C710 en la v0.1) frente a filas nuevas o eliminadas (propuesta del 21-nov)."""

import unittest

from _ayuda import ConCacheTemporal, leer_json

from agente import config
from agente.config import FRAGMENTOS, REORG
from agente.reglas.fragmentacion import patron_archivo, regla_fragmentacion


class TestFragmentacion(ConCacheTemporal):
    def setUp(self):
        super().setUp()
        self.esc = leer_json("fragmentacion/inventarios.json")

    def correr(self, nombre):
        hs = []
        for lado in ("A", "B"):
            inv = self.esc[nombre][lado]
            (config.CACHE / nombre / lado).mkdir(parents=True)
            hs.append({"inv": inv, "datos": inv["archivos"]})
        return regla_fragmentacion(nombre, hs[0], hs[1])

    def test_patron_de_trozos(self):
        self.assertEqual(patron_archivo("data/train-00000-of-00003.parquet"), "data/train-#-of-#")

    def test_resharding_es_c710(self):
        cambios, resumen = self.correr("resharding_c110")
        self.assertEqual(len(cambios), 1)
        c = cambios[0]
        self.assertEqual((c["elemento"], c["subtipo"], c["interes_c100"]), (REORG, "resharding", "sí"))
        self.assertIn("2 → 3 archivos", c["descripcion"])
        self.assertIn("(C710)", c["descripcion"])
        self.assertEqual(resumen["vertical"], [])
        from agente.taxonomia import codigo_v01
        self.assertEqual(codigo_v01(c)[0], "C710")

    def test_solo_se_anaden_archivos_son_filas_nuevas(self):
        cambios, _ = self.correr("filas_nuevas")
        self.assertEqual(len(cambios), 1)
        self.assertEqual(cambios[0]["elemento"], FRAGMENTOS)
        self.assertTrue(cambios[0]["interes_c100"].startswith("no: son filas nuevas (C421"))

    def test_solo_se_quitan_archivos_son_filas_eliminadas(self):
        cambios, _ = self.correr("filas_eliminadas")
        self.assertEqual(cambios[0]["elemento"], FRAGMENTOS)
        self.assertTrue(cambios[0]["interes_c100"].startswith("no: son filas eliminadas (C422"))

    def test_mismo_nombre_con_otro_contenido_no_es_fragmentacion(self):
        """(21-nov, P03) Se decide por los nombres: es un cambio de datos (herramienta de Joan)."""
        cambios, _ = self.correr("mismos_archivos")
        self.assertEqual(cambios, [])

    def test_guarda_las_columnas_en_la_cache_temporal(self):
        self.correr("filas_nuevas")
        self.assertTrue((config.CACHE / "filas_nuevas" / "B" / "columnas.json").exists())


if __name__ == "__main__":
    unittest.main()
