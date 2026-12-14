"""(8-dic, Alberto) La fecha de la versión y el número de commits NO son C000: son datos del par (datos_par en el .json
y la cabecera del .md), sin código y sin contar. Los contribuidores siguen siendo C000.

También comprueba que el campo nuevo `datos_par` no cambia las columnas de la cadena del análisis: formato_joan
(change_classification*.csv, change_evidence.csv), informe común e armar_run_dir (variantes joan y combinado)."""

import csv
import shutil
import unittest

import _ayuda  # noqa: F401  (pone la raíz en sys.path)
import _integracion as I
import test_ejecucion_real as ter          # solo su ayuda salida_de_prueba (sus clases no se recogen aquí)

from agente.informe.par import informe_par, linea_datos_par
from agente.reglas.base import Contexto
from agente.reglas.finalizar import Finalizar
from agente.reglas.historial import ReglaHistorial, datos_par, regla_historial
from agente.taxonomia import cuenta
from integracion import formato_joan, informe

HIS_A = {"commits": 12, "autores": ["ana", "bea"], "fecha_version": "2026-09-01 10:00:00", "primer_commit": None}
HIS_B = {"commits": 15, "autores": ["ana", "bea"], "fecha_version": "2026-09-11 09:00:00", "primer_commit": None}

# columnas de hoy (14-dic): si cambian, dbt o la interfaz de Joan pueden dejar de leer la salida
COLUMNAS_CLASIFICACION = ["dataset_id", "version_from", "version_to", "code", "description"]
COLUMNAS_EVIDENCIA = ["dataset_id", "version_from", "version_to", "code", "elemento", "description", "evidence", "file",
                      "origin", "interes"]


def contexto(hisA, hisB, cambios=()):
    return Contexto(par="H", fila={}, hA={}, hB={}, hisA=hisA, hisB=hisB, cambios_inv=[], fuera_inv=[],
                    cambios=list(cambios))


class TestFechaYCommitsNoSonC000(unittest.TestCase):
    def test_solo_fecha_y_commits_no_da_ningun_c000(self):
        self.assertEqual(regla_historial(HIS_A, HIS_B), [])
        ctx = contexto(HIS_A, HIS_B)
        for regla in (ReglaHistorial(), Finalizar()):
            ctx = regla.aplicar(ctx)
        self.assertEqual(ctx.cambios, [])
        self.assertFalse([c for c in ctx.cambios if c.get("codigo") == "C000"])

    def test_datos_del_par(self):
        self.assertEqual(datos_par(HIS_A, HIS_B), {
            "fecha_version_A": "2026-09-01", "fecha_version_B": "2026-09-11", "dias_entre": 9,
            "commits_A": 12, "commits_B": 15, "commits_entre": 3})
        self.assertIsNone(datos_par(HIS_A, None))
        sin_fecha = datos_par(dict(HIS_A, fecha_version=None), HIS_B)
        self.assertIsNone(sin_fecha["dias_entre"])
        self.assertEqual(sin_fecha["commits_entre"], 3)

    def test_contribuidores_siguen_siendo_c000(self):
        ctx = contexto(HIS_A, dict(HIS_B, autores=["ana", "bea", "carla"]))
        for regla in (ReglaHistorial(), Finalizar()):
            ctx = regla.aplicar(ctx)
        self.assertEqual([(c["elemento"], c["codigo"]) for c in ctx.cambios], [("contribuidores", "C000")])
        self.assertTrue(cuenta(ctx.cambios[0]))

    def test_un_cambio_viejo_de_fecha_o_commits_no_cuenta(self):
        """Un .json anterior al 8-dic (o una caché) con cambios fecha_version/commits: al clasificar no cuentan."""
        viejos = [{"elemento": "fecha_version", "descripcion": "x"}, {"elemento": "commits", "descripcion": "y"}]
        ctx = Finalizar().aplicar(contexto(HIS_A, HIS_B, viejos))
        self.assertEqual([c["codigo"] for c in ctx.cambios], ["—", "—"])
        self.assertFalse(any(cuenta(c) for c in ctx.cambios))

    def test_informe_md_lleva_los_datos_del_par(self):
        r = {"par": "H", "repo": "o/d", "version_A": "a", "version_B": "b", "sha_A": "a" * 40, "sha_B": "b" * 40,
             "modelo": None, "cambios_c100": [], "respuestas_A": None, "respuestas_B": None,
             "otros_cambios_no_c100": [], "datos_par": datos_par(HIS_A, HIS_B)}
        md = informe_par(r)
        self.assertIn("Datos del par (no cuentan como diferencia, decisión del 8-dic): versión A del 2026-09-01, "
                      "B del 2026-09-11 (9 días); commits hasta cada versión 12 → 15 (+3).", md)
        self.assertIn("| C000 Context (External) | no |", md)
        self.assertNotIn("Datos del par", informe_par(dict(r, datos_par=None)))
        self.assertIsNone(linea_datos_par({}))


class TestCadenaSinCambiosDeColumnas(unittest.TestCase):
    """Nota 2 del encargo E: el campo nuevo datos_par no cambia las columnas que leen dbt, la interfaz y armar_run_dir."""

    def setUp(self):
        self.dir = I.carpeta_corta("mlv_hist_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_formato_joan_informe_y_armar_run_dir(self):
        salida = ter.salida_de_prueba(self.dir)
        # resultados del agente con datos_par y sin fecha/commits como cambios: el par o/a a1->a2 se queda sin C000
        ctx = Finalizar().aplicar(contexto(HIS_A, HIS_B, [{"elemento": "licencia", "descripcion": "mit → apache"}]))
        resultados = {"J0001": {"cambios_c100": [], "datos_par": datos_par(HIS_A, HIS_B)},
                      "J0002": {"cambios_c100": ctx.cambios, "datos_par": datos_par(HIS_A, HIS_B)}}
        pares = [{"par": f"J000{i}", "repo": d, "version_a": a, "version_b": b}
                 for i, (d, a, b) in enumerate(ter.PARES, 1)]
        joan = list(csv.DictReader(open(salida / "joan" / "run_2" / "change_classification.csv", encoding="utf-8")))
        rutas = formato_joan.escribir(salida / "formato_joan_sin_conexion", pares, resultados, joan)
        cabeceras = {n: next(csv.reader(open(r, encoding="utf-8"))) for n, r in rutas.items()}
        self.assertEqual(cabeceras["change_classification.csv"], COLUMNAS_CLASIFICACION)
        self.assertEqual(cabeceras["change_classification_mlevol.csv"], COLUMNAS_CLASIFICACION)
        self.assertEqual(cabeceras["change_evidence.csv"], COLUMNAS_EVIDENCIA)
        nuestras = list(csv.DictReader(open(rutas["change_classification_mlevol.csv"], encoding="utf-8")))
        self.assertEqual([(r["version_from"], r["code"]) for r in nuestras], [("a2", "C000")])

        filas = informe.filas_informe(pares, [], joan, [], [], resultados, {})
        csv_comun = informe.escribir(self.dir / "informe", filas)
        self.assertEqual(next(csv.reader(open(csv_comun, encoding="utf-8-sig"))), informe.CAMPOS)
        self.assertEqual([f["codigos_agente"] for f in filas], ["", "C000", ""])

        rd, _ = armar(salida, self.dir / "rd_joan", "joan")
        self.assertEqual(next(csv.reader(open(rd / "change_classification.csv", encoding="utf-8"))),
                         COLUMNAS_CLASIFICACION)
        rd, res = armar(salida, self.dir / "rd_comb", "combinado")
        self.assertEqual(next(csv.reader(open(rd / "change_classification.csv", encoding="utf-8"))),
                         COLUMNAS_CLASIFICACION)
        estado = list(csv.DictReader(open(rd / "comparison_status.csv", encoding="utf-8")))
        self.assertEqual([r["n_codes"] for r in estado], ["0", "1", "1"])     # filas por par en el combinado


def armar(salida, destino, variante):
    kw = {"no_aleatoria": "lista"} if variante == "combinado" else {}
    return ter.ard.armar(salida, destino, "run_mlevol_x", variante, **kw)


if __name__ == "__main__":
    unittest.main()
