"""Taxonomía v0.2 (15-dic) del modo un_par: taxonomia_v02 de mlevol/taxonomia.json y lo que entrega taxonomia().

- Los 22 códigos hoja tienen nombre, padre (un código o, en el primer nivel, la dimensión), definición y
  detected_by; todo padre existe; la versión es v0.2.
- detected_by sale de lo que hace el núcleo: `tables` son los códigos del motor de tablas
  (diffengine.output.TABULAR_CODES) y `metadata` los que pueden contar en las reglas del agente (codigos externa,
  interna, ubicacion, formato_tipo, formato_config, horizontal); C720 (codigos vertical) se anota y no sale.
- arbol_v01 (agente, informe común, exportador) no cambia.
"""
import json
import sys
import unittest

import _integracion as I

if str(I.RAIZ) not in sys.path:
    sys.path.append(str(I.RAIZ))

from mlevol.un_par import diccionario, ingles, taxonomia  # noqa: E402

HOJAS = ["C000", "C100", "C210", "C221", "C222", "C223", "C311", "C312", "C321", "C322", "C323", "C410", "C421",
         "C422", "C510", "C520", "C530", "C610", "C621", "C622", "C710", "C720"]
DETECTADO = {"tables", "metadata", "both", "not_shown"}


def _v02():
    return json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))["taxonomia_v02"]


class TestDatosV02(unittest.TestCase):
    def test_version_y_dimensiones(self):
        t = _v02()
        self.assertEqual(t["version"], "v0.2")
        self.assertTrue(t["about"].startswith("This taxonomy characterizes tabular dataset version differences"))
        self.assertEqual([d["nombre"] for d in t["dimensiones"]],
                         ["Related Information", "Schema", "Instances", "Storage"])
        for d in t["dimensiones"]:
            self.assertTrue(d["definicion"].startswith("Encompasses differences"), d)

    def test_las_22_hojas_completas(self):
        t = _v02()
        dimensiones = {d["nombre"] for d in t["dimensiones"]}
        padres = {n["padre"] for n in t["arbol"] if n["padre"]}
        hojas = [n for n in t["arbol"] if n["codigo"] not in padres]
        self.assertEqual([n["codigo"] for n in hojas], HOJAS)
        for n in hojas:
            with self.subTest(codigo=n["codigo"]):
                self.assertTrue(n["nombre"].strip())
                self.assertTrue(n["padre"] or n["dimension"] in dimensiones)   # padre: un código o la dimensión
                self.assertTrue(n["definicion"] and n["definicion"].strip().endswith("."))
                self.assertIn(n["detectado_por"], DETECTADO)
        for n in t["arbol"]:
            if n["codigo"] in padres:
                self.assertNotIn("detectado_por", n, n["codigo"])          # solo las hojas

    def test_todo_padre_existe_y_misma_dimension(self):
        t = _v02()
        nodos = {n["codigo"]: n for n in t["arbol"]}
        dimensiones = {d["nombre"] for d in t["dimensiones"]}
        self.assertEqual(len(nodos), len(t["arbol"]))                      # sin códigos repetidos
        for n in t["arbol"]:
            self.assertIn(n["dimension"], dimensiones, n["codigo"])
            if n["padre"]:
                self.assertIn(n["padre"], nodos, n["codigo"])
                self.assertEqual(nodos[n["padre"]]["dimension"], n["dimension"], n["codigo"])

    def test_mismos_codigos_que_v01(self):
        datos = json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))
        self.assertEqual([n["codigo"] for n in datos["taxonomia_v02"]["arbol"]],
                         [n["codigo"] for n in datos["arbol_v01"]])
        self.assertEqual({n["codigo"]: n["padre"] for n in datos["taxonomia_v02"]["arbol"]},
                         {n["codigo"]: n["padre"] for n in datos["arbol_v01"]})

    def test_arbol_v01_no_cambia(self):
        """El agente, el informe común y el exportador siguen con los nombres de la v0.1."""
        from agente import taxonomia as tax
        from integracion.formato_joan import cargar_taxonomia
        self.assertEqual(tax.nombre_codigo("C000"), "C000 Context (External)")
        self.assertEqual(tax.ruta_codigo("C221"), "Schema › Column Set (C200) › Column (C220) › Extra column (C221)")
        self.assertEqual(cargar_taxonomia()[1]["C100"], "Semantics (Internal)")

    def test_nombres_del_diagrama_y_del_texto(self):
        nodos = {n["codigo"]: n for n in _v02()["arbol"]}
        self.assertEqual({c: n["nombre_texto"] for c, n in nodos.items() if "nombre_texto" in n},
                         {"C200": "Column Set", "C400": "Row set", "C500": "Data values"})
        self.assertEqual((nodos["C200"]["nombre"], nodos["C400"]["nombre"], nodos["C500"]["nombre"]),
                         ("Columns Set", "Rows Set", "Data Value"))
        # solo en el diagrama: sin definición propia
        self.assertEqual({c for c, n in nodos.items() if not n["definicion"]}, {"C220", "C310", "C320", "C420"})

    def test_ningun_nombre_v02_copiado_en_dictionary_en(self):
        datos = json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))
        v01 = {n["nombre"] for n in datos["arbol_v01"]}
        crudo = (I.RAIZ / "mlevol" / "un_par" / "dictionary_en.json").read_text(encoding="utf-8")
        for n in datos["taxonomia_v02"]["arbol"]:
            if n["nombre"] not in v01:                                    # los nombres nuevos de la v0.2
                self.assertNotIn(n["nombre"], crudo, n["codigo"])
            if n["definicion"]:
                self.assertNotIn(n["definicion"], crudo, n["codigo"])     # ni las definiciones
        self.assertNotIn("v0.", crudo)                                    # la versión se lee de los datos


class TestDetectadoPor(unittest.TestCase):
    """detected_by de cada hoja contra lo que hace de verdad el núcleo."""

    def test_tables_son_los_codigos_del_motor(self):
        from diffengine.output import TABULAR_CODES
        hojas = {n["codigo"]: n["detectado_por"] for n in _v02()["arbol"] if "detectado_por" in n}
        self.assertEqual({c for c, v in hojas.items() if v in ("tables", "both")}, set(TABULAR_CODES))

    def test_metadata_son_los_codigos_que_cuentan_en_el_agente(self):
        from agente.config import COD
        from agente.taxonomia import CODIGOS_AGENTE, SIN_DECIDIR
        hojas = {n["codigo"]: n["detectado_por"] for n in _v02()["arbol"] if "detectado_por" in n}
        agente = set(CODIGOS_AGENTE) - {SIN_DECIDIR}
        self.assertEqual(agente, {"C000", "C100", "C610", "C621", "C622", "C710"})
        self.assertEqual({c for c, v in hojas.items() if v in ("metadata", "both")}, agente)
        self.assertEqual({c for c, v in hojas.items() if v == "not_shown"}, {COD["vertical"]})
        self.assertEqual({c for c, v in hojas.items() if v == "both"}, set())

    def test_c323_y_filas_del_agente_no_cuentan(self):
        """El separador decimal del agente es C323 de Joan y los fragmentos son C421/C422 de Joan: no cuentan."""
        from agente.taxonomia import codigo_v01, cuenta
        decimal = {"elemento": "separador", "subtipo": "decimal"}
        decimal["codigo"], _, decimal["interes"] = codigo_v01(decimal)
        self.assertFalse(cuenta(decimal))
        fragmentos = {"elemento": "fragmentos"}
        fragmentos["codigo"], _, fragmentos["interes"] = codigo_v01(fragmentos)
        self.assertFalse(cuenta(fragmentos))


class TestTaxonomiaDelNucleo(unittest.TestCase):
    """taxonomia(): lo que entrega GET /api/dsd/taxonomy del servicio."""

    def test_forma_y_contenido(self):
        t = taxonomia()
        self.assertEqual(set(t), {"version", "document", "about", "dimensions", "nodes"})
        self.assertEqual(t["version"], "v0.2")
        self.assertIn("v0.2", t["document"])
        self.assertEqual(len(t["dimensions"]), 4)
        self.assertEqual(len(t["nodes"]), 33)
        hojas = [n for n in t["nodes"] if n["is_leaf"]]
        self.assertEqual([n["code"] for n in hojas], HOJAS)
        for n in t["nodes"]:
            self.assertEqual(set(n), {"code", "name", "text_name", "parent", "dimension", "level", "is_leaf", "path",
                                      "definition", "examples", "note", "detected_by"})
            self.assertEqual(n["detected_by"] is not None, n["is_leaf"], n["code"])

    def test_niveles_y_rutas(self):
        nodos = {n["code"]: n for n in taxonomia()["nodes"]}
        self.assertEqual([nodos[c]["level"] for c in ("C000", "C200", "C220", "C221", "C710")], [1, 1, 2, 3, 2])
        self.assertEqual(nodos["C221"]["path"], "Schema › Columns Set › Columns › Extra column")
        self.assertEqual(nodos["C000"]["path"], "Related Information › Context Information")
        self.assertEqual(nodos["C510"]["path"], "Instances › Data Value › Extra missing value")
        self.assertEqual(nodos["C720"]["note"], "Not shown in this view.")
        self.assertEqual(nodos["C720"]["detected_by"], "not_shown")
        self.assertEqual(nodos["C200"]["text_name"], "Column Set")

    def test_resultado_y_diccionario_usan_la_v02(self):
        f = ingles.fila("C221", "x")
        self.assertEqual((f["difference"], f["perspective"]), ("Extra column", "Schema"))
        self.assertEqual(ingles.fila("C000")["difference"], "Context Information")
        self.assertEqual(ingles.version(), "v0.2")
        d = diccionario()
        self.assertEqual(d["taxonomy_tree"]["C221"]["path"], "Schema › Columns Set › Columns › Extra column")
        self.assertIn("taxonomy v0.2", d["differences"]["code"])


if __name__ == "__main__":
    unittest.main()
