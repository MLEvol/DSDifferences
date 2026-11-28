# 21-nov · 7. P03: el split `pooled` nuevo es Train/Test split

**Estado:** reclasificación propuesta el 21-nov (interpretación 7), pendiente de confirmar por Alberto para actualizar el Excel.

**Caso:** fila 17 del Excel (P03, split `pooled` nuevo), que estaba en el grupo C.

**Decisión:** **C000 › Train/Test split** (grupo A).

**Por qué:** está declarado como split nuevo en la cabecera YAML.

**En el código y los datos:**
- `referencia_c100.csv`: fila 17, grupo A, elemento `split` ("reclasificada el 21-nov").
- `agente/evaluacion/evaluar.py`: párrafo "Reclasificadas el 21-nov".
- Lo detectan `agente/reglas/cabecera_yaml.py` (configuraciones y splits de la cabecera) y el modelo.
