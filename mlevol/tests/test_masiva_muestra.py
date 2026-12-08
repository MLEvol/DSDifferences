"""Descarga masiva: `muestra -n N` (integracion/masiva_muestra.py). Sin red.

- solo los datasets de las posiciones 1..N (también del bloque partido), con su embudo y el sampling_method;
- los archivos se enlazan (enlaces duros; los simbólicos de la caché de HF se recrean);
- la carpeta la aceptan armar_run_dir.py y la preparación de pares de `python -m mlevol --sin-conexion`;
- con `python -m mlevol masiva muestra` (subproceso, carga ligera real de Joan) el embudo sale de compute_funnel_stats.
"""
import json
import os
import sys
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import _integracion as I
import _masiva_falsa as F
from integracion import comun, descarga, masiva, masiva_muestra, rutas

sys.path.insert(0, str(I.MLEVOL / "servidor"))
import armar_run_dir  # noqa: E402


def embudo_falso(counts):
    return {"eligible": counts.eligible, "errors": counts.errors, "eligible_proportion": 0.0}


ES_EMBUDO = SimpleNamespace(compute_funnel_stats=embudo_falso,
                            FunnelCounts=lambda **k: SimpleNamespace(**k))


class TestMuestra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raiz = I.carpeta_corta("mlv_mue_")
        cls.info = F.poblacion(cls.raiz, 250)
        cls.orden = F.orden(cls.raiz, cls.info)
        cls.bajadas = Counter()
        masiva.procesar(cls.raiz, F.opciones(), F.joan_falsa(), F.creador(cls.raiz, cls.bajadas), registro=F.nada)

    @classmethod
    def tearDownClass(cls):
        I.borrar(cls.raiz)

    def test_prefijo_partido(self):
        m = masiva_muestra.armar_muestra(self.raiz, 150, self.raiz / "m_a", ES_EMBUDO, registro=F.nada)
        self.assertEqual(m.name, "m150")
        sel = set(self.orden[:150])
        informe = comun.leer_csv(m / "eligibility_report.csv")
        self.assertEqual([r["dataset_id"] for r in informe], self.orden[:150])
        self.assertEqual(comun.leer_csv(m / "joan" / "run_1" / "eligibility_report.csv"), informe)
        eleg = [d for d in self.orden[:150] if F.elegible(d)]
        pares = comun.leer_csv(m / "pares.csv")
        self.assertEqual(len(pares), 2 * len(eleg))
        self.assertTrue(all(q["repo"] in sel for q in pares))
        self.assertEqual({v["dataset_id"] for v in comun.leer_csv(m / "versions.csv")}, set(eleg))
        man = json.loads((m / "descarga" / "manifiesto.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(man["pares"]), sorted(q["par"] for q in pares))
        self.assertEqual(len(comun.leer_csv(m / "descarga" / "tiempos_descarga.csv")), len(pares))
        resumen = json.loads((m / "joan" / "run_1" / "funnel_summary.json").read_text(encoding="utf-8"))
        self.assertTrue(resumen["sampling_method"].startswith("prefijo_N_orden_aleatorio: prefijo de 150"))
        self.assertIn("semilla 42", resumen["sampling_method"])
        self.assertIn("del 2026-12-07 (250 datasets)", resumen["sampling_method"])
        self.assertEqual((resumen["sample_size"], resumen["population_scanned"], resumen["eligible"]),
                         (150, 250, len(eleg)))
        self.assertEqual(resumen["masiva"]["embudo"]["pares"], len(pares))
        # enlaces: el inventario del agente y la caché de HF son el mismo archivo que en la raíz
        q = pares[0]
        k = int(q["par"][1:6])
        origen = masiva.carpeta_bloque(self.raiz, k) / "agente" / "cache" / q["par"] / "A" / "inventario.json"
        self.assertTrue(os.path.samefile(origen, m / "agente" / "cache" / q["par"] / "A" / "inventario.json"))
        blob = m / "descarga" / "joan_hf_cache" / rutas.carpeta_hf(q["repo"]) / "blobs" / "b1"
        self.assertTrue(os.path.samefile(blob, self.raiz / "hf_cache" / rutas.carpeta_hf(q["repo"]) / "blobs" / "b1"))
        snap = m / "descarga" / "joan_hf_cache" / rutas.carpeta_hf(q["repo"]) / "snapshots" / q["version_a"] / \
            "datos.csv"
        self.assertEqual(snap.read_text(encoding="utf-8"), "a,b\n1,2\n")
        self.assertTrue((m / "descarga" / "joan_arboles" / comun.nombre_repo(q["repo"])).is_dir())
        # lo aceptan armar_run_dir y la preparación de pares del análisis sin conexión
        self.assertEqual(armar_run_dir.carpeta_fase_0(m), m / "joan" / "run_1")
        self.assertEqual([x["par"] for x in descarga.preparar_pares(m)], [x["par"] for x in pares])
        with self.assertRaises(masiva.ErrorMasiva):                      # ya existe
            masiva_muestra.armar_muestra(self.raiz, 150, self.raiz / "m_a", ES_EMBUDO, registro=F.nada)

    def test_failures_con_una_fila_rota(self):
        """Una fila rota en failures.csv de un bloque (como la de srv_a_fork del 25-nov) no pasa a la muestra (dbt la
        rechazaría): queda en muestra.json; las buenas, sí; `estado` la cuenta."""
        raiz = I.carpeta_corta("mlv_mue3_")
        try:
            F.poblacion(raiz, 250)
            masiva.procesar(raiz, F.opciones(max_bloques=1), F.joan_falsa(), F.creador(raiz, Counter()),
                            registro=F.nada)
            ds = self.orden[:100]
            ruta = masiva.carpeta_bloque(raiz, 0) / "failures.csv"
            buena = {"timestamp": "2026-12-08T13:43:00.123456+00:00", "source": "sampling", "dataset_id": ds[0],
                     "error_category": "rate_limited", "error_message": 'We had to "rate limit" you,\nUpgrade',
                     "retries_attempted": 5}
            comun.escribir_csv(ruta, [buena], masiva_muestra.CAMPOS_FALLOS)
            with open(ruta, "ab") as f:
                f.write(b'ade to a PRO user or Team/Enterprise organizatio",5\r\n')
            m = masiva_muestra.armar_muestra(raiz, 100, raiz / "m", ES_EMBUDO, registro=F.nada)
            filas = comun.leer_csv(m / "joan" / "run_1" / "failures.csv")
            self.assertEqual([(r["dataset_id"], r["error_message"]) for r in filas],
                             [(ds[0], buena["error_message"])])
            info = json.loads((m / "muestra.json").read_text(encoding="utf-8"))
            self.assertEqual(len(info["failures_filas_descartadas"]), 1)
            self.assertEqual(info["failures_filas_descartadas"][0]["bloque"], 0)
            self.assertEqual(masiva.calcular_estado(raiz)["failures_filas_rotas"], {0: 1})
        finally:
            I.borrar(raiz)

    def test_muestras_anidadas(self):
        a = masiva_muestra.armar_muestra(self.raiz, 100, self.raiz / "m_b", ES_EMBUDO, registro=F.nada)
        b = masiva_muestra.armar_muestra(self.raiz, 250, self.raiz / "m_b", ES_EMBUDO, registro=F.nada)
        pa = {q["par"] for q in comun.leer_csv(a / "pares.csv")}
        pb = {q["par"] for q in comun.leer_csv(b / "pares.csv")}
        self.assertTrue(pa < pb)

    def test_n_mayor_que_el_prefijo(self):
        raiz = I.carpeta_corta("mlv_mue2_")
        try:
            F.poblacion(raiz, 250)
            masiva.procesar(raiz, F.opciones(max_bloques=1), F.joan_falsa(), F.creador(raiz, Counter()),
                            registro=F.nada)
            with self.assertRaises(masiva.ErrorMasiva) as e:
                masiva_muestra.armar_muestra(raiz, 150, registro=F.nada)
            self.assertIn("El prefijo alcanzado es 100", str(e.exception))
        finally:
            I.borrar(raiz)

    def test_cli_muestra_y_estado(self):
        """`python -m mlevol masiva muestra` y `estado` en un subproceso (carga ligera real, con el bloqueador)."""
        destino = self.raiz / "m_cli"
        p = I.mlevol("masiva", "muestra", "--raiz", self.raiz, "-n", 120, "--destino", destino,
                     env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        resumen = json.loads((destino / "m120" / "joan" / "run_1" / "funnel_summary.json").read_text(encoding="utf-8"))
        eleg = sum(F.elegible(d) for d in self.orden[:120])
        self.assertEqual(resumen["eligible"], eleg)
        self.assertIn("eligible_proportion_of_attempts", resumen)       # compute_funnel_stats de Joan
        self.assertIn("attempts_per_eligible", resumen)
        p = I.mlevol("masiva", "estado", "--raiz", self.raiz, "--json", env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertEqual(json.loads(p.stdout)["prefijo"], 250)


if __name__ == "__main__":
    unittest.main()
