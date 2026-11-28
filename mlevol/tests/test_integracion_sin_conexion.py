"""Punto de entrada sin conexión sobre la descarga de prueba_sep (fixtures/prueba_sep.zip, 4 pares, sin red).

Para cada par, el informe común tiene los códigos de Joan y los del agente, y no hay ningún intento de conexión.
"""
import json
import unittest

import _integracion as I


class TestPruebaSepSinConexion(unittest.TestCase):
    def setUp(self):
        self.carpeta = I.carpeta_corta()
        self.salida = I.extraer_prueba_sep(self.carpeta / "s")

    def tearDown(self):
        I.borrar(self.carpeta)

    def test_informe_comun_por_par(self):
        p = I.mlevol("--sin-conexion", "--salida", self.salida, "--backend", "ninguno", env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        filas = {f["par"]: f for f in I.leer_csv(self.salida / "informe_comun_sin_conexion.csv")}
        self.assertEqual(sorted(filas), sorted(I.ESPERADO_PRUEBA_SEP))
        for par, esperado in I.ESPERADO_PRUEBA_SEP.items():
            f = filas[par]
            for k, v in esperado.items():
                self.assertEqual(f[k], v, (par, k, f))
            self.assertEqual(f["estado_agente"], "ok", f)
            self.assertEqual(f["intentos_conexion"], "0", f)
            self.assertEqual(f["estado_descarga"], "completa", f)
            self.assertTrue(f["codigos_agente_todos"])
        # filas y columnas de cada versión (develop): Joan leyó J0001-J0003
        self.assertEqual((filas["J0001"]["n_rows_from"], filas["J0001"]["n_rows_to"]), ("84", "81"))
        self.assertEqual(filas["J0004"]["n_rows_to"], "")
        info = json.loads((self.salida / "informe_comun_sin_conexion.json").read_text(encoding="utf-8"))
        self.assertEqual(info["intentos_conexion"], 0)
        self.assertEqual(info["estados_joan"], {"absent_new": 1, "ok": 3})
        self.assertTrue((self.salida / "informe_comun_sin_conexion.md").exists())

    def test_dice_que_falta_un_archivo(self):
        """Si falta algo de la descarga, se avisa por par y archivo, y el intento de conexión se cuenta."""
        readme = self.salida / "agente" / "cache" / "J0002" / "B" / "meta" / "README.md"
        self.assertTrue(readme.exists())
        readme.unlink()
        p = I.mlevol("--sin-conexion", "--salida", self.salida, "--backend", "ninguno", env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 1, I.salida_de(p))
        self.assertIn("AVISO J0002: falta para analizarlo sin conexión", p.stdout)
        self.assertIn("agente B: meta README.md", p.stdout)
        filas = {f["par"]: f for f in I.leer_csv(self.salida / "informe_comun_sin_conexion.csv")}
        self.assertTrue(filas["J0002"]["estado_agente"].startswith("intento_de_conexion"), filas["J0002"])
        self.assertEqual(filas["J0001"]["estado_agente"], "ok")


if __name__ == "__main__":
    unittest.main()
