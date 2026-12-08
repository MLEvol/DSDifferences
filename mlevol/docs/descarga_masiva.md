# Descarga masiva: procesar los datasets de Hugging Face por bloques, en un orden aleatorio fijo

`python -m mlevol masiva …` recorre **todos** los datasets públicos de Hugging Face en un orden aleatorio fijado
con una semilla, por bloques (1 000 por defecto). En cada bloque hace la Fase 0 (elegibilidad) y la Fase 1
(versiones) **con el código actual de Joan** y el umbral de 24 h, y baja los pares con la descarga de mlevol (tope de
500 MB por par). Lo procesado es siempre un **prefijo** de ese orden. Cualquier prefijo es una muestra aleatoria
simple de la lista, así que en cualquier momento se puede sacar una muestra (p. ej. de 20 000) para analizarla sin
conexión en el servidor de GPU.

Se para y se reanuda sin repetir ni saltar datasets. Todo lo que hace falta para seguir está en la carpeta de la
descarga y en este repositorio, y no depende de ninguna máquina en particular.

> **Valores de los servidores.** Aquí solo hay variables (`$SERVIDOR_DESCARGA`, `$CARPETA_MASIVA`, `$USUARIO`, `$SERVIDOR_GPU`, `$DATASETS_DESTINO`, `$TEMPORALES`, `$HOME_SERVIDOR`). Los valores
> reales van en `mlevol/servidor/valores_servidor.sh`, que se crea a partir de `valores_servidor.ejemplo.sh` y que git
> ignora. **Nunca** escribas en el repositorio direcciones, usuarios, rutas, nombres de carpetas o de grupos, el
> estado de los discos ni las versiones de software de los servidores.

Índice: [1. En una página](#1-en-una-página) · [2. Método](#2-método-por-qué-un-prefijo-de-un-orden-aleatorio) ·
[3. Preparar el servidor de descarga](#3-preparar-el-servidor-de-descarga) · [4. Listar](#4-listar-una-vez) ·
[5. Procesar](#5-procesar-en-tmux) · [6. Estado](#6-estado) · [7. Parar y reanudar](#7-parar-y-reanudar)
([7.1 Pares con demasiados archivos o lentos](#71-pares-con-demasiados-archivos-o-que-tardan-demasiado),
[7.2 Aplicar el arreglo](#72-aplicar-el-arreglo-con-la-descarga-en-marcha)) ·
[8. Muestra](#8-sacar-la-muestra-de-20-000) · [9. Copiar y analizar](#9-copiar-la-muestra-al-servidor-de-gpu-y-analizarla) ·
[10. Disco lleno](#10-si-se-llena-el-disco) · [11. Tamaño y tiempo](#11-cuánto-ocupa-y-cuánto-tarda) ·
[12. Plan B](#12-plan-b-correrlo-en-el-servidor-de-gpu) · [13. Después del 16-dic](#13-después-del-16-dic-traspaso) ·
[14. Si Joan cambia su código](#14-si-joan-cambia-su-código) · [15. Carpetas y archivos](#15-carpetas-y-archivos) ·
[16. Cómo está hecho y pruebas](#16-cómo-está-hecho-y-pruebas)

## 1. En una página

Todo en el **servidor de descarga**, dentro de `tmux`, desde el clon del repositorio y con el venv ligero activado
(sección 3):

```bash
source mlevol/servidor/valores_servidor.sh       # define CARPETA_MASIVA (la usa masiva como --raiz)
python -m mlevol masiva comprobar                 # todo OK antes de empezar
python -m mlevol masiva listar --semilla 20261207  # una sola vez: la lista del día y el orden (unos minutos)
nice -n 10 ionice -c3 python -m mlevol masiva procesar --hasta 100000    # días; se reanuda con el mismo comando
python -m mlevol masiva estado                    # en otra ventana de tmux, cuando quieras
touch "$CARPETA_MASIVA/PARAR"                     # parar limpiamente (también a mitad de un par: se repite al seguir)
python -m mlevol masiva prever --bloque 4         # sin red: archivos que pedirá cada par y si pasa del tope
python -m mlevol masiva muestra -n 20000          # cuando el prefijo alcanzado sea ≥ 20 000
```

Y la muestra se copia al servidor de GPU con `rsync -aH` y se analiza con `python -m mlevol --sin-conexion`
(sección 9).

## 2. Método: por qué un prefijo de un orden aleatorio

1. `listar` pide a Hugging Face la lista completa de datasets (la misma llamada que `iter_all_dataset_ids` de Joan:
   `list_datasets` con `LISTING_FIELDS`, saltando los `disabled`). Si la paginación falla, repite el listado entero:
   **nunca se guarda una lista parcial**.
2. La lista se ordena por `dataset_id` (así no depende del orden en que la devuelve la API) y se baraja con
   `random.Random(semilla)`. Se guardan las dos: `poblacion/lista_AAAAMMDD.csv` y `poblacion/orden_s<S>.csv`, con el
   sha256 de cada una en `poblacion/orden.json`. Con la misma lista y la misma semilla sale siempre el mismo orden, en
   cualquier máquina.
3. `procesar` recorre ese orden por bloques, **siempre en orden**: lo hecho es siempre un prefijo (las posiciones
   1…P, sin huecos).

**Por qué es una muestra aleatoria.** Una permutación uniforme de la lista hace que sus primeros N elementos sean una
muestra aleatoria simple sin reemplazo de tamaño N de la lista: todos los subconjuntos de N datasets tienen la
misma probabilidad. Es el mismo diseño que el reservoir sampling de Joan (`run_sampling`), pero con tres ventajas
para una descarga que dura días:

| | reservoir sampling (Joan) | prefijo de un orden aleatorio (masiva) |
|---|---|---|
| Tamaño de la muestra | se fija **antes** de empezar | se decide **después**: cualquier prefijo vale |
| Varias muestras | una corrida por muestra, cada una recorre toda la lista | anidadas: la de 20 000 está dentro de la de 100 000 |
| Parar a mitad | la muestra no está completa hasta el final | lo hecho hasta ese momento ya es una muestra |
| Reproducible | depende del orden en que la API devuelve el listado, aunque se use semilla | lista guardada (con sha256) + semilla: siempre el mismo orden |

**Límites (se dicen en el `sampling_method` y conviene repetirlos al informar):**

- La población es la lista **del día del listado** (`fecha_lista` en `orden.json`). Los datasets creados después no
  están. Los borrados o restringidos después cuentan como `error` o `access_restricted`, como en el embudo de Joan.
- La elegibilidad se evalúa en el momento de procesar cada bloque, no el día del listado: un dataset puede recibir
  commits entre una cosa y otra. Es lo mismo que pasa con la Fase 0 de Joan.
- `--max-listado` (solo para pruebas) se queda con los **primeros** datasets que da la API, que no son aleatorios:
  queda marcado como PRUEBA en `orden.json`, en `estado` y en el `sampling_method`. **No lo uses en la descarga de
  verdad.**

El `funnel_summary.json` de la muestra lo calcula `compute_funnel_stats` de Joan, con `sample_size = N`,
`population_scanned` = tamaño de la lista y `sampling_method` = «prefijo_N_orden_aleatorio: prefijo de N de una
permutación aleatoria (semilla S) de la lista de datasets de Hugging Face del AAAA-MM-DD (M datasets)».

## 3. Preparar el servidor de descarga

### 3.1 El código

Con GitHub (en el **servidor de descarga**):

```bash
ssh "$SERVIDOR_DESCARGA"                          # escribe la contraseña
# en la carpeta donde quieras el clon (cd a ella)
git clone --branch mlevol/integracion https://github.com/MLEvol/DSDifferences.git DSDifferences
cd DSDifferences                                  # "la carpeta del clon" en el resto de este documento
```

Si el servidor no llega a GitHub, con el bundle (como en `docs/ejecucion_real_servidor.md`):

```bash
# en la laptop (Git Bash), desde el repositorio
git bundle create ~/Documents/DSDifferences_mlevol_integracion_$(date +%Y%m%d).bundle mlevol/integracion
scp ~/Documents/DSDifferences_mlevol_integracion_*.bundle "$SERVIDOR_DESCARGA:"     # a tu home allí
# en el servidor de descarga, en la carpeta donde quieras el clon
git clone --branch mlevol/integracion ~/DSDifferences_mlevol_integracion_*.bundle DSDifferences
cd DSDifferences
```

### 3.2 El venv ligero (Python sin el paquete para crear venvs)

`masiva` solo necesita `mlevol/requirements-descarga.txt`: **no** necesita pandas, numpy ni scipy (sección 16). En el
servidor de descarga, `python3 -m venv` no funciona porque falta el paquete que instala pip en los venvs, así que el
venv se crea sin pip y pip se instala después con `get-pip.py` (en el **servidor de descarga**):

```bash
# en la carpeta del clon
python3 --version                                 # hace falta 3.11 o más
python3 -m venv --without-pip venv_masiva
curl -fsSLO https://bootstrap.pypa.io/get-pip.py  # o wget; si no hay red para esto, cópialo desde la laptop con scp
venv_masiva/bin/python get-pip.py
rm get-pip.py
venv_masiva/bin/python -m pip install -r mlevol/requirements-descarga.txt
source venv_masiva/bin/activate                   # en cada sesión nueva
```

Si `python3 -m venv --without-pip` también falla, crea el venv con `virtualenv` si está instalado, o pídeselo al
responsable del servidor. `masiva comprobar` dice qué falta (Python < 3.11, fuera de un venv, sin pip, paquetes de
`requirements-descarga.txt` que no se pueden importar, `huggingface_hub` distinto del fijado, git, HF_TOKEN, espacio
o permiso de escritura) y qué hacer en cada caso.

### 3.3 El token y la carpeta

El token de Hugging Face va en `mlevol/.env` (git lo ignora). Para no dejarlo en el historial de bash ni en la
pantalla (en el **servidor de descarga**):

```bash
read -rs -p "HF_TOKEN: " T; printf 'HF_TOKEN=%s\n' "$T" > mlevol/.env; unset T; chmod 600 mlevol/.env; echo
```

Una variable `HF_TOKEN` del entorno gana al `.env`. Nunca enseñes el token: para revisar variables, usa
`sed 's/=.*/=***/' mlevol/.env`.

La carpeta de la descarga es `$CARPETA_MASIVA` (una carpeta nueva y vacía, en un disco con sitio; ver sección 11).
Añádela a tu copia de `valores_servidor.sh`, que se crea a partir de la plantilla:

```bash
cp mlevol/servidor/valores_servidor.ejemplo.sh mlevol/servidor/valores_servidor.sh   # si no existe aún
nano mlevol/servidor/valores_servidor.sh          # rellena al menos CARPETA_MASIVA (y las del servidor de GPU)
source mlevol/servidor/valores_servidor.sh
mkdir -p "$CARPETA_MASIVA"
```

Con `CARPETA_MASIVA` definida, ningún comando necesita `--raiz` (también se puede pasar `--raiz <carpeta>`).

### 3.4 Comprobar

```bash
python -m mlevol masiva comprobar
```

No se conecta a nada. Tiene que acabar con `0 error(es)`. Comprueba también que la carga ligera de Joan funciona,
que se pueden crear enlaces duros en la carpeta (la muestra no ocupa más) y el espacio libre.

## 4. Listar (una vez)

```bash
python -m mlevol masiva listar --semilla 20261207
```

- Tarda unos minutos (hay del orden de un millón de datasets; pide páginas con una pausa de 0,5 s,
  `--pausa-pagina-seg`). Si falla la paginación, repite el listado entero hasta 3 veces (`--intentos`).
- **Apunta la semilla** (queda también en `orden.json`). Cualquier número vale. Lo importante es no cambiarla.
- `listar` se niega a rehacer una lista que ya existe: la lista y el orden son fijos para toda la descarga.

## 5. Procesar (en tmux)

```bash
tmux new -s masiva                                # si se corta la conexión: ssh … y tmux attach -t masiva
cd …                                              # la carpeta del clon (donde clonaste el repositorio)
source venv_masiva/bin/activate; source mlevol/servidor/valores_servidor.sh
uptime; df -h "$CARPETA_MASIVA"                   # carga de la máquina y espacio libre, antes de empezar
nice -n 10 ionice -c3 python -m mlevol masiva procesar --hasta 100000
```

Por cada bloque de 1 000 posiciones:

1. **Fase 0** con `classify_dataset_safe` de Joan (2 hilos), con el umbral de 24 h. Los errores de límite o de red
   (`rate_limited`, `transient`) se reintentan una vez al final del bloque, tras `--espera-reintento-seg` (600 s).
2. **Fase 1** con `extract_versions_for_dataset` de Joan, en los mismos hilos. Los árboles se guardan para que la
   descarga no los pida otra vez.
3. Se escriben `eligibility_report.csv`, `versions.csv`, `failures.csv`, `pares.csv` y, **el último**,
   `fase01.json`.
4. **Descarga** de los pares, uno a uno. Antes de pedir nada, cada par se **prevé** con los árboles guardados (sin
   red): estado de Joan, archivos y bytes que pedirán Joan y el agente. Por encima de 500 MB queda `too_large` y por
   encima de 5 000 archivos distintos, `demasiados_archivos`: en los dos casos no se baja nada (sección 7.1). Un par
   que tarda más de `--max-seg-par` (1 h) se corta y queda `tiempo_agotado`.
5. `HECHO.json` y `avance.json`.

**Parámetros del método** (se fijan en `config.json` la primera vez; si después se pasa otro valor, `procesar` se
niega con código 5): `--tamano-bloque` (1000), `--horas` (24), `--max-dataset-mb` (500), `--max-archivos-par`
(5000; 0 = sin tope), `--formatos` (los de `config/formats.toml` de Joan) e `--incluir-grandes`. La semilla la fija
`listar`. `max_archivos_par` se añadió el 8-dic: en una carpeta empezada antes, `procesar` lo añade a `config.json`
solo si **ningún par ya intentado** pasa del tope (lo comprueba con los árboles guardados de todos los bloques y lo
anota en `parametros_agregados`); si alguno pasa, se niega con código 5 y no toca nada, salvo con
`--aplicar-tope-a-intentados`, que los reclasifica `demasiados_archivos` (secciones 7.1 y 7.2).

**Parámetros de ejecución** (se pueden cambiar en cada ejecución; cada `HECHO.json` guarda los usados):

| Opción | Por defecto | Para qué |
|---|---|---|
| `--hilos` | 2 | hilos de la Fase 0 y la Fase 1. Súbelo si `estado` da muchas menos peticiones/min que el límite y la máquina va desahogada (`uptime`) |
| `--pausa-seg` | 0.1 | pausa tras cada dataset (por hilo) y tras cada par |
| `--max-peticiones-min` | 180 | tope de llamadas por minuto a Hugging Face: todas las de Joan (Fase 0/1 y descarga) y **todas las del agente** (`recolectar`, `historial`, lecturas de columnas por `HfFileSystem`, `traer`). Cuenta **cada intento** (un reintento por 429 cuenta otra vez). 0 = sin tope |
| `--aplicar-tope-a-intentados` | — | aplicar `max_archivos_par` también a los pares ya intentados (bajados con un código sin el tope): quedan `demasiados_archivos`, con su estado original aparte y sin borrar sus archivos (sección 7.1). Solo hace falta una vez |
| `--max-seg-par` | 3600 | segundos como mucho por par: si se pasa, el par se corta antes de su siguiente petición, se borra lo del agente y queda `tiempo_agotado`; el bloque sigue. 0 = sin tope |
| `--espera-reintento-seg` | 600 | espera antes de reintentar los errores de límite o de red de un bloque |
| `--min-libre-gb` | 50 | para limpiamente (código 2) si quedarían menos GB libres |
| `--nice` | 10 | prioridad baja (además del `nice`/`ionice` del comando) |
| `--hasta N` | — | parar al alcanzar el prefijo N |
| `--max-bloques K`, `--max-pares N` | — | parar tras K bloques o N pares en esta ejecución (pruebas) |

Los temporales (clones sin contenido de git de la Fase 0) van a `$CARPETA_MASIVA/tmp` y la caché de Hugging Face a
`$CARPETA_MASIVA/hf_cache`. Nada crece fuera de la carpeta.

Registro: en pantalla y en `$CARPETA_MASIVA/registro_masiva.txt`; por bloque, `bloques/<k>/registro.txt`,
`tiempos_fase01.csv` (segundos de cada dataset) y `descarga/tiempos_descarga.csv` (de cada par: estado, bytes,
segundos, **archivos previstos** de Joan y del agente y **peticiones** del limitador durante el par).

**Límite de Hugging Face y medición.** La API admite 1 000 peticiones cada 5 min por token; el limitador va a
180/min (900 cada 5 min). El limitador cuenta **llamadas**, y una llamada puede hacer más de una petición HTTP (un
`list_repo_tree` paginado, la primera apertura de `HfFileSystem`). Por eso `masiva` mide además las peticiones HTTP
**reales** a `huggingface.co/api/…` (un gancho en el cliente de `huggingface_hub`; no limita nada) y guarda el
máximo por ventana de 5 min en `fase01.json` y en `descarga/http.json`. `estado` lo muestra: si pasa de 1 000, baja
`--max-peticiones-min` (p. ej. a 150).

**`failures.csv` con cerrojo.** Joan escribe `failures.csv` desde varios hilos abriéndolo en modo «añadir» sin
cerrojo, y dos escrituras a la vez pueden pisarse (pasó en la Fase 0 de srv_a_fork del 25-nov: una fila rota que
dbt rechazó). `masiva` serializa esas escrituras (sin tocar el código de Joan), `estado` cuenta las filas rotas que
haya en los bloques ya hechos y `muestra` las deja fuera (quedan en `muestra.json`, `failures_filas_descartadas`).

## 6. Estado

```bash
python -m mlevol masiva estado                    # se puede usar con procesar en marcha (solo lee)
python -m mlevol masiva estado --objetivos 20000,50000,100000 --medir    # --medir: recorre la carpeta (lento)
python -m mlevol masiva estado --json
```

Dice: el prefijo alcanzado, el bloque en curso, los elegibles (con 24 h y con el umbral del código de Joan), los
pares, los descargados, los `too_large`, los `demasiados_archivos` (con el tope) y los `tiempo_agotado` (cada uno
aparte), los errores (Fase 0, restringidos, Fase 1 y descarga), las **peticiones/min** del limitador (Fase 0/1,
descarga y total) y el máximo de peticiones HTTP a la API por ventana de 5 min, las filas rotas de `failures.csv`,
los GB usados y libres, el **ritmo real** y la previsión para cada objetivo: tiempo, GB y si cabe en el disco. Si hay
bloques hechos con commits distintos pero el mismo código de Joan (`src/` y `config/`), lo dice: solo cambió
`mlevol/`.

```bash
python -m mlevol masiva prever --bloque 4         # sin red y sin escribir nada: la previsión de cada par
python -m mlevol masiva prever --todos --solo-grandes    # solo los que pasan del tope, en todos los bloques
```

`prever` da, por par, el estado inicial de Joan, los archivos y MB que pedirán Joan y el agente, el total (con `>` si
pasa de `max_archivos_par`) y su estado en `tiempos_descarga.csv` (o `pendiente`). Usa los mismos árboles y la misma
función que la descarga.

El ritmo se calcula con los bloques **terminados en esta máquina** (la media global y la de los 10 últimos). Antes de
terminar el primero, da una estimación provisional con la Fase 0/1 del bloque en curso, que se queda corta porque
no cuenta la descarga. Mira `estado` después del primer bloque para decidir `--hasta` y avisar al asesor.

## 7. Parar y reanudar

- **Parar limpiamente:** `touch "$CARPETA_MASIVA/PARAR"`. En la Fase 0/1 termina el dataset en curso; en la
  descarga, el par en curso se corta **antes de su siguiente petición** (como mucho espera una petición: un archivo
  de ≤ 500 MB o los reintentos de un 429). Ese par no se apunta, se borra lo del agente y se repite entero al
  reanudar. Sale con código 0 y el archivo `PARAR` se borra solo al salir.
- **Ctrl-C** (o un corte de luz, o que maten el proceso) también es seguro: el bloque a medias se rehace o se
  sigue. El par en curso deja la marca `agente/cache/<par>/.EN_CURSO`: al reanudar, lo del agente de ese par se borra
  y se baja de nuevo (en `tiempos_descarga.csv` sale «se borraron los restos…»). Sin marca (código de antes del 8-dic)
  pasa lo mismo si la carpeta es de un par **sin fila** en `tiempos_descarga.csv`, porque ese par nunca terminó. En `hf_cache/` pueden quedar
  `.incomplete` de un archivo a medias: son inofensivos (Hugging Face los retoma o los sustituye).
- **Reanudar:** se relanza **el mismo comando**. Los bloques con `HECHO.json` se saltan. Si un bloque tiene
  `fase01.json`, solo se sigue su descarga (salta los pares ya intentados). Si no lo tiene, se rehace su Fase 0/1
  desde el principio: como mucho se repiten las llamadas de un bloque, pero nunca hay filas repetidas.
- `EN_CURSO.lock` impide dos `procesar` a la vez sobre la misma carpeta. Si quedó de un corte y `procesar` se niega
  (código 6), comprueba con `ps aux | grep "mlevol masiva"` que no hay otro y relanza con `--forzar-cerrojo`.

Códigos de salida: 0 bien (también al parar por `PARAR`, `--hasta`, `--max-bloques` o `--max-pares`); 1 fallo; 2
falta de espacio; 3 import bloqueado o uso de un módulo sustituido (sección 14); 4 módulos prohibidos cargados; 5
método distinto de `config.json`, o lista u orden cambiados (sha256); 6 ya hay otro `procesar`; 130 Ctrl-C.

### 7.1 Pares con demasiados archivos o que tardan demasiado

**Qué pasó (8-dic).** La descarga estuvo más de 2 h en el par `M00004_0004` (`FrontisAI/OpenMLE-Tasks`). No estaba
colgada: bajaba miles de archivos pequeños. Con sus árboles y las mismas funciones de la descarga:

| | Archivos | Tamaño |
|---|---|---|
| Árbol A / B | 42 078 / 47 239 | 156 MB / 343 GB (casi todo fuera de los formatos tabulares) |
| Joan (`pending`: `fa` + `fb`) | 11 508 + 13 510 = **25 018** (25 015 `.json`) | **36,2 MiB** |
| Agente (lecturas de columnas, una por patrón) | 9 450 + 11 075 = 20 525 | — |

Joan solo pone tope a los **bytes** (500 MB) y aquí eran 36 MiB, así que el par era `pending`. El limitador contaba
cada archivo (incluso los ya bajados), a 3 por segundo: ≥ 2,3 h solo para Joan, y luego unas 20 000 lecturas del
agente que **no** pasaban por el limitador (y podían provocar 429). En total, unas 4–7 h para un par.

**Dos topes nuevos:**

- **`demasiados_archivos`** (método, `max_archivos_par` en `config.json`, 5 000). Cuenta los **archivos distintos
  que el par pide a Hugging Face**: los de Joan (`fa` ∪ `fb` si va a comparar) y los del agente (metadatos, una
  lectura de columnas por patrón y las tablas para las filas repetidas). Se calcula **sin red** con los árboles
  guardados, antes de pedir nada, así que es reproducible: con el mismo método, los mismos pares quedan fuera. El
  par se apunta como intentado (no se repite) con `agente.aplica = false` en el manifiesto. Referencia: en los 189
  pares de las ejecuciones reales de noviembre el máximo fue de unos 2 900 archivos (24 min).
- **`tiempo_agotado`** (ejecución, `--max-seg-par`, 3 600 s). Red de seguridad: depende de la red y **no es
  reproducible**, así que `estado` lo cuenta aparte, como pérdida de la ejecución. Con el tope de 5 000 archivos no
  debería saltar. El par queda intentado y `procesar` no lo repite; si salta a menudo, se mira con `prever` y
  `tiempos_descarga.csv` y se decide con el asesor (no hay una orden para repetir un solo par).

**En la muestra y en el análisis.** Un par `demasiados_archivos` **sigue en la muestra** (`versions.csv`,
`pares.csv`, el embudo y `tiempos_descarga.csv` no cambian), pero **no se analiza**:

- **En las tablas de Joan sale como `download_failed`.** En `comparison_status.csv` (y por tanto en dbt y en la
  interfaz) su `status` es `download_failed`: es el estado que Joan da a un par cuyos archivos no se bajaron, y uno de
  los que acepta su warehouse. En el análisis sin conexión, mlevol hace que Joan lo dé **sin leer ningún archivo**,
  aunque estén en la caché (`integracion/joan.py`, `no_comparar_demasiados`). Así un par reclasificado (sección 7.2),
  que sí tiene sus archivos, queda igual que uno que nunca se bajó.
- **El motivo real está en `tiempos_descarga.csv` y en el manifiesto** (`descarga/manifiesto.json`):
  `estado_descarga = demasiados_archivos`, los archivos previstos (`archivos_previstos`, de Joan y del agente) y, en
  los reclasificados, el estado que tenían antes (`estado_descarga_original`, `estado_joan_original`,
  `estado_agente_original`; en el manifiesto, `original`), con la fecha en `error` y en `agente.reclasificado`. En
  `config.json` (`parametros_agregados.max_archivos_par.reclasificados`) está la lista. El informe común de mlevol
  (`informe_comun_sin_conexion.csv`) muestra las dos cosas: `estado_joan = download_failed` y
  `estado_descarga = demasiados_archivos`.
- El agente da `no_aplica`. En `muestra.json` el par cuenta en `estados_descarga`.
- Sus archivos **no se copian a la muestra** (ni su `agente/cache/<par>` ni la caché de HF de un repositorio cuyos
  pares de la muestra son todos `demasiados_archivos`). En la carpeta de la descarga se quedan.

`tiempo_agotado` es distinto: Joan lo compara si sus archivos llegaron a bajarse (si no, `download_failed`), como
un par `incompleta`.

**Pares ya intentados antes del tope (`--aplicar-tope-a-intentados`).** El tope se añadió con la descarga en marcha.
Si el proceso de antes ya había bajado un par que pasa del tope (el 9-dic, `M00004_0004`, y quizá `M00014_0015`),
`procesar` se niega a añadir el tope (código 5) y da la lista. Con `--aplicar-tope-a-intentados` esos pares se
**reclasifican** `demasiados_archivos`, para que todos los pares de la muestra sigan la misma regla:

- `tiempos_descarga.csv`: `estado_descarga = demasiados_archivos`, `estado_joan` (`demasiados_archivos` si iba a
  comparar) y `estado_agente = no_aplica`; el estado de antes en las columnas `*_original` y una nota con la fecha en
  `error`. Los bytes y los segundos medidos se quedan (ese tiempo sí se gastó).
- `manifiesto.json`: lo mismo, `agente.aplica = false`, la lista de archivos de Joan vacía y lo de antes en
  `original`.
- `HECHO.json` del bloque: recuentos de la descarga recalculados y `reclasificados`. `estado` los cuenta («N
  reclasificados») y da también el ritmo **sin** su tiempo, que es el que usa para la previsión (no se repetirá).
- `config.json`: `parametros_agregados.max_archivos_par` con `reclasificados` y `aplicado_a_intentados` (fecha,
  commit y pares de cada vez). Todo sale también en el registro.
- **No se borra nada**: sus archivos se quedan en `hf_cache/` y en `agente/cache/<par>`.

Es idempotente: repetir la opción solo reclasifica los que falten (por ejemplo, otro par grande que el proceso de
antes bajó antes de pararlo). Sin la opción, `procesar` no mira los pares ya intentados si `config.json` ya tiene el
tope. Un par ya intentado sin árbol guardado (sin previsión) da siempre código 5.

### 7.2 Aplicar el arreglo con la descarga en marcha

El arreglo solo cambia `mlevol/` (el código de Joan, `src/` y `config/`, es el mismo), así que **la Fase 0/1 no
cambia** y la regla de la sección 14 no aplica. Todo en el **servidor de descarga**, en la carpeta del clon (`cd` a
donde clonaste el repositorio).

**Parar el proceso de antes: Ctrl-C, no `PARAR`.** Con el código de antes, `PARAR` espera a que **termine el par en
curso**: si es uno grande (como `M00014_0015`, 5 916 archivos), puede tardar media hora o más y quedaría intentado. Con
Ctrl-C se corta ya. El par en curso no queda apuntado en `tiempos_descarga.csv`, y el código de antes no ponía la
marca `.EN_CURSO`, pero el código nuevo trata **cualquier `agente/cache/<par>` sin fila en `tiempos_descarga.csv`**
como restos de un corte: lo borra antes de bajar ese par (sale en `error`: «se borraron los restos… sin marca
.EN_CURSO»). Lo que haya quedado a medias en `hf_cache/` son `.incomplete` inofensivos.

```bash
# 1. Parar el proceso de antes: en su ventana de tmux, Ctrl-C (y esperar a que vuelva el prompt)
tmux attach -t masiva
ps aux | grep "mlevol masiva" | grep -v grep       # no debe salir ningún procesar
ls "$CARPETA_MASIVA/EN_CURSO.lock" 2>/dev/null     # si existe y no hay proceso, relanzar (paso 4) con --forzar-cerrojo

# 2. En la carpeta del clon: traer el código
source venv_masiva/bin/activate; source mlevol/servidor/valores_servidor.sh
git log --oneline -1                               # el commit de antes, para el paso siguiente
git pull --ff-only                                 # o con el bundle (sección 3.1): git fetch ~/<bundle> mlevol/integracion && git merge --ff-only FETCH_HEAD
git diff --stat b70a7e0 HEAD -- src config         # debe salir VACÍO: el código de Joan no cambió

# 3. Comprobar y ver qué pares se reclasificarán (sin red, solo lectura)
python -m mlevol masiva comprobar
python -m mlevol masiva prever --todos --solo-grandes
#    "Ya intentados que pasan del tope …": M00004_0004 (y M00014_0015 si el proceso de antes llegó a bajarlo)

# 4. Relanzar con la opción (solo hace falta esta vez; después, el mismo comando de siempre)
nice -n 10 ionice -c3 python -m mlevol masiva procesar --hasta 100000 --aplicar-tope-a-intentados

# 5. En otra ventana de tmux
python -m mlevol masiva estado
```

En el registro se verá:

- `config.json: se añade max_archivos_par=5000. Comprobados N pares ya intentados (…): el que más pide sin pasar del
  tope es … con M archivos; K pasaban del tope y se reclasificaron demasiados_archivos.`, con una línea
  `reclasificado: bloque 4, M00004_0004 FrontisAI/OpenMLE-Tasks: … archivos previstos > 5000; antes completa (sus
  archivos se quedan en hf_cache)` por par.
- Los demás pares ya intentados no cambian. `tiempos_descarga.csv` de los bloques ya hechos se reescribe con las
  columnas nuevas al final (vacías en las filas de antes).
- Si `M00014_0015` no llegó a bajarse, al llegar a él queda `demasiados_archivos` sin pedir nada, como cualquier par
  nuevo que pase del tope.
- `estado`: `demasiados_archivos K (tope 5000; K reclasificados …)` y la línea «Ritmo sin los pares reclasificados».

Si en el paso 4 sale **código 5** diciendo que un par ya intentado «no se puede prever», le falta el árbol guardado:
no lo arregles a mano; anótalo y consúltalo.

**`hf_cache`:** lo que bajó el proceso de antes de los pares reclasificados (p. ej.
`hf_cache/datasets--FrontisAI--OpenMLE-Tasks`) se queda: no estorba y no pasa a las muestras. Si se quiere recuperar
el espacio, solo con `procesar` parado y sabiendo que entonces el cambio ya no se puede deshacer con esos archivos:
`du -sh` y `rm -rf` de esa carpeta.

## 8. Sacar la muestra de 20 000

Cuando `estado` diga que el prefijo alcanzado es ≥ 20 000 (se puede hacer con `procesar` en marcha):

```bash
python -m mlevol masiva muestra -n 20000          # crea $CARPETA_MASIVA/muestras/m20000/ (--destino para otra)
```

Es una carpeta de medición normal: `eligibility_report.csv`, `versions.csv` y `pares.csv` de las posiciones 1…20 000
(también las del bloque partido), `joan/run_1/` con el embudo real (`funnel_summary.json`, sección 2), `descarga/`
(manifiesto, tiempos, árboles y caché de Hugging Face de esos pares), `agente/cache/` y `muestra.json` (procedencia).
Los archivos son **enlaces duros** a los de los bloques: en el mismo disco no ocupa más. Se puede sacar más de una
muestra (`-n 50000`), y la de 20 000 queda dentro de la de 50 000.

## 9. Copiar la muestra al servidor de GPU y analizarla

**Copiar** (desde el **servidor de descarga**, en tmux; pide la contraseña del servidor de GPU). La caché de Hugging
Face usa enlaces simbólicos y la muestra enlaces duros: **siempre `rsync -aH`**, nunca `scp -r`:

```bash
du -sh "$CARPETA_MASIVA/muestras/m20000"
ssh $USUARIO@$SERVIDOR_GPU "df -h $DATASETS_DESTINO; mkdir -p $DATASETS_DESTINO/mediciones"
rsync -aH --partial --info=progress2 "$CARPETA_MASIVA/muestras/m20000/" \
    $USUARIO@$SERVIDOR_GPU:$DATASETS_DESTINO/mediciones/masiva_m20000/
```

Si se corta, relanza el mismo `rsync`. Si la copia directa no funciona, usa las alternativas por la laptop de
`mlevol/servidor/LEEME_medicion.md` (sección 4, con `tar`).

**Analizar** (en el **servidor de GPU**, en tmux y con el entorno de `docs/ejecucion_real_servidor.md`):

```bash
source "$HOME_SERVIDOR/entorno_mlevol.sh"         # sin conexión: HF_HUB_OFFLINE=1
cd "$HOME_SERVIDOR/DSDifferences"
python -m mlevol --sin-conexion --salida "$MEDICIONES/masiva_m20000" --backend ollama --modelo qwen2.5:7b \
    --horas 24 --max-dataset-mb 500               # o --backend ninguno, sin modelo
python mlevol/servidor/armar_run_dir.py --salida "$MEDICIONES/masiva_m20000" --destino "$EJECUCION/run_dir/joan" \
    --nombre run_mlevol_masiva_m20000 --variante joan
```

`--horas` y `--max-dataset-mb` tienen que ser los de `config.json` de la descarga. `armar_run_dir.py` toma la Fase 0
y el embudo de `joan/run_1/`, que es la muestra aleatoria con su `sampling_method`. A partir de ahí, `dbt` y la
interfaz como en `docs/ejecucion_real_servidor.md` (secciones 7 y 8).

## 10. Si se llena el disco

`procesar` mira el espacio antes de cada bloque y antes de cada par. Si quedarían menos de `--min-libre-gb` GB, para
limpiamente con código 2 («ESPACIO») sin dejar nada a medias. Entonces:

1. `python -m mlevol masiva estado --medir` y `df -h "$CARPETA_MASIVA"`: cuánto ocupa y cuánto queda.
2. **No borres nada de `bloques/` ni de `hf_cache/`**: es lo que forma las muestras. Borrar una muestra tampoco
   libera espacio (son enlaces duros), salvo la copia del servidor de GPU, que no está en este disco.
3. Opciones, por orden: (a) pedir más espacio o mover **toda** la carpeta a otro disco con `rsync -aH` (después,
   cambiar `CARPETA_MASIVA` y relanzar: el orden se comprueba con el sha256); (b) parar en el prefijo alcanzado (ya
   es una muestra válida); (c) el plan B (sección 12). Bajar `--min-libre-gb` solo con permiso del responsable del
   servidor.

## 11. Cuánto ocupa y cuánto tarda

Estimación previa (de las mediciones de noviembre): el millón de datasets da unos 4 600 pares y unos 330 GB (≈
72 MB por par, ≈ 0,33 MB por dataset), en unos 11 días. Proporcionalmente:

| Prefijo | Pares (≈) | Disco (≈) | Tiempo (≈, estimación previa) |
|---|---|---|---|
| 20 000 | 90 | 7 GB | 2 días |
| 100 000 | 460 | 33 GB | 1–2 semanas, según el ritmo real |
| todo (≈ 1 millón) | 4 600 | 330 GB | semanas |

Más el margen de `--min-libre-gb` (50 GB) y los temporales. **Son estimaciones: las cifras buenas son las de
`estado`**, que usa el ritmo real de la máquina desde el primer bloque.

**Referencia de la prueba en la laptop (7-dic, 100 datasets, 2 hilos):** Fase 0, 0,73 s por dataset; Fase 1, unos
46 s por elegible (un solo dataset con 12 versiones tardó 226 s); Fase 0/1 en conjunto, 3,95 s por dataset;
36 peticiones por minuto, lejos del tope de 180. En ese bloque, 7 de 100 datasets eran elegibles y salieron 22
pares, muchos más que en la población (≈ 0,5 pares por 100 datasets), porque `--max-listado` toma los primeros que
da la API, que no son aleatorios. **No sirve para estimar el servidor de descarga**: tiene una CPU más antigua y
otra red. Como la Fase 1 depende de pocos datasets muy lentos, el ritmo de los primeros bloques varía mucho: fíate
de la media cuando haya varios bloques.

## 12. Plan B: correrlo en el servidor de GPU

Si el servidor de descarga va demasiado lento o se queda sin espacio, los **mismos comandos** funcionan en el
servidor de GPU: llega a Hugging Face y tiene el venv completo (la carga ligera funciona igual con pandas instalado:
el bloqueador impide que se cargue). **Solo con permiso del responsable del servidor**, porque es una máquina
compartida para analizar y esto la usa días.

Qué cambia:

- **El entorno.** No cargues `entorno_mlevol.sh` en esa sesión: pone `HF_HUB_OFFLINE=1` y un `HF_TOKEN` de relleno
  para trabajar sin conexión (`masiva` lo detecta y se niega). Usa una sesión de tmux propia:

  ```bash
  tmux new -s masiva
  cd "$HOME_SERVIDOR/DSDifferences"; source mlevol/servidor/valores_servidor.sh; source venv/bin/activate
  export CARPETA_MASIVA="$DATASETS_DESTINO/masiva"      # en la carpeta de datos, nunca en el disco raíz
  export TMPDIR="$TEMPORALES/tmp" PIP_CACHE_DIR="$TEMPORALES/pip"; mkdir -p "$CARPETA_MASIVA" "$TMPDIR"
  python -m mlevol masiva comprobar                     # HF_TOKEN en mlevol/.env de este clon (sección 3.3)
  ```

  `masiva` ya guarda la caché de Hugging Face y sus temporales dentro de `$CARPETA_MASIVA`.
- **Los límites.** Los mismos o más prudentes (`--hilos 2`, `nice`/`ionice`). Mira `uptime` y `nvidia-smi` antes,
  y para (`PARAR`) si hace falta la máquina.
- **Sin copia final.** `muestra` deja la carpeta en el propio servidor de GPU: se analiza directamente con
  `--salida "$CARPETA_MASIVA/muestras/m20000"` (o con `--destino "$DATASETS_DESTINO/mediciones"` al crearla). No hace
  falta `rsync`.

**Seguir allí una descarga empezada en el servidor de descarga:** `touch "$CARPETA_MASIVA/PARAR"`, esperar a que
salga, y copiar **la carpeta entera** (lista, orden, `config.json`, bloques y `hf_cache`) desde el servidor de
descarga:

```bash
rsync -aH --partial --info=progress2 "$CARPETA_MASIVA/" $USUARIO@$SERVIDOR_GPU:$DATASETS_DESTINO/masiva/
```

En el servidor de GPU, `masiva estado` y el mismo `procesar` de antes: comprueba el sha256 del orden y sigue en el
primer bloque sin terminar. La primera vez dirá que `EN_CURSO.lock` es de otra máquina si quedó de un corte: con
`--forzar-cerrojo`, después de comprobar que en el servidor de descarga ya no corre nada. Si se prefiere no copiar
nada, se puede empezar una carpeta nueva en el servidor de GPU copiando **solo `poblacion/`** (la misma lista y la
misma semilla dan el mismo orden), pero entonces se repite el trabajo ya hecho.

## 13. Después del 16-dic: traspaso

Lo necesario para seguir está en dos sitios: este repositorio (código y documentos) y la carpeta `$CARPETA_MASIVA`
(lista, orden, `config.json`, bloques, registros). No depende de la laptop de nadie.

Quien siga:

1. **Acceso a la carpeta.** Lo más sencillo es que el responsable del servidor dé acceso a la carpeta a la cuenta
   nueva (con un grupo común: `chgrp -R <grupo> "$CARPETA_MASIVA"` y `chmod -R g+rwX "$CARPETA_MASIVA"`, hecho por
   quien la creó) o que la copie con `rsync -aH` a una carpeta suya.
2. **Su propio HF_TOKEN** en `mlevol/.env` de su clon (sección 3.3). No se comparten tokens.
3. Su clon del repositorio en la **misma rama y el mismo commit** que se usó para la descarga (lo dicen
   `HECHO.json` → `ejecucion.commit` y `git log`), y su venv (sección 3.2).
4. `masiva comprobar`, `masiva estado` y el mismo `procesar` (sección 5). Antes, `touch PARAR` en la ejecución vieja
   si sigue en marcha, y `--forzar-cerrojo` solo si `EN_CURSO.lock` quedó de un corte.
5. Para analizar: `masiva muestra -n N`, y las secciones 8 y 9.

Avisa al asesor del prefijo alcanzado (`estado`) y de la fecha de la lista (`orden.json`): es lo que hay que citar
de la muestra.

## 14. Si Joan cambia su código

La Fase 0/1 es el código de Joan **del commit del clon**. Si se mezcla un cambio suyo a mitad de la descarga, los
bloques siguientes se clasificarían con otro código. Por eso:

- **No hagas `git pull` ni mezcles `upstream` a mitad de una descarga** sin decidirlo con el asesor
  (`mlevol/SINCRONIZAR.md`). `estado` avisa si hay bloques hechos con commits distintos.
- Si hay que cambiar: `python mlevol/comprobar_upstream.py` (en una máquina con el venv completo) dice si la carga
  ligera sigue siendo posible y si cambió el pegamento que reproduce `masiva.py`. Después, o se sigue anotando
  desde qué bloque cambió, o se empieza una carpeta nueva con la misma `poblacion/`.
- Una pull que **solo cambia `mlevol/`** no cambia la Fase 0/1. Compruébalo con
  `git diff --stat <commit de antes> HEAD -- src config` (vacío) y `git rev-parse <commit>:src` (igual). `estado`
  también lo dice («mismo código de Joan… solo cambió mlevol/»).
- Si un cambio de Joan rompe la carga ligera, `masiva` **se para** (código 3, «IMPORT BLOQUEADO» o «USO DE UN MÓDULO
  SUSTITUIDO», con la traza): nunca da resultados distintos sin avisar.

## 15. Carpetas y archivos

```
$CARPETA_MASIVA/
  poblacion/lista_AAAAMMDD.csv     la lista del día, ordenada por dataset_id (dataset_id, created_at, license, downloads)
  poblacion/orden_s<S>.csv         el orden: posicion 1..N, dataset_id, created_at, license, downloads
  poblacion/orden.json             semilla, fecha, N, sha256 de los dos archivos, commits, versión de huggingface_hub
  config.json                      el método (bloque, horas, MB, max_archivos_par, formatos, incluir_grandes, semilla):
                                   fijo; parametros_agregados: claves añadidas después y cómo se comprobó
  avance.json                      prefijo alcanzado y última ejecución
  registro_masiva.txt              todo lo que sale en pantalla
  EN_CURSO.lock, PARAR             cerrojo de la ejecución en marcha; petición de parar
  hf_cache/                        caché de Hugging Face (archivos de los pares), compartida por los bloques
  tmp/                             temporales (clones de git de la Fase 0)
  bloques/<k:05d>/                 bloque k (posiciones k·B+1 … (k+1)·B):
    eligibility_report.csv         Fase 0 (columnas de Joan), en orden de posición
    versions.csv, pares.csv        Fase 1 y pares (M<k>_<i>)
    failures.csv                   fallos de Joan (Fase 0 y 1), escritos con cerrojo
    tiempos_fase01.csv             segundos de cada dataset (Fase 0 y 1)
    fase01.json                    recuentos y tiempos de la Fase 0/1 (marca que está completa)
    descarga/                      manifiesto.json, tiempos_descarga.csv (*_original: reclasificados), joan_arboles/,
                                   descarga.json, http.json
    agente/cache/<par>/            lo que baja el agente (.EN_CURSO mientras se baja el par)
    registro.txt, HECHO.json       registro del bloque; bloque terminado (recuentos, tiempos, bytes, commits)
  muestras/m<N>/                   muestras (enlaces duros)
```

## 16. Cómo está hecho y pruebas

- **Código:** `mlevol/integracion/masiva.py` (órdenes, lista y orden, bloques, estado, `prever`),
  `masiva_muestra.py` (muestra), `joan_ligero.py` (carga ligera; limitador de Joan y del agente; cerrojo de
  `failures.csv`; medidor HTTP), `descarga.py` (`prever_par`, `ControlPar`: previsión, tope de archivos, `Vigilante`
  de tiempo y `PARAR`, marca `.EN_CURSO`) y `fallos.py` (leer y escribir `failures.csv` válidos).
- **Corte cooperativo.** El tope de tiempo y `PARAR` se comprueban antes de cada petición (en el limitador, dentro de
  cada intento, y en los bucles de Joan y del agente); no hay hilos ni procesos hijos que matar. `ParCortado` hereda
  de `BaseException` para que ningún `except Exception` lo tome por un error del dataset, y su mensaje no lleva
  números, para que los reintentos de 429 no lo reintenten.
- **Carga ligera.** `eligibility_scan.py` y `version_extractor.py` importan pandas y el motor de comparación
  (`diffengine.pairs`, `diffengine.output`: numpy, pandas, scipy) al cargarse, pero la Fase 0 y la Fase 1 no los
  usan: solo los usa el pegamento de entrada y salida (escribir CSV). `masiva` pone en su lugar módulos sustitutos,
  importa las funciones **reales** de Joan y escribe los CSV sin pandas. Si algo llega a usar un sustituto, el
  proceso se para con código 3 y la traza, aunque esté dentro de un `try`. El bloqueador de imports impide además
  cargar numpy, pandas o scipy de verdad (el servidor de descarga no puede ejecutarlos).
- **Comprobaciones con cada cambio de Joan:** `mlevol/comprobar_upstream.py` (sección «Carga ligera de la descarga
  masiva»): imports de nivel superior permitidos, que ninguna de las funciones alcanzables desde la Fase 0/1 usa
  `pd`, `pairs`, `classification_frame` ni `status_frame`, las huellas de `iter_all_dataset_ids`,
  `run_sampling`, `write_results` y `run_extraction` (si cambian, hay que revisar `masiva.py` y actualizar
  `HUELLAS`) y la carga en un subproceso.
- **Pruebas** (en la laptop, `venv/Scripts/python -m pytest mlevol/tests -q`):
  `test_masiva_orden.py` (orden reproducible con la semilla, independiente del orden de la API, prefijos anidados,
  sha256, nunca una lista parcial), `test_masiva_reanudar.py` (corte a mitad de bloque, `PARAR` en la Fase 0 y en la
  Fase 1, falta de espacio, `--hasta`, cada posición exactamente una vez y ningún par bajado dos veces, método fijo y
  ejecución libre, cerrojo, estado), `test_masiva_muestra.py` (bloque partido, embudo y `sampling_method`, enlaces,
  compatibilidad con `armar_run_dir.py` y con la preparación de pares de `--sin-conexion`, filas rotas de
  `failures.csv`), `test_masiva_atascos.py` (tope de archivos, tope de tiempo, `PARAR` y Ctrl-C a mitad de un par,
  reanudar con restos, el caso del servidor del 8-dic con `config.json` sin `max_archivos_par`, la comprobación que
  se niega, cabecera antigua de `tiempos_descarga.csv`, `estado` y peticiones; `--aplicar-tope-a-intentados`: un par
  ya descargado que pasa del tope se reclasifica, uno que no pasa no cambia, sin la opción código 5 sin tocar nada,
  idempotente, con el tope ya en `config.json`, la muestra sin sus archivos; restos sin marca `.EN_CURSO`), `test_integracion_descarga.py`
  (`prever_par`, el tope con el `Descargador` real y el Hub simulado sin pedir nada, `ParCortado` a través de
  `bajar_joan`; un par reclasificado da `download_failed` en Joan sin conexión aunque tenga sus archivos en la
  caché) y `test_joan_ligero.py` (carga sin numpy ni pandas, sustitutos que paran el proceso, mismos CSV que
  Joan, entorno sin conexión, grafo de llamadas; el limitador del agente cuenta `_hf`, `leer_columnas` y cada
  reintento sin contar dos veces; cerrojo de `failures.csv` con el código real de Joan y 8 hilos; medidor HTTP).
