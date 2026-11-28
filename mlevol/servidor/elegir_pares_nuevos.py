#!/usr/bin/env python3
"""
Elige pares nuevos para probar el agente fuera de los 20 pares con que se diseñaron sus reglas.
Solo de datasets tabulares (criterio de Alberto del 16-nov), si ya se corrió estimar_servidor.py --refinar.

Los saca de la muestra aleatoria de la estimación del servidor (servidor/resultados/cache/), que
ya dice, para cada par de commits medido, si cambian metadatos y de qué tipo (con --refinar):
    texto            cambia el texto del README          -> el agente necesita el modelo
    solo_cabecera    solo cambia la cabecera YAML        -> lo deberían resolver las reglas
    otros_archivos   cambian otros archivos de metadatos
    control          solo cambian datos, no metadatos    -> el agente no debería reportar casi nada

Escribe pares_nuevos.csv en la carpeta del agente (N01, N02…). No toca pares.csv.

Uso (desde ~/Documents/agente_c100):
    python servidor/elegir_pares_nuevos.py            # 8 pares: 3 texto, 2 solo_cabecera, 1 otros_archivos, 2 control
    python servidor/elegir_pares_nuevos.py --semilla 7
"""
import argparse
import csv
import json
import random
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CACHE = AQUI / "resultados" / "cache"
SALIDA = AQUI.parent / "pares_nuevos.csv"
PARES_ACTUALES = AQUI.parent / "pares.csv"
CUOTAS = [("texto", 3), ("solo_cabecera", 2), ("otros_archivos", 1), ("control", 2)]
TABULARES = (".csv", ".tsv", ".parquet", ".jsonl", ".json")
MAX_ARCHIVOS = 3000      # repos con más archivos tardan mucho en recolectar: se dejan fuera


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--semilla", type=int, default=16)
    args = ap.parse_args()
    if not CACHE.exists():
        raise SystemExit(f"No encuentro {CACHE}. Primero corre servidor/estimar_servidor.py y --refinar.")
    ya = set()
    if PARES_ACTUALES.exists():
        with open(PARES_ACTUALES, newline="", encoding="utf-8") as f:
            ya = {r["repo"] for r in csv.DictReader(f)}

    candidatos = {t: [] for t, _ in CUOTAS}
    for ruta in sorted(CACHE.glob("*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        if d.get("estado") != "ok" or d["id"] in ya or d.get("truncado_ultima"):
            continue
        # Alberto (16-nov): solo datasets tabulares (formatos de la herramienta de Joan).
        # Se sabe después de correr estimar_servidor.py --refinar.
        fu = d.get("formatos_ultima")
        if fu is not None and not any(e in TABULARES for e in fu):
            continue
        for p in d["pares"]:
            if p.get("tipo") != "commit" or "error" in p or p.get("truncado"):
                continue
            if max(p.get("archivos_a", 0), p.get("archivos_b", 0)) > MAX_ARCHIVOS:
                continue
            if p.get("meta_cambiados"):
                tipo = p.get("cambio_meta")
                if tipo == "cabecera_y_otros":
                    tipo = "otros_archivos"
            elif p.get("datos_cambiados"):
                tipo = "control"
            else:
                continue
            if tipo in candidatos:
                candidatos[tipo].append((d["id"], p["a"], p["b"]))

    rnd = random.Random(args.semilla)
    elegidos, usados = [], set()
    for tipo, n in CUOTAS:
        lista = candidatos[tipo][:]
        rnd.shuffle(lista)
        k = 0
        for repo, a, b in lista:
            if k == n:
                break
            if repo in usados:          # un par por dataset, para que sean variados
                continue
            usados.add(repo)
            elegidos.append((tipo, repo, a, b))
            k += 1
        print(f"{tipo}: {k} de {n} (había {len(lista)} candidatos)")

    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["par", "repo", "version_a", "version_b", "etiqueta_a", "etiqueta_b", "tipo_esperado"])
        for i, (tipo, repo, a, b) in enumerate(elegidos, 1):
            w.writerow([f"N{i:02d}", repo, a, b, "", "", tipo])
    print(f"\n{len(elegidos)} pares -> {SALIDA}")
    for i, (tipo, repo, a, b) in enumerate(elegidos, 1):
        print(f"  N{i:02d}  {tipo:15s} {repo}  {a[:7]} -> {b[:7]}")


if __name__ == "__main__":
    main()
