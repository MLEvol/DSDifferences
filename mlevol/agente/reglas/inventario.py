"""Cambios medidos en el inventario: formato, separador y lo que queda fuera de C100."""

from agente.recoleccion.metadatos import nombre_sep
from agente.util import extension, raiz_nombre


def cambios_inventario(hA, hB):
    """Cambios que se miden directamente, sin modelo: formato y separador.

    Devuelve (cambios_c100, cambios_fuera_de_c100).
    Formato: solo cuenta como C100 si un formato desaparece o si los archivos del formato
    nuevo tienen el mismo nombre que archivos de A (los mismos datos en otro formato).
    Si solo aparecen archivos nuevos de otro formato sin equivalente en A, se reporta
    como tablas nuevas (fuera de C100).
    """
    cambios, fuera = [], []
    fa, fb = set(hA["formatos"]), set(hB["formatos"])
    nuevas, quitadas = fb - fa, fa - fb
    if nuevas or quitadas:
        raices_A = {raiz_nombre(a["ruta"]) for a in hA["datos"]}
        con_equivalente = [a["ruta"] for a in hB["datos"]
                           if extension(a["ruta"]) in nuevas and raiz_nombre(a["ruta"]) in raices_A]
        valor_A = ", ".join(f"{k} ({v})" for k, v in hA["formatos"].items()) or "ninguno"
        valor_B = ", ".join(f"{k} ({v})" for k, v in hB["formatos"].items()) or "ninguno"
        if quitadas or con_equivalente:
            cambios.append({
                "elemento": "formato",
                "descripcion": "Cambia el formato de los archivos de datos"
                               + (f"; aparece {', '.join(sorted(nuevas))}" if nuevas else "")
                               + (f"; desaparece {', '.join(sorted(quitadas))}" if quitadas else "")
                               + (f" (p. ej. {con_equivalente[0]} tiene equivalente en A)" if con_equivalente else ""),
                "valor_A": valor_A, "valor_B": valor_B,
                "evidencia": "lista de archivos del repositorio",
                "archivo": "(inventario)",
            })
        else:
            n = sum(1 for a in hB["datos"] if extension(a["ruta"]) in nuevas)
            fuera.append({
                "tipo": "tablas_nuevas_o_eliminadas",
                "descripcion": f"Aparecen {n} archivos de datos en formato {', '.join(sorted(nuevas))} "
                               f"sin equivalente en A ({valor_A} -> {valor_B})",
                "origen": "inventario",
            })
    aj_a = {a["ruta"] for a in hA["ajenos"]}
    aj_b = {a["ruta"] for a in hB["ajenos"]}
    if aj_b - aj_a or aj_a - aj_b:
        partes = []
        if aj_b - aj_a:
            partes.append("aparece " + ", ".join(sorted(aj_b - aj_a)[:5]))
        if aj_a - aj_b:
            partes.append("desaparece " + ", ".join(sorted(aj_a - aj_b)[:5]))
        fuera.append({"tipo": "archivo_ajeno_al_dataset",
                      "descripcion": "Archivo de modelo (tokenizador o pesos), no del dataset: " + "; ".join(partes),
                      "origen": "inventario"})
    sa = {s for s in hA["separadores"].values() if s}
    sb = {s for s in hB["separadores"].values() if s}
    mismos = [r for r in hA["separadores"] if r in hB["separadores"]
              and hA["separadores"][r] and hB["separadores"][r]
              and hA["separadores"][r] != hB["separadores"][r]]
    if mismos or (sa and sb and sa != sb):
        cambios.append({
            "elemento": "separador",
            "descripcion": "Cambia el separador de campos de los CSV/TSV"
                           + (f" (mismo archivo: {', '.join(mismos[:3])})" if mismos else ""),
            "valor_A": ", ".join(nombre_sep(s) for s in sorted(sa)) or "no detectado",
            "valor_B": ", ".join(nombre_sep(s) for s in sorted(sb)) or "no detectado",
            "evidencia": "primeras líneas de los archivos",
            "archivo": "(inventario)",
        })
    return cambios, fuera


COMPRESIONES = (".gz", ".bz2", ".zst", ".xz", ".zip")


def _base_y_compresion(ext):
    """'.csv.gz' -> ('.csv', '.gz'); '.parquet' -> ('.parquet', '')."""
    for c in COMPRESIONES:
        if ext.endswith(c) and ext != c:
            return ext[: -len(c)], c
    return ext, ""


def subtipo_formato(hA, hB):
    """(4-dic, v0.1) Qué cambia en el formato MEDIDO de los archivos de datos:
      - "tipo": cambia el tipo de formato de los archivos tabulares (JSON -> Parquet, CSV -> Parquet): C621;
      - "compresion": mismo tipo tabular, otra compresión (.csv -> .csv.gz): C622 (criterio propio, anotado);
      - "no_tabular": solo cambian formatos no tabulares (vídeos, imágenes, PDF): no cuenta (P1).
    No cambia la descripción del cambio (va en el prompt del modelo): solo se añade el subtipo."""
    from agente.taxonomia import es_tabular
    fa, fb = set(hA["formatos"]), set(hB["formatos"])
    if not any(es_tabular("x" + e) for e in fa ^ fb):
        return "no_tabular"
    ta = {_base_y_compresion(e) for e in fa if es_tabular("x" + e)}
    tb = {_base_y_compresion(e) for e in fb if es_tabular("x" + e)}
    if {b for b, _ in ta} != {b for b, _ in tb}:
        return "tipo"
    return "compresion"
