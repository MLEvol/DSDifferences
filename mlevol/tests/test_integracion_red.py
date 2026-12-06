"""Pruebas CON RED (solo con RUN_NETWORK_TESTS=1 y HF_TOKEN, la misma convención que las de Joan).

1. Los 4 pares de prueba_sep (fixtures/prueba_sep_versions.csv): `python -m mlevol --versiones …` con conexión
   (descarga, Fase 2 de Joan, agente, informe) y después `--sin-conexion` sobre una copia: los dos informes son
   iguales, sin intentos de conexión, y lo que Joan ya bajó el agente lo enlaza en lugar de bajarlo otra vez.
2. Un par real identical_content (J0017 de la medición srv_a, risaleinur/risalei-nur-text-audio): se descarga y se
   analiza sin conexión con 0 intentos; las columnas de sus Parquet (leídas solo por el final, sin pyarrow) son las
   mismas que da pyarrow.
3. La descarga en un venv LIGERO (solo mlevol/requirements-descarga.txt, sin numpy, pandas ni pyarrow, como en
   el servidor de descarga) da, analizada sin conexión en el venv completo, el mismo informe que la descarga del venv completo.
   Crear el venv tarda; MLEVOL_VENV_LIGERO=<carpeta> usa uno ya hecho.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import _integracion as I

PAR_J0017 = ("par,repo,version_a,version_b,etiqueta_a,etiqueta_b,origen\n"
             "A17,risaleinur/risalei-nur-text-audio,ebfcc493001d85747479cf077f0dae6f9ff8dfac,"
             "1c3b2fe79b4c8885a01f7404ff6e87cffbaa4811,v1.0.0,v1.0.1,tag\n")
SIN_COMPARAR = {"intentos_conexion"}          # con conexión no se cuentan (vacío); sin conexión, 0


def informe(ruta):
    return [{k: v for k, v in f.items() if k not in SIN_COMPARAR} for f in I.leer_csv(ruta)]


@unittest.skipUnless(I.con_red(), "con red: RUN_NETWORK_TESTS=1 y HF_TOKEN")
class TestConRed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carpeta = I.carpeta_corta()
        cls.con = cls.carpeta / "con"
        cls.p_con = I.mlevol("--versiones", I.VERSIONS_PRUEBA_SEP, "--salida", cls.con, "--backend", "ninguno")

    @classmethod
    def tearDownClass(cls):
        I.borrar(cls.carpeta)

    def test_1_cuatro_pares_con_y_sin_conexion(self):
        self.assertEqual(self.p_con.returncode, 0, I.salida_de(self.p_con))
        con = informe(self.con / "informe_comun.csv")
        self.assertEqual(len(con), 4)
        for f in con:
            for k, v in I.ESPERADO_PRUEBA_SEP[f["par"]].items():
                self.assertEqual(f[k], v, (f["par"], k))
            self.assertEqual(f["estado_agente"], "ok")
        tiempos = I.leer_csv(self.con / "descarga" / "tiempos_descarga.csv")
        self.assertGreater(sum(int(t["n_enlazados_agente"] or 0) for t in tiempos), 0,
                           "lo que Joan ya bajó, el agente lo enlaza")
        sin = self.carpeta / "sin"
        shutil.copytree(self.con, sin)
        p = I.mlevol("--sin-conexion", "--salida", sin, "--backend", "ninguno", env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertEqual(informe(sin / "informe_comun_sin_conexion.csv"), con)
        info = json.loads((sin / "informe_comun_sin_conexion.json").read_text(encoding="utf-8"))
        self.assertEqual(info["intentos_conexion"], 0)
        # sin conexión no se bajó nada: la caché compartida no cambió
        self.assertEqual(I.leer_csv(sin / "descarga" / "tiempos_descarga.csv"), tiempos)

    def test_2_identical_content_j0017(self):
        salida = self.carpeta / "j17"
        salida.mkdir()
        (salida / "entrada.csv").write_text(PAR_J0017, encoding="utf-8")
        p = I.mlevol("descargar", "--pares", salida / "entrada.csv", "--salida", salida, "--min-libre-gb", "1")
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        e = json.loads((salida / "descarga" / "manifiesto.json").read_text(encoding="utf-8"))["pares"]["A17"]
        self.assertEqual((e["estado_joan"], e["estado_descarga"], e["faltan"]), ("identical_content", "completa", []))
        q = I.mlevol("--sin-conexion", "--salida", salida, "--backend", "ninguno", env=I.entorno(sin_token=True))
        self.assertEqual(q.returncode, 0, I.salida_de(q))
        f = I.leer_csv(salida / "informe_comun_sin_conexion.csv")[0]
        self.assertEqual((f["estado_joan"], f["estado_agente"], f["intentos_conexion"]), ("identical_content", "ok", "0"))
        # columnas de los Parquet leídas sin pyarrow = pyarrow sobre el archivo remoto
        import pyarrow.parquet as pq
        from huggingface_hub import HfFileSystem
        fs = HfFileSystem(token=os.environ.get("HF_TOKEN"))
        cols = json.loads((salida / "agente" / "cache" / "A17" / "A" / "columnas.json").read_text(encoding="utf-8"))
        parquet = {r: c for r, c in cols.items() if r.endswith(".parquet")}
        self.assertTrue(parquet)
        for ruta, columnas in parquet.items():
            with fs.open(f"datasets/{e['repo']}@{e['sha_A']}/{ruta}", "rb", block_size=256 * 1024) as fh:
                esperado = [n for n in pq.read_schema(fh).names if not n.startswith("__index_level_")]
            self.assertEqual(columnas, esperado, ruta)

    def test_3_descarga_en_venv_ligero(self):
        self.assertEqual(self.p_con.returncode, 0, I.salida_de(self.p_con))
        venv = Path(os.environ["MLEVOL_VENV_LIGERO"]) if os.environ.get("MLEVOL_VENV_LIGERO") else \
            self.carpeta / "venv_ligero"
        py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not py.exists():
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
            subprocess.run([str(py), "-m", "pip", "install", "-q", "-r", str(I.MLEVOL / "requirements-descarga.txt")],
                           check=True, timeout=1200)
        sin_pesados = subprocess.run([str(py), "-c", "import importlib.util as u; print([m for m in "
                                      "('numpy','pandas','pyarrow','duckdb','dbt','streamlit') if u.find_spec(m)])"],
                                     capture_output=True, text=True)
        self.assertEqual(sin_pesados.stdout.strip(), "[]", "el venv ligero no puede tener numpy, pandas ni pyarrow")
        ligero = self.carpeta / "ligero"
        p = subprocess.run([str(py), "-m", "mlevol", "descargar", "--versiones", str(I.VERSIONS_PRUEBA_SEP),
                            "--salida", str(ligero), "--min-libre-gb", "1"], cwd=I.RAIZ, env=I.entorno(),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        desc = json.loads((ligero / "descarga" / "descarga.json").read_text(encoding="utf-8"))
        self.assertEqual(desc["modulos_prohibidos_cargados"], [])
        self.assertEqual(desc["pares_completos"], 4)
        q = I.mlevol("--sin-conexion", "--salida", ligero, "--backend", "ninguno", env=I.entorno(sin_token=True))
        self.assertEqual(q.returncode, 0, I.salida_de(q))
        self.assertEqual(informe(ligero / "informe_comun_sin_conexion.csv"), informe(self.con / "informe_comun.csv"))


if __name__ == "__main__":
    unittest.main()
