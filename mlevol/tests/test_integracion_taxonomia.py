"""Los códigos de la taxonomía están en un solo sitio (mlevol/taxonomia.json): el agente y el informe común los leen
de ahí, y cambiar un código en el JSON cambia lo que sale."""
import json
import shutil
import textwrap
import unittest

import _integracion as I


class TestTaxonomia(unittest.TestCase):
    def test_claves_que_usa_el_codigo(self):
        t = json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))
        for k in ("metadatos", "fragmentacion", "horizontal", "vertical", "filas_anadidas", "filas_eliminadas",
                  "sin_codigo"):
            self.assertIn(k, t["codigos"])
        for k in ("esquema", "nombres", "codigo_filas", "nodos", "nodo_temporal", "temporal_sub", "nodo_horizontal",
                  "nodo_vertical", "nodo_configuraciones", "nodo_filas_anadidas", "nodo_fuera", "arbol"):
            self.assertIn(k, t)
        for k in ("licencia", "idioma", "modalidad", "formato", "fuente", "separador", "split", "cita"):
            self.assertIn(k, t["nodos"])
        self.assertEqual(set(t["temporal_sub"]), {"periodo", "frecuencia", "muestreo"})

    def test_valores_actuales(self):
        """Los valores de hoy (si los asesores los reorganizan, se cambian aquí y en el JSON)."""
        from agente import config, taxonomia
        self.assertEqual(config.CODIGO, "C000")
        self.assertEqual(config.COD["horizontal"], "C110")
        self.assertEqual(taxonomia.C110, "Storage › Fragmentation › Horizontal (C110)")
        self.assertEqual(taxonomia.C120, "Storage › Fragmentation › Vertical (C120)")
        self.assertEqual(taxonomia.nodo_c000({"elemento": "reorganizacion"})[0], "C110")
        self.assertEqual(taxonomia.nodo_c000({"elemento": "fragmentos"})[0], "C421/C422 (Joan)")
        self.assertEqual(taxonomia.nodo_c000({"elemento": "licencia"}), ("C000", "License", "sí"))
        self.assertEqual(taxonomia.ARBOL[-2][0], taxonomia.C110)

    def test_cambiar_un_codigo_en_el_json(self):
        """Con una copia del JSON donde C110 pasa a ser C199 y C000 pasa a ser C001 (MLEVOL_TAXONOMIA), cambian el
        agente (código, nodo, textos del informe) y el informe común, sin tocar nada más."""
        carpeta = I.carpeta_corta()
        try:
            t = json.loads((I.MLEVOL / "taxonomia.json").read_text(encoding="utf-8"))
            t["codigos"]["horizontal"], t["codigos"]["metadatos"] = "C199", "C001"
            otra = carpeta / "taxonomia.json"
            otra.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
            script = textwrap.dedent("""
                import sys
                sys.path.insert(0, "mlevol")
                from agente import taxonomia
                from agente.informe.par import informe_par
                from integracion import informe
                cod, nodo, _ = taxonomia.nodo_c000({"elemento": "reorganizacion"})
                print("NODO", cod, nodo)
                print("META", taxonomia.nodo_c000({"elemento": "licencia"})[0])
                r = {"par": "P", "repo": "o/d", "version_A": "a", "version_B": "b", "sha_A": "a", "sha_B": "b",
                     "backend": "ninguno", "modelo": None, "respuestas_A": None, "respuestas_B": None,
                     "cambios_c100": [], "otros_cambios_no_c100": [],
                     "descartados": [], "fragmentacion": {"A": [], "B": [], "C120": [], "nuevas": []},
                     "datos_version": {"A": {}, "B": {}}}
                md = informe_par(r)
                print("MD_C001", "Dataset metadata (C001)" in md, "C000" in md)
                _, nombres = informe.cargar_taxonomia()
                print("INFORME", nombres.get("C199"), nombres.get("C110"))
            """)
            p = I.python("-c", script, env=I.entorno(MLEVOL_TAXONOMIA=str(otra)))
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            self.assertIn("NODO C199 Storage › Fragmentation › Horizontal (C199)", p.stdout)
            self.assertIn("META C001", p.stdout)
            self.assertIn("MD_C001 True False", p.stdout)
            self.assertIn("INFORME Storage › Fragmentation › Horizontal None", p.stdout)
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
