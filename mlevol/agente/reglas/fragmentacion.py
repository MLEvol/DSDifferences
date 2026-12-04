"""Fragmentación (C700 en la v0.1) según el diagrama "MultiFile Management": C710, C610, C720 (anotado) y filas nuevas."""

import csv
import json
import logging
import os
import re
from collections import Counter, defaultdict

from agente.config import BYTES_CABECERA, COD, EXT_TABLA, FRAGMENTOS, MAX_COMPARACIONES, MAX_MB_FILAS, REORG, UMBRAL_REPETIDAS
from agente.hf.cache import dir_version
from agente.hf.cliente import _hf
from agente.recoleccion.metadatos import detectar_separador
from agente.util import _txt, extension, leer_texto
from agente.reglas.base import Contexto, Regla

log = logging.getLogger("agente_c100")


def patron_archivo(ruta):
    """Archivos que solo se distinguen por números son trozos de lo mismo:
    data/train-00000-of-00003.parquet y data/train-00001-of-00003.parquet -> data/train-#-of-#."""
    ext = extension(ruta)
    sin_ext = ruta[: len(ruta) - len(ext)] if ruta.lower().endswith(ext) else ruta
    return re.sub(r"\d+", "#", sin_ext)


def sin_extension(ruta):
    """Ruta sin la extensión (para ver cambios solo de formato)."""
    ext = extension(ruta)
    return ruta[: len(ruta) - len(ext)] if ruta.lower().endswith(ext) else ruta


def _abrir_dato(par, lado, h, ruta, fs_cache):
    """Abre un archivo de datos sin bajarlo entero: primero mira cache/<par>/<lado>/datos/,
    si no, lo lee por partes desde Hugging Face (solo los bytes que se piden)."""
    local = dir_version(par, lado) / "datos" / ruta
    if local.exists():
        return open(local, "rb")
    if "fs" not in fs_cache:
        from huggingface_hub import HfFileSystem
        fs_cache["fs"] = HfFileSystem(token=os.environ.get("HF_TOKEN") or None)
    return fs_cache["fs"].open(f"datasets/{h['inv']['repo']}@{h['inv']['sha']}/{ruta}", "rb", block_size=256 * 1024)


def leer_columnas(par, lado, h, ruta, fs_cache):
    """Nombres de las columnas de un archivo de datos, o None si no se pueden leer.
    CSV/TSV: primera línea. Parquet: el esquema del final del archivo (unos KB). JSONL/JSON: claves del
    primer registro. Con reintentos si Hugging Face limita las peticiones."""
    try:
        return _hf(_leer_columnas, par, lado, h, ruta, fs_cache)
    except Exception:
        return None


def _leer_columnas(par, lado, h, ruta, fs_cache):
    ext = extension(ruta)
    if ext in (".csv", ".tsv"):
        txt = (h["inv"].get("cabeceras") or {}).get(ruta)
        if txt is None:
            with _abrir_dato(par, lado, h, ruta, fs_cache) as f:
                txt = f.read(BYTES_CABECERA).decode("utf-8", errors="replace")
        lineas = txt.lstrip("﻿").splitlines()
        if not lineas:
            return None
        sep = "\t" if ext == ".tsv" else (detectar_separador(txt) or ",")
        return [c.strip() for c in next(csv.reader([lineas[0]], delimiter=sep))]
    if ext == ".parquet":
        import pyarrow.parquet as pq
        with _abrir_dato(par, lado, h, ruta, fs_cache) as f:
            return [n for n in pq.read_schema(f).names if not n.startswith("__index_level_")]
    if ext in (".jsonl", ".json"):
        with _abrir_dato(par, lado, h, ruta, fs_cache) as f:
            txt = f.read(512 * 1024).decode("utf-8", errors="replace").lstrip("﻿").lstrip()
        dec = json.JSONDecoder()
        if txt.startswith("["):
            obj, _ = dec.raw_decode(txt[1:].lstrip())
        else:
            obj, _ = dec.raw_decode(txt)      # JSONL, o .json con un registro por línea
        return sorted(obj) if isinstance(obj, dict) else None
    return None


def _leer_tabla(par, lado, h, ruta, fs_cache):
    """El archivo entero como DataFrame (solo para comprobar filas repetidas, con el tope MAX_MB_FILAS)."""
    import pandas as pd
    local = dir_version(par, lado) / "datos" / ruta
    if not local.exists():
        from huggingface_hub import hf_hub_download
        _hf(hf_hub_download, h["inv"]["repo"], ruta, repo_type="dataset", revision=h["inv"]["sha"],
                        token=os.environ.get("HF_TOKEN") or None, local_dir=dir_version(par, lado) / "datos")
    ext = extension(ruta)
    if ext == ".parquet":
        return pd.read_parquet(local)
    if ext == ".jsonl":
        return pd.read_json(local, lines=True)
    if ext == ".json":
        try:
            return pd.read_json(local)
        except ValueError:
            return pd.read_json(local, lines=True)
    sep = "\t" if ext == ".tsv" else (detectar_separador(leer_texto(local, 4096)) or ",")
    return pd.read_csv(local, sep=sep, dtype=str, keep_default_na=False)


def filas_repetidas(par, lado, h, pequenos, grandes, fs_cache):
    """Parte de las filas (distintas) de los archivos 'pequenos' que también están en 'grandes'.
    None si no se pudo comprobar (archivos demasiado grandes o sin pandas)."""
    try:
        import pandas as pd
    except ImportError:
        return None
    tam = {a["ruta"]: (a.get("tam") or 0) for a in h["datos"]}
    if sum(tam.get(r, 0) for r in pequenos) > MAX_MB_FILAS * 1e6:
        return None
    try:
        dp = pd.concat([_leer_tabla(par, lado, h, r, fs_cache) for r in pequenos], ignore_index=True)
        dp = dp.set_axis(list(map(str, dp.columns)), axis=1)
        cols = sorted(dp.columns)
        hp = set(pd.util.hash_pandas_object(dp[cols].astype(str), index=False))
        if not hp:
            return None
        vistos, leidos = set(), 0
        for r in sorted(grandes, key=lambda x: tam.get(x, 0)):
            if leidos + tam.get(r, 0) > MAX_MB_FILAS * 1e6:
                break
            dg = _leer_tabla(par, lado, h, r, fs_cache)
            dg = dg.set_axis(list(map(str, dg.columns)), axis=1)
            if sorted(dg.columns) != cols:
                continue
            vistos |= set(pd.util.hash_pandas_object(dg[cols].astype(str), index=False)) & hp
            leidos += tam.get(r, 0)
        if not leidos:
            return None
        return len(vistos) / len(hp)
    except Exception as e:
        log.info(f"    no se pudieron comprobar filas repetidas en {pequenos[0]}: {type(e).__name__}")
        return None


def columnas_version(par, lado, h, fs_cache):
    """{patrón: columnas} de los archivos tabulares de una versión. Se lee un archivo por patrón y se
    guarda en cache/<par>/<lado>/columnas.json."""
    ruta_cache = dir_version(par, lado) / "columnas.json"
    try:
        guardado = json.loads(ruta_cache.read_text(encoding="utf-8")) if ruta_cache.exists() else {}
    except Exception:
        guardado = {}
    por_patron = defaultdict(list)
    for a in h["datos"]:
        if extension(a["ruta"]) in EXT_TABLA:
            por_patron[patron_archivo(a["ruta"])].append(a)
    cols, nuevo = {}, False
    for p, archivos in por_patron.items():
        rep = sorted(x["ruta"] for x in archivos)[0]
        if rep not in guardado:
            guardado[rep] = leer_columnas(par, lado, h, rep, fs_cache)
            nuevo = True
        cols[p] = guardado[rep]
    if nuevo:
        ruta_cache.write_text(json.dumps(guardado, ensure_ascii=False, indent=1), encoding="utf-8")
    return por_patron, cols


def tablas_version(por_patron, cols):
    """Agrupa los patrones por conjunto de columnas: cada grupo es UNA tabla repartida en archivos.
    Un patrón sin columnas leídas queda como su propia tabla ("columnas sin comprobar")."""
    grupos = defaultdict(list)
    for p in sorted(por_patron):
        c = cols.get(p)
        grupos[frozenset(c) if c else ("?", p)].append(p)
    return grupos


def regla_fragmentacion(par, hA, hB):
    """Storage › Fragmentation (C700). Devuelve (cambios, resumen):
      - cambios: reorganizacion con subtipo resharding (C710: la misma tabla, con las mismas columnas, repartida en
        otros archivos) o renombrado (C610: los archivos solo cambian de nombre o de carpeta con el mismo contenido),
        y 'fragmentos' (archivos con las mismas columnas que solo se añaden o se quitan: filas nuevas o
        eliminadas, C421/C422 de Joan);
      - resumen: cómo queda cada versión (tablas, archivos, ignorados por filas repetidas) y, en la clave
        "vertical", las tablas con columnas distintas (C720: no se unen y no sale)."""
    fs_cache = {}
    pa, ca = columnas_version(par, "A", hA, fs_cache)
    pb, cb = columnas_version(par, "B", hB, fs_cache)
    ga, gb = tablas_version(pa, ca), tablas_version(pb, cb)

    def archivos(por_patron, patrones):
        return sorted(x["ruta"] for p in patrones for x in por_patron[p])

    # Emparejar las tablas de A y B: por columnas; si no, por nombres de archivo en común
    # (una tabla que cambia de columnas sigue siendo la misma tabla: eso es de la herramienta de Joan).
    pares_t, libres_b = [], set(gb)
    for k in ga:
        if k in gb:
            pares_t.append((k, k)); libres_b.discard(k)
    for k in ga:
        if any(k == x for x, _ in pares_t):
            continue
        stems_a = {sin_extension(r) for r in archivos(pa, ga[k])}
        mejor = max(libres_b, key=lambda kb: len(stems_a & {sin_extension(r) for r in archivos(pb, gb[kb])}), default=None)
        if mejor is not None and stems_a & {sin_extension(r) for r in archivos(pb, gb[mejor])}:
            pares_t.append((k, mejor)); libres_b.discard(mejor)
    solo_a = [k for k in ga if not any(k == x for x, _ in pares_t)]
    solo_b = list(libres_b)

    # Filas repetidas -> se ignora el archivo (o patrón) más pequeño. Solo en las tablas que cambian
    # de archivos: si una tabla tiene los mismos archivos en A y en B, da igual cuál se ignore.
    def resolver(lado, h, por_patron, patrones):
        tam = {a["ruta"]: (a.get("tam") or 0) for a in h["datos"]}
        vivos = sorted(patrones, key=lambda p: sum(tam.get(r, 0) for r in archivos(por_patron, [p])))
        ignorados, notas, n = [], [], 0
        for p in list(vivos):
            otros = [q for q in vivos if q != p and q not in ignorados]
            if not otros or p in ignorados or n >= MAX_COMPARACIONES:
                continue
            grande = max(otros, key=lambda q: sum(tam.get(r, 0) for r in archivos(por_patron, [q])))
            n += 1
            frac = filas_repetidas(par, lado, h, archivos(por_patron, [p]), archivos(por_patron, [grande]), fs_cache)
            if frac is None:
                notas.append(f"{p}: filas repetidas sin comprobar (archivos grandes o ilegibles)")
            elif frac >= UMBRAL_REPETIDAS:
                ignorados.append(p)
                notas.append(f"{p}: {frac:.0%} de sus filas están en {grande} -> se ignora (el más pequeño)")
        return [p for p in patrones if p not in ignorados], ignorados, notas

    cambios, resumen = [], {"A": [], "B": [], "vertical": [], "nuevas": []}
    for ka, kb in pares_t:
        fa_, fb_ = archivos(pa, ga[ka]), archivos(pb, gb[kb])
        if {sin_extension(r) for r in fa_} == {sin_extension(r) for r in fb_}:
            continue                    # mismos archivos (el formato lo mira la regla de formato: C621/C622)
        vivos_a, ign_a, notas_a = resolver("A", hA, pa, ga[ka]) if len(ga[ka]) > 1 else (ga[ka], [], [])
        vivos_b, ign_b, notas_b = resolver("B", hB, pb, gb[kb]) if len(gb[kb]) > 1 else (gb[kb], [], [])
        fa_, fb_ = archivos(pa, vivos_a), archivos(pb, vivos_b)
        sa, sb = {sin_extension(r) for r in fa_}, {sin_extension(r) for r in fb_}
        resumen["A"] += notas_a; resumen["B"] += notas_b
        if sa == sb:
            continue
        ida = {a["ruta"]: a.get("id") for a in hA["datos"]}
        idb = {b["ruta"]: b.get("id") for b in hB["datos"]}
        ha_, hb_ = Counter(ida.get(r) for r in fa_ if ida.get(r)), Counter(idb.get(r) for r in fb_ if idb.get(r))
        ruta_por_id_b = {idb.get(r): r for r in fb_ if idb.get(r)}
        renombrados = [r for r in fa_ if ida.get(r) in ruta_por_id_b and ruta_por_id_b[ida.get(r)] != r]
        nuevos_ids, quitados_ids = set(hb_) - set(ha_), set(ha_) - set(hb_)
        hay_ids = bool(ha_ and hb_)
        cols = ca.get(ga[ka][0]) or cb.get(gb[kb][0])
        desc_tabla = (f"tabla con columnas {_txt(set(cols), 5)}" if cols else f"archivos {ga[ka][0]} (columnas sin comprobar)")
        detalle = f"{len(fa_)} → {len(fb_)} archivos"
        if renombrados:
            detalle += f"; {len(renombrados)} cambian de nombre con el mismo contenido (p. ej. {renombrados[0]})"
        # Se decide por los NOMBRES (21-nov, P03): un archivo que sigue con el mismo nombre pero cambia de
        # contenido es un cambio de datos (herramienta de Joan), no de fragmentación.
        n_nuevos, n_quitados = sorted(sb - sa), sorted(sa - sb)
        if n_nuevos and not n_quitados and not renombrados:
            tipo, interes = FRAGMENTOS, f"no: son filas nuevas ({COD['filas_anadidas']}, herramienta de Joan)"
            detalle += (f"; solo se añade{'n' if len(n_nuevos) != 1 else ''} {len(n_nuevos)} archivo"
                        f"{'s' if len(n_nuevos) != 1 else ''} (p. ej. {n_nuevos[0]})")
        elif n_quitados and not n_nuevos and not renombrados:
            tipo, interes = FRAGMENTOS, f"no: son filas eliminadas ({COD['filas_eliminadas']}, herramienta de Joan)"
            detalle += (f"; solo se quita{'n' if len(n_quitados) != 1 else ''} {len(n_quitados)} archivo"
                        f"{'s' if len(n_quitados) != 1 else ''} (p. ej. {n_quitados[0]})")
        else:
            tipo, interes = REORG, "sí"
            if hay_ids and (nuevos_ids or quitados_ids):
                detalle += f"; {len(nuevos_ids)} archivos con contenido nuevo y {len(quitados_ids)} que ya no están"
        # (4-dic, v0.1) si todo lo que cambia son archivos renombrados con el mismo contenido, es C610 (Storage
        # location: Filename, Path); si las filas se reparten de otra forma, C710 (Horizontal)
        ren_b = {sin_extension(ruta_por_id_b[ida.get(r)]) for r in renombrados}
        ren_a = {sin_extension(r) for r in renombrados}
        solo_renombrado = tipo == REORG and renombrados and set(n_quitados) <= ren_a and set(n_nuevos) <= ren_b
        subtipo = "filas" if tipo == FRAGMENTOS else "renombrado" if solo_renombrado else "resharding"
        cod_reorg = COD["ubicacion"] if subtipo == "renombrado" else COD["horizontal"]
        cambios.append({"elemento": tipo, "subtipo": subtipo,
                        "descripcion": (f"{'Ubicación' if subtipo == 'renombrado' else 'Fragmentación horizontal'} "
                                        f"({cod_reorg}) de la {desc_tabla}: {detalle}" if tipo == REORG
                                        else f"Misma tabla con archivos añadidos o quitados ({desc_tabla}): {detalle}. "
                                             f"El diagrama MultiFile los une en una tabla, así que no es fragmentación "
                                             f"sino filas nuevas o eliminadas"),
                        "valor_A": _txt(set(fa_), 4), "valor_B": _txt(set(fb_), 4),
                        "evidencia": "lista de archivos y columnas de cada archivo", "archivo": "(inventario)",
                        "origen": "regla", "interes_c100": interes})

    # Columnas distintas (diagrama: ✗) -> C720 / tabla con otras columnas: no sale, solo se anota
    for lado, por_patron, grupos, cols_, solo in (("A", pa, ga, ca, solo_a), ("B", pb, gb, cb, solo_b)):
        con_cols = [k for k in grupos if not (isinstance(k, tuple) and k and k[0] == "?")]
        if len(con_cols) > 1:
            resumen["vertical"].append(f"versión {lado}: {len(con_cols)} tablas con columnas distintas "
                                   f"(fragmentación vertical o tablas distintas: no se unen y no sale)")
        otro_vacio = not (gb if lado == "A" else ga)
        for k in sorted(solo, key=lambda k: archivos(por_patron, grupos[k])[0]):   # orden fijo (libres_b es un set)
            r = archivos(por_patron, grupos[k])
            n = f"{len(r)} archivo{'s' if len(r) != 1 else ''}, p. ej. {r[0]}"
            if otro_vacio:   # (21-nov, N05) la otra versión no tenía datos tabulares: no hay con qué unirla
                otro = "B" if lado == "A" else "A"
                resumen["nuevas"].append(f"tabla solo en {lado} ({n}): en {otro} no había archivos tabulares, "
                                         f"así que son filas {'nuevas (' + COD['filas_anadidas'] + ')' if lado == 'B' else 'eliminadas (' + COD['filas_eliminadas'] + ')'}")
                continue
            resumen["vertical"].append(f"tabla solo en {lado} ({n}): "
                                   + ("columnas sin comprobar, se trata como tabla aparte" if isinstance(k, tuple)
                                      else "otras columnas, no sale"))
    for lado, por_patron, grupos in (("A", pa, ga), ("B", pb, gb)):
        for k, pats in grupos.items():
            r = archivos(por_patron, pats)
            cols = ca.get(pats[0]) if lado == "A" else cb.get(pats[0])
            resumen[lado].append(f"{len(r)} archivo{'s' if len(r) != 1 else ''} ({', '.join(sorted({extension(x) for x in r}))})"
                                 f" — columnas: {_txt(set(cols), 6) if cols else 'sin comprobar'}"
                                 f" — p. ej. {r[0]}")
    return cambios, resumen


class ReglaFragmentacion(Regla):
    """Fragmentación (20-nov) con el diagrama MultiFile (C710/C610 en la v0.1)."""
    nombre = "fragmentacion"

    def aplicar(self, ctx: Contexto) -> Contexto:
        par, cambios = ctx.par, ctx.cambios
        # REGLA (20-nov): fragmentación según el diagrama MultiFile. La reorganización de arriba (grupo D) ya da
        # C710/C610; esta regla además mira las columnas de cada archivo y las filas repetidas.
        try:
            frag, frag_resumen = regla_fragmentacion(par, ctx.hA, ctx.hB)
        except Exception as e:
            log.info(f"  [{par}] no se pudo analizar la fragmentación: {type(e).__name__}: {e}")
            frag, frag_resumen = [], {"A": [], "B": [], "vertical": [], "error": f"{type(e).__name__}: {e}"}
        for c in frag:
            # si la regla de reorganización ya vio el mismo caso (mismo código), se suma a su descripción
            if c["elemento"] == REORG:
                cod = "renombrado" if c["subtipo"] == "renombrado" else "fila"
                existente = next((x for x in cambios if x["elemento"] == REORG and x.get("subtipo") != "no_tabular"
                                  and (x.get("subtipo") == "renombrado") == (cod == "renombrado")), None)
                if existente:
                    existente["descripcion"] = f"{existente['descripcion']}. {c['descripcion']}"
                    continue
            cambios.append(c)
        ctx.frag_resumen = frag_resumen
        return ctx
