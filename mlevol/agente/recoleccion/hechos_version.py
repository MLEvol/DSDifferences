"""Hechos de cada versión (lo medido sin modelo) y diferencias entre A y B."""

import difflib
import json
from collections import Counter

from agente import config
from agente.externos import mla
from agente.config import EXT_RECURSOS, MAX_ARCHIVOS_META, MAX_RECURSOS
from agente.hf.cache import dir_version
from agente.recoleccion.inventario import bajar_metadatos, clasificar_metadatos
from agente.recoleccion.metadatos import _modalidades, detectar_decimal, detectar_separador, front_matter, nombre_sep, textos_meta
from agente.util import _conj, _mb, _txt, es_ajeno, es_codigo, es_oculto, extension, leer_texto


# ================================================================================
# 2. INVENTARIO (sin modelo)
# ================================================================================
def hechos_version(par, lado):
    """Hechos medidos sin modelo de una versión (ver modelos.HechosVersion)."""
    d = dir_version(par, lado)
    inv = json.loads((d / "inventario.json").read_text(encoding="utf-8"))
    # la clasificación se recalcula aquí: si las reglas cambian, no hace falta volver a recolectar
    otro = dir_version(par, "B" if lado == "A" else "A") / "inventario.json"
    archivos_otro = json.loads(otro.read_text(encoding="utf-8"))["archivos"] if otro.exists() else None
    todos_meta = clasificar_metadatos(inv["archivos"], archivos_otro)
    meta, omitidos = todos_meta[:MAX_ARCHIVOS_META], todos_meta[MAX_ARCHIVOS_META:]
    bajar_metadatos(inv["repo"], inv["sha"], meta, d / "meta")
    meta = [r for r in meta if (d / "meta" / r).exists()]
    meta_set = set(todos_meta)
    resto = [a for a in inv["archivos"] if not es_oculto(a["ruta"]) and a["ruta"] not in meta_set]
    codigo = [a for a in resto if es_codigo(a["ruta"])]
    ajenos = [a for a in resto if es_ajeno(a["ruta"])]
    datos = [a for a in resto if not es_codigo(a["ruta"]) and not es_ajeno(a["ruta"])]
    # Se cuenta cada extensión en las DOS versiones y se usa el máximo: así una extensión es
    # "recurso" o "datos" igual en A y en B (si no, un .png que pasa de 8 archivos a 3 parecía
    # un formato que desaparece; pasó en P09).
    n_ext = Counter(extension(a["ruta"]) for a in datos)
    if archivos_otro:
        n_otro = Counter(extension(a["ruta"]) for a in archivos_otro if not es_oculto(a["ruta"]))
        n_ext = Counter({e: max(n_ext.get(e, 0), n_otro.get(e, 0)) for e in set(n_ext) | set(n_otro)})
    recursos = [a for a in datos if extension(a["ruta"]) in EXT_RECURSOS and n_ext[extension(a["ruta"])] <= MAX_RECURSOS]
    rec = {a["ruta"] for a in recursos}
    datos = [a for a in datos if a["ruta"] not in rec]
    formatos = Counter(extension(a["ruta"]) for a in datos)
    separadores = {}
    for ruta, txt in inv.get("cabeceras", {}).items():
        s = detectar_separador(txt, extension(ruta))
        separadores[ruta] = s
    decimales = {r: detectar_decimal(txt, separadores.get(r)) for r, txt in inv.get("cabeceras", {}).items()}
    readme = d / "meta" / "README.md"
    yaml_cab = front_matter(leer_texto(readme)) if readme.exists() else {}
    cab = {}
    for k in ("license", "license_name", "license_link", "pretty_name", "size_categories",
              "source_datasets", "configs", "dataset_info"):
        if k in yaml_cab:
            cab[k] = yaml_cab[k]
    return {
        "inv": inv,
        "meta": meta,
        "meta_omitidos": omitidos,
        "datos": datos,
        "codigo": codigo,
        "ajenos": ajenos,
        "recursos": recursos,
        "formatos": dict(sorted(formatos.items())),
        "separadores": separadores,
        "decimales": decimales,        # separador decimal (18-nov); no entra en las preguntas al modelo
        "yaml": cab,
        "cabecera": yaml_cab,          # cabecera YAML completa (reglas de etiquetas)
    }


def diff_metadatos(par, hA, hB):
    """Diferencias entre A y B: (resumen de archivos de datos, diff de los metadatos, líneas +/- que cambiaron)."""
    dA, dB = dir_version(par, "A") / "meta", dir_version(par, "B") / "meta"
    ma, mb = set(hA["meta"]), set(hB["meta"])
    partes, total, cambiado = [], 0, []
    for ruta in sorted(ma | mb, key=lambda r: (r != "README.md", r.count("/"), r)):
        pa, pb = dA / ruta, dB / ruta
        if ruta in ma and ruta not in mb and pa.exists():
            cambiado.append(leer_texto(pa))
        if ruta in mb and ruta not in ma and pb.exists():
            cambiado.append(leer_texto(pb))
        if ruta in ma and ruta not in mb:
            bloque = f"### ELIMINADO en B: {ruta}\n```\n{leer_texto(pa, 3000) if pa.exists() else ''}\n```"
        elif ruta in mb and ruta not in ma:
            bloque = f"### NUEVO en B: {ruta}\n```\n{leer_texto(pb, 6000) if pb.exists() else ''}\n```"
        else:
            if not (pa.exists() and pb.exists()):
                continue
            ta, tb = leer_texto(pa), leer_texto(pb)
            if ta == tb:
                continue
            lineas = list(difflib.unified_diff(ta.splitlines(), tb.splitlines(),
                                               f"A/{ruta}", f"B/{ruta}", n=1, lineterm=""))
            cambiado.extend(l[1:] for l in lineas
                            if l[:1] in "+-" and not l.startswith(("+++", "---")))
            d = "\n".join(lineas)
            if len(d) > config.MAX_DIFF_POR_ARCHIVO:
                d = d[:config.MAX_DIFF_POR_ARCHIVO] + "\n[... diff truncado ...]"
            bloque = f"### MODIFICADO: {ruta}\n```diff\n{d}\n```"
        if total + len(bloque) > config.MAX_DIFF:
            partes.append(f"### {ruta}: [omitido por tamaño]")
            continue
        partes.append(bloque)
        total += len(bloque)
    # cambios en la lista de archivos de datos
    ra = {a["ruta"] for a in hA["datos"]}
    rb = {a["ruta"] for a in hB["datos"]}
    nuevos, quitados = sorted(rb - ra), sorted(ra - rb)
    resumen = [f"Archivos de datos: A tiene {len(ra)}, B tiene {len(rb)}; "
               f"{len(nuevos)} nuevos en B, {len(quitados)} que ya no están en B."]
    if nuevos:
        resumen.append("Nuevos (máx. 40): " + ", ".join(nuevos[:40]))
    if quitados:
        resumen.append("Eliminados (máx. 40): " + ", ".join(quitados[:40]))
    return ("\n".join(resumen), ("\n\n".join(partes) or "(ningún archivo de metadatos cambió)"),
            "\n".join(cambiado))


def lineas_cambiadas(par, hA, hB):
    """Líneas que solo están en A (quitadas) y líneas que solo están en B (añadidas), por archivo.
    Un archivo nuevo o eliminado cuenta entero."""
    tA, tB = textos_meta(par, "A", hA), textos_meta(par, "B", hB)
    quitadas, anadidas = {}, {}
    for ruta in set(tA) | set(tB):
        a, b = tA.get(ruta), tB.get(ruta)
        if a is None:
            anadidas[ruta] = b.splitlines()
        elif b is None:
            quitadas[ruta] = a.splitlines()
        elif a != b:
            d = [l for l in difflib.unified_diff(a.splitlines(), b.splitlines(), lineterm="", n=0)
                 if not l.startswith(("+++", "---"))]
            quitadas[ruta] = [l[1:] for l in d if l.startswith("-")]
            anadidas[ruta] = [l[1:] for l in d if l.startswith("+")]
    return quitadas, anadidas


def tamano_real(h):
    """Suma del tamaño de los archivos de datos de una versión, en bytes."""
    return sum(a.get("tam") or 0 for a in h["datos"])


def datos_version(h, his, resp):
    """Lo que vale cada dato de una versión, con su código v0.1 (para el informe)."""
    cab = h.get("cabecera") or {}
    lic = cab.get("license")
    if not lic and isinstance((resp or {}).get("licencia"), dict):
        lic = resp["licencia"].get("valor")
    actual = (his or {}).get("actual") or {}
    return {
        "License (C000)": _txt(_conj(lic)) if lic else "—",
        "Language (C100)": (_txt({mla.nombre_idioma(c) for c in mla.normalizar_idiomas(_conj(cab.get("language")))})
                     if mla else _txt(_conj(cab.get("language")))),
        "Modality (C100)": _txt(_modalidades(h)) if _modalidades(h) else "tabular o texto",
        "Format type (C621)": ", ".join(f"{k} ({v})" for k, v in h["formatos"].items()) or "—",
        "Field delimiter (C622)": _txt({nombre_sep(s) for s in h["separadores"].values() if s}),
        "Separador decimal (C323, lo da Joan)": _txt({d for d in h.get("decimales", {}).values() if d}),
        "Commits hasta la versión (dato del par, no cuenta)": str(his["commits"]) if his else "—",
        "Contributors hasta la versión (C000)": str(len(his.get("autores") or [])) if his else "—",
        "Fecha de la versión (commit; dato del par, no cuenta)": str((his or {}).get("fecha_version") or "—")[:10],
        "Fecha de creación del repositorio (dato del par, no cuenta)": str(actual.get("fecha_creacion") or (his or {}).get("primer_commit") or "—")[:10],
        "Tamaño real de los datos (no cuenta: derivado, P2)": _mb(tamano_real(h)),
        "Tamaño declarado (no cuenta: derivado, P2)": _txt(_conj(cab.get("size_categories"))),
        "Downloads / Likes (C000; valor actual, no de la versión)":
            f"{actual.get('descargas', '—')} / {actual.get('likes', '—')} (consultado {actual.get('consultado', '—')})" if actual else "—",
    }
