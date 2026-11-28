# 21-nov · 8. P04: procedencia es Source

**Estado:** reclasificación propuesta el 21-nov (interpretación 8), pendiente de confirmar por Alberto.

**Caso:** fila 33 del Excel (P04: nombre y modelos que generan los datos), que estaba en B4 (procedencia).

**Decisión:** **C000 › Source** (grupo A › fuente).

**Por qué:** en el árbol, fuente y procedencia son el mismo nodo.

**En el código y los datos:**
- `agente/taxonomia.py` · `NODO`: `"fuente": "Source", "procedencia": "Source"`.
- `referencia_c100.csv`: fila 33, grupo A, elemento `fuente`.
- `agente/evaluacion/evaluar.py`: párrafo "Reclasificadas el 21-nov".
