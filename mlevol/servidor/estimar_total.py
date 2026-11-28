#!/usr/bin/env python3
"""
Estimación total para el servidor: cuánto tardarían la herramienta de Joan y el agente C000/C100 en analizar
~1 000 000 de datasets de Hugging Face, con los criterios del asesor (versión = 24 h, tope de 500 MB, solo
tabulares) y sobre los mismos pares.

Combina dos mediciones de servidor/medir_joan.py y servidor/medir_agente.py:
  (a) --embudo: una medición en modo embudo (muestra aleatoria). De aquí salen la proporción de elegibles,
      los pares por dataset, el tiempo de elegibilidad por dataset y el coste fijo del listado.
  (b) --tiempos: las mediciones cuyos pares se cronometran (normalmente la de (a) y la de elegibles conocidos).
      De aquí salen los segundos por par (Joan y agente) y por elegible (versiones). NO es una muestra
      aleatoria nueva.
Y, como referencia, la sección 7 de servidor/estimar_servidor.py (otro universo: todos los datasets
tabulares), y las fracciones de las secciones 1 y 6.2 para el escenario "modelo solo en pares con texto de
metadatos cambiado".

Mediciones separadas (descarga en gessi2 con descargar_pares.py, análisis sin conexión en el servidor de GPU con
`medir_joan.py --modo analizar-pares` y `medir_agente.py --offline`): el tiempo por par de cada herramienta es
descarga + análisis. Para Joan, descarga = listado del árbol (list_repo_tree, que en la medición todo en un proceso
iba dentro de compare_revisions) + bajar los archivos; análisis = lectura y comparación. Las mediciones antiguas
(todo en un proceso) se siguen leyendo igual.

Uso, desde la carpeta del agente:
    venv/Scripts/python servidor/estimar_total.py --embudo srv_a --tiempos srv_a srv_b
Escribe <raíz de las mediciones>/estimacion_total.md (o --salida).
"""
import argparse
import json
import random
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _medicion_comun as mc  # noqa: E402

N_BOOT = 2000


# ================================================================================
# utilidades
# ================================================================================
def media(v):
    return sum(v) / len(v) if v else None


def p90(v):
    if not v:
        return None
    v = sorted(v)
    return v[min(len(v) - 1, int(round(0.9 * (len(v) - 1))))]


def fnum(x, dec=0):
    if x is None:
        return "—"
    return f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")


def fseg(s):
    """Segundos en texto: 12,3 s, 4,5 min, 3,2 h o 12 días."""
    if s is None:
        return "—"
    if s < 120:
        return f"{s:.1f} s".replace(".", ",")
    if s < 7200:
        return f"{s / 60:.1f} min".replace(".", ",")
    if s < 86400 * 2:
        return f"{s / 3600:.1f} h".replace(".", ",")
    return f"{s / 86400:.0f} días"


def fpct(x, dec=2):
    return "—" if x is None else f"{100 * x:.{dec}f} %".replace(".", ",")


def remuestra(rnd, v):
    return [rnd.choice(v) for _ in v] if v else v


# ================================================================================
# lectura de las mediciones
# ================================================================================
def leer_medicion(etiqueta, raiz=None):
    c = mc.carpeta_medicion(etiqueta, raiz)
    if not (c / "fases_joan.json").exists():
        sys.exit(f"No encuentro {c / 'fases_joan.json'}: ¿se ejecutó medir_joan.py con --etiqueta {etiqueta}?")

    def csv_si(ruta):
        return mc.leer_csv(ruta) if ruta.exists() else []

    def json_si(ruta):
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}

    m = {"etiqueta": c.name, "carpeta": c,
         "fases": json.loads((c / "fases_joan.json").read_text(encoding="utf-8")),
         "tiempos": mc.leer_csv(c / "tiempos_joan.csv"),
         "pares": csv_si(c / "pares_joan.csv"),
         "agente": csv_si(c / "agente" / "tiempos_agente.csv"),
         # medición separada: descarga en gessi2 y análisis sin conexión en el servidor de GPU
         "descarga": {r["par"]: r for r in csv_si(c / "descarga" / "tiempos_descarga.csv")},   # la última fila
         "descarga_info": json_si(c / "descarga" / "descarga.json"),
         "analisis": {r["par"]: r for r in csv_si(c / "tiempos_joan_analisis.csv") if r.get("par")},
         "analisis_info": json_si(c / "analisis_joan.json"),
         "agente_off": csv_si(c / "agente" / "tiempos_agente_offline.csv")}
    m["separada"] = bool(m["descarga"])
    for q in m["pares"]:                 # pares elegidos con --skip-classification: el estado sale de después
        if q.get("estado_joan") in (None, "", "sin_estado"):
            q["estado_joan"] = (m["analisis"].get(q["par"], {}).get("estado")
                                or m["descarga"].get(q["par"], {}).get("estado_joan") or "sin_estado")
    return m


def pares_joan_medidos(m):
    """Segundos por par de Joan. Todo en un proceso: la fila 'par' de tiempos_joan.csv (compare_revisions:
    listado del árbol + descarga + comparación). Separada: listado del árbol y descarga (gessi2) + lectura y
    comparación (servidor de GPU). Los pares con intento de conexión en el análisis no cuentan."""
    out, intentos = [], 0
    for t in m["tiempos"]:
        if t["fase"] == "par":
            out.append({"estado": t["estado"], "total": float(t["segundos"]), "separado": False})
    for par, r in m["analisis"].items():
        d = m["descarga"].get(par)
        if not d or d.get("estado_joan") in ("", "error"):
            continue
        if r.get("intento_conexion"):
            intentos += 1
            continue
        arbol, bajar, comp = float(d["seg_arbol_joan"] or 0), float(d["seg_bajar_joan"] or 0), float(r["segundos"])
        out.append({"estado": r["estado"], "total": arbol + bajar + comp, "arbol": arbol, "bajar": bajar,
                    "comparar": comp, "separado": True})
    return out, intentos


def tiempos_agente(mediciones, backend, modelo=None):
    """Segundos por par de un backend, en los pares de varias mediciones. Todo en un proceso: recolectar +
    analizar (recolectar se mide una sola vez por par: la caché se comparte entre backends). Separada: descarga
    en gessi2 (seg_agente de descargar_pares.py) + analizar sin conexión en el servidor de GPU.
    Devuelve (tiempos, pares con error, pares con intento de conexión)."""
    out, errores, intentos = [], 0, 0
    for m in mediciones:
        ultima = {}
        for r in m["agente_off"]:
            if r["backend"] == backend and (modelo is None or r["modelo"] == modelo):
                ultima[r["par"]] = r
        for par, r in ultima.items():
            d = m["descarga"].get(par)
            if r["estado"] != "ok" or not d or d.get("estado_agente") != "ok":
                errores += r["estado"] != "ok"
                intentos += bool(r.get("intento_conexion"))
                continue
            rec, an = float(d["seg_agente"]), float(r["seg_analizar"])
            out.append({"rec": rec, "an": an, "total": rec + an, "modelo": r["modelo"], "separado": True})
    for m in mediciones:
        rec = {}
        for r in m["agente"]:
            if r["recolectado_ahora"] == "True" and r["estado"] == "ok":
                rec[r["par"]] = float(r["seg_recolectar"])
        ultima = {}
        for r in m["agente"]:
            if r["backend"] == backend and (modelo is None or r["modelo"] == modelo):
                ultima[r["par"]] = r
        for par, r in ultima.items():
            if r["estado"] != "ok" or par not in rec:
                errores += r["estado"] != "ok"
                continue
            out.append({"rec": rec[par], "an": float(r["seg_analizar"]), "total": rec[par] + float(r["seg_analizar"]),
                        "modelo": r["modelo"], "separado": False})
    return out, errores, intentos


def datasets_embudo(m):
    """Un registro por dataset de la muestra (a): elegible con el umbral y con 6 h, pares dentro del tope y
    too_large, y tiempo de elegibilidad pasado a tiempo de pared (la elegibilidad va en hilos)."""
    eleg = [t for t in m["tiempos"] if t["fase"] == "elegibilidad"]
    funnel = m["fases"].get("funnel_summary", {})
    suma = sum(float(t["segundos"]) for t in eleg)
    pared = funnel.get("duration_eligibility_s")
    factor = (pared / suma) if (pared and suma) else 1 / max(1, m["fases"].get("hilos_elegibilidad", 1))
    pares_ok, pares_big = {}, {}
    for p in m["pares"]:
        d = pares_big if p["estado_joan"] == "too_large" else pares_ok
        d[p["repo"]] = d.get(p["repo"], 0) + 1
    return [{"id": t["dataset_id"], "e": 1 if t["criterio_umbral"] else 0, "e6": 1 if t["criterio_6h"] else 0,
             "ok": pares_ok.get(t["dataset_id"], 0), "big": pares_big.get(t["dataset_id"], 0),
             "elig": float(t["segundos"]) * factor} for t in eleg], factor


# ================================================================================
# referencia: estimar_servidor.py (secciones 1, 6.2 y 7), sin volver a medir nada
# ================================================================================
def referencia_estimar_servidor():
    carpeta = mc.AQUI / "resultados"
    if not (carpeta / "muestra.csv").exists() or not (carpeta / "cache").is_dir():
        return None
    import estimar_servidor as srv
    ids = [r["id"] for r in mc.leer_csv(carpeta / "muestra.csv")]
    datos = []
    for repo in ids:
        ruta = carpeta / "cache" / (repo.replace("/", "__") + ".json")
        if ruta.exists():
            datos.append(json.loads(ruta.read_text(encoding="utf-8")))
    ok = [d for d in datos if d["estado"] == "ok"]
    if not ok:
        return None
    estados = {}
    for d in datos:
        estados[d["estado"]] = estados.get(d["estado"], 0) + 1
    total_hf = sum(1 for r in mc.leer_csv(carpeta / "lista_datasets.csv")
                   if str(r.get("disabled", "")).lower() != "true")
    accesibles = len(ok) / max(1, len(ok) + estados.get("sin_acceso", 0) + estados.get("error", 0))
    der = [srv.derivar(d) for d in ok]
    ref = [x for x in der if x["refinado"]]
    alb = [x for x in der if x["alberto"]]
    p_meta = srv.media([x["p_meta_commit"] for x in der if x["pares_commits"] > 0])            # sección 1
    f_cab = srv.media([x["f_solo_cabecera"] for x in ref if x["pares_cambio_meta_medidos"]])   # sección 6.2
    listado = None
    registro = carpeta / "estimar_servidor.txt"
    if registro.exists():
        import re
        for linea in registro.read_text(encoding="utf-8", errors="replace").splitlines():
            g = re.search(r"Total: ([\d,]+) datasets en ([\d.]+) min", linea)
            if g:
                listado = (int(g.group(1).replace(",", "")), float(g.group(2)))
    return {"n_muestra": len(ids), "n_ok": len(ok), "n_alberto": len(alb), "n_refinado": len(ref),
            "total_hf": total_hf, "accesibles": accesibles, "n_ext": total_hf * accesibles,
            "p_meta": p_meta, "f_cab": f_cab, "n_pares_meta": sum(x["pares_cambio_meta_medidos"] for x in ref),
            "pares_24h_tab": srv.media([x["pares_24h_tab"] for x in alb]) if alb else None,
            "joan_pares_24h": srv.media([x["joan_pares_24h"] for x in alb]) if alb else None,
            "listado": listado}


# ================================================================================
def main():
    p = argparse.ArgumentParser(description="Estimación total (Joan + agente) para ~1M datasets.")
    p.add_argument("--embudo", required=True, help="medición (a), modo embudo (muestra aleatoria)")
    p.add_argument("--tiempos", nargs="+", default=None,
                   help="mediciones con pares cronometrados; por defecto, solo la del embudo")
    p.add_argument("--n-datasets", type=int, default=1_000_000)
    p.add_argument("--paralelo", type=int, default=4, help="procesos en paralelo de la última columna")
    p.add_argument("--backend-sin", default="ninguno")
    p.add_argument("--backend-con", default="ollama")
    p.add_argument("--modelo-con", default=None, help="si se midió más de un modelo con --backend-con")
    p.add_argument("--raiz-mediciones", default=None,
                   help="carpeta con las mediciones (por defecto, servidor/resultados/medicion)")
    p.add_argument("--salida", default=None, help="por defecto, <raíz de las mediciones>/estimacion_total.md")
    p.add_argument("--prueba", action="store_true", help="marca el informe como prueba (números sin valor)")
    args = p.parse_args()
    if args.salida is None:
        args.salida = str(mc.raiz_mediciones(args.raiz_mediciones) / "estimacion_total.md")
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    N, K = args.n_datasets, args.paralelo
    a = leer_medicion(args.embudo, args.raiz_mediciones)
    if a["fases"]["modo"] != "embudo":
        print(f"AVISO: {args.embudo} no es una medición en modo embudo; la proporción de elegibles no vale.")
    tiempos = [leer_medicion(e, args.raiz_mediciones) for e in (args.tiempos or [args.embudo])]
    etiquetas_t = ", ".join(m["etiqueta"] for m in tiempos)
    fa, funnel = a["fases"], a["fases"].get("funnel_summary", {})
    horas = fa["umbral_h"]

    # ---- (a) embudo -----------------------------------------------------------------
    ds, factor = datasets_embudo(a)
    n = len(ds)
    if not n:
        sys.exit(f"La medición {args.embudo} no tiene datasets clasificados.")
    P = funnel.get("population_scanned")
    listado = funnel.get("duration_sampling_s")
    e24, e6 = sum(d["e"] for d in ds), sum(d["e6"] for d in ds)
    pok, pbig = sum(d["ok"] for d in ds), sum(d["big"] for d in ds)

    # ---- (b) tiempos por par ----------------------------------------------------------
    filas = [t for m in tiempos for t in m["tiempos"]]
    J, intentos_j = [], 0
    for m in tiempos:
        j, i = pares_joan_medidos(m)
        J += j
        intentos_j += i
    T = {"vers": [float(t["segundos"]) for t in filas if t["fase"] == "versiones"],
         "par_ok": [x["total"] for x in J if x["estado"] != "too_large"],
         "par_big": [x["total"] for x in J if x["estado"] == "too_large"]}
    a0, err0, int0 = tiempos_agente(tiempos, args.backend_sin)
    a1, err1, int1 = tiempos_agente(tiempos, args.backend_con, args.modelo_con)
    separadas = [m for m in tiempos if m["separada"]]
    desc_filas = [d for m in separadas for d in m["descarga"].values()]
    T["t0"], T["t1"] = [x["total"] for x in a0], [x["total"] for x in a1]
    modelos_con = sorted({x["modelo"] for x in a1})
    todos_pares = [q for m in tiempos for q in m["pares"]]
    tags_rapidos = [q for q in todos_pares if q.get("origen") == "tag" and q.get("horas_entre") not in ("", None)
                    and float(q["horas_entre"]) < 24]
    tags_rapidos_a = [q for q in a["pares"] if q.get("origen") == "tag" and q.get("horas_entre") not in ("", None)
                      and float(q["horas_entre"]) < 24]
    ref = referencia_estimar_servidor()
    f = ref["p_meta"] * (1 - ref["f_cab"]) if ref and ref["p_meta"] is not None and ref["f_cab"] is not None else None

    def calcular(dsx, Tx):
        """Totales para N datasets con un juego de datasets (a) y de tiempos (b)."""
        m = len(dsx)
        p_e = sum(d["e"] for d in dsx) / m
        q_ok = sum(d["ok"] for d in dsx) / m
        q_big = sum(d["big"] for d in dsx) / m
        elig = sum(d["elig"] for d in dsx) / m
        tv, tpo, tpb = media(Tx["vers"]), media(Tx["par_ok"]), media(Tx["par_big"])
        r = {"elegibles": N * p_e, "pares_ok": N * q_ok, "pares_big": N * q_big, "joan_elig": N * elig}
        r["joan_vers"] = N * p_e * tv if tv is not None else (0.0 if p_e == 0 else None)
        r["joan_pares"] = None
        if (tpo is not None or q_ok == 0) and (tpb is not None or q_big == 0):
            r["joan_pares"] = N * (q_ok * (tpo or 0) + q_big * (tpb or 0))
        r["joan"] = None if None in (r["joan_vers"], r["joan_pares"]) else \
            (listado or 0) + r["joan_elig"] + r["joan_vers"] + r["joan_pares"]
        m0, m1 = media(Tx["t0"]), media(Tx["t1"])
        r["ag1"] = N * q_ok * m0 if m0 is not None else None
        r["ag2"] = N * q_ok * m1 if m1 is not None else None
        r["ag3"] = N * q_ok * (m0 + f * (m1 - m0)) if None not in (m0, m1, f) else None
        r["s3"] = (m0 + f * (m1 - m0)) if None not in (m0, m1, f) else None
        return r

    est = calcular(ds, T)
    # bootstrap una sola vez: se remuestrean los datasets de (a) y, por separado, los tiempos de (b)
    rnd = random.Random(1)
    boots = [calcular(remuestra(rnd, ds), {k: remuestra(rnd, v) for k, v in T.items()}) for _ in range(N_BOOT)]

    def ic(clave):
        vals = sorted(b[clave] for b in boots if b[clave] is not None)
        if len(vals) < N_BOOT * 0.9:
            return None, None
        return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]

    def f_ic(clave, formato=fseg):
        lo, hi = ic(clave)
        return "—" if lo is None else f"{formato(lo)} – {formato(hi)}"

    # ================================================================================
    L = ["# Estimación total para el servidor: herramienta de Joan + agente C000/C100\n"]
    if args.prueba:
        L.append("> **PRUEBA LOCAL.** Muestra mínima y sesgada: los números solo comprueban que el kit funciona.\n")
    L.append(f"Generado con `servidor/estimar_total.py`. Embudo (a): `{a['etiqueta']}`. Tiempos por par (b): "
             f"`{etiquetas_t}`. Extrapolado a **{fnum(N)} datasets**.\n")
    L.append(f"**{mc.texto_umbral(horas)}.**\n")

    L.append("## 0. De dónde sale cada número\n")
    L.append("| Número | Fuente |")
    L.append("|---|---|")
    L.append(f"| Proporción de elegibles (6 h y {horas:g} h), pares por dataset, pares `too_large` | (a) `{a['etiqueta']}`: "
             f"muestra aleatoria de {fnum(n)} datasets (`tiempos_joan.csv`, `pares_joan.csv`) |")
    L.append(f"| Coste fijo del listado de la población | (a) `duration_sampling_s` de `funnel_summary.json` |")
    L.append(f"| Tiempo de elegibilidad por dataset | (a) `duration_eligibility_s` / n (tiempo de pared con "
             f"{fa.get('hilos_elegibilidad')} hilos) |")
    L.append(f"| Segundos por elegible (versiones) y por par (Joan) | (b) `{etiquetas_t}` (`tiempos_joan.csv`) |")
    L.append(f"| Segundos por par del agente | (b) `{etiquetas_t}` (`agente/tiempos_agente.csv`) |")
    if separadas:
        L.append("| Segundos por par de Joan, medición separada | listado del árbol y descarga: "
                 "`descarga/tiempos_descarga.csv` (gessi2); lectura y comparación: `tiempos_joan_analisis.csv` "
                 "(servidor de GPU, sin conexión) |")
        L.append("| Segundos por par del agente, medición separada | descarga: `descarga/tiempos_descarga.csv` "
                 "(gessi2); analizar: `agente/tiempos_agente_offline.csv` (servidor de GPU, sin conexión) |")
        L.append("| MB descargados por par | `descarga/tiempos_descarga.csv` y `descarga/descarga.json` |")
    L.append("| Fracción de pares con texto de metadatos cambiado (escenario 3) | `estimar_servidor.py`, secciones 1 "
             "y 6.2 (`servidor/resultados/cache`) |")
    L.append("| Universo de referencia (sección 7) | `estimar_servidor.py`, sección 7 |")
    L.append("\n**Aviso: (b) no es una muestra aleatoria nueva.** Junta los pares de la muestra (a) con los de "
             "datasets que ya salieron elegibles en corridas anteriores de Joan (`elegibles-conocidos`). Sirve para "
             "tener más pares cronometrados, pero esos datasets pueden no parecerse a los de la población.\n")

    L.append("## 1. Parámetros\n")
    L.append(f"- {mc.texto_umbral(horas)}. El umbral solo afecta al criterio B (sesiones de commits). Con el "
             "criterio A cada tag es una versión, sin mirar el tiempo (decisión D2: se dejan).")
    L.append(f"- Tope: {fa['max_dataset_mb']:g} MB, suma de los archivos tabulares de las dos versiones "
             "(`--max-dataset-mb`, valor por defecto de Joan). Se aplica par a par en la Fase 2 (`too_large`, sin "
             "descarga), no en el embudo. El agente no analiza los pares `too_large` (decisión D3).")
    L.append("- Solo tabulares: csv, tsv, parquet, jsonl, json (`config/formats.toml` de Joan; los mismos que "
             "`EXT_TABLA` del agente).")
    L.append(f"- **Límite fijo `MAX_COMMITS = {fa['max_commits']}`** en Joan: solo mira los últimos "
             f"{fa['max_commits']} commits de cada dataset (elegibilidad y sesiones). Las versiones más antiguas "
             "no cuentan.")
    L.append(f"- Joan: commit `{fa.get('joan_commit', '')[:7]}` de `{fa.get('joan_rama', '')}`; Python "
             f"{fa.get('python')}; {fa.get('plataforma')}; {fa.get('cpus')} CPU.")
    if fa.get("max_scanned"):
        L.append(f"- **(a) se hizo con `--max-scanned {fa['max_scanned']}`: la muestra está sesgada** (solo los "
                 "primeros datasets de la lista) y el listado no es el de la población entera.")
    L.append("")

    # ---- dónde se midió cada parte ----
    def maq(d):
        return mc.texto_maquina(d) if d else None

    def maq_fases(m):
        return maq(m["fases"].get("maquina")) or f"{m['fases'].get('plataforma', '?')} ({m['fases'].get('cpus', '?')} CPU)"

    L.append("## 1b. Dónde se midió cada parte\n")
    L.append("| Parte | Mediciones | Máquina |")
    L.append("|---|---|---|")
    L.append(f"| Elegir pares: listado de la población, elegibilidad y versiones (Fases 0–1b) | `{a['etiqueta']}` | "
             f"{maq_fases(a)} |")
    juntas = [m for m in tiempos if not m["separada"] and (any(t["fase"] == "par" for t in m["tiempos"]) or m["agente"])]
    if juntas:
        L.append(f"| Pares de Joan y del agente, todo en un proceso (descarga + análisis) | "
                 f"{', '.join('`' + m['etiqueta'] + '`' for m in juntas)} | "
                 f"{'; '.join(sorted({maq_fases(m) for m in juntas}))} |")
    if separadas:
        et = ", ".join("`" + m["etiqueta"] + "`" for m in separadas)
        unir = lambda v: "; ".join(sorted(x for x in v if x)) or "— (aún no medido)"            # noqa: E731
        L.append(f"| Descarga (Joan: listado del árbol y archivos; agente: recolectar, historial y archivos de la "
                 f"fragmentación) | {et} | {unir({maq(m['descarga_info'].get('maquina')) for m in separadas})} |")
        L.append(f"| Análisis de Joan sin conexión (lectura y comparación) | {et} | "
                 f"{unir({maq(m['analisis_info'].get('maquina')) for m in separadas})} |")
        L.append(f"| Análisis del agente sin conexión | {et} | "
                 f"{unir({r.get('maquina') for m in separadas for r in m['agente_off']})} |")
    L.append("")

    L.append(f"## 2. Embudo (a): `{a['etiqueta']}`\n")
    L.append(f"- Población recorrida: **{fnum(P)}** datasets; muestra: **{fnum(n)}** (semilla {fa.get('seed')}). "
             "Proporción sobre todos los intentos, como `eligible_proportion_of_attempts` de Joan.\n")
    L.append("| | Datasets de la muestra | Proporción | En " + fnum(N) + " datasets |")
    L.append("|---|---|---|---|")
    for nombre, x in (("Elegibles con 6 h (código de Joan)", e6), (f"Elegibles con {horas:g} h (aplicado)", e24)):
        L.append(f"| {nombre} | {x} | {fpct(x / n)} | {fnum(N * x / n)} |")
    eg = fa.get("elegibles", {})
    L.append(f"\nPor criterio — con 6 h: A {eg.get('por_criterio_6h', {}).get('A', '—')}, B "
             f"{eg.get('por_criterio_6h', {}).get('B', '—')}; con {horas:g} h: A "
             f"{eg.get('por_criterio_umbral', {}).get('A', '—')}, B {eg.get('por_criterio_umbral', {}).get('B', '—')}. "
             f"Elegibles con 6 h que dejan de serlo con {horas:g} h: {eg.get('solo_con_6h', '—')}. Las dos cifras "
             "salen de los mismos commits de cada dataset, sin llamadas nuevas.\n")
    L.append("| Pares (versión con versión siguiente) | En la muestra | Por dataset | En " + fnum(N) + " datasets | IC 95 % |")
    L.append("|---|---|---|---|---|")
    L.append(f"| Dentro del tope (los analizan Joan y el agente) | {pok} | {fnum(pok / n, 4)} | {fnum(est['pares_ok'])} | "
             f"{f_ic('pares_ok', fnum)} |")
    L.append(f"| `too_large` (> {fa['max_dataset_mb']:g} MB) | {pbig} | {fnum(pbig / n, 4)} | {fnum(est['pares_big'])} | "
             f"{f_ic('pares_big', fnum)} |")
    L.append(f"\nPares de tags a menos de 24 h (se dejan, D2): {len(tags_rapidos_a)} en (a); {len(tags_rapidos)} "
             f"de {len(todos_pares)} en (a)+(b).\n")

    L.append("## 3. Coste fijo del listado de la población\n")
    L.append(f"- Joan recorre la lista entera de datasets de HF (`list_datasets`) antes de elegir la muestra: "
             f"**{fseg(listado)}** en (a) para {fnum(P)} datasets. No depende del tamaño de la muestra ni de N: se "
             "paga una vez.")
    if ref and ref.get("listado"):
        L.append(f"- Referencia: `estimar_servidor.py` listó {fnum(ref['listado'][0])} datasets en "
                 f"{str(ref['listado'][1]).replace('.', ',')} min (otro equipo y otra fecha).")
    L.append("")

    L.append(f"## 4. Tiempos medidos (b): `{etiquetas_t}`\n")
    L.append("| Qué | Medidos | Media | Mediana | Percentil 90 |")
    L.append("|---|---|---|---|---|")

    def fila_t(nombre, v):
        L.append(f"| {nombre} | {len(v)} | {fseg(media(v))} | {fseg(st.median(v) if v else None)} | {fseg(p90(v))} |")

    elig_a = [d["elig"] for d in ds]
    fila_t(f"Joan, elegibilidad por dataset de (a) (tiempo de pared con {fa.get('hilos_elegibilidad')} hilos)", elig_a)
    fila_t("Joan, versiones por elegible", T["vers"])
    fila_t("Joan, par dentro del tope", T["par_ok"])
    fila_t("Joan, par `too_large` (solo lista los archivos)", T["par_big"])
    fila_t("Agente, recolectar (separada: descarga en gessi2)", [x["rec"] for x in a0])
    fila_t(f"Agente, analizar sin modelo (`{args.backend_sin}`)", [x["an"] for x in a0])
    fila_t(f"Agente, par sin modelo (recolectar + analizar)", T["t0"])
    fila_t(f"Agente, analizar con modelo (`{args.backend_con}`{' ' + ', '.join(modelos_con) if modelos_con else ''})",
           [x["an"] for x in a1])
    fila_t("Agente, par con modelo (recolectar + analizar)", T["t1"])
    L.append(f"\nPares del agente con error: {err0} sin modelo, {err1} con modelo (no entran en las medias).")
    Js = [x for x in J if x["separado"] and x["estado"] != "too_large"]
    s0 = [x for x in a0 if x["separado"]]
    s1 = [x for x in a1 if x["separado"]]
    if Js or s0 or s1:
        L.append("\n### Desglose por par de las mediciones separadas\n")
        L.append("| Herramienta | Parte | Máquina | Medidos | Media | Mediana | Percentil 90 |")
        L.append("|---|---|---|---|---|---|---|")

        def fila_d(herr, parte, donde, v):
            L.append(f"| {herr} | {parte} | {donde} | {len(v)} | {fseg(media(v))} | "
                     f"{fseg(st.median(v) if v else None)} | {fseg(p90(v))} |")

        fila_d("Joan", "listado del árbol (`list_repo_tree`, dos revisiones)", "gessi2", [x["arbol"] for x in Js])
        fila_d("Joan", "descarga de los archivos", "gessi2", [x["bajar"] for x in Js])
        fila_d("Joan", "lectura y comparación (sin conexión)", "GPU", [x["comparar"] for x in Js])
        fila_d("Joan", "**total del par**", "", [x["total"] for x in Js])
        for herr, v in ((f"Agente sin modelo (`{args.backend_sin}`)", s0), (f"Agente con modelo (`{args.backend_con}`)", s1)):
            fila_d(herr, "descarga (recolectar, historial, fragmentación)", "gessi2", [x["rec"] for x in v])
            fila_d(herr, "analizar (sin conexión)", "GPU", [x["an"] for x in v])
            fila_d(herr, "**total del par**", "", [x["total"] for x in v])
        L.append("\nEl listado del árbol cuenta dentro del tiempo de Joan, igual que en la medición todo en un "
                 "proceso (allí iba dentro de `compare_revisions`). En el servidor de GPU, el árbol se lee del "
                 "archivo que guardó gessi2 (`descarga/joan_arboles/`) y no se vuelve a pedir.")
    dur = fa.get("duraciones_fases_s", {})
    L.append("Duración de las fases en (a): " + "; ".join(f"{k}: {fseg(v) if v is not None else 'saltada'}"
                                                           for k, v in dur.items()) + ".\n")

    L.append(f"## 5. Total para {fnum(N)} datasets\n")
    L.append(f"Pares que se analizan (dentro del tope): **{fnum(est['pares_ok'])}** ({f_ic('pares_ok', fnum)}). "
             f"La columna de {K} en paralelo divide el tiempo entre {K} procesos iguales (cota ideal: Hugging Face "
             "limita las peticiones por usuario).\n")
    if f is not None:
        L.append(f"Escenario 3: f = p_meta · (1 − f_solo_cabecera) = {fnum(ref['p_meta'], 3)} · (1 − "
                 f"{fnum(ref['f_cab'], 3)}) = **{fnum(f, 3)}** de los pares necesitan el modelo; el resto se queda "
                 "en el tiempo sin modelo. s/par = t₀ + f·(t₁ − t₀).\n")
    L.append("s/par de Joan: el par entero (listado del árbol + descarga + lectura y comparación); su total "
             "incluye también el listado de la población, la elegibilidad y las versiones. s/par del agente: "
             "descarga (o recolectar) + analizar.\n")
    L.append(f"| Herramienta / escenario | s/par | Pares | Total, 1 proceso | IC 95 % | {K} en paralelo |")
    L.append("|---|---|---|---|---|---|")
    pend = "pendiente: medir con `--backend " + args.backend_con + "` en el servidor"
    L.append(f"| Joan: listado + elegibilidad + versiones + pares | {fseg(media(T['par_ok']))} | {fnum(est['pares_ok'])} | "
             f"**{fseg(est['joan'])}** | {f_ic('joan')} | {fseg(est['joan'] / K if est['joan'] is not None else None)} |")
    for clave, nombre, spar in (("ag1", f"Agente 1: sin modelo (`{args.backend_sin}`) en todos los pares", media(T["t0"])),
                                ("ag2", f"Agente 2: con modelo (`{args.backend_con}`) en todos los pares", media(T["t1"])),
                                ("ag3", "Agente 3: modelo solo en pares con texto de metadatos cambiado", est["s3"])):
        v = est[clave]
        if v is None:
            L.append(f"| {nombre} | — | {fnum(est['pares_ok'])} | {pend if clave != 'ag1' else '—'} | — | — |")
        else:
            L.append(f"| {nombre} | {fseg(spar)} | {fnum(est['pares_ok'])} | **{fseg(v)}** | {f_ic(clave)} | {fseg(v / K)} |")
    L.append(f"\nDesglose de Joan: listado {fseg(listado)} (fijo), elegibilidad {fseg(est['joan_elig'])}, versiones "
             f"{fseg(est['joan_vers'])}, pares {fseg(est['joan_pares'])}.")
    dv, dc = dur.get("Fase 1b (versions)"), dur.get("Fase 2 (classificació de canvis)")
    if dv is not None and dc is not None:
        L.append(f"Comprobación solo con (a): (versiones + pares) · N/n = {fseg((dv + dc) * N / n)} (frente a "
                 f"{fseg((est['joan_vers'] or 0) + (est['joan_pares'] or 0))} con los tiempos de (b)).")
    L.append("")

    if Js or s0:
        # Por máquina: gessi2 descarga para las dos herramientas; el servidor de GPU analiza las dos
        po, pb = est["pares_ok"], est["pares_big"]
        big_arbol = media([x["arbol"] for x in J if x["separado"] and x["estado"] == "too_large"]) or 0
        jd = media([x["arbol"] + x["bajar"] for x in Js]) or 0
        ja = media([x["comparar"] for x in Js]) or 0
        ad = media([x["rec"] for x in (s0 or s1)]) or 0       # la descarga es la misma para los dos backends
        an0, an1 = media([x["an"] for x in s0]), media([x["an"] for x in s1])
        an3 = an0 + f * (an1 - an0) if None not in (an0, an1, f) else None
        L.append("### Por máquina (mediciones separadas)\n")
        L.append(f"gessi2 descarga para las dos herramientas (Joan: {fseg(jd)}/par más {fseg(big_arbol)} por par "
                 f"`too_large`, que solo lista el árbol; agente: {fseg(ad)}/par). El servidor de GPU analiza las dos "
                 f"(Joan: {fseg(ja)}/par). 'En cadena' es si gessi2 descarga mientras el servidor de GPU analiza: el "
                 "tiempo de pared se acerca a la parte más lenta, no a la suma. Sin el listado, la elegibilidad ni "
                 "las versiones de Joan (sección de arriba).\n")
        L.append("| Escenario del agente | gessi2 (descarga, las dos) | GPU (análisis, las dos) | Suma | En cadena ≈ máximo |")
        L.append("|---|---|---|---|---|")
        g = po * (jd + ad) + pb * big_arbol
        for nombre, an in ((f"1: sin modelo (`{args.backend_sin}`)", an0), (f"2: con modelo (`{args.backend_con}`)", an1),
                           ("3: modelo solo en pares con texto de metadatos cambiado", an3)):
            if an is None:
                L.append(f"| {nombre} | {fseg(g)} | pendiente | — | — |")
            else:
                gpu = po * (ja + an)
                L.append(f"| {nombre} | {fseg(g)} | {fseg(gpu)} | {fseg(g + gpu)} | **{fseg(max(g, gpu))}** |")
        L.append("")

    if desc_filas:
        mbj = media([int(d.get("bytes_joan") or 0) for d in desc_filas])
        mba = media([int(d.get("bytes_agente") or 0) for d in desc_filas])
        mbl = media([int(d.get("bytes_enlazados_agente") or 0) for d in desc_filas])
        npares = (est["pares_ok"] or 0) + (est["pares_big"] or 0)
        ocupa = sum((m["descarga_info"].get("ocupa_bytes") or {}).get("medicion_entera", 0) for m in separadas)
        L.append("### Espacio de la descarga\n")
        L.append(f"- Medido: {fnum(len(desc_filas))} pares descargados; la carpeta de la medición ocupa "
                 f"**{fnum(ocupa / 1e6, 1)} MB** (lo que hay que copiar de gessi2 al servidor de GPU).")
        L.append(f"- Por par: Joan {fnum(mbj / 1e6, 2)} MB; agente {fnum(mba / 1e6, 2)} MB propios y "
                 f"{fnum(mbl / 1e6, 2)} MB enlazados desde la caché de Joan (no ocupan más). Las versiones que "
                 "comparten dos pares seguidos se bajan una sola vez.")
        L.append(f"- Para {fnum(npares)} pares: **{fnum(npares * (mbj + mba) / 1e9, 1)} GB** si se guarda todo; se "
                 "puede borrar cada lote después de analizarlo.\n")

    L.append("## 6. Referencia: universo de la sección 7 de `estimar_servidor.py`\n")
    if ref and ref["pares_24h_tab"] is not None:
        L.append(f"La sección 7 cuenta los pares de {horas:g} h de **todos** los datasets tabulares, sin el embudo de Joan "
                 "(que exige ≥2 tags o ≥2 ramas y commits tabulares entre los últimos 50). Es otro universo: los "
                 f"números de abajo son lo que costaría si ese fuera el conjunto a analizar ({ref['n_alberto']} "
                 "datasets medidos; por cada millón de datasets, como en su informe).\n")
        L.append("| | Pares por 1 000 000 de datasets | s/par medido | Total, 1 proceso |")
        L.append("|---|---|---|---|")
        pj = ref["joan_pares_24h"] * 1_000_000
        pa = ref["pares_24h_tab"] * 1_000_000
        tpo = media(T["par_ok"])
        L.append(f"| Joan (tabulares que caben en {fa['max_dataset_mb']:g} MB) | {fnum(pj)} | {fseg(tpo)} | "
                 f"{fseg(pj * tpo if tpo is not None else None)} |")
        for nombre, s in ((f"Agente 1 (`{args.backend_sin}`)", media(T["t0"])),
                          (f"Agente 2 (`{args.backend_con}`)", media(T["t1"])), ("Agente 3", est["s3"])):
            L.append(f"| {nombre}, los mismos pares | {fnum(pj)} | {fseg(s)} | {fseg(pj * s if s is not None else None)} |")
        L.append(f"\nEl agente analiza los mismos pares que Joan (D3: sin los de más de {fa['max_dataset_mb']:g} MB). "
                 f"Sin el tope, los pares de {horas:g} h de los datasets tabulares serían {fnum(pa)} por millón.\n")
    else:
        L.append("No se encontró `servidor/resultados/muestra.csv` con su `cache/`: sección omitida.\n")

    L.append("## 7. Avisos\n")
    L.append("- (b) no es una muestra aleatoria nueva (ver sección 0).")
    L.append(f"- Con {e24} elegibles y {pok} pares en (a), los intervalos son anchos; la proporción de elegibles es "
             "el factor que más pesa.")
    if f is not None:
        L.append(f"- El escenario 3 usa fracciones medidas en pares de commits seguidos ({fnum(ref['n_pares_meta'])} "
                 f"pares con cambio de metadatos), no en pares de {horas:g} h.")
    if not T["t1"]:
        L.append(f"- Sin tiempos con modelo (`{args.backend_con}`): los escenarios 2 y 3 quedan pendientes.")
    if T["vers"] and not T["par_ok"]:
        L.append("- No hay pares de Joan dentro del tope medidos: el tiempo de pares queda sin estimar.")
    if intentos_j or int0 or int1:
        L.append(f"- Pares con intento de conexión en el análisis sin conexión (no entran en las medias): Joan "
                 f"{intentos_j}, agente {int0} sin modelo y {int1} con modelo. Les faltaba algo en la caché copiada.")
    fallos = sum(1 for t in filas if t["estado"] in ("excepcion", "error"))
    if fallos:
        L.append(f"- Llamadas de Joan con excepción o error: {fallos} (cuentan en las medias con su tiempo).")
    L.append("- Las descargas de Joan se hicieron con la caché vacía (`HF_HUB_CACHE` propio de cada medición), "
             "como en una ejecución real.")
    texto = "\n".join(L) + "\n"
    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(texto, encoding="utf-8")
    print(texto)
    print(f"Guardado en {salida}")


if __name__ == "__main__":
    main()
