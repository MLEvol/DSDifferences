"""(4-dic) La taxonomía v0.1 añade una 4ª pregunta, pero los prompts 1-3 no cambian: las respuestas guardadas del
modelo (resultados_referencia/Pxx_llm/) se reutilizan. Se reconstruyen los prompts de P01 con la cache/ real (solo
lectura) y se comparan con los guardados."""

import json
import unittest

import _ayuda  # noqa: F401

from agente import config
from agente.llm.prompts import contexto_version, prompt_comparacion, prompt_extraccion
from agente.recoleccion.hechos_version import hechos_version
from agente.reglas.inventario import cambios_inventario

PAR = "P01"
GUARDADOS = config.BASE / "resultados_referencia" / f"{PAR}_llm"


@unittest.skipUnless((config.CACHE / PAR / "A" / "inventario.json").exists() and GUARDADOS.is_dir(),
                     "sin cache/P01 o sin resultados_referencia/P01_llm")
class TestPromptsSinCambios(unittest.TestCase):
    def guardado(self, nombre):
        return json.loads((GUARDADOS / nombre).read_text(encoding="utf-8"))["prompt"]

    def test_prompts_1_a_3_iguales(self):
        hA, hB = hechos_version(PAR, "A"), hechos_version(PAR, "B")
        self.assertEqual(prompt_extraccion(contexto_version(PAR, "A", hA)), self.guardado("1_version_A.json"))
        self.assertEqual(prompt_extraccion(contexto_version(PAR, "B", hB)), self.guardado("2_version_B.json"))
        cambios_inv, _ = cambios_inventario(hA, hB)
        self.assertEqual(prompt_comparacion(PAR, hA, hB, cambios_inv), self.guardado("3_comparacion.json"))


if __name__ == "__main__":
    unittest.main()
