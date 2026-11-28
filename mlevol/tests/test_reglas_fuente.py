"""Source sin modelo (regla del 23-nov): F1 dominio de alojamiento (P01) y F3 modelo generador (P04).

Los fixtures son extractos literales de los metadatos de cada par (tests/fixtures/fuente_*).
"""

import shutil
import unittest

from _ayuda import FIXTURES, ConCacheTemporal, hechos

from agente import config
from agente.reglas.base import Contexto
from agente.reglas.fuente import ReglaFuente, f1_dominio_alojamiento, regla_fuente


def contexto(hA, hB, cambios):
    return Contexto(par="T", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                    cambios=cambios)


class TestReglaFuente(ConCacheTemporal):
    def fuente(self, carpeta):
        """regla_fuente sobre tests/fixtures/<carpeta>. Si falta A (README nuevo en B), A no tiene metadatos."""
        if (FIXTURES / carpeta / "A").exists():
            hA, hB = self.copiar_meta("T", carpeta)
        else:
            shutil.copytree(FIXTURES / carpeta / "B", config.CACHE / "T" / "B" / "meta")
            meta = sorted(p.name for p in (config.CACHE / "T" / "B" / "meta").iterdir())
            (config.CACHE / "T" / "A" / "meta").mkdir(parents=True)
            hA, hB = hechos(), hechos(meta=meta, archivos=meta)
        return hA, hB, regla_fuente("T", hA, hB)

    # --- casos que deben saltar ------------------------------------------------------------------------
    def test_p01_f1_dominio_de_alojamiento(self):
        """P01: "@id" y "url" de croissant.json pasan de anonymous.4open.science a huggingface.co."""
        _, _, res = self.fuente("fuente_p01")
        self.assertEqual(len(res), 1)
        c = res[0]
        self.assertEqual(c["elemento"], "fuente")
        self.assertEqual(c["origen"], "regla")
        self.assertEqual(c["archivo"], "croissant.json")
        self.assertEqual((c["valor_A"], c["valor_B"]), ("anonymous.4open.science", "huggingface.co"))
        self.assertIn("@id, url", c["descripcion"])
        self.assertIn("huggingface.co/datasets/bearda/croissantminer", c["evidencia"])

    def test_p04_f3_modelo_generador(self):
        """P04: la línea "Generator" pasa de DeepSeek a DeepSeek → Gemma (tabla del changelog)."""
        _, _, res = self.fuente("fuente_p04")
        self.assertEqual(len(res), 1)
        c = res[0]
        self.assertEqual(c["elemento"], "fuente")
        self.assertEqual(c["archivo"], "README.md")
        self.assertEqual((c["valor_A"], c["valor_B"]), ("deepseek", "deepseek, gemma"))
        self.assertIn("aparece gemma", c["descripcion"])
        self.assertTrue(c["evidencia"].startswith("| Generator |"))

    # --- casos que NO deben saltar -----------------------------------------------------------------------
    def test_p06_url_del_bibtex_no_es_fuente(self):
        """P06: el `url = {...}` del BibTeX pasa de doi.org a huggingface.co, pero es la cita (Citation)."""
        self.assertEqual(self.fuente("fuente_p06")[2], [])

    def test_p09_mismo_dominio_otro_dueno(self):
        """P09: jrc-poindexterlabs/PDL-Bench → Poindexter-Labs/PDL-Bench, los dos en huggingface.co."""
        self.assertEqual(self.fuente("fuente_p09")[2], [])

    def test_p20_mismo_dominio_otro_dueno(self):
        """P20: villekuosmanen/... → armnet/..., los dos en huggingface.co."""
        self.assertEqual(self.fuente("fuente_p20")[2], [])

    def test_p03_modelo_en_texto_libre(self):
        """P03: aparece Gemini 3.1 Pro, pero en texto libre, no en una línea etiquetada como generador."""
        self.assertEqual(self.fuente("fuente_p03")[2], [])

    def test_p15_readme_nuevo(self):
        """P15: el README es nuevo en B (con enlaces y "Collection process"): solo se miran archivos de A y B."""
        self.assertEqual(self.fuente("fuente_p15")[2], [])

    def test_mismo_dominio_con_clave_de_ubicacion(self):
        """(Sintético) Aunque la línea tenga clave de ubicación, si el dominio no cambia no salta."""
        a = '  "url": "https://huggingface.co/datasets/jrc-poindexterlabs/PDL-Bench",\n'
        b = '  "url": "https://huggingface.co/datasets/Poindexter-Labs/PDL-Bench",\n'
        self.assertIsNone(f1_dominio_alojamiento("x.json", a, b, {"huggingface.co"}))

    # --- unión con el "fuente" del modelo -----------------------------------------------------------------
    def test_se_une_con_el_fuente_del_modelo(self):
        """Si el modelo ya reportó "fuente", no se añade otro cambio: el del modelo pasa a "ambos"."""
        hA, hB = self.copiar_meta("T", "fuente_p01")
        del_modelo = {"elemento": "fuente", "descripcion": "URL de alojamiento del dataset cambió",
                      "evidencia": '"@id": "https://huggingface.co/datasets/bearda/croissantminer"',
                      "archivo": "croissant.json", "origen": "modelo"}
        ctx = ReglaFuente().aplicar(contexto(hA, hB, [del_modelo]))
        self.assertEqual(ctx.cambios, [del_modelo])
        self.assertEqual(del_modelo["origen"], "ambos")
        self.assertIn("anonymous.4open.science → huggingface.co", del_modelo["regla"])

    def test_sin_modelo_se_anade_con_origen_regla(self):
        hA, hB = self.copiar_meta("T", "fuente_p04")
        ctx = ReglaFuente().aplicar(contexto(hA, hB, []))
        self.assertEqual([(c["elemento"], c["origen"]) for c in ctx.cambios], [("fuente", "regla")])


if __name__ == "__main__":
    unittest.main()
