"""Split del modelo citado desde dataset_info (regla del 23-nov, caso P11), frente a P03 y P04.

Se aplican las reglas reales, en el mismo orden que en pipeline.REGLAS:
ReglaCabeceraYaml -> SplitTemporalSinSosten -> CabeceraDuplicada -> DescartarSinSosten.
"""

import unittest

from _ayuda import ConCacheTemporal

from agente import config
from agente.recoleccion.metadatos import front_matter
from agente.reglas.base import Contexto
from agente.reglas.cabecera_duplicada import CabeceraDuplicada
from agente.reglas.cabecera_yaml import ReglaCabeceraYaml
from agente.reglas.descartar_sin_sosten import DescartarSinSosten
from agente.reglas.sin_sosten import SplitTemporalSinSosten

MOTIVO_23NOV = "el split citado viene de dataset_info (tamaño declarado), y la cabecera no declara splits nuevos"


def split_del_modelo(evidencia, archivo="README.md"):
    return {"elemento": "split", "descripcion": "cambian los splits", "valor_A": None, "valor_B": None,
            "evidencia": evidencia, "archivo": archivo, "origen": "modelo"}


class TestSplitDesdeDatasetInfo(ConCacheTemporal):
    def contexto(self, caso, cambios):
        hA, hB = self.copiar_meta("P", caso)
        for lado, h in (("A", hA), ("B", hB)):
            readme = config.CACHE / "P" / lado / "meta" / "README.md"
            cab = front_matter(readme.read_text(encoding="utf-8")) if readme.exists() else {}
            h["yaml"] = h["cabecera"] = cab
        return Contexto(par="P", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                        cambios=cambios)

    def aplicar(self, ctx):
        for regla in (ReglaCabeceraYaml(), SplitTemporalSinSosten(), CabeceraDuplicada(), DescartarSinSosten()):
            ctx = regla.aplicar(ctx)
        return ctx

    def test_p11_split_desde_dataset_info_sin_split_nuevo_se_descarta(self):
        split = split_del_modelo("- name: test ... num_bytes: 700\n    num_examples: 7")
        ctx = self.aplicar(self.contexto("split_p11", [split]))
        self.assertNotIn(split, ctx.cambios)
        self.assertIn(split, ctx.descartados)
        self.assertEqual(split["motivo"], MOTIVO_23NOV)
        # la cabecera sí reporta el tamaño declarado, que es lo que de verdad cambió
        self.assertTrue(any(c["elemento"] == "tamano_declarado" for c in ctx.cambios))
        self.assertFalse(any(c["elemento"] == "split" for c in ctx.cambios))

    def test_p03_split_nuevo_en_la_cabecera_se_mantiene(self):
        split = split_del_modelo("- name: pooled ... num_bytes: 12900\n    num_examples: 129")
        ctx = self.aplicar(self.contexto("split_p03", [split]))
        self.assertIn(split, ctx.cambios)
        self.assertNotIn("motivo", split)
        self.assertEqual(split["origen"], "ambos")      # la regla de la cabecera vio el mismo split
        self.assertTrue(split["de_cabecera"])

    def test_p03_con_split_de_la_regla_aparte_tampoco_se_descarta(self):
        """Aunque el split del modelo siguiera como "modelo", la cabecera declara un split nuevo: se mantiene."""
        ctx = self.contexto("split_p03", [])
        cabecera = {"elemento": "split", "descripcion": "Cambian las particiones (splits) declaradas",
                    "evidencia": "cabecera YAML del README: configs", "archivo": "README.md", "origen": "regla"}
        tamano = {"elemento": "tamano_declarado", "descripcion": "Cambia el tamaño declarado",
                  "evidencia": "cabecera YAML del README: dataset_info", "archivo": "README.md", "origen": "regla"}
        split = split_del_modelo("- name: pooled ... num_bytes: 12900\n    num_examples: 129")
        ctx.cambios = [cabecera, tamano, split]
        for regla in (CabeceraDuplicada(), DescartarSinSosten()):
            ctx = regla.aplicar(ctx)
        self.assertIn(split, ctx.cambios)
        self.assertEqual(ctx.descartados, [])

    def test_n05_readme_nuevo_con_splits_nuevos_se_mantiene(self):
        """La cabecera de B declara train y validation, que no estaban en A: la regla de la cabecera lo reporta
        como "configuraciones" (configuración nueva), pero son splits nuevos y el split del modelo se mantiene."""
        split = split_del_modelo("- splits:\n- name: train ... num_bytes: 1000\n    num_examples: 10")
        ctx = self.aplicar(self.contexto("split_n05", [split]))
        self.assertIn(split, ctx.cambios)
        self.assertNotIn("motivo", split)
        self.assertTrue(any(c["elemento"] == "configuraciones" for c in ctx.cambios))

    def test_p04_split_de_otro_archivo_se_mantiene(self):
        split = split_del_modelo('"12-13|Arts & Humanities|short": {\n    "dev_width": 806,\n'
                                 '    "test_threshold": 1008,\n    "num_examples": 55',
                                 archivo="dataset_split_thresholds.json")
        ctx = self.aplicar(self.contexto("split_p04", [split]))
        self.assertIn(split, ctx.cambios)
        self.assertNotIn("motivo", split)
        self.assertEqual(split["origen"], "modelo")


if __name__ == "__main__":
    unittest.main()
