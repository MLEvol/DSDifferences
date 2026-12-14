"""Taxonomía v0.1 (4-dic): código de cada elemento según criterios_taxonomia_v01.md y las respuestas del 4-dic,
la regla de derivadas para lo declarado y los nombres cortos (solo C000 y C100)."""

import json
import unittest

import _ayuda  # noqa: F401  (pone la raíz en sys.path)

from agente import config
from agente.taxonomia import (ARBOL_V01, CORTO, cambios_fisicos, clasificar, codigo_v01, cuenta, es_tabular,
                              nombre_codigo)


def cod(elemento, fisicos=(), **kw):
    return codigo_v01(dict(elemento=elemento, **kw), list(fisicos))


class TestArbol(unittest.TestCase):
    def test_codigos_del_documento(self):
        esperados = {"C000", "C100", "C200", "C210", "C220", "C221", "C222", "C223", "C300", "C310", "C311", "C312",
                     "C320", "C321", "C322", "C323", "C400", "C410", "C420", "C421", "C422", "C500", "C510", "C520",
                     "C530", "C600", "C610", "C620", "C621", "C622", "C700", "C710", "C720"}
        self.assertEqual(set(ARBOL_V01), esperados)
        for c, n in ARBOL_V01.items():
            self.assertTrue(n["padre"] is None or n["padre"] in ARBOL_V01, c)

    def test_nombre_corto_solo_c000_y_c100_de_una_palabra(self):
        self.assertEqual(CORTO, {"C000": "Context", "C100": "Semantics"})
        for v in CORTO.values():
            self.assertNotIn(" ", v)

    def test_nombres_del_documento(self):
        self.assertEqual(nombre_codigo("C610"), "C610 Storage location")
        self.assertEqual(nombre_codigo("C621"), "C621 Format type")
        self.assertEqual(nombre_codigo("C622"), "C622 Format configuration")
        self.assertEqual(nombre_codigo("C323"), "C323 Numerical column format")


class TestCodigoPorElemento(unittest.TestCase):
    def test_c000(self):
        for e in ("licencia", "fuente", "procedencia", "cita", "contribuidores", "tarea",
                  "etiquetas_libres", "acceso", "nombre", "version_declarada", "rai_croissant"):
            self.assertEqual(cod(e)[0], "C000", e)
            self.assertTrue(cuenta({"interes": cod(e)[2]}), e)

    def test_fecha_y_commits_son_datos_del_par(self):
        """(8-dic, Alberto) La fecha de la versión y los commits no son C000: datos del par, sin código, no cuentan.
        Las fechas declaradas del croissant siguen el mismo criterio (extensión pendiente de confirmar)."""
        for e in ("fecha_version", "commits", "fecha_declarada"):
            c, nodo, interes = cod(e)
            self.assertEqual(c, "—", e)
            self.assertFalse(cuenta({"interes": interes}), e)
            self.assertIn("dato del par", nodo)
            self.assertIn("8-dic", interes)

    def test_c100(self):
        for e in ("idioma", "modalidad", "valores_categoricos", "lerobot_descriptivo"):
            self.assertEqual(cod(e)[0], "C100", e)
        self.assertIn("frecuencia de muestreo", cod("temporal", subtipo="muestreo")[1])

    def test_no_cuentan_p2(self):
        for e in ("tamano_real", "tamano_declarado", "esquema_declarado", "lerobot_contadores"):
            c, _, interes = cod(e)
            self.assertEqual(c, "—", e)
            self.assertIn("P2", interes)

    def test_almacenamiento(self):
        self.assertEqual(cod("formato", subtipo="tipo")[0], "C621")
        self.assertEqual(cod("formato", subtipo="compresion")[0], "C622")
        self.assertEqual(cod("separador")[0], "C622")
        self.assertEqual(cod("reorganizacion", subtipo="renombrado")[0], "C610")
        self.assertEqual(cod("reorganizacion", subtipo="resharding")[0], "C710")
        self.assertEqual(cod("reorganizacion", subtipo="reagrupacion")[0], "C710")

    def test_no_tabular_no_cuenta_p1(self):
        for e in ("reorganizacion", "formato"):
            c, _, interes = cod(e, subtipo="no_tabular")
            self.assertEqual(c, "—")
            self.assertIn("P1", interes)

    def test_decimal_lo_da_joan(self):
        c, _, interes = cod("separador", subtipo="decimal")
        self.assertEqual(c, "C323 (Joan)")
        self.assertFalse(cuenta({"interes": interes}))

    def test_filas_son_de_joan(self):
        c, _, interes = cod("fragmentos")
        self.assertEqual(c, "C421/C422 (Joan)")
        self.assertFalse(cuenta({"interes": interes}))

    def test_reorganizacion_solo_del_modelo_queda_pendiente(self):
        c, _, interes = cod("reorganizacion")
        self.assertEqual(c, "—")
        self.assertTrue(interes.startswith("pendiente"))

    def test_texto_libre(self):
        """P4: el texto libre es C000 o C100 según el modelo; sin modelo, "C000/C100" (cuenta, sin decidir)."""
        self.assertEqual(cod("otros_metadatos", clasificacion="C100")[0], "C100")
        self.assertEqual(cod("otros_metadatos", clasificacion="C000")[0], "C000")
        c, _, interes = cod("otros_metadatos")
        self.assertEqual(c, "C000/C100")
        self.assertTrue(cuenta({"interes": interes}))
        self.assertEqual(cod("un_elemento_nuevo")[0], "C000/C100")      # sin lista cerrada


class TestDecisiones4Dic(unittest.TestCase):
    """Decisiones del 4-dic tras el primer informe: dataset_info, meta/ de LeRobot y versión del croissant."""

    def test_dataset_info_no_cuenta(self):
        """P13 (y P10): dataset_info.json declara tamaños, filas y columnas: derivado (P2), aunque el modelo diga C100."""
        for ruta in ("dataset_info.json", "x/dataset_infos.json"):
            c, _, interes = cod("otros_metadatos", archivo=ruta, clasificacion="C100")
            self.assertEqual(c, "—", ruta)
            self.assertIn("P2", interes)
        self.assertEqual(cod("otros_metadatos", archivo="README.md", clasificacion="C100")[0], "C100")

    def test_formato_de_meta_lerobot_no_cuenta_ni_es_fisico(self):
        c, _, interes = cod("formato", subtipo="lerobot_meta")
        self.assertEqual(c, "—")
        self.assertIn("codebase_version", interes)
        self.assertEqual(cambios_fisicos([{"elemento": "formato", "subtipo": "lerobot_meta"}]), [])
        self.assertEqual(cambios_fisicos([{"elemento": "formato", "subtipo": "no_tabular"}]), [])

    def test_version_del_croissant_es_c000(self):
        self.assertEqual(cod("version_declarada")[0], "C000")


class TestReglaDerivadas(unittest.TestCase):
    """Lo declarado (split, configs, formato o separador declarados) es C100 solo si los archivos no cambian."""

    def test_sin_cambios_de_archivos_es_c100(self):
        for kw in ({"elemento": "split"}, {"elemento": "configuraciones"}, {"elemento": "formato", "subtipo": "declarado"},
                   {"elemento": "separador", "subtipo": "declarado"}, {"elemento": "lerobot_rutas"}):
            self.assertEqual(codigo_v01(dict(kw))[0], "C100", kw)

    def test_con_cambios_de_archivos_no_cuenta(self):
        for fisico in ("C421", "C422", "C610", "C621", "C622", "C710", "tablas nuevas o eliminadas"):
            c, _, interes = cod("split", [fisico])
            self.assertEqual(c, "—", fisico)
            self.assertIn(fisico, interes)

    def test_rutas_lerobot_solo_con_c610_o_c710(self):
        self.assertEqual(cod("lerobot_rutas", ["C421"])[0], "C100")
        self.assertEqual(cod("lerobot_rutas", ["C710"])[0], "—")
        self.assertEqual(cod("lerobot_rutas", ["C610"])[0], "—")

    def test_p03_split_con_archivo_nuevo(self):
        """P03: el split `pooled` llega con data/pooled-00000-of-00001.parquet (fragmentos, C421): no cuenta."""
        cambios = [{"elemento": "split", "descripcion": "partición pooled"},
                   {"elemento": "fragmentos", "interes_c100": "no: son filas nuevas (C421, herramienta de Joan)"}]
        fisicos = clasificar(cambios)
        self.assertEqual(fisicos, ["C421"])
        self.assertEqual(cambios[0]["codigo"], "—")
        self.assertEqual(cambios[0]["declarado"], "sí")
        self.assertFalse(cuenta(cambios[0]))

    def test_fisicos_por_tablas_nuevas(self):
        self.assertEqual(cambios_fisicos([], [{"tipo": "tablas_nuevas_o_eliminadas"}]), ["tablas nuevas o eliminadas"])
        self.assertEqual(cambios_fisicos([], [], {"vertical": ["tabla solo en B (1 archivo): otras columnas"]}),
                         ["tablas nuevas o eliminadas"])
        # lo declarado no es un cambio físico
        self.assertEqual(cambios_fisicos([{"elemento": "formato", "subtipo": "declarado"}]), [])


class TestTabular(unittest.TestCase):
    def test_es_tabular(self):
        for r in ("a.csv", "a.parquet", "a.jsonl", "a.csv.gz", "d/a.tsv"):
            self.assertTrue(es_tabular(r), r)
        for r in ("a.pdf", "v.mp4", "a.png", "README.md"):
            self.assertFalse(es_tabular(r), r)


class TestJson(unittest.TestCase):
    def test_esquema_v01(self):
        t = json.loads(config.ARCHIVO_TAXONOMIA.read_text(encoding="utf-8"))
        self.assertIn("v0.1", t["esquema"])
        self.assertEqual(t["codigos"]["sin_decidir"], "C000/C100")


if __name__ == "__main__":
    unittest.main()
