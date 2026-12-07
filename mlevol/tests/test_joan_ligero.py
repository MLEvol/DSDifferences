"""Carga ligera de Joan (integracion/joan_ligero.py) para la descarga masiva.

En subprocesos con el bloqueador, como en el servidor de descarga:
- carga las funciones REALES de Joan sin numpy, pandas ni scipy de verdad;
- usar un sustituto (pandas, diffengine.pairs…) o importar numpy para el proceso con código 3, aunque haya un try;
- el eligibility_report.csv y el versions.csv que escribe masiva.py sin pandas dicen lo mismo que los de Joan
  (write_results con pandas y VersionRow);
- `python -m mlevol masiva comprobar` revisa la máquina sin conectarse.
Y el limitador de peticiones.
"""
import json
import textwrap
import time
import unittest
from types import SimpleNamespace

import _integracion as I
from integracion import joan_ligero

CARGA = """
import sys; sys.path.insert(0, "mlevol")
from integracion import bloqueador, joan_ligero
bloqueador.instalar(permitidos=joan_ligero.PERMITIDOS)
J = joan_ligero.cargar(ficticio=True)
"""


def correr(cuerpo, **env):
    return I.python("-c", textwrap.dedent(CARGA) + textwrap.dedent(cuerpo), env=I.entorno(sin_token=True, **env))


class TestCargaLigera(unittest.TestCase):
    def test_carga_sin_numpy_ni_pandas(self):
        p = correr("""
            import json
            reales = sorted(m for m, mod in sys.modules.items() if m.split(".")[0] in ("numpy", "pandas", "scipy",
                            "pyarrow") and not bloqueador.es_sustituto(mod))
            print(json.dumps({"reales": reales, "prohibidos": bloqueador.modulos_cargados(joan_ligero.PERMITIDOS)[1],
                              "es": J.es.classify_dataset.__code__.co_filename,
                              "ve": J.ve.extract_versions_for_dataset.__code__.co_filename,
                              "token_real": J.token_real, "formatos": list(J.es.tabular_formats())}))
        """)
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        d = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual((d["reales"], d["prohibidos"]), ([], []))
        self.assertTrue(d["es"].replace("\\", "/").endswith("src/eligibility_scan.py"))
        self.assertTrue(d["ve"].replace("\\", "/").endswith("src/version_extractor.py"))

    def test_usar_un_sustituto_para_el_proceso(self):
        for uso in ("J.es.pd.DataFrame([])", "J.es.pairs.compare_revisions('a', 'b', 'c')",
                    "J.es.classification_frame([])", "J.es.version_pairs(J.es.pd.DataFrame())"):
            p = correr(f"""
                try:
                    {uso}
                except Exception:
                    print("TRAGADO")
                print("SIGUE")
            """)
            self.assertEqual(p.returncode, 3, uso + I.salida_de(p))
            self.assertNotIn("SIGUE", p.stdout)
            self.assertIn("USO DE UN MÓDULO SUSTITUIDO", p.stderr)

    def test_importar_numpy_sigue_bloqueado(self):
        p = correr("""
            try:
                import numpy
            except Exception:
                print("TRAGADO")
        """)
        self.assertEqual(p.returncode, 3, I.salida_de(p))
        self.assertIn("IMPORT BLOQUEADO: numpy", p.stderr)

    def test_comprobar(self):
        raiz = I.carpeta_corta("mlv_cmp_")
        self.addCleanup(I.borrar, raiz)
        p = I.mlevol("masiva", "comprobar", "--raiz", raiz, env=I.entorno(sin_token=True))
        self.assertIn("OK     carga ligera de Joan", p.stdout, I.salida_de(p))
        self.assertIn("OK     git version", p.stdout)
        self.assertIn("se puede escribir en la raíz", p.stdout)
        # el token puede estar o no en un .env de esta máquina: se dice, nunca se muestra
        self.assertTrue("HF_TOKEN encontrado (no se muestra)" in p.stdout or "ERROR  no hay HF_TOKEN" in p.stdout)
        self.assertEqual(p.returncode, 0 if "HF_TOKEN encontrado" in p.stdout else 1, I.salida_de(p))


class TestEntornoSinConexion(unittest.TestCase):
    def test_procesar_y_comprobar_avisan_de_hf_hub_offline(self):
        """En el servidor de GPU, tras `source entorno_mlevol.sh` (HF_HUB_OFFLINE=1 y un HF_TOKEN de relleno), masiva
        no puede conectarse: lo dice en lugar de fallar dataset a dataset."""
        raiz = I.carpeta_corta("mlv_off_")
        self.addCleanup(I.borrar, raiz)
        for env, texto in (({"HF_HUB_OFFLINE": "1"}, "HF_HUB_OFFLINE"), ({"HF_TOKEN": "sin_conexion"}, "de relleno")):
            p = I.mlevol("masiva", "procesar", "--raiz", raiz, env=I.entorno(**env))
            self.assertEqual(p.returncode, 1, I.salida_de(p))
            self.assertIn(texto, p.stderr)
            self.assertFalse((raiz / "config.json").exists())
            p = I.mlevol("masiva", "comprobar", "--raiz", raiz, env=I.entorno(**env))
            self.assertEqual(p.returncode, 1, I.salida_de(p))
            self.assertIn(texto, p.stdout)


class TestComprobacionDelGrafo(unittest.TestCase):
    def test_detecta_pandas_en_la_fase_0_y_cambios_del_pegamento(self):
        """Si Joan usara pandas en una función de la Fase 0 (o el motor en la Fase 1), comprobar_upstream lo dice."""
        import shutil
        import comprobar_upstream as cu
        tmp = I.carpeta_corta("mlv_graf_")
        self.addCleanup(I.borrar, tmp)
        for archivo in ("eligibility_scan.py", "version_extractor.py"):
            shutil.copy(I.RAIZ / "src" / archivo, tmp / archivo)
        alcanzables, problemas, _ = cu.grafo_ligero(tmp)
        self.assertEqual(problemas, [])
        self.assertIn(("es", "json_documents"), alcanzables)
        self.assertIn(("es", "cluster_commit_times"), alcanzables)       # desde version_extractor
        es = (tmp / "eligibility_scan.py").read_text(encoding="utf-8")
        es = es.replace("    url = hf_hub_url(dataset_id, path, repo_type=\"dataset\")",
                        "    pd.DataFrame()\n    url = hf_hub_url(dataset_id, path, repo_type=\"dataset\")", 1)
        (tmp / "eligibility_scan.py").write_text(es, encoding="utf-8")
        ve = (tmp / "version_extractor.py").read_text(encoding="utf-8")
        ve = ve.replace("    versions = order_versions_by_date(versions)",
                        "    es.pairs.compare_revisions()\n    versions = order_versions_by_date(versions)", 1)
        (tmp / "version_extractor.py").write_text(ve, encoding="utf-8")
        _, problemas, _ = cu.grafo_ligero(tmp)
        self.assertTrue(any("read_prefix usa pd" in p for p in problemas), problemas)
        self.assertTrue(any("extract_versions_for_dataset usa pairs" in p for p in problemas), problemas)
        es2 = es.replace('    log.info(f"Escaneig completat', '    log.info(f"Escaneig acabat', 1)
        (tmp / "eligibility_scan.py").write_text(es2, encoding="utf-8")
        self.assertNotEqual(cu.huella(tmp / "eligibility_scan.py", "iter_all_dataset_ids"), None)
        es3 = es.replace("            if dataset.disabled:\n", "            if dataset.disabled or False:\n", 1)
        (tmp / "eligibility_scan.py").write_text(es3, encoding="utf-8")
        self.assertNotEqual(cu.huella(tmp / "eligibility_scan.py", "iter_all_dataset_ids"),
                            cu.HUELLAS[("eligibility_scan", "iter_all_dataset_ids")])


class TestMismosCsvQueJoan(unittest.TestCase):
    def test_informe_y_versiones(self):
        """Con el venv completo: write_results de Joan (pandas) frente a masiva.escribir_informe, y versions.csv."""
        script = textwrap.dedent("""
            import csv, dataclasses, json, os, sys, tempfile
            sys.path.insert(0, "mlevol"); sys.path.insert(0, "src")
            import pandas as pd
            import eligibility_scan as es, version_extractor as ve
            from integracion import comun, masiva
            filas = [
                {"dataset_id": "a/x", "num_tags": 2, "num_branches": 1, "num_tabular_commits": 3, "eligible": True,
                 "eligibility_reason": "Criteri A: x", "status": "classified", "error_category": "", "error": "",
                 "tabular_commits": ["c"], "num_data_files": 4, "tabular_file_share": 0.25, "num_json_documents": 0,
                 "json_documents": "a.json;b-#.json", "created_at": "2024-01-01T00:00:00+00:00", "license": "mit,cc",
                 "downloads": 12},
                {"dataset_id": "a/y", "num_tags": 0, "num_branches": 1, "num_tabular_commits": 0, "eligible": False,
                 "eligibility_reason": "no elegible: menys de 2 tags", "status": "classified", "error_category": "",
                 "error": "", "tabular_commits": [], "num_data_files": None, "tabular_file_share": None,
                 "num_json_documents": None, "json_documents": "", "created_at": None, "license": None,
                 "downloads": None},
                {"dataset_id": "a/z", "num_tags": 0, "num_branches": 0, "num_tabular_commits": 0, "eligible": False,
                 "eligibility_reason": "", "status": "access_restricted", "error_category": "access_restricted",
                 "error": "403, \\"gated\\"", "tabular_commits": [], "num_data_files": None,
                 "tabular_file_share": None, "num_json_documents": None, "json_documents": "",
                 "created_at": "2023-05-05T00:00:00+00:00", "license": None, "downloads": 0},
            ]
            d = tempfile.mkdtemp()
            es.OUTPUT_DIR = d
            joan, _, _ = es.write_results(filas, 10)
            nuestro = os.path.join(d, "nuestro.csv")
            masiva.escribir_informe(nuestro, filas, set(es.INTERNAL_FIELDS))
            v = [ve.VersionRow("a/x", "v1", 1, "tag", "s1", "2024-01-01", "u", 10, 1, "ok", 5, 5, 1, 1),
                 ve.VersionRow("a/x", "v2", 2, "tag", "s2", None, "", None, 1, "size_error")]
            vj = os.path.join(d, "vj.csv"); vn = os.path.join(d, "vn.csv")
            pd.DataFrame([dataclasses.asdict(r) for r in v]).to_csv(vj, index=False, encoding="utf-8")
            comun.escribir_csv(vn, [dataclasses.asdict(r) for r in v], [f.name for f in dataclasses.fields(ve.VersionRow)])
            print(json.dumps({"joan": comun.leer_csv(joan), "nuestro": comun.leer_csv(nuestro),
                              "vj": comun.leer_csv(vj), "vn": comun.leer_csv(vn)}))
        """)
        p = I.python("-c", script, env=I.entorno(HF_TOKEN="prueba"))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        d = json.loads(p.stdout.strip().splitlines()[-1])

        def normal(filas):
            out = []
            for f in filas:
                g = {}
                for k, v in f.items():
                    try:
                        g[k] = float(v)
                    except ValueError:
                        g[k] = v
                out.append(g)
            return out
        self.assertEqual(list(d["joan"][0]), list(d["nuestro"][0]))         # mismas columnas, mismo orden
        self.assertEqual(normal(d["joan"]), normal(d["nuestro"]))
        self.assertEqual(list(d["vj"][0]), list(d["vn"][0]))
        self.assertEqual(normal(d["vj"]), normal(d["vn"]))


class TestLimitador(unittest.TestCase):
    def test_espacia_y_cuenta(self):
        lim = joan_ligero.Limitador(600)                     # una cada 0,1 s
        f = lim.envolver(lambda x: x + 1)
        t = time.monotonic()
        self.assertEqual([f(i) for i in range(4)], [1, 2, 3, 4])
        self.assertGreaterEqual(time.monotonic() - t, 0.28)
        self.assertEqual(lim.contador, 4)
        sin = joan_ligero.Limitador(0)
        sin.envolver(lambda: None)()
        self.assertEqual(sin.contador, 1)

    def test_cada_intento_de_with_retry_cuenta(self):
        def with_retry(fn, *a, max_retries=3, **k):
            for _ in range(max_retries - 1):
                try:
                    return fn(*a, **k)
                except ConnectionError:
                    pass
            return fn(*a, **k)
        errores = SimpleNamespace(with_retry=with_retry)
        lim = joan_ligero.Limitador(0)
        joan_ligero.limitar_peticiones(errores, lim)
        joan_ligero.limitar_peticiones(errores, lim)        # dos veces: no se envuelve dos veces
        fallos = iter([ConnectionError(), ConnectionError(), None])

        def llamada():
            e = next(fallos)
            if e:
                raise e
            return "ok"
        self.assertEqual(errores.with_retry(llamada, max_retries=3), "ok")
        self.assertEqual(lim.contador, 3)


if __name__ == "__main__":
    unittest.main()
