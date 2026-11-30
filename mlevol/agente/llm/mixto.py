"""Backend "mixto" (escenario 3): reglas en todos los pares y el modelo solo si cambia el texto de los metadatos.

Qué texto de metadatos recibe el modelo en cada par (agente/llm/prompts.py):
  - extracción de A y de B (contexto_version): el texto de cada archivo de h["meta"] (README con su cabecera YAML,
    croissant.json, LICENSE, dataset_infos.json…), recortado a MAX_POR_ARCHIVO / MAX_CONTEXTO, y la parte de la
    cabecera YAML que ya está en ese README (h["yaml"]);
  - comparación (prompt_comparacion -> diff_metadatos): el diff del texto COMPLETO de cada archivo de h["meta"] y
    los archivos de metadatos nuevos o eliminados.
Es decir, recoleccion.metadatos.textos_meta(par, lado, h): {ruta: texto} de los archivos de h["meta"].

"Texto de metadatos cambiado": ese {ruta: texto}, normalizado (todo bloque de espacios, tabuladores y finales de
línea cuenta como un espacio), es distinto entre A y B. Un archivo de metadatos nuevo, eliminado o con otra ruta
cuenta como cambio.

El modelo también recibe cosas que NO son texto de metadatos y que aquí no cuentan: la lista de archivos de datos,
los formatos y los separadores medidos (de eso se ocupan las reglas del inventario y de la fragmentación).
"""

from agente.recoleccion.metadatos import textos_meta

BACKEND = "mixto"
BACKEND_MODELO = "ollama"          # el modelo de mixto es el de Ollama (el mismo de --modelo)


def normalizar(texto):
    """Sin diferencias de espacios ni de finales de línea."""
    return " ".join(texto.split())


def texto_metadatos(par, lado, h):
    """{ruta: texto normalizado} de los archivos de metadatos que ve el modelo en una versión."""
    return {ruta: normalizar(t) for ruta, t in textos_meta(par, lado, h).items()}


def texto_metadatos_cambia(par, hA, hB):
    """True si el texto de metadatos que recibe el modelo es distinto entre A y B (ver arriba)."""
    return texto_metadatos(par, "A", hA) != texto_metadatos(par, "B", hB)


def usa_modelo(backend, cambia):
    """¿Este backend pregunta al modelo en un par con (o sin) texto de metadatos cambiado?"""
    if backend == "ninguno":
        return False
    if backend == BACKEND:
        return bool(cambia)
    return True


def backend_del_modelo(backend):
    """El backend con el que se llama al modelo: mixto usa Ollama; los demás, el suyo."""
    return BACKEND_MODELO if backend == BACKEND else backend


def si_no(x):
    """sí/no para los CSV ('' si no se sabe)."""
    return "" if x is None else ("sí" if x else "no")
