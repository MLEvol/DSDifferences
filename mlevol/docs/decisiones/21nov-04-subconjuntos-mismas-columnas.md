# 21-nov · 4. Subconjuntos distintos con las mismas columnas se unen

**Estado:** propuesta del 21-nov (interpretación 4), pendiente de confirmar por Alberto.

**Lo que no decía el diagrama:** si los subconjuntos (configuraciones) distintos con las mismas columnas son una sola tabla.

**Decisión:** **se unen como una tabla**, siguiendo el diagrama al pie de la letra.

**Por qué:** el diagrama no hace excepciones por subconjunto.

**Ejemplo:** P11 (`ner`, `subtask_a/b/c`).

**En el código:** `agente/reglas/fragmentacion.py` · `tablas_version`: agrupa los patrones de archivo solo por el conjunto de columnas (`frozenset(c)`), sin mirar la carpeta ni la configuración.
