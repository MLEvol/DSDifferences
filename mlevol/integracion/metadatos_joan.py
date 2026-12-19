"""
`python -m mlevol metadatos_joan`: los códigos de metadatos y almacenamiento del agente para las parejas que ya comparó
la herramienta de Joan, en el formato que carga su almacén (src/build_warehouse.py --metadata-dir).

Entrada: una o varias carpetas run_<id> de Joan (solo lectura). De cada una se leen
  - comparison_status.csv: TODAS las parejas (dataset_id, version_from, version_to), sea cual sea su estado;
  - change_classification.csv: sus C421/C422, para la regla de derivadas (formato_joan.py).
Salida: <salida>/metadata_<id>/ con change_classification.csv (solo códigos que cuentan y solo CODIGOS_PERMITIDOS) y
change_evidence.csv (la trazabilidad). Además, en <salida>: parejas_marcadas.csv, parejas_no_exportadas.csv,
resumen_<id>.json y los registros.

No cambia ninguna regla. Se reutiliza:
  - descarga.Descargador.parte_agente (árbol, metadatos, historial, primeras líneas de los CSV y columnas de un archivo
    por patrón), SIN la parte de Joan: las tablas ya las comparó Joan y aquí no se baja ninguna;
  - agente.pipeline.analizar(…, "ninguno", …): las mismas reglas que `python -m mlevol` sin modelo;
  - formato_joan.filas_mlevol / filas_evidencia: los códigos que cuentan y la regla de derivadas con C421/C422.

Dos cosas que las reglas leerían y aquí se saltan (sustituciones en memoria, clase Sustitutos; las reglas siguen por
caminos que ya tienen) y que dejan la pareja en parejas_marcadas.csv:
  - filas_sin_comprobar: la regla de fragmentación quiso leer tablas enteras para ver si un archivo repite filas de
    otro. Sigue como con los archivos de más de MAX_MB_FILAS ("filas repetidas sin comprobar"): puede sobrar o faltar un
    C710 o un C610. `--comprobar-filas` rehace solo esas parejas bajando las tablas.
  - demasiados_archivos: habría que leer las columnas de más de --max-lecturas-par archivos. Se salta la regla de
    fragmentación entera (como cuando falla) y se aplican las demás con el árbol y los metadatos: puede faltar un C710 y
    puede sobrar un C100 que solo venga de lo declarado en la tarjeta (columna c100_solo_declarado).

Una pareja con algún metadato o historial que no se pudo bajar NO se exporta (un README que falta parecería eliminado):
queda en parejas_no_exportadas.csv y se reintenta al relanzar.
"""
import argparse
import csv
import glob
import hashlib
import json
import logging
import os
import re
import shutil
import signal
import sys
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from integracion import comun, descarga, formato_joan, joan_ligero, masiva, rutas

# Los de las perspectivas "Related Information" y "Storage" de warehouse/seeds/taxonomy.csv de Joan (a4ba355): los únicos
# que acepta _check_metadata de su build_warehouse.py.
CODIGOS_PERMITIDOS = ("C000", "C100", "C610", "C621", "C622", "C710", "C720")
CLAVE = ("dataset_id", "version_from", "version_to")
MAX_HILOS = 4
TIMEOUT_HTTP = 60.0             # el cliente de huggingface_hub no tiene: una conexión colgada pararía un hilo para siempre
OK, INCOMPLETA, ERROR = "ok", "incompleta", "error"
FILAS, TOPE = "filas_sin_comprobar", "demasiados_archivos"
CAMPOS_ESTADO = ["par", *CLAVE, "run", "estado", "n_lecturas", TOPE, FILAS, "mb_filas", "columnas_sin_leer",
                 "segundos", "peticiones", "fecha", "error"]
CAMPOS_MARCADAS = ["run", *CLAVE, "estado_joan", "motivo", "n_lecturas", "mb_por_bajar", "codigos",
                   "c100_solo_declarado"]
CAMPOS_NO_EXPORTADAS = ["run", *CLAVE, "estado_joan", "estado", "error"]


class ErrorUso(Exception):
    """Argumentos o carpetas que no valen (código de salida 2)."""


# ================================================================================
# entrada: las carpetas run_<id> de Joan (solo lectura)
# ================================================================================
def identificador(repo, sha_a, sha_b):
    """Nombre corto y estable de una pareja (carpeta de la caché): no depende del orden ni de la carpeta de entrada."""
    return "M" + hashlib.sha1(f"{repo}|{sha_a}|{sha_b}".encode()).hexdigest()[:12]


def leer_runs(carpetas):
    """Las parejas de comparison_status.csv de cada carpeta, en orden y sin repetir (una pareja repetida se queda con la
    primera carpeta), y las filas de change_classification.csv de cada una.

    :return: (parejas [{par, repo, version_a, version_b, run, estado_joan}], {run: filas de Joan})."""
    parejas, clasificacion, vistas = [], {}, set()
    for carpeta in carpetas:
        carpeta = Path(carpeta)
        for nombre in ("comparison_status.csv", "change_classification.csv"):
            if not (carpeta / nombre).is_file():
                raise ErrorUso(f"En {carpeta} falta {nombre}.")
        run = carpeta.name
        if run in clasificacion:
            raise ErrorUso(f"Hay dos carpetas de entrada que se llaman {run}.")
        clasificacion[run] = comun.leer_csv(carpeta / "change_classification.csv")
        for r in comun.leer_csv(carpeta / "comparison_status.csv"):
            clave = tuple(r[c] for c in CLAVE)
            if clave in vistas:
                continue
            vistas.add(clave)
            parejas.append({"par": identificador(*clave), "repo": clave[0], "version_a": clave[1],
                            "version_b": clave[2], "run": run, "estado_joan": r["status"]})
    return parejas, clasificacion


def _clave(q):
    return q["repo"], q["version_a"], q["version_b"]


def _dentro(hija, madre):
    hija, madre = Path(hija).resolve(), Path(madre).resolve()
    return hija == madre or madre in hija.parents


def comprobar_carpetas(runs, *nuestras):
    """Lo que se escribe no puede estar en el repositorio ni en una carpeta de entrada (son de Joan)."""
    for c in nuestras:
        if _dentro(c, rutas.RAIZ_REPO):
            raise ErrorUso(f"{c} está dentro del repositorio: usa una carpeta de fuera.")
        for r in runs:
            if _dentro(c, r):
                raise ErrorUso(f"{c} está dentro de {r}, que es una carpeta de entrada (solo lectura).")


# ================================================================================
# descarga sin tablas y sustituciones en memoria
# ================================================================================
class SinEsquemas(RuntimeError):
    """La pareja pasa el tope de lecturas: la regla de fragmentación no se aplica (ReglaFragmentacion la captura)."""


class Sustitutos:
    """Lo que las reglas no leen aquí, apuntado por pareja. Cambia dos funciones de agente.reglas.fragmentacion en la
    memoria de este proceso; instalar() y quitar() (las pruebas) no tocan ningún archivo.

    :param comprobar_filas: True: leer las tablas, como `python -m mlevol` (--comprobar-filas)."""

    def __init__(self, comprobar_filas=False):
        self.comprobar_filas = comprobar_filas
        self.sin_esquemas = set()         # parejas que pasan el tope de lecturas
        self.filas = {}                   # {par: {(lado, ruta): bytes}} tablas que la regla quiso leer y no leyó
        self._originales = None

    def instalar(self):
        from agente.reglas import fragmentacion
        self._originales = (fragmentacion.filas_repetidas, fragmentacion.regla_fragmentacion)
        filas_original, regla_original = self._originales
        limite = fragmentacion.MAX_MB_FILAS * 1e6

        def filas_repetidas(par, lado, h, pequenos, grandes, fs_cache):
            tam = {a["ruta"]: (a.get("tam") or 0) for a in h["datos"]}
            if sum(tam.get(r, 0) for r in pequenos) > limite:
                return None                              # tampoco se leen con `python -m mlevol`: no se marca
            if self.comprobar_filas:
                frac = filas_original(par, lado, h, pequenos, grandes, fs_cache)
                if frac is not None:
                    return frac
            # lo que leería la función original: los pequeños y, de menor a mayor, los grandes hasta el límite
            leer, leidos = list(pequenos), 0
            for r in sorted(grandes, key=lambda x: tam.get(x, 0)):
                if leidos + tam.get(r, 0) > limite:
                    break
                leer.append(r)
                leidos += tam.get(r, 0)
            self.filas.setdefault(par, {}).update({(lado, r): tam.get(r, 0) for r in leer})
            return None

        def regla_fragmentacion(par, hA, hB):
            if par in self.sin_esquemas:
                raise SinEsquemas("más archivos que --max-lecturas-par: columnas sin leer")
            return regla_original(par, hA, hB)

        fragmentacion.filas_repetidas = filas_repetidas
        fragmentacion.regla_fragmentacion = regla_fragmentacion
        return self

    def quitar(self):
        if self._originales:
            from agente.reglas import fragmentacion
            fragmentacion.filas_repetidas, fragmentacion.regla_fragmentacion = self._originales
            self._originales = None

    def olvidar(self, par):
        self.sin_esquemas.discard(par)
        self.filas.pop(par, None)


class DescargadorMetadatos(descarga.Descargador):
    """El Descargador con solo la parte del agente y sin tablas. Un objeto para todos los hilos.

    :param max_lecturas: tope de archivos de los que se leen las columnas por pareja (0 o None: sin tope)."""

    def __init__(self, trabajo, sustitutos, max_lecturas=None):
        super().__init__(trabajo, registro=lambda *a, **k: None)
        self.sustitutos, self.max_lecturas = sustitutos, max_lecturas
        self.hilo = threading.local()
        if os.name == "nt" and not self.largas:          # sin LongPathsEnabled: el prefijo admite más de 260 caracteres
            self.config.CACHE = Path("\\\\?\\" + str(self.config.CACHE))

    def necesidades_datos(self, h):
        """Como la del Descargador, sin las tablas de filas_repetidas y, si se pasa el tope, sin ninguna columna."""
        por_patron, _ = super().necesidades_datos(h)
        self.hilo.n_lecturas = sum(len(p) for p in por_patron.values())
        if self.max_lecturas and self.hilo.n_lecturas > self.max_lecturas:
            self.sustitutos.sin_esquemas.add(self.hilo.par)
            por_patron = {"A": {}, "B": {}}
        return por_patron, {"A": [], "B": []}

    def traer(self, par, lado, h, ruta, cuenta, ag):
        """Nunca se baja una tabla entera: si no se pudo leer el final de un Parquet, la regla lo intenta una vez más
        (solo el esquema) y, si no, la da como "columnas sin comprobar"."""

    def bajar(self, q):
        """Lo del agente para una pareja. Devuelve (nº de lecturas de columnas, [lo que no se pudo bajar]).

        Un metadato que no se pudo bajar pero es el mismo (ruta y hash) en las dos versiones no cuenta: no puede dar
        ninguna diferencia. Pasa en Windows con los nombres que llevan ":" (results_2023-08-29T19:38:59.json)."""
        self.hilo.par, self.hilo.n_lecturas = q["par"], 0
        entrada = {}
        self.parte_agente(q, {}, entrada)
        fallidos = entrada["agente"]["fallidos"]
        if fallidos:
            ids = []
            for lado in ("A", "B"):
                inv = json.loads((self.dir_version(q["par"], lado) / "inventario.json").read_text(encoding="utf-8"))
                ids.append({a["ruta"]: a.get("id") for a in inv["archivos"]})
            fallidos = [x for x in fallidos if not (x[1] == "meta" and ids[0].get(x[2]) is not None
                                                    and ids[0].get(x[2]) == ids[1].get(x[2]))]
        return self.hilo.n_lecturas, fallidos


# ================================================================================
# red: reintentos del agente, limitador, medidor y 429
# ================================================================================
class Red:
    """Cuenta las llamadas (en total y por hilo), las peticiones HTTP y las respuestas 429. Los reintentos son los de
    siempre (agente.hf.cliente._hf y los de huggingface_hub)."""

    def __init__(self, max_peticiones_min):
        self.limitador = joan_ligero.Limitador(max_peticiones_min)
        self.medidor = joan_ligero.MedidorHttp()
        self.n_429, self.lock, self.hilo = 0, threading.Lock(), threading.local()
        self.cuota = {}                   # {"api"|"resolvers"…: {limite, ventana_s, minimo_restante}} de las cabeceras

    def contar_llamada(self):
        self.hilo.n = self.del_hilo() + 1

    def del_hilo(self):
        return getattr(self.hilo, "n", 0)

    def _respuesta(self, respuesta):
        if respuesta.status_code == 429:
            with self.lock:
                self.n_429 += 1
        info = self.leer_cuota(respuesta.headers) if self.leer_cuota else None
        if info:
            with self.lock:
                c = self.cuota.setdefault(info.resource_type, {"limite": info.limit, "ventana_s": info.window_seconds,
                                                               "minimo_restante": info.remaining})
                c["minimo_restante"] = min(c["minimo_restante"], info.remaining)

    def instalar(self):
        joan_ligero.limitar_agente(self.limitador, antes=self.contar_llamada)
        from huggingface_hub import set_client_factory
        from huggingface_hub.utils import _http
        base = _http.default_client_factory
        self.leer_cuota = getattr(_http, "parse_ratelimit_headers", None)      # si esta versión no la tiene, no se mide

        def fabrica():
            cliente = base()
            ganchos = dict(cliente.event_hooks)
            ganchos["request"] = [*ganchos.get("request", []), self.medidor.anotar]
            ganchos["response"] = [*ganchos.get("response", []), self._respuesta]
            cliente.event_hooks = ganchos
            cliente.timeout = TIMEOUT_HTTP
            return cliente

        set_client_factory(fabrica)
        self.medidor.activo = True
        return self


# ================================================================================
# estado (reanudar)
# ================================================================================
class Estado:
    """<trabajo>/pares_hechos.csv: una fila por intento; vale la última de cada pareja."""

    def __init__(self, trabajo):
        self.ruta = Path(trabajo) / "pares_hechos.csv"
        self.resultados = Path(trabajo) / "agente" / "resultados"
        self.lock = threading.Lock()
        self.filas = {r["par"]: r for r in comun.leer_csv(self.ruta)} if self.ruta.exists() else {}

    def apuntar(self, fila):
        with self.lock:
            nueva = not self.ruta.exists()
            with open(self.ruta, "a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=CAMPOS_ESTADO)
                if nueva:
                    w.writeheader()
                w.writerow(fila)
            self.filas[fila["par"]] = {k: str(v) for k, v in fila.items()}

    def hecha(self, par):
        return self.filas.get(par, {}).get("estado") == OK and (self.resultados / f"{par}.json").exists()

    def resultado(self, par):
        return json.loads((self.resultados / f"{par}.json").read_text(encoding="utf-8"))

    def pendientes(self, parejas, max_lecturas=None, rehacer=False, comprobar_filas=False):
        """Las parejas de esta ejecución. Las que se quedaron sin columnas por el tope se repiten si ahora caben."""
        def toca(q):
            fila, hecha = self.filas.get(q["par"], {}), self.hecha(q["par"])
            if comprobar_filas:
                return hecha and fila.get(FILAS) == "sí"
            if rehacer or not hecha:
                return True
            return fila.get(TOPE) == "sí" and (not max_lecturas or int(fila["n_lecturas"]) <= max_lecturas)
        return [q for q in parejas if toca(q)]


# ================================================================================
# una pareja, un dataset
# ================================================================================
class Proceso:
    def __init__(self, desc, estado, sustitutos, red, control, total, registro=print):
        self.desc, self.estado, self.sustitutos, self.red = desc, estado, sustitutos, red
        self.control, self.total, self.registro = control, total, registro
        self.lock, self.hechas, self.inicio = threading.Lock(), 0, time.monotonic()

    def copiar_versiones(self, q, versiones):
        """Una versión que ya se bajó para otra pareja del mismo dataset (B de una es A de la siguiente) se copia."""
        for lado, sha in (("A", q["version_a"]), ("B", q["version_b"])):
            destino = self.desc.dir_version(q["par"], lado)
            origen = versiones.get(sha)
            if origen and origen != destino and not destino.exists() and (origen / "inventario.json").exists():
                shutil.copytree(origen, destino, ignore=shutil.ignore_patterns("datos", ".cache"))

    def analizar(self, q, versiones):
        """Baja y analiza una pareja. Devuelve su fila de pares_hechos.csv (nunca lanza por un fallo de la pareja)."""
        from agente.pipeline import analizar
        par, t, n0 = q["par"], time.perf_counter(), self.red.del_hilo() if self.red else 0
        fila = {**dict(zip(("par", *CLAVE), (par, *_clave(q)))), "run": q["run"], "estado": OK, "n_lecturas": 0,
                "mb_filas": "", "columnas_sin_leer": 0, "error": ""}
        self.sustitutos.olvidar(par)
        try:
            self.desc.quitar_restos(par)
            self.desc._marca(par).parent.mkdir(parents=True, exist_ok=True)
            self.desc._marca(par).write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")
            self.copiar_versiones(q, versiones)
            fila["n_lecturas"], fallidos = self.desc.bajar(q)
            if fallidos:
                fila.update(estado=INCOMPLETA, error="; ".join(f"{x[0]} {x[1]} {x[2]}: {x[3]}" for x in fallidos)[:300])
            else:
                analizar(par, {"repo": q["repo"], "version_a": q["version_a"], "version_b": q["version_b"]},
                         "ninguno", None)
                fila["columnas_sin_leer"] = self.columnas_sin_leer(par)
                for lado, sha in (("A", q["version_a"]), ("B", q["version_b"])):
                    versiones.setdefault(sha, self.desc.dir_version(par, lado))
            self.desc._desmarcar(par)
        except (Exception, SystemExit) as e:             # recolectar sale con SystemExit si no puede abrir el repo
            fila.update(estado=ERROR, error=" ".join(f"{type(e).__name__}: {e}".split())[:300])
            self.desc._desmarcar(par)
        filas = self.sustitutos.filas.get(par)
        fila[TOPE] = "sí" if par in self.sustitutos.sin_esquemas else "no"
        fila[FILAS] = "sí" if filas else "no"
        if filas:
            fila["mb_filas"] = round(sum(filas.values()) / 1e6, 2)
        self.sustitutos.olvidar(par)
        fila.update(segundos=round(time.perf_counter() - t, 2), fecha=datetime.now().isoformat(timespec="seconds"),
                    peticiones=(self.red.del_hilo() - n0) if self.red else "")
        return fila

    def columnas_sin_leer(self, par):
        n = 0
        for lado in ("A", "B"):
            ruta = self.desc.dir_version(par, lado) / "columnas.json"
            if ruta.exists():
                n += sum(1 for c in json.loads(ruta.read_text(encoding="utf-8")).values() if c is None)
        return n

    def dataset(self, tarea):
        """Las parejas pendientes de un dataset, en orden y en un solo hilo. Mira PARAR antes de cada una.

        :param tarea: (parejas pendientes, todas las parejas del dataset)."""
        pendientes, todas = tarea
        versiones = {}
        for q in todas:                                  # las que ya estaban hechas de otra ejecución
            if self.estado.hecha(q["par"]):
                for lado, sha in (("A", q["version_a"]), ("B", q["version_b"])):
                    versiones.setdefault(sha, self.desc.dir_version(q["par"], lado))
        for q in pendientes:
            if self.control.parar():
                return
            fila = self.analizar(q, versiones)
            self.estado.apuntar(fila)
            self.avisar(q, fila)

    def avisar(self, q, fila):
        with self.lock:
            self.hechas += 1
            k, seg = self.hechas, time.monotonic() - self.inicio
            marcas = "".join(f" [{m}]" for m in (FILAS, TOPE) if fila[m] == "sí")
            self.registro(f"[{k}/{self.total}] {q['run']} {q['repo']} {q['version_a'][:7]}->{q['version_b'][:7]} "
                          f"({q['estado_joan']}): {fila['estado']} {fila['segundos']:.1f} s{marcas}"
                          + (f" {fila['error'][:160]}" if fila["error"] else ""), flush=True)
            if k % 25 == 0 and k < self.total:
                self.registro(f"--- {k} parejas en {seg / 60:.1f} min ({seg / k:.1f} s por pareja); quedan "
                              f"{self.total - k}, unos {(self.total - k) * seg / k / 60:.0f} min"
                              + (f"; respuestas 429: {self.red.n_429}" if self.red else ""), flush=True)


class Control(masiva.Control):
    """Archivo PARAR en la carpeta de salida o Ctrl-C: termina las parejas en marcha y no empieza otras."""
    cortado = False

    def parar(self):
        return self.cortado or super().parar()

    def al_cortar(self, *_):
        self.cortado = True
        signal.signal(signal.SIGINT, signal.default_int_handler)       # el segundo Ctrl-C corta en el acto
        print("\nCtrl-C: termino las parejas en marcha y paro (otro Ctrl-C corta ya).", flush=True)


def procesar(proceso, pendientes, parejas, hilos):
    """Los datasets pendientes en `hilos` hilos. Devuelve True si se paró antes de acabar."""
    todas, grupos = {}, {}
    for q in parejas:
        todas.setdefault(q["repo"], []).append(q)
    for q in pendientes:
        grupos.setdefault(q["repo"], []).append(q)
    masiva.en_hilos([(qs, todas[ds]) for ds, qs in grupos.items()], proceso.dataset, hilos, proceso.control)
    return proceso.hechas < len(pendientes)


# ================================================================================
# salida en el formato de Joan
# ================================================================================
def exportar(destino, parejas, clasificacion, estado):
    """Escribe <destino>/change_classification.csv y change_evidence.csv con las parejas hechas. Cada carpeta run_<id>,
    con los C421/C422 de SU change_classification.csv. Devuelve las parejas marcadas (parejas_marcadas.csv)."""
    taxonomia = formato_joan.cargar_taxonomia()
    codigos, evidencia, marcadas = [], [], []
    for run, joan in clasificacion.items():
        suyas = [q for q in parejas if q["run"] == run and estado.hecha(q["par"])]
        de_joan = formato_joan.codigos_joan_por_par(joan)
        resultados = {q["par"]: estado.resultado(q["par"]) for q in suyas}
        codigos += formato_joan.filas_mlevol(suyas, resultados, joan, taxonomia)
        evidencia += formato_joan.filas_evidencia(suyas, resultados, joan, taxonomia)
        for q in suyas:
            fila = estado.filas[q["par"]]
            motivos = [m for m in (FILAS, TOPE) if fila[m] == "sí"]
            if not motivos:
                continue
            cambios = formato_joan.cambios_del_par(resultados[q["par"]], de_joan.get(_clave(q), ()), taxonomia)
            c100 = [c for codigo, c, _, cuenta in cambios if cuenta and codigo == "C100"]
            marcadas.append({
                "run": run, **dict(zip(CLAVE, _clave(q))), "estado_joan": q["estado_joan"], "motivo": "+".join(motivos),
                "n_lecturas": fila["n_lecturas"], "mb_por_bajar": fila["mb_filas"],
                "codigos": ";".join(sorted({codigo for codigo, _, _, cuenta in cambios
                                            if cuenta and codigo in CODIGOS_PERMITIDOS})),
                "c100_solo_declarado": "" if not c100 else "sí" if all(c.get("declarado") for c in c100) else "no"})
    destino = Path(destino)
    formato_joan._escribir_csv(destino / "change_classification.csv", formato_joan.ordenar(codigos),
                               formato_joan.CLASSIFICATION_COLUMNS)
    formato_joan._escribir_csv(destino / "change_evidence.csv", evidencia, formato_joan.EVIDENCE_COLUMNS)
    return marcadas


def validar(destino, parejas):
    """Lo que comprueba Joan al cargar la carpeta (_check_metadata: nombre, archivo, columnas y códigos; los tests de dbt
    de stg_change_classification: sin filas repetidas ni commits vacíos) y que cada pareja exista en algún
    comparison_status.csv de la entrada.

    :return: (lista de errores, {código: {estado de Joan: nº de parejas}})."""
    destino, errores, tabla = Path(destino), [], {}
    if not re.fullmatch(r"metadata_\d+", destino.name):
        errores.append(f"la carpeta se llama {destino.name}: --rebuild de Joan solo lee metadata_<número>")
    ruta = destino / "change_classification.csv"
    if not ruta.exists():
        return errores + ["falta change_classification.csv"], tabla
    estados = {_clave(q): q["estado_joan"] for q in parejas}
    for nombre, columnas in (("change_classification.csv", formato_joan.CLASSIFICATION_COLUMNS),
                             ("change_evidence.csv", formato_joan.EVIDENCE_COLUMNS)):
        ruta = destino / nombre
        if not ruta.exists():
            continue                                     # change_evidence.csv es opcional para Joan
        with open(ruta, newline="", encoding="utf-8") as f:
            lector = csv.DictReader(f)
            faltan = set(columnas) - set(lector.fieldnames or [])
            filas = list(lector)
        if faltan:
            errores.append(f"{nombre}: faltan las columnas {', '.join(sorted(faltan))}")
            continue
        sin_pareja = {tuple(r[c] for c in CLAVE) for r in filas} - set(estados)
        if sin_pareja:
            errores.append(f"{nombre}: {len(sin_pareja)} parejas no están en ningún comparison_status.csv (p. ej. "
                           f"{' '.join(sorted(sin_pareja)[0])})")
        if nombre != "change_classification.csv":
            continue
        otros = {r["code"] for r in filas} - set(CODIGOS_PERMITIDOS)
        if otros:
            errores.append(f"{nombre}: códigos que no son de metadatos ni de almacenamiento: "
                           f"{', '.join(sorted(otros))}")
        veces = Counter((*(r[c] for c in CLAVE), r["code"]) for r in filas)
        repetidas = [k for k, n in veces.items() if n > 1]
        if repetidas:
            errores.append(f"{nombre}: {len(repetidas)} filas repetidas (pareja y código)")
        for *clave, codigo in veces:
            por_estado = tabla.setdefault(codigo, Counter())
            por_estado[estados.get(tuple(clave), "(sin pareja)")] += 1
    return errores, tabla


def texto_tabla(tabla, parejas):
    """Códigos por código y por estado de la pareja en Joan, con las parejas de entrada de cada estado."""
    entrada = Counter(q["estado_joan"] for q in parejas)
    estados = [e for e, _ in entrada.most_common()] + sorted({e for c in tabla.values() for e in c} - set(entrada))
    ancho = [max(len(e), 6) for e in estados]
    L = ["  " + " ".join(["código  ", *(e.rjust(a) for e, a in zip(estados, ancho)), "   total"])]
    for codigo in [*CODIGOS_PERMITIDOS, *sorted(set(tabla) - set(CODIGOS_PERMITIDOS))]:
        c = tabla.get(codigo, {})
        L.append("  " + " ".join([codigo.ljust(8), *(str(c.get(e, 0)).rjust(a) for e, a in zip(estados, ancho)),
                                  str(sum(c.values())).rjust(8)]))
    L.append("  " + " ".join(["parejas ", *(str(entrada[e]).rjust(a) for e, a in zip(estados, ancho)),
                              str(len(parejas)).rjust(8)]))
    return "\n".join(L)


# ================================================================================
# CLI
# ================================================================================
def argumentos(argv=None):
    p = argparse.ArgumentParser(
        prog="python -m mlevol metadatos_joan",
        description="Códigos de metadatos y almacenamiento (C000, C100, C6xx, C7xx) para las parejas que ya comparó la "
                    "herramienta de Joan, en su formato metadata_<id>/. Solo reglas, sin modelo, sin bajar tablas.")
    p.add_argument("--runs", nargs="+", required=True, help="carpetas run_<id> de Joan (solo lectura)")
    p.add_argument("--salida", required=True, help="carpeta donde se escribe metadata_<id>/ (fuera del repositorio)")
    p.add_argument("--id", type=int, required=True, dest="id_", metavar="ID", help="número de metadata_<id>")
    p.add_argument("--cache", default=None,
                   help="caché y estado para reanudar (por defecto <salida>/cache_metadatos; fuera del repositorio)")
    p.add_argument("--hilos", type=int, default=None, choices=range(1, MAX_HILOS + 1),
                   help=f"datasets a la vez (por defecto {MAX_HILOS}; 1 con --comprobar-filas)")
    p.add_argument("--max-pares", type=int, default=None, help="como mucho estas parejas pendientes en esta ejecución")
    p.add_argument("--max-lecturas-par", type=int, default=5000,
                   help="tope de archivos de los que se leen las columnas por pareja; si se pasa, se salta solo la regla "
                        "de fragmentación y la pareja queda marcada (0: sin tope)")
    p.add_argument("--max-peticiones-min", type=float, default=180.0,
                   help="llamadas a Hugging Face por minuto entre todos los hilos (0: sin límite)")
    p.add_argument("--comprobar-filas", action="store_true",
                   help="rehacer solo las parejas marcadas filas_sin_comprobar, bajando las tablas que pide la regla")
    p.add_argument("--rehacer", action="store_true", help="repetir también las parejas hechas (reutiliza lo bajado)")
    p.add_argument("--validar", action="store_true", help="solo validar <salida>/metadata_<id>/ (sin red)")
    p.add_argument("--forzar-cerrojo", action="store_true", help="si un corte dejó EN_CURSO.lock en la caché")
    args = p.parse_args(argv)
    if args.id_ < 0:
        p.error("--id tiene que ser un número sin signo")
    args.runs = [Path(c) for r in args.runs for c in (sorted(glob.glob(r)) or [r])]     # PowerShell no expande run_*
    return args


def configurar_registro_agente(ruta):
    """El detalle del agente, solo en un archivo: con varios hilos en pantalla no se entiende."""
    log = logging.getLogger("agente_c100")
    log.handlers.clear()
    manejador = logging.FileHandler(ruta, encoding="utf-8")
    manejador.setFormatter(logging.Formatter("%(asctime)s %(threadName)s %(message)s", datefmt="%H:%M:%S"))
    log.addHandler(manejador)
    log.setLevel(logging.INFO)
    log.propagate = False
    for nombre in ("httpx", "httpcore"):
        logging.getLogger(nombre).setLevel(logging.WARNING)


def validar_y_mostrar(destino, parejas):
    errores, tabla = validar(destino, parejas)
    print(f"\nVALIDACIÓN de {destino}\n{texto_tabla(tabla, parejas)}")
    for e in errores:
        print(f"  ERROR: {e}")
    if not errores:
        print("  Correcto: columnas, códigos permitidos, sin repetidas y todas las parejas existen.")
    return errores, tabla


def ejecutar(args, trabajo, salida, destino, parejas, clasificacion):
    from agente.util import cargar_env
    cargar_env()                                          # HF_TOKEN de mlevol/.env o ./.env (no se muestra)
    if not os.environ.get("HF_TOKEN"):
        raise ErrorUso("No hay HF_TOKEN (ni en el entorno ni en mlevol/.env o ./.env).")
    comun.preparar_entorno(trabajo)
    estado = Estado(trabajo)
    control = Control(salida)
    if control.ruta_parar.exists():
        print("(Había un PARAR de la ejecución anterior: se quita.)")
        control.ruta_parar.unlink()
    max_lecturas = args.max_lecturas_par or None
    pendientes = estado.pendientes(parejas, max_lecturas, args.rehacer, args.comprobar_filas)
    print(f"{len(parejas)} parejas de {len({q['repo'] for q in parejas})} datasets en {len(clasificacion)} carpetas; "
          f"hechas {sum(estado.hecha(q['par']) for q in parejas)}; pendientes en esta ejecución {len(pendientes)}"
          + (f" (--max-pares {args.max_pares})" if args.max_pares is not None else ""))
    if args.max_pares is not None:
        pendientes = pendientes[:args.max_pares]
    hilos = args.hilos or (1 if args.comprobar_filas else MAX_HILOS)
    print(f"Caché: {trabajo}. {hilos} hilos. Para parar: crea el archivo {control.ruta_parar}", flush=True)

    sustitutos = Sustitutos(args.comprobar_filas).instalar()
    red = Red(args.max_peticiones_min).instalar()
    from agente import config
    desc = DescargadorMetadatos(trabajo, sustitutos, max_lecturas)
    desc.con_fila = set(estado.filas)                     # carpeta sin fila: resto de un corte, se borra
    config.RESULTADOS = estado.resultados
    config.RESULTADOS.mkdir(parents=True, exist_ok=True)
    configurar_registro_agente(salida / "registro_agente.txt")
    proceso = Proceso(desc, estado, sustitutos, red, control, len(pendientes))
    anterior = signal.signal(signal.SIGINT, control.al_cortar)
    foto, t = red.medidor.foto(), time.monotonic()
    try:
        parado = procesar(proceso, pendientes, parejas, hilos)
    finally:
        signal.signal(signal.SIGINT, anterior)
        sustitutos.quitar()
    seg = time.monotonic() - t

    marcadas = exportar(destino, parejas, clasificacion, estado)
    comun.escribir_csv(salida / "parejas_marcadas.csv", marcadas, CAMPOS_MARCADAS)
    vistas = [(q, estado.filas[q["par"]]) for q in parejas if q["par"] in estado.filas]
    malas = [{"run": q["run"], **dict(zip(CLAVE, _clave(q))), "estado_joan": q["estado_joan"], "estado": f["estado"],
              "error": f["error"]} for q, f in vistas if not estado.hecha(q["par"])]
    comun.escribir_csv(salida / "parejas_no_exportadas.csv", malas, CAMPOS_NO_EXPORTADAS)
    errores, tabla = validar_y_mostrar(destino, parejas)
    hechas = sum(estado.hecha(q["par"]) for q in parejas)
    http = red.medidor.resumen_desde(foto)
    ritmo = seg / proceso.hechas if proceso.hechas else None
    resumen = {
        "fin": datetime.now().isoformat(timespec="seconds"), "runs": list(clasificacion), "metadata": destino.name,
        "parejas": len(parejas), "parejas_hechas": hechas, "parejas_no_exportadas": len(malas),
        "parejas_sin_intentar": len(parejas) - len(vistas), "parado": parado,
        "esta_ejecucion": {"parejas": proceso.hechas, "segundos": round(seg, 1), "hilos": hilos,
                           "seg_por_pareja": round(ritmo, 2) if ritmo else None,
                           "llamadas": red.limitador.contador, "seg_espera_limitador": round(red.limitador.espera_total, 1),
                           "respuestas_429": red.n_429, "cuota_hf": red.cuota, **http},
        "marcadas": dict(Counter(m["motivo"] for m in marcadas)),
        "mb_por_bajar": round(sum(float(m["mb_por_bajar"] or 0) for m in marcadas), 1),
        "parejas_con_columnas_sin_leer": sum(1 for _, f in vistas if int(f["columnas_sin_leer"] or 0)),
        "codigos_por_estado": {c: dict(v) for c, v in sorted(tabla.items())}, "errores_validacion": errores}
    (salida / f"resumen_{args.id_}.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    faltan = len(parejas) - hechas
    print(f"\nParejas hechas: {hechas} de {len(parejas)}" + (f" (PARCIAL: faltan {faltan})" if faltan else "")
          + f"; no exportadas por error: {len(malas)} (parejas_no_exportadas.csv)")
    print(f"Marcadas: {resumen['marcadas'] or 'ninguna'}; tablas por bajar {resumen['mb_por_bajar']} MB "
          f"(parejas_marcadas.csv)")
    if ritmo:
        print(f"Esta ejecución: {proceso.hechas} parejas en {seg / 60:.1f} min ({ritmo:.1f} s por pareja); "
              f"{red.limitador.contador} llamadas, {http['http_api']} peticiones a la API (máximo "
              f"{http['http_api_max_5min']} en 5 min), {http['http_otras']} de archivos, {red.n_429} respuestas 429")
        for tipo, c in red.cuota.items():
            print(f"  Cuota de Hugging Face ({tipo}): {c['limite']} cada {c['ventana_s']} s; lo mínimo que quedó, "
                  f"{c['minimo_restante']}")
    if parado:
        print("PARADO antes de acabar: relanza el mismo comando para seguir.")
    return 1 if errores else 0


def main(argv=None):
    """Devuelve 0 si la carpeta es válida (aunque falten parejas), 1 si la validación falla, 2 si la entrada no vale y 6
    si ya hay otra ejecución con la misma caché."""
    args = argumentos(argv)
    salida = Path(args.salida).expanduser().resolve()
    trabajo = Path(args.cache).expanduser().resolve() if args.cache else salida / "cache_metadatos"
    destino = salida / f"metadata_{args.id_}"
    try:
        comprobar_carpetas(args.runs, salida, trabajo)
        parejas, clasificacion = leer_runs(args.runs)
        if args.validar:
            return 1 if validar_y_mostrar(destino, parejas)[0] else 0
        for c in (salida, trabajo):
            c.mkdir(parents=True, exist_ok=True)
        comun.registrar_salida(salida / "registro_metadatos.txt")
        rutas.preparar_sys_path(joan=False)
        with masiva.Cerrojo(trabajo, args.forzar_cerrojo):
            return ejecutar(args, trabajo, salida, destino, parejas, clasificacion)
    except ErrorUso as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    except masiva.ErrorMasiva as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return e.codigo
