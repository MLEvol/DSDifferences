"""
Descarga masiva incremental y reanudable: `python -m mlevol masiva <orden> …` (ver mlevol/docs/descarga_masiva.md).

  comprobar  antes de empezar: Python, venv, paquetes, git, HF_TOKEN (sin mostrarlo), disco y la carga ligera de Joan.
  listar     lista UNA vez todos los datasets de Hugging Face (el mismo listado y metadatos que la Fase 0 de Joan), los
             ordena por dataset_id y los baraja con una semilla fija: poblacion/orden_s<S>.csv. Cualquier prefijo de
             ese orden es una muestra aleatoria simple (sin reemplazo) de la lista del día.
  procesar   recorre el orden por bloques (1 000 por defecto), siempre en orden: por bloque, Fase 0 (elegibilidad) y
             Fase 1 (versiones) con las funciones REALES de Joan (integracion/joan_ligero.py, umbral de 24 h), pares
             (la regla de version_pairs) y descarga de lo que necesitan Joan y el agente sin conexión
             (integracion/descarga.py, tope de 500 MB; un par que pediría más de max_archivos_par archivos queda
             `demasiados_archivos` sin bajarse y uno que tarda más de --max-seg-par, `tiempo_agotado`). Se puede
             parar (archivo PARAR, también a mitad de un par, o Ctrl-C) y reanudar en cualquier momento: los
             bloques hechos no se repiten y ninguno se salta. --aplicar-tope-a-intentados: los pares ya intentados
             (bajados con un código sin el tope) que pasan de max_archivos_par se reclasifican demasiados_archivos.
  estado     prefijo alcanzado, elegibles, pares, descargas, errores, peticiones, disco y estimación del tiempo.
  prever     archivos y bytes que pide cada par (Joan y agente), con los árboles guardados: solo lectura, sin red.
  muestra    carpeta de medición con el prefijo de N datasets (integracion/masiva_muestra.py), para
             `python -m mlevol --sin-conexion` y armar_run_dir.py.

Carpeta (--raiz, o la variable CARPETA_MASIVA):
  poblacion/        lista_<AAAAMMDD>.csv (ordenada por id), orden_s<S>.csv (posicion 1..N) y orden.json (sha256…)
  config.json       parámetros del método, fijados la primera vez (tamaño de bloque, semilla, horas, MB, formatos,
                    max_archivos_par; los añadidos después, con su comprobación en parametros_agregados)
  bloques/<k>/      una carpeta de medición por bloque: eligibility_report.csv, versions.csv, pares.csv,
                    failures.csv, tiempos_fase01.csv, fase01.json, descarga/, agente/cache/, registro.txt, HECHO.json
  hf_cache/         caché de Hugging Face compartida por todos los bloques (archivos de Joan)
  tmp/              temporales (clones de git de la Fase 0)
  avance.json, registro_masiva.txt, EN_CURSO.lock (mientras procesa), PARAR (para pedir que pare)
  muestras/m<N>/    las muestras

Solo biblioteca estándar y la carga ligera de Joan: funciona con el venv ligero (requirements-descarga.txt).
"""
import argparse
import csv
import dataclasses
import hashlib
import json
import math
import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from integracion import comun, manifiesto, rutas
from integracion.reglas_joan import pares_de_versiones

VERSION_FORMATO = 1
CAMPOS_LISTA = ["dataset_id", "created_at", "license", "downloads"]
CAMPOS_ORDEN = ["posicion"] + CAMPOS_LISTA
METODO = ("tamano_bloque", "semilla", "horas", "max_dataset_mb", "formatos", "incluir_grandes", "max_archivos_par")
POR_DEFECTO = {"tamano_bloque": 1000, "horas": 24.0, "max_dataset_mb": 500.0, "incluir_grandes": False,
               "max_archivos_par": 5000}
# Parámetros del método añadidos después de empezar una carpeta (8-dic): si su config.json no los tiene, se añaden
# solo tras comprobar que ningún par ya intentado cambiaría con el valor (fijar_config, comprobar_max_archivos).
NUEVOS_METODO = ("max_archivos_par",)
CAMPOS_TIEMPOS = ["fase", "ronda", "posicion", "dataset_id", "segundos", "fin_unix", "estado", "eligible", "motivo",
                  "error", "criterio_base", "criterio_umbral", "n_versiones"]
CAMPOS_INFORME_MINIMOS = ["dataset_id", "num_tags", "num_branches", "num_tabular_commits", "eligible",
                          "eligibility_reason", "status", "error_category", "error"]
ERRORES_REINTENTABLES = ("rate_limited", "transient")
# códigos de salida (3: import bloqueado o sustituto usado; 4: módulos prohibidos cargados, como en descargar)
OK, ESPACIO, CONFIG, CERROJO, FALLO = 0, 2, 5, 6, 1


class ErrorMasiva(Exception):
    def __init__(self, codigo, texto):
        super().__init__(texto)
        self.codigo = codigo


# ================================================================================
# utilidades
# ================================================================================
def ahora():
    return datetime.now().isoformat(timespec="seconds")


def leer_json(ruta, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defecto


def escribir_json(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, ruta)


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def leer_csv(ruta):
    ruta = Path(ruta)
    return comun.leer_csv(ruta) if ruta.exists() else []


def info_codigo():
    """Commit del repositorio (Joan y mlevol están en el mismo) y si src/ o mlevol/ tienen cambios sin commit."""
    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(rutas.RAIZ_REPO), *args], capture_output=True, text=True,
                                  timeout=20).stdout.strip()
        except Exception:
            return ""
    return {"commit": git("rev-parse", "HEAD"),
            "src_modificado": bool(git("status", "--porcelain", "--untracked-files=no", "--", "src")),
            "mlevol_modificado": bool(git("status", "--porcelain", "--untracked-files=no", "--", "mlevol"))}


def ent(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


# ================================================================================
# población: listado, orden aleatorio fijo
# ================================================================================
def carpeta_poblacion(raiz):
    return Path(raiz) / "poblacion"


def iterar_listado(es, max_listado=None, pausa_pagina=0.0, tam_pagina=1000):
    """El listado de la Fase 0 de Joan (iter_all_dataset_ids: list_datasets con expand=LISTING_FIELDS, sin los
    disabled; metadatos con listing_metadata), pero SIN tragarse los errores: si la paginación falla, la excepción
    sale (iter_all_dataset_ids la registra y para, y daría una lista incompleta sin avisar).

    :param max_listado: solo para pruebas: parar tras este número de datasets (la lista queda marcada como prueba).
    :return: generador de (dataset_id, created_at, license, downloads)."""
    vistos = devueltos = 0
    for dataset in es.api.list_datasets(limit=None, expand=es.LISTING_FIELDS):
        vistos += 1
        if pausa_pagina and vistos % tam_pagina == 0:
            time.sleep(pausa_pagina)
        if dataset.disabled:
            continue
        meta = es.listing_metadata(dataset)
        yield dataset.id, meta.get("created_at"), meta.get("license"), meta.get("downloads")
        devueltos += 1
        if max_listado and devueltos >= max_listado:
            return


def ordenar_y_barajar(filas, semilla):
    """Ordena por dataset_id (así el resultado no depende del orden en que la API devuelve el listado), quita los
    repetidos y baraja con random.Random(semilla).

    :return: (filas ordenadas, filas barajadas, número de repetidos quitados)."""
    vistos, ordenadas = set(), []
    for f in sorted(filas, key=lambda f: f[0]):
        if f[0] in vistos:
            continue
        vistos.add(f[0])
        ordenadas.append(tuple(f))
    barajadas = list(ordenadas)
    random.Random(semilla).shuffle(barajadas)
    return ordenadas, barajadas, len(filas) - len(ordenadas)


def _escribir_filas(ruta, cabecera, filas):
    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cabecera)
        w.writerows(filas)
    os.replace(tmp, ruta)


def escribir_poblacion(raiz, filas, semilla, fecha, extra=None):
    """Escribe la lista ordenada, el orden barajado y orden.json (el último: si falta, la lista no vale).

    :param fecha: fecha de la lista (AAAA-MM-DD, la del final del listado).
    :return: el contenido de orden.json."""
    pob = carpeta_poblacion(raiz)
    pob.mkdir(parents=True, exist_ok=True)
    ordenadas, barajadas, repetidos = ordenar_y_barajar(filas, semilla)
    lista = pob / f"lista_{fecha.replace('-', '')}.csv"
    orden = pob / f"orden_s{semilla}.csv"
    _escribir_filas(lista, CAMPOS_LISTA, ordenadas)
    _escribir_filas(orden, CAMPOS_ORDEN, ((i, *f) for i, f in enumerate(barajadas, 1)))
    info = {"version_formato": VERSION_FORMATO, "semilla": semilla, "fecha_lista": fecha, "n": len(ordenadas),
            "repetidos_quitados": repetidos, "archivo_lista": lista.name, "sha256_lista": sha256(lista),
            "archivo_orden": orden.name, "sha256_orden": sha256(orden),
            "metodo": "lista ordenada por dataset_id y barajada con random.Random(semilla).shuffle; posicion 1..n",
            **(extra or {})}
    escribir_json(pob / "orden.json", info)
    return info


def listar(es, raiz, semilla, max_listado=None, intentos=3, espera_s=120.0, pausa_pagina=0.0, registro=print):
    """`masiva listar`: el listado completo (o --max-listado en pruebas), con reintentos del listado ENTERO.
    Nunca guarda una lista parcial."""
    pob = carpeta_poblacion(raiz)
    if (pob / "orden.json").exists():
        raise ErrorMasiva(CONFIG, f"Ya hay una lista en {pob} (orden.json). No se rehace: cambiaría la muestra. Para "
                                  f"empezar de nuevo, usa otra --raiz.")
    t0, filas = time.time(), None
    for intento in range(1, intentos + 1):
        registro(f"Listado de Hugging Face (intento {intento}/{intentos})"
                 + (f", solo {max_listado} datasets (PRUEBA)" if max_listado else "") + "…")
        try:
            filas = []
            for fila in iterar_listado(es, max_listado, pausa_pagina):
                filas.append(fila)
                if len(filas) % 50000 == 0:
                    registro(f"  {len(filas)} datasets listados ({time.time() - t0:.0f} s)")
            break
        except Exception as e:
            registro(f"  El listado falló tras {len(filas)} datasets: {type(e).__name__}: {str(e)[:200]}")
            filas = None
            if intento < intentos:
                registro(f"  Se repite el listado entero en {espera_s * intento:.0f} s.")
                time.sleep(espera_s * intento)
    if filas is None:
        raise ErrorMasiva(FALLO, "El listado falló en todos los intentos: no se guarda nada. Vuelve a lanzarlo.")
    try:
        import huggingface_hub
        version_hf = huggingface_hub.__version__
    except Exception:
        version_hf = ""
    fecha = datetime.now(timezone.utc).date().isoformat()
    info = escribir_poblacion(raiz, filas, semilla, fecha, {
        "prueba": bool(max_listado), "max_listado": max_listado, "campos_listado": list(es.LISTING_FIELDS),
        "huggingface_hub": version_hf, "segundos_listado": round(time.time() - t0, 1), "creado": ahora(),
        **info_codigo()})
    registro(f"Lista: {info['n']} datasets ({info['repetidos_quitados']} repetidos quitados) del {fecha}; orden con "
             f"semilla {semilla} en {pob / info['archivo_orden']}.")
    return info


def leer_info_orden(raiz, comprobar=True):
    """orden.json; con comprobar, que los dos archivos siguen teniendo el sha256 apuntado."""
    pob = carpeta_poblacion(raiz)
    info = leer_json(pob / "orden.json")
    if info is None:
        raise ErrorMasiva(FALLO, f"No hay lista en {pob}: primero `python -m mlevol masiva listar`.")
    if comprobar:
        for clave in ("lista", "orden"):
            ruta = pob / info[f"archivo_{clave}"]
            if not ruta.exists() or sha256(ruta) != info[f"sha256_{clave}"]:
                raise ErrorMasiva(CONFIG, f"{ruta.name} no existe o cambió (sha256 distinto del de orden.json): el "
                                          f"orden no se puede tocar. Recupera el original.")
    return info


def filas_orden(raiz, info, desde, hasta):
    """Filas de las posiciones desde..hasta (1-based, inclusivas), leyendo el archivo en flujo."""
    out = []
    with open(carpeta_poblacion(raiz) / info["archivo_orden"], newline="", encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            p = int(fila["posicion"])
            if p > hasta:
                break
            if p >= desde:
                out.append(fila)
    return out


# ================================================================================
# configuración, bloques, cerrojo
# ================================================================================
def resolver_metodo(raiz, args_metodo, semilla):
    """Parámetros del método: los dados; si no, los de config.json; si no, los de por defecto."""
    previo = leer_json(Path(raiz) / "config.json", {}) or {}
    metodo = {}
    for k in METODO:
        if k == "semilla":
            metodo[k] = semilla
        elif args_metodo.get(k) is not None:
            metodo[k] = args_metodo[k]
        elif k in previo:
            metodo[k] = previo[k]
        else:
            metodo[k] = POR_DEFECTO.get(k)
    if metodo.get("formatos") is not None:
        metodo["formatos"] = list(metodo["formatos"])
    return metodo


def fijar_config(raiz, metodo, comprobar_nuevos=None):
    """La primera vez escribe config.json; después, se niega (código 5) si algún parámetro del método cambia.

    Un parámetro de NUEVOS_METODO que el config.json no tiene (una carpeta empezada antes de que existiera) no cuenta
    como cambio. Con `comprobar_nuevos`, se añade: comprobar_nuevos(claves) comprueba que no cambia nada de lo ya
    hecho (o lanza ErrorMasiva, y config.json no se toca) y devuelve lo que queda anotado en
    `parametros_agregados`. Sin él (main, antes de cargar nada), solo se comprueba el resto."""
    ruta = Path(raiz) / "config.json"
    previo = leer_json(ruta)
    if previo is not None:
        nuevos = [k for k in NUEVOS_METODO if k not in previo]
        distintos = {k: (previo.get(k), metodo[k]) for k in METODO if k not in nuevos and previo.get(k) != metodo[k]}
        if distintos:
            texto = "; ".join(f"{k}: {a!r} -> {b!r}" for k, (a, b) in distintos.items())
            raise ErrorMasiva(CONFIG, f"Los parámetros del método no pueden cambiar a mitad ({texto}). Quita esas "
                                      f"opciones (se usan las de config.json) o empieza otra --raiz.")
        if nuevos and comprobar_nuevos is not None:
            agregados = comprobar_nuevos(nuevos)
            previo.update({k: metodo[k] for k in nuevos})
            previo.setdefault("parametros_agregados", {}).update(agregados)
            escribir_json(ruta, previo)
        return previo
    escribir_json(ruta, {**metodo, "version_formato": VERSION_FORMATO, "creado": ahora()})
    return leer_json(ruta)


def n_bloques(total, tam):
    return math.ceil(total / tam)


def rango_bloque(k, tam, total):
    return k * tam + 1, min((k + 1) * tam, total)


def carpeta_bloque(raiz, k):
    return Path(raiz) / "bloques" / f"{k:05d}"


def prefijo_alcanzado(raiz, total, tam):
    """Posición hasta la que todo está hecho: bloques con HECHO.json seguidos desde el primero."""
    k = 0
    while k < n_bloques(total, tam) and (carpeta_bloque(raiz, k) / "HECHO.json").exists():
        k += 1
    return min(k * tam, total)


class Cerrojo:
    """EN_CURSO.lock: un solo `procesar` a la vez sobre la misma carpeta."""

    def __init__(self, raiz, forzar=False):
        self.ruta, self.forzar = Path(raiz) / "EN_CURSO.lock", forzar
        self.datos = {"pid": os.getpid(), "maquina": socket.gethostname(), "inicio": ahora()}

    @staticmethod
    def _muerto(datos):
        if datos.get("maquina") != socket.gethostname() or os.name == "nt":
            return False
        try:
            os.kill(int(datos.get("pid")), 0)
        except ProcessLookupError:
            return True
        except (PermissionError, TypeError, ValueError):
            return False
        return False

    def __enter__(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                viejo = leer_json(self.ruta, {}) or {}
                if self.forzar or self._muerto(viejo):
                    self.ruta.unlink(missing_ok=True)
                    continue
                raise ErrorMasiva(CERROJO, f"Ya hay un `procesar` en marcha sobre esta carpeta (pid {viejo.get('pid')}"
                                           f", desde {viejo.get('inicio')}). Si no es así (se reinició la máquina), "
                                           f"relanza con --forzar-cerrojo.")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.datos, f)
            return self
        raise ErrorMasiva(CERROJO, f"No se pudo crear {self.ruta}.")

    def __exit__(self, *exc):
        if (leer_json(self.ruta, {}) or {}).get("pid") == self.datos["pid"]:
            self.ruta.unlink(missing_ok=True)


class Control:
    """Cuándo parar: archivo PARAR y pares intentados en esta ejecución (--max-pares)."""

    def __init__(self, raiz):
        self.ruta_parar = Path(raiz) / "PARAR"
        self.pares = 0

    def parar(self):
        return self.ruta_parar.exists()


# ================================================================================
# Fase 0 y Fase 1 de un bloque (funciones de Joan)
# ================================================================================
def en_hilos(tareas, funcion, hilos, control):
    """funcion(tarea) en `hilos` hilos, sin encolar más de 2 por hilo. Si aparece PARAR, deja de lanzar tareas
    (las que están en marcha terminan). Una excepción de una tarea sale tal cual. Devuelve (resultados, parado)."""
    tareas = list(tareas)
    resultados, pendientes, siguiente = [], set(), 0
    with ThreadPoolExecutor(max_workers=max(1, hilos), thread_name_prefix="fase0") as ex:
        while True:
            while siguiente < len(tareas) and len(pendientes) < 2 * max(1, hilos) and not control.parar():
                pendientes.add(ex.submit(funcion, tareas[siguiente]))
                siguiente += 1
            if not pendientes:
                break
            hechos, _ = wait(pendientes, return_when=FIRST_COMPLETED)
            for f in hechos:
                pendientes.discard(f)
                resultados.append(f.result())
    return resultados, siguiente < len(tareas)


def columnas_informe(filas, internos):
    """Columnas de eligibility_report.csv: las claves de las filas de classify_dataset, en su orden, sin los campos
    internos (como write_results de Joan)."""
    cols = []
    for r in filas:
        for c in r:
            if c not in cols and c not in internos:
                cols.append(c)
    return cols or list(CAMPOS_INFORME_MINIMOS)


def escribir_informe(ruta, filas, internos):
    """eligibility_report.csv sin pandas. Diferencia de formato con el to_csv de Joan: una columna de enteros con
    vacíos se escribe 3 (pandas, 3.0). Los lectores (pandas, csv) lo leen igual."""
    comun.escribir_csv(ruta, filas, columnas_informe(filas, internos))


def fase_0_1(J, raiz, k, filas, op, control, registro):
    """Fase 0 (classify_dataset_safe de Joan, umbral aplicado) y Fase 1 (extract_versions_for_dataset) de un bloque,
    y sus pares. Todo se escribe y fase01.json se escribe el ÚLTIMO: sin él, el bloque se rehace entero.

    :return: el contenido de fase01.json, o None si se paró (PARAR) en la Fase 0."""
    es, ve, errors = J.es, J.ve, J.errors
    bloque = carpeta_bloque(raiz, k)
    if bloque.exists():
        shutil.rmtree(bloque)                     # restos de un corte: la Fase 0/1 de un bloque es atómica
    bloque.mkdir(parents=True)
    es.FAILURES_LOG_PATH = str(bloque / "failures.csv")
    J.carpeta_arboles = bloque / "descarga" / "joan_arboles"
    ruta_t = bloque / "tiempos_fase01.csv"
    comun.escribir_csv(ruta_t, [], CAMPOS_TIEMPOS)
    lock_t = threading.Lock()
    reg_umbral = getattr(J, "registro", None)
    peticiones_0 = J.limitador.contador if getattr(J, "limitador", None) else 0
    medidor = getattr(J, "medidor", None)
    foto_http = medidor.foto() if medidor is not None else None
    t0 = time.time()

    def anotar(fila):
        with lock_t, open(ruta_t, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=CAMPOS_TIEMPOS, extrasaction="ignore").writerow(fila)

    def clasificar(tarea):
        fila, ronda = tarea
        pos, ds = int(fila["posicion"]), fila["dataset_id"]
        meta = {"created_at": fila.get("created_at") or None, "license": fila.get("license") or None,
                "downloads": ent(fila.get("downloads"))}             # como listing_metadata
        t = time.perf_counter()
        r = es.classify_dataset_safe((pos, ds, False, meta))
        seg = time.perf_counter() - t
        crit = {}
        if reg_umbral is not None:
            with reg_umbral.lock:
                crit = reg_umbral.criterios.pop(ds, {}) or {}
        anotar({"fase": "elegibilidad", "ronda": ronda, "posicion": pos, "dataset_id": ds, "segundos": round(seg, 3),
                "fin_unix": round(time.time(), 3), "estado": r["status"] if r else "sin_fila",
                "eligible": r["eligible"] if r else "", "motivo": r["eligibility_reason"] if r else "",
                "error": r["error_category"] if r else "", "criterio_base": crit.get("criterio_codigo", ""),
                "criterio_umbral": crit.get("criterio_umbral", "")})
        if op.pausa_seg:
            time.sleep(op.pausa_seg)
        return pos, r, crit

    registro(f"  Fase 0: {len(filas)} datasets, {op.hilos} hilo(s)")
    res, parado = en_hilos([(f, 1) for f in filas], clasificar, op.hilos, control)
    if parado:
        registro(f"  PARAR durante la Fase 0 del bloque {k}: este bloque se rehará entero al reanudar.")
        return None
    por_pos = {pos: (r, c) for pos, r, c in res}
    reintentar = [f for f in filas if por_pos[int(f["posicion"])][0] is not None
                  and por_pos[int(f["posicion"])][0]["status"] == "error"
                  and por_pos[int(f["posicion"])][0]["error_category"] in ERRORES_REINTENTABLES]
    if reintentar:
        registro(f"  {len(reintentar)} dataset(s) con error de límite o de red: se reintentan una vez en "
                 f"{op.espera_reintento_seg:g} s.")
        fin_espera = time.time() + op.espera_reintento_seg
        while time.time() < fin_espera:
            if control.parar():
                registro(f"  PARAR durante la espera del bloque {k}: se rehará entero al reanudar.")
                return None
            time.sleep(min(5.0, max(0.0, fin_espera - time.time())))
        res2, parado = en_hilos([(f, 2) for f in reintentar], clasificar, op.hilos, control)
        if parado:
            registro(f"  PARAR durante el reintento del bloque {k}: se rehará entero al reanudar.")
            return None
        por_pos.update({pos: (r, c) for pos, r, c in res2})
    t_fase0 = time.time() - t0

    posiciones = sorted(por_pos)
    informe = [por_pos[p][0] for p in posiciones if por_pos[p][0] is not None]
    sin_fila = [p for p in posiciones if por_pos[p][0] is None]
    elegibles = [r for r in informe if r["eligible"]]

    # Fase 1: como el bucle de version_extractor.run_extraction (con los commits tabulares de la Fase 0), cada
    # dataset por separado en los mismos hilos que la Fase 0; versions.csv sale en el orden de los elegibles.
    t1 = time.time()
    campos_v = [f.name for f in dataclasses.fields(ve.VersionRow)]

    def versionar(i):
        r = elegibles[i]
        ds = r["dataset_id"]
        t = time.perf_counter()
        estado, filas_v = "ok", []
        try:
            filas_v = [dataclasses.asdict(v) for v in ve.extract_versions_for_dataset(
                ds, r["eligibility_reason"], es.HF_TOKEN, ve.RETRY_CONFIG, True, r.get("tabular_commits"),
                es.split_documents(r.get("json_documents")))]
        except Exception as exc:
            estado = "fallo"
            cat = errors.classify_error(exc)
            with lock_t:
                errors.append_failure_row(es.FAILURES_LOG_PATH, dataset_id=ds, category=cat, message=str(exc),
                                          retries_attempted=ve.RETRY_CONFIG["max_retries"]
                                          if cat in errors.RETRIED_CATEGORIES else 0, source="version_extraction")
        anotar({"fase": "versiones", "ronda": 1, "dataset_id": ds, "segundos": round(time.perf_counter() - t, 3),
                "fin_unix": round(time.time(), 3), "estado": estado, "n_versiones": len(filas_v)})
        if op.pausa_seg:
            time.sleep(op.pausa_seg)
        return i, estado, filas_v

    res1, parado = en_hilos(range(len(elegibles)), versionar, op.hilos, control)
    if parado:
        registro(f"  PARAR durante la Fase 1 del bloque {k}: este bloque se rehará entero al reanudar.")
        return None
    versiones, fallos_f1 = [], 0
    for _, estado, filas_v in sorted(res1, key=lambda x: x[0]):
        versiones += filas_v
        fallos_f1 += estado == "fallo"
    t_fase1 = time.time() - t1

    escribir_informe(bloque / "eligibility_report.csv", informe, set(es.INTERNAL_FIELDS))
    comun.escribir_csv(bloque / "versions.csv", versiones, campos_v)
    filas_csv = leer_csv(bloque / "versions.csv")           # los pares, con los valores tal como los leerá Joan
    pares = comun.pares_desde_versiones(pares_de_versiones(filas_csv))
    for i, q in enumerate(pares, 1):
        q["par"] = f"M{k:05d}_{i:04d}"
    comun.escribir_csv(bloque / "pares.csv", pares, comun.CAMPOS_PARES)

    peticiones = (J.limitador.contador if getattr(J, "limitador", None) else 0) - peticiones_0
    segundos = time.time() - t0
    crit = [por_pos[p][1] for p in posiciones]
    ini, fin = int(filas[0]["posicion"]), int(filas[-1]["posicion"])
    datos = {
        "bloque": k, "posicion_desde": ini, "posicion_hasta": fin, "n_datasets": len(filas),
        "filas_informe": len(informe), "sin_fila": sin_fila,
        "elegibles": len(elegibles),
        "elegibles_criterio_A": sum(1 for r in elegibles if str(r["eligibility_reason"]).startswith("Criteri A")),
        "elegibles_criterio_B": sum(1 for r in elegibles if str(r["eligibility_reason"]).startswith("Criteri B")),
        "elegibles_umbral_base": sum(1 for c in crit if c.get("criterio_codigo")),
        "access_restricted": sum(1 for r in informe if r["status"] == "access_restricted"),
        "errores_fase0": sum(1 for r in informe if r["status"] == "error"),
        "reintentados": len(reintentar), "versiones": len(versiones), "fallos_fase1": fallos_f1, "pares": len(pares),
        "segundos_fase0": round(t_fase0, 1), "segundos_fase1": round(t_fase1, 1), "segundos_fase01": round(segundos, 1),
        "peticiones_joan": peticiones,
        "peticiones_por_minuto": round(peticiones / segundos * 60, 1) if segundos > 0 else None,
        "segundos_por_dataset_fase01": round(segundos / len(filas), 3) if filas else None,
        "umbral_h": op.horas, "umbral_base_h": getattr(J, "umbral_base", None), "fin": ahora(),
        **(medidor.resumen_desde(foto_http) if foto_http is not None else {}),
    }
    escribir_json(bloque / "fase01.json", datos)
    registro(f"  Fase 0/1: {len(filas)} datasets en {segundos:.0f} s ({datos['segundos_por_dataset_fase01']} s por "
             f"dataset, {datos['peticiones_por_minuto']} peticiones/min): {len(elegibles)} elegibles, "
             f"{len(pares)} pares, {datos['errores_fase0']} errores, {datos['access_restricted']} restringidos.")
    return datos


# ================================================================================
# previsión de los pares (tope de archivos por par)
# ================================================================================
def prevision_por_defecto(op):
    from integracion import descarga
    return descarga.prevision_guardada(op.formatos, op.max_dataset_mb, op.incluir_grandes)


def previsiones(raiz, prever, bloques, solo_intentados=False):
    """Previsión (archivos y bytes de Joan y del agente) de los pares de unos bloques, sin red.

    :param prever: prever(carpeta del bloque, par) -> plan (descarga.prevision_guardada en lo real).
    :param solo_intentados: solo los pares que ya están en tiempos_descarga.csv.
    :return: lista de dicts {bloque, par, repo, estado_descarga, estado_inicial, archivos_joan, bytes_joan,
        archivos_agente, bytes_agente, archivos_total} o, si no se pudo prever, con "error"."""
    out = []
    for k in bloques:
        b = carpeta_bloque(raiz, k)
        if not (b / "fase01.json").exists():
            continue
        td = {r["par"]: r for r in leer_csv(b / "descarga" / "tiempos_descarga.csv")}
        for q in leer_csv(b / "pares.csv"):
            if solo_intentados and q["par"] not in td:
                continue
            f = {"bloque": k, "par": q["par"], "repo": q["repo"],
                 "estado_descarga": (td.get(q["par"]) or {}).get("estado_descarga", "")}
            try:
                plan = prever(b, q)
            except Exception as e:
                f["error"] = f"{type(e).__name__}: {e}"[:200]
                out.append(f)
                continue
            f["estado_inicial"] = plan["estado"]
            f.update({c: plan[c] for c in ("archivos_joan", "bytes_joan", "archivos_agente", "bytes_agente",
                                           "archivos_total")})
            out.append(f)
    return out


def comprobar_max_archivos(raiz, tope, prever, n_total, registro=print, aplicar=False):
    """Antes de añadir max_archivos_par a un config.json que no lo tiene: ningún par YA INTENTADO (en cualquier
    bloque) puede pasar del tope, porque con él no se habría bajado y lo hecho cambiaría. Si alguno pasa, ErrorMasiva
    (CONFIG), salvo con `aplicar` (--aplicar-tope-a-intentados): entonces esos pares se reclasifican
    demasiados_archivos (reclasificar_intentados), para que todos los pares sigan la misma regla. Un par ya intentado
    que no se puede prever (sin árbol) y no fue un error de la descarga (que no bajó nada) da siempre CONFIG.

    :return: lo que se anota en config.json (parametros_agregados.max_archivos_par)."""
    filas = previsiones(raiz, prever, range(n_total), solo_intentados=True)
    sin_prevision, grandes = clasificar_intentados(filas, tope)
    if sin_prevision or (grandes and not aplicar):
        malos = sin_prevision + ([] if aplicar else grandes)
        texto = "; ".join(f"{f['par']} ({f.get('error') or str(f['archivos_total']) + ' archivos'})"
                          for f in malos[:10])
        raise ErrorMasiva(CONFIG, f"No se puede añadir max_archivos_par={tope} a config.json: {len(malos)} par(es) ya "
                                  f"intentado(s) lo pasarían o no se pueden prever ({texto}). Con ese valor cambiaría "
                                  f"lo ya hecho: decide otro valor (--max-archivos-par), empieza otra --raiz o, para "
                                  f"aplicar el tope también a los ya intentados (quedan demasiados_archivos; "
                                  f"docs/descarga_masiva.md, 7.2), relanza con --aplicar-tope-a-intentados."
                                  if not sin_prevision else
                                  f"No se puede añadir max_archivos_par={tope} a config.json: {len(malos)} par(es) ya "
                                  f"intentado(s) no se pueden prever ({texto}). Sin su árbol no se sabe si pasan del "
                                  f"tope.")
    nuevos = reclasificar_intentados(raiz, tope, grandes, registro) if grandes else []
    con_plan = [f for f in filas if "error" not in f and not (tope and f["archivos_total"] > tope)]
    mayor = max(con_plan, key=lambda f: f["archivos_total"], default=None)
    datos = {"valor": tope, "fecha": ahora(), "commit": info_codigo()["commit"],
             "pares_comprobados": len(filas),
             "pares_sin_prevision_por_error_de_descarga": sum(1 for f in filas if "error" in f),
             "max_archivos_previstos": mayor["archivos_total"] if mayor else None,
             "par_max": mayor["par"] if mayor else None, "bloques": sorted({f["bloque"] for f in filas}),
             "nota": "ningún par ya intentado pasa del tope: lo hecho antes no cambia" if not nuevos else
                     "los pares ya intentados que pasan del tope se reclasificaron demasiados_archivos "
                     "(--aplicar-tope-a-intentados); los demás no cambian"}
    if nuevos:
        datos["aplicado_a_intentados"] = [{"fecha": datos["fecha"], "commit": datos["commit"], "pares": nuevos}]
        datos["reclasificados"] = lista_reclasificados(raiz, n_total)
    registro(f"config.json: se añade max_archivos_par={tope}. Comprobados {len(filas)} pares ya intentados (bloques "
             f"{datos['bloques']}): el que más pide " + ("sin pasar del tope " if nuevos else "")
             + f"es {datos['par_max']} con {datos['max_archivos_previstos']} archivos; "
             + (f"{len(nuevos)} pasaban del tope y se reclasificaron demasiados_archivos." if nuevos else
                "ninguno pasa del tope, así que lo ya hecho no cambia."))
    return {"max_archivos_par": datos}


def clasificar_intentados(filas, tope):
    """De las previsiones de los pares ya intentados: (sin previsión y sin error de descarga, que pasan del tope y
    aún no están demasiados_archivos)."""
    from integracion import descarga
    sin_prevision = [f for f in filas if "error" in f and f["estado_descarga"] != "error"]
    grandes = [f for f in filas if "error" not in f and tope and f["archivos_total"] > tope
               and f["estado_descarga"] != descarga.DEMASIADOS]
    return sin_prevision, grandes


def reclasificar_intentados(raiz, tope, grandes, registro=print):
    """--aplicar-tope-a-intentados: los pares ya intentados que pasan del tope quedan como si se hubieran previsto
    antes de bajarlos (descarga.ControlPar._demasiados), con el estado que tenían guardado aparte:
      - tiempos_descarga.csv: estado_descarga = demasiados_archivos, estado_joan (demasiados_archivos si iba a
        comparar), estado_agente = no_aplica, archivos previstos y *_original; los bytes y los segundos medidos se
        quedan (ese tiempo sí se gastó);
      - manifiesto.json: lo mismo, agente.aplica = false, joan.archivos vacío y lo de antes en `original`;
      - HECHO.json del bloque (si está terminado): recuentos de la descarga recalculados y `reclasificados`.
    Los archivos (hf_cache/ y agente/cache/<par>) NO se borran. Cada archivo se escribe de una vez; config.json lo
    escribe quien llama, el último: si se corta a mitad, al relanzar con la opción se termina.

    :param grandes: filas de previsiones() de los pares a reclasificar.
    :return: lista de los pares reclasificados ahora (bloque, par, repo, archivos previstos, estados originales)."""
    from integracion import descarga
    fecha = ahora()
    por_bloque = {}
    for f in grandes:
        por_bloque.setdefault(f["bloque"], {})[f["par"]] = f
    hechos = []
    for k, planes in sorted(por_bloque.items()):
        b = carpeta_bloque(raiz, k)
        ruta_t = b / "descarga" / "tiempos_descarga.csv"
        campos = descarga.migrar_tiempos(ruta_t)
        filas = leer_csv(ruta_t)
        for r in filas:
            f = planes.get(r["par"])
            if f is None or r.get("estado_descarga") == descarga.DEMASIADOS:
                continue
            ej = descarga.DEMASIADOS if f["estado_inicial"] == "pending" else f["estado_inicial"]
            for c in ("estado_descarga", "estado_joan", "estado_agente"):
                r[c + "_original"] = r.get(c, "")
            nota = (f"reclasificado demasiados_archivos el {fecha} (--aplicar-tope-a-intentados): "
                    f"{f['archivos_total']} archivos previstos (Joan {f['archivos_joan']}, agente "
                    f"{f['archivos_agente']}) > {tope} (max_archivos_par); antes {r.get('estado_descarga') or '—'}")
            r.update(estado_descarga=descarga.DEMASIADOS, estado_joan=ej, estado_agente="no_aplica",
                     archivos_previstos_joan=f["archivos_joan"], bytes_previstos_joan=f["bytes_joan"],
                     archivos_previstos_agente=f["archivos_agente"], bytes_previstos_agente=f["bytes_agente"],
                     archivos_previstos=f["archivos_total"],
                     error=((r["error"] + " | ") if r.get("error") else "") + nota)
            hechos.append({"bloque": k, "par": r["par"], "repo": r["repo"], "archivos_previstos": f["archivos_total"],
                           "estado_descarga_original": r["estado_descarga_original"],
                           "estado_joan_original": r["estado_joan_original"],
                           "estado_agente_original": r["estado_agente_original"],
                           "segundos": round(float(r.get("seg_joan") or 0) + float(r.get("seg_agente") or 0), 1)})
        tmp = ruta_t.with_name(ruta_t.name + ".tmp")
        comun.escribir_csv(tmp, filas, campos)
        os.replace(tmp, ruta_t)
        man = manifiesto.cargar(b)
        for par, f in planes.items():
            e = man.get("pares", {}).get(par)
            if e is None or e.get("estado_descarga") == descarga.DEMASIADOS:
                continue
            ej = descarga.DEMASIADOS if f["estado_inicial"] == "pending" else f["estado_inicial"]
            e["original"] = {c: e.get(c) for c in ("estado_descarga", "estado_joan", "estado_agente", "agente",
                                                    "error")}
            e["original"]["joan_archivos"] = (e.get("joan") or {}).get("archivos", [])
            if "joan" in e:
                e["joan"]["archivos"] = []                 # como un par que nunca se bajó: Joan no lee nada
            e.update(estado_descarga=descarga.DEMASIADOS, estado_joan=ej, estado_agente="no_aplica",
                     agente={"aplica": False, "motivo": descarga.DEMASIADOS, "reclasificado": fecha},
                     previsto={c: f[c] for c in ("archivos_joan", "bytes_joan", "archivos_agente", "bytes_agente",
                                                 "archivos_total")},
                     error=f"reclasificado demasiados_archivos el {fecha}: {f['archivos_total']} archivos previstos "
                           f"> {tope} (max_archivos_par)")
        manifiesto.guardar(b, man)
        h = leer_json(b / "HECHO.json")
        if h is not None:
            desc = resumen_descarga(b)
            h["descarga"] = desc
            h["segundos_total"] = round(float(h.get("segundos_fase01") or 0) + desc["segundos"], 1)
            h["reclasificados"] = sorted(set(h.get("reclasificados") or []) | set(planes))
            h["recalculado"] = fecha
            escribir_json(b / "HECHO.json", h)
    for x in hechos:
        registro(f"  reclasificado: bloque {x['bloque']}, {x['par']} {x['repo']}: {x['archivos_previstos']} archivos "
                 f"previstos > {tope}; antes {x['estado_descarga_original']} (sus archivos se quedan en hf_cache)")
    return hechos


def lista_reclasificados(raiz, n_total):
    """Todos los pares reclasificados (los que tienen estado_descarga_original en tiempos_descarga.csv)."""
    out = []
    for k in range(n_total):
        b = carpeta_bloque(raiz, k)
        if not b.exists():
            break
        for r in leer_csv(b / "descarga" / "tiempos_descarga.csv"):
            if r.get("estado_descarga_original"):
                out.append({"bloque": k, "par": r["par"], "repo": r["repo"],
                            "archivos_previstos": ent(r.get("archivos_previstos")),
                            "estado_descarga_original": r["estado_descarga_original"],
                            "estado_joan_original": r.get("estado_joan_original", ""),
                            "estado_agente_original": r.get("estado_agente_original", ""),
                            "segundos": round(float(r.get("seg_joan") or 0) + float(r.get("seg_agente") or 0), 1)})
    return out


def aplicar_tope_a_intentados(raiz, tope, prever, n_total, registro=print):
    """--aplicar-tope-a-intentados con max_archivos_par ya en config.json (p. ej. un proceso con el código de antes
    bajó otro par grande antes de pararlo): reclasifica los que falten y lo anota en config.json, lo último.
    Idempotente: si no queda ninguno, no escribe nada."""
    filas = previsiones(raiz, prever, range(n_total), solo_intentados=True)
    sin_prevision, grandes = clasificar_intentados(filas, tope)
    if sin_prevision:
        registro(f"AVISO: {len(sin_prevision)} par(es) ya intentado(s) sin previsión (falta el árbol): "
                 + "; ".join(f"{f['par']} ({f['error']})" for f in sin_prevision[:10]) + ". No se reclasifican.")
    if not grandes:
        registro(f"--aplicar-tope-a-intentados: comprobados {len(filas)} pares ya intentados; ninguno pendiente de "
                 f"reclasificar (tope {tope}).")
        return []
    nuevos = reclasificar_intentados(raiz, tope, grandes, registro)
    ruta = Path(raiz) / "config.json"
    cfg = leer_json(ruta)
    ag = cfg.setdefault("parametros_agregados", {}).setdefault("max_archivos_par", {"valor": tope})
    ag.setdefault("aplicado_a_intentados", []).append({"fecha": ahora(), "commit": info_codigo()["commit"],
                                                       "pares": nuevos})
    ag["reclasificados"] = lista_reclasificados(raiz, n_total)
    escribir_json(ruta, cfg)
    registro(f"--aplicar-tope-a-intentados: {len(nuevos)} par(es) reclasificado(s) demasiados_archivos; anotado en "
             f"config.json (parametros_agregados.max_archivos_par).")
    return nuevos


# ================================================================================
# descarga de un bloque (integracion/descarga.py)
# ================================================================================
def descargar_bloque(raiz, k, op, control, crear_descargador, registro, medidor=None):
    """Baja los pares del bloque, uno a uno (ejecutar_descarga de la descarga ligera), mirando PARAR y --max-pares
    entre par y par. Cada par se intenta una vez: los incompletos, con error, `demasiados_archivos` (más archivos
    previstos que max_archivos_par, no se bajan) o `tiempo_agotado` (más de --max-seg-par) quedan así en el bloque.
    Durante el par, PARAR y el tope de tiempo se miran antes de cada petición (descarga.Vigilante).

    :param medidor: joan_ligero.MedidorHttp o None (peticiones HTTP reales, en descarga/http.json).
    :return: "hecho", "parar", "max_pares" o "espacio"."""
    from integracion import descarga
    bloque = carpeta_bloque(raiz, k)
    pares = leer_csv(bloque / "pares.csv")
    ruta_t = bloque / "descarga" / "tiempos_descarga.csv"
    intentados = {r["par"] for r in leer_csv(ruta_t)}
    pendientes = [q for q in pares if q["par"] not in intentados]
    if not pendientes:
        return "hecho"
    log_bloque = open(bloque / "registro.txt", "a", encoding="utf-8")
    foto_http = medidor.foto() if medidor is not None else None

    def registro_bloque(texto):
        log_bloque.write(str(texto) + "\n")
        log_bloque.flush()

    try:
        desc = crear_descargador(bloque, registro_bloque)
        desc.max_archivos = getattr(op, "max_archivos_par", None) or None
        registro(f"  Descarga: {len(pendientes)} de {len(pares)} pares pendientes")
        for q in pendientes:
            if control.parar():
                return "parar"
            if op.max_pares is not None and control.pares >= op.max_pares:
                return "max_pares"
            desc.vigilante = descarga.Vigilante(getattr(op, "max_seg_par", None), control.ruta_parar,
                                                getattr(op, "reloj", None) or time.monotonic)
            try:
                resumen = descarga.ejecutar_descarga(desc, [q], registro=registro_bloque)
            finally:
                desc.vigilante = None
            if resumen.get("parado_por_espacio"):
                registro(f"  PARADO POR ESPACIO en {q['par']}: {resumen['parado_por_espacio']}")
                return "espacio"
            if resumen.get("parado_por") == "PARAR":
                registro(f"  PARAR a mitad de {q['par']}: ese par no se apunta y se repetirá al reanudar.")
                return "parar"
            control.pares += 1
            fila = {r["par"]: r for r in leer_csv(ruta_t)}.get(q["par"], {})
            extra = ""
            if fila.get("estado_descarga") in descarga.ESTADOS_SIN_BAJAR:
                extra = f" — {fila.get('estado_descarga').upper()}: {fila.get('error')}"
            registro(f"    {q['par']} {q['repo']}: Joan {fila.get('estado_joan')}, agente {fila.get('estado_agente')}, "
                     f"descarga {fila.get('estado_descarga')} ({(ent(fila.get('bytes_joan')) or 0) / 1e6:.1f} + "
                     f"{(ent(fila.get('bytes_agente')) or 0) / 1e6:.1f} MB; {fila.get('archivos_previstos') or '?'} "
                     f"archivos previstos; {fila.get('peticiones') or 0} peticiones){extra}")
            escribir_json(bloque / "descarga" / "descarga.json", resumen)
            if op.pausa_seg:
                time.sleep(op.pausa_seg)
        return "hecho"
    finally:
        log_bloque.close()
        if foto_http is not None:
            anotar_http(bloque / "descarga" / "http.json", medidor.resumen_desde(foto_http))


def anotar_http(ruta, nuevo):
    """Suma las peticiones HTTP de esta ejecución a las de las anteriores (http.json de la descarga de un bloque)."""
    previo = leer_json(ruta, {}) or {}
    escribir_json(ruta, {"http_api": int(previo.get("http_api") or 0) + nuevo["http_api"],
                         "http_otras": int(previo.get("http_otras") or 0) + nuevo["http_otras"],
                         "http_api_max_5min": max(int(previo.get("http_api_max_5min") or 0),
                                                  nuevo["http_api_max_5min"]),
                         "http_medido": bool(previo.get("http_medido", True)) and nuevo["http_medido"]})


def contar(filas, clave):
    out = {}
    for r in filas:
        out[r.get(clave) or ""] = out.get(r.get(clave) or "", 0) + 1
    return dict(sorted(out.items()))


def resumen_descarga(bloque):
    """Recuentos de la descarga de un bloque (tiempos_descarga.csv y http.json): para HECHO.json y para `estado`.
    `peticiones` (las del limitador, par a par) es None si el bloque se bajó antes de que existiera la columna."""
    bloque = Path(bloque)
    td = leer_csv(bloque / "descarga" / "tiempos_descarga.csv")
    seg_desc = sum(float(r.get("seg_joan") or 0) + float(r.get("seg_agente") or 0) for r in td)
    con_peticiones = [r for r in td if (r.get("peticiones") or "") != ""]
    return {"pares": len(td), "estados_descarga": contar(td, "estado_descarga"),
            "estados_joan": contar(td, "estado_joan"), "estados_agente": contar(td, "estado_agente"),
            "bytes_bajados": sum((ent(r.get("bytes_joan")) or 0) + (ent(r.get("bytes_agente")) or 0) for r in td),
            "segundos": round(seg_desc, 1),
            "peticiones": sum(ent(r.get("peticiones")) or 0 for r in con_peticiones) if con_peticiones else None,
            "segundos_con_peticiones": round(sum(float(r.get("seg_joan") or 0) + float(r.get("seg_agente") or 0)
                                                 for r in con_peticiones), 1),
            "http": leer_json(bloque / "descarga" / "http.json")}


def cerrar_bloque(raiz, k, op, ejecucion, hf_cache):
    """HECHO.json del bloque (recuentos, duraciones, bytes) y avance.json."""
    bloque = carpeta_bloque(raiz, k)
    f01 = leer_json(bloque / "fase01.json", {}) or {}
    desc = resumen_descarga(bloque)
    hecho = {**f01,
             "descarga": desc,
             "segundos_total": round(float(f01.get("segundos_fase01") or 0) + desc["segundos"], 1),
             "bytes_bloque": comun.tamano(bloque)[0],
             "bytes_hf_cache": comun.tamano(hf_cache)[0] if hf_cache else 0,
             "ejecucion": ejecucion, "hecho": ahora()}
    escribir_json(bloque / "HECHO.json", hecho)
    return hecho


# ================================================================================
# procesar
# ================================================================================
def procesar(raiz, op, J, crear_descargador, hf_cache=None, registro=print, prever=None):
    """El bucle de bloques, siempre en orden. Devuelve (código, motivo de la parada).

    :param prever: prever(carpeta del bloque, par) -> plan, sin red; por defecto con los árboles guardados
        (descarga.prevision_guardada). Solo se usa para añadir max_archivos_par a un config.json que no lo tiene."""
    raiz = Path(raiz)
    info = leer_info_orden(raiz)
    metodo = {k: getattr(op, k, None) for k in METODO if k != "semilla"}
    metodo = resolver_metodo(raiz, metodo, info["semilla"])
    for k in METODO:
        setattr(op, k, metodo[k])
    total, tam = info["n"], op.tamano_bloque

    aplicar = bool(getattr(op, "aplicar_tope_a_intentados", False))
    comprobado = []

    def comprobar_nuevos(claves):
        agregados = {}
        if "max_archivos_par" in claves:
            agregados.update(comprobar_max_archivos(raiz, metodo["max_archivos_par"],
                                                    prever or prevision_por_defecto(op), n_bloques(total, tam),
                                                    registro, aplicar=aplicar))
            comprobado.append(True)
        return agregados
    fijar_config(raiz, metodo, comprobar_nuevos)
    if aplicar and not comprobado:
        aplicar_tope_a_intentados(raiz, metodo["max_archivos_par"], prever or prevision_por_defecto(op),
                                  n_bloques(total, tam), registro)
    control = Control(raiz)
    if control.parar():
        control.ruta_parar.unlink()
        registro("(Había un PARAR de la ejecución anterior: se quita.)")
    ejecucion = {"hilos": op.hilos, "pausa_seg": op.pausa_seg, "max_peticiones_min": op.max_peticiones_min,
                 "max_seg_par": getattr(op, "max_seg_par", None),
                 "min_libre_gb": op.min_libre_gb, "nice": getattr(op, "nice", None), "maquina": comun.maquina(),
                 "inicio": ahora(), **info_codigo()}
    registro(f"Procesar: {total} datasets en {n_bloques(total, tam)} bloques de {tam}; prefijo alcanzado "
             f"{prefijo_alcanzado(raiz, total, tam)}; {op.hilos} hilo(s), pausa {op.pausa_seg:g} s, como mucho "
             f"{op.max_peticiones_min:g} peticiones/min, mínimo libre {op.min_libre_gb:g} GB; como mucho "
             f"{op.max_archivos_par or 'sin tope de'} archivos y "
             f"{(str(int(op.max_seg_par)) + ' s') if getattr(op, 'max_seg_par', None) else 'sin tope de tiempo'} "
             f"por par.")
    hechos_ahora, codigo, motivo = 0, OK, "lista completa"
    for k in range(n_bloques(total, tam)):
        ini, fin = rango_bloque(k, tam, total)
        bloque = carpeta_bloque(raiz, k)
        if (bloque / "HECHO.json").exists():
            continue
        if op.hasta and ini > op.hasta:
            motivo = f"prefijo {ini - 1} >= --hasta {op.hasta}"
            break
        if op.max_bloques is not None and hechos_ahora >= op.max_bloques:
            motivo = f"--max-bloques {op.max_bloques}"
            break
        if op.max_pares is not None and control.pares >= op.max_pares:
            motivo = f"--max-pares {op.max_pares}"
            break
        if control.parar():
            motivo = "PARAR"
            break
        libre = comun.libre_gb(raiz)
        if libre < op.min_libre_gb:
            codigo, motivo = ESPACIO, f"quedan {libre:.1f} GB libres (mínimo {op.min_libre_gb:g})"
            break
        registro(f"== Bloque {k} (posiciones {ini}-{fin}) {ahora()}")
        if not (bloque / "fase01.json").exists():
            if fase_0_1(J, raiz, k, filas_orden(raiz, info, ini, fin), op, control, registro) is None:
                motivo = "PARAR"
                break
        r = descargar_bloque(raiz, k, op, control, crear_descargador, registro, getattr(J, "medidor", None))
        if r == "espacio":
            codigo, motivo = ESPACIO, "espacio en disco (--min-libre-gb)"
            break
        if r == "parar":
            motivo = "PARAR"
            break
        if r == "max_pares":
            motivo = f"--max-pares {op.max_pares}"
            break
        h = cerrar_bloque(raiz, k, op, ejecucion, hf_cache)
        hechos_ahora += 1
        registro(f"  Bloque {k} HECHO en {h['segundos_total']:.0f} s; prefijo alcanzado {fin}.")
        escribir_json(raiz / "avance.json", {"prefijo": prefijo_alcanzado(raiz, total, tam), "total": total,
                                             "ultimo_bloque": k, "actualizado": ahora()})
    if control.parar():
        control.ruta_parar.unlink(missing_ok=True)
    pref = prefijo_alcanzado(raiz, total, tam)
    escribir_json(raiz / "avance.json", {"prefijo": pref, "total": total, "parada": motivo, "actualizado": ahora()})
    registro(f"Parada: {motivo}. Prefijo alcanzado: {pref} de {total}.")
    return codigo, motivo


# ================================================================================
# estado
# ================================================================================
def codigo_joan(commits):
    """{commit: árbol de git de src/ y config/ (el código de Joan) en ese commit}, o None si no se puede saber."""
    out = {}
    for c in commits:
        try:
            r = [subprocess.run(["git", "-C", str(rutas.RAIZ_REPO), "rev-parse", f"{c}:{d}"], capture_output=True,
                                text=True, timeout=20) for d in ("src", "config")]
            out[c] = "|".join(x.stdout.strip() for x in r) if all(x.returncode == 0 for x in r) else None
        except Exception:
            out[c] = None
    return out


def _media(bloques, clave_seg="segundos_total", clave_n="n_datasets"):
    seg = sum(float(b.get(clave_seg) or 0) for b in bloques)
    n = sum(int(b.get(clave_n) or 0) for b in bloques)
    return (seg / n) if n else None


def calcular_estado(raiz, objetivos=(20000, 100000), medir=False):
    raiz = Path(raiz)
    info = leer_info_orden(raiz, comprobar=False)
    cfg = leer_json(raiz / "config.json", {}) or {}
    total = info["n"]
    tam = cfg.get("tamano_bloque") or POR_DEFECTO["tamano_bloque"]
    hechos, solo_f01, en_curso = [], [], None
    for k in range(n_bloques(total, tam)):
        b = carpeta_bloque(raiz, k)
        if not b.exists():
            break
        h = leer_json(b / "HECHO.json")
        if h is not None:
            hechos.append(h)
            continue
        f = leer_json(b / "fase01.json")
        if f is not None:
            solo_f01.append({**f, "descarga": resumen_descarga(b)})
            continue
        t = [r for r in leer_csv(b / "tiempos_fase01.csv") if r["fase"] == "elegibilidad"]
        en_curso = {"bloque": k, "datasets_fase0": len({r["posicion"] for r in t}), "filas": t}
        break
    pref = prefijo_alcanzado(raiz, total, tam)
    todos = hechos + solo_f01

    def suma(clave, bloques=todos):
        return sum(int(b.get(clave) or 0) for b in bloques)

    def suma_desc(sub, clave, bloques=todos):
        return sum(int((b.get("descarga") or {}).get(sub, {}).get(clave) or 0) for b in bloques)

    e = {"raiz": str(raiz), "fecha_lista": info.get("fecha_lista"), "semilla": info.get("semilla"),
         "prueba": info.get("prueba", False), "total": total, "tamano_bloque": tam, "prefijo": pref,
         "bloques_hechos": len(hechos), "bloques_con_fase01_sin_descarga_completa": [b["bloque"] for b in solo_f01],
         "bloque_en_curso": {k: v for k, v in (en_curso or {}).items() if k != "filas"} or None,
         "datasets_clasificados": suma("n_datasets"), "elegibles": suma("elegibles"),
         "elegibles_umbral_base": suma("elegibles_umbral_base"), "pares": suma("pares"),
         "pares_intentados": sum(int((b.get("descarga") or {}).get("pares") or 0) for b in todos),
         "pares_descargados": suma_desc("estados_descarga", "completa"),
         "pares_incompletos": suma_desc("estados_descarga", "incompleta"),
         "pares_error_descarga": suma_desc("estados_descarga", "error") + suma_desc("estados_descarga", "ruta_larga"),
         "too_large": suma_desc("estados_joan", "too_large"),
         "demasiados_archivos": suma_desc("estados_descarga", "demasiados_archivos"),
         "tiempo_agotado": suma_desc("estados_descarga", "tiempo_agotado"),
         "errores_fase0": suma("errores_fase0"), "access_restricted": suma("access_restricted"),
         "fallos_fase1": suma("fallos_fase1"),
         "sin_fila": sum(len(b.get("sin_fila") or []) for b in todos),
         "en_marcha": leer_json(raiz / "EN_CURSO.lock"), "parar_pedido": (raiz / "PARAR").exists(),
         "commits": sorted({(b.get("ejecucion") or {}).get("commit", "") for b in hechos} - {""}),
         "max_archivos_par": cfg.get("max_archivos_par"),
         "max_archivos_par_agregado": (cfg.get("parametros_agregados") or {}).get("max_archivos_par")}
    e["reclasificados"] = len((e["max_archivos_par_agregado"] or {}).get("reclasificados") or [])
    e["codigo_joan_por_commit"] = codigo_joan(e["commits"]) if len(e["commits"]) > 1 else {}
    from integracion import fallos
    rotas = {}
    for k in range(len(hechos) + len(solo_f01) + (1 if en_curso else 0)):
        n_rotas = len(fallos.leer_failures(carpeta_bloque(raiz, k) / "failures.csv")[2])
        if n_rotas:
            rotas[k] = n_rotas
    e["failures_filas_rotas"] = rotas

    # peticiones: las del limitador (llamadas, cada intento) por fase, y las HTTP reales a la API (si se midieron)
    seg01 = sum(float(b.get("segundos_fase01") or 0) for b in todos)
    con_pet = [b["descarga"] for b in todos if (b.get("descarga") or {}).get("peticiones") is not None]
    pet_d = sum(int(d["peticiones"]) for d in con_pet)
    seg_d = sum(float(d.get("segundos_con_peticiones") or 0) for d in con_pet)
    maximos = [int(b.get("http_api_max_5min") or 0) for b in todos if b.get("http_medido")] + \
        [int(((b.get("descarga") or {}).get("http") or {}).get("http_api_max_5min") or 0) for b in todos
         if ((b.get("descarga") or {}).get("http") or {}).get("http_medido")]
    e["peticiones"] = {
        "fase01_por_min": round(suma("peticiones_joan") / seg01 * 60, 1) if seg01 else None,
        "descarga_por_min": round(pet_d / seg_d * 60, 1) if seg_d else None,
        "total_por_min": round((suma("peticiones_joan") + pet_d) / (seg01 + seg_d) * 60, 1) if seg01 + seg_d else None,
        "bloques_sin_peticiones_de_descarga": [b["bloque"] for b in todos
                                               if (b.get("descarga") or {}).get("peticiones") is None
                                               and (b.get("descarga") or {}).get("pares")],
        "http_api_max_5min": max(maximos) if maximos else None}
    usados = (hechos[-1].get("bytes_hf_cache") or 0) + sum(int(b.get("bytes_bloque") or 0) for b in hechos) \
        if hechos else 0
    if medir:
        usados = comun.tamano(raiz)[0]
    e["gb_usados"] = round(usados / 1024 ** 3, 2)
    e["gb_usados_medido"] = medir
    e["gb_libres"] = round(comun.libre_gb(raiz), 1)
    min_libre = (hechos[-1].get("ejecucion") or {}).get("min_libre_gb", 50) if hechos else 50
    e["min_libre_gb"] = min_libre

    # ritmo real: desde el primer bloque terminado; sin ninguno, con el bloque en curso (solo Fase 0)
    ritmo = {"global_s_por_dataset": _media(hechos), "recientes_s_por_dataset": _media(hechos[-10:]),
             "fase01_s_por_dataset": _media(todos, "segundos_fase01"),
             "peticiones_por_minuto": (round(suma("peticiones_joan") / sum(float(b.get("segundos_fase01") or 0)
                                                                          for b in todos) * 60, 1)
                                       if todos and sum(float(b.get("segundos_fase01") or 0) for b in todos) else None),
             "fuente": "bloques terminados" if hechos else None}
    if not hechos and solo_f01:
        ritmo["fuente"] = "Fase 0/1 del primer bloque, aún sin su descarga: se quedará corto"
    elif not hechos and en_curso and len(en_curso["filas"]) >= 2:
        fines = sorted(float(r["fin_unix"]) for r in en_curso["filas"])
        ritmo["fase0_en_curso_s_por_dataset"] = (fines[-1] - fines[0]) / (len(fines) - 1)
        ritmo["fuente"] = "bloque en curso (solo Fase 0, sin descargas: se quedará corto)"
    # sin el tiempo de los pares reclasificados (bajados antes del tope; no se repetirá): para la previsión
    seg_recl = {}
    for x in (e["max_archivos_par_agregado"] or {}).get("reclasificados") or []:
        seg_recl[x["bloque"]] = seg_recl.get(x["bloque"], 0.0) + float(x.get("segundos") or 0)
    if seg_recl and hechos:
        def sin_recl(bloques):
            n = sum(int(b.get("n_datasets") or 0) for b in bloques)
            seg = sum(float(b.get("segundos_total") or 0) - seg_recl.get(b.get("bloque"), 0.0) for b in bloques)
            return seg / n if n else None
        ritmo["global_sin_reclasificados_s_por_dataset"] = sin_recl(hechos)
        ritmo["recientes_sin_reclasificados_s_por_dataset"] = sin_recl(hechos[-10:])
    e["ritmo"] = ritmo
    s_ds = ritmo.get("recientes_sin_reclasificados_s_por_dataset") or ritmo["recientes_s_por_dataset"] \
        or ritmo["global_s_por_dataset"] \
        or (ritmo["fase01_s_por_dataset"] if solo_f01 else None) or ritmo.get("fase0_en_curso_s_por_dataset")
    bpd = usados / pref if pref else None
    previsiones = []
    for obj in sorted({min(int(o), total) for o in objetivos if o} | {total}):
        falta = max(0, obj - pref)
        p = {"objetivo": obj, "faltan_datasets": falta,
             "dias": round(falta * s_ds / 86400, 3) if s_ds is not None else None,
             "gb_mas": round(falta * bpd / 1024 ** 3, 1) if bpd is not None else None}
        if p["gb_mas"] is not None:
            p["cabe"] = p["gb_mas"] <= e["gb_libres"] - min_libre
        previsiones.append(p)
    e["previsiones"] = previsiones
    return e


def texto_estado(e):
    L = [f"DESCARGA MASIVA en {e['raiz']}" + ("  [PRUEBA: lista parcial]" if e["prueba"] else ""),
         f"  Lista del {e['fecha_lista']}: {e['total']} datasets; orden con semilla {e['semilla']}; bloques de "
         f"{e['tamano_bloque']}",
         f"  Prefijo alcanzado (procesado, sin huecos): {e['prefijo']} ({e['bloques_hechos']} bloques hechos)"]
    if e["bloques_con_fase01_sin_descarga_completa"]:
        L.append(f"  Bloques con Fase 0/1 y descarga sin terminar: {e['bloques_con_fase01_sin_descarga_completa']}")
    if e["bloque_en_curso"]:
        L.append(f"  Bloque en Fase 0: {e['bloque_en_curso']['bloque']} "
                 f"({e['bloque_en_curso']['datasets_fase0']} datasets clasificados)")
    L += [f"  En marcha: {'sí (pid ' + str(e['en_marcha'].get('pid')) + ', desde ' + str(e['en_marcha'].get('inicio')) + ')' if e['en_marcha'] else 'no'}"
          + ("; PARAR pedido" if e["parar_pedido"] else ""),
          f"  Datasets clasificados: {e['datasets_clasificados']}; elegibles {e['elegibles']} (24 h; con el umbral "
          f"base del código: {e['elegibles_umbral_base']})",
          f"  Pares: {e['pares']}; intentados {e['pares_intentados']}; descargados completos {e['pares_descargados']}; "
          f"incompletos {e['pares_incompletos']}; too_large {e['too_large']}; demasiados_archivos "
          f"{e['demasiados_archivos']} (tope {e['max_archivos_par'] or '—'}"
          + (f"; {e['reclasificados']} reclasificados al aplicar el tope a los ya intentados" if e["reclasificados"]
             else "") + f"); tiempo_agotado {e['tiempo_agotado']}; "
          f"error de descarga {e['pares_error_descarga']}",
          f"  Errores: Fase 0 {e['errores_fase0']}, restringidos {e['access_restricted']}, Fase 1 "
          f"{e['fallos_fase1']}, sin fila {e['sin_fila']}",
          f"  Disco: {e['gb_usados']} GB usados{' (medido)' if e['gb_usados_medido'] else ''}; {e['gb_libres']} GB "
          f"libres (mínimo {e['min_libre_gb']})"]
    r = e["ritmo"]

    def s(x):
        return f"{x:.2f} s/dataset" if x is not None else "—"
    L.append(f"  Ritmo ({r['fuente'] or 'aún sin datos'}): global {s(r['global_s_por_dataset'])}, últimos 10 bloques "
             f"{s(r['recientes_s_por_dataset'])}, Fase 0/1 {s(r['fase01_s_por_dataset'])}, "
             f"{r['peticiones_por_minuto'] or '—'} peticiones/min"
             + (f"; bloque en curso {s(r['fase0_en_curso_s_por_dataset'])}" if "fase0_en_curso_s_por_dataset" in r
                else ""))
    if "recientes_sin_reclasificados_s_por_dataset" in r:
        L.append(f"  Ritmo sin los pares reclasificados (su tiempo no se repetirá; es el que usa la previsión): global "
                 f"{s(r['global_sin_reclasificados_s_por_dataset'])}, últimos 10 bloques "
                 f"{s(r['recientes_sin_reclasificados_s_por_dataset'])}")
    pe = e["peticiones"]

    def pm(x):
        return f"{x:g}/min" if x is not None else "—"
    L.append(f"  Peticiones del limitador: Fase 0/1 {pm(pe['fase01_por_min'])}, descarga {pm(pe['descarga_por_min'])}, "
             f"total {pm(pe['total_por_min'])}"
             + (f" (sin contar la descarga de los bloques {pe['bloques_sin_peticiones_de_descarga']}, anteriores "
                f"al recuento)" if pe["bloques_sin_peticiones_de_descarga"] else ""))
    if pe["http_api_max_5min"] is not None:
        aviso = "  ¡MÁS DE 1000! Baja --max-peticiones-min" if pe["http_api_max_5min"] > 1000 else ""
        L.append(f"  Peticiones HTTP a la API de Hugging Face: como mucho {pe['http_api_max_5min']} en una ventana de "
                 f"5 min (cuota: 1000){aviso}")
    if e["failures_filas_rotas"]:
        L.append(f"  AVISO: failures.csv con filas rotas (se descartan en la muestra): "
                 + ", ".join(f"bloque {k}: {n}" for k, n in e["failures_filas_rotas"].items()))
    for p in e["previsiones"]:
        dias = (f"{p['dias']:.1f} días ({p['dias'] * 24:.1f} h)" if p["dias"] is not None else "—")
        gb = f"+{p['gb_mas']} GB" if p["gb_mas"] is not None else "—"
        cabe = "" if "cabe" not in p else ("" if p["cabe"] else "  ¡NO CABE con el espacio libre actual!")
        L.append(f"  Para llegar a {p['objetivo']}: faltan {p['faltan_datasets']} datasets, {dias}, {gb}{cabe}")
    if len(e["commits"]) > 1:
        arboles = set(e["codigo_joan_por_commit"].values())
        if len(arboles) == 1 and None not in arboles:
            L.append(f"  Bloques hechos con commits distintos ({', '.join(c[:9] for c in e['commits'])}), pero con el "
                     f"mismo código de Joan (src/ y config/): solo cambió mlevol/.")
        else:
            L.append(f"  AVISO: hay bloques hechos con commits distintos: {', '.join(c[:9] for c in e['commits'])}"
                     + (" y el código de Joan (src/ o config/) no es el mismo" if len(arboles) > 1 else
                        " (no se pudo comparar el código de Joan: ¿falta algún commit en este clon?)"))
    return "\n".join(L)


# ================================================================================
# comprobar
# ================================================================================
PAQUETES = {"huggingface_hub": "huggingface_hub", "PyYAML": "yaml", "pycountry": "pycountry",
            "tenacity": "tenacity", "certifi": "certifi", "tqdm": "tqdm", "httpx": "httpx"}


def version_fijada_hf():
    import re
    ruta = rutas.MLEVOL / "requirements-descarga.txt"
    m = re.search(r"(?im)^huggingface[_-]hub==([^\s#]+)", ruta.read_text(encoding="utf-8")) if ruta.exists() else None
    return m.group(1) if m else None


RELLENOS_TOKEN = ("sin_conexion",)        # el HF_TOKEN de relleno de entorno_mlevol.sh (servidor de GPU)


def problema_conexion():
    """Texto si el entorno impide conectarse a Hugging Face (p. ej. tras `source entorno_mlevol.sh` en el servidor de
    GPU, que trabaja sin conexión); None si no. Las variables del entorno ganan al .env."""
    if os.environ.get("HF_HUB_OFFLINE", "").strip().lower() in ("1", "true", "yes", "on"):
        return ("HF_HUB_OFFLINE está activo en este entorno (¿se cargó entorno_mlevol.sh?). Abre una sesión nueva sin "
                "él o haz `unset HF_HUB_OFFLINE`.")
    if os.environ.get("HF_TOKEN") in RELLENOS_TOKEN:
        return ("HF_TOKEN es el de relleno del trabajo sin conexión (¿se cargó entorno_mlevol.sh?). Haz `unset "
                "HF_TOKEN` para que se lea el de mlevol/.env.")
    return None


def comprobar(raiz, registro=print):
    """`masiva comprobar`: lo que hace falta en la máquina, sin conectarse. Devuelve el código (0 si todo bien)."""
    import importlib.metadata as md
    import importlib.util
    errores, avisos = [], []

    def ok(texto):
        registro(f"  OK     {texto}")

    def mal(texto):
        errores.append(texto)
        registro(f"  ERROR  {texto}")

    def aviso(texto):
        avisos.append(texto)
        registro(f"  AVISO  {texto}")

    registro("Comprobando esta máquina para la descarga masiva (no se conecta a nada)")
    v = sys.version_info
    (ok if v >= (3, 11) else mal)(f"Python {v.major}.{v.minor}" + ("" if v >= (3, 11) else
                                  ": hace falta 3.11 o más (Joan usa tomllib)"))
    if sys.prefix == getattr(sys, "base_prefix", sys.prefix):
        aviso("no se está usando un venv: crea uno (mlevol/docs/descarga_masiva.md, «Preparar el servidor de "
              "descarga»: python3 -m venv --without-pip y get-pip.py)")
    else:
        ok("dentro de un venv")
    if importlib.util.find_spec("pip") is None:
        aviso("este Python no tiene pip: si el venv se creó con --without-pip, instala pip con get-pip.py "
              "(descarga_masiva.md) antes de pip install -r mlevol/requirements-descarga.txt")
    else:
        ok("pip disponible")
    for dist, modulo in PAQUETES.items():
        try:
            version = md.version(dist)
            if importlib.util.find_spec(modulo) is None:
                raise md.PackageNotFoundError(dist)
            ok(f"{dist} {version}")
        except md.PackageNotFoundError:
            mal(f"falta {dist}: python -m pip install -r mlevol/requirements-descarga.txt")
    fijada = version_fijada_hf()
    try:
        hf = md.version("huggingface_hub")
        if fijada and hf != fijada:
            mal(f"huggingface_hub {hf}, pero requirements-descarga.txt fija {fijada} (la caché la lee después el "
                f"venv completo): python -m pip install huggingface_hub=={fijada}")
    except md.PackageNotFoundError:
        pass
    git = shutil.which("git")
    if git:
        try:
            ok(subprocess.run([git, "--version"], capture_output=True, text=True, timeout=20).stdout.strip())
        except Exception as e:
            mal(f"git no responde: {e}")
    else:
        mal("falta git: la Fase 0 de Joan clona sin contenido cada candidato (sin git, ningún dataset es elegible)")
    from integracion import joan_ligero
    if problema_conexion():
        mal(problema_conexion())
    (ok if joan_ligero.cargar_token() else mal)(
        "HF_TOKEN encontrado (no se muestra)" if joan_ligero.cargar_token() else
        "no hay HF_TOKEN: crea mlevol/.env con HF_TOKEN=… (o en la raíz del repositorio)")
    try:
        J = joan_ligero.cargar(ficticio=True)
        ok(f"carga ligera de Joan: {Path(J.es.__file__).name}, {Path(J.ve.__file__).name} sin numpy, pandas ni "
           f"scipy")
    except SystemExit as e:
        mal(f"carga ligera de Joan: {e}")
    if raiz:
        raiz = Path(raiz)
        try:
            raiz.mkdir(parents=True, exist_ok=True)
            prueba = raiz / ".prueba_escritura"
            prueba.write_text("x", encoding="utf-8")
            enlace = raiz / ".prueba_enlace"
            enlace.unlink(missing_ok=True)
            try:
                os.link(prueba, enlace)
                ok("enlaces duros en la raíz (la muestra no ocupa más)")
            except OSError:
                aviso("no se pueden crear enlaces duros en la raíz: `muestra` copiará los archivos (ocupará el doble)")
            enlace.unlink(missing_ok=True)
            prueba.unlink(missing_ok=True)
            ok(f"se puede escribir en la raíz; {comun.libre_gb(raiz):.1f} GB libres")
        except OSError as e:
            mal(f"no se puede escribir en la raíz: {e}")
    registro(f"{len(errores)} error(es), {len(avisos)} aviso(s).")
    return FALLO if errores else OK


# ================================================================================
# preparación real (Joan ligero, umbral, limitador, árboles) y CLI
# ================================================================================
def guardar_arboles_fase1(J):
    """version_extractor.list_repo_tree (la mida de cada versión, Fase 1) guarda cada árbol en el formato de la
    descarga (<bloque>/descarga/joan_arboles/): así la descarga no vuelve a pedirlo."""
    from integracion.descarga import entradas_de_arbol
    original = J.ve.list_repo_tree

    def listar_arbol(*a, **k):
        entradas = list(original(*a, **k))
        carpeta = getattr(J, "carpeta_arboles", None)
        repo, rev = k.get("repo_id") or (a[0] if a else None), k.get("revision")
        if carpeta is not None and repo and rev:
            destino = Path(carpeta) / comun.nombre_repo(repo) / f"{rev}.json"
            if not destino.exists():
                destino.parent.mkdir(parents=True, exist_ok=True)
                tmp = destino.with_name(destino.name + ".tmp")
                tmp.write_text(json.dumps(entradas_de_arbol(entradas), ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, destino)
        return entradas

    J.ve.list_repo_tree = listar_arbol


def preparar_joan(op):
    """Carga ligera de Joan con el umbral de horas, los formatos y el limitador de peticiones: el mismo para todas
    las llamadas a Hugging Face de Joan (errors.with_retry) y del agente y la descarga (agente.hf.cliente._hf), cada
    intento. Además: failures.csv con cerrojo (los hilos de Joan no se pisan) y el medidor de peticiones HTTP."""
    from integracion import joan, joan_ligero
    J = joan_ligero.cargar()
    J.es.use_formats(tuple(op.formatos))
    J.registro = joan.Registro()
    J.umbral_base = joan.aplicar_umbral(J.es, op.horas, J.registro)
    J.limitador = joan_ligero.Limitador(op.max_peticiones_min)
    joan_ligero.limitar_peticiones(J.errors, J.limitador)
    joan_ligero.serializar_fallos(J.errors)
    J.mla_limitada = joan_ligero.limitar_agente(J.limitador)
    J.medidor = joan_ligero.MedidorHttp()
    joan_ligero.medir_http(J.medidor)
    guardar_arboles_fase1(J)
    return J


def crear_descargador_real(op, limitador, mla_limitada=None):
    """El Descargador de cada bloque. El limitador NO envuelve d._hf: d._hf llama a agente.hf.cliente._hf, que ya
    pasa por él (joan_ligero.limitar_agente); envolverlo contaría dos veces. El Vigilante del par en curso se mira
    también dentro del agente (mla_limitada.antes)."""
    def crear(bloque, registro):
        from integracion import descarga
        d = descarga.Descargador(bloque, tuple(op.formatos), op.max_dataset_mb, op.incluir_grandes, op.min_libre_gb,
                                 registro=registro, max_archivos=getattr(op, "max_archivos_par", None) or None)
        if limitador is not None:
            d.contar_peticiones = lambda: limitador.contador
        if mla_limitada is not None:
            mla_limitada.antes = d.vigilar
        return d
    return crear


def ajustar_nice(objetivo):
    if objetivo is None or not hasattr(os, "nice"):
        return
    actual = os.nice(0)
    if actual < objetivo:
        os.nice(objetivo - actual)


def preparar_proceso(raiz):
    """Entorno de un proceso que se conecta: caché de HF compartida y temporales dentro de la raíz. Antes de
    importar huggingface_hub (lo importa la carga ligera)."""
    raiz.mkdir(parents=True, exist_ok=True)
    hf_cache = comun.preparar_entorno(raiz, raiz / "hf_cache", sin_conexion=False, bajo_consumo=True)
    tmp = raiz / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(tmp)
    tempfile.tempdir = str(tmp)
    return hf_cache


def argumentos(argv=None):
    p = argparse.ArgumentParser(prog="python -m mlevol masiva",
                                description="Descarga masiva incremental y reanudable (mlevol/docs/descarga_masiva.md).")
    sub = p.add_subparsers(dest="orden", required=True)
    raiz_defecto = os.environ.get("CARPETA_MASIVA") or None

    def con_raiz(sp):
        sp.add_argument("--raiz", default=raiz_defecto, required=raiz_defecto is None,
                        help="carpeta de la descarga masiva (por defecto, la variable CARPETA_MASIVA)")
        return sp

    c = con_raiz(sub.add_parser("comprobar", help="comprobar esta máquina (sin conectarse)"))
    c.set_defaults()
    li = con_raiz(sub.add_parser("listar", help="listar una vez todos los datasets y fijar el orden aleatorio"))
    li.add_argument("--semilla", type=int, required=True)
    li.add_argument("--max-listado", type=int, default=None,
                    help="SOLO PRUEBAS: parar tras N datasets (la lista queda marcada como prueba y no es aleatoria)")
    li.add_argument("--pausa-pagina-seg", type=float, default=0.5, help="pausa cada 1000 datasets listados")
    li.add_argument("--intentos", type=int, default=3, help="intentos del listado entero si falla")
    pr = con_raiz(sub.add_parser("procesar", help="procesar bloques en orden (se reanuda solo)"))
    g = pr.add_argument_group("método (se fijan en config.json la primera vez; después no pueden cambiar)")
    g.add_argument("--tamano-bloque", type=int, default=None, help="datasets por bloque (1000)")
    g.add_argument("--horas", type=float, default=None, help="umbral entre sesiones del criterio B (24)")
    g.add_argument("--max-dataset-mb", type=float, default=None, help="tope de Joan, las dos versiones (500)")
    g.add_argument("--formatos", default=None, help="formatos tabulares (por defecto, config/formats.toml)")
    g.add_argument("--incluir-grandes", action="store_true", default=None,
                   help="bajar lo del agente también en los too_large")
    g.add_argument("--max-archivos-par", type=int, default=None,
                   help="no bajar los pares que pedirían más archivos distintos (Joan + agente, previstos con los "
                        "árboles): quedan demasiados_archivos (5000; 0 = sin tope)")
    e = pr.add_argument_group("ejecución (se pueden cambiar en cada ejecución)")
    e.add_argument("--hilos", type=int, default=2, help="hilos de la Fase 0")
    e.add_argument("--pausa-seg", type=float, default=0.1, help="pausa tras cada dataset (por hilo) y tras cada par")
    e.add_argument("--max-peticiones-min", type=float, default=180.0,
                   help="como mucho estas llamadas por minuto a Hugging Face (todas las de Joan y todas las del "
                        "agente, cada intento); 0 = sin límite")
    e.add_argument("--espera-reintento-seg", type=float, default=600.0,
                   help="espera antes de reintentar, al final de cada bloque, los errores de límite o de red")
    e.add_argument("--max-seg-par", type=float, default=3600.0,
                   help="segundos como mucho por par: si se pasa, el par queda tiempo_agotado y se sigue con el "
                        "siguiente (0 = sin tope)")
    e.add_argument("--min-libre-gb", type=float, default=50.0, help="parar limpiamente si quedan menos GB libres")
    e.add_argument("--nice", type=int, default=10, help="prioridad baja del proceso (Linux)")
    e.add_argument("--hasta", type=int, default=None, help="parar al alcanzar este prefijo (p. ej. 20000)")
    e.add_argument("--max-bloques", type=int, default=None, help="como mucho estos bloques en esta ejecución")
    e.add_argument("--max-pares", type=int, default=None, help="parar tras intentar N pares en esta ejecución")
    e.add_argument("--forzar-cerrojo", action="store_true", help="quitar un EN_CURSO.lock que quedó de un corte")
    e.add_argument("--aplicar-tope-a-intentados", action="store_true",
                   help="aplicar max_archivos_par también a los pares YA intentados (bajados con un código sin el "
                        "tope): los que pasan quedan demasiados_archivos, con su estado original aparte; sus archivos "
                        "no se borran (docs/descarga_masiva.md, 7.2)")
    es_ = con_raiz(sub.add_parser("estado", help="avance, errores, disco y estimación (solo lectura)"))
    es_.add_argument("--objetivos", default="20000,100000", help="prefijos para los que estimar tiempo y disco")
    es_.add_argument("--medir", action="store_true", help="medir el disco recorriendo la carpeta (más lento)")
    es_.add_argument("--json", action="store_true", help="salida en JSON")
    pv = con_raiz(sub.add_parser("prever", help="archivos y bytes que pide cada par, con los árboles guardados "
                                                "(solo lectura, sin red)"))
    pv.add_argument("--bloque", type=int, action="append", default=None,
                    help="bloque (se puede repetir); por defecto, el último con Fase 0/1")
    pv.add_argument("--todos", action="store_true", help="todos los bloques con Fase 0/1")
    pv.add_argument("--solo-grandes", action="store_true", help="solo los pares que pasan del tope")
    pv.add_argument("--json", action="store_true", help="salida en JSON")
    mu = con_raiz(sub.add_parser("muestra", help="carpeta de medición con el prefijo de N datasets"))
    mu.add_argument("-n", type=int, required=True, help="tamaño de la muestra (prefijo del orden)")
    mu.add_argument("--destino", default=None, help="dónde crear m<N>/ (por defecto <raíz>/muestras)")
    return p.parse_args(argv)


def orden_prever(raiz, args, registro=print):
    """`masiva prever`: la previsión de los pares de unos bloques (sin red, con los árboles guardados) y su estado en
    tiempos_descarga.csv. No escribe nada."""
    from integracion import descarga
    info = leer_info_orden(raiz, comprobar=False)
    cfg = leer_json(raiz / "config.json")
    if cfg is None:
        raise ErrorMasiva(FALLO, f"No hay config.json en {raiz}: no se ha procesado nada todavía.")
    tam = cfg["tamano_bloque"]
    con_f01 = [k for k in range(n_bloques(info["n"], tam)) if (carpeta_bloque(raiz, k) / "fase01.json").exists()]
    bloques = con_f01 if args.todos else (args.bloque or con_f01[-1:])
    formatos = cfg.get("formatos") or list(descarga.formatos_de_joan())
    tope = cfg.get("max_archivos_par", POR_DEFECTO["max_archivos_par"])
    filas = previsiones(raiz, descarga.prevision_guardada(formatos, cfg["max_dataset_mb"],
                                                          cfg.get("incluir_grandes", False)), bloques)
    for f in filas:
        f["pasa_del_tope"] = bool(tope) and "error" not in f and f["archivos_total"] > tope
        f["se_reclasificaria"] = f["pasa_del_tope"] and f["estado_descarga"] not in ("", descarga.DEMASIADOS)
    if args.solo_grandes:
        filas = [f for f in filas if f["pasa_del_tope"]]
    if args.json:
        registro(json.dumps({"tope": tope, "bloques": bloques, "pares": filas}, indent=2, ensure_ascii=False))
        return OK
    registro(f"Previsión con los árboles guardados (tope {tope or 'sin tope'} archivos por par"
             + ("" if "max_archivos_par" in cfg else ", el de por defecto: config.json aún no lo tiene") + ")")
    registro(f"  {'par':<12} {'estado Joan':<18} {'Joan':>7} {'MB Joan':>9} {'agente':>7} {'MB ag.':>8} "
             f"{'total':>7}   {'descarga':<20} repo")
    for f in filas:
        if "error" in f:
            registro(f"  {f['par']:<12} {'(sin previsión)':<18} {f['error'][:60]}  {f['estado_descarga'] or '—'}  "
                     f"{f['repo']}")
            continue
        registro(f"  {f['par']:<12} {f['estado_inicial']:<18} {f['archivos_joan']:>7} {f['bytes_joan'] / 1e6:>9.1f} "
                 f"{f['archivos_agente']:>7} {f['bytes_agente'] / 1e6:>8.1f} {f['archivos_total']:>7}"
                 f"{' > ' if f['pasa_del_tope'] else '   '}{(f['estado_descarga'] or 'pendiente'):<20} {f['repo']}")
    registro(f"{len(filas)} pares; {sum(f.get('pasa_del_tope', False) for f in filas)} pasan del tope (>).")
    recl = [f["par"] for f in filas if f.get("se_reclasificaria")]
    if recl:
        registro(f"Ya intentados que pasan del tope (con --aplicar-tope-a-intentados quedarían demasiados_archivos; "
                 f"sin ella, procesar se niega con código 5): {', '.join(recl)}")
    return OK


def main(argv=None):
    """`python -m mlevol masiva …`. El bloqueador ya está instalado (mlevol/__main__.py)."""
    from integracion import bloqueador, joan_ligero
    bloqueador.instalar(permitidos=joan_ligero.PERMITIDOS)
    args = argumentos(argv)
    raiz = Path(args.raiz).resolve()
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        if args.orden == "comprobar":
            return comprobar(raiz)
        if args.orden == "estado":
            e = calcular_estado(raiz, [int(x) for x in args.objetivos.split(",") if x.strip()], args.medir)
            print(json.dumps(e, indent=2, ensure_ascii=False, default=str) if args.json else texto_estado(e))
            return OK
        if args.orden == "prever":
            return orden_prever(raiz, args)
        if args.orden == "muestra":
            from integracion import masiva_muestra
            comun.registrar_salida(raiz / "registro_masiva.txt")
            J = joan_ligero.cargar(ficticio=True)              # solo compute_funnel_stats: no se conecta
            destino = masiva_muestra.armar_muestra(raiz, args.n, args.destino, J.es)
            print(f"Muestra en {destino}. Analízala sin conexión con:\n  python -m mlevol --sin-conexion --salida "
                  f"{destino} --backend ninguno")
            return OK
        if problema_conexion():                            # listar y procesar se conectan
            raise ErrorMasiva(FALLO, problema_conexion())
        hf_cache = preparar_proceso(raiz)
        comun.registrar_salida(raiz / "registro_masiva.txt")
        if args.orden == "listar":
            J = joan_ligero.cargar()
            listar(J.es, raiz, args.semilla, args.max_listado, args.intentos, pausa_pagina=args.pausa_pagina_seg)
            return OK
        # procesar
        from integracion import descarga
        ajustar_nice(args.nice)
        info = leer_info_orden(raiz)
        metodo = resolver_metodo(raiz, {"tamano_bloque": args.tamano_bloque, "horas": args.horas,
                                        "max_dataset_mb": args.max_dataset_mb,
                                        "max_archivos_par": args.max_archivos_par,
                                        "formatos": [x.strip() for x in args.formatos.split(",")]
                                        if args.formatos else None,
                                        "incluir_grandes": args.incluir_grandes}, info["semilla"])
        if metodo["formatos"] is None:
            metodo["formatos"] = list(descarga.formatos_de_joan())
        op = SimpleNamespace(**metodo, hilos=args.hilos, pausa_seg=args.pausa_seg,
                             max_peticiones_min=args.max_peticiones_min,
                             espera_reintento_seg=args.espera_reintento_seg, min_libre_gb=args.min_libre_gb,
                             max_seg_par=args.max_seg_par,
                             aplicar_tope_a_intentados=args.aplicar_tope_a_intentados,
                             nice=args.nice, hasta=args.hasta, max_bloques=args.max_bloques, max_pares=args.max_pares)
        fijar_config(raiz, metodo)                         # antes de cargar nada: si cambia, para ya
        J = preparar_joan(op)
        with Cerrojo(raiz, args.forzar_cerrojo):
            codigo, _ = procesar(raiz, op, J, crear_descargador_real(op, J.limitador, J.mla_limitada), hf_cache)
        _, prohibidos = bloqueador.modulos_cargados(joan_ligero.PERMITIDOS)
        if prohibidos:
            print(f"ERROR: se cargaron módulos prohibidos: {', '.join(prohibidos)}")
            return 4
        return codigo
    except ErrorMasiva as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return e.codigo
    except KeyboardInterrupt:
        print("\nInterrumpido (Ctrl-C). Se puede reanudar con el mismo comando: el bloque a medias se rehace.",
              file=sys.stderr)
        return 130
