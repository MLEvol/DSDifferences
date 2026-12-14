"""La descarga (python -m mlevol descargar) en pares en los que Joan NO descarga nada, con un Hub simulado (sin red).

En una medición anterior, J0017 (identical_content) falló sin conexión porque faltaba un archivo del agente: la
descarga del agente dependía de lo que bajaba Joan, y el Parquet representativo, que el agente solo lee por el final,
se intentaba bajar entero y pasaba del tope. Aquí, para identical_content, absent_new y too_large (con
--incluir-grandes):
  1. la descarga deja completo lo que necesita el agente (manifiesto sin "faltan"), aunque Joan no baje nada;
  2. `python -m mlevol --sin-conexion` analiza el par con 0 intentos de conexión.
Más el bloqueador de imports (código 3).
"""
import hashlib
import json
import textwrap
import unittest

import _integracion as I
import pyarrow as pa
import pyarrow.parquet as pq

SHA_A, SHA_B = hashlib.sha1(b"A").hexdigest(), hashlib.sha1(b"B").hexdigest()
README = "---\nlicense: mit\nlanguage:\n- es\n---\n# Datos de prueba\n"


def preparar_repo(carpeta, versiones):
    """versiones: {sha: {ruta: bytes}} -> repositorio.json para _hub_simulado.py."""
    revs = {}
    for sha, archivos in versiones.items():
        revs[sha] = {}
        for ruta, datos in archivos.items():
            local = carpeta / "repo" / sha / ruta
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(datos)
            revs[sha][ruta] = {"archivo": str(local)}
    spec = carpeta / "repositorio.json"
    spec.write_text(json.dumps({"repo": "prueba/simulado", "revisiones": revs}), encoding="utf-8")
    pares = carpeta / "pares.csv"
    pares.write_text("par,repo,version_a,version_b\nS01,prueba/simulado," + SHA_A + "," + SHA_B + "\n",
                     encoding="utf-8")
    return spec, pares


def parquet(columnas, n=200):
    import io
    b = io.BytesIO()
    pq.write_table(pa.table({c: [f"{c}-{i}" for i in range(n)] for c in columnas}), b)
    return b.getvalue()


def csv(columnas, n=20, desde=0):
    return ("\n".join([",".join(columnas)] + [",".join(f"{c}{i}" for c in columnas) for i in range(desde, desde + n)])
            + "\n").encode()


class TestJoanNoDescargaNada(unittest.TestCase):
    def ejecutar(self, versiones, *opciones, estado_joan, agente_aplica=True):
        carpeta = I.carpeta_corta()
        try:
            spec, pares = preparar_repo(carpeta, versiones)
            salida = carpeta / "s"
            p = I.python("mlevol/tests/_hub_simulado.py", spec, "--pares", pares, "--salida", salida,
                         "--min-libre-gb", "0", *opciones, env=I.entorno(sin_token=True))
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            man = json.loads((salida / "descarga" / "manifiesto.json").read_text(encoding="utf-8"))
            e = man["pares"]["S01"]
            self.assertEqual(e["estado_joan"], estado_joan, e)
            self.assertEqual(e["estado_descarga"], "completa", e)
            self.assertEqual(e["faltan"], [], e)
            self.assertEqual(e["agente"]["aplica"], agente_aplica)
            hub = json.loads((salida / "hub_simulado.json").read_text(encoding="utf-8"))
            self.assertEqual(hub["hf_hub_download_cache"], 0, "Joan no tenía que bajar nada")
            desc = json.loads((salida / "descarga" / "descarga.json").read_text(encoding="utf-8"))
            self.assertEqual(desc["modulos_prohibidos_cargados"], [])

            q = I.mlevol("--sin-conexion", "--salida", salida, "--backend", "ninguno", *(
                ["--incluir-grandes"] if "--incluir-grandes" in opciones else []), env=I.entorno(sin_token=True))
            self.assertEqual(q.returncode, 0, I.salida_de(q))
            f = I.leer_csv(salida / "informe_comun_sin_conexion.csv")[0]
            self.assertEqual(f["estado_joan"], estado_joan)
            self.assertEqual(f["intentos_conexion"], "0", f)
            if agente_aplica:
                self.assertEqual(f["estado_agente"], "ok", f)
                # el agente leyó el historial sin conexión. (8-dic) Los commits ya no dan C000: van en datos_par
                r = json.loads((salida / "agente" / "resultados" / "S01.json").read_text(encoding="utf-8"))
                self.assertIsNotNone(r.get("datos_par"), r.keys())
            else:
                self.assertTrue(f["estado_agente"].startswith("no_aplica"), f)
            info = json.loads((salida / "informe_comun_sin_conexion.json").read_text(encoding="utf-8"))
            self.assertEqual(info["intentos_conexion"], 0, info)
            return man, hub
        finally:
            I.borrar(carpeta)

    def test_identical_content_con_parquet_que_pasa_del_tope(self):
        """El caso de J0017: mismo contenido en A y en B, dos patrones Parquet; con un tope de ~100 bytes el
        Parquet entero no se bajaría nunca. Las columnas salen de su final (sin bajarlo)."""
        datos = {"README.md": README.encode(), "data/train-00000.parquet": parquet(["texto", "audio"]),
                 "data/test-00000.parquet": parquet(["texto", "audio"], 50)}
        man, hub = self.ejecutar({SHA_A: datos, SHA_B: dict(datos)}, "--max-dataset-mb", "0.0001",
                                 estado_joan="identical_content")
        necesarios = man["pares"]["S01"]["agente"]["necesarios"]
        self.assertIn(["A", "columnas", "data/test-00000.parquet"], necesarios)
        self.assertEqual(man["pares"]["S01"]["agente"]["omitidos_por_tope"], [])
        self.assertGreater(hub["hffs_open"], 0)               # lectura parcial, no hf_hub_download
        self.assertEqual(hub["hf_hub_download_local_dir"], 2)  # solo los README (metadatos de A y de B)

    def test_absent_new(self):
        """B no tiene datos: Joan no compara ni baja; el agente sí necesita las tablas de A (dos patrones, los datos
        cambian de A a B: filas_repetidas puede leerlas)."""
        a = {"README.md": README.encode(), "parte-1.csv": csv(["x", "y"]), "otra.csv": csv(["x", "y"], 5, 3)}
        b = {"README.md": (README + "\nYa no hay datos.\n").encode()}
        man, hub = self.ejecutar({SHA_A: a, SHA_B: b}, estado_joan="absent_new")
        necesarios = man["pares"]["S01"]["agente"]["necesarios"]
        self.assertIn(["A", "datos", "otra.csv"], necesarios)
        self.assertIn(["A", "datos", "parte-1.csv"], necesarios)

    def test_too_large_con_incluir_grandes(self):
        a = {"README.md": README.encode(), "data/train.parquet": parquet(["a", "b"])}
        b = {"README.md": README.encode(), "data/train.parquet": parquet(["a", "b", "c"])}
        self.ejecutar({SHA_A: a, SHA_B: b}, "--max-dataset-mb", "0.0001", "--incluir-grandes",
                      estado_joan="too_large")

    def test_too_large_sin_incluir_grandes(self):
        a = {"README.md": README.encode(), "data/train.parquet": parquet(["a", "b"])}
        b = {"README.md": README.encode(), "data/train.parquet": parquet(["a", "b", "c"])}
        self.ejecutar({SHA_A: a, SHA_B: b}, "--max-dataset-mb", "0.0001", estado_joan="too_large",
                      agente_aplica=False)


def arbol(archivos):
    """Árbol guardado ({path, size, blob_id, lfs_sha256}) de {ruta: bytes}."""
    return [{"path": r, "size": len(d), "blob_id": hashlib.sha1(d).hexdigest(), "lfs_sha256": None}
            for r, d in archivos.items()]


class TestTopeDeArchivos(unittest.TestCase):
    """El tope de archivos por par (max_archivos_par de la descarga masiva, --max-archivos-par de descargar): con
    el Descargador real y la previsión con los árboles, antes de bajar nada."""

    A = {"README.md": README.encode(), **{f"data/parte-{i}.csv": csv(["x", "y"], 3, i) for i in range(3)},
         "otra.csv": csv(["x", "y"], 2)}
    B = {"README.md": README.encode(), **{f"data/parte-{i}.csv": csv(["x", "y"], 4, i) for i in range(3)},
         "otra.csv": csv(["x", "y"], 2)}

    def test_prever_par(self):
        from integracion.descarga import prever_par
        p = prever_par(arbol(self.A), arbol(self.B), ("csv",), 500 * 1024 ** 2)
        self.assertEqual((p["estado"], p["archivos_joan"]), ("pending", 8))        # 4 tablas en A y 4 en B
        self.assertEqual(p["archivos_agente"], 2)                                  # los README; lo demás, de Joan
        self.assertEqual(p["archivos_total"], 10)
        self.assertEqual(p["bytes_joan"], sum(len(v) for k, v in self.A.items() if k.endswith(".csv"))
                         + sum(len(v) for k, v in self.B.items() if k.endswith(".csv")))
        iguales = prever_par(arbol(self.A), arbol(self.A), ("csv",), 500 * 1024 ** 2)
        # Joan no baja nada, pero el agente lee las columnas de cada patrón (2 en A y 2 en B) y los README
        self.assertEqual((iguales["estado"], iguales["archivos_joan"], iguales["archivos_agente"]),
                         ("identical_content", 0, 6))
        grande = prever_par(arbol(self.A), arbol(self.B), ("csv",), 10)
        self.assertEqual((grande["estado"], grande["archivos_total"]), ("too_large", 0))   # sin --incluir-grandes

    def test_demasiados_archivos_no_pide_nada(self):
        carpeta = I.carpeta_corta()
        try:
            spec, pares = preparar_repo(carpeta, {SHA_A: self.A, SHA_B: self.B})
            salida = carpeta / "s"
            p = I.python("mlevol/tests/_hub_simulado.py", spec, "--pares", pares, "--salida", salida,
                         "--min-libre-gb", "0", "--max-archivos-par", "9", env=I.entorno(sin_token=True))
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            e = json.loads((salida / "descarga" / "manifiesto.json").read_text(encoding="utf-8"))["pares"]["S01"]
            self.assertEqual(e["estado_descarga"], "demasiados_archivos", e)
            self.assertEqual(e["agente"], {"aplica": False, "motivo": "demasiados_archivos"})
            self.assertEqual(e["previsto"]["archivos_total"], 10)
            hub = json.loads((salida / "hub_simulado.json").read_text(encoding="utf-8"))
            self.assertEqual((hub["hf_hub_download_cache"], hub["hf_hub_download_local_dir"]), (0, 0))
            f = I.leer_csv(salida / "descarga" / "tiempos_descarga.csv")[0]
            self.assertEqual((f["estado_joan"], f["archivos_previstos"], f["archivos_previstos_joan"]),
                             ("demasiados_archivos", "10", "8"))
            self.assertFalse((salida / "agente" / "cache" / "S01").exists())
        finally:
            I.borrar(carpeta)

    def test_reclasificado_sin_conexion_joan_download_failed(self):
        """Un par bajado entero (Joan tiene sus archivos en la caché) y después reclasificado demasiados_archivos
        (masiva --aplicar-tope-a-intentados): en el análisis sin conexión Joan da download_failed sin leer nada, como a
        un par que nunca se bajó, y el agente no_aplica; 0 intentos de conexión."""
        from integracion import masiva
        from integracion.descarga import prever_par
        carpeta = I.carpeta_corta()
        try:
            spec, pares = preparar_repo(carpeta, {SHA_A: self.A, SHA_B: self.B})
            raiz = carpeta / "raiz"
            salida = masiva.carpeta_bloque(raiz, 0)                   # la carpeta de una descarga = la de un bloque
            p = I.python("mlevol/tests/_hub_simulado.py", spec, "--pares", pares, "--salida", salida,
                         "--min-libre-gb", "0", env=I.entorno(sin_token=True))
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            hub = json.loads((salida / "hub_simulado.json").read_text(encoding="utf-8"))
            self.assertGreater(hub["hf_hub_download_cache"], 0)       # Joan sí bajó sus archivos
            plan = prever_par(arbol(self.A), arbol(self.B), ("csv",), 500 * 1024 ** 2)
            fila = {"bloque": 0, "par": "S01", "repo": "prueba/simulado", "estado_descarga": "completa",
                    "estado_inicial": plan["estado"],
                    **{k: plan[k] for k in ("archivos_joan", "bytes_joan", "archivos_agente", "bytes_agente",
                                            "archivos_total")}}
            hechos = masiva.reclasificar_intentados(raiz, 2, [fila], registro=lambda *a: None)
            self.assertEqual([x["par"] for x in hechos], ["S01"])

            q = I.mlevol("--sin-conexion", "--salida", salida, "--backend", "ninguno", env=I.entorno(sin_token=True))
            self.assertEqual(q.returncode, 0, I.salida_de(q))
            f = I.leer_csv(salida / "informe_comun_sin_conexion.csv")[0]
            self.assertEqual(f["estado_joan"], "download_failed", f)
            self.assertTrue(f["estado_agente"].startswith("no_aplica"), f)
            self.assertEqual(f["estado_descarga"], "demasiados_archivos", f)
            self.assertEqual(f["intentos_conexion"], "0", f)
            estados = [r["status"] for r in I.leer_csv(next((salida / "joan").glob("run_*/comparison_status.csv")))]
            self.assertEqual(estados, ["download_failed"])
        finally:
            I.borrar(carpeta)

    def test_no_comparar_demasiados_no_acumula(self):
        """Dos análisis en el mismo proceso con salidas distintas: los excluidos son los de la última."""
        from types import SimpleNamespace as N
        from integracion import joan
        leidos = []
        pairs = N(compare_datasets=lambda repo, c, old, new, *a, **k: leidos.append(repo) or c)
        cmp_ = lambda: N(status="pending")                                     # noqa: E731
        joan.no_comparar_demasiados(pairs, {("o/x", "a", "b")}, registro=lambda *a: None)
        self.assertEqual(pairs.compare_datasets("o/x", cmp_(), N(revision="a"), N(revision="b")).status,
                         "download_failed")
        self.assertEqual(leidos, [])
        joan.no_comparar_demasiados(pairs, set(), registro=lambda *a: None)
        self.assertEqual(pairs.compare_datasets("o/x", cmp_(), N(revision="a"), N(revision="b")).status, "pending")
        self.assertEqual(leidos, ["o/x"])
        hecho = N(status="identical_content")                                  # solo los que Joan iba a comparar
        joan.no_comparar_demasiados(pairs, {("o/x", "a", "b")}, registro=lambda *a: None)
        self.assertEqual(pairs.compare_datasets("o/x", hecho, N(revision="a"), N(revision="b")).status,
                         "identical_content")

    def test_par_cortado_atraviesa_bajar_joan(self):
        """ParCortado no se queda en el `except Exception` del bucle de Joan (no sale download_failed)."""
        from integracion import comun, descarga
        carpeta = I.carpeta_corta()
        try:
            d = descarga.Descargador.__new__(descarga.Descargador)
            d.arboles, d.min_libre_gb, d.salida, d.token = carpeta / "arboles", 0.0, carpeta, None
            for sha, archivos in ((SHA_A, self.A), (SHA_B, self.B)):
                ruta = d.arboles / comun.nombre_repo("o/d") / f"{sha}.json"
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_text(json.dumps(arbol(archivos)), encoding="utf-8")
            pedidos = []
            d.try_to_load_from_cache = lambda *a, **k: None
            d.hf_hub_download = lambda **k: pedidos.append(k["filename"])
            d._hf = d._vigilado(lambda f, *a, **k: f(*a, **k))
            (carpeta / "PARAR").touch()
            d.vigilante = descarga.Vigilante(None, carpeta / "PARAR")
            fila, entrada = {}, {"joan": {}}
            fa = tuple(r for r in self.A if r.endswith(".csv"))
            with self.assertRaises(descarga.ParCortado):
                d.bajar_joan({"repo": "o/d", "version_a": SHA_A, "version_b": SHA_B}, fila, entrada, "pending", fa, fa)
            self.assertEqual(pedidos, [])
            self.assertNotIn("estado_joan", fila)
        finally:
            I.borrar(carpeta)


class TestBloqueador(unittest.TestCase):
    def comprobar_bloqueado(self, modulo):
        script = textwrap.dedent(f"""
            import sys
            sys.path.insert(0, "mlevol"); sys.path.insert(0, "src")
            from integracion import bloqueador
            bloqueador.instalar()
            try:
                import {modulo}
            except BaseException:
                print("NO DEBERIA LLEGAR AQUI")
            print("NI AQUI")
        """)
        p = I.python("-c", script, env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 3, I.salida_de(p))
        self.assertIn(f"IMPORT BLOQUEADO: {modulo}", p.stderr)
        self.assertNotIn("AQUI", p.stdout)

    def test_pandas_y_pyarrow(self):
        self.comprobar_bloqueado("pandas")
        self.comprobar_bloqueado("pyarrow")

    def test_modulos_de_joan(self):
        self.comprobar_bloqueado("eligibility_scan")
        self.comprobar_bloqueado("diffengine")

    def test_descargar_no_carga_nada_prohibido(self):
        """`python -m mlevol descargar` importa todo lo suyo (y lo del agente) sin pandas, pyarrow ni Joan."""
        script = textwrap.dedent("""
            import sys
            sys.argv = ["mlevol", "descargar", "--help"]
            sys.path.insert(0, "mlevol")
            from integracion import bloqueador
            bloqueador.instalar()
            from integracion import descarga
            from integracion.descarga import Descargador
            import agente.recoleccion.hechos_version, agente.recoleccion.historial, agente.reglas.fragmentacion
            print("PROHIBIDOS", bloqueador.modulos_cargados()[1])
        """)
        p = I.python("-c", script, env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertIn("PROHIBIDOS []", p.stdout)


if __name__ == "__main__":
    unittest.main()
