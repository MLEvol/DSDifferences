"""Croissant (4-dic, fila 5): versión declarada -> C000; (8-dic) fechas declaradas -> dato del par, no cuentan."""

import json
import unittest

from _ayuda import ConCacheTemporal, hechos

from agente import config
from agente.reglas.croissant import regla_croissant
from agente.taxonomia import clasificar, cuenta


class TestCroissant(ConCacheTemporal):
    def par(self, a, b, nombre="croissant.json"):
        hs = []
        for lado, d in (("A", a), ("B", b)):
            carpeta = config.CACHE / "C" / lado / "meta"
            carpeta.mkdir(parents=True)
            (carpeta / nombre).write_text(json.dumps(d), encoding="utf-8")
            hs.append(hechos(meta=[nombre]))
        return hs

    def test_p01_version_y_fecha(self):
        """P01: cambian la versión (C000) y dateModified (8-dic: dato del par, no cuenta). Dos cambios."""
        a = {"version": "1.0.0", "datePublished": "2026-05-07", "distribution": [1]}
        b = {"version": "1.1.0", "datePublished": "2026-05-07", "dateModified": "2026-09-28", "distribution": [1, 2]}
        cambios = regla_croissant("C", *self.par(a, b))
        self.assertEqual([c["elemento"] for c in cambios], ["version_declarada", "fecha_declarada"])
        self.assertIn("version 1.0.0 → 1.1.0", cambios[0]["descripcion"])
        self.assertNotIn("dateModified", cambios[0]["descripcion"])
        self.assertIn("dateModified — → 2026-09-28", cambios[1]["descripcion"])
        clasificar(cambios)
        self.assertEqual([c["codigo"] for c in cambios], ["C000", "—"])
        self.assertEqual([cuenta(c) for c in cambios], [True, False])

    def test_solo_version_declarada_es_c000(self):
        """(8-dic) La versión declarada por los autores sigue siendo C000: 1.0.0 -> 1.1.0 con las mismas fechas."""
        a = {"version": "1.0.0", "datePublished": "2026-05-07"}
        cambios = regla_croissant("C", *self.par(a, dict(a, version="1.1.0")))
        self.assertEqual([c["elemento"] for c in cambios], ["version_declarada"])
        clasificar(cambios)
        self.assertEqual(cambios[0]["codigo"], "C000")
        self.assertTrue(cuenta(cambios[0]))

    def test_solo_fechas_no_es_c000(self):
        """(8-dic) Si solo cambian las fechas declaradas, es un dato del par: sin código y sin contar."""
        a = {"version": "1.0.0", "datePublished": "2026-05-07", "dateModified": "2026-05-07"}
        b = dict(a, dateModified="2026-09-28", dateCreated="2026-09-01")
        cambios = regla_croissant("C", *self.par(a, b))
        self.assertEqual([c["elemento"] for c in cambios], ["fecha_declarada"])
        self.assertIn("dateModified 2026-05-07 → 2026-09-28", cambios[0]["descripcion"])
        clasificar(cambios)
        self.assertEqual(cambios[0]["codigo"], "—")
        self.assertFalse(cuenta(cambios[0]))
        self.assertIn("8-dic", cambios[0]["interes"])

    def test_sin_cambio_de_version(self):
        """Solo cambian las distribuciones (P01: tablas nuevas): eso no es una versión declarada nueva."""
        a = {"version": "1.0.0", "distribution": [1]}
        self.assertEqual(regla_croissant("C", *self.par(a, dict(a, distribution=[1, 2]))), [])

    def test_campos_rai_son_c000(self):
        """P01, fila 8: rai:dataCollection, rai:dataUseCases… cambian -> C000 sin modelo."""
        a = {"version": "1", "rai:dataCollection": "x", "rai:dataUseCases": "u", "rai:dataBiases": "b"}
        b = dict(a, **{"rai:dataCollection": "y", "rai:dataLimitations": "l"})
        cambios = regla_croissant("C", *self.par(a, b))
        self.assertEqual([c["elemento"] for c in cambios], ["rai_croissant"])
        self.assertIn("rai:dataCollection, rai:dataLimitations", cambios[0]["descripcion"])
        clasificar(cambios)
        self.assertEqual(cambios[0]["codigo"], "C000")

    def test_rai_sustituye_al_modelo(self):
        from agente.reglas.base import Contexto
        from agente.reglas.croissant import ReglaCroissant
        hA, hB = self.par({"rai:dataBiases": "a"}, {"rai:dataBiases": "b"})
        del_modelo = {"elemento": "otros_metadatos", "archivo": "croissant.json", "origen": "modelo",
                      "evidencia": '"rai:dataBiases": "b"', "descripcion": "sesgos"}
        ctx = Contexto(par="C", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                       cambios=[del_modelo])
        ctx = ReglaCroissant().aplicar(ctx)
        self.assertEqual([c["elemento"] for c in ctx.cambios], ["rai_croissant"])
        self.assertEqual(ctx.descartados, [del_modelo])

    def test_otros_json_no(self):
        self.assertEqual(regla_croissant("C", *self.par({"version": "1"}, {"version": "2"}, "info.json")), [])


if __name__ == "__main__":
    unittest.main()
