# 21-nov · 5. Umbral de filas repetidas: 90 %

**Estado:** propuesta del 21-nov (interpretación 5), pendiente de confirmar por Alberto.

**Lo que no decía el diagrama:** cuántas filas repetidas hacen falta para "ignorar el archivo pequeño".

**Decisión:** **90 %**: el archivo pequeño está casi entero dentro del grande. Si solo comparten algunas filas, se unen.

**Por qué:** si solo comparten unas filas, ignorar el pequeño perdería sus filas propias.

**Ejemplo:** P09 (los Parquet por categoría tienen el 100 % de sus filas en `overall`).

**En el código:**
- `agente/config.py` · `UMBRAL_REPETIDAS = 0.9` (con los topes `MAX_MB_FILAS` y `MAX_COMPARACIONES`).
- `agente/reglas/fragmentacion.py` · `filas_repetidas` y `resolver` (dentro de `regla_fragmentacion`): `frac >= UMBRAL_REPETIDAS`.
