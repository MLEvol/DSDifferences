"""
Descarga de los pares, UNA vez, para Joan y para el agente: `python -m mlevol descargar`.

Es la única implementación de la descarga: la usan
  - el servidor de descarga (`python -m mlevol descargar --pares|--versiones …`, venv ligero con requirements-descarga.txt), y
  - la máquina completa (`python -m mlevol` con conexión, paso 3).

Solo importa la biblioteca estándar, huggingface_hub y partes ligeras del agente (recolección, historial, columnas
y caché): en el servidor de descarga importar numpy, pandas, pyarrow… o un módulo de Joan mata el proceso, y el bloqueador de
integracion/bloqueador.py lo impide (sale con código 3).

Por cada par:
  Joan    list_repo_tree de las dos revisiones (se guarda en descarga/joan_arboles/, lo lee la Fase 2 sin
          conexión), qué archivos forman el dataset y el estado inicial (copias ligeras de dataset_files y
          pair_datasets, integracion/reglas_joan.py) y, si Joan va a comparar, hf_hub_download de cada archivo con
          los mismos argumentos que pairs._load_files, en la caché compartida (HF_HUB_CACHE).
  agente  recolectar (inventario y metadatos), los metadatos con la otra versión (hechos_version), el historial y
          lo que leerá la regla de fragmentación: las columnas de cada patrón (columnas.json; de los Parquet se
          leen solo los metadatos del final, sin pyarrow: integracion/parquet_ligero.py) y, si los datos tabulares cambian entre A y B y hay 2 o más patrones, las
          tablas que puede leer filas_repetidas. Lo que necesita el agente NO depende de lo que bajó Joan (en
          identical_content, absent_*, no_data… Joan no baja nada): un archivo que ya está en la caché compartida
          se enlaza (enlace duro, o copia); si no, se baja.
  y lo apunta todo en descarga/manifiesto.json (integracion/manifiesto.py).

Es un servidor compartido: un par a la vez, sin hilos propios, concurrencia baja de hf_xet, pausa opcional entre
pares y parada limpia si queda poco disco (--min-libre-gb). Se puede cortar y volver a lanzar.
"""
import argparse
import csv
import json
import logging
import os
import shutil
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from integracion import bloqueador, comun, manifiesto, rutas
from integracion.parquet_ligero import columnas_parquet
from integracion.reglas_joan import (FORMATOS_JOAN, INFORME_ELEGIBILIDAD, MB, dataset_files, documentos_del_informe,
                                     estado_inicial, pares_de_versiones)

CAMPOS = ["par", "repo", "version_a", "version_b",
          "estado_joan", "size_bytes_joan", "seg_arbol_joan", "seg_bajar_joan", "seg_joan", "bytes_joan",
          "n_archivos_joan",
          "estado_agente", "seg_recolectar_agente", "seg_historial_agente", "seg_fragmentacion_agente", "seg_agente",
          "bytes_agente", "n_archivos_agente", "bytes_enlazados_agente", "n_enlazados_agente",
          "estado_descarga", "ruta_mas_larga", "error", "fecha", "maquina"]
JOAN_HECHO = {"descargado", "too_large", "identical_content", "no_data", "absent_old", "absent_new"}
AGENTE_HECHO = {"ok", "no_aplica"}


class ParadoPorEspacio(Exception):
    pass


def formatos_de_joan():
    """Los formatos de config/formats.toml de Joan (los mismos que usa su Fase 2 sin --formats)."""
    import tomllib
    ruta = rutas.RAIZ_REPO / "config" / "formats.toml"
    try:
        with open(ruta, "rb") as f:
            orden = tomllib.load(f).get("order")
        return tuple(orden) if orden else FORMATOS_JOAN
    except OSError:
        return FORMATOS_JOAN


def entradas_de_arbol(entradas):
    """Entradas de list_repo_tree en el formato guardado (el del kit: path, size, blob_id, lfs_sha256)."""
    filas = []
    for e in entradas:
        if getattr(e, "size", None) is None:
            continue
        lfs = getattr(e, "lfs", None)
        sha256 = (lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)) if lfs else None
        filas.append({"path": e.path, "size": e.size, "blob_id": getattr(e, "blob_id", None), "lfs_sha256": sha256})
    return filas


class Descargador:
    """La descarga de un conjunto de pares en <salida>. preparar_entorno() tiene que ir antes (HF_HUB_CACHE)."""

    def __init__(self, salida, formatos=None, max_mb=500.0, incluir_grandes=False, min_libre_gb=20.0,
                 largas=None, registro=print):
        from huggingface_hub import hf_hub_download, list_repo_tree, try_to_load_from_cache

        from agente import config
        from agente.config import EXT_TABLA, MAX_ARCHIVOS_META, MAX_MB_FILAS
        from agente.hf.cache import dir_version
        from agente.hf.cliente import _hf
        from agente.recoleccion.hechos_version import hechos_version
        from agente.recoleccion.historial import historial_version
        from agente.recoleccion.inventario import clasificar_metadatos, recolectar
        from agente.reglas.fragmentacion import leer_columnas, patron_archivo
        from agente.util import extension

        self.hf_hub_download, self.list_repo_tree, self.try_to_load_from_cache = (
            hf_hub_download, list_repo_tree, try_to_load_from_cache)
        self.config, self.EXT_TABLA, self.MAX_ARCHIVOS_META, self.MAX_MB_FILAS = (
            config, EXT_TABLA, MAX_ARCHIVOS_META, MAX_MB_FILAS)
        self.dir_version, self._hf, self.hechos_version, self.historial_version = (
            dir_version, _hf, hechos_version, historial_version)
        self.clasificar_metadatos, self.recolectar = clasificar_metadatos, recolectar
        self.leer_columnas, self.patron_archivo, self.extension = leer_columnas, patron_archivo, extension

        self.salida = Path(salida).resolve()
        self.base = self.salida / "descarga"
        self.arboles = self.base / "joan_arboles"
        self.cache_hf = Path(os.environ["HF_HUB_CACHE"])
        self.formatos = tuple(formatos or formatos_de_joan())
        self.max_mb = float(max_mb)
        self.max_bytes = int(self.max_mb * MB)              # como es.engine_config: MB de 1024²
        self.incluir_grandes = incluir_grandes
        self.min_libre_gb = min_libre_gb
        self.largas = rutas.rutas_largas_activas() if largas is None else largas
        self.token = os.environ.get("HF_TOKEN") or None
        # T-47 de Joan: los documentos JSON de la Fase 0 (eligibility_report.csv junto a versions.csv) no son del
        # dataset. Sin el informe o sin la columna, {} y un aviso: todo como antes.
        self.documentos = documentos_del_informe(self.salida / INFORME_ELEGIBILIDAD, registro)
        config.CACHE = self.salida / "agente" / "cache"
        config.CACHE.mkdir(parents=True, exist_ok=True)
        self.base.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ utilidades
    def comprobar_espacio(self, necesario=0):
        libre = comun.libre_gb(self.salida)
        if libre - necesario / 1024 ** 3 < self.min_libre_gb:
            raise ParadoPorEspacio(f"quedan {libre:.1f} GB libres y el par necesita {necesario / 1024 ** 3:.2f} GB "
                                   f"(mínimo {self.min_libre_gb:g} GB)")

    def en_cache(self, repo, ruta, rev):
        r = self.try_to_load_from_cache(repo, ruta, revision=rev, repo_type="dataset")
        return r if isinstance(r, str) and os.path.exists(r) else None

    def arbol(self, repo, rev):
        """list_repo_tree como Joan (pairs.list_revision); se guarda para la Fase 2 sin conexión."""
        destino = self.arboles / comun.nombre_repo(repo) / f"{rev}.json"
        if destino.exists():
            return json.loads(destino.read_text(encoding="utf-8"))
        entradas = self._hf(lambda: list(self.list_repo_tree(repo, repo_type="dataset", revision=rev, recursive=True,
                                                             token=self.token)))
        filas = entradas_de_arbol(entradas)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(filas, ensure_ascii=False), encoding="utf-8")
        return filas

    def _archivos_agente(self, arbol):
        """El árbol en el formato del inventario del agente ({ruta, tam, id})."""
        return [{"ruta": e["path"], "tam": e["size"], "id": e.get("lfs_sha256") or e.get("blob_id")} for e in arbol]

    def ruta_mas_larga(self, q, viejo, nuevo, estado, fa, fb):
        """La ruta más larga que puede crear la descarga del par (Joan y agente), antes de bajar nada."""
        joan = {q["version_a"]: list(fa), q["version_b"]: list(fb)} if estado == "pending" else {}
        av, an = self._archivos_agente(viejo), self._archivos_agente(nuevo)
        agente = {}
        for lado, arch, otro in (("A", av, an), ("B", an, av)):
            meta = self.clasificar_metadatos(arch, otro)[:self.MAX_ARCHIVOS_META]
            datos = [a["ruta"] for a in arch if self.extension(a["ruta"]) in self.EXT_TABLA]
            agente[lado] = {"meta": meta, "datos": datos}
        return rutas.rutas_de_un_par(self.cache_hf, self.config.CACHE, q["par"], q["repo"], joan, agente)[0]

    # ------------------------------------------------------------------ Joan
    def parte_joan(self, q, fila, entrada):
        repo, a, b = q["repo"], q["version_a"], q["version_b"]
        t = time.perf_counter()
        viejo, nuevo = self.arbol(repo, a), self.arbol(repo, b)
        fila["seg_arbol_joan"] = round(time.perf_counter() - t, 3)
        estado, fa, fb, size = estado_inicial(viejo, nuevo, self.formatos, self.max_bytes,
                                              self.documentos.get(repo, frozenset()))
        fila["size_bytes_joan"] = size
        entrada["joan"] = {"arboles": [a, b], "archivos": [], "estado_inicial": estado}
        return viejo, nuevo, estado, fa, fb

    def bajar_joan(self, q, fila, entrada, estado, fa, fb):
        repo, a, b = q["repo"], q["version_a"], q["version_b"]
        bajados, n = 0, 0
        t = time.perf_counter()
        if estado == "pending":
            entrada["joan"]["archivos"] = [[a, f] for f in fa] + [[b, f] for f in fb]
            arbol_a = {e["path"]: e["size"] for e in self.arbol(repo, a)}
            arbol_b = {e["path"]: e["size"] for e in self.arbol(repo, b)}
            faltan = [arbol_a[f] for f in fa if not self.en_cache(repo, f, a)] + \
                     [arbol_b[f] for f in fb if not self.en_cache(repo, f, b)]
            self.comprobar_espacio(sum(faltan))
            estado = "descargado"
            try:
                for rev, archivos, tam in ((a, fa, arbol_a), (b, fb, arbol_b)):   # _load_files: antigua y nueva
                    for f in archivos:
                        ya = self.en_cache(repo, f, rev)
                        self._hf(self.hf_hub_download, repo_id=repo, repo_type="dataset", filename=f, revision=rev,
                                 token=self.token)
                        if not ya:
                            bajados += tam[f]
                            n += 1
            except Exception as e:
                estado = "download_failed"
                fila["error"] = f"joan: {type(e).__name__}: {e}"[:200]
        fila.update(estado_joan=estado, seg_bajar_joan=round(time.perf_counter() - t, 3), bytes_joan=bajados,
                    n_archivos_joan=n)
        fila["seg_joan"] = round(float(fila.get("seg_arbol_joan") or 0) + fila["seg_bajar_joan"], 3)
        entrada["estado_joan"] = estado
        return estado

    # ------------------------------------------------------------------ agente
    def traer(self, par, lado, h, ruta, cuenta, ag):
        """Un archivo de datos en cache/<par>/<lado>/datos/<ruta>: enlace a la caché compartida si ya está
        allí; si no, la misma descarga que hace el agente (fragmentacion._leer_tabla)."""
        destino = self.dir_version(par, lado) / "datos" / ruta
        if destino.exists():
            return
        repo, sha = h["inv"]["repo"], h["inv"]["sha"]
        origen = self.en_cache(repo, ruta, sha)
        if origen:
            destino.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(os.path.realpath(origen), destino)
            except OSError:
                shutil.copy2(os.path.realpath(origen), destino)
            cuenta["enlazados"] += 1
            cuenta["bytes_enlazados"] += destino.stat().st_size
            return
        tam = next((a.get("tam") or 0 for a in h["datos"] if a["ruta"] == ruta), 0)
        if cuenta["bytes_propios"] + tam > self.max_bytes:
            ag["omitidos_por_tope"].append([lado, ruta, tam])
            return
        self.comprobar_espacio(tam)
        try:
            self._hf(self.hf_hub_download, repo, ruta, repo_type="dataset", revision=sha, token=self.token,
                     local_dir=self.dir_version(par, lado) / "datos")
            cuenta["bytes_propios"] += tam
        except Exception as e:
            ag["fallidos"].append([lado, "datos", ruta, f"{type(e).__name__}: {e}"[:200]])

    def columnas_parquet(self, par, lado, h, rep, fs_cache):
        """Columnas de un Parquet leyendo solo su final (sin pyarrow ni bajar el archivo entero): lo mismo que
        lee el agente con pyarrow.read_schema. None si no se puede (entonces se baja el archivo)."""
        repo, sha = h["inv"]["repo"], h["inv"]["sha"]
        local = self.dir_version(par, lado) / "datos" / rep
        origen = local if local.exists() else self.en_cache(repo, rep, sha)
        try:
            if origen:
                with open(origen, "rb") as f:
                    return columnas_parquet(f)
            if "fs" not in fs_cache:
                from huggingface_hub import HfFileSystem
                fs_cache["fs"] = HfFileSystem(token=self.token)

            def leer():
                with fs_cache["fs"].open(f"datasets/{repo}@{sha}/{rep}", "rb", block_size=256 * 1024) as f:
                    return columnas_parquet(f)
            return self._hf(leer)
        except Exception as e:
            logging.getLogger("agente_c100").info(f"    no se pudo leer el esquema de {rep}: {type(e).__name__}")
            return None

    def necesidades_datos(self, h):
        """Lo que leerá la regla de fragmentación del agente (reglas/fragmentacion.py), por versión:
          - columnas de un archivo por patrón: CSV/TSV/JSON/JSONL se leen ahora y se guardan en columnas.json;
            los Parquet necesitan el archivo (el esquema se lee con pyarrow en el análisis);
          - filas_repetidas: solo se llama para tablas que cambian de archivos entre A y B, así que si los datos
            tabulares (ruta y contenido) son iguales en A y en B no lee nada; si no, y hay 2 o más patrones,
            puede leer cualquier tabla de hasta MAX_MB_FILAS.
        Devuelve ({lado: {patrón: [archivos]}}, {lado: [rutas de filas_repetidas]})."""
        tab = {L: [x for x in h[L]["datos"] if self.extension(x["ruta"]) in self.EXT_TABLA] for L in ("A", "B")}
        iguales = {(x["ruta"], x.get("id")) for x in tab["A"]} == {(x["ruta"], x.get("id")) for x in tab["B"]}
        por_patron, filas = {}, {}
        for L in ("A", "B"):
            pp = defaultdict(list)
            for x in tab[L]:
                pp[self.patron_archivo(x["ruta"])].append(x)
            por_patron[L] = pp
            filas[L] = [] if iguales or len(pp) < 2 else \
                [x["ruta"] for x in sorted(tab[L], key=lambda x: x["ruta"])
                 if (x.get("tam") or 0) <= self.MAX_MB_FILAS * 1e6]
        return por_patron, filas

    def parte_agente(self, q, fila, entrada):
        par = q["par"]
        ag = entrada["agente"] = {"aplica": True, "necesarios": [], "fallidos": [], "omitidos_por_tope": []}
        antes = comun.tamano(self.config.CACHE / par)
        cuenta = {"enlazados": 0, "bytes_enlazados": 0, "bytes_propios": 0}
        t = time.perf_counter()
        self.recolectar(par, q)
        fila["seg_recolectar_agente"] = round(time.perf_counter() - t, 3)
        t = time.perf_counter()
        h = {L: self.hechos_version(par, L) for L in ("A", "B")}      # metadatos con la otra versión
        entrada["sha_A"], entrada["sha_B"] = h["A"]["inv"]["sha"], h["B"]["inv"]["sha"]
        for L in ("A", "B"):
            ag["necesarios"].append([L, "inventario", "inventario.json"])
            inv = h[L]["inv"]
            otro = h["B" if L == "A" else "A"]["inv"]
            esperados = self.clasificar_metadatos(inv["archivos"], otro["archivos"])[:self.MAX_ARCHIVOS_META]
            for r in esperados:                                        # los mismos que pide hechos_version
                ag["necesarios"].append([L, "meta", r])
                if not (self.dir_version(par, L) / "meta" / r).exists():
                    ag["fallidos"].append([L, "meta", r, "no se pudo bajar con conexión"])
            self.historial_version(par, L, h[L])
            ag["necesarios"].append([L, "historial", "historial.json"])
            if not (self.dir_version(par, L) / "historial.json").exists():
                ag["fallidos"].append([L, "historial", "historial.json", "no se pudo leer con conexión"])
        fila["seg_historial_agente"] = round(time.perf_counter() - t, 3)

        t = time.perf_counter()
        por_patron, filas = self.necesidades_datos(h)
        fs_cache = {}
        for L in ("A", "B"):
            ruta_cols = self.dir_version(par, L) / "columnas.json"
            try:
                guardado = json.loads(ruta_cols.read_text(encoding="utf-8")) if ruta_cols.exists() else {}
            except ValueError:
                guardado = {}
            nuevo, parquet = False, []
            for archivos in por_patron[L].values():
                rep = sorted(x["ruta"] for x in archivos)[0]
                if rep in guardado:
                    ag["necesarios"].append([L, "columnas", rep])
                elif self.extension(rep) == ".parquet":
                    cols = self.columnas_parquet(par, L, h[L], rep, fs_cache)     # sin bajar el archivo
                    if cols is None:
                        parquet.append(rep)                                       # hace falta el archivo
                    else:
                        guardado[rep] = cols
                        ag["necesarios"].append([L, "columnas", rep])
                        nuevo = True
                else:
                    guardado[rep] = self.leer_columnas(par, L, h[L], rep, fs_cache)
                    ag["necesarios"].append([L, "columnas", rep])
                    nuevo = True
            if nuevo:
                ruta_cols.write_text(json.dumps(guardado, ensure_ascii=False, indent=1), encoding="utf-8")
            for rep in parquet + [r for r in filas[L] if r not in parquet]:
                ag["necesarios"].append([L, "datos", rep])
                self.traer(par, L, h[L], rep, cuenta, ag)
        fila["seg_fragmentacion_agente"] = round(time.perf_counter() - t, 3)
        despues = comun.tamano(self.config.CACHE / par)
        fila.update(estado_agente="incompleto" if ag["omitidos_por_tope"] else "ok",
                    bytes_agente=max(0, despues[0] - antes[0] - cuenta["bytes_enlazados"]),
                    n_archivos_agente=max(0, despues[1] - antes[1] - cuenta["enlazados"]),
                    bytes_enlazados_agente=cuenta["bytes_enlazados"], n_enlazados_agente=cuenta["enlazados"])
        fila["seg_agente"] = round(fila["seg_recolectar_agente"] + fila["seg_historial_agente"]
                                   + fila["seg_fragmentacion_agente"], 3)

    # ------------------------------------------------------------------ un par
    def descargar_par(self, q, entrada):
        """Baja un par (Joan y agente) y rellena su entrada del manifiesto. Devuelve la fila de tiempos."""
        fila = {c: q.get(c, "") for c in ("par", "repo", "version_a", "version_b")}
        fila.update(fecha=datetime.now().isoformat(timespec="seconds"), maquina=comun.maquina()["nombre"], error="")
        entrada.update(par=q["par"], repo=q["repo"], version_a=q["version_a"], version_b=q["version_b"],
                       sha_A=q["version_a"], sha_B=q["version_b"])
        entrada.setdefault("agente", {"aplica": False})
        self.comprobar_espacio()
        try:
            viejo, nuevo, estado, fa, fb = self.parte_joan(q, fila, entrada)
        except ParadoPorEspacio:
            raise
        except Exception as e:
            fila.update(estado_joan="error", estado_agente="error", estado_descarga="error",
                        error=f"joan: {type(e).__name__}: {e}"[:200])
            entrada.update(estado_joan="error", estado_descarga="error", error=fila["error"])
            return fila
        n, ejemplo = self.ruta_mas_larga(q, viejo, nuevo, estado, fa, fb)
        fila["ruta_mas_larga"] = n
        entrada["ruta_mas_larga"] = n
        if rutas.ruta_demasiado_larga(n, self.largas):
            msg = (f"ruta de {n} caracteres (> {rutas.LIMITE}) y las rutas largas de Windows no están activas: "
                   f"{ejemplo}")
            fila.update(estado_joan="ruta_larga", estado_agente="ruta_larga", estado_descarga="ruta_larga", error=msg)
            entrada.update(estado_joan="ruta_larga", estado_descarga="ruta_larga", error=msg)
            return fila
        try:
            estado = self.bajar_joan(q, fila, entrada, estado, fa, fb)
        except ParadoPorEspacio:
            raise
        except Exception as e:
            estado = "error"
            fila.update(estado_joan="error", error=f"joan: {type(e).__name__}: {e}"[:200])
            entrada["estado_joan"] = "error"
        if estado == "too_large" and not self.incluir_grandes:
            fila["estado_agente"] = "no_aplica"
            entrada["agente"] = {"aplica": False, "motivo": "too_large (sin --incluir-grandes)"}
        else:
            try:
                self.parte_agente(q, fila, entrada)
            except ParadoPorEspacio:
                raise
            except (Exception, SystemExit) as e:     # recolectar sale con SystemExit si no puede abrir el repo
                fila.update(estado_agente="error",
                            error=(fila["error"] + " | " if fila["error"] else "") + f"agente: {type(e).__name__}: {e}"[:200])
                entrada["agente"]["error"] = f"{type(e).__name__}: {e}"[:200]
        faltan = manifiesto.revisar_par(entrada, self.salida, self.config.CACHE, self.en_cache)
        entrada["faltan"] = faltan
        completa = fila.get("estado_joan") in JOAN_HECHO and fila.get("estado_agente") in AGENTE_HECHO and not faltan
        fila["estado_descarga"] = entrada["estado_descarga"] = "completa" if completa else "incompleta"
        entrada["estado_agente"] = fila.get("estado_agente")
        return fila


# ================================================================================
# entrada de pares, CLI
# ================================================================================
def copiar_informe_elegibilidad(carpeta_origen, salida):
    """Copia eligibility_report.csv de la carpeta de la Fase 0 (la de versions.csv) a <salida>, junto al
    versions.csv que lee la Fase 2: allí lo busca Joan (eligibility_scan.report_documents, decisión T-47) y la
    descarga (Descargador.documentos). Si no existe, no copia nada (se avisa al leerlo). Devuelve la ruta o None."""
    origen, destino = Path(carpeta_origen) / INFORME_ELEGIBILIDAD, Path(salida) / INFORME_ELEGIBILIDAD
    if not origen.exists():
        return None
    if origen.resolve() != destino.resolve():
        shutil.copyfile(origen, destino)
    return destino


def preparar_pares(salida, pares_csv=None, versiones_csv=None):
    """Deja en <salida> pares.csv (formato del agente) y versions.csv (para la Fase 2 de Joan).

    --versiones: los pares salen de la copia ligera de version_pairs (la misma regla que Joan).
    --pares: un pares.csv ya hecho; el versions.csv se reconstruye si los pares de cada dataset forman una cadena.
    Sin ninguno: los que ya haya en <salida>."""
    salida = Path(salida)
    ruta_p, ruta_v = salida / "pares.csv", salida / "versions.csv"
    if not versiones_csv and not pares_csv and not ruta_p.exists():
        # una medición del kit servidor/ (medir_joan.py): pares_joan.csv y joan/run_*/versions.csv
        viejas = sorted((salida / "joan").glob("run_*/versions.csv"))
        if viejas:
            versiones_csv = viejas[-1]
        elif (salida / "pares_joan.csv").exists():
            pares_csv = salida / "pares_joan.csv"
    if versiones_csv:
        filas = comun.leer_csv(versiones_csv)
        if Path(versiones_csv).resolve() != ruta_v.resolve():
            shutil.copyfile(versiones_csv, ruta_v)
        copiar_informe_elegibilidad(Path(versiones_csv).parent, salida)
        pares = comun.pares_desde_versiones(pares_de_versiones(filas))
        comun.escribir_csv(ruta_p, pares, comun.CAMPOS_PARES)
    elif pares_csv:
        pares = comun.leer_csv(pares_csv)
        if Path(pares_csv).resolve() != ruta_p.resolve():
            shutil.copyfile(pares_csv, ruta_p)
        if not ruta_v.exists():
            filas, error = comun.versiones_desde_pares(pares)
            if error:
                raise SystemExit(f"No puedo reconstruir versions.csv para Joan: {error}")
            comun.escribir_csv(ruta_v, filas, ["dataset_id", "version_order", "commit_sha", "version_label"])
    elif ruta_p.exists():
        pares = comun.leer_csv(ruta_p)
    else:
        raise SystemExit(f"No hay pares: pasa --pares o --versiones (en {salida} no hay pares.csv).")
    return pares


def argumentos(argv=None):
    p = argparse.ArgumentParser(
        prog="python -m mlevol descargar",
        description="Descarga (sin analizar) lo que necesitan Joan y el agente para unos pares ya elegidos. "
                    "Solo biblioteca estándar, huggingface_hub y partes ligeras del agente (servidor de descarga).")
    p.add_argument("--salida", default=None,
                   help=f"carpeta de la ejecución (por defecto ${rutas.VARIABLE_SALIDA}/<fecha>; en Windows sin "
                        f"rutas largas C:/mlv/<fecha>; si no, mlevol/resultados/<fecha>)")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--pares", default=None, help="pares.csv (formato del agente: par, repo, version_a, version_b…)")
    g.add_argument("--versiones", default=None, help="versions.csv de Joan (los pares salen de version_pairs)")
    p.add_argument("--max-dataset-mb", type=float, default=500.0,
                   help="tope de Joan (suma de las dos versiones, MB de 1024²); también tope de bajada del agente")
    p.add_argument("--formatos", default=None,
                   help="formatos tabulares de Joan separados por comas (por defecto, config/formats.toml)")
    p.add_argument("--incluir-grandes", action="store_true", help="bajar también lo del agente en los too_large")
    p.add_argument("--max-pares", type=int, default=None, help="como mucho estos pares en esta ejecución")
    p.add_argument("--pausa-seg", type=float, default=0.0, help="pausa entre pares (servidor compartido)")
    p.add_argument("--min-libre-gb", type=float, default=20.0,
                   help="parar limpiamente si en el disco quedarían menos GB libres (se reanuda después)")
    p.add_argument("--rehacer", action="store_true", help="volver a bajar los pares ya hechos")
    p.add_argument("--hf-cache", default=None, help="caché de HF compartida (por defecto <salida>/descarga/joan_hf_cache)")
    return p.parse_args(argv)


def ejecutar_descarga(desc, pares, rehacer=False, max_pares=None, pausa_seg=0.0, registro=print):
    """Baja los pares pendientes con un Descargador ya creado. Devuelve el resumen (descarga.json)."""
    base, salida = desc.base, desc.salida
    ruta_t = base / "tiempos_descarga.csv"
    previas = {}
    if ruta_t.exists():
        for r in comun.leer_csv(ruta_t):
            previas[r["par"]] = r
    else:
        comun.escribir_csv(ruta_t, [], CAMPOS)
    man = manifiesto.cargar(salida)
    man["formatos"], man["max_dataset_mb"] = list(desc.formatos), desc.max_mb
    man["incluir_grandes"] = desc.incluir_grandes
    hechos = set() if rehacer else {par for par, r in previas.items()
                                    if r.get("estado_descarga") == "completa"
                                    or (r.get("estado_joan") in JOAN_HECHO and r.get("estado_agente") in AGENTE_HECHO
                                        and par in man["pares"] and not man["pares"][par].get("faltan"))}
    pendientes = [q for q in pares if q["par"] not in hechos]
    if max_pares is not None:
        pendientes = pendientes[:max_pares]
    registro(f"Descarga en {salida}: {len(pares)} pares; ya hechos {len(hechos)}; ahora {len(pendientes)}.\n"
             f"  Formatos de Joan: {', '.join(desc.formatos)}; tope {desc.max_mb:g} MB; mínimo libre "
             f"{desc.min_libre_gb:g} GB (ahora {comun.libre_gb(salida):.1f} GB); caché de HF: {desc.cache_hf}")
    aviso = rutas.aviso_base(desc.cache_hf, desc.largas)
    if aviso:
        registro("  " + aviso)
    inicio, parado = time.time(), None
    for k, q in enumerate(pendientes, 1):
        par = q["par"]
        registro(f"== [{k}/{len(pendientes)}] {par}: {q['repo']} {q['version_a'][:7]} -> {q['version_b'][:7]}")
        entrada = {}
        try:
            fila = desc.descargar_par(q, entrada)
        except ParadoPorEspacio as e:
            parado = str(e)
            registro(f"   PARADO POR ESPACIO: {e}. Este par no se guarda; al relanzar se repite.")
            break
        man["pares"][par] = entrada
        manifiesto.guardar(salida, man)
        with open(ruta_t, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=CAMPOS, extrasaction="ignore").writerow(fila)
        registro(f"   Joan {fila.get('estado_joan')}: {fila.get('seg_joan', 0) or 0:.1f} s, "
                 f"{int(fila.get('bytes_joan') or 0) / 1e6:.1f} MB | agente {fila.get('estado_agente')}: "
                 f"{fila.get('seg_agente', 0) or 0:.1f} s, {int(fila.get('bytes_agente') or 0) / 1e6:.1f} MB "
                 f"(+{int(fila.get('bytes_enlazados_agente') or 0) / 1e6:.1f} MB enlazados) | "
                 f"descarga {fila.get('estado_descarga')}")
        for falta in entrada.get("faltan", [])[:5]:
            registro(f"   falta: {falta}")
        if fila.get("estado_descarga") == "ruta_larga":
            registro(f"   NO SE BAJA: {fila['error']}")
        if pausa_seg and k < len(pendientes):
            time.sleep(pausa_seg)
    manifiesto.guardar(salida, man)

    ultimas = {}
    for r in comun.leer_csv(ruta_t):
        ultimas[r["par"]] = r
    largas = sorted(((int(r.get("ruta_mas_larga") or 0), r["par"]) for r in ultimas.values()
                     if r.get("estado_descarga") == "ruta_larga"), reverse=True)
    resumen = {"salida": str(salida), "maquina": comun.maquina(), "fin": datetime.now().isoformat(timespec="seconds"),
               "segundos_esta_vez": round(time.time() - inicio, 1), "parado_por_espacio": parado,
               "pares": len(pares),
               "pares_completos": sum(1 for r in ultimas.values() if r.get("estado_descarga") == "completa"),
               "estados_descarga": _contar(ultimas.values(), "estado_descarga"),
               "estados_joan": _contar(ultimas.values(), "estado_joan"),
               "estados_agente": _contar(ultimas.values(), "estado_agente"),
               "pares_ruta_larga": [p for _, p in largas],
               "formatos_joan": list(desc.formatos), "max_dataset_mb": desc.max_mb,
               "caché_hf": str(desc.cache_hf)}
    try:
        import huggingface_hub
        resumen["huggingface_hub"] = huggingface_hub.__version__
        from importlib.metadata import version
        resumen["hf_xet"] = version("hf_xet")
    except Exception:
        pass
    return resumen


def _contar(filas, clave):
    out = {}
    for r in filas:
        out[r.get(clave) or ""] = out.get(r.get(clave) or "", 0) + 1
    return dict(sorted(out.items()))


def main(argv=None):
    """`python -m mlevol descargar …` (y servidor/descargar_pares.py). Devuelve el código de salida."""
    bloqueador.instalar()                                  # antes de importar nada que no sea estándar
    args = argumentos(argv)
    salida = Path(args.salida).resolve() if args.salida else rutas.salida_por_defecto().resolve()
    salida.mkdir(parents=True, exist_ok=True)
    cache = comun.preparar_entorno(salida, args.hf_cache, sin_conexion=False, bajo_consumo=True)
    comun.registrar_salida(salida / "descarga" / "registro_descarga.txt")
    rutas.preparar_sys_path(joan=False)

    from agente.util import cargar_env
    log = logging.getLogger("agente_c100")                # como cli.configurar_logging (sin importar cli)
    log.handlers.clear()
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(manejador)
    log.setLevel(logging.INFO)
    log.propagate = False
    for nombre in ("httpx", "httpcore", "httpx2"):
        logging.getLogger(nombre).setLevel(logging.WARNING)
    cargar_env()                                         # HF_TOKEN de mlevol/.env o ./.env (no se muestra)

    pares = preparar_pares(salida, args.pares, args.versiones)
    formatos = tuple(x.strip() for x in args.formatos.split(",")) if args.formatos else None
    desc = Descargador(salida, formatos, args.max_dataset_mb, args.incluir_grandes, args.min_libre_gb)
    print(f"Caché de HF compartida: {cache}")
    resumen = ejecutar_descarga(desc, pares, args.rehacer, args.max_pares, args.pausa_seg)
    cargados, prohibidos = bloqueador.modulos_cargados()
    resumen.update(bloqueador_imports=list(bloqueador.BLOQUEADOS), modulos_no_estandar_cargados=cargados,
                   modulos_prohibidos_cargados=prohibidos, argumentos=vars(args))
    (desc.base / "descarga.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{'=' * 70}\n  DESCARGA: {salida}\n{'=' * 70}")
    print(f"  Pares completos: {resumen['pares_completos']} de {len(pares)}; descarga {resumen['estados_descarga']}")
    print(f"  Joan {resumen['estados_joan']}; agente {resumen['estados_agente']}")
    for nombre, (b, n) in (("descarga/joan_hf_cache", comun.tamano(cache)),
                           ("descarga/joan_arboles", comun.tamano(desc.arboles)),
                           ("agente/cache", comun.tamano(desc.config.CACHE))):
        print(f"  {nombre:<26} {b / 1e6:10.1f} MB  {n:7d} archivos")
    print(f"  Módulos no estándar cargados: {', '.join(cargados)}")
    codigo = 0
    if resumen["pares_ruta_larga"]:
        print(f"  RUTAS LARGAS: {len(resumen['pares_ruta_larga'])} pares no se bajaron "
              f"({', '.join(resumen['pares_ruta_larga'][:10])}). Usa una --salida más corta (p. ej. C:/mlv/x), "
              f"define {rutas.VARIABLE_SALIDA} o activa LongPathsEnabled en Windows.")
        codigo = 2
    if resumen["parado_por_espacio"]:
        print(f"  PARADO POR ESPACIO ({resumen['parado_por_espacio']}). Libera disco y vuelve a lanzar.")
        codigo = codigo or 2
    if prohibidos:
        print(f"  ERROR: se cargaron módulos prohibidos: {', '.join(prohibidos)}")
        return 4
    print(f"  Sin numpy, pandas, pyarrow, scipy, sklearn, duckdb ni módulos de Joan en sys.modules.\n{'=' * 70}")
    return codigo
