"""Cita solo con marcas reales (caso P20) y lo que cambia fuera de la cita (P02)."""

import unittest

from _ayuda import ConCacheTemporal, FIXTURES

from agente.config import CITA, OTROS
from agente.reglas.cita import lineas_de_cita, regla_cita


class TestCita(ConCacheTemporal):
    def test_p20_seccion_citation_solo_con_enlaces_no_es_cita(self):
        """En P20 la sección se llamaba "Citation / links" y solo tenía enlaces; "References" no cuenta."""
        for lado in ("A", "B"):
            texto = (FIXTURES / "cita_p20" / lado / "README.md").read_text(encoding="utf-8")
            self.assertEqual(lineas_de_cita(texto), set(), lado)
        hA, hB = self.copiar_meta("P", "cita_p20")
        self.assertEqual(regla_cita("P", hA, hB, []), [])

    def test_bibtex_que_cambia_es_cita(self):
        hA, hB = self.copiar_meta("P", "cita_real")
        nuevos = regla_cita("P", hA, hB, [])
        citas = [c for c in nuevos if c["elemento"] == CITA]
        self.assertEqual(len(citas), 1)
        self.assertEqual(citas[0]["archivo"], "README.md")
        self.assertEqual(citas[0]["origen"], "regla")
        # (P02) el README cambia también fuera de la cita: se registra aparte como otros_metadatos
        otros = [c for c in nuevos if c["elemento"] == OTROS]
        self.assertEqual(len(otros), 1)
        self.assertIn("fuera de la cita", otros[0]["descripcion"])

    def test_otros_metadatos_del_modelo_que_cita_la_bibtex_pasa_a_cita(self):
        hA, hB = self.copiar_meta("P", "cita_real")
        del_modelo = {"elemento": OTROS, "descripcion": "cambian los autores", "evidencia": "year={2021}",
                      "archivo": "README.md", "origen": "modelo"}
        regla_cita("P", hA, hB, [del_modelo])
        self.assertEqual(del_modelo["elemento"], CITA)
        self.assertTrue(del_modelo["descripcion"].startswith("Cita: "))


if __name__ == "__main__":
    unittest.main()
