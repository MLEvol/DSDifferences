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
                self.assertIn("C000", f["codigos_agente_todos"])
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
