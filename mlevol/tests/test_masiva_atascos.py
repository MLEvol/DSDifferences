"""Descarga masiva: que un par no atasque `procesar` (8-dic, el par M00004_0004 con 25 018 archivos).

Sin red: una "Joan" y un descargador falsos (tests/_masiva_falsa.py) con el flujo común de verdad de la descarga
(descarga.ControlPar: restos de un corte, previsión, tope de archivos, Vigilante, peticiones).
  - tope de archivos por par (método): el par no se baja y queda `demasiados_archivos`, intentado;
  - tope de tiempo por par (ejecución): queda `tiempo_agotado`, sin restos, y el bloque sigue;
  - PARAR a mitad de un par: el par no se apunta y se repite entero al reanudar;
  - Ctrl-C a mitad de un par: al reanudar se borran sus restos y los pares anteriores no se repiten;
  - el caso del servidor: config.json sin max_archivos_par y un par enorme cortado con Ctrl-C;
  - tiempos_descarga.csv con la cabecera de antes; `estado` con los estados y las peticiones nuevas.
"""
import json
import unittest
from collections import Counter

import _integracion as I
import _masiva_falsa as F
from integracion import comun, descarga, masiva


class TestAtascos(unittest.TestCase):
    GRANDE, OTRO = "M00000_0003", "M00000_0002"

    def setUp(self):
        self.raiz = I.carpeta_corta("mlv_ata_")
        self.info = F.poblacion(self.raiz, 250)            # 3 bloques de 100
        self.orden = F.orden(self.raiz, self.info)
        self.bajadas = Counter()

    def tearDown(self):
        I.borrar(self.raiz)

    def correr(self, J=None, archivos=None, al_archivo=None, reloj=None, contador=None, prever=None, **k):
        archivos = archivos or {}
        return masiva.procesar(self.raiz, F.opciones(reloj=reloj, **k), J or F.joan_falsa(),
                               F.creador(self.raiz, self.bajadas, archivos=archivos, al_archivo=al_archivo,
                                         reloj=reloj, contador=contador),
                               registro=F.nada, prever=prever or F.prevision(archivos))

    def tiempos(self, k=0):
        return {r["par"]: r for r in comun.leer_csv(masiva.carpeta_bloque(self.raiz, k) / "descarga" /
                                                     "tiempos_descarga.csv")}

    def todos_los_pares(self):
        out = []
        for k in range(3):
            out += [q["par"] for q in comun.leer_csv(masiva.carpeta_bloque(self.raiz, k) / "pares.csv")]
        return out

    def agente(self, par, k=0):
        return masiva.carpeta_bloque(self.raiz, k) / "agente" / "cache" / par

    def config(self):
        return json.loads((self.raiz / "config.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ tope de archivos
    def test_tope_de_archivos(self):
        codigo, motivo = self.correr(archivos={self.GRANDE: 50}, max_archivos_par=10)
        self.assertEqual((codigo, motivo), (0, "lista completa"))
        t = self.tiempos()
        self.assertEqual(t[self.GRANDE]["estado_descarga"], "demasiados_archivos")
        self.assertEqual(t[self.GRANDE]["estado_joan"], "demasiados_archivos")
        self.assertEqual(t[self.GRANDE]["archivos_previstos"], "51")
        self.assertIn("51 archivos previstos", t[self.GRANDE]["error"])
        self.assertNotIn(self.GRANDE, self.bajadas)              # no se pidió nada
        self.assertFalse(self.agente(self.GRANDE).exists())
        self.assertEqual(sorted(self.bajadas), sorted(set(self.todos_los_pares()) - {self.GRANDE}))
        man = json.loads((masiva.carpeta_bloque(self.raiz, 0) / "descarga" / "manifiesto.json").read_text("utf-8"))
        self.assertEqual(man["pares"][self.GRANDE]["agente"], {"aplica": False, "motivo": "demasiados_archivos"})
        self.assertEqual(self.config()["max_archivos_par"], 10)
        e = masiva.calcular_estado(self.raiz)
        self.assertEqual((e["demasiados_archivos"], e["tiempo_agotado"]), (1, 0))
        self.assertIn("demasiados_archivos 1 (tope 10)", masiva.texto_estado(e))
        hecho = json.loads((masiva.carpeta_bloque(self.raiz, 0) / "HECHO.json").read_text(encoding="utf-8"))
        self.assertEqual(hecho["descarga"]["estados_descarga"]["demasiados_archivos"], 1)

    def test_el_tope_es_del_metodo(self):
        self.correr(max_bloques=1)
        self.assertEqual(self.config()["max_archivos_par"], 5000)             # el de por defecto
        with self.assertRaises(masiva.ErrorMasiva) as e:
            self.correr(max_archivos_par=10)
        self.assertEqual(e.exception.codigo, masiva.CONFIG)

    # ------------------------------------------------------------------ tope de tiempo
    def test_tope_de_tiempo(self):
        reloj = F.RelojFalso()
        codigo, motivo = self.correr(archivos={self.OTRO: 30}, reloj=reloj, max_seg_par=10)
        self.assertEqual((codigo, motivo), (0, "lista completa"))
        t = self.tiempos()
        self.assertEqual(t[self.OTRO]["estado_descarga"], "tiempo_agotado")
        self.assertEqual(t[self.OTRO]["estado_agente"], "tiempo_agotado")
        self.assertIn("--max-seg-par", t[self.OTRO]["error"])
        self.assertFalse(self.agente(self.OTRO).exists())        # sin restos
        man = json.loads((masiva.carpeta_bloque(self.raiz, 0) / "descarga" / "manifiesto.json").read_text("utf-8"))
        self.assertEqual(man["pares"][self.OTRO]["agente"]["motivo"], "tiempo_agotado")
        self.assertEqual(set(self.bajadas.values()), {1})       # se intentó una vez y el bloque siguió
        self.assertTrue((masiva.carpeta_bloque(self.raiz, 2) / "HECHO.json").exists())
        self.assertEqual(masiva.calcular_estado(self.raiz)["tiempo_agotado"], 1)
        self.correr(archivos={self.OTRO: 30}, reloj=reloj, max_seg_par=10)       # reanudar: no se repite
        self.assertEqual(self.bajadas[self.OTRO], 1)

    def test_sin_tope_de_tiempo(self):
        self.correr(archivos={self.OTRO: 30}, reloj=F.RelojFalso(), max_seg_par=0, max_bloques=1)
        self.assertEqual(self.tiempos()[self.OTRO]["estado_descarga"], "completa")
        self.assertEqual(len(list((self.agente(self.OTRO) / "A" / "datos").glob("f*.csv"))), 30)

    # ------------------------------------------------------------------ PARAR y Ctrl-C a mitad de un par
    def test_parar_a_mitad_de_un_par(self):
        al = {self.OTRO: (3, lambda: (self.raiz / "PARAR").touch())}
        codigo, motivo = self.correr(archivos={self.OTRO: 10}, al_archivo=al)
        self.assertEqual((codigo, motivo), (0, "PARAR"))
        self.assertFalse((self.raiz / "PARAR").exists())
        t = self.tiempos()
        self.assertIn("M00000_0001", t)
        self.assertNotIn(self.OTRO, t)                          # no se apunta: se repetirá
        self.assertFalse(self.agente(self.OTRO).exists())
        self.assertFalse((masiva.carpeta_bloque(self.raiz, 0) / "HECHO.json").exists())
        self.correr(archivos={self.OTRO: 10})                   # reanudar
        self.assertEqual(self.tiempos()[self.OTRO]["estado_descarga"], "completa")
        self.assertEqual(self.bajadas[self.OTRO], 2)
        self.assertEqual(self.bajadas["M00000_0001"], 1)
        self.assertEqual(len(list((self.agente(self.OTRO) / "A" / "datos").glob("f*.csv"))), 10)
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 250)

    def test_reanudar_un_bloque_con_un_par_a_medias(self):
        def corte():
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.correr(archivos={self.OTRO: 10}, al_archivo={self.OTRO: (4, corte)})
        restos = self.agente(self.OTRO)
        self.assertTrue((restos / descarga.MARCA_EN_CURSO).exists())
        self.assertEqual(len(list((restos / "A" / "datos").glob("f*.csv"))), 4)      # a medias
        (restos / "A" / "datos" / "f9.csv").write_text("basura", encoding="utf-8")   # un archivo a medias
        self.correr(archivos={self.OTRO: 10})                  # reanudar
        t = self.tiempos()
        self.assertEqual(t[self.OTRO]["estado_descarga"], "completa")
        self.assertIn("restos", t[self.OTRO]["error"])
        self.assertFalse((restos / descarga.MARCA_EN_CURSO).exists())
        self.assertEqual((restos / "A" / "datos" / "f9.csv").read_text(encoding="utf-8"), "x\n")
        self.assertEqual(self.bajadas["M00000_0001"], 1)        # los anteriores no se repiten
        self.assertEqual(self.bajadas[self.OTRO], 2)
        self.assertEqual(len(t), len(comun.leer_csv(masiva.carpeta_bloque(self.raiz, 0) / "pares.csv")))

    # ------------------------------------------------------------------ el caso del servidor (8-dic)
    def quitar_tope_de_config(self):
        cfg = self.config()
        cfg.pop("max_archivos_par")
        (self.raiz / "config.json").write_text(json.dumps(cfg), encoding="utf-8")

    def test_caso_del_servidor(self):
        """Carpeta empezada sin max_archivos_par; un par enorme se corta con Ctrl-C. Al relanzar con el código
        nuevo: se añade el tope tras comprobar los pares ya intentados, el par queda demasiados_archivos sin volver a
        bajarse, y los anteriores no se repiten."""
        def corte():
            raise KeyboardInterrupt
        archivos = {self.GRANDE: 500}
        with self.assertRaises(KeyboardInterrupt):
            self.correr(archivos=archivos, al_archivo={self.GRANDE: (20, corte)}, max_archivos_par=0)
        self.quitar_tope_de_config()
        antes = dict(self.bajadas)
        codigo, motivo = self.correr(archivos=archivos, max_archivos_par=10)
        self.assertEqual((codigo, motivo), (0, "lista completa"))
        cfg = self.config()
        self.assertEqual(cfg["max_archivos_par"], 10)
        ag = cfg["parametros_agregados"]["max_archivos_par"]
        self.assertEqual(ag["pares_comprobados"], 2)            # M00000_0001 y M00000_0002, ya intentados
        self.assertEqual(ag["max_archivos_previstos"], 3)
        self.assertEqual(ag["bloques"], [0])
        t = self.tiempos()
        self.assertEqual(t[self.GRANDE]["estado_descarga"], "demasiados_archivos")
        self.assertIn("restos", t[self.GRANDE]["error"])
        self.assertFalse(self.agente(self.GRANDE).exists())    # sus restos se borraron
        self.assertEqual(self.bajadas[self.GRANDE], antes[self.GRANDE])     # no se volvió a bajar
        for par in ("M00000_0001", self.OTRO):
            self.assertEqual(self.bajadas[par], 1)
        self.assertEqual(masiva.prefijo_alcanzado(self.raiz, 250, 100), 250)

    def test_no_se_anade_el_tope_si_cambia_lo_hecho(self):
        self.correr(archivos={self.GRANDE: 50}, max_archivos_par=0, max_bloques=1)
        self.assertEqual(self.tiempos()[self.GRANDE]["estado_descarga"], "completa")
        self.quitar_tope_de_config()
        antes = (self.raiz / "config.json").read_bytes()
        with self.assertRaises(masiva.ErrorMasiva) as e:
            self.correr(archivos={self.GRANDE: 50}, max_archivos_par=10)
        self.assertEqual(e.exception.codigo, masiva.CONFIG)
        self.assertIn(self.GRANDE, str(e.exception))
        self.assertEqual((self.raiz / "config.json").read_bytes(), antes)
        self.correr(archivos={self.GRANDE: 50}, max_archivos_par=0)          # con 0 (sin tope) sí sigue
        self.assertEqual(self.config()["max_archivos_par"], 0)

    def test_sin_arbol_no_se_anade(self):
        self.correr(max_archivos_par=0, max_bloques=1)
        self.quitar_tope_de_config()

        def sin_arbol(carpeta, q):
            raise FileNotFoundError("falta el árbol")
        with self.assertRaises(masiva.ErrorMasiva):
            self.correr(max_archivos_par=10, prever=sin_arbol)
        self.assertNotIn("max_archivos_par", self.config())

    # ------------------------------------------------------------------ CSV de antes y estado
    def test_cabecera_antigua_de_tiempos(self):
        self.correr(max_pares=2)
        ruta = masiva.carpeta_bloque(self.raiz, 0) / "descarga" / "tiempos_descarga.csv"
        viejas = [c for c in descarga.CAMPOS if c not in ("archivos_previstos_joan", "bytes_previstos_joan",
                                                           "archivos_previstos_agente", "bytes_previstos_agente",
                                                           "archivos_previstos", "peticiones")]
        comun.escribir_csv(ruta, comun.leer_csv(ruta), viejas)  # como lo dejó el código de antes
        self.correr()
        with open(ruta, encoding="utf-8") as f:
            self.assertEqual(f.readline().strip().split(","), descarga.CAMPOS)
        filas = comun.leer_csv(ruta)
        self.assertTrue(all(r["par"].startswith("M00000_") for r in filas))
        self.assertTrue(all(r["estado_descarga"] == "completa" for r in filas))
        self.assertEqual([r["archivos_previstos"] for r in filas[:2]], ["", ""])     # las viejas, vacías
        self.assertTrue(all(r["archivos_previstos"] == "3" for r in filas[2:]))

    def test_estado_peticiones_de_la_descarga(self):
        contador = [0]
        self.correr(contador=contador, archivos={self.OTRO: 7}, max_bloques=1)
        t = self.tiempos()
        self.assertEqual(t[self.OTRO]["peticiones"], "7")
        self.assertEqual(t["M00000_0001"]["peticiones"], "2")
        e = masiva.calcular_estado(self.raiz)
        self.assertIsNotNone(e["peticiones"]["descarga_por_min"])
        self.assertEqual(e["peticiones"]["bloques_sin_peticiones_de_descarga"], [])
        self.assertIn("Peticiones del limitador", masiva.texto_estado(e))
        hecho = json.loads((masiva.carpeta_bloque(self.raiz, 0) / "HECHO.json").read_text(encoding="utf-8"))
        self.assertEqual(hecho["descarga"]["peticiones"], contador[0])

    def test_prever_por_bloques(self):
        self.correr(archivos={self.GRANDE: 50}, max_archivos_par=10, max_bloques=1)
        filas = masiva.previsiones(self.raiz, F.prevision({self.GRANDE: 50}), [0])
        grandes = [f for f in filas if f["archivos_total"] > 10]
        self.assertEqual([(f["par"], f["estado_descarga"]) for f in grandes], [(self.GRANDE, "demasiados_archivos")])


class TestVigilante(unittest.TestCase):
    def test_tiempo_y_parar(self):
        reloj = F.RelojFalso()
        carpeta = I.carpeta_corta("mlv_vig_")
        try:
            v = descarga.Vigilante(5, carpeta / "PARAR", reloj)
            v.comprobar()
            reloj.avanzar(6)
            with self.assertRaises(descarga.ParCortado) as e:
                v.comprobar()
            self.assertEqual(e.exception.motivo, "tiempo_agotado")
            self.assertEqual(str(e.exception), "tiempo_agotado")          # sin números ("429" reintentaría)
            (carpeta / "PARAR").touch()
            with self.assertRaises(descarga.ParCortado) as e:
                descarga.Vigilante(None, carpeta / "PARAR", reloj).comprobar()
            self.assertEqual(e.exception.motivo, "parar")
            descarga.Vigilante(0, None, reloj).comprobar()               # sin topes
            self.assertFalse(issubclass(descarga.ParCortado, Exception))   # no se lo traga un except Exception
        finally:
            I.borrar(carpeta)


if __name__ == "__main__":
    unittest.main()
