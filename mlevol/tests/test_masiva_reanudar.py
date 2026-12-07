"""Descarga masiva: procesar por bloques y reanudar sin repetir ni saltar datasets (masiva.procesar). Sin red: una
"Joan" y un descargador falsos (tests/_masiva_falsa.py) con la descarga real par a par (descarga.ejecutar_descarga).
"""
import unittest
from collections import Counter

import _integracion as I
import _masiva_falsa as F
from integracion import comun, masiva


class TestReanudar(unittest.TestCase):
    def setUp(self):
        self.raiz = I.carpeta_corta("mlv_mas_")
        self.info = F.poblacion(self.raiz, 250)            # 3 bloques de 100: 100, 100, 50
        self.orden = F.orden(self.raiz, self.info)
        self.bajadas = Counter()

    def tearDown(self):
        I.borrar(self.raiz)

    def correr(self, J, **k):
        return masiva.procesar(self.raiz, F.opciones(**k), J, F.creador(self.raiz, self.bajadas), registro=F.nada)

    def comprobar_completo(self):
        """Cada posición del orden exactamente una vez, en orden, y cada par bajado una sola vez."""
        self.assertEqual(F.informe_total(self.raiz), self.orden)
        pares = []
        for k in range(3):
            pares += [q["par"] for q in comun.leer_csv(masiva.carpeta_bloque(self.raiz, k) / "pares.csv")]
        self.assertTrue(pares)
        self.assertEqual(sorted(self.bajadas), sorted(pares))
        self.assertEqual(set(self.bajadas.values()), {1})
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 250)
        esperados = sum(F.elegible(d) for d in self.orden)
        self.assertEqual(len(pares), 2 * esperados)          # 3 versiones -> 2 pares por elegible

    def test_completo_de_una_vez(self):
        codigo, motivo = self.correr(F.joan_falsa())
        self.assertEqual((codigo, motivo), (0, "lista completa"))
        self.comprobar_completo()
        for k in range(3):
            self.assertTrue((masiva.carpeta_bloque(self.raiz, k) / "HECHO.json").exists())

    def test_versiones_en_el_orden_de_los_elegibles_con_hilos(self):
        self.correr(F.joan_falsa(), hilos=4, max_bloques=1)
        b = masiva.carpeta_bloque(self.raiz, 0)
        elegibles = [r["dataset_id"] for r in comun.leer_csv(b / "eligibility_report.csv") if r["eligible"] == "True"]
        vistos = []
        for v in comun.leer_csv(b / "versions.csv"):
            if not vistos or vistos[-1] != v["dataset_id"]:
                vistos.append(v["dataset_id"])
        self.assertEqual(vistos, elegibles)

    def test_parar_en_la_fase_1(self):
        primero = next(d for d in self.orden[:100] if F.elegible(d))
        J = F.joan_falsa(al_versionar={primero: lambda: (self.raiz / "PARAR").touch()})
        codigo, motivo = self.correr(J, hilos=1)
        self.assertEqual((codigo, motivo), (0, "PARAR"))
        self.assertFalse((masiva.carpeta_bloque(self.raiz, 0) / "fase01.json").exists())   # se rehará entero
        self.assertEqual(sum(self.bajadas.values()), 0)
        self.correr(J)
        self.comprobar_completo()

    def test_corte_a_mitad_de_bloque(self):
        J = F.joan_falsa(cortar_en=self.orden[149])               # bloque 1, a mitad
        with self.assertRaises(KeyboardInterrupt):
            self.correr(J)
        self.assertTrue((masiva.carpeta_bloque(self.raiz, 0) / "HECHO.json").exists())
        self.assertFalse((masiva.carpeta_bloque(self.raiz, 1) / "fase01.json").exists())
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 100)
        bajadas_bloque0 = dict(self.bajadas)
        codigo, _ = self.correr(J)                                # reanudar
        self.assertEqual(codigo, 0)
        self.comprobar_completo()
        for par, n in bajadas_bloque0.items():                    # lo del bloque 0 no se repite
            self.assertEqual(self.bajadas[par], n)
        self.assertTrue(all(J.es.llamadas[d] == 1 for d in self.orden[:100]))

    def test_parar_y_max_pares(self):
        J = F.joan_falsa(al_llegar={self.orden[120]: lambda: (self.raiz / "PARAR").touch()})
        codigo, motivo = self.correr(J, hilos=1)
        self.assertEqual((codigo, motivo), (0, "PARAR"))
        self.assertFalse((self.raiz / "PARAR").exists())
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 100)
        codigo, motivo = self.correr(J, max_pares=1)               # cambia la ejecución, no el método: se puede
        self.assertEqual(motivo, "--max-pares 1")
        self.assertEqual(sum(self.bajadas.values()), sum(1 for d in self.orden[:100] if F.elegible(d)) * 2 + 1)
        self.correr(J, hilos=3)
        self.comprobar_completo()

    def test_hasta_y_max_bloques(self):
        J = F.joan_falsa()
        self.assertEqual(self.correr(J, max_bloques=1)[1], "--max-bloques 1")
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 100)
        self.assertIn("--hasta 150", self.correr(J, hasta=150)[1])
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 200)

    def test_espacio(self):
        codigo, motivo = self.correr(F.joan_falsa(), min_libre_gb=1e12)
        self.assertEqual(codigo, masiva.ESPACIO)
        self.assertFalse((self.raiz / "bloques").exists())

    def test_metodo_fijo_y_ejecucion_libre(self):
        J = F.joan_falsa()
        self.correr(J, max_bloques=1)
        with self.assertRaises(masiva.ErrorMasiva) as e:
            self.correr(J, tamano_bloque=50)
        self.assertEqual(e.exception.codigo, masiva.CONFIG)
        with self.assertRaises(masiva.ErrorMasiva):
            self.correr(J, horas=6.0)
        self.assertEqual(self.correr(J, hilos=4, pausa_seg=0.0, max_peticiones_min=60, tamano_bloque=None,
                                     horas=None)[0], 0)
        self.comprobar_completo()

    def test_reintento_de_errores_de_limite(self):
        malos = self.orden[3:6]
        J = F.joan_falsa(errores=malos)
        self.correr(J)
        informe = {r["dataset_id"]: r for r in comun.leer_csv(masiva.carpeta_bloque(self.raiz, 0) /
                                                               "eligibility_report.csv")}
        for d in malos:
            self.assertEqual(J.es.llamadas[d], 2)
            self.assertEqual(informe[d]["status"], "classified")
        self.comprobar_completo()

    def test_cerrojo(self):
        with masiva.Cerrojo(self.raiz):
            with self.assertRaises(masiva.ErrorMasiva) as e:
                with masiva.Cerrojo(self.raiz):
                    pass
            self.assertEqual(e.exception.codigo, masiva.CERROJO)
        self.assertFalse((self.raiz / "EN_CURSO.lock").exists())
        (self.raiz / "EN_CURSO.lock").write_text('{"pid": 1, "maquina": "otra"}', encoding="utf-8")
        with masiva.Cerrojo(self.raiz, forzar=True):
            pass

    def test_estado(self):
        J = F.joan_falsa()
        self.correr(J, max_bloques=2)
        e = masiva.calcular_estado(self.raiz, (150, 1000))
        self.assertEqual(e["prefijo"], 200)
        self.assertEqual(e["bloques_hechos"], 2)
        self.assertEqual(e["datasets_clasificados"], 200)
        eleg = sum(F.elegible(d) for d in self.orden[:200])
        self.assertEqual((e["elegibles"], e["pares"], e["pares_descargados"]), (eleg, 2 * eleg, 2 * eleg))
        self.assertIsNotNone(e["ritmo"]["global_s_por_dataset"])
        objetivos = {p["objetivo"]: p for p in e["previsiones"]}
        self.assertEqual(sorted(objetivos), [150, 250])          # 1000 > total: se queda en el total
        self.assertEqual(objetivos[150]["faltan_datasets"], 0)
        self.assertEqual(objetivos[250]["faltan_datasets"], 50)
        self.assertIsNotNone(objetivos[250]["dias"])
        texto = masiva.texto_estado(e)
        self.assertIn("Prefijo alcanzado (procesado, sin huecos): 200", texto)


if __name__ == "__main__":
    unittest.main()
