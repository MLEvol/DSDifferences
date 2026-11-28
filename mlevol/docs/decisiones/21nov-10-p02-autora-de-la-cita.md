# 21-nov · 10. P02: quitar una autora de la cita es Citation

**Estado:** reclasificación propuesta el 21-nov (interpretación 10), pendiente de confirmar por Alberto.

**Caso:** P02, se quita una autora del BibTeX.

**Decisión:** **Other › Irrelevant › Citation**.

**Por qué:** en el árbol no hay nodo de autores.

**En el código:**
- `agente/reglas/cita.py` · `regla_cita`: un `otros_metadatos` cuya cita está en las líneas de la cita pasa a `cita`. Lo que cambia fuera de la cita en el mismo documento se registra aparte (19-nov, P02).
- `agente/reglas/cita.py` · `lineas_de_cita`: solo cuenta una sección de cita que tenga una cita de verdad (P20).
- `agente/taxonomia.py` · `nodo_c000`: `CITA` → "no (irrelevante)".
- Test: `tests/test_reglas_cita.py`.
