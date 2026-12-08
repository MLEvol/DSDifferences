#!/usr/bin/env python3
"""
Arma, con los resultados de `python -m mlevol --sin-conexion` sobre una medición, una carpeta como las
`data/run_<id>/` de Joan, para que `src/build_warehouse.py` construya su DuckDB y su interfaz la muestre.

Una carpeta de ejecución de Joan tiene (src/build_warehouse.py, REQUIRED_FILES): eligibility_report.csv y
funnel_summary.json (Fase 0), versions.csv (Fase 1), change_classification.csv y comparison_status.csv (Fase 2) y,
si hubo fallos, failures.csv. Aquí salen de:

  Fase 0      <salida>/joan/run_*/ (la Fase 0 de la medición, con su embudo real); con --no-aleatoria, el
              `sampling_method` de funnel_summary.json dice que la muestra no es aleatoria
  Fase 1      <salida>/versions.csv (el que leyó la Fase 2)
  Fase 2      la carpeta run_N de la Fase 2 sin conexión (run_fase2 de informe_comun_sin_conexion.json)
  códigos     --variante joan: change_classification.csv de Joan tal cual (su warehouse sin cambios lo acepta);
              --variante combinado: <salida>/formato_joan_sin_conexion/change_classification.csv (Joan + mlevol,
              taxonomía v0.1; necesita la propuesta de mlevol/docs/propuesta_joan_interfaz/), más
              change_classification_mlevol.csv y change_evidence.csv, que dbt no lee. En esta variante, la copia de
              comparison_status.csv lleva en n_codes todos los códigos del par (los de Joan y los nuestros: el
              warehouse exige que n_codes = filas del par en change_classification.csv) y el valor de Joan en una
              columna nueva, n_codes_joan, que dbt no lee. Nada más cambia: estados, filas y tamaños son los de Joan
  failures    las filas de failures.csv de la Fase 0 y de la Fase 2, juntas y VALIDADAS (integracion/fallos.py):
              una fila rota (p. ej. la de srv_a_fork del 25-nov, pisada por otra escritura: source='5') no pasa a
              dbt; queda en procedencia.json (failures_filas_descartadas) y se avisa. Lo escrito se vuelve a leer
              para comprobar que el CSV es válido

Además escribe procedencia.json (de dónde sale cada archivo). No cambia nada en <salida>.

Uso:
    python mlevol/servidor/armar_run_dir.py --salida <resultados de la medición> --destino <carpeta> \\
        --nombre run_mlevol_srv_a_fork --variante joan
    ... --nombre run_mlevol_srv_b2 --variante combinado --no-aleatoria "elegibles conocidos de corridas anteriores"

Solo biblioteca estándar (e integracion/fallos.py).
"""
import argparse
import csv
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # mlevol/: paquete integracion
from integracion import fallos  # noqa: E402

REQUERIDOS = ("eligibility_report.csv", "funnel_summary.json", "versions.csv", "change_classification.csv",
              "comparison_status.csv")                                     # como src/build_warehouse.py
EXTRAS_COMBINADO = ("change_classification_mlevol.csv", "change_evidence.csv")
INFORMES = ("informe_comun_sin_conexion.json", "informe_comun.json")
CARPETAS_FORMATO = ("formato_joan_sin_conexion", "formato_joan")


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        lector = csv.DictReader(f)
        return list(lector), list(lector.fieldnames or [])


def escribir_csv(ruta, filas, campos):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def carpeta_fase_0(salida):
    """La carpeta joan/run_* con el embudo (funnel_summary.json y eligibility_report.csv) de la medición."""
    candidatas = [d for d in sorted((salida / "joan").glob("run_*"), key=_orden_run)
                  if (d / "funnel_summary.json").exists() and (d / "eligibility_report.csv").exists()]
    if not candidatas:
        raise SystemExit(f"No encuentro la Fase 0 (joan/run_*/funnel_summary.json y eligibility_report.csv) en "
                         f"{salida}.")
    return candidatas[0]


def carpeta_fase_2(salida):
    """La carpeta run_N de la Fase 2 sin conexión: la que dice el informe común; si no, la última con
    comparison_status.csv."""
    for nombre in INFORMES:
        ruta = salida / nombre
        if ruta.exists():
            run = json.loads(ruta.read_text(encoding="utf-8")).get("run_fase2")
            if run and Path(run).is_dir():
                return Path(run)
            if run and (salida / "joan" / Path(run).name).is_dir():      # resultados movidos de sitio
                return salida / "joan" / Path(run).name
    candidatas = [d for d in sorted((salida / "joan").glob("run_*"), key=_orden_run)
                  if (d / "comparison_status.csv").exists()]
    if not candidatas:
        raise SystemExit(f"No encuentro la Fase 2 (joan/run_*/comparison_status.csv) en {salida}.")
    return candidatas[-1]


def _orden_run(d):
    n = d.name.split("_", 1)[-1]
    return (0, int(n)) if n.isdigit() else (1, d.name)


def recalcular_n_codes(ruta_estado, ruta_codigos):
    """Variante combinado: n_codes de cada par = sus filas en change_classification.csv (Joan + mlevol); el de
    Joan queda en n_codes_joan. Si un par tiene varias filas en comparison_status.csv, la diferencia se suma a la
    primera (la suma por par es la que comprueba dbt). Devuelve cuántos pares cambian."""
    estado, campos = leer_csv(ruta_estado)
    por_par = {}
    for r in leer_csv(ruta_codigos)[0]:
        por_par[(r["dataset_id"], r["version_from"], r["version_to"])] =             por_par.get((r["dataset_id"], r["version_from"], r["version_to"]), 0) + 1
    suma_joan, primera = {}, {}
    for i, r in enumerate(estado):
        k = (r["dataset_id"], r["version_from"], r["version_to"])
        suma_joan[k] = suma_joan.get(k, 0) + int(r.get("n_codes") or 0)
        primera.setdefault(k, i)
        r["n_codes_joan"] = r.get("n_codes", "")
    cambian = 0
    for k, i in primera.items():
        extra = por_par.get(k, 0) - suma_joan[k]
        if extra:
            cambian += 1
            estado[i]["n_codes"] = str(int(estado[i].get("n_codes") or 0) + extra)
    escribir_csv(ruta_estado, estado, campos + ([] if "n_codes_joan" in campos else ["n_codes_joan"]))
    return cambian


def unir_failures(rutas, destino):
    """failures.csv de varias fases en uno (unión de columnas), solo con las filas válidas (fallos.leer_failures:
    campos, timestamp, fase en sampling/version_extraction/classification, dataset_id…). Se escribe con
    csv.DictWriter y se vuelve a leer para comprobar que sale igual (fallos.escribir_failures): si no, SystemExit.

    :return: (filas escritas, descartadas [{archivo, fila, linea, motivo, texto}])."""
    filas, campos, descartadas = [], [], []
    for ruta in rutas:
        f, c, malas = fallos.leer_failures(ruta)
        filas += f
        campos += [x for x in c if x not in campos]
        descartadas += malas
    if filas:
        try:
            fallos.escribir_failures(destino, filas, campos)
        except ValueError as e:
            raise SystemExit(f"failures.csv no quedó válido: {e}")
    return len(filas), descartadas


def armar(salida, destino, nombre, variante="joan", no_aleatoria=None):
    """Arma <destino>/<nombre>/. Devuelve (carpeta, resumen)."""
    salida, run_dir = Path(salida).resolve(), Path(destino).resolve() / nombre
    if run_dir.exists():
        raise SystemExit(f"{run_dir} ya existe: bórralo o usa otro --nombre.")
    f0, f2 = carpeta_fase_0(salida), carpeta_fase_2(salida)
    if f0 == f2:
        raise SystemExit(f"La Fase 0 y la Fase 2 están en la misma carpeta ({f0}): no es una medición sin conexión.")
    versions = salida / "versions.csv"
    if not versions.exists():
        raise SystemExit(f"Falta {versions} (lo escribe python -m mlevol).")
    if variante == "combinado":
        formato = next((salida / c for c in CARPETAS_FORMATO if (salida / c / "change_classification.csv").exists()),
                       None)
        if formato is None:
            raise SystemExit(f"Falta formato_joan_sin_conexion/change_classification.csv en {salida}.")
        codigos = formato / "change_classification.csv"
    else:
        codigos = f2 / "change_classification.csv"

    run_dir.mkdir(parents=True)
    origen = {"eligibility_report.csv": f0 / "eligibility_report.csv", "versions.csv": versions,
              "comparison_status.csv": f2 / "comparison_status.csv", "change_classification.csv": codigos}
    for archivo, ruta in origen.items():
        shutil.copyfile(ruta, run_dir / archivo)
    embudo = json.loads((f0 / "funnel_summary.json").read_text(encoding="utf-8"))
    if no_aleatoria:
        embudo["sampling_method"] = f"no_aleatoria: {no_aleatoria}"
    (run_dir / "funnel_summary.json").write_text(json.dumps(embudo, indent=2, ensure_ascii=False), encoding="utf-8")
    origen["funnel_summary.json"] = f0 / "funnel_summary.json"
    n_fallos, fallos_descartados = unir_failures([f0 / "failures.csv", f2 / "failures.csv"], run_dir / "failures.csv")
    pares_n_codes = 0
    if variante == "combinado":
        pares_n_codes = recalcular_n_codes(run_dir / "comparison_status.csv", run_dir / "change_classification.csv")
        for extra in EXTRAS_COMBINADO:
            if (codigos.parent / extra).exists():
                shutil.copyfile(codigos.parent / extra, run_dir / extra)
                origen[extra] = codigos.parent / extra

    faltan = [f for f in REQUERIDOS if not (run_dir / f).exists()]
    if faltan:
        raise SystemExit(f"En {run_dir} faltan {', '.join(faltan)}.")
    estado, _ = leer_csv(run_dir / "comparison_status.csv")
    clas, _ = leer_csv(run_dir / "change_classification.csv")
    rep, _ = leer_csv(run_dir / "eligibility_report.csv")
    elegibles = {r["dataset_id"] for r in rep if str(r.get("eligible")).strip().lower() == "true"}
    fuera = sorted({r["dataset_id"] for r in clas} - elegibles)
    resumen = {"run_dir": str(run_dir), "variante": variante, "muestra": embudo.get("sampling_method"),
               "pares_en_comparison_status": len({(r["dataset_id"], r["version_from"], r["version_to"])
                                                  for r in estado}),
               "filas_change_classification": len(clas), "filas_failures": n_fallos,
               "filas_failures_descartadas": len(fallos_descartados),
               "datasets_con_error_sin_fila_en_failures": fallos.datasets_sin_fila(
                   fallos.leer_failures(run_dir / "failures.csv")[0], rep),
               "pares_con_n_codes_recalculado": pares_n_codes,
               "datasets_con_codigos_no_elegibles": fuera}
    procedencia = {"fecha": datetime.now().isoformat(timespec="seconds"), "salida": str(salida),
                   "archivos": {k: str(v) for k, v in origen.items()}, **resumen,
                   "failures_filas_descartadas": fallos_descartados}
    (run_dir / "procedencia.json").write_text(json.dumps(procedencia, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
    return run_dir, resumen


def main(argv=None):
    p = argparse.ArgumentParser(description="Arma una carpeta data/run_<id>/ de Joan con los resultados de "
                                            "python -m mlevol --sin-conexion.")
    p.add_argument("--salida", required=True, help="carpeta de resultados de la medición (--salida de python -m mlevol)")
    p.add_argument("--destino", required=True, help="carpeta donde se crea <nombre>/")
    p.add_argument("--nombre", required=True, help="nombre de la carpeta, p. ej. run_mlevol_srv_a_fork")
    p.add_argument("--variante", choices=["joan", "combinado"], default="joan",
                   help="joan: solo los códigos de Joan; combinado: Joan + mlevol (formato_joan_sin_conexion)")
    p.add_argument("--no-aleatoria", default=None, metavar="TEXTO",
                   help="la muestra no es aleatoria: sampling_method pasa a 'no_aleatoria: TEXTO'")
    args = p.parse_args(argv)
    run_dir, resumen = armar(args.salida, args.destino, args.nombre, args.variante, args.no_aleatoria)
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    if resumen["datasets_con_codigos_no_elegibles"]:
        print("AVISO: hay datasets con códigos que no son elegibles en eligibility_report.csv (dbt lo marcará).")
    if resumen["filas_failures_descartadas"]:
        print(f"AVISO: {resumen['filas_failures_descartadas']} fila(s) rota(s) de failures.csv no se copiaron (el "
              f"detalle, en procedencia.json: failures_filas_descartadas). Datasets con error y sin fila en "
              f"failures.csv: {', '.join(resumen['datasets_con_error_sin_fila_en_failures']) or 'ninguno'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
