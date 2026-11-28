"""Licencia igual y archivo inexistente (caso P15, regla del 22-nov)."""

import copy
import unittest

from _ayuda import hechos, leer_json

from agente.reglas.archivo_inexistente import ArchivoInexistente
from agente.reglas.base import Contexto
from agente.reglas.licencia import LicenciaIgual


def contexto(hA, hB, cambios_llm, respA=None, respB=None):
    return Contexto(par="T", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                    respA=respA, respB=respB, cambios_llm=cambios_llm)


class TestLicenciaYArchivoInexistente(unittest.TestCase):
    def setUp(self):
        self.caso = leer_json("licencia_p15/caso.json")

    def test_p15_license_nuevo_en_b_quita_el_valor_de_a(self):
        """En P15 el LICENSE no existe en A: el valor que dio el modelo para A pasa a "—"."""
        hA = hechos(archivos=self.caso["archivos_A"])
        hB = hechos(archivos=self.caso["archivos_B"], yaml={"license": "mit"})
        cambio = copy.deepcopy(self.caso["cambio_modelo"])
        ctx = contexto(hA, hB, [cambio], respA={"licencia": {"valor": "CC BY 4.0"}})
        for regla in (LicenciaIgual(), ArchivoInexistente()):      # mismo orden que en pipeline.REGLAS
            ctx = regla.aplicar(ctx)
        self.assertEqual(ctx.cambios_llm, [cambio])               # sigue siendo un cambio (cc-by-4.0 != mit)
        self.assertEqual(cambio["valor_A"], "—")
        self.assertEqual(cambio["valor_B"], "MIT")
        self.assertIn("LICENSE no existe en A", cambio["ajuste"])
        self.assertEqual(ctx.descartados, [])

    def test_archivo_que_existe_en_las_dos_versiones_no_se_toca(self):
        archivos = self.caso["archivos_B"]
        cambio = copy.deepcopy(self.caso["cambio_modelo"])
        ctx = ArchivoInexistente().aplicar(contexto(hechos(archivos=archivos), hechos(archivos=archivos), [cambio]))
        self.assertEqual(cambio["valor_A"], "CC BY 4.0")
        self.assertNotIn("ajuste", cambio)

    def test_solo_licencia_fuente_procedencia_y_cita(self):
        """(P07) En formato, un archivo nuevo en B sí puede tener un valor legítimo en A."""
        cambio = {"elemento": "formato", "valor_A": ".csv", "valor_B": ".parquet", "archivo": "data/x.parquet"}
        ArchivoInexistente().aplicar(contexto(hechos(archivos=["data/x.csv"]),
                                              hechos(archivos=["data/x.parquet"]), [cambio]))
        self.assertEqual(cambio["valor_A"], ".csv")

    def test_misma_licencia_escrita_distinto_se_descarta(self):
        cambio = {"elemento": "licencia", "descripcion": "cambia la licencia", "valor_A": "CC-BY-4.0",
                  "valor_B": "cc by 4.0", "evidencia": "license: cc by 4.0", "archivo": "README.md"}
        ctx = contexto(hechos(yaml={"license": "CC-BY-4.0"}), hechos(yaml={"license": "cc by 4.0"}), [cambio])
        ctx = LicenciaIgual().aplicar(ctx)
        self.assertEqual(ctx.cambios_llm, [])
        self.assertEqual(ctx.descartados, [cambio])
        self.assertIn("la licencia es la misma en A y B (ccby40)", cambio["motivo"])

    def test_licencia_inexistente_va_despues_de_licencia_igual(self):
        """Si la licencia es la misma, el cambio se descarta antes y la regla del 22-nov ya no lo ve."""
        cambio = copy.deepcopy(self.caso["cambio_modelo"])
        ctx = contexto(hechos(archivos=self.caso["archivos_A"], yaml={"license": "mit"}),
                       hechos(archivos=self.caso["archivos_B"], yaml={"license": "MIT"}), [cambio])
        for regla in (LicenciaIgual(), ArchivoInexistente()):
            ctx = regla.aplicar(ctx)
        self.assertEqual(ctx.descartados, [cambio])
        self.assertNotIn("ajuste", cambio)
        self.assertEqual(cambio["valor_A"], "CC BY 4.0")


if __name__ == "__main__":
    unittest.main()
