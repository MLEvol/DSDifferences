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
FALLOS_JOAN = ["timestamp", "source", "dataset_id", "error_category", "error_message", "retries_attempted"]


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
    csv_(f0 / "failures.csv", [{"timestamp": "2026-11-25T13:51:35.037809+00:00", "source": "sampling",
                                "dataset_id": "o/z", "error_category": "not_found", "error_message": "404",
                                "retries_attempted": 0}], FALLOS_JOAN)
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


def fila_joan(ds, mensaje, fase="sampling", reintentos=5, hora="14:05:33.894374"):
    """Una fila como la escribe errors.append_failure_row de Joan (mensaje recortado a 500 ANTES de escribir)."""
    return {"timestamp": f"2026-11-25T{hora}+00:00", "source": fase, "dataset_id": ds,
            "error_category": "rate_limited", "error_message": mensaje[:500], "retries_attempted": reintentos}


class TestFailuresValido(unittest.TestCase):
    """failures.csv del run_dir siempre válido para dbt (stg_failures.phase en sampling, version_extraction,
    classification): el caso de srv_a_fork (25-nov), con una fila pisada por otra escritura."""

    def setUp(self):
        self.dir = I.carpeta_corta("mlv_fa_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_mensaje_con_comillas_y_saltos_recortado_a_mitad_y_fila_pisada(self):
        # un 429 de Hugging Face con comillas y saltos de línea; el recorte a 500 cae justo después de una comilla
        cabeza = ('(Request ID: Root=1-6b06eb2d)\n\n429 Too Many Requests: you have reached your "api" rate limit.'
                  '\nRetry after 79 seconds.\nUrl: https://huggingface.co/api/datasets/o/x/refs.\n')
        relleno = "x" * (499 - len(cabeza))
        mensaje = cabeza + relleno + '"quota" "de" "más"'          # el carácter 500 es la primera comilla
        self.assertEqual(mensaje[:500][-1], '"')
        buenas = [fila_joan("o/x", mensaje), fila_joan("o/y", 'otro "429"\r\ncon CRLF y, comas', "version_extraction",
                                                       0, "14:05:34.1")]
        ruta = self.dir / "f0" / "failures.csv"
        csv_(ruta, buenas, FALLOS_JOAN)
        # lo que pasó en srv_a_fork: una fila pisada deja su cola en una línea propia…
        crudo = ruta.read_bytes() + b'ade to a PRO user or Team/Enterprise organizatio",5\r\n'
        # …y una comilla sin cerrar que se traga la fila siguiente (otra forma de romperse)
        crudo += (b'2026-11-25T14:05:35+00:00,sampling,o/rota,rate_limited,"sin cerrar,5\r\n'
                  + b"2026-11-25T14:05:36+00:00,sampling,o/tragada,not_found," + b"y" * 600 + b",0\r\n")
        ruta.write_bytes(crudo)
        f2 = self.dir / "f2" / "failures.csv"
        csv_(f2, [fila_joan("o/z", "fallo de la Fase 2", "classification", 0, "15:00:00")], FALLOS_JOAN)

        destino = self.dir / "failures.csv"
        n, descartadas = ard.unir_failures([ruta, f2, self.dir / "no_existe.csv"], destino)
        self.assertEqual(n, 3)
        self.assertEqual(len(descartadas), 2)                     # la cola pisada y la que se tragó la siguiente
        self.assertTrue(any("campos" in d["motivo"] for d in descartadas))
        self.assertTrue(any("ade to a PRO user" in d["texto"] for d in descartadas))
        with open(destino, newline="", encoding="utf-8") as f:     # se vuelve a leer sin errores ni campos de más
            filas = list(csv.DictReader(f))
        self.assertEqual(len(filas), 3)
        self.assertTrue(all(None not in r and None not in r.values() for r in filas))
        self.assertEqual({r["source"] for r in filas}, {"sampling", "version_extraction", "classification"})
        self.assertLessEqual({r["source"] for r in filas}, set(ard.fallos.FASES))
        self.assertEqual(filas[0]["error_message"], mensaje[:500])      # comillas y saltos de línea intactos
        self.assertEqual(filas[1]["error_message"], 'otro "429"\r\ncon CRLF y, comas')
        self.assertEqual([r["dataset_id"] for r in filas], ["o/x", "o/y", "o/z"])

    def test_comilla_sin_cerrar_que_se_traga_otra_fila(self):
        """Con 6 campos y todo en su sitio, pero un mensaje de más de 500 caracteres: se tragó la fila siguiente."""
        ruta = self.dir / "failures.csv"
        csv_(ruta, [fila_joan("o/a", "bien")], FALLOS_JOAN)
        ruta.write_bytes(ruta.read_bytes()
                         + b'2026-11-25T14:05:35+00:00,sampling,o/rota,rate_limited,"abre sin cerrar,5\r\n'
                         + b"2026-11-25T14:05:36+00:00,sampling,o/tragada,not_found," + b"y" * 600 + b'",0\r\n')
        n, descartadas = ard.unir_failures([ruta], self.dir / "salida.csv")
        self.assertEqual(n, 1)
        self.assertEqual(len(descartadas), 1)
        self.assertIn("caracteres", descartadas[0]["motivo"])

    def test_armar_deja_las_rotas_en_procedencia(self):
        salida = salida_de_prueba(self.dir)
        f0 = salida / "joan" / "run_1"
        with open(f0 / "failures.csv", "ab") as f:
            f.write(b'ade to a PRO user or Team/Enterprise organizatio",5\r\n')
        rd, res = ard.armar(salida, self.dir / "rd", "run_mlevol_x", "joan")
        self.assertEqual((res["filas_failures"], res["filas_failures_descartadas"]), (1, 1))
        proc = json.loads((rd / "procedencia.json").read_text(encoding="utf-8"))
        self.assertEqual(proc["failures_filas_descartadas"][0]["texto"], 'ade to a PRO user or Team/Enterprise '
                                                                         'organizatio",5')
        filas = list(csv.DictReader(open(rd / "failures.csv", newline="", encoding="utf-8")))
        self.assertEqual([r["source"] for r in filas], ["sampling"])

    def test_dataset_con_error_sin_fila(self):
        salida = salida_de_prueba(self.dir)
        rep = salida / "joan" / "run_1" / "eligibility_report.csv"
        filas = list(csv.DictReader(open(rep, newline="", encoding="utf-8")))
        filas.append({"dataset_id": "o/perdido", "eligible": "False", "eligibility_reason": "", "status": "error"})
        csv_(rep, filas, ["dataset_id", "eligible", "eligibility_reason", "status"])
        _, res = ard.armar(salida, self.dir / "rd", "run_mlevol_x", "joan")
        self.assertEqual(res["datasets_con_error_sin_fila_en_failures"], ["o/perdido"])

    def test_escribir_failures_comprueba_lo_escrito(self):
        from integracion import fallos
        destino = self.dir / "f.csv"
        self.assertEqual(fallos.escribir_failures(destino, [fila_joan("o/a", "m")], FALLOS_JOAN), 1)
        with self.assertRaises(ValueError):                       # una fase que dbt rechazaría no se escribe
            fallos.escribir_failures(self.dir / "g.csv", [fila_joan("o/a", "m", fase="5")], FALLOS_JOAN)
        self.assertFalse((self.dir / "g.csv").exists())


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
