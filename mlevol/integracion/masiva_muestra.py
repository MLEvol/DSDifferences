"""
`python -m mlevol masiva muestra -n N`: una carpeta de medición con el PREFIJO de N datasets del orden aleatorio de la
descarga masiva (integracion/masiva.py), lista para el análisis sin conexión:

    python -m mlevol --sin-conexion --salida <raíz>/muestras/m<N> --backend ninguno
    python mlevol/servidor/armar_run_dir.py --salida <raíz>/muestras/m<N> --destino … --nombre …

Qué lleva (solo lo de los datasets de las posiciones 1..N, también los del bloque partido):
  eligibility_report.csv, versions.csv, pares.csv        en la raíz (los que leen la Fase 2 de Joan y el agente)
  joan/run_1/                                            Fase 0 con su embudo real (funnel_summary.json con
                                                         compute_funnel_stats de Joan) y failures.csv
  descarga/manifiesto.json, tiempos_descarga.csv         los de los pares de la muestra
  descarga/joan_arboles/, descarga/joan_hf_cache/        árboles y caché de HF de los datasets de la muestra
  agente/cache/<par>/                                    lo que bajó el agente
  muestra.json                                           de dónde sale (lista, semilla, bloques, recuentos)
Los archivos se ENLAZAN (enlaces duros; los enlaces simbólicos de la caché de HF se recrean): en el mismo disco no
ocupa más. Si no se puede enlazar, se copia. Para llevarla a otra máquina: rsync -aH (o tar), nunca scp -r.

Solo biblioteca estándar.
"""
import json
import math
import os
import shutil
from datetime import datetime
from pathlib import Path

from integracion import comun, fallos as fallos_csv, manifiesto, rutas
from integracion.masiva import (CONFIG, FALLO, ErrorMasiva, carpeta_bloque, escribir_informe, escribir_json,
                                filas_orden, leer_csv, leer_info_orden, leer_json, prefijo_alcanzado)

CAMPOS_FALLOS = ["timestamp", "source", "dataset_id", "error_category", "error_message", "retries_attempted"]


def cabecera(ruta):
    """Las columnas de un CSV (vacío si no existe)."""
    import csv
    ruta = Path(ruta)
    if not ruta.exists():
        return []
    with open(ruta, newline="", encoding="utf-8") as f:
        return next(csv.reader(f), [])


def enlazar(origen, destino, cuenta):
    """Copia un árbol de carpetas con enlaces duros (los enlaces simbólicos se recrean igual; si no se puede,
    se copia el contenido)."""
    origen, destino = Path(origen), Path(destino)
    for dirpath, dirnames, archivos in os.walk(origen):
        rel = Path(dirpath).relative_to(origen)
        (destino / rel).mkdir(parents=True, exist_ok=True)
        for nombre in list(dirnames) + archivos:
            o, d = Path(dirpath) / nombre, destino / rel / nombre
            if o.is_symlink():
                try:
                    os.symlink(os.readlink(o), d, target_is_directory=o.is_dir())
                    cuenta["simbolicos"] += 1
                except OSError:
                    if o.is_dir():
                        shutil.copytree(o, d, symlinks=False)
                    else:
                        shutil.copy2(o, d)
                    cuenta["copiados"] += 1
            elif nombre in archivos:
                try:
                    os.link(o, d)
                    cuenta["enlazados"] += 1
                except OSError:
                    shutil.copy2(o, d)
                    cuenta["copiados"] += 1
        dirnames[:] = [n for n in dirnames if not (Path(dirpath) / n).is_symlink()]


def texto_metodo(info, n):
    base = (f"prefijo_N_orden_aleatorio: prefijo de {n} de una permutación aleatoria (semilla {info['semilla']}) de "
            f"la lista de datasets de Hugging Face del {info['fecha_lista']} ({info['n']} datasets)")
    if info.get("prueba"):
        base += f" [PRUEBA: lista parcial de {info['n']} datasets, NO es una muestra de toda la población]"
    return base


def armar_muestra(raiz, n, destino=None, es=None, registro=print):
    """Arma <destino>/m<n>/ (por defecto <raíz>/muestras/m<n>/). `es`: eligibility_scan de Joan (carga ligera)
    para compute_funnel_stats y FunnelCounts. Devuelve la carpeta."""
    raiz = Path(raiz).resolve()
    info = leer_info_orden(raiz)
    cfg = leer_json(raiz / "config.json")
    if cfg is None:
        raise ErrorMasiva(FALLO, f"No hay config.json en {raiz}: no se ha procesado nada todavía.")
    tam, total = cfg["tamano_bloque"], info["n"]
    if n < 1 or n > total:
        raise ErrorMasiva(FALLO, f"-n tiene que estar entre 1 y {total}.")
    pref = prefijo_alcanzado(raiz, total, tam)
    if n > pref:
        raise ErrorMasiva(FALLO, f"El prefijo alcanzado es {pref}: todavía no se puede sacar una muestra de {n} "
                                 f"(mira `python -m mlevol masiva estado`).")
    final = Path(destino or raiz / "muestras").resolve() / f"m{n}"
    if final.exists():
        raise ErrorMasiva(CONFIG, f"{final} ya existe: bórrala o usa otro --destino.")
    tmp = final.with_name(final.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)

    posicion = {f["dataset_id"]: int(f["posicion"]) for f in filas_orden(raiz, info, 1, n)}
    bloques = list(range(math.ceil(n / tam)))
    informe, columnas, versiones, campos_v, pares, fallos, tiempos_d, campos_d = [], [], [], None, [], [], [], []
    fallos_rotos = []
    entradas, cabecera_man, criterio_base, sin_fila = {}, {}, {}, []
    for k in bloques:
        b = carpeta_bloque(raiz, k)
        for r in leer_csv(b / "eligibility_report.csv"):
            if r["dataset_id"] in posicion:
                informe.append(r)
        columnas += [c for c in cabecera(b / "eligibility_report.csv") if c not in columnas]
        filas_v = leer_csv(b / "versions.csv")
        campos_v = campos_v or cabecera(b / "versions.csv") or None
        versiones += [v for v in filas_v if v["dataset_id"] in posicion]
        pares_b = [q for q in leer_csv(b / "pares.csv") if q["repo"] in posicion]
        pares += pares_b
        validas, _, rotas = fallos_csv.leer_failures(b / "failures.csv")      # las filas rotas no pasan (dbt)
        fallos += [r for r in validas if r.get("dataset_id") in posicion]
        fallos_rotos += [{**x, "bloque": k} for x in rotas]
        nombres = {q["par"] for q in pares_b}
        ruta_td = b / "descarga" / "tiempos_descarga.csv"
        campos_d += [c for c in cabecera(ruta_td) if c not in campos_d]     # bloques con cabeceras distintas
        tiempos_d += [r for r in leer_csv(ruta_td) if r["par"] in nombres]
        man = manifiesto.cargar(b)
        cabecera_man.update({c: v for c, v in man.items() if c != "pares"})
        entradas.update({p: e for p, e in man.get("pares", {}).items() if p in nombres})
        for r in leer_csv(b / "tiempos_fase01.csv"):
            if r["fase"] == "elegibilidad" and r["dataset_id"] in posicion:
                criterio_base[r["dataset_id"]] = r.get("criterio_base", "")          # la última ronda gana
        f01 = leer_json(b / "fase01.json", {}) or {}
        sin_fila += [p for p in f01.get("sin_fila", []) if p <= n]
    informe.sort(key=lambda r: posicion[r["dataset_id"]])

    # tablas de la raíz y Fase 0 en joan/run_1/ (la busca armar_run_dir.py; la Fase 2 sin conexión irá a run_2)
    run1 = tmp / "joan" / "run_1"
    run1.mkdir(parents=True)
    for destino_inf in (tmp / "eligibility_report.csv", run1 / "eligibility_report.csv"):
        if columnas:
            comun.escribir_csv(destino_inf, informe, columnas)
        else:
            escribir_informe(destino_inf, informe, ())
    comun.escribir_csv(tmp / "versions.csv", versiones, campos_v or ["dataset_id", "version_order", "commit_sha"])
    comun.escribir_csv(tmp / "pares.csv", pares, comun.CAMPOS_PARES)
    if fallos:
        fallos_csv.escribir_failures(run1 / "failures.csv", fallos, CAMPOS_FALLOS)
    from integracion import descarga
    campos_d = [c for c in descarga.CAMPOS if c in campos_d] + [c for c in campos_d if c not in descarga.CAMPOS]
    comun.escribir_csv(tmp / "descarga" / "tiempos_descarga.csv", tiempos_d, campos_d or descarga.CAMPOS)
    manifiesto.guardar(tmp, {**cabecera_man, "version": cabecera_man.get("version", manifiesto.VERSION),
                             "pares": entradas})

    # archivos, con enlaces duros. Los pares demasiados_archivos no se analizan (agente no_aplica; Joan, en el
    # análisis sin conexión, download_failed sin leer nada: joan.no_comparar_demasiados), así que sus archivos no se
    # enlazan: ni su agente/cache/<par> ni la caché de HF de un repositorio cuyos pares de la muestra lo son todos
    # (los reclasificados con --aplicar-tope-a-intentados sí tienen archivos en la raíz; allí se quedan).
    cuenta = {"enlazados": 0, "simbolicos": 0, "copiados": 0}
    demasiados = {r["par"] for r in tiempos_d if r.get("estado_descarga") == descarga.DEMASIADOS}
    repos_analizados = {q["repo"] for q in pares if q["par"] not in demasiados}
    repos_solo_demasiados = {q["repo"] for q in pares} - repos_analizados
    repos = sorted({v["dataset_id"] for v in versiones} | {q["repo"] for q in pares})
    for k in bloques:
        b = carpeta_bloque(raiz, k)
        for repo in repos:
            o = b / "descarga" / "joan_arboles" / comun.nombre_repo(repo)
            if o.exists():
                enlazar(o, tmp / "descarga" / "joan_arboles" / comun.nombre_repo(repo), cuenta)
        for q in pares:
            o = b / "agente" / "cache" / q["par"]
            if q["par"] not in demasiados and o.exists():
                enlazar(o, tmp / "agente" / "cache" / q["par"], cuenta)
    (tmp / "descarga" / "joan_hf_cache").mkdir(parents=True, exist_ok=True)
    for repo in repos:
        o = raiz / "hf_cache" / rutas.carpeta_hf(repo)
        if repo not in repos_solo_demasiados and o.exists():
            enlazar(o, tmp / "descarga" / "joan_hf_cache" / rutas.carpeta_hf(repo), cuenta)

    # embudo real de la muestra, con la función de Joan
    elegible = [str(r.get("eligible")).strip().lower() == "true" for r in informe]
    n_eleg = sum(elegible)
    n_rest = sum(1 for r in informe if r.get("status") == "access_restricted")
    n_err = sum(1 for r in informe if r.get("status") == "error")
    estados_d = {}
    for r in tiempos_d:
        estados_d[r.get("estado_descarga") or ""] = estados_d.get(r.get("estado_descarga") or "", 0) + 1
    estados_j = {}
    for r in tiempos_d:
        estados_j[r.get("estado_joan") or ""] = estados_j.get(r.get("estado_joan") or "", 0) + 1
    embudo = {"datasets": n, "filas_informe": len(informe), "elegibles": n_eleg,
              "datasets_con_versiones": len({v["dataset_id"] for v in versiones}), "pares": len(pares),
              "pares_descarga_completa": estados_d.get("completa", 0), "estados_descarga": estados_d,
              "estados_joan": estados_j}
    resumen = {"timestamp": datetime.now().isoformat(), "sampling_method": texto_metodo(info, n),
               "sample_size": len(informe), "population_scanned": total,
               "eligible_Criteri_A": sum(1 for r in informe if str(r.get("eligibility_reason", "")).startswith("Criteri A")),
               "eligible_Criteri_B": sum(1 for r in informe if str(r.get("eligibility_reason", "")).startswith("Criteri B"))}
    if es is not None:
        resumen.update(es.compute_funnel_stats(es.FunnelCounts(
            total_scanned=total, eligible=n_eleg, ineligible=len(informe) - n_eleg - n_rest - n_err,
            access_restricted=n_rest, errors=n_err)))
    resumen["masiva"] = {"prefijo_n": n, "semilla": info["semilla"], "fecha_lista": info["fecha_lista"],
                         "sha256_orden": info["sha256_orden"], "prueba": bool(info.get("prueba")),
                         "umbral_h": cfg.get("horas"), "max_dataset_mb": cfg.get("max_dataset_mb"),
                         "elegibles_con_umbral_base": sum(1 for d in posicion if criterio_base.get(d)),
                         "datasets_sin_fila": len(sin_fila), "embudo": embudo}
    escribir_json(run1 / "funnel_summary.json", resumen)
    escribir_json(tmp / "muestra.json", {
        "creada": datetime.now().isoformat(timespec="seconds"), "raiz": str(raiz), "n": n,
        "metodo": texto_metodo(info, n), "orden": {k: info.get(k) for k in ("archivo_orden", "sha256_orden",
                                                                          "semilla", "fecha_lista", "n", "prueba")},
        "config": cfg, "bloques": bloques, "embudo": embudo, "archivos": cuenta,
        "failures_filas_descartadas": fallos_rotos,
        "analizar": f"python -m mlevol --sin-conexion --salida {final} --backend ninguno"})
    os.replace(tmp, final)
    registro(f"Muestra m{n}: {n} datasets -> {n_eleg} elegibles -> {len(pares)} pares "
             f"({estados_d.get('completa', 0)} con descarga completa); {cuenta['enlazados']} archivos enlazados, "
             f"{cuenta['simbolicos']} enlaces simbólicos, {cuenta['copiados']} copiados.")
    if fallos_rotos:
        registro(f"AVISO: {len(fallos_rotos)} fila(s) rota(s) de failures.csv no se copian (están en muestra.json, "
                 f"failures_filas_descartadas).")
    return final
