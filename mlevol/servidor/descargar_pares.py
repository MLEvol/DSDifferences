#!/usr/bin/env python3
"""
Descarga (en el servidor de descarga) todo lo que después necesitan, SIN conexión, la Fase 2 de Joan y el agente para los pares de
una medición (pares_joan.csv de medir_joan.py). No analiza nada: el análisis se hace en el servidor de GPU con
`python -m mlevol --sin-conexion --salida <medición>` (o, como antes, medir_joan.py --modo analizar-pares y
medir_agente.py --offline).

Desde la integración en mlevol_fork, este script es un envoltorio de `python -m mlevol descargar` (la única
implementación de la descarga: mlevol/integracion/descarga.py), con las opciones de siempre. Mantiene el
bloqueador de imports (numpy, pandas, pyarrow, scipy, sklearn, duckdb y los módulos de Joan: código de salida 3),
un par a la vez, --min-libre-gb, --max-pares, --pausa-seg y la concurrencia baja de hf_xet.

Cambio respecto a la versión anterior: lo que baja el agente ya no depende de lo que bajó Joan. Antes una tabla
solo se bajaba "si los archivos cambian de A a B o ya están en la caché de Joan"; en un par identical_content (J0017
de una medición anterior) faltaba un archivo sin conexión. Ver integracion/descarga.py.

Uso (servidor de descarga, con el venv ligero de mlevol/requirements-descarga.txt; ver LEEME_medicion.md):
    nice -n 10 python mlevol/servidor/descargar_pares.py --medicion srv_a --raiz-mediciones /ruta/mediciones
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]                # mlevol/
sys.path.insert(0, str(RAIZ))
from integracion import bloqueador  # noqa: E402  (solo biblioteca estándar)

bloqueador.instalar()                                     # lo primero, antes de importar nada que no sea estándar

import argparse  # noqa: E402
import json  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _medicion_comun as mc  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="Descarga (sin analizar) lo que necesitan Joan y el agente.")
    p.add_argument("--medicion", required=True, help="etiqueta (srv_a) o carpeta de la medición")
    p.add_argument("--raiz-mediciones", default=None,
                   help="carpeta con las mediciones (por defecto, servidor/resultados/medicion)")
    p.add_argument("--max-dataset-mb", type=float, default=None,
                   help="tope de Joan (suma de las dos versiones); por defecto, el de fases_joan.json (500)")
    p.add_argument("--incluir-grandes", action="store_true", help="bajar también lo del agente en los too_large")
    p.add_argument("--max-pares", type=int, default=None, help="como mucho estos pares en esta ejecución")
    p.add_argument("--pausa-seg", type=float, default=0.0, help="pausa entre pares (servidor compartido)")
    p.add_argument("--min-libre-gb", type=float, default=20.0,
                   help="parar limpiamente si en el disco quedarían menos GB libres (se reanuda después)")
    p.add_argument("--rehacer", action="store_true", help="volver a bajar los pares ya hechos")
    args = p.parse_args()

    medicion = mc.carpeta_medicion(args.medicion, args.raiz_mediciones)
    if not (medicion / "pares_joan.csv").exists():
        sys.exit(f"No encuentro {medicion / 'pares_joan.csv'}: elige antes los pares con medir_joan.py "
                 f"(--skip-classification) y copia aquí la carpeta de la medición.")
    fases = json.loads((medicion / "fases_joan.json").read_text(encoding="utf-8")) \
        if (medicion / "fases_joan.json").exists() else {}
    versiones = sorted((medicion / "joan").glob("run_*/versions.csv"))
    argv = ["--salida", str(medicion), "--min-libre-gb", str(args.min_libre_gb), "--pausa-seg", str(args.pausa_seg),
            "--max-dataset-mb", str(args.max_dataset_mb or fases.get("max_dataset_mb") or 500.0)]
    argv += ["--versiones", str(versiones[-1])] if versiones else ["--pares", str(medicion / "pares_joan.csv")]
    if fases.get("formatos"):
        argv += ["--formatos", ",".join(fases["formatos"])]
    if args.incluir_grandes:
        argv.append("--incluir-grandes")
    if args.max_pares is not None:
        argv += ["--max-pares", str(args.max_pares)]
    if args.rehacer:
        argv.append("--rehacer")
    from integracion import descarga
    sys.exit(descarga.main(argv))


if __name__ == "__main__":
    main()
