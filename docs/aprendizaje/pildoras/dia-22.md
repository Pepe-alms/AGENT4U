# Píldora 22 — Tomar el mando: ADR, `ARCHITECTURE.md` y el cierre del recorrido

**Martes 1-dic-2026 · ~1 h (20 min de lectura + 40 min de ejercicio) · última píldora**

## 0. Crítica de la entrega del día 21

No hay entrega del día 21: en `origin/aprendizaje` no existe `entregas/dia-21.md` y en el remoto no hay ninguna rama `ejercicio/dia-*`. Tampoco ha llegado tarde ninguna de las anteriores. Sin nota.

`main` sigue en `2cf91a8` («Feat/deduplicacion #45», 16-nov): lleva 15 días sin cambios. Las 55 entradas del inventario de deuda del día 21 siguen abiertas, incluida D-01, que son cuatro líneas (`anadir_mensaje` en `db/crud/conversation.py:68-78` sigue sin tocar `actualizada_en`).

El balance completo del recorrido está en la sección 7. Antes, el tema de hoy.

---

## 1. Concepto clave: una decisión que no está escrita no la tomó nadie

Durante 21 píldoras la pregunta ha sido la misma: **¿por qué está montado así?** La respuesta casi nunca estaba en el repo. Ha habido que reconstruirla con el `git log`, los comentarios del código y razonamiento de ingeniería. Hoy aprendes la herramienta para que eso no vuelva a pasar con lo que construyas tú: el **ADR**.

### 1.1 Qué es un ADR

Un *Architecture Decision Record* es un documento corto, de una o dos páginas, que registra **una** decisión de diseño. Lo propuso Michael Nygard en 2011 con cinco partes:

| Parte | Qué contiene | La pregunta que responde |
|---|---|---|
| **Título** | La decisión en una frase, en presente | ¿Qué se decidió? |
| **Estado** | Propuesta, Aceptada, Rechazada o *Sustituida por ADR-NNNN* | ¿Sigue vigente? |
| **Contexto** | Las fuerzas en juego: el problema, las restricciones y los datos | ¿Por qué hubo que decidir algo? |
| **Decisión** | Lo que se hace, en voz activa: «Indexamos en un worker…» | ¿Qué hacemos? |
| **Consecuencias** | Lo que mejora **y lo que empeora** | ¿Qué estamos aceptando pagar? |

La variante que usaremos (MADR, *Markdown ADR*) añade dos secciones que en la práctica son las más útiles: **Opciones consideradas** (con pros y contras de cada una) y **Cómo sabremos que funciona**.

Tres reglas que separan un ADR útil de uno decorativo:

1. **Es inmutable.** Si la decisión cambia, no se edita: se escribe un ADR nuevo y el viejo pasa a *Sustituida por ADR-0007*. Así se conserva el porqué de cada etapa. Un ADR editado miente sobre lo que se sabía cuando se decidió.
2. **Las opciones son reales, y una de ellas es «no hacer nada».** Si solo hay una opción, no hubo decisión, hubo una justificación escrita a posteriori. «No hacer nada» obliga a explicar por qué el problema merece el coste.
3. **Las consecuencias negativas son obligatorias.** Toda decisión de arquitectura tiene coste. Si el ADR no lo nombra, el coste aparece igual, solo que por sorpresa y en forma de bug.

### 1.2 Cuándo merece un ADR (y cuándo no)

Una prueba rápida: escribe un ADR si se cumple **al menos una** de estas condiciones.

- **Es cara de revertir**: cambia un formato de datos, un contrato entre servicios o añade una pieza de infraestructura.
- **Afecta a más de un módulo o servicio.**
- **Alguien preguntará «¿por qué?» dentro de seis meses**, y ese alguien serás tú.

Aplicado a AGENT4U:

| Decisión | ¿ADR? | Por qué |
|---|---|---|
| Indexar en un worker ARQ con Redis | **Sí** | Añadió dos servicios y cambió el contrato de `/indexar*` de `200` a `202` + sondeo |
| Meter un gateway GraphQL entre el frontend y la API | **Sí** | Un servicio nuevo y un contrato nuevo para el frontend |
| SQLite en vez de Postgres | **Sí** | Es cara de revertir y condiciona el despliegue (D-14) |
| Sin citas `[n]` en la respuesta | **Sí** | La contradicen el sitio y el código de citas del frontend (D-50) |
| Arreglar D-01 (`actualizada_en`) | No | Es un bug: el comportamiento correcto no se discute. Basta un test y un commit |
| Renombrar `search_chunks` | No | Es local y barata de revertir |

### 1.3 Los cuatro documentos y para qué sirve cada uno

Hoy cierras el sistema documental de tu repo. Cada pieza responde a una pregunta distinta y cambia a un ritmo distinto. Si las mezclas, se pudren todas:

| Documento | Responde a | Quién lo lee | Cuándo cambia |
|---|---|---|---|
| `README.md` | ¿Qué es y cómo lo arranco? | Cualquiera, en sus primeros 5 minutos | Cuando cambia el uso |
| `ARCHITECTURE.md` | ¿Qué piezas hay, dónde está cada cosa y qué no se puede romper? | Quien va a tocar el código | Pocas veces: cuando cambia la forma del sistema |
| `docs/adr/NNNN-*.md` | ¿Por qué es así? | Quien quiere cambiarlo | Nunca: se añaden ADR nuevos |
| `docs/DEUDA_TECNICA.md` | ¿Qué sabemos que está mal y en qué orden se paga? | Quien planifica | En cada PR que paga o crea deuda |

Sobre `ARCHITECTURE.md` hay un texto muy citado de Alex Kladov (matklad), el autor de rust-analyzer: tiene que ser **corto**, contener un **mapa del código** («dónde está la cosa que hace X») y las **invariantes** (lo que no se puede romper). Además, **nombra símbolos, no líneas**: escribe «busca `ColaIndexacion`» y no «`cola_port.py:14`». Los nombres sobreviven a los refactors y los números de línea no. Las píldoras han usado números de línea porque eran fotos de un día concreto. Tu `ARCHITECTURE.md` tiene que durar años.

---

## 2. Cómo está en AGENT4U

### 2.1 Dónde viven hoy las decisiones

Lo he buscado en todo `main` (`2cf91a8`). Hay cuatro sitios, y ninguno es un registro de decisiones:

| Dónde | Cuántas | Problema |
|---|---|---|
| `README.md`, *Decisiones de diseño* | **3**: Docling, `multilingual-e5-large` y distancia coseno | Las tres son del MVP de agosto. No hay ninguna sobre el gateway, la cola, LangGraph, SQLite, Alembic o la deduplicación |
| Comentarios del código | Decenas, y algunas muy buenas | Explican el *qué* local, pero no las alternativas descartadas. Por ejemplo, `index_max_concurrentes` en `core/config.py` y el docstring de `cola_port.py` |
| `frontend/src/sitio/datos/arquitectura.ts`, campo `decisiones` | **21**, repartidas en 7 componentes | Es el registro más completo del repo… y está dentro del sitio editorial. Al menos tres son falsas hoy: las dos de D-54 y la de la sección 3.2 |
| `git log` | — | Los títulos no dicen nada: «Feature (#28)», «Feature front» cuatro veces, y #42 y #43 se llaman igual («Chore/docker y migraciones») |

El caso más claro es `fb93eea` («Chore/limpieza ficheros #38», 21-oct). Ese commit tocó **240 ficheros (+6.319 / −5.749)**:

- Metió el worker ARQ, Redis y el gateway.
- Borró `CLAUDE.md` y `docs/DIARIO_DESARROLLO.md`.

Su mensaje tiene 170 líneas. El gateway aparece en los títulos de los sub-commits aplastados. **Redis, ARQ y el worker no aparecen ni una vez**, y ninguna línea explica por qué la ingesta pasó a ser asíncrona.

Por cierto, el README dice de sí mismo que el proyecto es un *«banco de pruebas para decisiones de diseño de RAG […] documentadas y medidas, no solo intuidas»* y que *«es la única documentación del proyecto»*. Con tres decisiones escritas, esas dos frases no se sostienen juntas.

### 2.2 Ejemplo trabajado: el ADR que debería haber acompañado a `fb93eea`

Lo he reconstruido con el código de hoy y con la versión anterior de `routers/indexation.py` (`git show fb93eea^:backend/app/api/routers/indexation.py`). Es el modelo para el tuyo: fíjate en que cada afirmación apunta a algo comprobable.

> **ADR-0001: La indexación se ejecuta en un worker ARQ, fuera de la API, con Redis como cola**
>
> - **Estado:** Aceptada (retroactiva). Escrita el 2026-12-01 sobre el código que entró el 2026-10-21 en `fb93eea` (#38).
> - **Deuda relacionada:** D-02, D-05, D-08 y D-10.
>
> **Contexto.** Antes de `fb93eea`, `POST /indexar` era un `def` que llamaba a `indexar_documento(...)` dentro de la petición. `POST /indexar-fichero` hacía lo mismo desde un `async def`, sin hilo aparte, así que **bloqueaba el event loop** de la API durante toda la indexación. Indexar es caro: Docling pasa el modelo de layout (unos 90 s por documento, según el README), y luego se calculan los embeddings densos (e5-large) y dispersos (BM25) y se suben a Qdrant. Mientras tanto, la API no atendía preguntas, y el cliente necesitaba un *timeout* de minutos.
>
> **Opciones consideradas.**
> - *A. `BackgroundTasks` de FastAPI.* No añade infraestructura. Pero el trabajo corre en el mismo proceso que la API (le roba CPU a las preguntas), se pierde si el proceso se reinicia y no hay forma de limitar la concurrencia ni de consultar el estado desde otro proceso.
> - *B. Celery + Redis.* Es el estándar y está muy probado. Pero su modelo es síncrono y la configuración es pesada para una sola función; además, el resto del backend es `asyncio`.
> - *C. ARQ + Redis.* Es nativo de `asyncio`, tiene una sola clase de configuración (`WorkerSettings`) y la API solo necesita `enqueue_job`. Es menos conocido que Celery y tiene menos herramientas de monitorización.
> - *D. No hacer nada.* Inaceptable: una subida bloquea a todos los usuarios.
>
> **Decisión.** Opción C. La API crea la fila en SQLite con estado `en-cola`, encola `indexar_job` con id `idx:{job_id}` y responde `202`. El cliente sondea `GET /trabajos/{job_id}`. La API habla con un puerto (`ColaIndexacion`, un `Protocol`) y no con ARQ, para poder sustituir el broker y usar un doble en los tests (`ColaEnMemoria`). El worker carga los modelos una vez en `startup` y ejecuta el trabajo pesado en un hilo (`asyncio.to_thread`). Concurrencia: `index_max_concurrentes = 1`. Admisión: `index_max_en_vuelo = 1 + 4`; a partir de ahí, `429` con `Retry-After`.
>
> **Consecuencias.**
> - ✅ La API responde al momento y las preguntas no compiten con Docling por la CPU.
> - ✅ La API ya no necesita Docling (pagado en `ef14070` #39).
> - ❌ Hay **dos almacenes de estado sin transacción común**: SQLite (la fila) y Redis (el trabajo). Si Redis falla después de crear la fila, la fila queda `en-cola` para siempre (D-02). Si el worker muere a mitad, queda `indexando` (D-05).
> - ❌ El cupo se cuenta en SQLite (`contar_en_vuelo` cuenta filas `en-cola` o `indexando`) y no en Redis. Cada fila fantasma de D-02 ocupa un hueco **para siempre**: con cinco, la ingesta responde `429` indefinidamente.
> - ❌ Dos servicios más que operar (`redis` y `worker`) y un `job_timeout = 7200` escrito a fuego.
>
> **Cómo sabremos que funciona.** `tests/api/test_deuda_conocida.py::test_si_redis_falla_al_encolar_se_puede_reintentar` (día 21) pasa de `xfail` a verde.
>
> **Cuándo revisarla.** Si hay más de un worker, o si se despliega fuera de `localhost` y la pérdida de un trabajo deja de ser aceptable.

Fíjate en lo que hace un ADR que no hace un comentario: **pone D-02 y D-05 como consecuencias aceptadas de una decisión**, no como bugs sueltos. Quien lea esto entiende que arreglarlos no es poner un `try`, sino cerrar la brecha entre dos almacenes. Ese es justo el candidato (a) de tu ejercicio.

---

## 3. Por qué se montó así (y qué no cuadra)

### 3.1 Por qué no hay ADR en el repo

El desarrollo fue por **iteraciones largas que se aplastaban en una PR**. El propio mensaje de `fb93eea` dice *«Estado acumulado de las iteraciones 023 a 029»*. El razonamiento de cada iteración vivía en un diario de proceso (`docs/DIARIO_DESARROLLO.md`, 740 líneas) y en `CLAUDE.md`. Retiraste los dos el 21-oct, y la decisión fue correcta: eran **documentación de proceso** (qué se hizo cada día) y no **de decisiones** (qué se eligió y por qué). Un diario de 740 líneas no se consulta; un ADR de una página, sí.

El coste de esa retirada es que el porqué se fue con ellos. Esta formación lo ha reconstruido en 22 píldoras. **Los ADR son la forma de que no tengas que volver a hacerlo.**

El coste de los ADR también existe, y conviene decirlo:

- Son 20 minutos por decisión.
- Se pueden convertir en burocracia si los escribes para decisiones triviales. Usa la prueba de la sección 1.2.
- Un ADR solo sirve si se escribe **antes o durante** la PR. Escrito un mes después, es arqueología, como el ADR-0001.

La regla práctica: **una PR que cambia la arquitectura lleva su ADR en el mismo diff.** Así el revisor (aunque seas tú) revisa también la decisión.

### 3.2 Cosas que no cuadran, comprobadas hoy

- 🟠 **El sitio registra una decisión que ya no existe.** En `arquitectura.ts`, la entrada de *Ingesta* dice: *«La ingesta va sin tiempo límite en el cliente: convertir, trocear y vectorizar tarda mucho más que los 15 s por defecto»*. Eso era verdad **antes** de la cola. Hoy `subirFichero` (`shared/api/documentos.ts`) llama a `peticion` sin `tiempoLimiteMs`, así que se le aplican los 15 s de `TIEMPO_LIMITE_MS` (`cliente.ts`). Solo `preguntar.ts` (0, sin límite) y `salud.ts` lo cambian. La decisión se sustituyó y nadie lo anotó. Con un ADR, la vieja diría *Sustituida por ADR-0001*.
- 🟠 **Si abres una PR `aprendizaje → main` tal cual, hay un conflicto.** Lo he probado hoy con un merge en local: `CONFLICT (content): Merge conflict in docker-compose.yml`. El motivo es tu commit `e8afc4a` («ADD: Entrega ejercicio 1», 21-oct). Además de la entrega, cambió el `docker-compose.yml` en la rama `aprendizaje`: el `start_period` de la API (15 s → 10 min) y el healthcheck del gateway. Mientras tanto, `main` cambió esas mismas líneas por su cuenta en #42 y #43. La sección 8 explica cómo resolverlo.
- 🟢 **Y ese healthcheck tuyo era mejor que el de `main`.** El tuyo pide `/graphql?query={__typename}`, que es una consulta GraphQL real por GET. El de `main` (`0b07f02` #43) pide `/graphql` con `Accept: text/html`, es decir, la página de GraphiQL. Por eso, si apagas GraphiQL en producción, el gateway deja de estar *healthy* (D-35). El tuyo no depende de GraphiQL. Es tu primera contribución de verdad al repo y se quedó en una rama de documentación.
- 🟡 **La convención de Git del README no es la que se usa.** El README dice ramas `feature/` y `bugfix/`, y commits `ADD:`, `FIX:` y `FEAT:`. Las ramas de las últimas PR son `chore/saneamiento-config-modelos`, `feat/identidad-documento`, `chore/docker-y-migraciones` y `feat/deduplicacion`. Decide cuál quieres y escríbela. Es una decisión pequeña, pero es tuya.
- 🟡 **Las cifras de tests del README siguen viejas** (D-64): dice 91 tests del backend y 45 del gateway. Hoy hay **185** funciones `test_` en `backend/tests` y **61** en `gateway/tests`.

---

## 4. Ejercicio (≈40 min)

**Objetivo:** dejar en el repo el sistema de ADR, con un ADR retroactivo revisado por ti y el ADR de **tu primera funcionalidad propia**. No vas a implementarla hoy. Hoy la **decides por escrito**, que es lo que te faltó durante todo el proyecto.

### Paso 0 — Rama (2 min)

```bash
cd ~/ruta/a/AGENT4U
git fetch origin
git switch -c ejercicio/dia-22 origin/main
mkdir -p docs/adr
```

### Paso 1 — La plantilla y el índice (5 min)

```bash
cat > docs/adr/0000-plantilla.md <<'EOF'
# ADR-NNNN: <la decisión en una frase, en presente>

- **Estado:** Propuesta | Aceptada | Rechazada | Sustituida por ADR-XXXX
- **Fecha:** AAAA-MM-DD
- **Deuda relacionada:** D-XX (docs/DEUDA_TECNICA.md), o "ninguna"

## Contexto

<!-- El problema, con evidencia: símbolos del código, cifras medidas, bugs. ¿Por qué hay que decidir AHORA? -->

## Opciones consideradas

### Opción A — <nombre>

- A favor:
- En contra:

### Opción B — <nombre>

- A favor:
- En contra:

### Opción C — No hacer nada

- A favor:
- En contra:

## Decisión

<!-- En voz activa: "Hacemos X". Una frase de por qué gana a las demás. -->

## Consecuencias

### Positivas

-

### Negativas (lo que aceptamos pagar)

-

## Cómo sabremos que funciona

<!-- Un test concreto (fichero::nombre) o una medida (antes/después). -->

## Cuándo revisarla

<!-- La condición que reabriría esta decisión. -->
EOF

cat > docs/adr/README.md <<'EOF'
# Decisiones de arquitectura (ADR)

Una decisión por fichero, numerada y en formato MADR (ver `0000-plantilla.md`).
Los ADR no se editan cuando la decisión cambia: se escribe uno nuevo y el
viejo pasa a "Sustituida por ADR-NNNN".

Una PR que cambia la arquitectura (un servicio, un contrato entre servicios,
un formato de datos o algo caro de revertir) lleva su ADR en el mismo diff.

| ADR | Decisión | Estado |
|---|---|---|
| [0001](0001-indexacion-en-worker-arq.md) | La indexación se ejecuta en un worker ARQ, fuera de la API | Aceptada (retroactiva) |
| [0002](0002-CAMBIA-ESTO.md) | CAMBIA ESTO | Propuesta |
EOF
```

### Paso 2 — El ADR-0001, revisado por ti (8 min)

Copia el ADR de la sección 2.2 a `docs/adr/0001-indexacion-en-worker-arq.md` con el formato de la plantilla: cada parte de la cita pasa a ser su sección `##`, y cada opción, un `### Opción`.

Después **revísalo como si lo hubiera escrito otro**:

1. Comprueba dos afirmaciones contra el código:

   ```bash
   git show fb93eea^:backend/app/api/routers/indexation.py | grep -n -A3 "async def indexar_fichero"
   grep -n -A4 "def contar_en_vuelo" backend/app/db/crud/document.py
   ```

2. Añade **al menos una consecuencia que yo no haya puesto**, marcada con *(añadida por José)*. Pistas: qué pasa con los ficheros de `uploads/` si el trabajo nunca se ejecuta; qué ve el usuario entre el `202` y el primer sondeo; qué pasa con los trabajos ya encolados si cambias la firma de `indexar_job` (lee el comentario del principio de esa función en `worker/jobs.py`).

### Paso 3 — El ADR de tu primera funcionalidad (20 min)

Elige **una** funcionalidad. Tiene que pasar la prueba de la sección 1.2: un arreglo de cuatro líneas no lleva ADR. Estos son los cuatro candidatos que yo pondría en la mesa, con lo que necesitas para empezar:

| | Funcionalidad | Por qué merece ADR | Por dónde empezar |
|---|---|---|---|
| **(a)** | **Reconciliar los trabajos huérfanos** (cierra D-02 y D-05) | Cierra la brecha entre SQLite y Redis del ADR-0001 | `ColaArq.en_vuelo` y `contar_en_vuelo`; el id de ARQ es `idx:{job_id}`; ARQ puede consultar el estado de un trabajo (`arq.jobs.Job(...).status()`) y programar tareas periódicas (`cron_jobs` en `WorkerSettings`) |
| **(b)** | **Citas: vuelven o se va su código** (D-50) | Contrato entre el prompt, el SSE y el frontend, con implicaciones de seguridad (día 14) | `rag/prompt.py` (la regla *«sin números de cita»*), `crearCita` en `shared/lib/markdown.ts` y la demo de `sitio/datos/inicio.ts` |
| **(c)** | **Métricas reales en la portada** (D-51) | Decide si el sitio depende del backend: qué pinta sin API o con cero documentos | Las instrucciones al final de `sitio/datos/inicio.ts`, `obtenerDocumentos()` y la query `documentos` del gateway |
| **(d)** | **La tuya**, sacada de tu *Orden de pago* del día 21 | — | — |

**Mi recomendación es la (a).** Es la que más riesgo quita (dos 🔴 y un 🟠 del inventario), toca los dos almacenes y el worker, y tiene opciones genuinamente distintas:

- Un reconciliador periódico en el worker.
- Reconciliar al arrancar.
- Una compensación en `_encolar_trabajo`, que solo cierra D-02.
- No hacer nada.

Antes de elegir entre ellas, **busca en la documentación de ARQ qué pasa con un trabajo en curso cuando el worker muere** (lee *Job uniqueness* y *Retrying jobs*). La respuesta cambia tu diseño, y quiero que la encuentres tú.

Escríbelo:

```bash
cp docs/adr/0000-plantilla.md docs/adr/0002-<nombre-corto>.md
# Rellénalo. Después cambia la fila 0002 de docs/adr/README.md (nombre del fichero y decisión).
```

Las exigencias mínimas son las del ADR-0001:

- En *Contexto*, evidencia con **símbolos reales** del código de hoy (funciones y ficheros) y los ID de deuda.
- Al menos **tres** opciones, una de ellas *No hacer nada*.
- Al menos **dos** consecuencias negativas.
- En *Cómo sabremos que funciona*, **un test con nombre**: puede ser un `xfail(strict=True)` que pasará a verde, como los del día 21.

### Paso 4 — Comprueba la forma y publica (5 min)

```bash
for f in docs/adr/000[1-9]-*.md; do
  echo "== $f"
  for s in '## Contexto' '## Opciones consideradas' '## Decisión' '## Consecuencias' \
           '## Cómo sabremos que funciona' '## Cuándo revisarla'; do
    if grep -qF "$s" "$f"; then echo "  ok     $s"; else echo "  FALTA  $s"; fi
  done
  echo "  opciones: $(grep -c '^### Opción' "$f")"
  grep -q 'No hacer nada' "$f" && echo "  ok     incluye 'No hacer nada'" || echo "  FALTA  'No hacer nada'"
done
grep -c 'CAMBIA ESTO' docs/adr/README.md   # tiene que dar 0
```

Las dos ADR tienen que salir con todas las secciones en `ok`, con `opciones: 3` o más, y el último `grep` tiene que dar `0`.

```bash
git add docs/adr/
git commit -m "docs(adr): sistema de ADR, ADR-0001 retroactivo y ADR-0002 <tu funcionalidad>"
git push -u origin ejercicio/dia-22
```

### Preguntas (respóndelas con tus palabras en la entrega)

1. ¿Por qué un ADR no se edita cuando la decisión cambia? Usa como ejemplo la decisión de *«la ingesta va sin tiempo límite en el cliente»* de `arquitectura.ts`: ¿qué habría pasado con un registro de ADR, y qué pasó sin él?
2. De las 21 `decisiones` de `arquitectura.ts` y las 3 del README, elige **dos** que merecerían un ADR propio y **una** que no. Justifica cada elección con la prueba de la sección 1.2.
3. ¿Qué encontraste en la documentación de ARQ sobre un trabajo en curso cuando el worker muere? ¿Cómo cambia eso D-05? Si elegiste otra funcionalidad, responde igualmente: es parte de entender el ADR-0001.
4. ¿Cuándo gana *No hacer nada*? Pon un ejemplo de este repo en el que sea la opción correcta hoy.
5. Para cada uno de los cuatro documentos de la sección 1.3: ¿qué pasa concretamente en AGENT4U si deja de actualizarse? Ya tienes ejemplos reales de dos de ellos.
6. Opción A u opción B de la sección 8, y por qué. Ten en cuenta que retiraste `CLAUDE.md` y el diario precisamente por ser documentación de proceso.

### Criterios de aceptación

- [ ] `ejercicio/dia-22` existe en el remoto, creada desde `main`. `git diff --name-only origin/main...origin/ejercicio/dia-22` solo lista ficheros bajo `docs/adr/`.
- [ ] `docs/adr/` contiene `README.md`, `0000-plantilla.md`, `0001-indexacion-en-worker-arq.md` y `0002-*.md`.
- [ ] El bucle del Paso 4 da `ok` en todas las secciones de 0001 y 0002, con `opciones: 3` o más, y `grep -c 'CAMBIA ESTO'` da `0`.
- [ ] El ADR-0001 tiene al menos una consecuencia marcada *(añadida por José)*.
- [ ] El *Contexto* del ADR-0002 cita al menos dos símbolos reales del código de hoy (función o clase, y su fichero) y los ID de deuda que correspondan.
- [ ] El ADR-0002 tiene al menos dos consecuencias negativas, y su *Cómo sabremos que funciona* nombra un test concreto (`fichero::nombre_del_test`).
- [ ] En la rama `aprendizaje`, `docs/aprendizaje/ARCHITECTURE.md` tiene escritas las secciones **1** y **15** (sección 6 de esta píldora).
- [ ] Las 6 preguntas están respondidas con tus palabras, incluida la elección de opción A o B para la PR.

### Entrega: antes de las 8:30 del jueves 3-dic

Ya no habrá píldora 23 que critique esta entrega. Para tener una revisión, pega `docs/aprendizaje/PROMPT_REVISION.md` en Claude Code (con `XX` = `22`) estando en tu rama `ejercicio/dia-22`. Te dará la crítica criterio por criterio, como las de estas píldoras.

```bash
git fetch origin && git switch aprendizaje && git pull
cp docs/aprendizaje/entregas/PLANTILLA.md docs/aprendizaje/entregas/dia-22.md
# ...rellénala, y escribe las secciones 1 y 15 de docs/aprendizaje/ARCHITECTURE.md...
git add docs/aprendizaje/entregas/dia-22.md docs/aprendizaje/ARCHITECTURE.md
git commit -m "entrega día 22 y ARCHITECTURE.md (secciones 1 y 15)" && git push
```

---

## 5. Para profundizar (opcional)

- Michael Nygard, *Documenting Architecture Decisions* (2011): el texto original, de una página. <https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions>
- Alex Kladov, *ARCHITECTURE.md*: qué debe tener y qué no. Léelo antes de cerrar el tuyo. <https://matklad.github.io/2021/02/06/ARCHITECTURE.md.html>

---

## 6. Aportación a `ARCHITECTURE.md`

Hoy escribes dos secciones:

**Sección 1, *Visión general*** (la que abre el documento y la que más se lee):

- Los 6 servicios y quién habla con quién, en un diagrama tuyo. El de tu entrega del día 01 servía de base, pero le faltaba SQLite.
- Las dos rutas críticas en una línea cada una: la de la pregunta (frontend → gateway → API → grafo → Qdrant + LLM → SSE) y la de la ingesta (frontend → gateway → API → SQLite + Redis → worker → Qdrant).
- **Tres invariantes** que no se pueden romper. Por ejemplo: «el frontend nunca habla con la API directamente»; «SQLite manda sobre el estado de un documento, Redis solo transporta el trabajo»; «un fallo a mitad del stream viaja como evento `error` dentro de un 200».

**Sección 15, *Decisiones (ADR)***:

- El enlace a `docs/adr/` y una línea por ADR.
- La regla: qué cambios llevan ADR y que va en la misma PR.

**No hay píldora 23.** El jueves 3-dic no llegará ningún correo. La sección 9 te deja un plan para las próximas semanas, y la tarea programada que enviaba estas píldoras ya no hará nada más: puedes borrarla cuando quieras.

---

## 7. El recorrido completo

### 7.1 Lo que tienes que saber explicar sin mirar

Si puedes explicar en voz alta la columna central de cada fila, controlas el repo. Si alguna se te atraganta, su píldora sigue en `docs/aprendizaje/pildoras/`.

| Día | Pieza | Lo que tienes que saber explicar | Estado en `main` hoy |
|---|---|---|---|
| 01 | Servicios y `lifespan` | Seis servicios. La API carga los modelos una vez en `lifespan` y los deja en `app.state` | La API ya no carga Docling (#39) |
| 02 | Configuración | `pydantic-settings` con prefijo `APP_` (backend) y `GATEWAY_` (gateway); las `VITE_` del frontend se fijan en el *build* | La clave de Gemini ya llega a LiteLLM (#40). Abiertas: D-33 y D-66 |
| 03 | Contratos | Pydantic como contrato: `response_model`, errores con `detail` y la unión de eventos SSE | `EventoPaso` añadido (#41) |
| 04 | Routers y `Depends` | Inyección por petición (`get_db`) frente a objetos compartidos (`app.state`); cuándo se cierra la sesión con un stream | El comentario falso sigue, copiado en el sitio (D-54) |
| 05 | Cola de ingesta | `202` + sondeo; SQLite manda sobre el estado; el cupo vale `1 + 4` y luego `429` | D-02, D-05, D-08 y D-10 abiertas. Es el ADR-0001 |
| 06 | Vectorización | Docling → `HybridChunker` → e5 (denso) + BM25 (disperso) → Qdrant por lotes | Ids `id_punto(documento_id, orden)` (#41) |
| 07 | Recuperación | `Prefetch` denso y disperso, fusión `RrfQuery` en Qdrant y reranking con cross-encoder | `max_fragmentos` ya tiene efecto (#41). Licencia NC (D-24) |
| 08 | Grafo | `reformular → multiconsulta → buscar×N (Send) → fusionar → evaluar → reescribir/construir` | D-20 y D-21 abiertas |
| 09 | Generación y SSE | Eventos `inicio`, `paso`, `fuentes`, `texto`, `error` y `fin`; un fallo viaja dentro de un 200 | Errores del grafo cubiertos (#40). Sin `timeout` (D-22) |
| 10 | Persistencia | SQLAlchemy 2.0, sesión por petición y migraciones con Alembic | Alembic (#42). D-01, D-11 y D-12 abiertas |
| 11 | Gateway | BFF: GraphQL para 7 queries y 6 mutations; *passthrough* para el SSE y el multipart | D-30 (`Tipo(**d)`) y D-35 abiertas |
| 12 | Herramientas del frontend | Vite, TypeScript estricto, `routes.ts` como fuente de verdad, nginx y knip | — |
| 13 | Cliente de API | `peticion()` como única puerta, `ErrorApi`, 15 s por defecto y el stream sin límite | D-40 y D-46 abiertas |
| 14 | Markdown seguro | `marked` + DOMPurify con lista blanca | `class` sigue pasando (D-42) |
| 15 | Documentos en la UI | Subida, sondeo y deduplicación por huella | Huella (#45). D-41 y D-43 abiertas |
| 16 | Shell y paleta | Un layout que no sabe nada del dominio | — |
| 17 | Tests (backend y gateway) | Qué sustituyes y dónde: `ColaEnMemoria`, `FakeBackendClient` | D-37 abierta |
| 18 | Tests (frontend) | Vitest y Testing Library (comportamiento), Playwright (recorridos), axe (accesibilidad) | — |
| 19 | CI | El CI es un script que no se fía de tu máquina | Solo hay CI para el backend (D-60) |
| 20 | Evaluación | Los tests miden el código; la evaluación mide el RAG | Sin arnés en `main` (D-67) |
| 21 | Deuda | Riesgo = I × P, ordenado por coste; `xfail(strict=True)` como deuda que se ejecuta | 55 abiertas, 12 pagadas entre el 11 y el 16-nov |
| 22 | Decisiones | ADR inmutables, con opciones reales y consecuencias negativas | Hoy empiezas `docs/adr/` |

### 7.2 El balance, sin adornos

- **Entregas:** 1 de 21 (la del día 01, el 21-oct). Ninguna rama `ejercicio/dia-*` en el remoto. `ARCHITECTURE.md` tiene 15 secciones y las 15 están vacías.
- **Qué significa:** el conocimiento está escrito en 22 píldoras (unas 13.000 líneas en `docs/aprendizaje/`), pero **todavía no lo has convertido en práctica**. Leer una píldora te da el mapa. Hacer el ejercicio es lo que hace que el `202`, el `Send` o el `xfail` sean tuyos.
- **Lo que sí demostraste:** tu entrega del día 01 dibujó bien la arquitectura de memoria, y tu cambio del healthcheck del gateway resolvía un problema que `main` sigue teniendo (sección 3.2). Criterio tienes. Lo que ha faltado es constancia.

No hace falta recuperar los 21 ejercicios. Estos cuatro concentran casi todo el valor, en este orden:

1. **Día 21:** el inventario y los tests `xfail`. Es tu mapa de trabajo.
2. **Día 05:** la cola. Es la base del ADR-0001 y de la candidata (a).
3. **Día 17:** los tests del backend. Sin ellos no puedes tocar nada con red.
4. **Día 09:** el SSE. Es el camino de cada pregunta.

---

## 8. Llevar el material a `main`

Puedes abrir una PR `aprendizaje → main` para llevar todo el material a `main`. `main` está protegida, así que tiene que ser por PR. Hay dos formas, y tengo opinión.

### Opción A — Todo el material (PR `aprendizaje → main`)

Trae las 22 píldoras, las entregas, el plan y `ARCHITECTURE.md`: 30 ficheros, más de 13.000 líneas. Antes hay que resolver el conflicto del `docker-compose.yml` (sección 3.2) quedándote con la versión de `main`:

```bash
git fetch origin
git switch -c docs/aprendizaje-a-main origin/aprendizaje
git merge origin/main
# CONFLICT en docker-compose.yml. En este merge, "theirs" es main: quédate con su versión entera
git checkout --theirs docker-compose.yml
git add docker-compose.yml
git commit --no-edit
# Comprobación: no debe salir nada fuera de docs/aprendizaje/
git diff --name-only origin/main...HEAD | grep -v '^docs/aprendizaje/'
git push -u origin docs/aprendizaje-a-main
gh pr create --base main --head docs/aprendizaje-a-main \
  --title "docs: material del plan de aprendizaje" \
  --body "Píldoras, entregas y ARCHITECTURE.md del plan de 22 sesiones."
```

Lo he ensayado hoy en local: después del `checkout --theirs`, el diff contra `main` solo contiene `docs/aprendizaje/`. Si no quieres usar `gh`, abre la PR desde la web de GitHub con *base* `main` y *compare* `docs/aprendizaje-a-main`.

### Opción B — Solo lo que es del proyecto (mi recomendación)

Las píldoras son **documentación de proceso**, igual que el diario que retiraste. Dentro de seis meses mentirán: hablan de líneas concretas de un código que habrá cambiado. Lo que sí es del proyecto, y tiene que vivir en `main`, es esto:

- `ARCHITECTURE.md`, en la **raíz** (es la convención y es donde se busca).
- `docs/adr/`.
- `docs/DEUDA_TECNICA.md`, si haces el día 21.

```bash
git fetch origin
git switch -c docs/arquitectura origin/main
git checkout origin/aprendizaje -- docs/aprendizaje/ARCHITECTURE.md
git mv docs/aprendizaje/ARCHITECTURE.md ARCHITECTURE.md
git checkout origin/ejercicio/dia-22 -- docs/adr
# Edita README.md: enlaza ARCHITECTURE.md y docs/adr/, y corrige "es la única documentación del proyecto"
git add ARCHITECTURE.md docs/adr README.md
git commit -m "docs: ARCHITECTURE.md y registro de decisiones (ADR)"
git push -u origin docs/arquitectura
gh pr create --base main --head docs/arquitectura \
  --title "docs: ARCHITECTURE.md y ADR" \
  --body "Arquitectura del sistema y primeras decisiones registradas (ADR-0001 y ADR-0002)."
```

La rama `aprendizaje` se queda como archivo. Si quieres fijarla para que no se pierda, márcala con una etiqueta:

```bash
git tag aprendizaje-2026 origin/aprendizaje
git push origin aprendizaje-2026
```

Y, aparte, en su propia PR pequeña: lleva a `main` tu healthcheck del gateway (`/graphql?query=%7B__typename%7D`). Cierra D-35 y será tu primera PR de código del proyecto.

---

## 9. Y a partir de mañana

Un plan de cuatro semanas, con una PR por semana y cada una con su test (y su ADR si pasa la prueba de la sección 1.2):

1. **Semana 1:** D-01, con el test del día 21, y tu healthcheck (D-35). Son dos PR pequeñas para coger el ritmo de rama → test → PR → merge.
2. **Semana 2:** D-42 (DOMPurify y `class`), con un test de Vitest que intente el overlay.
3. **Semanas 3 y 4:** la funcionalidad de tu ADR-0002. Empieza por el test `xfail`, implementa hasta que pase y quita la marca en el mismo commit.

Cada PR que cambie la forma del sistema actualiza `ARCHITECTURE.md` en el mismo diff. Esa es toda la disciplina que necesitas para no tener que reconstruir nunca más el porqué de tu propio código.

Ha sido un placer recorrer AGENT4U contigo. El repo es tuyo: ahora, a construir.
