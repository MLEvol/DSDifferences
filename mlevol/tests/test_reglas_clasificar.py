"""Texto libre -> C000 o C100 con la 4ª pregunta al modelo (4-dic); sin modelo o respuesta inválida: "C000/C100"."""

import json
import unittest

from _ayuda import ConCacheTemporal, hechos

from agente.llm.prompts import DEFINICIONES_V01, prompt_clasificacion
from agente.reglas.base import Contexto
from agente.reglas.clasificar import ClasificarTextoLibre, aplicar_respuesta
from agente.taxonomia import clasificar


def otros(desc="README.md: modificado", **kw):
    return dict({"elemento": "otros_metadatos", "descripcion": desc, "archivo": "README.md", "origen": "modelo"}, **kw)


class TestRespuesta(unittest.TestCase):
    def test_respuesta_valida(self):
        cs = [otros("periodo de recogida"), otros("enlace a YouTube")]
        aplicar_respuesta(cs, {"clasificacion": [{"id": 1, "codigo": "c100", "motivo": "temporal"},
                                                 {"id": "2", "codigo": "C000", "motivo": "difusión"}]})
        clasificar(cs)
        self.assertEqual([c["codigo"] for c in cs], ["C100", "C000"])
        self.assertEqual(cs[0]["clasificacion_motivo"], "temporal")

    def test_respuesta_invalida_queda_sin_decidir(self):
        for r in (None, "texto", {"clasificacion": "x"}, {"clasificacion": [{"id": 1, "codigo": "C200"}]}, {}):
            cs = [otros()]
            aplicar_respuesta(cs, r)
            clasificar(cs)
            self.assertEqual(cs[0]["codigo"], "C000/C100", r)
            self.assertTrue(cs[0]["interes"].startswith("sí"))

    def test_prompt_lleva_las_definiciones_del_documento(self):
        p = prompt_clasificacion([{"id": 1, "descripcion": "x"}])
        self.assertIn(DEFINICIONES_V01, p)
        self.assertIn("which cannot be properly used to process or interpret its content", p)
        self.assertIn("explains the content of the dataset", p)


class TestRegla(ConCacheTemporal):
    def ctx(self, cambios, preguntar):
        h = hechos()
        return Contexto(par="X", fila={}, hA=h, hB=h, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                        cambios=cambios, preguntar_clasificacion=preguntar)

    def test_sin_modelo_no_pregunta(self):
        cs = [otros()]
        ClasificarTextoLibre().aplicar(self.ctx(cs, None))
        self.assertNotIn("clasificacion", cs[0])
        clasificar(cs)
        self.assertEqual(cs[0]["codigo"], "C000/C100")

    def test_pregunta_solo_por_el_texto_libre(self):
        prompts = []

        def preguntar(p):
            prompts.append(p)
            return {"clasificacion": [{"id": 1, "codigo": "C100", "motivo": "m"}]}
        cs = [{"elemento": "licencia", "descripcion": "l"}, otros("sampling rate 16 kHz")]
        ClasificarTextoLibre().aplicar(self.ctx(cs, preguntar))
        self.assertEqual(len(prompts), 1)
        items = json.loads(prompts[0].split("=== CAMBIOS ===", 1)[1])
        self.assertEqual([i["descripcion"] for i in items], ["sampling rate 16 kHz"])
        self.assertEqual(cs[1]["clasificacion"], "C100")

    def test_error_del_modelo_queda_sin_decidir(self):
        def preguntar(p):
            raise RuntimeError("sin conexión")
        cs = [otros()]
        ClasificarTextoLibre().aplicar(self.ctx(cs, preguntar))
        clasificar(cs)
        self.assertEqual(cs[0]["codigo"], "C000/C100")

    def test_sin_texto_libre_no_pregunta(self):
        def preguntar(p):
            raise AssertionError("no debía preguntar")
        ClasificarTextoLibre().aplicar(self.ctx([{"elemento": "licencia"}], preguntar))


if __name__ == "__main__":
    unittest.main()
