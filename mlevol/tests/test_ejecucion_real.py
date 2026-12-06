"""Herramientas de la ejecución real (mlevol/docs/ejecucion_real_servidor.md): armar_run_dir.py,
comprobar_ejecucion_real.py y la sintaxis de los scripts de bash. Con datos pequeños hechos aquí; sin red ni dbt
(dbt se probó a mano con la descarga de prueba: ver mlevol/docs/propuesta_joan_interfaz/NOTA.md)."""
import csv
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import _integracion as I

sys.path.insert(0, str(I.MLEVOL / "servidor"))
import armar_run_dir as ard  # noqa: E402
import comprobar_ejecucion_real as cer  # noqa: E402

PARES = [("o/a", "a1", "a2"), ("o/a", "a2", "a3"), ("o/b", "b1", "b2")]


def csv_(ruta, filas, campos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)


def salida_de_prueba(base, intentos=None, estado_agente=None, codigos_joan_b="C221"):
    """Una carpeta como la de python -m mlevol --sin-conexion sobre una medición del kit (Fase 0 en joan/run_1,
    Fase 2 en joan/run_2)."""
    s = base / "res"
    f0, f2 = s / "joan" / "run_1", s / "joan" / "run_2"
    csv_(f0 / "eligibility_report.csv", [{"dataset_id": d, "eligible": "True", "eligibility_reason": "Criteri B: x",
                                          "status": "classified"} for d in ("o/a", "o/b")],
         ["dataset_id", "eligible", "eligibility_reason", "status"])
    (f0 / "funnel_summary.json").write_text(json.dumps({"sampling_method": "reservoir", "sample_size": 2}),
                                            encoding="utf-8")
    csv_(f0 / "failures.csv", [{"dataset_id": "o/z", "phase": "eligibility", "error": "x"}],
         ["dataset_id", "phase", "error"])
    csv_(s / "versions.csv", [{"dataset_id": d, "version_order": i, "commit_sha": c}
                              for d, cs in (("o/a", ("a1", "a2", "a3")), ("o/b", ("b1", "b2")))
                              for i, c in enumerate(cs, 1)], ["dataset_id", "version_order", "commit_sha"])
    estados = ["ok", "identical_content", "ok"]
    csv_(f2 / "comparison_status.csv",
         [{"dataset_id": d, "version_from": a, "version_to": b, "status": e,
           "n_codes": 1 if (d, e) == ("o/b", "ok") else 0} for (d, a, b), e in zip(PARES, estados)],
         ["dataset_id", "version_from", "version_to", "status", "n_codes"])
    cc = ["dataset_id", "version_from", "version_to", "code", "description"]
    joan = [{"dataset_id": "o/b", "version_from": "b1", "version_to": "b2", "code": codigos_joan_b, "description": ""}]
    csv_(f2 / "change_classification.csv", joan, cc)
    nuestras = [{"dataset_id": "o/a", "version_from": "a1", "version_to": "a2", "code": "C000", "description": ""},
                {"dataset_id": "o/a", "version_from": "a2", "version_to": "a3", "code": "C000", "description": ""},
                {"dataset_id": "o/a", "version_from": "a2", "version_to": "a3", "code": "C621", "description": ""}]
    csv_(s / "formato_joan_sin_conexion" / "change_classification.csv", joan + nuestras, cc)
    csv_(s / "formato_joan_sin_conexion" / "change_classification_mlevol.csv", nuestras, cc)
    csv_(s / "formato_joan_sin_conexion" / "change_evidence.csv", [], cc + ["evidence"])
    intentos = intentos or {}
    estado_agente = estado_agente or {}
    filas = [{"par": f"J000{i}", "dataset_id": d, "version_from": a, "version_to": b, "estado_joan": e,
              "codigos_joan": codigos_joan_b if d == "o/b" else "", "estado_agente": estado_agente.get(f"J000{i}", "ok"),
              "codigos_agente": "C000", "intentos_conexion": intentos.get(f"J000{i}", 0)}
             for i, ((d, a, b), e) in enumerate(zip(PARES, estados), 1)]
    csv_(s / "informe_comun_sin_conexion.csv", filas, list(filas[0]))
    csv_(s / "pares.csv", [{"par": r["par"], "repo": r["dataset_id"]} for r in filas], ["par", "repo"])
    (s / "informe_comun_sin_conexion.json").write_text(json.dumps({
        "run_fase2": str(f2), "intentos_conexion": sum(intentos.values()),
        "estados_joan": {"ok": 2, "identical_content": 1}, "estados_agente": {"ok": 3}}), encoding="utf-8")
    return s


class TestArmarRunDir(unittest.TestCase):
    def setUp(self):
        self.dir = I.carpeta_corta("mlv_rd_")
        self.salida = salida_de_prueba(self.dir)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_variante_joan_copia_sin_cambios(self):
        rd, res = ard.armar(self.salida, self.dir / "rd", "run_mlevol_x", "joan")
        for f in ard.REQUERIDOS:
            self.assertTrue((rd / f).exists(), f)
        f2 = self.salida / "joan" / "run_2"
        for f in ("comparison_status.csv", "change_classification.csv"):
            self.assertEqual((rd / f).read_bytes(), (f2 / f).read_bytes(), f)
        self.assertEqual((rd / "eligibility_report.csv").read_bytes(),
                         (self.salida / "joan" / "run_1" / "eligibility_report.csv").read_bytes())
        self.assertEqual(res["pares_con_n_codes_recalculado"], 0)
        self.assertEqual(json.loads((rd / "funnel_summary.json").read_text(encoding="utf-8"))["sampling_method"],
                         "reservoir")
        self.assertEqual(res["filas_failures"], 1)                 # la de la Fase 0
        self.assertFalse((rd / "change_evidence.csv").exists())

    def test_variante_combinado_recalcula_n_codes_y_no_cambia_lo_demas(self):
        rd, res = ard.armar(self.salida, self.dir / "rd", "run_mlevol_x", "combinado", no_aleatoria="lista")
        estado = list(csv.DictReader(open(rd / "comparison_status.csv", encoding="utf-8")))
        joan = list(csv.DictReader(open(self.salida / "joan" / "run_2" / "comparison_status.csv", encoding="utf-8")))
        self.assertEqual([r["n_codes"] for r in estado], ["1", "2", "1"])       # filas por par en el combinado
        self.assertEqual([r["n_codes_joan"] for r in estado], [r["n_codes"] for r in joan])
        self.assertEqual([r["status"] for r in estado], [r["status"] for r in joan])
        self.assertEqual(res["pares_con_n_codes_recalculado"], 2)
        self.assertTrue((rd / "change_evidence.csv").exists())
        self.assertEqual(json.loads((rd / "funnel_summary.json").read_text(encoding="utf-8"))["sampling_method"],
                         "no_aleatoria: lista")

    def test_no_pisa_una_carpeta_que_ya_existe(self):
        ard.armar(self.salida, self.dir / "rd", "run_mlevol_x", "joan")
        with self.assertRaises(SystemExit):
            ard.armar(self.salida, self.dir / "rd", "run_mlevol_x", "joan")


class TestComprobarEjecucion(unittest.TestCase):
    def setUp(self):
        self.dir = I.carpeta_corta("mlv_ce_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_todo_bien_frente_a_si_misma(self):
        s = salida_de_prueba(self.dir)
        lineas, problemas = cer.comprobar(s, esperados=3, previo=s)
        self.assertEqual(problemas, 0, "\n".join(lineas))

    def test_pares_e_intentos(self):
        s = salida_de_prueba(self.dir, intentos={"J0002": 1})
        _, problemas = cer.comprobar(s, esperados=4)
        self.assertEqual(problemas, 2)                               # pares 3 ≠ 4 e intento en J0002

    def test_caso_conocido_no_falla(self):
        s = salida_de_prueba(self.dir, intentos={"J0002": 1}, estado_agente={"J0002": "intento_de_conexion: x"})
        lineas, problemas = cer.comprobar(s, esperados=3, conocidos=("J0002",))
        self.assertEqual(problemas, 0, "\n".join(lineas))
        self.assertTrue(any("Caso conocido J0002" in x for x in lineas))

    def test_diferencia_de_joan_con_la_anterior(self):
        previo = salida_de_prueba(self.dir / "previo", codigos_joan_b="C221")
        s = salida_de_prueba(self.dir / "ahora", codigos_joan_b="C222")
        lineas, problemas = cer.comprobar(s, esperados=3, previo=previo)
        self.assertEqual(problemas, 1, "\n".join(lineas))

    def test_dbt(self):
        s = salida_de_prueba(self.dir)
        bien, mal = self.dir / "bien.log", self.dir / "mal.log"
        bien.write_text("Completed successfully\nDone. PASS=145 WARN=0 ERROR=0 SKIP=0", encoding="utf-8")
        mal.write_text("Done. PASS=143 WARN=0 ERROR=2 SKIP=0", encoding="utf-8")
        self.assertEqual(cer.comprobar(s, dbt_logs=[bien])[1], 0)
        self.assertEqual(cer.comprobar(s, dbt_logs=[mal])[1], 1)


@unittest.skipUnless(shutil.which("bash"), "sin bash")
class TestScriptsBash(unittest.TestCase):
    def test_sintaxis(self):
        for nombre in ("ejecucion_real.sh", "preparar_interfaz.sh", "buscar_valores.sh", "valores_servidor.ejemplo.sh"):
            ruta = I.MLEVOL / "servidor" / nombre
            r = subprocess.run(["bash", "-n", ruta.as_posix()], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{nombre}: {r.stderr}")
            self.assertNotIn(b"\r\n", ruta.read_bytes(), f"{nombre} tiene CRLF")

    def test_plantilla_sin_valores(self):
        """La plantilla solo declara variables vacías: ningún valor real."""
        for linea in (I.MLEVOL / "servidor" / "valores_servidor.ejemplo.sh").read_text(encoding="utf-8").splitlines():
            if linea.startswith("export "):
                self.assertRegex(linea, r'^export [A-Z_]+=""(\s+#.*)?$')


if __name__ == "__main__":
    unittest.main()
