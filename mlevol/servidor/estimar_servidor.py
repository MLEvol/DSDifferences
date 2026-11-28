#!/usr/bin/env python3
"""
Estimación para el servidor (correo de Alberto del 14-nov, opciones a y b).

Con una muestra aleatoria de datasets de Hugging Face, y SIN descargar ningún archivo
(solo se pide a la API la lista de commits, de tags y de archivos con su tamaño), mide:

  1. Cuántas versiones tiene cada dataset (commits y tags).
  2. Cuántos pares de versiones saldrían según lo que cuente como "versión":
       - cada commit,
       - solo los tags,
       - solo los commits que cambian metadatos (o datos, para la herramienta de Joan).
  3. Cuánto pesan los archivos que no son de datos (opción b) y los de datos (herramienta de Joan).
  4. En qué parte de los pares cambian los metadatos: es el máximo de pares que necesitarían el modelo.
  5. Cuántas peticiones hacen falta y cuánto tarda cada dataset.

Qué es metadato y qué es dato se decide con las mismas reglas del agente (clasificar_metadatos).

Uso, desde la carpeta del agente (Git Bash):
    cd ~/Documents/agente_c100
    source venv/Scripts/activate
    python -u servidor/estimar_servidor.py --prueba     # prueba rápida (unos minutos)
    python -u servidor/estimar_servidor.py              # la estimación de verdad

No hace falta "| tee": la salida de pantalla se guarda sola en el registro.
Se puede cortar con Ctrl+C y volver a lanzar: lo ya medido se guarda en cache/ y no se repite.
Todo se genera en servidor/resultados/ (con --prueba, en servidor/resultados/prueba/):
    estimar_servidor.txt    registro de lo que sale en pantalla (estimar_prueba.txt con --prueba)
    estimacion.md           el informe
    datasets_medidos.csv    una fila por dataset de la muestra
    pares_medidos.csv       una fila por par de versiones comparado
    lista_datasets.csv      todos los datasets públicos de Hugging Face (id, fechas, descargas, likes)
    muestra.csv             los datasets elegidos al azar
    cache/                  lo medido de cada dataset (un .json por dataset)
"""
import argparse
import csv
import json
import math
import os
import random
import statistics as st
import sys
import re
import time
from collections import Counter
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import agente_c100 as ag  # noqa: E402  (mismas reglas de metadatos que el agente)

LLAMADAS = {"n": 0}
CLASES = ("meta", "datos", "otro", "oculto")
# Formatos tabulares de la herramienta de Joan (config/formats.toml, rama feature/one-dataset-per-repo)
FORMATOS_TABULARES = (".csv", ".tsv", ".parquet", ".jsonl", ".json")
HORAS_VERSION = 24          # Alberto (16-nov): commits separados por 24 h o más son versiones distintas
MAX_DATASET_MB = 500        # Alberto (16-nov) y valor por defecto de Joan: suma de las dos versiones


class SinAcceso(Exception):
    pass


class NoExiste(Exception):
    pass


# ================================================================================
# llamadas a la API con reintentos
# ================================================================================
def crear_api():
    from huggingface_hub import HfApi
    return HfApi(token=os.environ.get("HF_TOKEN") or None)


def _estado(e):
    return getattr(getattr(e, "response", None), "status_code", None)


def api_call(f):
    """Llama a f() reintentando si Hugging Face limita las peticiones (429) o falla la red."""
    espera = 10
    for intento in range(7):
        LLAMADAS["n"] += 1
        try:
            return f()
        except (SinAcceso, NoExiste):
            raise
        except Exception as e:
            cod, nombre = _estado(e), type(e).__name__
            if nombre in ("RepositoryNotFoundError", "RevisionNotFoundError", "EntryNotFoundError") or cod == 404:
                raise NoExiste(nombre) from e
            if nombre == "GatedRepoError" or cod in (401, 403):
                raise SinAcceso(f"{nombre} {cod or ''}".strip()) from e
            reintentar = cod == 429 or (cod is not None and cod >= 500) or any(
                s in nombre for s in ("Connect", "Timeout", "Remote", "Protocol", "ReadError", "Network"))
            if not reintentar or intento == 6:
                raise
            pausa = espera
            try:
                pausa = float(e.response.headers.get("Retry-After")) + 1
            except Exception:
                pass
            print(f"      {nombre} {cod or ''}: espero {pausa:.0f} s y reintento", flush=True)
            time.sleep(pausa)
            espera = min(espera * 2, 600)


# ================================================================================
# 1. lista de todos los datasets y muestra aleatoria
# ================================================================================
def _fecha(x):
    return x.isoformat()[:10] if hasattr(x, "isoformat") else (str(x)[:10] if x else "")


def listar(api, ruta, limite=None):
    print(f"\n== 1. Lista de datasets públicos de Hugging Face{f' (solo {limite}, prueba)' if limite else ''}")
    print("   Puede tardar bastante (hay cientos de miles). Si se corta, vuelve a lanzar el script.")
    tmp, t0, n = ruta.with_suffix(".tmp"), time.time(), 0
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "creado", "modificado", "descargas", "likes", "gated", "disabled"])
        it = api.list_datasets(limit=limite) if limite else api.list_datasets()
        for d in it:
            w.writerow([d.id, _fecha(getattr(d, "created_at", None)), _fecha(getattr(d, "last_modified", None)),
                        getattr(d, "downloads", ""), getattr(d, "likes", ""), getattr(d, "gated", ""),
                        getattr(d, "disabled", "")])
            n += 1
            if n % 20000 == 0:
                print(f"   {n:,} datasets ({(time.time() - t0) / 60:.1f} min)", flush=True)
    tmp.replace(ruta)
    print(f"   Total: {n:,} datasets en {(time.time() - t0) / 60:.1f} min -> {ruta}")


def elegir_muestra(ruta_lista, ruta_muestra, n, semilla):
    with open(ruta_lista, newline="", encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f) if str(r.get("disabled", "")).lower() != "true"]
    params = {"n": n, "semilla": semilla, "total": len(filas)}
    meta = ruta_muestra.with_suffix(".json")
    if ruta_muestra.exists() and meta.exists() and json.loads(meta.read_text(encoding="utf-8")) == params:
        with open(ruta_muestra, newline="", encoding="utf-8") as f:
            return [r["id"] for r in csv.DictReader(f)], len(filas)
    elegidos = random.Random(semilla).sample(filas, min(n, len(filas)))
    with open(ruta_muestra, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(elegidos)
    meta.write_text(json.dumps(params), encoding="utf-8")
    print(f"\n== 2. Muestra: {len(elegidos)} datasets al azar (semilla {semilla}) de {len(filas):,}")
    return [r["id"] for r in elegidos], len(filas)


# ================================================================================
# 2. medir cada dataset
# ================================================================================
def arbol(api, repo, rev, tope):
    """Lista de archivos de una versión (ruta, tamaño, hash). No descarga nada."""
    def leer():
        out, truncado = [], False
        for it in api.list_repo_tree(repo, repo_type="dataset", revision=rev, recursive=True):
            if type(it).__name__ != "RepoFile":
                continue
            if len(out) >= tope:
                truncado = True
                break
            lfs = getattr(it, "lfs", None)
            sha256 = (lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)) if lfs else None
            out.append({"ruta": it.path, "tam": getattr(it, "size", None) or 0,
                        "id": sha256 or getattr(it, "blob_id", None)})
        return out, truncado
    return api_call(leer)


def clases(archivos, otra=None):
    """meta (como en el agente), oculto (.gitattributes…), otro (scripts, tokenizadores, pesos) o datos."""
    meta = set(ag.clasificar_metadatos(archivos, otra))
    c = {}
    for a in archivos:
        r = a["ruta"]
        if r in meta:
            c[r] = "meta"
        elif ag.es_oculto(r):
            c[r] = "oculto"
        elif ag.es_codigo(r) or ag.es_ajeno(r):
            c[r] = "otro"
        else:
            c[r] = "datos"
    return c


def volumen(archivos):
    c = clases(archivos)
    v = {k: 0 for k in CLASES}
    n = {k: 0 for k in CLASES}
    for a in archivos:
        v[c[a["ruta"]]] += a["tam"]
        n[c[a["ruta"]]] += 1
    return v, n


def comparar(A, B):
    """Qué cambió de A a B por clase: archivos añadidos, eliminados o con otro contenido, y los bytes
    que habría que bajar de B (solo contenido que no estaba ya en A, aunque cambie de nombre)."""
    ca, cb = clases(A, B), clases(B, A)
    id_a = {a["ruta"]: a["id"] for a in A}
    ids_a = set(id_a.values())
    rutas_b = {b["ruta"] for b in B}
    r = {k: {"cambiados": 0, "bytes": 0} for k in CLASES}
    for b in B:
        if id_a.get(b["ruta"]) != b["id"]:
            k = cb[b["ruta"]]
            r[k]["cambiados"] += 1
            if b["id"] not in ids_a:
                r[k]["bytes"] += b["tam"]
    for ruta in id_a:
        if ruta not in rutas_b:
            r[ca[ruta]]["cambiados"] += 1
    return r


def medir_dataset(api, repo, args):
    t0, c0 = time.time(), LLAMADAS["n"]
    rnd = random.Random(f"{args.semilla}-{repo}")

    commits = api_call(lambda: list(api.list_repo_commits(repo, repo_type="dataset")))
    shas = [c.commit_id for c in reversed(commits)]          # del más viejo al más nuevo
    pos = {s: i for i, s in enumerate(shas)}
    refs = api_call(lambda: api.list_repo_refs(repo, repo_type="dataset"))
    tags = list(getattr(refs, "tags", None) or [])

    # los tags anotados dan el SHA del objeto tag, no el del commit: se resuelve con dataset_info
    tags_ok = []
    for t in tags:
        s = t.target_commit
        if s not in pos:
            try:
                s = api_call(lambda: api.dataset_info(repo, revision=t.name)).sha
            except (NoExiste, SinAcceso):
                s = None
        if s in pos:
            tags_ok.append((pos[s], t.name, s))
    vistos, tags_ord = set(), []
    for _, nombre, s in sorted(tags_ok):                    # varios tags en el mismo commit cuentan una vez
        if s not in vistos:
            vistos.add(s)
            tags_ord.append((nombre, s))

    arboles = {}

    def get(s):
        if s not in arboles:
            arboles[s] = arbol(api, repo, s, args.max_archivos)
        return arboles[s]

    ult, trunc_ult = get(shas[-1])
    vol, num = volumen(ult)

    pares = []
    idx = list(range(len(shas) - 1))
    for i in sorted(rnd.sample(idx, min(args.pares, len(idx)))):
        pares.append(("commit", i, shas[i], shas[i + 1]))
    tidx = list(range(len(tags_ord) - 1))
    for i in sorted(rnd.sample(tidx, min(args.pares, len(tidx)))):
        pares.append(("tag", i, tags_ord[i][1], tags_ord[i + 1][1]))

    medidos = []
    for tipo, i, a, b in pares:
        try:
            (A, ta), (B, tb) = get(a), get(b)
        except (NoExiste, SinAcceso) as e:
            medidos.append({"tipo": tipo, "indice": i, "a": a, "b": b, "error": type(e).__name__})
            continue
        c = comparar(A, B)
        fila = {"tipo": tipo, "indice": i, "a": a, "b": b, "truncado": ta or tb,
                "archivos_a": len(A), "archivos_b": len(B)}
        for k in CLASES:
            fila[f"{k}_cambiados"] = c[k]["cambiados"]
            fila[f"{k}_bytes"] = c[k]["bytes"]
        medidos.append(fila)

    return {
        "id": repo, "estado": "ok",
        "n_commits": len(shas), "n_tags": len(tags_ord), "n_tags_total": len(tags),
        "n_ramas": len(getattr(refs, "branches", None) or []),
        "primer_commit": _fecha(getattr(commits[-1], "created_at", None)) if commits else "",
        "ultimo_commit": _fecha(getattr(commits[0], "created_at", None)) if commits else "",
        "archivos_ultima": len(ult), "truncado_ultima": trunc_ult,
        **{f"bytes_{k}_ultima": vol[k] for k in CLASES},
        **{f"n_{k}_ultima": num[k] for k in CLASES},
        "pares": medidos, "arboles_listados": len(arboles),
        "segundos": round(time.time() - t0, 2), "llamadas": LLAMADAS["n"] - c0,
    }


def medir_muestra(api, ids, carpeta_cache, args):
    print(f"\n== 3. Medir {len(ids)} datasets (sin descargar archivos; Ctrl+C para parar y seguir otro día)")
    carpeta_cache.mkdir(parents=True, exist_ok=True)
    t0, nuevos = time.time(), 0
    for k, repo in enumerate(ids, 1):
        ruta = carpeta_cache / (repo.replace("/", "__") + ".json")
        if ruta.exists():
            previo = json.loads(ruta.read_text(encoding="utf-8"))
            if previo.get("estado") == "ok" or not args.reintentar_errores:
                continue
        try:
            r = medir_dataset(api, repo, args)
            msg = (f"{r['n_commits']} commits, {r['n_tags']} tags, {r['archivos_ultima']} archivos, "
                   f"{len(r['pares'])} pares, {r['segundos']:.1f} s")
        except SinAcceso as e:
            r, msg = {"id": repo, "estado": "sin_acceso", "detalle": str(e)}, "sin acceso (gated o privado)"
        except NoExiste as e:
            r, msg = {"id": repo, "estado": "no_existe", "detalle": str(e)}, "ya no existe"
        except KeyboardInterrupt:
            print("\n   Parado. Lo medido está guardado; vuelve a lanzar el script para seguir.")
            sys.exit(1)
        except Exception as e:
            r, msg = {"id": repo, "estado": "error", "detalle": f"{type(e).__name__}: {e}"[:300]}, \
                f"ERROR {type(e).__name__}"
        ruta.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        nuevos += 1
        print(f"   [{k}/{len(ids)}] {repo}: {msg}", flush=True)
    print(f"   {nuevos} datasets medidos en esta ejecución ({(time.time() - t0) / 60:.1f} min)")


# ================================================================================
# 2b. refinar (15-nov): versión = último commit del día / de la semana, y qué cambios de
#     metadatos son solo de la cabecera YAML del README (los resuelven las reglas, sin GPU)
# ================================================================================
def _norm(t):
    return re.sub(r"\s+", " ", t or "").strip()


def bajar_readme(repo, sha, carpeta):
    """README.md de una versión (None si no tiene). Se guarda en resultados/readme_cache/."""
    from huggingface_hub import hf_hub_download
    destino = carpeta / repo.replace("/", "__") / sha
    ruta = destino / "README.md"
    falta = destino / "_sin_readme"
    if ruta.exists():
        return ruta.read_text(encoding="utf-8", errors="replace")
    if falta.exists():
        return None
    try:
        api_call(lambda: hf_hub_download(repo, "README.md", repo_type="dataset", revision=sha,
                                         token=os.environ.get("HF_TOKEN") or None, local_dir=destino))
    except NoExiste:
        destino.mkdir(parents=True, exist_ok=True)
        falta.write_text("", encoding="utf-8")
        return None
    return ruta.read_text(encoding="utf-8", errors="replace")


def clasificar_cambio_meta(par, ra, rb):
    """¿El cambio de metadatos del par necesita el modelo?
    solo_cabecera: solo cambia la cabecera YAML del README y ningún otro archivo de metadatos (reglas).
    texto: cambia el texto del README (modelo).
    otros_archivos: el README no cambia, cambian otros archivos de metadatos (modelo, como cota).
    cabecera_y_otros: cambia solo la cabecera, pero también otros archivos de metadatos (modelo)."""
    if ra == rb:
        return "otros_archivos"
    ca, cb = ag.sin_cabecera(ra or ""), ag.sin_cabecera(rb or "")
    if _norm(ca) != _norm(cb):
        return "texto"
    return "solo_cabecera" if par.get("meta_cambiados", 0) <= 1 else "cabecera_y_otros"


def refinar(api, ids, carpeta_cache, carpeta_res, args):
    print("\n== 3b. Refinar: fechas de los commits, README de los pares donde cambian metadatos y formatos "
          "de los datos de la última versión")
    carpeta_readme = carpeta_res / "readme_cache"
    t0, hechos = time.time(), 0
    for k, repo in enumerate(ids, 1):
        ruta = carpeta_cache / (repo.replace("/", "__") + ".json")
        if not ruta.exists():
            continue
        d = json.loads(ruta.read_text(encoding="utf-8"))
        if d.get("estado") != "ok":
            continue
        pendientes = [p for p in d["pares"] if p["tipo"] == "commit" and "error" not in p
                      and p.get("meta_cambiados") and "cambio_meta" not in p]
        if "fechas_commits" in d and "formatos_ultima" in d and not pendientes:
            continue
        try:
            if "fechas_commits" not in d:
                commits = api_call(lambda: list(api.list_repo_commits(repo, repo_type="dataset")))
                d["fechas_commits"] = [_fecha_hora(c.created_at) for c in reversed(commits)]
            if "formatos_ultima" not in d:
                archivos, trunc = arbol(api, repo, None, args.max_archivos)
                c = clases(archivos)
                fmt = {}
                for a in archivos:
                    if c[a["ruta"]] == "datos":
                        e = ag.extension(a["ruta"])
                        fmt.setdefault(e, [0, 0])
                        fmt[e][0] += 1
                        fmt[e][1] += a["tam"]
                d["formatos_ultima"], d["formatos_truncado"] = fmt, trunc
            for p in pendientes:
                p["cambio_meta"] = clasificar_cambio_meta(p, bajar_readme(repo, p["a"], carpeta_readme),
                                                          bajar_readme(repo, p["b"], carpeta_readme))
        except (SinAcceso, NoExiste) as e:
            print(f"   [{k}/{len(ids)}] {repo}: {type(e).__name__}, se salta")
            continue
        except KeyboardInterrupt:
            print("\n   Parado. Lo hecho está guardado; vuelve a lanzar con --refinar para seguir.")
            sys.exit(1)
        except Exception as e:
            print(f"   [{k}/{len(ids)}] {repo}: ERROR {type(e).__name__}: {str(e)[:120]}")
            continue
        ruta.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        hechos += 1
        tipos = Counter(p.get("cambio_meta") for p in d["pares"] if p.get("cambio_meta"))
        print(f"   [{k}/{len(ids)}] {repo}: {len(d['fechas_commits'])} commits en "
              f"{len({f[:10] for f in d['fechas_commits']})} días"
              + (f"; cambios de metadatos: {dict(tipos)}" if tipos else ""), flush=True)
    print(f"   {hechos} datasets refinados ({(time.time() - t0) / 60:.1f} min)")


def _fecha_hora(x):
    return x.isoformat() if hasattr(x, "isoformat") else str(x or "")


# ================================================================================
# 3. resumen y extrapolación
# ================================================================================
def fb(x):
    """Bytes en unidades decimales (1 GB = 10^9 bytes)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    for u in ("B", "KB", "MB", "GB", "TB", "PB"):
        if abs(x) < 1000:
            return f"{x:.1f} {u}" if u != "B" else f"{x:.0f} B"
        x /= 1000
    return f"{x:.1f} EB"


def fn(x, dec=0):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    return f"{x:,.{dec}f}".replace(",", " ")


def ft(seg):
    if seg < 3600:
        return f"{seg / 60:.0f} min"
    if seg < 86400 * 2:
        return f"{seg / 3600:.1f} h"
    return f"{seg / 86400:.0f} días"


def percentil(v, p):
    if not v:
        return float("nan")
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def ic95(valores, n=2000, semilla=1):
    """Intervalo de confianza del 95 % de la media (bootstrap)."""
    if len(valores) < 2:
        return float("nan"), float("nan")
    rnd, k = random.Random(semilla), len(valores)
    medias = sorted(sum(rnd.choices(valores, k=k)) / k for _ in range(n))
    return medias[int(0.025 * n)], medias[int(0.975 * n) - 1]


def media(v):
    return sum(v) / len(v) if v else 0.0


def derivar(d):
    """Valores por dataset que se extrapolan."""
    pc = [p for p in d["pares"] if p["tipo"] == "commit" and "error" not in p]
    pt = [p for p in d["pares"] if p["tipo"] == "tag" and "error" not in p]
    cm = lambda ps, k: media([1.0 if p[f"{k}_cambiados"] else 0.0 for p in ps])
    bm = lambda ps, k: media([p[f"{k}_bytes"] for p in ps])
    nm = lambda ps, k: media([p[f"{k}_cambiados"] for p in ps])
    pares_c = d["n_commits"] - 1
    pares_t = max(d["n_tags"] - 1, 0)
    p_meta_c, p_datos_c = cm(pc, "meta"), cm(pc, "datos")
    p_meta_t = cm(pt, "meta") if pt else p_meta_c
    inc_meta_c, inc_datos_c = bm(pc, "meta"), bm(pc, "datos")
    inc_meta_t = bm(pt, "meta") if pt else inc_meta_c
    inc_datos_t = bm(pt, "datos") if pt else inc_datos_c
    meta_u, datos_u = d["bytes_meta_ultima"], d["bytes_datos_ultima"]
    tiene_t = d["n_tags"] >= 2
    # refinado: versión = último commit de cada día o de cada semana (UTC)
    fechas = d.get("fechas_commits")
    if fechas:
        dias = len({f[:10] for f in fechas})
        semanas = len({_semana(f) for f in fechas})
    else:
        dias = semanas = None
    clas = [p["cambio_meta"] for p in pc if p.get("cambio_meta")]
    f_cab = (sum(1 for c in clas if c == "solo_cabecera") / len(clas)) if clas else 0.0
    modelo_c = pares_c * p_meta_c
    # criterios de Alberto (16-nov): solo tabulares, versión = 24 h, tope de 500 MB
    fu = d.get("formatos_ultima")
    alberto = fu is not None and fechas is not None
    if alberto:
        bytes_tab = sum(v[1] for e, v in fu.items() if e in FORMATOS_TABULARES)
        es_tab = any(e in FORMATOS_TABULARES for e in fu)
        p24 = grupos_por_horas(fechas, HORAS_VERSION) - 1
        m24 = min(p24, modelo_c) * (1 - f_cab)
        entra_joan = es_tab and 2 * bytes_tab <= MAX_DATASET_MB * 1024 ** 2
    return {
        "id": d["id"], "n_commits": d["n_commits"], "n_tags": d["n_tags"],
        "pares_commits": pares_c, "pares_tags": pares_t,
        "pares_commits_meta": pares_c * p_meta_c, "pares_commits_datos": pares_c * p_datos_c,
        "p_meta_commit": p_meta_c, "p_datos_commit": p_datos_c,
        "modelo_commits": pares_c * p_meta_c, "modelo_tags": pares_t * p_meta_t,
        "bytes_meta_ultima": meta_u, "bytes_datos_ultima": datos_u,
        "bytes_total_ultima": sum(d[f"bytes_{k}_ultima"] for k in CLASES),
        "vol_meta_commits": meta_u + pares_c * inc_meta_c,
        "vol_meta_tags": (meta_u + pares_t * inc_meta_t) if tiene_t else 0,
        "vol_datos_commits": datos_u + pares_c * inc_datos_c,
        "vol_datos_tags": (datos_u + pares_t * inc_datos_t) if tiene_t else 0,
        # peticiones para la opción b: commits + refs + una lista de archivos por versión + un archivo por
        # metadato que cambia
        "peticiones_b_commits": 2 + d["n_commits"] + pares_c * nm(pc, "meta"),
        "inc_meta_por_par": inc_meta_c,
        "refinado": fechas is not None, "pares_dia": (dias - 1) if dias else None,
        "pares_semana": (semanas - 1) if semanas else None,
        "pares_cambio_meta_medidos": len(clas), "f_solo_cabecera": f_cab,
        "modelo_commits_reglas": modelo_c * (1 - f_cab),
        # cota: un par de días con cambio de metadatos no puede ser más que los pares de commits con cambio
        "modelo_dia": min(dias - 1, modelo_c) if dias else None,
        "modelo_dia_reglas": min(dias - 1, modelo_c) * (1 - f_cab) if dias else None,
        "alberto": alberto,
        "es_tabular": (1.0 if es_tab else 0.0) if alberto else None,
        "bytes_tabulares_ultima": bytes_tab if alberto else None,
        "pares_24h": p24 if alberto else None,
        "pares_24h_tab": (p24 if es_tab else 0) if alberto else None,
        "modelo_24h_reglas": m24 if alberto else None,
        "modelo_24h_reglas_tab": (m24 if es_tab else 0) if alberto else None,
        "modelo_commits_reglas_tab": (modelo_c * (1 - f_cab) if es_tab else 0) if alberto else None,
        "vol_meta_tab": ((meta_u + pares_c * inc_meta_c) if es_tab else 0) if alberto else None,
        "joan_entra": (1.0 if entra_joan else 0.0) if alberto else None,
        "joan_pares_24h": (p24 if entra_joan else 0) if alberto else None,
        "joan_vol_24h": ((p24 + 1) * bytes_tab if entra_joan else 0) if alberto else None,
        "truncado": d["truncado_ultima"] or any(p.get("truncado") for p in d["pares"]),
        "segundos": d["segundos"], "llamadas": d["llamadas"],
    }


def grupos_por_horas(fechas, horas):
    """Versiones si un commit empieza una versión nueva cuando han pasado `horas` o más desde el commit
    anterior (la versión es el último commit de cada grupo)."""
    import datetime
    ts = []
    for f in fechas:
        try:
            ts.append(datetime.datetime.fromisoformat(str(f).replace("Z", "+00:00")))
        except ValueError:
            pass
    if not ts:
        return 1
    ts.sort()
    return 1 + sum(1 for a, b in zip(ts, ts[1:]) if (b - a).total_seconds() >= horas * 3600)


def _semana(f):
    import datetime
    try:
        y, w, _ = datetime.date.fromisoformat(f[:10]).isocalendar()
        return f"{y}-{w:02d}"
    except ValueError:
        return f[:10]


def resumen(ids, total_hf, carpeta_cache, carpeta_res, args):
    print("\n== 4. Resumen")
    datos = []
    for repo in ids:
        ruta = carpeta_cache / (repo.replace("/", "__") + ".json")
        if ruta.exists():
            datos.append(json.loads(ruta.read_text(encoding="utf-8")))
    estados = {}
    for d in datos:
        estados[d["estado"]] = estados.get(d["estado"], 0) + 1
    ok = [d for d in datos if d["estado"] == "ok"]
    if not ok:
        print("   Todavía no hay datasets medidos.")
        return
    der = [derivar(d) for d in ok]

    # CSV por dataset y por par
    with open(carpeta_res / "datasets_medidos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(der[0].keys()))
        w.writeheader()
        w.writerows(der)
    filas_p = [{"id": d["id"], **p} for d in ok for p in d["pares"]]
    if filas_p:
        campos = sorted({k for p in filas_p for k in p}, key=lambda k: (k != "id", k))
        with open(carpeta_res / "pares_medidos.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            w.writerows(filas_p)

    accesibles = len(ok) / max(1, len(ok) + estados.get("sin_acceso", 0) + estados.get("error", 0))
    n_ext = total_hf * accesibles                  # datasets que se podrían procesar
    col = lambda k: [x[k] for x in der]

    def fila_total(k, formato):
        m = media(col(k))
        lo, hi = ic95(col(k))
        return (formato(m), formato(percentil(col(k), 50)), formato(m * n_ext),
                f"{formato(lo * n_ext)} – {formato(hi * n_ext)}", formato(m * 1_000_000))

    L = []
    L.append("# Estimación para el servidor\n")
    L.append(f"Generado el {time.strftime('%Y-%m-%d %H:%M')} con `servidor/estimar_servidor.py`. "
             "No se descargó ningún archivo: solo se pidió a la API de Hugging Face la lista de commits, "
             "de tags y de archivos (con su tamaño) de cada versión.\n")
    L.append("## 0. La muestra\n")
    L.append(f"- Datasets públicos en Hugging Face al hacer la lista: **{fn(total_hf)}**"
             + (" (PRUEBA: lista recortada, los totales no valen)" if args.prueba else ""))
    L.append(f"- Muestra al azar: {len(ids)} datasets (semilla {args.semilla}); medidos: {len(datos)}.")
    L.append("- Estado: " + ", ".join(f"{k} {v}" for k, v in sorted(estados.items())) + ".")
    L.append(f"- Para extrapolar se usa la parte accesible ({accesibles:.0%}): unos **{fn(n_ext)}** datasets. "
             "Los que ya no existen no cuentan; los que son *gated* o dan error tampoco se podrían procesar.")
    L.append(f"- Pares comparados por dataset: hasta {args.pares} de commits seguidos y {args.pares} de tags "
             f"seguidos, elegidos al azar. Listas de archivos cortadas a {fn(args.max_archivos)} archivos.")
    L.append("- Qué es metadato se decide con las reglas del agente (`clasificar_metadatos`): README, LICENSE, "
             "CHANGELOG, croissant.json, YAML y JSON pequeños… El resto, salvo scripts, tokenizadores, pesos de "
             "modelos y archivos ocultos, se cuenta como datos.\n")

    L.append("## 1. Versiones por dataset\n")
    L.append("| | Media | Mediana | Percentil 90 | Máximo | Datasets con 2 o más |")
    L.append("|---|---|---|---|---|---|")
    for k, nombre in (("n_commits", "Commits (rama principal)"), ("n_tags", "Tags (en commits distintos)")):
        v = col(k)
        L.append(f"| {nombre} | {fn(media(v), 1)} | {fn(percentil(v, 50))} | {fn(percentil(v, 90))} | "
                 f"{fn(max(v))} | {sum(1 for x in v if x >= 2) / len(v):.0%} |")
    pm = [x["p_meta_commit"] for x in der if x["pares_commits"] > 0]
    pdat = [x["p_datos_commit"] for x in der if x["pares_commits"] > 0]
    L.append(f"\nEn los pares de commits seguidos medidos, cambian los metadatos en el {media(pm):.0%} "
             f"y los datos en el {media(pdat):.0%} (media por dataset).\n")

    L.append("## 2. Número de pares según qué cuenta como \"versión\"\n")
    L.append("| Qué cuenta como versión | Pares por dataset (media) | Mediana | "
             f"Total en Hugging Face (≈{fn(n_ext)} datasets) | IC 95 % | Por 1 000 000 de datasets |")
    L.append("|---|---|---|---|---|---|")
    for k, nombre in (("pares_commits", "Cada commit"), ("pares_tags", "Solo los tags"),
                      ("pares_commits_meta", "Solo commits que cambian metadatos (agente C100)"),
                      ("pares_commits_datos", "Solo commits que cambian datos (herramienta de Joan)")):
        L.append(f"| {nombre} | " + " | ".join(fila_total(k, lambda x: fn(x, 1) if x < 100 else fn(x))) + " |")
    L.append("\nUn par son dos versiones seguidas del mismo dataset. Con \"cada commit\", un dataset con 10 commits "
             "da 9 pares.\n")

    L.append("## 3. Volumen\n")
    L.append("### 3.1 Una versión (la última)\n")
    L.append("| | Media | Mediana | Percentil 90 | Máximo |")
    L.append("|---|---|---|---|---|")
    for k, nombre in (("bytes_meta_ultima", "Archivos que no son de datos (metadatos)"),
                      ("bytes_datos_ultima", "Archivos de datos"), ("bytes_total_ultima", "Todo el repositorio")):
        v = col(k)
        L.append(f"| {nombre} | {fb(media(v))} | {fb(percentil(v, 50))} | {fb(percentil(v, 90))} | {fb(max(v))} |")
    L.append("\n### 3.2 Todas las versiones (lo que habría que bajar)\n")
    L.append("Se baja la última versión entera y, de cada versión anterior, solo los archivos cuyo contenido no "
             "estaba ya (un archivo renombrado con el mismo contenido no se vuelve a bajar).\n")
    L.append(f"| Qué se baja | Por dataset (media) | Mediana | Total en Hugging Face | IC 95 % | "
             "Por 1 000 000 de datasets |")
    L.append("|---|---|---|---|---|---|")
    for k, nombre in (("vol_meta_commits", "**Opción b**: no datos, versión = cada commit"),
                      ("vol_meta_tags", "**Opción b**: no datos, versión = tag"),
                      ("vol_datos_commits", "Herramienta de Joan: datos, versión = cada commit"),
                      ("vol_datos_tags", "Herramienta de Joan: datos, versión = tag")):
        L.append(f"| {nombre} | " + " | ".join(fila_total(k, fb)) + " |")
    L.append("")

    L.append("## 4. Pares que necesitarían el modelo (servidor con GPU)\n")
    L.append("Un par necesita el modelo, como mucho, si cambia algún archivo de metadatos. Es una cota superior: "
             "si solo cambia la cabecera YAML del README (licencia, idioma, tamaño declarado…), las reglas lo "
             "resuelven sin modelo.\n")
    filas_m = (("modelo_commits", "Versión = cada commit (o solo commits que cambian metadatos)"),
               ("modelo_tags", "Versión = tag"))
    L.append(f"| Qué cuenta como versión | Pares con modelo, total en Hugging Face | Por 1 000 000 de datasets |")
    L.append("|---|---|---|")
    totales_m = {}
    for k, nombre in filas_m:
        m = media(col(k))
        totales_m[k] = m * n_ext
        L.append(f"| {nombre} | {fn(m * n_ext)} | {fn(m * 1_000_000)} |")
    tok = [x["inc_meta_por_par"] for x in der if x["pares_commits"] > 0]
    L.append(f"\nTexto de metadatos nuevo por par (media): {fb(media(tok))}, unos {fn(media(tok) / 3)} tokens "
             "si se mandara entero. El agente solo manda las líneas que cambian, así que suele ser mucho menos.\n")
    L.append("**Tiempo de GPU (opción a).** Los segundos por par NO están medidos: hay que medirlos en el servidor "
             "con el modelo que se use. La tabla solo muestra cómo cambia el total según ese número:\n")
    L.append("| Segundos por par (supuesto) | Pares en paralelo | Versión = cada commit | Versión = tag |")
    L.append("|---|---|---|---|")
    for s in (5, 20, 60):
        for par in (1, 4):
            L.append(f"| {s} | {par} | {ft(totales_m['modelo_commits'] * s / par)} | "
                     f"{ft(totales_m['modelo_tags'] * s / par)} |")
    L.append("")

    L.append("## 5. Peticiones a Hugging Face (opción b)\n")
    pb = col("peticiones_b_commits")
    L.append(f"- Con versión = cada commit, hacen falta unas {fn(media(pb), 1)} peticiones por dataset (lista de "
             "commits, de tags, una lista de archivos por versión y una descarga por metadato que cambia): unos "
             f"**{fn(media(pb) * n_ext)}** en total. Hugging Face limita las peticiones por usuario, así que esta "
             "cifra, más que los bytes, es la que marca cuánto tarda la descarga.")
    L.append(f"- Este script tardó de media {media(col('segundos')):.1f} s por dataset "
             f"(mediana {percentil(col('segundos'), 50):.1f} s) con {media(col('llamadas')):.1f} llamadas. "
             f"A ese ritmo, con un solo proceso, recorrer todos tardaría unos {ft(media(col('segundos')) * n_ext)}.\n")

    ref = [x for x in der if x["refinado"]]
    if ref:
        L += seccion_refinada(ref, n_ext, args)
    alb = [x for x in der if x["alberto"]]
    if alb:
        L += seccion_alberto(alb, n_ext)
    L.append("## 8. Avisos\n")
    trunc = [x["id"] for x in der if x["truncado"]]
    L.append(f"- Datasets con la lista de archivos cortada (más de {fn(args.max_archivos)} archivos): {len(trunc)}"
             + (f" ({', '.join(trunc[:5])}{'…' if len(trunc) > 5 else ''}). Su volumen está subestimado."
                if trunc else "."))
    top = sorted(der, key=lambda x: -x["n_commits"])[:5]
    L.append("- Datasets de la muestra con más commits: " +
             ", ".join(f"{x['id']} ({fn(x['n_commits'])})" for x in top) + ".")
    L.append("- La media está muy influida por los pocos datasets con muchísimos commits o archivos; por eso se da "
             "también la mediana y el intervalo de confianza.")
    errores = [d for d in datos if d["estado"] == "error"]
    if errores:
        L.append(f"- Errores ({len(errores)}): " + "; ".join(f"{d['id']}: {d['detalle'][:80]}" for d in errores[:5])
                 + ". Se pueden reintentar con `--reintentar-errores`.")
    texto = "\n".join(L) + "\n"
    (carpeta_res / "estimacion.md").write_text(texto, encoding="utf-8")
    print(texto)
    print(f"Guardado en {carpeta_res / 'estimacion.md'}")


def seccion_refinada(ref, n_ext, args):
    """Sección 7: otras definiciones de versión, pares con modelo después de las reglas y topes de
    tamaño para la herramienta de Joan."""
    col = lambda k: [x[k] for x in ref]
    L = [f"## 6. Refinamiento ({len(ref)} datasets con fechas de commits)\n"]

    def fila(nombre, k, formato=lambda x: fn(x)):
        m = media(col(k))
        lo, hi = ic95(col(k))
        return (f"| {nombre} | {fn(m, 1)} | {fn(percentil(col(k), 50), 1)} | {formato(m * n_ext)} | "
                f"{formato(lo * n_ext)} – {formato(hi * n_ext)} | {formato(m * 1_000_000)} |")

    L.append("### 6.1 Pares según qué cuenta como versión\n")
    L.append("Muchos commits seguidos son de la misma subida (primero el README, luego los datos) o de subidas "
             "automáticas. Si la versión es el **último commit de cada día** (o de cada semana), esos commits "
             "intermedios no cuentan.\n")
    L.append("| Qué cuenta como versión | Pares por dataset (media) | Mediana | Total en Hugging Face | IC 95 % | "
             "Por 1 000 000 de datasets |")
    L.append("|---|---|---|---|---|---|")
    L.append(fila("Cada commit", "pares_commits"))
    L.append(fila("Último commit de cada día", "pares_dia"))
    L.append(fila("Último commit de cada semana", "pares_semana"))
    L.append("")

    medidos = sum(col("pares_cambio_meta_medidos"))
    f_cab = media([x["f_solo_cabecera"] for x in ref if x["pares_cambio_meta_medidos"]])
    L.append("### 6.2 Pares que necesitarían el modelo, después de las reglas\n")
    L.append(f"De {fn(medidos)} pares medidos donde cambian metadatos, en el **{f_cab:.0%}** (media por dataset) "
             "solo cambia la cabecera YAML del README y ningún otro archivo de metadatos. Esos los resuelven las "
             "reglas del agente, sin GPU.\n")
    L.append("| Qué cuenta como versión | Pares con cambio de metadatos | Pares con modelo (después de las reglas) | "
             "Por 1 000 000 de datasets |")
    L.append("|---|---|---|---|")
    tot = {}
    for nombre, k1, k2 in (("Cada commit", "modelo_commits", "modelo_commits_reglas"),
                           ("Último commit de cada día", "modelo_dia", "modelo_dia_reglas")):
        a, b = media(col(k1)) * n_ext, media(col(k2)) * n_ext
        tot[nombre] = b
        L.append(f"| {nombre} | {fn(a)} | **{fn(b)}** | {fn(media(col(k2)) * 1_000_000)} |")
    L.append("\nLa versión por día es una cota superior: se supone que cada día con commits que cambian metadatos "
             "da un par con cambio.\n")
    L.append("| Segundos por par (supuesto) | Pares en paralelo | Cada commit | Último commit de cada día |")
    L.append("|---|---|---|---|")
    for sg in (5, 20, 60):
        for par in (1, 4):
            L.append(f"| {sg} | {par} | {ft(tot['Cada commit'] * sg / par)} | "
                     f"{ft(tot['Último commit de cada día'] * sg / par)} |")
    L.append("")

    L.append("### 6.3 Herramienta de Joan con un tope de tamaño\n")
    L.append("Solo los datasets cuya última versión pesa (en archivos de datos) como mucho el tope. Volumen con "
             "versión = cada commit, que es la cota superior.\n")
    L.append("| Tope | Datasets que entran | Volumen total en Hugging Face | Por 1 000 000 de datasets |")
    L.append("|---|---|---|---|")
    for nombre, tope in (("100 MB", 1e8), ("1 GB", 1e9), ("10 GB", 1e10), ("100 GB", 1e11), ("Sin tope", float("inf"))):
        dentro = [x for x in ref if x["bytes_datos_ultima"] <= tope]
        vol = sum(x["vol_datos_commits"] for x in dentro) / len(ref)
        L.append(f"| {nombre} | {len(dentro) / len(ref):.0%} | {fb(vol * n_ext)} | {fb(vol * 1_000_000)} |")
    trunc = sum(1 for x in ref if x["truncado"])
    L.append(f"\nLos {trunc} datasets con la lista de archivos cortada cuentan con su tamaño parcial, así que podrían "
             "quedar dentro de un tope que en realidad superan.\n")
    return L


def seccion_alberto(ref, n_ext):
    """Sección 7: los criterios del correo de Alberto del 16-nov."""
    col = lambda k: [x[k] for x in ref]
    L = [f"## 7. Criterios de Alberto (16-nov): solo tabulares, versión = {HORAS_VERSION} h, tope de "
         f"{MAX_DATASET_MB} MB ({len(ref)} datasets)\n"]
    L.append(f"- **Tabular:** la última versión tiene algún archivo de datos {', '.join(FORMATOS_TABULARES)} (los "
             "formatos de la herramienta de Joan).")
    L.append(f"- **Versión = {HORAS_VERSION} h:** un commit empieza una versión nueva si han pasado {HORAS_VERSION} "
             "horas o más desde el commit anterior; la versión es el último commit de cada grupo.")
    L.append(f"- **Tope de {MAX_DATASET_MB} MB (herramienta de Joan):** los archivos tabulares de las dos versiones "
             f"suman como mucho {MAX_DATASET_MB} MB; se aproxima con el doble de la última versión.\n")
    t = media(col("es_tabular"))
    lo, hi = ic95(col("es_tabular"))
    L.append(f"Datasets tabulares: **{t:.0%}** (IC 95 %: {lo:.0%}–{hi:.0%}), unos **{fn(t * n_ext)}** en Hugging Face.\n")

    def tot(k, formato=fn):
        m = media(col(k))
        lo, hi = ic95(col(k))
        return f"{formato(m * n_ext)} ({formato(lo * n_ext)} – {formato(hi * n_ext)})"

    L.append("### 7.1 Pares de versiones (total en Hugging Face, con IC 95 %)\n")
    L.append("| Qué cuenta como versión | Todos los datasets | Solo tabulares |")
    L.append("|---|---|---|")
    pc_tab = [x["pares_commits"] if x["es_tabular"] else 0 for x in ref]
    m = media(pc_tab)
    a, b = ic95(pc_tab)
    L.append(f"| Cada commit | {tot('pares_commits')} | {fn(m * n_ext)} ({fn(a * n_ext)} – {fn(b * n_ext)}) |")
    L.append(f"| Commits separados por {HORAS_VERSION} h o más | {tot('pares_24h')} | {tot('pares_24h_tab')} |")
    L.append("")
    L.append("### 7.2 Agente C100: pares con modelo (después de las reglas) y GPU\n")
    L.append("| Qué cuenta como versión | Todos los datasets | Solo tabulares |")
    L.append("|---|---|---|")
    L.append(f"| Cada commit | {fn(media(col('modelo_commits_reglas')) * n_ext)} | "
             f"{fn(media(col('modelo_commits_reglas_tab')) * n_ext)} |")
    L.append(f"| Commits separados por {HORAS_VERSION} h o más | {fn(media(col('modelo_24h_reglas')) * n_ext)} | "
             f"**{fn(media(col('modelo_24h_reglas_tab')) * n_ext)}** |")
    total = media(col("modelo_24h_reglas_tab")) * n_ext
    L.append(f"\nTiempo de GPU con solo tabulares y versión = {HORAS_VERSION} h (los segundos por par son supuestos: "
             "hay que medirlos en el servidor):\n")
    L.append("| Segundos por par | 1 en paralelo | 4 en paralelo |")
    L.append("|---|---|---|")
    for sg in (5, 20, 60):
        L.append(f"| {sg} | {ft(total * sg)} | {ft(total * sg / 4)} |")
    L.append(f"\nOpción b, solo tabulares: archivos que no son de datos de todas las versiones, "
             f"**{fb(media(col('vol_meta_tab')) * n_ext)}** como mucho.\n")
    L.append(f"### 7.3 Herramienta de Joan: tabulares, tope de {MAX_DATASET_MB} MB, versión = {HORAS_VERSION} h\n")
    j = media(col("joan_entra"))
    L.append(f"- Datasets que entran: **{j:.0%}** de todos, unos {fn(j * n_ext)}.")
    L.append(f"- Pares a comparar: {tot('joan_pares_24h')}.")
    L.append(f"- Datos tabulares a bajar (cada versión una vez): {tot('joan_vol_24h', fb)}.\n")
    return L


# ================================================================================
class Tee:
    """Escribe a la vez en pantalla y en el registro de servidor/resultados/."""
    def __init__(self, *flujos):
        self.flujos = flujos

    def write(self, x):
        for f in self.flujos:
            f.write(x)

    def flush(self):
        for f in self.flujos:
            f.flush()

    def __getattr__(self, nombre):
        return getattr(self.flujos[0], nombre)


def main():
    p = argparse.ArgumentParser(description="Estimación de pares, volumen y tiempo para el servidor.")
    p.add_argument("--n", type=int, default=400, help="datasets en la muestra (por defecto 400)")
    p.add_argument("--semilla", type=int, default=2026)
    p.add_argument("--pares", type=int, default=3, help="pares de commits (y de tags) medidos por dataset")
    p.add_argument("--max-archivos", type=int, default=20000, help="tope de archivos por lista")
    p.add_argument("--rehacer-lista", action="store_true", help="volver a listar todos los datasets")
    p.add_argument("--reintentar-errores", action="store_true", help="volver a medir los que dieron error")
    p.add_argument("--solo-resumen", action="store_true", help="no medir nada nuevo, solo rehacer el informe")
    p.add_argument("--refinar", action="store_true",
                   help="sobre lo ya medido: fechas de commits (versión por día/semana) y README de los pares "
                        "con cambio de metadatos (¿solo cabecera YAML?)")
    p.add_argument("--prueba", action="store_true",
                   help="prueba rápida: lista de 3000 datasets y muestra de 15, en servidor/resultados/prueba/")
    args = p.parse_args()
    # En Windows la consola usa cp1252 y no puede escribir "≈", "–"… (pasó el 15-nov)
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if args.prueba:
        args.n = min(args.n, 15)

    ag.cargar_env()
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    if not os.environ.get("HF_TOKEN"):
        print("AVISO: no hay HF_TOKEN en .env; se sigue sin token (límites de peticiones más bajos).")
    carpeta_res = AQUI / "resultados" / ("prueba" if args.prueba else "")
    carpeta_cache = carpeta_res / "cache"
    carpeta_res.mkdir(parents=True, exist_ok=True)
    registro = carpeta_res / ("estimar_prueba.txt" if args.prueba else "estimar_servidor.txt")
    log = open(registro, "a", encoding="utf-8")
    log.write(f"\n\n######## {time.strftime('%Y-%m-%d %H:%M')} · opciones: {' '.join(sys.argv[1:]) or '(ninguna)'}\n")
    sys.stdout, sys.stderr = Tee(sys.stdout, log), Tee(sys.stderr, log)
    print(f"Registro de esta ejecución: {registro}")
    ruta_lista = carpeta_res / "lista_datasets.csv"

    t0 = time.time()
    api = crear_api()
    if not ruta_lista.exists() or args.rehacer_lista:
        try:
            listar(api, ruta_lista, 3000 if args.prueba else None)
        except KeyboardInterrupt:
            sys.exit("\nLista cortada. Vuelve a lanzar el script (la lista empieza de nuevo).")
        except Exception as e:
            sys.exit(f"\nNo se pudo terminar la lista de datasets: {type(e).__name__}: {e}\n"
                     "Vuelve a lanzar el script dentro de un rato.")
    else:
        print(f"== 1. Lista ya hecha: {ruta_lista} (usa --rehacer-lista para actualizarla)")
    ids, total = elegir_muestra(ruta_lista, carpeta_res / "muestra.csv", args.n, args.semilla)
    if not args.solo_resumen:
        medir_muestra(api, ids, carpeta_cache, args)
    if args.refinar:
        refinar(api, ids, carpeta_cache, carpeta_res, args)
    resumen(ids, total, carpeta_cache, carpeta_res, args)
    print(f"\n== ESTIMACIÓN TERMINADA en {(time.time() - t0) / 60:.1f} min. Informe: {carpeta_res / 'estimacion.md'}")


if __name__ == "__main__":
    main()
