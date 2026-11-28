"""Manifiesto de la descarga (<salida>/descarga/manifiesto.json). Solo biblioteca estándar.

Por cada par guarda lo que necesitará el análisis SIN conexión de cada herramienta y si está:
  joan:   los dos árboles (joan_arboles/) y, si Joan va a comparar, cada archivo del dataset en la caché de HF;
  agente: inventario, historial, columnas de cada patrón, metadatos (meta/) y archivos de datos (datos/).
y lo que falló al bajarlo (`fallidos`: el agente con conexión también lo habría dado por perdido, así que sin
conexión no cuenta como intento de conexión) y lo que no se bajó por el tope (`omitidos_por_tope`).

`--sin-conexion` lo revisa antes de analizar y dice, par por par y archivo por archivo, lo que falta.
"""
import json
import os
from pathlib import Path

VERSION = 1


def ruta_manifiesto(salida):
    return Path(salida) / "descarga" / "manifiesto.json"


def cargar(salida):
    ruta = ruta_manifiesto(salida)
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8"))
    return {"version": VERSION, "pares": {}}


def guardar(salida, manifiesto):
    ruta = ruta_manifiesto(salida)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ruta)


def ruta_agente(cache_agente, par, lado, tipo, ruta):
    """Dónde tiene que estar una pieza del agente (las columnas están DENTRO de columnas.json)."""
    base = Path(cache_agente) / par / lado
    return {"inventario": base / "inventario.json", "historial": base / "historial.json",
            "columnas": base / "columnas.json", "meta": base / "meta" / ruta,
            "datos": base / "datos" / ruta}[tipo]


def revisar_par(entrada, salida, cache_agente, en_cache_hf):
    """Lo que falta de un par para analizarlo sin conexión.

    :param entrada: la entrada del par en el manifiesto.
    :param en_cache_hf: función (repo, ruta, revision) -> ruta local o None (try_to_load_from_cache).
    :return: lista de textos, uno por pieza que falta (vacía si está todo).
    """
    faltan = []
    repo = entrada["repo"]
    arboles = Path(salida) / "descarga" / "joan_arboles" / repo.replace("/", "__")
    for rev in entrada.get("joan", {}).get("arboles", []):
        if not (arboles / f"{rev}.json").exists():
            faltan.append(f"Joan: árbol de {repo}@{rev[:7]} (descarga/joan_arboles/)")
    for rev, ruta in entrada.get("joan", {}).get("archivos", []):
        if not en_cache_hf(repo, ruta, rev):
            faltan.append(f"Joan: {ruta}@{rev[:7]} no está en la caché de HF")
    ag = entrada.get("agente", {})
    if not ag.get("aplica", False):
        return faltan
    fallidos = {(lado, tipo, ruta) for lado, tipo, ruta, *_ in ag.get("fallidos", [])}
    columnas = {}
    for lado, tipo, ruta in ag.get("necesarios", []):
        if (lado, tipo, ruta) in fallidos:
            continue
        p = ruta_agente(cache_agente, entrada["par"], lado, tipo, ruta)
        if tipo == "columnas":
            if lado not in columnas:
                try:
                    columnas[lado] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
                except ValueError:
                    columnas[lado] = {}
            if ruta not in columnas[lado]:
                faltan.append(f"agente {lado}: columnas de {ruta} (columnas.json)")
        elif not p.exists():
            faltan.append(f"agente {lado}: {tipo} {ruta}")
    for lado, ruta, tam in ag.get("omitidos_por_tope", []):
        faltan.append(f"agente {lado}: datos {ruta} ({int(tam or 0) / 1e6:.1f} MB) no se bajó por el tope")
    return faltan


def fallidos_permitidos(entrada):
    """Rutas que el agente no pudo bajar con conexión: sin conexión su fallo es el mismo y no cuenta como
    intento de conexión. Devuelve {"meta": {(sha, ruta)}, "datos": {(sha, ruta)}, "historial": {sha}}."""
    out = {"meta": set(), "datos": set(), "historial": set()}
    shas = {"A": entrada.get("sha_A"), "B": entrada.get("sha_B")}
    for lado, tipo, ruta, *_ in entrada.get("agente", {}).get("fallidos", []):
        if tipo == "historial":
            out["historial"].add(shas.get(lado))
        elif tipo in out:
            out[tipo].add((shas.get(lado), ruta))
    return out
