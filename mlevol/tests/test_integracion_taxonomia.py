"""Los códigos de la taxonomía v0.1 están en un solo sitio (mlevol/taxonomia.json): el agente y el informe común los
leen de ahí, y cambiar un código en el JSON cambia lo que sale."""
import json
import shutil
import textwrap
import unittest

import _integracion as I


class TestTaxonomia(unittest.TestCase):
    def test_claves_que_usa_el_codigo(self):
        t = json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))
        for k in ("externa", "interna", "ubicacion", "formato_tipo", "formato_config", "numerico_formato", "horizontal",
                  "vertical", "filas_anadidas", "filas_eliminadas", "sin_codigo", "sin_decidir"):
            self.assertIn(k, t["codigos"])
        for k in ("esquema", "documento", "arbol_v01", "codigo_filas", "elementos", "motivos", "como",
                  "nodo_fragmentos"):
            self.assertIn(k, t)
        for k in ("licencia", "idioma", "modalidad", "formato", "fuente", "separador", "split", "cita",
                  "otros_metadatos", "configuraciones", "lerobot_rutas", "tamano_real"):
            self.assertIn(k, t["elementos"])
        for n in t["arbol_v01"]:
            self.assertTrue({"codigo", "nombre", "padre", "dimension"} <= set(n), n)

    def test_valores_actuales(self):
        """Los valores de hoy (si los asesores los reorganizan, se cambian aquí y en el JSON)."""
        from agente import config, taxonomia
        self.assertEqual(config.COD["horizontal"], "C710")
        self.assertEqual(config.COD["sin_decidir"], "C000/C100")
        self.assertEqual(taxonomia.ruta_codigo("C710"), "Storage › Fragmentation (C700) › Horizontal (C710)")
        self.assertEqual(taxonomia.nombre_codigo("C000"), "C000 Context (External)")
        self.assertEqual(taxonomia.nombre_codigo("C100"), "C100 Semantics (Internal)")
        self.assertEqual(taxonomia.nombre_codigo("C610"), "C610 Storage location")
        self.assertEqual(taxonomia.codigo_v01({"elemento": "reorganizacion", "subtipo": "resharding"})[0], "C710")
        self.assertEqual(taxonomia.codigo_v01({"elemento": "fragmentos"})[0], "C421/C422 (Joan)")
        self.assertEqual(taxonomia.codigo_v01({"elemento": "licencia"})[0], "C000")

    def test_cambiar_un_codigo_en_el_json(self):
        """Con una copia del JSON donde C710 pasa a ser C799 y C000 pasa a ser C001 (MLEVOL_TAXONOMIA), cambian el
        agente (código, nodo, textos del informe) y el informe común, sin tocar nada más."""
        carpeta = I.carpeta_corta()
        try:
            t = json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))
            t["codigos"]["horizontal"], t["codigos"]["externa"] = "C799", "C001"
            for n in t["arbol_v01"]:
                n["codigo"] = {"C710": "C799", "C000": "C001"}.get(n["codigo"], n["codigo"])
            t["como"] = {{"C710": "C799", "C000": "C001"}.get(k, k): v for k, v in t["como"].items()}
            otra = carpeta / "taxonomia.json"
            otra.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
            script = textwrap.dedent("""
                import sys
                sys.path.insert(0, "mlevol")
                from agente import taxonomia
                from agente.informe.par import informe_par
                from integracion import informe
                cod, nodo, _ = taxonomia.codigo_v01({"elemento": "reorganizacion", "subtipo": "resharding"})
                print("NODO", cod, nodo)
                print("META", taxonomia.codigo_v01({"elemento": "licencia"})[0])
                r = {"par": "P", "repo": "o/d", "version_A": "a", "version_B": "b", "sha_A": "a", "sha_B": "b",
                     "backend": "ninguno", "modelo": None, "respuestas_A": None, "respuestas_B": None,
                     "cambios_c100": [], "otros_cambios_no_c100": [],
                     "descartados": [], "fragmentacion": {"A": [], "B": [], "vertical": [], "nuevas": []},
                     "datos_version": {"A": {}, "B": {}}}
                md = informe_par(r)
                print("MD_C001", "C001 Context (External)" in md, "C000 " in md)
                _, nombres = informe.cargar_taxonomia()
                print("INFORME", nombres.get("C799"), nombres.get("C710"))
            """)
            p = I.python("-c", script, env=I.entorno(MLEVOL_TAXONOMIA=str(otra)))
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            self.assertIn("NODO C799 Storage › Fragmentation (C700) › Horizontal (C799)", p.stdout)
            self.assertIn("META C001", p.stdout)
            self.assertIn("MD_C001 True False", p.stdout)
            self.assertIn("INFORME Horizontal None", p.stdout)
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
