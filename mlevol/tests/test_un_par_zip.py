"""Descompresión segura de los zips que sube el usuario (mlevol/un_par/zip_seguro.py).

Zip slip (`..` y rutas absolutas), enlaces simbólicos, tope de tamaño (también si la cabecera miente), tope de archivos,
una sola carpeta raíz, zip normal, archivo que no es un zip. Todos los zips se crean en carpetas temporales.
"""
import shutil
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import _integracion as I

if str(I.RAIZ) not in sys.path:
    sys.path.append(str(I.RAIZ))

from mlevol.un_par.zip_seguro import UnsafeZipError, extraer_zip  # noqa: E402


class TestZipSeguro(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="unpar_zip_test_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hacer_zip(self, entradas, nombre="v.zip"):
        """entradas: {nombre dentro del zip: bytes} o [(ZipInfo|nombre, bytes)]."""
        ruta = self.tmp / nombre
        with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
            for n, datos in (entradas.items() if isinstance(entradas, dict) else entradas):
                z.writestr(n, datos)
        return ruta

    def extraer(self, ruta, **k):
        destino = self.tmp / "salida"
        return extraer_zip(ruta, destino, **k), destino

    def assertRechaza(self, ruta, texto, **k):
        with self.assertRaises(UnsafeZipError) as cm:
            self.extraer(ruta, **k)
        self.assertIn(texto, str(cm.exception))
        self.assertEqual(list((self.tmp / "salida").iterdir()), [], "no debe quedar nada extraído")
        return cm.exception

    def test_zip_normal_con_una_carpeta_raiz(self):
        ruta = self.hacer_zip({"v1/README.md": b"# hi\n", "v1/data/t.csv": b"a,b\n1,2\n", "__MACOSX/v1/._t.csv": b"x"})
        raiz, destino = self.extraer(ruta)
        self.assertEqual(raiz, destino / "v1")
        self.assertEqual((raiz / "data" / "t.csv").read_bytes(), b"a,b\n1,2\n")
        self.assertFalse((destino / "__MACOSX").exists())

    def test_sin_carpeta_raiz_unica_se_usa_el_destino(self):
        raiz, destino = self.extraer(self.hacer_zip({"README.md": b"x", "data/t.csv": b"a\n1\n"}))
        self.assertEqual(raiz, destino)
        otra = self.tmp / "otra"
        self.assertEqual(extraer_zip(self.hacer_zip({"a/x.csv": b"a\n", "b/y.csv": b"b\n"}, "dos.zip"), otra), otra)

    def test_zip_slip_con_dos_puntos(self):
        e = self.assertRechaza(self.hacer_zip({"v1/../../fuera.txt": b"x"}), "outside the folder")
        self.assertFalse((self.tmp / "fuera.txt").exists())
        self.assertIsInstance(e, ValueError)

    def test_ruta_absoluta(self):
        self.assertRechaza(self.hacer_zip({"/etc/passwd": b"x"}), "absolute path")
        self.assertRechaza(self.hacer_zip({"C:/Windows/x.txt": b"x"}, "c.zip"), "absolute path")

    def test_enlace_simbolico(self):
        info = zipfile.ZipInfo("v1/enlace")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.assertRechaza(self.hacer_zip([("v1/a.csv", b"a\n"), (info, b"/etc/passwd")]), "symbolic link")

    def test_tope_de_archivos(self):
        ruta = self.hacer_zip({f"v1/f{i}.csv": b"a\n" for i in range(6)})
        self.assertRechaza(ruta, "more than 5 files", max_archivos=5)
        raiz = extraer_zip(ruta, self.tmp / "ok", max_archivos=6)
        self.assertEqual(len(list(raiz.iterdir())), 6)

    def test_tope_de_tamano(self):
        ruta = self.hacer_zip({"v1/grande.csv": b"0" * 5000})          # se comprime muy bien: el zip es pequeño
        self.assertLess(ruta.stat().st_size, 1000)
        self.assertRechaza(ruta, "too large", max_bytes=4000)

    def test_tope_de_tamano_aunque_la_cabecera_mienta(self):
        ruta = self.hacer_zip({"v1/grande.csv": b"0" * 5000})
        datos = bytearray(ruta.read_bytes())
        # tamaño descomprimido declarado (5000) -> 10, en la cabecera local y en el directorio central
        viejo, nuevo = (5000).to_bytes(4, "little"), (10).to_bytes(4, "little")
        self.assertEqual(datos.count(viejo), 2)
        ruta.write_bytes(bytes(datos).replace(viejo, nuevo))
        self.assertRechaza(ruta, "", max_bytes=4000)                   # o "too large" o "not a valid zip"

    def test_no_es_un_zip(self):
        ruta = self.tmp / "x.zip"
        ruta.write_bytes(b"esto no es un zip")
        self.assertRechaza(ruta, "not a valid zip")

    def test_zip_vacio_y_repetidos(self):
        self.assertRechaza(self.hacer_zip({"v1/": b""}), "no files")
        with self.assertWarns(UserWarning):                            # zipfile avisa del nombre repetido
            ruta = self.hacer_zip([("v1/a.csv", b"1"), ("v1/a.csv", b"2")], "rep.zip")
        self.assertRechaza(ruta, "same file twice")


if __name__ == "__main__":
    unittest.main()
