"""`python -m mlevol.un_par`: compara dos versiones (zips o carpetas) sin conexión y escribe la tabla en inglés.

    python -m mlevol.un_par --a A.zip --b B.zip --salida carpeta [--nombre-a X --nombre-b Y]

Escribe <salida>/differences.json (todo el diccionario de comparar_par) y <salida>/differences.csv (las 7 columnas,
UTF-8), y muestra un resumen y el tiempo. Sin red: HF_HUB_OFFLINE=1 antes de importar huggingface_hub y el audit hook de
integracion/sin_conexion.py (cualquier conexión que no sea a localhost corta el proceso). No cambia `python -m mlevol`.
"""
import argparse
import csv
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path


def argumentos(argv=None):
    p = argparse.ArgumentParser(prog="python -m mlevol.un_par",
                                description="Differences between two versions of a dataset (zip files or folders), "
                                            "offline: tables with the table engine and metadata with the agent rules "
                                            "(no language model).")
    p.add_argument("--a", required=True, help="version A (the old one): a .zip file or a folder")
    p.add_argument("--b", required=True, help="version B (the new one): a .zip file or a folder")
    p.add_argument("--nombre-a", default=None, help="name of version A (default: zip or folder name)")
    p.add_argument("--nombre-b", default=None, help="name of version B (default: zip or folder name)")
    p.add_argument("--salida", required=True, help="output folder (differences.json and differences.csv)")
    p.add_argument("--max-mb", type=float, default=500, help="zip limit: MB once uncompressed (default 500)")
    p.add_argument("--max-archivos", type=int, default=5000, help="zip limit: number of files (default 5000)")
    return p.parse_args(argv)


def preparar(ruta, tmp, lado, max_mb, max_archivos):
    """(carpeta de la versión, nombre por defecto): un zip se extrae con zip_seguro; una carpeta se usa tal cual."""
    from mlevol.un_par.zip_seguro import extraer_zip
    ruta = Path(ruta)
    if ruta.is_dir():
        return ruta, ruta.resolve().name
    if not ruta.is_file():
        raise FileNotFoundError(f"Version {lado}: {ruta} is neither a zip file nor a folder.")
    raiz = extraer_zip(ruta, Path(tmp) / lado, max_bytes=int(max_mb * 1024 ** 2), max_archivos=max_archivos)
    return raiz, ruta.stem


def escribir(salida, resultado):
    from mlevol.un_par import COLUMNAS
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "differences.json").write_text(json.dumps(resultado, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(salida / "differences.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(resultado["differences"])


def main(argv=None):
    args = argumentos(argv)
    os.environ["HF_HUB_OFFLINE"] = "1"                 # antes de que nada importe huggingface_hub
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    from mlevol.un_par import comparar_par
    from mlevol.un_par.zip_seguro import UnsafeZipError
    from integracion.sin_conexion import Guardia
    Guardia().instalar_audit_hook()
    t0 = time.perf_counter()
    tmp = tempfile.mkdtemp(prefix="unpar_zip_")
    try:
        ra, na = preparar(args.a, tmp, "A", args.max_mb, args.max_archivos)
        rb, nb = preparar(args.b, tmp, "B", args.max_mb, args.max_archivos)
        resultado = comparar_par(ra, rb, args.nombre_a or na, args.nombre_b or nb)
    except (UnsafeZipError, FileNotFoundError, NotADirectoryError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    segundos = time.perf_counter() - t0
    escribir(args.salida, resultado)
    h = resultado["header"]
    print(f"{h['version_a']} -> {h['version_b']}  (fork {h['fork_version']})")
    print(f"  tables: {h['comparison_status']}; files {h['n_files_a']} -> {h['n_files_b']}, rows {h['n_rows_a']} -> "
          f"{h['n_rows_b']}, columns {h['n_columns_a']} -> {h['n_columns_b']}")
    print(f"  {h['n_differences']} differences:")
    for d in resultado["differences"]:
        print(f"    {d['code']} {d['difference']:<34} {d['column_or_file'][:30]:<30} {d['detail'][:90]}")
    print(f"  output: {Path(args.salida) / 'differences.json'} and differences.csv")
    print(f"  time: {segundos:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
