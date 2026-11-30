#!/usr/bin/env python3
"""
Mide cuánto tarda la herramienta de Joan (la raíz de mlevol_fork; antes ../joan_feature) SIN modificar
ninguno de sus archivos: importa sus módulos y, en memoria,
  - cambia la carpeta de salida (eligibility_scan.DATA_DIR) a servidor/resultados/medicion/<etiqueta>/joan/;
  - aplica el umbral del asesor entre sesiones de commits (--horas, 24 por defecto). En su código es 6 h fijo
    (MIN_SUBSTANTIVE_GAP_HOURS, sin argumento), y está copiado como valor por defecto de dos funciones. El parche
    es el MISMO que usa `python -m mlevol` (integracion/joan.py, aplicar_umbral); aquí solo se añaden cronómetros.
    Si en el código de Joan el valor deja de ser 6 h, la medición se detiene (la columna criterio_6h dejaría de
    significar eso), salvo con --aceptar-umbral-base-distinto: entonces avisa y la columna se llama
    criterio_<base>h y los textos dicen el valor real;
  - pone un cronómetro a cada dataset (elegibilidad y versiones) y a cada par comparado;
  - cuenta, en la misma muestra, qué datasets serían elegibles con 6 h (el umbral base) y con el umbral aplicado
    (sin llamadas nuevas a Hugging Face: el criterio se calcula dos veces con los commits que ya se encontraron).

Dos modos:
  (con --skip-classification, la opción de Joan, los dos primeros modos solo eligen los pares: Fases 0-1b)
  analizar-pares       solo la Fase 2 (como `eligibility_scan.py --classify-versions`), SIN conexión, sobre lo
                       que bajó descargar_pares.py (descarga/joan_hf_cache y joan_arboles). Para el servidor de GPU.
  embudo               muestra aleatoria de toda la población (reservorio de Joan): proporción de elegibles,
                       pares por dataset y coste fijo del listado. Es la medición (a).
  elegibles-conocidos  los datasets que salieron elegibles en las corridas anteriores (<joan-dir>/data/
                       run_*/eligibility_report*.csv y servidor/resultados/medicion/elegibles_extra/
                       <corrida>_eligibility_report*.csv, sin repetidos), solo como candidatos: la elegibilidad
                       se rehace con el código actual y el umbral aplicado. Sirve para cronometrar muchos más pares. NO es una muestra aleatoria.
                       Es la medición (b).

Se ejecuta con el Python de Joan, desde la carpeta del agente (Git Bash):
    venv/Scripts/python -u mlevol/servidor/medir_joan.py --modo embudo --etiqueta srv_a --sample-size 5000
    venv/Scripts/python -u mlevol/servidor/medir_joan.py --modo elegibles-conocidos --etiqueta srv_b --excluir-de srv_a

Escribe en servidor/resultados/medicion/<etiqueta>/:
    joan/run_1/          las salidas normales de Joan (eligibility_report, funnel_summary, versions,
                         change_classification, comparison_status, failures)
    tiempos_joan.csv     una fila por dataset (elegibilidad, versiones) y por par comparado
    fases_joan.json      duración de cada fase, parámetros, umbral aplicado y commit de la herramienta de Joan
    pares_joan.csv       los pares, en el formato de pares.csv del agente, con el estado que les dio Joan
    registro_joan.txt    lo que sale en pantalla
"""
import argparse
import csv
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True          # para no crear src/__pycache__ en la herramienta de Joan
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _medicion_comun as mc  # noqa: E402

CAMPOS_TIEMPOS = ["fase", "dataset_id", "version_from", "version_to", "segundos", "inicio_s", "estado", "error",
                  "eligible", "motivo", "criterio_6h", "criterio_umbral", "num_tags", "num_branches",
                  "num_tabular_commits", "n_versiones", "size_bytes", "n_cambios", "hilo"]
CAMPOS_PARES = ["par", "repo", "version_a", "version_b", "etiqueta_a", "etiqueta_b", "origen", "horas_entre",
                "estado_joan", "size_bytes_joan", "n_codes_joan"]


# ================================================================================
# cronómetros
# ================================================================================
class Cronometros:
    """Guarda una fila por llamada medida; cada fila se añade enseguida a tiempos_joan.csv (si la ejecución se
    corta, lo medido no se pierde). La elegibilidad va en hilos: todo pasa por un lock."""

    def __init__(self, ruta, campos=CAMPOS_TIEMPOS):
        self.ruta, self.lock, self.t0, self.campos = ruta, threading.Lock(), time.perf_counter(), campos
        self.local = threading.local()
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=campos).writeheader()

    def guardar(self, fila):
        fila["hilo"] = threading.current_thread().name
        with self.lock, open(self.ruta, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=self.campos, extrasaction="ignore").writerow(fila)


def campos_tiempos(base=mc.UMBRAL_CODIGO_JOAN):
    """Columnas de tiempos_joan.csv: la del criterio con el umbral base de Joan lleva su valor real
    (criterio_6h con el código actual; criterio_12h si Joan lo cambia y se acepta con --aceptar-umbral-base-distinto)."""
    return [mc.columna_criterio_base(base) if c == "criterio_6h" else c for c in CAMPOS_TIEMPOS]


def comprobar_umbral_base(es, aceptar=False):
    """El umbral entre sesiones del código de Joan (MIN_SUBSTANTIVE_GAP_HOURS). Si deja de ser 6 h, la medición se
    detiene: la columna criterio_6h y los textos «con 6 h» dejarían de significar eso. Con aceptar=True
    (--aceptar-umbral-base-distinto) solo avisa; la columna y los textos llevan entonces el valor real."""
    base = es.MIN_SUBSTANTIVE_GAP_HOURS
    if base == mc.UMBRAL_CODIGO_JOAN:
        return base
    texto = (f"En el código de Joan MIN_SUBSTANTIVE_GAP_HOURS ahora es {base:g} h, no "
             f"{mc.UMBRAL_CODIGO_JOAN:g} h: la columna criterio_{mc.UMBRAL_CODIGO_JOAN:g}h y los textos "
             f"«con {mc.UMBRAL_CODIGO_JOAN:g} h» de esta medición dejarían de significar eso.")
    if not aceptar:
        sys.exit(f"ERROR: {texto}\n  Revisa el cambio de Joan (python mlevol/comprobar_upstream.py). Para medir de "
                 f"todos modos con el nuevo valor base, añade --aceptar-umbral-base-distinto: la columna se llamará "
                 f"{mc.columna_criterio_base(base)} y los textos dirán {base:g} h.")
    print(f"AVISO: {texto} Se sigue por --aceptar-umbral-base-distinto: la columna es "
          f"{mc.columna_criterio_base(base)} y los textos dicen {base:g} h.")
    return base


def instalar_parches(es, ve, pairs, horas, crono, registro=None):
    """Todos los cambios en memoria sobre los módulos de Joan. Ningún archivo cambia.

    El umbral de horas (criterio B y sesiones) es el MISMO parche que usa `python -m mlevol`:
    integracion.joan.aplicar_umbral. Aquí solo se añaden los cronómetros. Antes, comprobar_umbral_base()."""
    from integracion import joan
    registro = registro or joan.Registro()
    # 1-2. umbral de horas y criterio con el umbral base y con el aplicado (integracion/joan.py)
    try:
        base = joan.aplicar_umbral(es, horas, registro)
    except RuntimeError as e:
        sys.exit(str(e))
    col_base = mc.columna_criterio_base(base)
    local = crono.local

    # 3. un dataset en la elegibilidad (Fase 0; en la Fase 1 solo si se usa --input-csv con criterio B).
    #    Envuelve el classify_dataset de aplicar_umbral, que anota el criterio en registro.criterios[dataset_id].
    orig_clasificar = es.classify_dataset

    def clasificar(dataset_id, tags_only=False, **kwargs):     # develop añadió metadata= (ff348fd)
        fila = {"fase": "elegibilidad_en_fase1" if getattr(local, "en_fase1", False) else "elegibilidad",
                "dataset_id": dataset_id}
        with registro.lock:
            registro.criterios.pop(dataset_id, None)
        t = time.perf_counter()
        try:
            r = orig_clasificar(dataset_id, tags_only=tags_only, **kwargs)
            fila.update(eligible=r["eligible"], motivo=r["eligibility_reason"], estado=r["status"],
                        error=r["error_category"], num_tags=r["num_tags"], num_branches=r["num_branches"],
                        num_tabular_commits=r["num_tabular_commits"])
            return r
        except BaseException as e:
            fila.update(estado="excepcion", error=type(e).__name__)
            raise
        finally:
            fila.update(segundos=round(time.perf_counter() - t, 3), inicio_s=round(t - crono.t0, 3))
            with registro.lock:
                c = registro.criterios.pop(dataset_id, None)
            if c is not None:
                fila[col_base], fila["criterio_umbral"] = c["criterio_codigo"], c["criterio_umbral"]
            crono.guardar(fila)

    es.classify_dataset = clasificar

    # 4. las versiones de un elegible (Fase 1b)
    orig_versiones = ve.extract_versions_for_dataset

    def versiones(*args, **kwargs):
        dataset_id = args[0] if args else kwargs.get("dataset_id")
        fila = {"fase": "versiones", "dataset_id": dataset_id}
        local.en_fase1 = True
        t = time.perf_counter()
        try:
            filas = orig_versiones(*args, **kwargs)
            fila.update(estado="ok", n_versiones=len(filas))
            return filas
        except BaseException as e:
            fila.update(estado="excepcion", error=type(e).__name__)
            raise
        finally:
            local.en_fase1 = False
            fila.update(segundos=round(time.perf_counter() - t, 3), inicio_s=round(t - crono.t0, 3))
            crono.guardar(fila)

    ve.extract_versions_for_dataset = versiones

    # 5. un par de versiones (Fase 2): eligibility_scan llama a pairs.compare_revisions a través del módulo
    orig_comparar = pairs.compare_revisions

    def comparar(repo_id, old_rev, new_rev, *args, **kwargs):
        fila = {"fase": "par", "dataset_id": repo_id, "version_from": old_rev, "version_to": new_rev}
        t = time.perf_counter()
        try:
            c = orig_comparar(repo_id, old_rev, new_rev, *args, **kwargs)
            fila.update(estado=c.status, size_bytes=c.size_bytes,
                        n_cambios=len(c.result.changes) if c.result is not None else 0)
            return c
        except BaseException as e:
            fila.update(estado="excepcion", error=type(e).__name__)
            raise
        finally:
            fila.update(segundos=round(time.perf_counter() - t, 3), inicio_s=round(t - crono.t0, 3))
            crono.guardar(fila)

    pairs.compare_revisions = comparar


# ================================================================================
# datasets del modo elegibles-conocidos
# ================================================================================
ELEGIBLES_EXTRA = mc.MEDICION / "elegibles_extra"     # run_12…run_17: <corrida>_eligibility_report*.csv


def elegibles_conocidos(joan_dir, excluir_de, raiz=None):
    """Los dataset_id elegibles de <joan-dir>/data/run_*/eligibility_report*.csv y de
    servidor/resultados/medicion/elegibles_extra/<corrida>_eligibility_report*.csv (solo lectura, solo como lista
    de candidatos: la elegibilidad se rehace con el código actual), sin repetidos y menos los de las mediciones de
    --excluir-de. Escribe en el registro cuántos IDs salen de cada origen.
    Devuelve (ids, tamaño conocido por id, de qué corridas sale cada uno, excluidos)."""
    origen, tam = {}, {}
    fuentes = [(rep, "joan_feature/data", rep.parent.name)
               for rep in sorted((joan_dir / "data").glob("run_*/eligibility_report*.csv"))]
    fuentes += [(rep, "elegibles_extra", rep.name.split("_eligibility_report")[0])
                for rep in sorted(ELEGIBLES_EXTRA.glob("*_eligibility_report*.csv"))]
    por_grupo = {}
    print("Candidatos (elegibles en corridas anteriores; la elegibilidad se rehace):")
    for rep, grupo, corrida in fuentes:
        el = list(dict.fromkeys(r["dataset_id"] for r in mc.leer_csv(rep)
                                if str(r.get("eligible", "")).strip().lower() == "true"))
        print(f"  {grupo}/{rep.name if grupo == 'elegibles_extra' else corrida + '/' + rep.name}: {len(el)} IDs")
        por_grupo.setdefault(grupo, set()).update(el)
        for d in el:
            if corrida not in origen.setdefault(d, []):
                origen[d].append(corrida)
    for grupo, ids_g in por_grupo.items():
        otros = set().union(*(s for g, s in por_grupo.items() if g != grupo))
        print(f"  total {grupo}: {len(ids_g)} IDs distintos ({len(ids_g - otros)} solo en este origen)")
    print(f"  total sin repetidos: {len(origen)} IDs")
    for ver in sorted((joan_dir / "data").glob("run_*/versions*.csv")):
        for r in mc.leer_csv(ver):
            try:
                tam[r["dataset_id"]] = max(tam.get(r["dataset_id"], 0), int(float(r.get("approx_size_bytes") or 0)))
            except ValueError:
                pass
    fuera = set()
    for et in excluir_de or []:
        for rep in mc.carpeta_medicion(et, raiz).glob("joan/run_*/eligibility_report.csv"):
            fuera |= {r["dataset_id"] for r in mc.leer_csv(rep)}
    ids = [d for d in origen if d not in fuera]
    return ids, tam, origen, len(origen) - len(ids)


# ================================================================================
# pares para el agente
# ================================================================================
def escribir_pares(run_dir, ruta):
    """pares_joan.csv desde versions.csv (regla de version_pairs), con el estado de comparison_status.csv.
    Devuelve un resumen de la comprobación entre los dos archivos."""
    versiones = run_dir / "versions.csv"
    filas = mc.leer_csv(versiones) if versiones.exists() and versiones.stat().st_size > 2 else []
    estado_csv = run_dir / "comparison_status.csv"
    estados = {(r["dataset_id"], r["version_from"], r["version_to"]): r
               for r in (mc.leer_csv(estado_csv) if estado_csv.exists() else [])}
    pares = []
    for i, (ds, a, b) in enumerate(mc.pares_de_versiones(filas), 1):
        st = estados.get((ds, a["commit_sha"], b["commit_sha"]), {})
        pares.append({"par": f"J{i:04d}", "repo": ds, "version_a": a["commit_sha"], "version_b": b["commit_sha"],
                      "etiqueta_a": a.get("version_label", ""), "etiqueta_b": b.get("version_label", ""),
                      "origen": b.get("version_source", ""), "horas_entre": mc.horas_entre(a.get("commit_date"),
                                                                                            b.get("commit_date")),
                      "estado_joan": st.get("status", "sin_estado"), "size_bytes_joan": st.get("size_bytes", ""),
                      "n_codes_joan": st.get("n_codes", "")})
    mc.escribir_csv(ruta, pares, CAMPOS_PARES)
    claves = {(p["repo"], p["version_a"], p["version_b"]) for p in pares}
    return {"pares": len(pares), "en_comparison_status": len(estados),
            "pares_sin_estado": len(claves - set(estados)), "estados_sin_par": len(set(estados) - claves)}


# ================================================================================
# modo analizar-pares: solo la Fase 2, sin conexión, sobre lo que bajó descargar_pares.py
# ================================================================================
CAMPOS_ANALISIS = ["par", "dataset_id", "version_from", "version_to", "segundos", "estado", "error", "size_bytes",
                   "n_cambios", "intento_conexion", "estado_descarga", "inicio_s", "hilo"]
# estados que Joan decide sin descargar nada (pair_datasets y el tope)
ESTADOS_SIN_DESCARGA = {"too_large", "identical_content", "no_data", "absent_old", "absent_new"}


def analizar_pares(args, joan_dir, salida):
    """
    Lo mismo que `eligibility_scan.py --classify-versions <versions.csv>` de Joan (use_formats, new_run_dir y
    run_classification con engine_config), en este proceso y SIN conexión (HF_HUB_OFFLINE=1):
      - pairs.list_repo_tree devuelve el árbol que guardó descargar_pares.py (descarga/joan_arboles/);
      - hf_hub_download lee la caché copiada (descarga/joan_hf_cache/); si le falta algo, Joan lo deja como
        download_failed (su comportamiento) y aquí se anota como intento de conexión;
      - se cronometra cada par (compare_revisions).
    """
    fases_ruta = salida / "fases_joan.json"
    versiones = sorted((salida / "joan").glob("run_*/versions.csv"))
    cache, arboles = salida / "descarga" / "joan_hf_cache", salida / "descarga" / "joan_arboles"
    for ruta, qué in ((fases_ruta, "medir_joan.py (elegir pares)"), (cache, "descargar_pares.py"),
                      (arboles, "descargar_pares.py")):
        if not ruta.exists():
            sys.exit(f"No encuentro {ruta}: falta ejecutar {qué} o copiar su carpeta.")
    if not versiones:
        sys.exit(f"No encuentro {salida / 'joan'}/run_*/versions.csv (sale de medir_joan.py al elegir pares).")
    destino = salida / "analisis_joan"
    if destino.exists():
        if not args.rehacer:
            sys.exit(f"Ya hay un análisis en {destino}. Usa --rehacer para borrarlo y repetirlo.")
        shutil.rmtree(destino)
    fases = json.loads(fases_ruta.read_text(encoding="utf-8"))
    mc.registrar_salida(salida / "registro_joan_analisis.txt")

    os.environ["HF_HUB_OFFLINE"] = "1"                  # antes de importar huggingface_hub
    os.environ["HF_HUB_CACHE"] = str(cache)
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    sys.path.insert(0, str(joan_dir / "src"))
    try:
        import eligibility_scan as es
        from diffengine import pairs
        import huggingface_hub
        from huggingface_hub.errors import LocalEntryNotFoundError, OfflineModeIsEnabled
    except ImportError as e:
        sys.exit(f"{e}\nEjecuta este script con el venv completo de mlevol_fork: venv/bin/python")
    import logging
    for nombre in ("httpx", "httpcore"):
        logging.getLogger(nombre).setLevel(logging.WARNING)

    id_par = {(q["repo"], q["version_a"], q["version_b"]): q["par"] for q in mc.leer_csv(salida / "pares_joan.csv")}
    ruta_desc = salida / "descarga" / "tiempos_descarga.csv"
    estado_desc = {r["par"]: r["estado_joan"] for r in (mc.leer_csv(ruta_desc) if ruta_desc.exists() else [])}
    crono = Cronometros(salida / "tiempos_joan_analisis.csv", CAMPOS_ANALISIS)
    local = crono.local

    def arbol_guardado(repo_id, *a, revision=None, **k):
        ruta = arboles / mc.nombre_repo(repo_id) / f"{revision}.json"
        if not ruta.exists():
            local.intento = f"falta el árbol de {repo_id}@{str(revision)[:7]} (haría list_repo_tree)"
            raise FileNotFoundError(local.intento)
        return [SimpleNamespace(path=e["path"], size=e["size"], blob_id=e.get("blob_id"),
                                lfs=SimpleNamespace(sha256=e["lfs_sha256"]) if e.get("lfs_sha256") else None)
                for e in json.loads(ruta.read_text(encoding="utf-8"))]

    orig_bajar = pairs.hf_hub_download

    def bajar(*a, **k):
        try:
            return orig_bajar(*a, **k)
        except (LocalEntryNotFoundError, OfflineModeIsEnabled) as e:
            local.intento = f"{type(e).__name__}: {k.get('filename')}@{str(k.get('revision'))[:7]}"
            raise

    orig_comparar = pairs.compare_revisions

    def comparar(repo_id, old_rev, new_rev, *a, **k):
        par = id_par.get((repo_id, old_rev, new_rev), "")
        fila = {"par": par, "dataset_id": repo_id, "version_from": old_rev, "version_to": new_rev,
                "estado_descarga": estado_desc.get(par, "")}
        local.intento = None
        t = time.perf_counter()
        try:
            c = orig_comparar(repo_id, old_rev, new_rev, *a, **k)
            fila.update(estado=c.status, size_bytes=c.size_bytes,
                        n_cambios=len(c.result.changes) if c.result is not None else 0)
            return c
        except BaseException as e:
            fila.update(estado="excepcion", error=f"{type(e).__name__}: {e}"[:200])
            raise
        finally:
            fila.update(segundos=round(time.perf_counter() - t, 3), inicio_s=round(t - crono.t0, 3),
                        intento_conexion=local.intento or "")
            crono.guardar(fila)

    pairs.list_repo_tree, pairs.hf_hub_download, pairs.compare_revisions = arbol_guardado, bajar, comparar
    es.DATA_DIR = str(destino)
    formatos = tuple(fases.get("formatos") or es.tabular_formats())
    max_mb = fases.get("max_dataset_mb", args.max_dataset_mb)

    info = {"etiqueta": salida.name, "modo": "analizar-pares", "inicio": datetime.now().isoformat(timespec="seconds"),
            "maquina": mc.maquina(), "sin_conexion": os.environ["HF_HUB_OFFLINE"], "versions_csv": str(versiones[-1]),
            "formatos": list(formatos), "max_dataset_mb": max_mb, "huggingface_hub": huggingface_hub.__version__,
            "joan_commit": git_joan(joan_dir, "rev-parse", "HEAD"),
            "equivale_a": f"eligibility_scan.py --classify-versions {versiones[-1].name} --max-dataset-mb {max_mb:g}",
            "parches": ["pairs.list_repo_tree lee descarga/joan_arboles/", "pairs.hf_hub_download anota los intentos "
                        "de conexión", "pairs.compare_revisions cronometrado"]}
    print(f"Fase 2 de Joan sin conexión: {info['equivale_a']}\n  caché: {cache}")
    es.use_formats(formatos)
    run_dir = Path(es.new_run_dir())
    t0 = time.time()
    es.run_classification(str(versiones[-1]), es.engine_config(max_mb))
    filas = mc.leer_csv(salida / "tiempos_joan_analisis.csv")

    def coherente(r):
        d, a = r["estado_descarga"], r["estado"]
        return not d or d == a or (d == "descargado" and a not in ESTADOS_SIN_DESCARGA and a != "excepcion")

    estados = {}
    for r in filas:
        estados[r["estado"]] = estados.get(r["estado"], 0) + 1
    info.update(fin=datetime.now().isoformat(timespec="seconds"), segundos_total=round(time.time() - t0, 1),
                run_dir=str(run_dir), pares=len(filas), pares_en_pares_joan=len(id_par), estados=estados,
                intentos_conexion=sum(1 for r in filas if r["intento_conexion"]),
                distintos_de_la_descarga=[r["par"] for r in filas if not coherente(r)])
    (salida / "analisis_joan.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    seg = [float(r["segundos"]) for r in filas]
    print(f"\n{'=' * 70}\n  ANÁLISIS DE JOAN SIN CONEXIÓN: {salida.name} en {mc.texto_maquina(info['maquina'])}\n{'=' * 70}")
    print(f"  Pares: {len(filas)} de {len(id_par)}; estados: {estados}")
    print(f"  Intentos de conexión: {info['intentos_conexion']}; estados distintos de la descarga: "
          f"{len(info['distintos_de_la_descarga'])}")
    if seg:
        print(f"  Segundos por par: media {sum(seg) / len(seg):.2f}; total {sum(seg):.1f}")
    print(f"  Tiempos: {salida / 'tiempos_joan_analisis.csv'}\n{'=' * 70}")


def git_joan(joan_dir, *args):
    try:
        return subprocess.run(["git", "-C", str(joan_dir), *args], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception:
        return ""


# ================================================================================
def main():
    p = argparse.ArgumentParser(description="Mide la herramienta de Joan sin modificar sus archivos.")
    p.add_argument("--modo", choices=["embudo", "elegibles-conocidos", "analizar-pares"], required=True)
    p.add_argument("--etiqueta", required=True, help="nombre de la medición: <raíz de las mediciones>/<etiqueta>/")
    p.add_argument("--raiz-mediciones", default=None,
                   help="carpeta con las mediciones (por defecto, servidor/resultados/medicion)")
    p.add_argument("--skip-classification", action="store_true",
                   help="embudo y elegibles-conocidos: la opción de Joan, sin la Fase 2 (los pares se comparan "
                        "después con --modo analizar-pares, sobre lo que baje descargar_pares.py)")
    p.add_argument("--rehacer", action="store_true", help="analizar-pares: borrar el análisis anterior y repetirlo")
    p.add_argument("--joan-dir", default=str(mc.RAIZ.parent),
                   help="carpeta de la herramienta de Joan (por defecto, la raíz de mlevol_fork, donde está mlevol/)")
    p.add_argument("--sample-size", "-n", type=int, default=5000, help="modo embudo: tamaño de la muestra")
    p.add_argument("--max-scanned", "-m", type=int, default=None,
                   help="modo embudo: corta el recorrido de la población (solo pruebas: la muestra queda sesgada)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--threads", "-t", type=int, default=4, help="hilos de la elegibilidad (como Joan)")
    p.add_argument("--horas", type=float, default=24.0, help="umbral entre sesiones de commits (Joan: 6 h fijo)")
    p.add_argument("--aceptar-umbral-base-distinto", action="store_true",
                   help="si MIN_SUBSTANTIVE_GAP_HOURS de Joan deja de ser 6 h, solo avisar (sin esta opción la "
                        "medición se detiene); la columna criterio_<base>h y los textos llevan el valor real")
    p.add_argument("--max-dataset-mb", type=float, default=500.0)
    p.add_argument("--skip-size", action="store_true", help="no calcular approx_size_bytes (Fase 1b)")
    p.add_argument("--input-csv", default=None,
                   help="modo embudo: salta la Fase 0 y usa este eligibility_report (como --input-csv de Joan)")
    p.add_argument("--excluir-de", nargs="*", default=[],
                   help="modo elegibles-conocidos: no repetir los datasets de estas mediciones")
    p.add_argument("--max-datasets", type=int, default=None,
                   help="modo elegibles-conocidos: como mucho estos datasets (pruebas)")
    p.add_argument("--preferir-pequenos", action="store_true",
                   help="modo elegibles-conocidos con --max-datasets: los de menor tamaño conocido (pruebas)")
    p.add_argument("--conservar-descargas", action="store_true",
                   help="no borrar <salida>/hf_cache al terminar (las descargas de Joan)")
    args = p.parse_args()

    joan_dir = Path(args.joan_dir).resolve()
    salida = mc.carpeta_medicion(args.etiqueta, args.raiz_mediciones)
    if not (joan_dir / "src" / "run_pipeline.py").exists():
        sys.exit(f"No encuentro la herramienta de Joan en {joan_dir} (usa --joan-dir).")
    if args.modo == "analizar-pares":
        return analizar_pares(args, joan_dir, salida)
    if (salida / "joan").exists():
        sys.exit(f"Ya hay una medición de Joan en {salida}. Usa otra --etiqueta.")
    salida.mkdir(parents=True, exist_ok=True)
    mc.registrar_salida(salida / "registro_joan.txt")      # antes de importar Joan: su logging usa sys.stderr

    # Descargas de Joan en una caché propia de la medición (en frío, como en una ejecución real)
    os.environ["HF_HUB_CACHE"] = str(salida / "hf_cache")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    sys.path.insert(0, str(joan_dir / "src"))
    try:
        import run_pipeline as rp                       # carga .env de la raíz y el token (no se muestra)
        import eligibility_scan as es
        import version_extractor as ve
        from diffengine import pairs
    except ImportError as e:
        sys.exit(f"{e}\nEjecuta este script con el venv completo de mlevol_fork: venv/Scripts/python")
    # Solo el registro: sin una línea "HTTP Request" por petición (con 5000 datasets serían cientos de miles)
    import logging
    for nombre in ("httpx", "httpcore"):
        logging.getLogger(nombre).setLevel(logging.WARNING)

    base = comprobar_umbral_base(es, args.aceptar_umbral_base_distinto)
    col_base = mc.columna_criterio_base(base)
    crono = Cronometros(salida / "tiempos_joan.csv", campos_tiempos(base))
    instalar_parches(es, ve, pairs, args.horas, crono)
    es.DATA_DIR = str(salida / "joan")
    if args.seed is not None:
        random.seed(args.seed)

    info = {"etiqueta": args.etiqueta, "modo": args.modo, "inicio": datetime.now().isoformat(timespec="seconds"),
            "umbral_h": args.horas, "umbral_base_h": base, "texto_umbral": mc.texto_umbral(args.horas, base),
            "max_commits": es.MAX_COMMITS, "max_dataset_mb": args.max_dataset_mb,
            "hilos_elegibilidad": args.threads, "seed": args.seed, "max_scanned": args.max_scanned,
            "input_csv": args.input_csv, "skip_size": args.skip_size,
            "skip_classification": args.skip_classification, "formatos": list(es.tabular_formats()),
            "joan_commit": git_joan(joan_dir, "rev-parse", "HEAD"),
            "joan_rama": git_joan(joan_dir, "rev-parse", "--abbrev-ref", "HEAD"),
            "python": sys.version.split()[0], "plataforma": platform.platform(), "cpus": os.cpu_count(),
            "maquina": mc.maquina()}
    sample_size, max_scanned = args.sample_size, args.max_scanned
    if args.modo == "elegibles-conocidos":
        ids, tam, origen, excluidos = elegibles_conocidos(joan_dir, args.excluir_de, args.raiz_mediciones)
        if args.max_datasets:
            if args.preferir_pequenos:
                ids = sorted(ids, key=lambda d: (d not in tam, tam.get(d, 0)))
            ids = ids[:args.max_datasets]
        if not ids:
            sys.exit("No hay elegibles conocidos que medir.")
        print(f"Elegibles conocidos: {len(ids)} datasets (excluidos {excluidos} de {args.excluir_de or '-'})")
        es.iter_all_dataset_ids = lambda: iter(ids)     # el reservorio se queda con todos
        sample_size, max_scanned = len(ids), None
        info.update(n_ids=len(ids), excluidos=excluidos, excluir_de=args.excluir_de,
                    corridas_de_origen={d: origen[d] for d in ids})
    print(info["texto_umbral"])

    t0 = time.time()
    out = rp.run_full_pipeline(
        sample_size=sample_size, max_scanned=max_scanned, num_threads=args.threads, tags_only=False,
        input_csv=args.input_csv, skip_version_extraction=False, skip_classification=args.skip_classification,
        skip_size=args.skip_size, skip_warehouse=True, max_dataset_mb=args.max_dataset_mb)
    run_dir = Path(out["run_dir"])

    funnel = {}
    if (run_dir / "funnel_summary.json").exists():
        funnel = json.loads((run_dir / "funnel_summary.json").read_text(encoding="utf-8"))
    tiempos = mc.leer_csv(salida / "tiempos_joan.csv")
    eleg = [t for t in tiempos if t["fase"] == "elegibilidad"]
    info.update(
        fin=datetime.now().isoformat(timespec="seconds"), segundos_total=round(time.time() - t0, 1),
        run_dir=str(run_dir), duraciones_fases_s={k: (round(v, 1) if v is not None else None)
                                                   for k, v in out["clock"].durations.items()},
        funnel_summary=funnel,
        elegibles={"datasets_clasificados": len(eleg),
                   "con_base": sum(1 for t in eleg if t[col_base]),
                   "con_umbral": sum(1 for t in eleg if t["criterio_umbral"]),
                   "solo_con_base": sum(1 for t in eleg if t[col_base] and not t["criterio_umbral"]),
                   "por_criterio_base": {c: sum(1 for t in eleg if t[col_base] == c) for c in ("A", "B")},
                   "por_criterio_umbral": {c: sum(1 for t in eleg if t["criterio_umbral"] == c) for c in ("A", "B")}})
    info["comprobacion_pares"] = escribir_pares(run_dir, salida / "pares_joan.csv")
    (salida / "fases_joan.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.conservar_descargas:
        shutil.rmtree(salida / "hf_cache", ignore_errors=True)

    e = info["elegibles"]
    c = info["comprobacion_pares"]
    print(f"\n{'=' * 70}\n  MEDICIÓN DE JOAN: {args.etiqueta} ({args.modo})\n{'=' * 70}")
    print(f"  {info['texto_umbral']}")
    print(f"  Datasets clasificados: {e['datasets_clasificados']}; elegibles con {base:g} h: {e['con_base']}, "
          f"con {args.horas:g} h: {e['con_umbral']}")
    print(f"  Pares: {c['pares']} (comparison_status: {c['en_comparison_status']}; sin estado: "
          f"{c['pares_sin_estado']}; estados sin par: {c['estados_sin_par']})")
    for k, v in info["duraciones_fases_s"].items():
        print(f"  {k:<40} {'saltada' if v is None else f'{v:.1f} s'}")
    for k in ("duration_sampling_s", "duration_eligibility_s"):
        if k in funnel:
            print(f"  {k:<40} {funnel[k]:.1f} s")
    print(f"  Total: {info['segundos_total'] / 60:.1f} min\n  Carpeta: {salida}\n{'=' * 70}")


if __name__ == "__main__":
    main()
