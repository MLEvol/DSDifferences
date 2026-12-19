"""`python -m mlevol metadatos_joan` con un Hub de Hugging Face falso en este proceso (sin red y sin .env).

Comprueba la entrada (todas las parejas, sin repetir), que no se baja ninguna tabla, la regla de derivadas con los
C421/C422 de Joan, las parejas marcadas (tope de lecturas y filas repetidas), reanudar y PARAR, que una pareja incompleta
no se exporta y cada error del validador."""
import contextlib
import csv
import hashlib
import io
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

import _integracion as I

from agente import config
from integracion import metadatos_joan as M

T0 = datetime(2025, 1, 1, tzinfo=timezone.utc)


def sha(texto):
    return hashlib.sha1(texto.encode()).hexdigest()


def tarjeta(licencia="mit", extra="", texto="Datos de prueba."):
    return f"---\nlicense: {licencia}\n{extra}---\n# Datos\n{texto}\n".encode()


def filas(ini, fin):
    return ("x,y\n" + "".join(f"{i},{i * 2}\n" for i in range(ini, fin))).encode()


class RepoFile(SimpleNamespace):         # el agente mira type(x).__name__ == "RepoFile"
    pass


class HubFalso:
    """{repo: {sha: {ruta: bytes}}} y las llamadas que se hacen."""

    def __init__(self, repos):
        self.repos, self.bajados, self.abiertos, self.arboles = repos, [], [], 0
        self.fallan = set()              # rutas que hf_hub_download no puede bajar

    def parches(self):
        hub = self

        class HfApi:
            def __init__(self, *a, **k):
                pass

            def dataset_info(self, repo, revision=None, **k):
                return SimpleNamespace(sha=revision or list(hub.repos[repo])[-1], created_at=T0, downloads=1, likes=0)

            def list_repo_tree(self, repo, *a, revision=None, **k):
                hub.arboles += 1
                return [RepoFile(path=r, size=len(c), blob_id=hashlib.sha1(c).hexdigest(), lfs=None)
                        for r, c in sorted(hub.repos[repo][revision].items())]

            def list_repo_commits(self, repo, revision=None, **k):
                orden = list(hub.repos[repo])
                return [SimpleNamespace(commit_id=s, created_at=T0 + timedelta(days=i), authors=["alguien"])
                        for i, s in enumerate(orden[:orden.index(revision) + 1])][::-1]

        class HfFileSystem:
            def __init__(self, *a, **k):
                pass

            def open(self, ruta, modo="rb", **k):
                repo, resto = ruta.removeprefix("datasets/").split("@", 1)
                rev, r = resto.split("/", 1)
                hub.abiertos.append(r)
                return io.BytesIO(hub.repos[repo][rev][r])

        def hf_hub_download(repo, filename, *a, revision=None, local_dir=None, **k):
            if filename in hub.fallan:
                raise RuntimeError("no se puede bajar")
            hub.bajados.append(filename)
            destino = I.Path(local_dir) / filename
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(hub.repos[repo][revision][filename])
            return str(destino)

        return [mock.patch("huggingface_hub.HfApi", HfApi), mock.patch("huggingface_hub.HfFileSystem", HfFileSystem),
                mock.patch("huggingface_hub.hf_hub_download", hf_hub_download)]


A, B, C = sha("a"), sha("b"), sha("c")
CONFIGS = "configs:\n- config_name: {}\n  data_files: datos.csv\n"


def repos():
    return {
        # cadena A -> B -> C: cambia la licencia y luego la configuración declarada (sin que cambien los archivos)
        "o/cadena": {A: {"README.md": tarjeta(), "datos.csv": filas(0, 9)},
                     B: {"README.md": tarjeta("apache-2.0"), "datos.csv": filas(0, 9)},
                     C: {"README.md": tarjeta("apache-2.0", CONFIGS.format("nueva")), "datos.csv": filas(0, 20)}},
        # solo texto libre: "C000/C100" sin decidir
        "o/texto": {A: {"README.md": tarjeta(), "datos.csv": filas(0, 9)},
                    B: {"README.md": tarjeta(texto="Otra explicación distinta de los datos."), "datos.csv": filas(0, 9)}},
        # misma tabla en otros archivos, y en A un archivo repite filas de otro: la regla quiere leer tablas
        "o/repetidas": {A: {"README.md": tarjeta(), "todo.csv": filas(0, 40), "parte.csv": filas(0, 10)},
                        B: {"README.md": tarjeta("apache-2.0"), "todo.csv": filas(0, 40), "trozo.csv": filas(5, 15)}},
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = I.carpeta_corta("mj_")
        # con el prefijo de rutas largas: una prueba crea una de más de 260 caracteres
        self.addCleanup(I.borrar, f"\\\\?\\{self.tmp.resolve()}" if os.name == "nt" else self.tmp)
        self.salida, self.runs = self.tmp / "salida", []
        self.hub = HubFalso(repos())
        for p in [*self.hub.parches(), mock.patch.object(config, "CACHE", config.CACHE),
                  mock.patch.object(config, "RESULTADOS", config.RESULTADOS),
                  mock.patch.dict(os.environ, {"HF_TOKEN": "falso"}),
                  mock.patch("agente.util.cargar_env", lambda: None),
                  mock.patch.object(M.comun, "registrar_salida", lambda ruta: None),
                  mock.patch.object(M.comun, "preparar_entorno", lambda t: os.environ.update(HF_HUB_CACHE=str(t))),
                  mock.patch.object(M.Red, "instalar", lambda red: red)]:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.cerrar_registros)

    def cerrar_registros(self):
        for m in list(M.logging.getLogger("agente_c100").handlers):
            m.close()
            M.logging.getLogger("agente_c100").removeHandler(m)

    def run_joan(self, nombre, parejas, codigos=()):
        """Una carpeta run_<id> con lo que lee el comando. parejas: (repo, a, b, estado); codigos: (repo, a, b, código)."""
        carpeta = self.tmp / "runs" / nombre
        carpeta.mkdir(parents=True)
        for archivo, columnas, datos in (("comparison_status.csv", "status", parejas),
                                         ("change_classification.csv", "code", codigos)):
            with open(carpeta / archivo, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["dataset_id", "version_from", "version_to", columnas, "description"])
                w.writerows([*x, ""] for x in datos)
        self.runs.append(str(carpeta))
        return carpeta

    def lanzar(self, *extra, id_=7):
        self.cerrar_registros()
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            codigo = M.main(["--runs", *self.runs, "--salida", str(self.salida), "--id", str(id_), "--hilos", "2", *extra])
        self.pantalla = out.getvalue()
        return codigo

    def codigos(self, id_=7):
        out = {}
        for r in I.leer_csv(self.salida / f"metadata_{id_}" / "change_classification.csv"):
            out.setdefault((r["dataset_id"], r["version_from"], r["version_to"]), set()).add(r["code"])
        return out

    def resumen(self):
        return json.loads((self.salida / "resumen_7.json").read_text(encoding="utf-8"))


class Entrada(Base):
    def test_todas_las_parejas_sin_repetir_sea_cual_sea_el_estado(self):
        estados = ["ok", "too_large", "mixed_columns", "parse_failed", "memory_error", "identical_content", "absent_old"]
        self.run_joan("run_1", [("o/x", sha(e), sha(e + "2"), e) for e in estados])
        self.run_joan("run_2", [("o/x", sha("ok"), sha("ok2"), "too_large"), ("o/y", A, B, "ok")])
        parejas, _ = M.leer_runs(self.runs)
        self.assertEqual([q["estado_joan"] for q in parejas], [*estados, "ok"])
        self.assertEqual([q["run"] for q in parejas], ["run_1"] * 7 + ["run_2"])
        self.assertEqual(len({q["par"] for q in parejas}), 8)

    def test_no_se_escribe_en_el_repositorio_ni_en_una_carpeta_de_entrada(self):
        run = self.run_joan("run_1", [("o/texto", A, B, "ok")])
        antes = sorted(p.name for p in run.iterdir())
        for salida in (I.RAIZ / "data", run / "x"):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(M.main(["--runs", str(run), "--salida", str(salida), "--id", "1"]), 2)
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(sorted(p.name for p in run.iterdir()), antes)

    def test_falta_un_archivo_de_joan(self):
        (self.run_joan("run_1", []) / "comparison_status.csv").unlink()
        self.assertEqual(self.lanzar(), 2)


class Codigos(Base):
    def test_codigos_sin_bajar_tablas_y_derivadas_con_joan(self):
        self.run_joan("run_1", [("o/cadena", A, B, "too_large"), ("o/cadena", B, C, "ok"), ("o/texto", A, B, "mixed_columns")])
        self.assertEqual(self.lanzar(), 0, self.pantalla if hasattr(self, "pantalla") else "")
        c = self.codigos()
        self.assertEqual(c[("o/cadena", A, B)], {"C000"})                   # también en una pareja too_large
        self.assertEqual(c[("o/cadena", B, C)], {"C100"})                   # configuración declarada
        self.assertNotIn(("o/texto", A, B), c)                              # texto libre sin modelo: no se lista…
        ev = I.leer_csv(self.salida / "metadata_7" / "change_evidence.csv")
        self.assertIn("C000/C100", {r["code"] for r in ev if r["dataset_id"] == "o/texto"})     # …pero sí en evidencia
        self.assertEqual(set(self.hub.bajados), {"README.md"})              # ninguna tabla
        self.assertEqual(self.hub.arboles, 5)                               # B de cadena, una sola vez (copiada)
        self.assertEqual(sorted(p.name for p in (self.salida / "metadata_7").iterdir()),
                         ["change_classification.csv", "change_evidence.csv"])

        # lo mismo con un C421 de Joan en la pareja: lo declarado es derivado y no cuenta
        self.runs = []
        self.run_joan("run_2", [("o/cadena", B, C, "ok")], [("o/cadena", B, C, "C421")])
        self.assertEqual(self.lanzar("--id", "8"), 0)
        self.assertEqual(self.codigos(8), {})

    def test_los_c421_de_otra_carpeta_no_se_usan(self):
        self.run_joan("run_1", [("o/cadena", B, C, "ok")])
        self.run_joan("run_2", [], [("o/cadena", B, C, "C421")])
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.codigos(), {("o/cadena", B, C): {"C100"}})


class Marcadas(Base):
    PAREJA = ("o/repetidas", A, B)

    def setUp(self):
        super().setUp()
        self.run_joan("run_1", [(*self.PAREJA, "ok"), ("o/texto", A, B, "ok")])

    def marcadas(self):
        return I.leer_csv(self.salida / "parejas_marcadas.csv")

    def test_filas_repetidas_sin_comprobar_y_despues_comprobadas(self):
        self.assertEqual(self.lanzar(), 0)
        (m,) = self.marcadas()
        self.assertEqual((m["dataset_id"], m["motivo"]), ("o/repetidas", M.FILAS))
        self.assertEqual(self.codigos()[self.PAREJA], {"C000", "C710"})     # el C710 que sobra sin comprobar
        self.assertEqual(set(self.hub.bajados), {"README.md"})
        hechas = len(I.leer_csv(self.salida / "cache_metadatos" / "pares_hechos.csv"))

        self.assertEqual(self.lanzar("--comprobar-filas"), 0)
        self.assertEqual(self.marcadas(), [])
        self.assertIn("parte.csv", self.hub.bajados)                        # ahora sí lee las tablas
        self.assertEqual(len(I.leer_csv(self.salida / "cache_metadatos" / "pares_hechos.csv")), hechas + 1)

    def test_por_encima_del_tope_se_salta_solo_la_fragmentacion(self):
        self.assertEqual(self.lanzar("--max-lecturas-par", "3"), 0)
        (m,) = self.marcadas()                                              # 2 + 2 patrones > 3; o/texto, 1 + 1
        self.assertEqual((m["motivo"], m["n_lecturas"], m["codigos"]), (M.TOPE, "4", "C000"))
        self.assertEqual(self.codigos()[self.PAREJA], {"C000"})             # las demás reglas, sí
        self.assertEqual(self.resumen()["marcadas"], {M.TOPE: 1})
        # con un tope en el que cabe, se repite sola
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.marcadas()[0]["motivo"], M.FILAS)

    def test_las_sustituciones_se_quitan_al_acabar(self):
        from agente.reglas import fragmentacion
        antes = (fragmentacion.filas_repetidas, fragmentacion.regla_fragmentacion)
        self.lanzar()
        self.assertEqual((fragmentacion.filas_repetidas, fragmentacion.regla_fragmentacion), antes)


class Reanudar(Base):
    def setUp(self):
        super().setUp()
        self.run_joan("run_1", [("o/cadena", A, B, "ok"), ("o/cadena", B, C, "ok"), ("o/texto", A, B, "ok")])

    def test_max_pares_y_seguir_da_lo_mismo_que_de_una_vez(self):
        self.assertEqual(self.lanzar("--max-pares", "1"), 0)
        self.assertEqual(self.resumen()["parejas_hechas"], 1)
        self.assertIn("PARCIAL", self.pantalla)
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.resumen()["esta_ejecucion"]["parejas"], 2)
        a_trozos = (self.salida / "metadata_7" / "change_classification.csv").read_bytes()
        arboles = self.hub.arboles
        self.assertEqual(self.lanzar(), 0)                                  # nada pendiente: no pide nada
        self.assertEqual(self.hub.arboles, arboles)
        self.salida = self.tmp / "otra"
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual((self.salida / "metadata_7" / "change_classification.csv").read_bytes(), a_trozos)

    def test_parar_entre_parejas(self):
        original = M.Estado.apuntar

        def apuntar(estado, fila):
            original(estado, fila)
            (self.salida / "PARAR").touch()
        with mock.patch.object(M.Estado, "apuntar", apuntar):
            self.assertEqual(self.lanzar("--hilos", "1"), 0)
        self.assertTrue(self.resumen()["parado"])
        self.assertEqual(self.resumen()["parejas_hechas"], 1)
        self.assertEqual(self.lanzar(), 0)                                  # quita el PARAR y sigue
        self.assertEqual(self.resumen()["parejas_hechas"], 3)

    def test_una_pareja_incompleta_no_se_exporta_y_se_reintenta(self):
        self.hub.fallan = {"README.md"}
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.codigos(), {})
        malas = I.leer_csv(self.salida / "parejas_no_exportadas.csv")
        self.assertEqual({r["estado"] for r in malas}, {M.INCOMPLETA})
        self.hub.fallan = set()
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.codigos()[("o/cadena", A, B)], {"C000"})
        self.assertEqual(I.leer_csv(self.salida / "parejas_no_exportadas.csv"), [])

    def test_un_metadato_igual_en_las_dos_versiones_que_no_se_baja_no_importa(self):
        nombre = "results_2023-08-29T19:38:59.json"                         # en Windows no se puede crear
        for version in self.hub.repos["o/cadena"].values():
            version[nombre] = b"{}"
        self.hub.fallan = {nombre}
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.codigos()[("o/cadena", A, B)], {"C000"})
        self.assertEqual(I.leer_csv(self.salida / "parejas_no_exportadas.csv"), [])
        # si cambia entre las dos versiones, sí importa
        self.hub.repos["o/cadena"][B][nombre] = b"{1}"
        self.salida = self.tmp / "otra"
        self.assertEqual(self.lanzar(), 0)
        self.assertNotIn(("o/cadena", A, B), self.codigos())
        self.assertEqual(len(I.leer_csv(self.salida / "parejas_no_exportadas.csv")), 2)

    def test_rutas_de_mas_de_260_caracteres(self):
        larga = "/".join(["d" * 64] * 4) + "/CITATION.cff"
        self.hub.repos["o/cadena"][B][larga] = b"title: x\n"
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(I.leer_csv(self.salida / "parejas_no_exportadas.csv"), [])
        self.assertIn(larga, self.hub.bajados)
        self.assertEqual(self.resumen()["parejas_hechas"], 3)

    def test_un_repositorio_que_ya_no_existe_no_para_el_resto(self):
        del self.hub.repos["o/cadena"]
        self.assertEqual(self.lanzar(), 0)
        self.assertEqual(self.resumen()["parejas_hechas"], 1)
        self.assertEqual({r["estado"] for r in I.leer_csv(self.salida / "parejas_no_exportadas.csv")}, {M.ERROR})

    def test_dos_a_la_vez_sobre_la_misma_cache(self):
        with M.masiva.Cerrojo(self.salida / "cache_metadatos"):
            self.assertEqual(self.lanzar(), M.masiva.CERROJO)


class Validador(Base):
    def validar(self, filas_csv, columnas=("dataset_id", "version_from", "version_to", "code", "description"),
                nombre="metadata_1"):
        parejas = [{"repo": "o/x", "version_a": A, "version_b": B, "estado_joan": "too_large"}]
        carpeta = self.tmp / nombre
        carpeta.mkdir()
        with open(carpeta / "change_classification.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([columnas, *filas_csv])
        return M.validar(carpeta, parejas)

    def test_correcto_y_tabla_por_estado(self):
        errores, tabla = self.validar([("o/x", A, B, "C000", ""), ("o/x", A, B, "C720", "")])
        self.assertEqual(errores, [])
        self.assertEqual(tabla, {"C000": {"too_large": 1}, "C720": {"too_large": 1}})

    def test_falta_una_columna(self):
        self.assertIn("description", self.validar([("o/x", A, B, "C000")], M.formato_joan.CLASSIFICATION_COLUMNS[:4])[0][0])

    def test_codigo_del_motor_de_joan(self):
        self.assertIn("C421", self.validar([("o/x", A, B, "C421", "")])[0][0])

    def test_codigo_sin_decidir(self):
        self.assertIn("C000/C100", self.validar([("o/x", A, B, "C000/C100", "")])[0][0])

    def test_pareja_que_no_existe(self):
        self.assertIn("comparison_status.csv", self.validar([("o/x", B, A, "C000", "")])[0][0])

    def test_filas_repetidas(self):
        self.assertIn("repetidas", self.validar([("o/x", A, B, "C000", "a"), ("o/x", A, B, "C000", "b")])[0][0])

    def test_nombre_de_la_carpeta(self):
        self.assertIn("metadata_<número>", self.validar([], nombre="metadata_x")[0][0])

    def test_falta_el_archivo(self):
        self.assertEqual(M.validar(self.tmp / "metadata_9", [])[0], ["falta change_classification.csv"])


if __name__ == "__main__":
    unittest.main()
