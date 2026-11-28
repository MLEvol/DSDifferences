# 21-nov · 3. El grupo C del Excel (tablas nuevas o eliminadas) no sale como C100

**Estado:** propuesta del 21-nov (interpretación 3), pendiente de confirmar por Alberto y de comunicar a Cristina, Claudia y Lidia.

**Lo que no decía el diagrama:** cómo clasificar el grupo C de `revision_C100.md` (tablas nuevas o eliminadas).

**Decisión:** **no sale como C100**. Con otras columnas, el diagrama no las une (✗, C120: se anota y no sale). Con las mismas columnas, son filas nuevas (decisión 2).

**Por qué:** es la consecuencia directa del diagrama.

**Ejemplos:** P01, P07, P09, P11.

**En el código:**
- `agente/reglas/fragmentacion.py`: las líneas de `resumen["C120"]` ("tabla solo en B …: otras columnas, no sale").
- `agente/evaluacion/evaluar.py`: `tot["c_no_sale"]` ("Grupo C que no sale como C110").
- `agente/taxonomia.py` · `nodo_c000`: configuraciones con `estado_c100` `filas` u `otras_columnas` → "no".
