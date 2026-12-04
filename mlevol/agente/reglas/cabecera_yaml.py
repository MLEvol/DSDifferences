"""Cabecera YAML del README (15-nov): comparación campo a campo sin modelo."""

import json
import re

from agente.externos import mla
from agente.config import OTROS
from agente.util import _conj, _txt
from agente.config import ELEMENTOS
from agente.reglas.base import Contexto, Regla


CLAVES_YAML = {
    "licencia": ["license", "license_name", "license_link"],
    "idioma": ["language", "multilinguality"],
    "tarea": ["task_categories", "task_ids"],
    "procedencia": ["source_datasets", "annotations_creators", "language_creators"],
    "etiquetas_libres": ["tags"],
}
CLAVES_PROPIAS = {"configs", "dataset_info", "size_categories", "pretty_name"}   # tienen su propia comparación


def _licencia_norm(conj):
    """Misma licencia escrita de otra forma -> mismo valor. Primero la normalización y los alias de
    MLAssetSelection ('Llama 2 Community License' -> 'llama2'); después quitamos 'license' y los signos."""
    salida = set()
    for v in conj:
        v = mla.normalizar_licencia(v) if mla else v
        salida.add(re.sub(r"[^a-z0-9]", "", re.sub(r"\b(license|licence|licencia)\b", "", v.lower())) or v)
    return salida


def _configs(cab):
    """{configuración: {"splits": {split: rutas}, "default": bool}} de la clave configs."""
    cfgs = cab.get("configs")
    if isinstance(cfgs, dict):
        cfgs = [cfgs]
    out = {}
    for c in cfgs if isinstance(cfgs, list) else []:
        if not isinstance(c, dict):
            continue
        df, splits = c.get("data_files"), {}
        if isinstance(df, str):
            splits["train"] = (df,)
        elif isinstance(df, dict):
            for k, v in df.items():
                splits[str(k)] = tuple(sorted(map(str, v if isinstance(v, list) else [v])))
        elif isinstance(df, list):
            for e in df:
                if isinstance(e, dict):
                    pth = e.get("path")
                    splits[str(e.get("split", "train"))] = tuple(sorted(map(str, pth if isinstance(pth, list) else [pth])))
                else:
                    splits["train"] = splits.get("train", ()) + (str(e),)
        out[str(c.get("config_name", "default"))] = {"splits": splits, "default": bool(c.get("default"))}
    return out


def _clave_num(k):
    return (0, int(k)) if str(k).lstrip("-").isdigit() else (1, str(k))


def _buscar_clases(t, ruta, clases):
    if isinstance(t, dict):
        cl = t.get("class_label")
        if isinstance(cl, dict):
            n = cl.get("names")
            if isinstance(n, dict):
                n = [n[k] for k in sorted(n, key=_clave_num)]
            clases[ruta] = [str(x) for x in (n or [])]
        for k, v in t.items():
            if k != "class_label":
                _buscar_clases(v, ruta, clases)
    elif isinstance(t, list):
        for v in t:
            _buscar_clases(v, ruta, clases)


def _tipo(t):
    """El tipo de una columna como texto corto, sin los nombres de las clases (van aparte)."""
    s = json.dumps(t, sort_keys=True, ensure_ascii=False)
    return re.sub(r'"names": (\{[^{}]*\}|\[[^\[\]]*\])', '"names": "…"', s)[:160]


def _infos(cab):
    """dataset_info por configuración: columnas declaradas, clases, filas por split y tamaños."""
    di = cab.get("dataset_info")
    if isinstance(di, dict):
        di = [di]
    out = {}
    for d in di if isinstance(di, list) else []:
        if not isinstance(d, dict):
            continue
        cols, clases, f = {}, {}, d.get("features")
        if isinstance(f, list):
            for x in f:
                if isinstance(x, dict) and "name" in x:
                    tipo = {k: v for k, v in x.items() if k != "name"}
                    cols[str(x["name"])] = _tipo(tipo)
                    _buscar_clases(tipo, str(x["name"]), clases)
        elif isinstance(f, dict):
            for k, v in f.items():
                cols[str(k)] = _tipo(v)
                _buscar_clases(v, str(k), clases)
        filas = {str(sp.get("name")): sp.get("num_examples") for sp in d.get("splits") or [] if isinstance(sp, dict)}
        out[str(d.get("config_name", "default"))] = {"columnas": cols, "clases": clases, "filas": filas,
                                                      "bytes": (d.get("download_size"), d.get("dataset_size"))}
    return out


def regla_cabecera_yaml(hA, hB):
    """Compara campo a campo la cabecera YAML del README de A y B (sin modelo)."""
    a, b = hA.get("cabecera") or {}, hB.get("cabecera") or {}
    if not a and not b:
        return []
    out = []

    def nuevo(elemento, desc, va, vb, claves):
        out.append({"elemento": elemento, "descripcion": desc, "valor_A": va, "valor_B": vb,
                    "evidencia": "cabecera YAML del README: " + ", ".join(claves),
                    "archivo": "README.md", "origen": "regla"})

    # campos que son listas de valores: licencia, idioma, tareas, procedencia, etiquetas libres
    for elemento, claves in CLAVES_YAML.items():
        va = {k: _conj(a.get(k)) for k in claves}
        vb = {k: _conj(b.get(k)) for k in claves}
        if elemento == "licencia":
            va = {k: (_licencia_norm(v) if k != "license_link" else v) for k, v in va.items()}
            vb = {k: (_licencia_norm(v) if k != "license_link" else v) for k, v in vb.items()}
        if elemento == "idioma" and mla:   # (22-nov) idiomas en ISO 639-3, como MLAssetSelection: en = eng = English
            va = {k: (mla.normalizar_idiomas(v) if k == "language" else v) for k, v in va.items()}
            vb = {k: (mla.normalizar_idiomas(v) if k == "language" else v) for k, v in vb.items()}
        cambiadas = [k for k in claves if va[k] != vb[k]]
        if not cambiadas:
            continue
        entra = sorted(set().union(*(vb[k] - va[k] for k in cambiadas)))
        sale = sorted(set().union(*(va[k] - vb[k] for k in cambiadas)))
        titulo = {"licencia": "Cambia la licencia declarada", "idioma": "Cambian los idiomas declarados",
                  "tarea": "Cambian las tareas declaradas", "procedencia": "Cambia la procedencia declarada",
                  "etiquetas_libres": "Cambian las etiquetas libres (tags)"}[elemento]
        nuevo(elemento, titulo + (f"; aparece {_txt(set(entra))}" if entra else "")
              + (f"; desaparece {_txt(set(sale))}" if sale else ""),
              "; ".join(f"{k}: {_txt(va[k])}" for k in cambiadas),
              "; ".join(f"{k}: {_txt(vb[k])}" for k in cambiadas), cambiadas)

    # acceso: extra_gated_prompt, extra_gated_fields… (si el dataset pasa a pedir condiciones)
    ga = {k: json.dumps(v, sort_keys=True, ensure_ascii=False) for k, v in a.items() if str(k).startswith(("extra_gated", "gated"))}
    gb = {k: json.dumps(v, sort_keys=True, ensure_ascii=False) for k, v in b.items() if str(k).startswith(("extra_gated", "gated"))}
    if ga != gb:
        claves = sorted(set(ga) | set(gb))
        estado = "pasa a pedir condiciones de acceso" if gb and not ga else \
                 "deja de pedir condiciones de acceso" if ga and not gb else "cambian las condiciones de acceso"
        nuevo("acceso", f"El dataset {estado} ({', '.join(claves)})", "sí" if ga else "no", "sí" if gb else "no", claves)

    # configuraciones (subconjuntos) y sus splits
    ca, cb = _configs(a), _configs(b)
    cfg_cambiadas, hubo_cfg = set(), False
    if ca != cb:
        nuevas, quitadas = sorted(set(cb) - set(ca)), sorted(set(ca) - set(cb))
        cfg_cambiadas = set(nuevas) | set(quitadas)
        partes, splits, rutas = [], [], []
        if nuevas:
            partes.append(f"configuraciones nuevas: {_txt(set(nuevas))}")
        if quitadas:
            partes.append(f"configuraciones eliminadas: {_txt(set(quitadas))}")
        for c in sorted(set(ca) & set(cb)):
            sa, sb = set(ca[c]["splits"]), set(cb[c]["splits"])
            if sa != sb:
                splits.append(f"{c}: {_txt(sa)} → {_txt(sb)}")
            elif ca[c]["splits"] != cb[c]["splits"]:
                rutas.append(c)
        da = [c for c in ca if ca[c]["default"]]
        db = [c for c in cb if cb[c]["default"]]
        if da != db and (da or db):
            partes.append(f"la configuración por defecto pasa de {da[0] if da else '—'} a {db[0] if db else '—'}")
        if rutas:
            partes.append(f"cambian los archivos de {_txt(set(rutas), 5)}")
        if partes:
            nuevo("configuraciones", "Cambian las configuraciones (subconjuntos) declaradas: " + "; ".join(partes),
                  _txt(set(ca)), _txt(set(cb)), ["configs"])
        if splits:
            nuevo("split", "Cambian las particiones (splits) declaradas: " + "; ".join(splits[:5]),
                  None, None, ["configs"])
        hubo_cfg = bool(partes or splits)

    # dataset_info: tamaño declarado, columnas declaradas y valores categóricos
    ia, ib = _infos(a), _infos(b)
    comunes = sorted(set(ia) & set(ib))
    fmt = lambda d: ", ".join(f"{k} {v}" for k, v in d.items()) or "—"
    tam = []
    sa_, sb_ = _conj(a.get("size_categories")), _conj(b.get("size_categories"))
    if sa_ != sb_:
        tam.append(f"size_categories {_txt(sa_)} → {_txt(sb_)}")
    # configuraciones que solo están en el dataset_info de una versión (por ejemplo, un README nuevo):
    # si la clave configs ya las reportó, no se repiten (17-nov, par N01)
    solo_b = sorted(set(ib) - set(ia) - cfg_cambiadas)
    solo_a = sorted(set(ia) - set(ib) - cfg_cambiadas)
    for c in solo_b:
        tam.append(f"{c} (aparece en dataset_info): filas {fmt(ib[c]['filas'])}")
    for c in solo_a:
        tam.append(f"{c} (desaparece de dataset_info): filas {fmt(ia[c]['filas'])}")
    for c in comunes:
        if ia[c]["filas"] != ib[c]["filas"]:
            tam.append(f"{c}: filas {fmt(ia[c]['filas'])} → {fmt(ib[c]['filas'])}")
        elif ia[c]["bytes"] != ib[c]["bytes"]:
            tam.append(f"{c}: bytes (descarga, total) {ia[c]['bytes']} → {ib[c]['bytes']}")
    if tam:
        nuevo("tamano_declarado", "Cambia el tamaño declarado: " + "; ".join(tam[:4]) + (" …" if len(tam) > 4 else ""),
              None, None, ["size_categories" if sa_ != sb_ else "dataset_info"])
    esq, cls = [], []
    for c in solo_b:
        if ib[c]["columnas"]:
            esq.append(f"{c} (aparece): columnas {_txt(set(ib[c]['columnas']), 5)}")
    for c in solo_a:
        if ia[c]["columnas"]:
            esq.append(f"{c} (desaparece): columnas {_txt(set(ia[c]['columnas']), 5)}")
    for c in comunes:
        A_c, B_c = ia[c]["columnas"], ib[c]["columnas"]
        if A_c != B_c:
            nv, qt = sorted(set(B_c) - set(A_c)), sorted(set(A_c) - set(B_c))
            tp = sorted(k for k in set(A_c) & set(B_c) if A_c[k] != B_c[k])
            esq.append(f"{c}: " + "; ".join(x for x in (
                f"columnas nuevas {_txt(set(nv), 5)}" if nv else "",
                f"columnas eliminadas {_txt(set(qt), 5)}" if qt else "",
                f"cambia el tipo de {_txt(set(tp), 5)}" if tp else "") if x))
        for col in sorted(set(ia[c]["clases"]) & set(ib[c]["clases"])):
            x, y = ia[c]["clases"][col], ib[c]["clases"][col]
            if x != y:
                cls.append(f"{c}/{col}: " + ("las mismas clases en otro orden (cambia el número de cada clase)"
                                             if sorted(x) == sorted(y) else f"{x[:6]} → {y[:6]}"))
    if esq:
        nuevo("esquema_declarado", "Cambian las columnas declaradas en dataset_info: " + " | ".join(esq[:4]),
              None, None, ["dataset_info"])
    # splits declarados en dataset_info, solo si la clave configs no reportó ya configuraciones o splits
    if not hubo_cfg:
        sp = [f"{c}: {_txt(set(ia[c]['filas']))} → {_txt(set(ib[c]['filas']))}"
              for c in comunes if set(ia[c]["filas"]) != set(ib[c]["filas"])]
        sp += [f"{c}: aparecen {_txt(set(ib[c]['filas']))}" for c in solo_b if ib[c]["filas"]]
        sp += [f"{c}: desaparecen {_txt(set(ia[c]['filas']))}" for c in solo_a if ia[c]["filas"]]
        if sp:
            nuevo("split", "Cambian las particiones (splits) declaradas en dataset_info: " + "; ".join(sp[:5]),
                  None, None, ["dataset_info"])
    if cls:
        nuevo("valores_categoricos", "Cambian los valores de una columna categórica (class_label): " + " | ".join(cls[:4]),
              None, None, ["dataset_info"])

    # nombre (pretty_name): C000 en la v0.1 ("nombre" en la tabla de criterios, uso por terceros)
    if a.get("pretty_name") != b.get("pretty_name"):
        nuevo("nombre", f"Cambia el nombre del dataset (pretty_name): {a.get('pretty_name') or '—'} → "
                        f"{b.get('pretty_name') or '—'}", a.get("pretty_name"), b.get("pretty_name"), ["pretty_name"])
    # el resto de la cabecera (cualquier otro campo): otros_metadatos (C000 o C100, lo decide el modelo)
    vistos = {k for ks in CLAVES_YAML.values() for k in ks} | CLAVES_PROPIAS
    resto = sorted(k for k in set(a) | set(b) if k not in vistos and not str(k).startswith(("extra_gated", "gated"))
                   and json.dumps(a.get(k), sort_keys=True, default=str) != json.dumps(b.get(k), sort_keys=True, default=str))
    if resto:
        nuevo(OTROS, f"Otros campos de la cabecera YAML del README: {', '.join(resto)}",
              "; ".join(f"{k}: {json.dumps(a.get(k), ensure_ascii=False, default=str)[:80]}" for k in resto),
              "; ".join(f"{k}: {json.dumps(b.get(k), ensure_ascii=False, default=str)[:80]}" for k in resto), resto)
    return out


def unir_con_modelo(ctx, nuevos):
    """Añade los cambios de una regla. Si es un elemento de la definición (licencia, split) y el modelo
    ya lo vio, no se añade: se marca "ambos" y se anota la regla."""
    cambios = ctx.cambios
    for cr in nuevos:
        if cr["elemento"] in ELEMENTOS:
            mismos = [c for c in cambios if c["elemento"] == cr["elemento"]]
            if mismos:
                for c in mismos:
                    if c.get("origen") == "modelo":
                        c["origen"] = "ambos"
                    c.setdefault("regla", cr["descripcion"])
                    c["de_cabecera"] = str(cr.get("evidencia", "")).startswith("cabecera YAML")
                continue
        cambios.append(cr)


class ReglaCabeceraYaml(Regla):
    """Metadatos de las notas de Alberto en la cabecera YAML del README (15-nov)."""
    nombre = "cabecera_yaml"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLAS sin modelo: metadatos de las notas de Alberto en la cabecera YAML y modalidad.
        # Si es un elemento de la definición (licencia, split) y el modelo ya lo vio, se marca "ambos".
        unir_con_modelo(ctx, regla_cabecera_yaml(ctx.hA, ctx.hB))
        return ctx
