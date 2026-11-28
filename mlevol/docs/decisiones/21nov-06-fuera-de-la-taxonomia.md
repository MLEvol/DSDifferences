# 21-nov · 6. Lo que no está en el árbol no sale

**Estado:** propuesta del 21-nov (interpretación 6), pendiente de confirmar por Alberto.

**Lo que no decía el diagrama:** qué hacer con las tareas, las etiquetas libres, el nombre, las columnas declaradas, el acceso (gated) y otros cambios de texto del README (grupo B).

**Decisión:** **no salen**. Se detectan y se guardan como "Fuera de la taxonomía (no sale)".

**Por qué:** el árbol es la lista de lo que interesa. Las columnas declaradas son esquema (C200).

**Ejemplos:** P07 (tarea), P15 (etiquetas).

**En el código:**
- `agente/taxonomia.py` · `FUERA_ESQUEMA` y el último `return` de `nodo_c000` (`"no (fuera de la taxonomía)"`).
- `agente/evaluacion/evaluar.py`: texto del grupo B ("Propuesta del 21-nov: solo sale lo que tiene nodo en el árbol").
