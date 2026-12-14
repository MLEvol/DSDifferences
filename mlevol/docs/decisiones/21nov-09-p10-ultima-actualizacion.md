# 21-nov · 9. P10: la fecha de "última actualización" no es temporal

**Estado:** reclasificación propuesta el 21-nov (interpretación 9), pendiente de confirmar por Alberto.

**Caso:** fila 91 del Excel (P10, README nuevo con la fecha de última actualización), que estaba en A › temporal (dudoso).

**Decisión:** **no es temporal**: es **Other › Relevant › Creation date › Version** (grupo B1).

**Por qué:** en el árbol, Temporal solo tiene periodos de recolección y frecuencias (de recolección o publicación, y de muestreo).

**En el código y los datos:**
- `referencia_c100.csv`: fila 91, grupo B, subtipo B1.
- `agente/reglas/historial.py` · `regla_historial`: la fecha de cada versión sale del commit (`fecha_version`).
  **Desde el 8-dic** esa fecha ya no es C000: es un dato del par ([08dic-fecha-y-commits-no-son-c000.md](08dic-fecha-y-commits-no-son-c000.md)).
  La fecha del README de P10 (fila 91) la sigue detectando el modelo como texto libre (C000): queda pendiente.
- `agente/reglas/sin_sosten.py`: un temporal solo del modelo sin fecha en la cita se descarta.
