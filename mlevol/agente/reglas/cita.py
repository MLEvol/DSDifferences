"""Citation (18-nov): sección Citation, BibTeX y CITATION.cff (Other › Irrelevant)."""

import re

from agente.config import CITA, OTROS
from agente.recoleccion.hechos_version import lineas_cambiadas
from agente.recoleccion.metadatos import es_readme, lineas_cabecera_readme, textos_meta
from agente.util import tiene_respaldo
from agente.reglas.base import Contexto, Regla


# Citation (Other › Irrelevant)
def es_archivo_cita(ruta):
    """¿Archivo de cita (CITATION*, .bib, .cff)?"""
    n = ruta.rsplit("/", 1)[-1].lower()
    return n.startswith("citation") or n.endswith((".bib", ".cff"))


MARCA_CITA = re.compile(r"\bcit(e|ed|es|ing|ation|ations|ar|a)\b|bibtex|@\w+\s*\{|doi\.org|\bdoi\b|arxiv|"
                        r"\b(19|20)\d{2}\b.*\bet al\b|\bet al\b.*\b(19|20)\d{2}\b", re.I)


def lineas_de_cita(texto):
    """Líneas de un documento que son una cita: los bloques ```bibtex, las entradas @article{...} y la
    sección "Citation" (o "How to cite") solo si de verdad contiene una cita: BibTeX, "please cite", un DOI,
    arXiv o "Autor et al. 2024". En P20 la sección se llamaba "Citation / links" y solo tenía enlaces.
    La sección termina en el siguiente encabezado o cuando se cierra su bloque BibTeX."""
    out, en_sec, en_fence, fence_bib, en_bib, llaves = set(), False, False, False, False, 0
    buf, buf_cita = [], False          # líneas de la sección de cita, y si alguna es de verdad una cita

    def cerrar_seccion():
        nonlocal buf, buf_cita, en_sec
        if buf_cita:
            out.update(buf)
        buf, buf_cita, en_sec = [], False, False

    for l in texto.splitlines():
        s = l.strip()
        m = re.match(r"^(#{1,6})\s+(.*)", s)
        if m and not en_fence:
            cerrar_seccion()
            # "References" no cuenta: suele ser una lista de enlaces, no una cita
            if re.search(r"\bcit(a|e|ation|ations|ing)\b|bibtex|c[oó]mo citar", m.group(2), re.I):
                en_sec = True
                buf.append(s)
                buf_cita = bool(re.search(r"bibtex", m.group(2), re.I))
            continue
        if s.startswith("```"):
            if not en_fence:
                en_fence, fence_bib = True, "bib" in s.lower()
                if fence_bib:
                    out.add(s)
                    buf_cita = buf_cita or en_sec
                elif en_sec:
                    buf.append(s)
            else:
                if fence_bib:
                    out.add(s)
                elif en_sec:
                    buf.append(s)
                cierra = en_sec
                en_fence, fence_bib = False, False
                if cierra:
                    cerrar_seccion()        # se cerró el bloque de la sección: fin de la cita
            continue
        if not en_bib and re.match(r"^@\w+\s*\{", s):
            en_bib, llaves = True, 0
            buf_cita = buf_cita or en_sec
        if en_bib:
            llaves += s.count("{") - s.count("}")
            if s:
                out.add(s)
            if llaves <= 0:
                en_bib = False
                if en_sec and not en_fence:
                    cerrar_seccion()
            continue
        if not s:
            continue
        if en_fence and fence_bib:
            out.add(s)
        elif en_sec:
            buf.append(s)
            if MARCA_CITA.search(s):
                buf_cita = True
    cerrar_seccion()
    return out


def regla_cita(par, hA, hB, cambios):
    """Los cambios en la cita (sección Citation del README, BibTeX, CITATION.cff) son "Other › Irrelevant ›
    Citation" en el esquema del 18-nov. Un otros_metadatos cuya cita del cambio está en esas líneas pasa a
    'cita'; si el único cambio de un documento es su cita, también. Si nadie la reportó, se añade."""
    tA, tB = textos_meta(par, "A", hA), textos_meta(par, "B", hB)
    quitadas, anadidas = lineas_cambiadas(par, hA, hB)
    de_cita, de_otras = {}, {}
    # la cabecera YAML del README la clasifica regla_cabecera_yaml: aquí no cuenta
    cab_readme = lineas_cabecera_readme(tA, tB)
    for ruta in set(quitadas) | set(anadidas):
        cita = set() if not es_archivo_cita(ruta) else None
        if cita is not None:
            cita = lineas_de_cita(tA.get(ruta, "")) | lineas_de_cita(tB.get(ruta, ""))
        # una línea que solo cambia de espacios está en las dos listas: no es un cambio
        iguales = {l.strip() for l in quitadas.get(ruta, [])} & {l.strip() for l in anadidas.get(ruta, [])}
        for l in quitadas.get(ruta, []) + anadidas.get(ruta, []):
            s = l.strip()
            if not s or s == "---" or s in iguales or (s in cab_readme and es_readme(ruta)):
                continue
            (de_cita if (cita is None or s in cita) else de_otras).setdefault(ruta, []).append(s)
    if not de_cita:
        return []
    texto_cita = "\n".join(l for ls in de_cita.values() for l in ls)
    marcados = []
    for c in cambios:
        if c["elemento"] != OTROS:
            continue
        ruta = str(c.get("archivo") or "")
        solo_cita = ruta in de_cita and ruta not in de_otras
        if solo_cita or (c.get("origen") == "modelo" and tiene_respaldo(c.get("evidencia"), texto_cita)):
            c["elemento"] = CITA
            c["descripcion"] = "Cita: " + str(c.get("descripcion") or "")
            marcados.append(c)
    nuevos = []
    if not marcados:
        ruta = sorted(de_cita, key=lambda r: (r != "README.md", r))[0]
        nuevos.append({"elemento": CITA,
                       "descripcion": f"Cambia la cita (sección Citation, BibTeX o CITATION) en {', '.join(sorted(de_cita))}",
                       "valor_A": None, "valor_B": None,
                       "evidencia": next((l for l in de_cita[ruta] if re.search(r"\w{3}", l) and not l.startswith("```")),
                                         de_cita[ruta][0])[:200],
                       "archivo": ruta, "origen": "regla"})
    # (19-nov, P02) Lo que cambia FUERA de la cita en un documento cuya cita ya se reportó: si ningún otro
    # cambio cita ese archivo, se registra aparte como otros_metadatos (en P02 la sección Versions del README
    # se quedaba sin registro al pasar a 'cita' el cambio del modelo, que hablaba de los autores del BibTeX).
    for ruta, lineas in sorted(de_otras.items()):
        if ruta not in de_cita:
            continue
        if any(str(c.get("archivo") or "") == ruta and c["elemento"] != CITA for c in cambios):
            continue
        ejemplo = next((l for l in lineas if re.search(r"\w{3}", l)), lineas[0])
        nuevos.append({"elemento": OTROS, "descripcion": f"{ruta}: cambios fuera de la cita ({len(lineas)} líneas)",
                       "valor_A": None, "valor_B": None, "evidencia": ejemplo[:200], "archivo": ruta, "origen": "regla"})
    return nuevos


class ReglaCita(Regla):
    """Citation (18-nov): sección Citation, BibTeX y CITATION.cff -> "Other › Irrelevant › Citation"."""
    nombre = "cita"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # REGLA (18-nov): la cita (sección Citation, BibTeX, CITATION.cff) es "Other › Irrelevant › Citation"
        ctx.cambios.extend(regla_cita(ctx.par, ctx.hA, ctx.hB, ctx.cambios))
        return ctx
