"""estimar_total.py: escenario 3 (modelo solo con texto de metadatos cambiado) y horas de GPU, con datos sintéticos.

  - funciones puras: escenario_3, seg_modelo_por_par, gpu_escenario_3, horas_gpu, fraccion_texto_cambiado,
    respuesta_reutilizada (filas con usa_modelo = sí y seg_modelo ≈ 0: no cuentan);
  - una ejecución completa sobre una medición sintética en una carpeta temporal: con mixto medido, sin mixto
    (f de la propia medición) y con CSV antiguos (sin las columnas nuevas).
"""
import contextlib
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SERVIDOR = Path(__file__).resolve().parents[1] / "servidor"
if str(SERVIDOR) not in sys.path:
    sys.path.insert(0, str(SERVIDOR))

import estimar_total as et  # noqa: E402

CAMPOS_AGENTE = ["par", "repo", "version_a", "version_b", "backend", "modelo", "estado_joan", "origen",
                 "horas_entre", "recolectado_ahora", "seg_recolectar", "seg_analizar", "seg_total", "estado",
                 "error", "n_cambios", "fecha", "texto_metadatos_cambia", "usa_modelo", "seg_modelo"]
NUEVAS = ("texto_metadatos_cambia", "usa_modelo", "seg_modelo")


class TestFunciones(unittest.TestCase):
    def test_escenario_3(self):
        self.assertEqual(et.escenario_3(10.0, 100.0, None, 0.2), (28.0, "f"))      # 0,2·100 + 0,8·10
        self.assertEqual(et.escenario_3(10.0, 100.0, 30.0, 0.2), (30.0, "medido"))  # mixto medido manda
        self.assertEqual(et.escenario_3(10.0, None, None, 0.2), (None, None))
        self.assertEqual(et.escenario_3(10.0, 100.0, None, None), (None, None))
        self.assertEqual(et.escenario_3(10.0, 100.0, None, 0.0), (10.0, "f"))
        self.assertEqual(et.escenario_3(10.0, 100.0, None, 1.0), (100.0, "f"))

    def test_segundos_de_modelo_y_horas_de_gpu(self):
        self.assertEqual(et.seg_modelo_por_par([5.0, 15.0]), (10.0, "medido"))
        self.assertEqual(et.seg_modelo_por_par([], 50.0, 20.0), (30.0, "aprox"))
        self.assertEqual(et.seg_modelo_por_par([], 10.0, 20.0), (0.0, "aprox"))     # nunca negativo
        self.assertEqual(et.seg_modelo_por_par([], None, 20.0), (None, None))
        self.assertEqual(et.gpu_escenario_3([0.0, 0.0, 12.0], 10.0, 0.5), (4.0, "medido"))
        self.assertEqual(et.gpu_escenario_3([], 10.0, 0.25), (2.5, "f"))
        self.assertEqual(et.gpu_escenario_3([], None, 0.25), (None, None))
        self.assertEqual(et.horas_gpu(3600, 2.0), 2.0)
        self.assertIsNone(et.horas_gpu(3600, None))

    def test_fraccion_texto_cambiado(self):
        m1 = {"etiqueta": "a", "agente": [
            {"par": "J1", "estado": "ok", "texto_metadatos_cambia": "sí"},
            {"par": "J1", "estado": "ok", "texto_metadatos_cambia": "sí"},     # otro backend, mismo par
            {"par": "J2", "estado": "ok", "texto_metadatos_cambia": "no"},
            {"par": "J3", "estado": "error", "texto_metadatos_cambia": ""},
            {"par": "J4", "estado": "ok", "texto_metadatos_cambia": ""}],      # fila antigua: no cuenta
            "agente_off": [{"par": "J5", "estado": "ok", "texto_metadatos_cambia": "no"}]}
        m2 = {"etiqueta": "b", "agente": [{"par": "J1", "estado": "ok", "texto_metadatos_cambia": "no"}],
              "agente_off": []}
        v = et.fraccion_texto_cambiado([m1, m2])
        self.assertEqual(sorted(v), [0, 0, 0, 1])                             # a/J1 sí; a/J2, a/J5, b/J1 no
        self.assertEqual(et.fraccion_texto_cambiado([{"etiqueta": "c", "agente": [], "agente_off": []}]), [])

    def test_respuesta_reutilizada(self):
        """usa_modelo = sí con seg_modelo ≈ 0 (< 0,5 s): el modelo no se llamó (respuestas de la caché) -> no cuenta."""
        self.assertTrue(et.respuesta_reutilizada({"usa_modelo": "sí", "seg_modelo": "0"}))
        self.assertTrue(et.respuesta_reutilizada({"usa_modelo": "sí", "seg_modelo": "0.0"}))
        self.assertTrue(et.respuesta_reutilizada({"usa_modelo": "sí", "seg_modelo": "0.002"}))  # srv_a_fork, 1-dic
        self.assertFalse(et.respuesta_reutilizada({"usa_modelo": "sí", "seg_modelo": "0.6"}))
        self.assertFalse(et.respuesta_reutilizada({"usa_modelo": "sí", "seg_modelo": "12.3"}))
        self.assertFalse(et.respuesta_reutilizada({"usa_modelo": "no", "seg_modelo": "0"}))      # ninguno / mixto sin modelo
        self.assertFalse(et.respuesta_reutilizada({"usa_modelo": "", "seg_modelo": ""}))         # fila antigua
        self.assertFalse(et.respuesta_reutilizada({"usa_modelo": "sí", "seg_modelo": ""}))
        self.assertFalse(et.respuesta_reutilizada({}))

    def test_tiempos_agente_salta_respuestas_reutilizadas(self):
        """Medición separada (como srv_a_fork el 1-dic): ollama del 25-nov y, detrás, 'ollama --rehacer' con las
        respuestas reutilizadas. Cuenta la del 25-nov; mixto (con modelo de verdad) no se toca."""
        viejo = {"par": "J1", "backend": "ollama", "modelo": "q", "estado": "ok", "seg_analizar": "11",
                 "texto_metadatos_cambia": "", "usa_modelo": "", "seg_modelo": ""}
        reut = {**viejo, "seg_analizar": "0.3", "texto_metadatos_cambia": "sí", "usa_modelo": "sí", "seg_modelo": "0.001"}
        mixto = {**viejo, "backend": "mixto", "seg_analizar": "12", "texto_metadatos_cambia": "sí",
                 "usa_modelo": "sí", "seg_modelo": "10"}
        solo_reut = {**reut, "par": "J2"}
        m = {"agente_off": [viejo, reut, mixto, solo_reut], "agente": [],
             "descarga": {"J1": {"estado_agente": "ok", "seg_agente": "5"},
                          "J2": {"estado_agente": "ok", "seg_agente": "5"}}}
        out, err, intentos = et.tiempos_agente([m], "ollama")
        self.assertEqual([(x["an"], x["total"], x["seg_modelo"]) for x in out], [(11.0, 16.0, None)])  # J2 no entra
        self.assertEqual((err, intentos), (0, 0))
        out3, _, _ = et.tiempos_agente([m], "mixto")
        self.assertEqual([(x["an"], x["seg_modelo"]) for x in out3], [(12.0, 10.0)])
        self.assertEqual(et.filas_reutilizadas([m]), 2)


class TestEjecucion(unittest.TestCase):
    """estimar_total.py entero sobre una medición sintética: 4 datasets, 4 pares (1 por dataset)."""

    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="estimar_"))
        m = self.raiz / "sint"
        (m / "agente").mkdir(parents=True)
        fases = {"modo": "embudo", "umbral_h": 24.0, "max_dataset_mb": 500.0, "max_commits": 50,
                 "hilos_elegibilidad": 1, "seed": 42, "duraciones_fases_s": {},
                 "funnel_summary": {"population_scanned": 100, "duration_sampling_s": 10.0,
                                    "duration_eligibility_s": 4.0},
                 "elegibles": {"con_base": 4, "con_umbral": 4, "solo_con_base": 0,
                               "por_criterio_base": {"A": 4, "B": 0}, "por_criterio_umbral": {"A": 4, "B": 0}}}
        (m / "fases_joan.json").write_text(json.dumps(fases), encoding="utf-8")
        tj = [{"fase": "elegibilidad", "dataset_id": f"o/d{i}", "segundos": "1", "criterio_6h": "A",
               "criterio_umbral": "A", "estado": "ok"} for i in range(4)]
        tj += [{"fase": "versiones", "dataset_id": f"o/d{i}", "segundos": "2", "estado": "ok"} for i in range(4)]
        tj += [{"fase": "par", "dataset_id": f"o/d{i}", "segundos": "3", "estado": "ok"} for i in range(4)]
        self.escribir(m / "tiempos_joan.csv", tj, ["fase", "dataset_id", "segundos", "criterio_6h",
                                                   "criterio_umbral", "estado"])
        self.escribir(m / "pares_joan.csv",
                      [{"par": f"J{i}", "repo": f"o/d{i}", "version_a": "a", "version_b": "b", "estado_joan": "ok",
                        "origen": "tag", "horas_entre": "48"} for i in range(4)],
                      ["par", "repo", "version_a", "version_b", "estado_joan", "origen", "horas_entre"])
        # agente: ninguno 1+1 s; ollama 1+11 s (10 s de modelo); texto cambiado solo en J0 -> f = 1/4
        filas = []
        for i in range(4):
            base = {"par": f"J{i}", "repo": f"o/d{i}", "estado": "ok", "recolectado_ahora": "True",
                    "seg_recolectar": "1", "texto_metadatos_cambia": "sí" if i == 0 else "no"}
            filas.append({**base, "backend": "ninguno", "modelo": "", "seg_analizar": "1", "usa_modelo": "no",
                          "seg_modelo": "0"})
            filas.append({**base, "backend": "ollama", "modelo": "qwen2.5:7b", "seg_analizar": "11",
                          "usa_modelo": "sí", "seg_modelo": "10", "recolectado_ahora": "False"})
        self.filas_agente = filas
        self.mixto = [{"par": f"J{i}", "repo": f"o/d{i}", "estado": "ok", "recolectado_ahora": "False",
                       "seg_recolectar": "0", "backend": "mixto", "modelo": "qwen2.5:7b",
                       "seg_analizar": "12" if i == 0 else "1", "texto_metadatos_cambia": "sí" if i == 0 else "no",
                       "usa_modelo": "sí" if i == 0 else "no", "seg_modelo": "10" if i == 0 else "0"}
                      for i in range(4)]
        self.m = m

    def tearDown(self):
        shutil.rmtree(self.raiz, ignore_errors=True)

    @staticmethod
    def escribir(ruta, filas, campos):
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
            w.writeheader()
            w.writerows(filas)

    def estimar(self, filas, campos=CAMPOS_AGENTE):
        self.escribir(self.m / "agente" / "tiempos_agente.csv", filas, campos)
        salida = self.raiz / "estimacion.md"
        argv = ["estimar_total.py", "--embudo", "sint", "--raiz-mediciones", str(self.raiz), "--salida", str(salida),
                "--n-datasets", "3600", "--paralelo", "1"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(et, "referencia_estimar_servidor", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            et.main()
        return salida.read_text(encoding="utf-8")

    @staticmethod
    def fila(texto, empieza):
        return next(l for l in texto.splitlines() if l.startswith(empieza))

    def test_sin_mixto_usa_f_de_la_medicion(self):
        t = self.estimar(self.filas_agente)
        # f = 1/4; s/par = 0,25·12 + 0,75·2 = 4,5 s; 3600 pares (1 por dataset)
        self.assertIn("f = 1 de 4 pares con texto de metadatos cambiado = **0,250**", t)
        self.assertIn("columna `texto_metadatos_cambia`", t)
        f3 = self.fila(t, "| Agente 3:")
        self.assertIn("| 4,5 s |", f3)
        self.assertIn("**4,5 h**", f3)                      # 3600 · 4,5 s
        # horas de GPU: 1 = 0; 2 = 3600 · 10 s = 10 h (medido); 3 = 0,25 · 10 h = 2,5 h
        self.assertIn("**0,0 h**", self.fila(t, "| 1: sin modelo"))
        g2 = self.fila(t, "| 2: con modelo")
        self.assertIn("**10,0 h**", g2)
        self.assertIn("medido (`seg_modelo`)", g2)
        g3 = self.fila(t, "| 3: modelo solo con texto")
        self.assertIn("**2,5 h**", g3)
        self.assertIn("f × s de modelo/par del escenario 2", g3)

    def test_con_mixto_usa_el_tiempo_medido(self):
        t = self.estimar(self.filas_agente + self.mixto)
        # mixto: J0 1+12 = 13 s; J1-J3 1+1 = 2 s -> media 4,75 s; modelo 10 s en J0 -> 2,5 s/par
        self.assertIn("tiempo **medido** con `--backend mixto` en 4 pares", t)
        self.assertIn("f = 1 de 4 pares", t)                # f se sigue diciendo, para comparar
        f3 = self.fila(t, "| Agente 3:")
        self.assertIn("| 4,8 s |", f3)
        self.assertIn("**4,8 h**", f3)
        g3 = self.fila(t, "| 3: modelo solo con texto")
        self.assertIn("**2,5 h**", g3)
        self.assertIn("medido (`seg_modelo`)", g3)

    def test_csv_antiguo_sin_las_columnas(self):
        antiguos = [{k: v for k, v in r.items() if k not in NUEVAS} for r in self.filas_agente]
        t = self.estimar(antiguos, [c for c in CAMPOS_AGENTE if c not in NUEVAS])
        self.assertIn("Escenario 3: pendiente", t)          # ni columna ni referencia de estimar_servidor
        self.assertIn("pendiente: medir con `--backend mixto`", self.fila(t, "| Agente 3:"))
        g2 = self.fila(t, "| 2: con modelo")
        self.assertIn("**10,0 h**", g2)                     # aprox.: analizar 11 s − 1 s
        self.assertIn("aprox.", g2)
        self.assertIn("se aproximan con analizar con modelo − analizar sin modelo", t)

    def test_respuestas_reutilizadas_no_cuentan(self):
        # ollama antiguo (sin columnas nuevas: 11 s de analizar) y detrás ollama con respuestas reutilizadas
        # (usa_modelo sí, seg_modelo 0, 1 s): el escenario 2 sigue siendo 1 + 11 = 12 s/par y la GPU, aprox. 10 h
        antiguas = [{**r, "texto_metadatos_cambia": "", "usa_modelo": "", "seg_modelo": ""} if r["backend"] == "ollama"
                    else r for r in self.filas_agente]
        reutilizadas = [{**r, "seg_analizar": "1", "texto_metadatos_cambia": "sí" if r["par"] == "J0" else "no",
                         "usa_modelo": "sí", "seg_modelo": "0"} for r in self.filas_agente if r["backend"] == "ollama"]
        t = self.estimar(antiguas + reutilizadas)
        self.assertIn("| 12,0 s |", self.fila(t, "| Agente 2:"))
        self.assertIn("**12,0 h**", self.fila(t, "| Agente 2:"))        # 3600 pares · 12 s
        g2 = self.fila(t, "| 2: con modelo")
        self.assertIn("**10,0 h**", g2)                                 # aprox.: 11 s − 1 s, no 0 h
        self.assertIn("aprox.", g2)
        self.assertIn("`seg_modelo` < 0.5 s ignoradas: 4", t)

    def test_umbral_base_distinto_se_lee_de_la_medicion(self):
        fases = json.loads((self.m / "fases_joan.json").read_text(encoding="utf-8"))
        fases["umbral_base_h"] = 12.0
        (self.m / "fases_joan.json").write_text(json.dumps(fases), encoding="utf-8")
        tj = et.mc.leer_csv(self.m / "tiempos_joan.csv")
        for r in tj:
            r["criterio_12h"] = r.pop("criterio_6h")
        self.escribir(self.m / "tiempos_joan.csv", tj, list(tj[0].keys()))
        t = self.estimar(self.filas_agente)
        self.assertIn("en el código de Joan es 12 h fijo", t)
        self.assertIn("| Elegibles con 12 h (código de Joan) | 4 |", t)


if __name__ == "__main__":
    unittest.main()
