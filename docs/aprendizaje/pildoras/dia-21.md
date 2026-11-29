# Píldora 21 — El sitio editorial y la deuda técnica de todo el repo

**Domingo 29-nov-2026 · sesión larga: 30 min de lectura + 2 h – 2 h 30 de ejercicio**

## 0. Crítica de la entrega del día 20

No hay entrega del día 20: en `origin/aprendizaje` no existe `entregas/dia-20.md` y no hay ninguna rama `ejercicio/dia-*` en el remoto. Tampoco ha llegado tarde ninguna de las anteriores. Sin nota.

`main` sigue en `2cf91a8` («Feat/deduplicacion #45», 16-nov). Hoy no importa, porque el ejercicio funciona sin ninguno de los anteriores. Si después de hoy solo te da para recuperar uno, que sea el del día 20: sin una medida del RAG, cualquier cambio de la lista de hoy que toque `rag/` se mezcla a ciegas.

---

## 1. Concepto clave: la deuda técnica se gestiona, no se confiesa

### 1.1 Qué es y qué no es

Ward Cunningham inventó la metáfora en 1992: entregar código que todavía no refleja bien lo que entiendes del problema es como **pedir un préstamo**. Te deja ir más rápido hoy. Cada día que no lo devuelves pagas **intereses**: cada cambio en esa zona cuesta más, sale peor o rompe algo que no esperabas. El **principal** es lo que cuesta arreglarlo.

Dos consecuencias prácticas que mucha gente olvida:

1. **Una deuda que nadie toca no cobra intereses.** Un módulo feo que no cambia desde hace un año y no falla es deuda barata. Uno mediocre que se toca en cada PR es caro. Por eso, para priorizar, «lo feo» importa poco y **la frecuencia con la que se toca** importa mucho.
2. **No toda deuda es un error.** Martin Fowler la divide en cuatro cuadrantes:

| | Deliberada | Inadvertida |
|---|---|---|
| **Prudente** | «Lo sacamos ya y apuntamos las consecuencias» | «Ahora que lo hemos hecho, sabemos cómo debería haber sido» |
| **Imprudente** | «No hay tiempo para diseñar» | «¿Qué son las capas?» |

En AGENT4U hay de los cuatro tipos. SQLite en lugar de Postgres es **prudente y deliberada**, y está escrita (`arquitectura.ts`, *Documentos*). El `except Exception → 409` es **imprudente e inadvertida**: nadie decidió que un disco lleno se le dijera al usuario como «ya está indexado».

### 1.2 Cómo se prioriza: riesgo frente a coste

Un inventario sin orden es una lista de quejas. Lo mínimo que lo convierte en una herramienta son tres números por entrada:

- **Impacto (I, de 1 a 5):** qué pasa cuando se manifiesta. 1 = feo; 3 = un usuario ve algo mal y puede seguir; 5 = se pierden o corrompen datos, o hay un agujero de seguridad.
- **Probabilidad (P, de 1 a 5):** con qué facilidad se dispara **en el uso real previsto**. Un SSRF en una app que solo usas tú en `localhost` tiene una P baja hoy y alta el día que la despliegues.
- **Coste (C: S, M o L):** S son menos de 2 h con su test; M, menos de un día; L, más (requiere diseño o toca varios servicios).

**Riesgo = I × P.** Se ordena por riesgo y se desempata por coste: un riesgo 15 de coste S va antes que un riesgo 16 de coste L. Lo que queda arriba a la izquierda (riesgo alto y coste bajo) se paga **ya**.

### 1.3 Zonas peligrosas: donde no se toca sin red

Una **zona peligrosa** es código que reúne tres cosas: se toca a menudo, tiene bugs conocidos y no tiene tests que fijen su comportamiento. Ahí, cualquier arreglo puede romper otra cosa sin que nadie se entere.

La herramienta clásica es el **test de caracterización** (Michael Feathers, *Working Effectively with Legacy Code*). Antes de tocar nada, escribes tests que fijan lo que el código hace **hoy**. Con pytest hay una variante muy útil para la deuda: describes el comportamiento **correcto** y lo marcas como fallo esperado.

```python
@pytest.mark.xfail(strict=True, reason="D-01: anadir_mensaje no toca actualizada_en")
def test_conversar_sube_la_conversacion_al_principio_de_la_lista(...):
    ...
```

- Hoy el test falla, y pytest lo cuenta como `xfailed`: la suite sigue en verde.
- El día que alguien lo arregla, el test pasa. Con `strict=True`, un fallo esperado que pasa (`XPASS`) **cuenta como fallo**. Quien arregla el bug tiene que quitar la marca en el mismo commit, y el inventario se actualiza solo.

Es la diferencia entre una deuda **anotada en un README** (que nadie vuelve a leer) y una deuda **ejecutable**.

### 1.4 La cobertura no te dice dónde está la deuda

Lo he medido hoy en `main`: `pytest --cov=app` da un **89 %** de cobertura de líneas en el backend. `routers/indexation.py` tiene un **91 %** y ahí vive la fila fantasma de D-02. `crud/conversation.py` tiene un 74 % y ahí vive D-01. La cobertura dice qué líneas **se ejecutaron**, no qué comportamientos **se comprobaron**. Los dos bugs están en líneas cubiertas.

---

## 2. Cómo está en AGENT4U

### 2.1 El sitio editorial (`frontend/src/sitio/`, 19 ficheros, 3.121 líneas)

Es la «revista» que rodea a la aplicación: `/home`, `/arquitectura`, `/arquitectura/:componente`, `/tecnologias` y la 404. Vive en el mismo bundle que `/app`, pero en **otro árbol de rutas**.

```text
src/routes.ts                 El mapa de rutas: fuente de verdad (sin React, lo importan las e2e)
src/app/Raiz.tsx              createBrowserRouter: /app fuera del layout, el sitio dentro de <Sitio/>
src/sitio/Sitio.tsx           Layout: barra, menú móvil, <main>, pie; título, meta y foco
src/sitio/tipos.ts            PaletaCover y FormaCover, en un .ts sin JSX a propósito
src/sitio/paginas/*.tsx       Inicio (757 l.), Arquitectura (446), Tecnologias (203), NoEncontrada (82)
src/sitio/datos/*.ts          El CONTENIDO: inicio.ts, arquitectura.ts, tecnologias.ts
src/sitio/componentes/*.tsx   Cover, Migas, AnteriorSiguiente, MenuMovil, Revelar, CopiarEnlace…
src/sitio/use*.ts             useRevelado (aparición al hacer scroll), useScrollToHash
```

Lo que está **bien hecho**, y conviene que copies en otros sitios:

- **Una sola lista de rutas.** De `RUTAS` (`routes.ts`) salen la barra, el pie, las migas, «Anterior / Siguiente», el `<title>`, la meta description, el buscador de la 404 **y** las e2e (`RUTAS_VISITABLES`). Añadir una página es añadir una entrada.
- **`/app` va fuera del layout del sitio** (`Raiz.tsx`), y el sitio enlaza a la app con `<a href>` y no con `<Link>`: son dos árboles distintos.
- **Accesibilidad hecha a conciencia:** enlace «Saltar al contenido», `ScrollRestoration` del router en lugar de un `scrollTo(0)` a mano, el foco pasa al `<h1>` tras navegar salvo en la primera carga (`useFocoEnTitular`), y la marca usa `Link` y no `NavLink` para que no haya dos `aria-current="page"`.
- **Las páginas se cargan en diferido** (`lazy`), con un esqueleto con la forma de la cabecera para que no salte el layout.
- **Está muy probado en su forma:** `pruebas-e2e/rutas.spec.ts` recorre cada ruta (responde, tiene un solo `h1`, pasa axe, no hay enlaces rotos) y `recorridos.spec.ts` tiene 16 recorridos (filtros en la URL, atrás y adelante, teclado, menú móvil).

### 2.2 Lo que cuenta el sitio frente a lo que hay

Ninguno de esos tests mira **qué dice** el sitio. Y el sitio dice bastantes cosas que no son verdad. Todo está comprobado hoy contra `main`:

| Dónde | Lo que dice | Lo que hay |
|---|---|---|
| `routes.ts:84,88`, `inicio.ts:13` | «Respuestas **con citas**, trazadas hasta el fragmento exacto» | `rag/prompt.py:9`: *«sin números de cita entre corchetes ni referencias a documentos»*. Las fuentes se ven en el panel, pero la respuesta no cita. |
| `inicio.ts` (`DEMO_RESPUESTA`) | Una demo con `[1]` y `[2]` pulsables | La app real nunca produce `[n]`. El `crearCita` de `markdown.ts` solo se ejecuta si el modelo desobedece al prompt. |
| `inicio.ts:168-174` | «24 documentos indexados», «1840 fragmentos», «6 formatos», «Hace 2 horas» | Números inventados. El propio fichero lo avisa (*«Todo lo de aqui es de ejemplo y esta pensado para sustituirse»*). Los formatos admitidos son 5 (`EXTENSIONES` en `shared/api/documentos.ts:92`). |
| `routes.ts:98,102`, `arquitectura.ts` | «Siete piezas»: front, API, agente, Qdrant, LLM, documentos, ingesta | El compose tiene **6 servicios** (qdrant, redis, api, worker, gateway y frontend). En el diagrama no están ni el gateway, ni Redis, ni el worker. |
| `arquitectura.ts:145` | `{ de: 'front', a: 'api', etiqueta: 'SSE' }` | El frontend solo habla con el **gateway**, desde `fb93eea` (21-oct). |
| `arquitectura.ts:53`, `tecnologias.ts:98` | La sesión de FastAPI *«se cierra al devolver el endpoint»* | Falso con FastAPI 0.139 (lo mediste el día 04): se cierra al terminar el stream. Es el mismo comentario falso de `query_service.py`, copiado en el sitio **como decisión de diseño**. |
| `arquitectura.ts:36` | *«para que la interfaz decida mirando el `tipo`»* del `ErrorApi` | Nadie lee `ErrorApi.tipo` (día 13). |
| `arquitectura.ts:119` | *«Renombrar no toca `actualizada_en`: la lista se ordena por esa fecha»* | Cierto, pero conversar **tampoco** la toca (D-01). La lista se ordena, en la práctica, por fecha de creación. |
| `tecnologias.ts` | FastAPI 0.115, Pydantic 2.9, LangGraph 0.2, LiteLLM 1.5, Docling 2.14, Qdrant 1.12, FastEmbed 0.4 y un reranker `bge-reranker` | 0.139, 2.13, **1.2** (otra versión mayor), 1.96, 2.118, 1.19, 0.8 y `jina-reranker-v2`. Faltan Strawberry, Redis y ARQ. |
| `tecnologias.ts:187` | Docker Compose *«levanta Qdrant junto al backend»* | Levanta seis servicios, uno de ellos con perfil. |

Dicho claro: **el sitio describe AGENT4U tal como era a mediados de octubre, antes del gateway y de la cola.** Para un portfolio es lo peor que puede pasar. Quien lo lea con atención (un entrevistador técnico, por ejemplo) contrastará el diagrama con el `docker-compose.yml` en dos minutos.

### 2.3 Lo que ya se ha pagado desde las primeras píldoras

Antes de la lista pendiente, el balance: entre el 11 y el 16-nov entraron siete PR que cerraron una buena parte de lo que habían señalado las píldoras 01 a 14. Lo he comprobado una por una contra `main`:

| Señalado | Cerrado en | Cómo |
|---|---|---|
| La API cargaba Docling sin usarlo (día 01) | `ef14070` #39 | `lifespan.py:34`: Docling solo en el worker |
| Configuración de modelos duplicada (día 06) | `ef14070` #39 | `rag/modelos.py` y `Settings` |
| La clave de Gemini no llegaba a LiteLLM (días 02 y 09) | `5d4ea88` #40 | `api_key=get_settings().gemini_api_key` en las 4 llamadas |
| Un fallo dentro del grafo cortaba el stream (días 08 y 09) | `5d4ea88` #40 | `query_service.py:118-122` emite `error` |
| `max_fragmentos` sin efecto (día 07) | `104cf3f` #41 | Viaja en el `Send` (`grafo_nodes.py:42`) y lo prueba `integration/test_grafo.py` |
| `EventoSSE` sin `paso` (días 03 y 09) | `104cf3f` #41 | `EventoPaso` en `schemas.py:580` |
| Ids `uuid5(texto)` que colisionaban (día 06) | `104cf3f` #41 | `id_punto(documento_id, orden)` |
| Sin migraciones (día 10) | `f311cd1` #42 | Alembic, en `db/migraciones/` y `db/migrar.py` |
| El healthcheck del gateway daba 400 (días 02 y 11) | `0b07f02` #43 | Pide `/graphql` con `Accept: text/html` |
| `DELETE` por nombre (días 04 y 10) | `2cf91a8` #45 | `DELETE /documentos/{documento_id}` |
| Subir un fichero repetido pisaba el original (días 03 y 05) | `2cf91a8` #45 | `uploads/<huella>/<nombre>`, con el *rename* después de comprobar |
| README: «hay dos endpoints», «comparten el mismo embedder» | #39–#45 | Reescrito |

Doce entradas cerradas. Quedan **55** abiertas.

### 2.4 El inventario

Esta es la lista de todo lo que sigue abierto hoy en `main`, sacado de las 20 píldoras y de lo que he encontrado hoy en el sitio. Cada entrada está comprobada contra el código de esta mañana. La columna **Grav.** es mi gravedad (🔴 alta, 🟠 media, 🟡 baja); las columnas **I**, **P**, **R**, **C** y **Decisión** están vacías porque las rellenas tú. **Prueba** indica cómo se comprueba que sigue abierta: `test` (un test `xfail` o de datos que escribes hoy), `script` (`docs/comprobar_deuda.sh`, que también escribes hoy) o `manual` (lo reprodujo una píldora y no tiene comprobación automática).

En el Paso 4 extraerás este bloque tal cual a `docs/DEUDA_TECNICA.md`.

<!-- inventario:inicio -->

> Inventario vivo de la deuda conocida. Se comprueba con `bash docs/comprobar_deuda.sh` y con los tests marcados `xfail(strict=True)` (`backend/tests/api/test_deuda_conocida.py`). Quien cierra una entrada la marca aquí en el mismo commit.
>
> **I** = impacto (1-5) · **P** = probabilidad en el uso previsto (1-5) · **R** = I × P · **C** = coste (S < 2 h, M < 1 día, L > 1 día) · **Decisión**: *Ya*, *Próximo*, *Vigilar* o *Aceptada* (con el motivo).

### Backend: datos e ingesta

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-01 | `actualizada_en` no cambia al conversar: la lista se ordena por creación y la conversación n.º 21 desaparece | `db/crud/conversation.py:68` | 🔴 | test | | | | | |
| D-02 | Si Redis falla al encolar, la fila queda `en-cola` para siempre: ocupa cupo y bloquea el origen con un 409 | `api/routers/indexation.py:117-134` | 🔴 | test | | | | | |
| D-03 | SSRF: `/indexar-url` acepta direcciones internas; `/indexar` lee cualquier ruta del servidor | `api/schemas.py:157`, `indexation.py:173` | 🔴 | test | | | | | |
| D-04 | Cualquier fallo de BD al crear la fila sale como 409 «ya está indexado» | `indexation.py:106-108`, `:130-132` | 🟠 | script | | | | | |
| D-05 | Sin reconciliador: un `kill -9`, un OOM o un `FLUSHALL` dejan filas `en-cola`/`indexando` para siempre | no existe | 🟠 | manual | | | | | |
| D-06 | Borrar un documento mientras se indexa deja vectores huérfanos | `services/indexacion.py:113`, `:174`; `document_service.py` no mira el estado | 🟠 | manual | | | | | |
| D-07 | Un documento sin fragmentos (PDF escaneado, texto corto) queda `indexado` con 0 | `services/indexacion.py:113` | 🟠 | manual | | | | | |
| D-08 | El cupo es *check-then-act*; hoy solo lo protege el bloqueo del event loop de D-10 | `indexation.py:61-69` | 🟡 | manual | | | | | |
| D-09 | `/indexar-fichero` recibe hasta 50 MB antes de mirar el cupo | `indexation.py:290`, `:305` | 🟡 | manual | | | | | |
| D-10 | SQL síncrono dentro de `async def`: con SQLite bloqueado, hasta 30 s con el servidor parado | `services/cola_arq.py:36-38`, `_encolar_trabajo` | 🟠 | manual | | | | | |
| D-11 | `PRAGMA foreign_keys` apagado: `ondelete="CASCADE"` no hace nada | `db/session.py` | 🟠 | script | | | | | |
| D-12 | Fechas sin zona horaria: en Docker son UTC y el navegador las lee como hora local | `db/models/*.py` | 🟡 | script | | | | | |
| D-13 | `fuentes=None` se guarda como el texto `'null'` | `db/models/conversation.py:43` | 🟡 | manual | | | | | |
| D-14 | `check_same_thread` siempre: con `APP_DB_URL` apuntando a Postgres no arranca | `db/session.py:13` | 🟡 | script | | | | | |
| D-15 | `DELETE /documentos/{id}` responde 200 con `"status": "fallo en el borrado"` | `api/routers/documents.py:124` | 🟡 | manual | | | | | |
| D-16 | `except Exception → 500` con `str(e)`: devuelve detalles internos al cliente | `documents.py:35-36`, `:120-121` | 🟡 | manual | | | | | |

### RAG

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-20 | El grafo se queda con la última vuelta de búsqueda, no con la mejor | `rag/grafo/grafo_nodes.py:113-143` | 🟠 | manual | | | | | |
| D-21 | Umbrales sin nombre (`score <= 0`, 2 intentos, `limit = 20` tres veces) atados al `recursion_limit` | `grafo_nodes.py:78`, `:99`; `rag/retrieval.py:51,56,60` | 🟡 | manual | | | | | |
| D-22 | Ninguna llamada al LLM tiene `timeout` ni `num_retries` (600 s por defecto) | `rag/generation.py`, `rag/streaming.py` | 🟠 | script | | | | | |
| D-23 | Inyección de prompt indirecta: los fragmentos entran sin delimitar | `rag/prompt.py:38-46` | 🟠 | manual | | | | | |
| D-24 | El reranker es CC-BY-NC-4.0 (no comercial) y no está documentado | `core/config.py:36` | 🟠 | script | | | | | |
| D-25 | La pregunta pasa por BM25 con `embed` y no con `query_embed` | `rag/retrieval.py:40` | 🟡 | script | | | | | |
| D-26 | El `str(e)` del proveedor llega tal cual al usuario | `services/query_service.py:122`, `rag/streaming.py:66` | 🟡 | manual | | | | | |
| D-27 | `search_chunks` anota `-> list[str]` y devuelve `dict` | `rag/retrieval.py:38` | 🟡 | script | | | | | |
| D-28 | `texto_crudo` en cada punto de Qdrant, sin ningún lector | `rag/vectorization.py:65` | 🟡 | manual | | | | | |

### Gateway

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-30 | `Tipo(**d)`: un campo nuevo en el backend tumba la query | `gateway/app/schema/queries.py:44`, `mutations.py` | 🔴 | script | | | | | |
| D-31 | Con el backend caído, el mensaje de httpx llega con la URL interna y sin `extensions.status` | `gateway/app/clients/http_client.py` | 🟠 | manual | | | | | |
| D-32 | `proxy.py` hace `resp.json()` sobre cualquier error: un 502 en HTML da 500 | `gateway/app/proxy.py:25` | 🟠 | script | | | | | |
| D-33 | `gateway/.env` no se lee | `gateway/app/config.py:9` | 🟡 | script | | | | | |
| D-34 | CORS escrito a fuego en los dos servicios; la API se publica en `8000:8000` | `backend/app/api/main.py:10`, `gateway/app/main.py:33`, `docker-compose.yml:40` | 🟡 | manual | | | | | |
| D-35 | El healthcheck del gateway depende de que GraphiQL esté activo | `docker-compose.yml:95` | 🟡 | manual | | | | | |
| D-36 | `ruff` sin fijar en el gateway | `gateway/pyproject.toml` | 🟡 | script | | | | | |
| D-37 | `FakeBackendClient` no detecta cambios de contrato del backend | `gateway/tests/` | 🟠 | manual | | | | | |

### Frontend

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-40 | Un corte a mitad del stream se muestra como «network error» | `shared/api/preguntar.ts:79` | 🟠 | manual | | | | | |
| D-41 | Borrar un documento en cola deja el sondeo reintentando cada 5 s, sin fin, y ocupando cupo | `features/documentos/useIngesta.ts:135` | 🔴 | manual | | | | | |
| D-42 | DOMPurify deja pasar `class`: overlay a pantalla completa y *pastejacking* | `shared/lib/markdown.ts:53` | 🔴 | script | | | | | |
| D-43 | La lista de conversaciones no se recarga tras una pregunta nueva | `app/App.tsx:56` | 🟠 | manual | | | | | |
| D-44 | `App` se importa estática: `/home` descarga el chat entero (+18 % de JS) | `app/Raiz.tsx:5` | 🟡 | script | | | | | |
| D-45 | `import.meta.env` sin tipar | falta `src/vite-env.d.ts` | 🟡 | script | | | | | |
| D-46 | Código muerto: el `limpiar` de `combinarSenales`; `ErrorApi.tipo` nunca se lee | `shared/api/cliente.ts:46-52` | 🟡 | manual | | | | | |
| D-47 | `ALLOWED_URI_REGEXP` acepta `//externo` | `shared/lib/markdown.ts:75` | 🟡 | manual | | | | | |

### Sitio editorial

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-50 | Promete «respuestas con citas» y la demo pinta `[1]`, `[2]`; el prompt prohíbe citar así | `routes.ts:84,88`, `sitio/datos/inicio.ts:13`, `rag/prompt.py:9` | 🟠 | script | | | | | |
| D-51 | Métricas inventadas en la portada | `sitio/datos/inicio.ts:168-174` | 🟠 | script | | | | | |
| D-52 | La ficha de tecnologías tiene 8 versiones o modelos falsos y le faltan 3 piezas | `sitio/datos/tecnologias.ts` | 🟡 | test | | | | | |
| D-53 | El diagrama no tiene gateway, Redis ni worker, y dibuja front → API por SSE | `sitio/datos/arquitectura.ts:145`, `routes.ts:98,102` | 🟡 | script | | | | | |
| D-54 | Presenta como decisiones de diseño dos afirmaciones falsas: la sesión de FastAPI y el `ErrorApi.tipo` | `arquitectura.ts:36`, `:53`; `tecnologias.ts:98` | 🟡 | manual | | | | | |

### Infraestructura, CI y documentación

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-60 | CI solo para el backend, con `push` sin filtro de rutas y sin `permissions:` | `.github/workflows/backend.yml` | 🟠 | script | | | | | |
| D-61 | `node:20` fuera de soporte, `uv:latest`, `redis:7` sin fijar | `frontend/Dockerfile:3`, `backend/Dockerfile:10`, `docker-compose.yml:26` | 🟡 | script | | | | | |
| D-62 | nginx sin `gzip` | `frontend/despliegue/nginx.conf` | 🟡 | script | | | | | |
| D-63 | El worker no configura `logging`: `docker compose logs worker` no cuenta los trabajos | `backend/app/worker/__main__.py` | 🟡 | script | | | | | |
| D-64 | README con cifras de tests viejas (91/45/88), y su *Deuda técnica conocida* tiene 3 entradas | `README.md:404-407`, `:475` | 🟡 | script | | | | | |
| D-65 | Esquemas y excepción muertos; `ColaEnMemoria` dice servir «para el arranque sin Redis» | `schemas.py:308,321`, `exceptions.py:56`, `cola_port.py:36` | 🟡 | script | | | | | |
| D-66 | La clave de Gemini no es `SecretStr`: sale en claro en un `print(settings)` | `core/config.py:11` | 🟡 | script | | | | | |
| D-67 | Ni arnés de evaluación ni corpus versionado en `main` | `backend/tests/evaluation/` | 🟠 | manual | | | | | |
| D-68 | `mypy` no está en verde | `README.md:99` | 🟡 | manual | | | | | |

### Mis entradas

| ID | Deuda | Evidencia | Grav. | Prueba | I | P | R | C | Decisión |
|---|---|---|---|---|---|---|---|---|---|
| D-90 | | | | | | | | | |
| D-91 | | | | | | | | | |
| D-92 | | | | | | | | | |

### Zonas peligrosas: no se tocan sin tests delante

<!-- 3-5 ficheros o funciones, con por qué (frecuencia de cambio, cobertura, bugs abiertos) y qué test habría que tener antes. -->

### Orden de pago

<!-- Las 5 primeras, en orden, con una línea de por qué cada una va antes que la siguiente. -->

<!-- inventario:fin -->

---

## 3. Por qué se montó así (y qué no cuadra)

### 3.1 Por qué el sitio se quedó atrás

El `git log` lo cuenta sin rodeos: `frontend/src/sitio/` solo ha cambiado en **tres** commits. Nació con `2708dec` (#35, 19-oct), se movió en `fb93eea` (#38, 21-oct) y en `5d4ea88` (#40, 11-nov) solo cambió cómo la portada pasa la pregunta a `/app`. Entre medias llegaron el gateway, la cola y el worker, las migraciones, la deduplicación y el visor. **Nadie volvió a leer el sitio.**

Hay dos razones de fondo, y las dos se repiten en el resto del repo:

1. **El contenido es código, pero nadie lo trata como código.** `tecnologias.ts` es un `.ts` con tipos estrictos, pero lo que lleva dentro (versiones, decisiones) es documentación. TypeScript comprueba que `version` sea un `string`, no que sea **la** versión. Es la misma enfermedad de los comentarios que mienten (días 04, 09, 12, 13 y 16) y de las cifras viejas del README (días 17, 18 y 19).
2. **Empezó como plantilla y se quedó así.** `inicio.ts` lo dice en su cabecera y al final explica, paso a paso, cómo conectar las métricas con `GET /documentos`. Ese paso no se dio nunca. Una plantilla con números de mentira en producción ya no es una plantilla: es contenido falso.

**La alternativa** a tener el contenido duplicado a mano es **derivarlo** (las versiones, de los ficheros de bloqueo; las métricas, de la API) o **comprobarlo** con un test. Derivar en tiempo de build es lo más limpio, pero obliga a que el build del frontend lea ficheros del backend, que el `Dockerfile` del frontend ni siquiera copia. Comprobarlo con un test es más barato y no toca el build: es lo que harás hoy.

### 3.2 Por qué hay 55 entradas y el README dice 3

La sección *Deuda técnica conocida* del README (`README.md:475-485`) tiene tres entradas: mypy, CORS y `texto_crudo`. Las tres son verdad. Pero el README se escribe a mano, una vez, cuando alguien se acuerda. La deuda, en cambio, se crea en cada PR.

La forma de que un inventario no se pudra es la misma que con los tests: que **se ejecute**. Por eso el ejercicio de hoy tiene tres piezas que se ejecutan (los tests `xfail`, el test de datos del sitio y el script de comprobación) y una que no (las puntuaciones, que son juicio tuyo).

### 3.3 Mi orden de pago (para que lo discutas, no para que lo copies)

Si tuviera una tarde, haría esto y en este orden:

1. **D-01 (`actualizada_en`)**. Es un bug que el usuario ve a diario, cuesta S (son 4 líneas) y hoy lo dejas con su test. No hay ninguna entrada con mejor relación riesgo/coste.
2. **D-42 (DOMPurify y `class`)**. Es el único 🔴 en el que el atacante no necesita acceso a tu máquina: le basta con que indexes un documento suyo. Cuesta S: quitar `class` de `ATRIBUTOS` y dejar las clases propias con un hook de DOMPurify.
3. **D-02 (fila fantasma)**. Cuesta S/M: envolver el `encolar` y borrar la fila (o pasarla a `error`) si falla. Sin esto, cinco fallos de Redis dejan la ingesta en 429 para siempre.
4. **D-30 (`Tipo(**d)`)**. Cuesta M, porque son unos 10 sitios. Es lo que hace que cualquier cambio de esquema del backend obligue a desplegar los dos servicios a la vez.
5. **D-50 + D-53 (lo que promete el sitio)**. Cuesta S/M. No rompe nada, pero es lo primero que ve cualquiera que no seas tú.

**Lo que dejaría en *Aceptada*:** D-14 (Postgres no está en el horizonte; basta con documentar que `APP_DB_URL` solo admite SQLite), D-28 y D-25 (coste ~0 e impacto ~0, se arreglan cuando pases por ahí) y D-03 mientras la app solo escuche en `localhost`, **con la condición escrita** de que pasa a *Ya* el día que se despliegue.

### Cosas que no cuadran, comprobadas hoy

- 🟠 **El sitio promete justo lo que el producto dejó de hacer.** El 1-sep (`e15afc0`) se quitaron las citas del prompt, y la portada, la descripción de `/home` y la demo siguen vendiéndolas. El código de citas del frontend (`crearCita`, `data-cita`, el popover) es hoy **casi código muerto**: solo se ejecuta cuando el modelo desobedece al prompt. Y además es la superficie del ataque de citas falsificadas del día 14. O vuelven las citas, o se va ese código.
- 🟠 **El healthcheck del gateway arregló un problema y creó otro.** `0b07f02` (#43) lo hizo pasar pidiendo GraphiQL (`Accept: text/html`). Si sigues la recomendación del día 11 y apagas GraphiQL en producción, el contenedor deja de estar *healthy* y el frontend no arranca. Lo correcto es una ruta `/health` propia del gateway, como la de la API.
- 🟡 **`DELETE /documentos/{id}` puede responder 200 con un fallo.** `documents.py:124` devuelve `{"status": "fallo en el borrado"}` con código 200, y la descripción lo admite: *«un 200 no garantiza el borrado; hay que mirar el campo 'status'»*. Es la decisión correcta mirando los datos (la fila se conserva para no dejar vectores huérfanos), pero el código HTTP es el equivocado: un 503 o un 502 dirían lo mismo y cualquier cliente lo entendería sin leer el cuerpo.
- 🟡 **Las e2e del sitio protegen lo que menos se rompe.** Son 16 recorridos y un barrido completo con axe para un sitio que ha cambiado tres veces en seis semanas. A la vez, la paleta y el chat tienen huecos conocidos sin e2e (días 16 y 18). No sobra ningún test, pero la proporción dice dónde se puso el esfuerzo.
- 🟡 **`ColaEnMemoria` sigue presumiendo de un arranque sin Redis que no existe** (`cola_port.py:36`). Ya salió los días 05 y 17. Lo apunto como D-65 para que no se pierda.

---

## 4. Ejercicio (2 h – 2 h 30)

Objetivo: convertir 20 píldoras de «cosas que no cuadran» en **un inventario que se ejecuta**. Vas a escribir tres tests que demuestran deuda, pagar una deuda con su test, hacer que el sitio diga la verdad sobre su propio stack, y puntuar y ordenar las 55 entradas.

Todo lo que te doy lo he ejecutado hoy contra `main` (`2cf91a8`). Los resultados están más abajo, en cada paso.

### Paso 0 — Rama (2 min)

```bash
cd ~/ruta/a/AGENT4U
git fetch origin
git switch -c ejercicio/dia-21 origin/main
```

### Paso 1 — Mira el sitio con ojos de auditor (15 min)

```bash
cd frontend
npm ci
npm run dev
```

Abre <http://localhost:5173/home>, <http://localhost:5173/arquitectura> y <http://localhost:5173/tecnologias>. Con la tabla de la sección 2.2 al lado, busca **tres afirmaciones falsas que no estén en esa tabla**. Hay más: mira las entradas de `paraQue` de *Vite*, *SQLite* y *Gemini Flash*, la sección *Qué puedes preguntar* y el `FLUJO_INGESTA` de `arquitectura.ts`. Apúntalas: serán D-90, D-91 y D-92 en el Paso 4.

Para el servidor de desarrollo con `Ctrl+C`.

### Paso 2 — Un test que comprueba los hechos del sitio (30 min)

Crea `frontend/src/sitio/datos/tecnologias.test.ts`:

```bash
cat > src/sitio/datos/tecnologias.test.ts <<'EOF'
/**
 * La ficha de /tecnologias tiene que decir la verdad.
 *
 * Las e2e del sitio comprueban la FORMA (que cada ruta responde, tiene un h1 y
 * no tiene violaciones de axe), pero ninguna comprueba el CONTENIDO. Este test
 * compara cada version publicada con la fuente de verdad del repositorio: el
 * package.json, el uv.lock del backend, el docker-compose y la configuracion.
 *
 * Los ficheros se leen con `node:fs` porque estan FUERA de `frontend/`: Vite
 * no deja importarlos (`server.fs.allow`), y un test si puede leer el disco.
 */
/// <reference types="node" />
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

import { TECNOLOGIAS } from '@/sitio/datos/tecnologias';

/**
 * Un fichero del repositorio, con la ruta relativa a la raiz del monorepo.
 * Vitest se lanza desde `frontend/`, asi que la raiz es el directorio padre.
 * (No vale `new URL(ruta, import.meta.url)`: Vite lo reescribe como un asset.)
 */
const leer = (ruta: string) => readFileSync(resolve(process.cwd(), '..', ruta), 'utf8');

const paquete = JSON.parse(leer('frontend/package.json')) as {
  dependencies: Record<string, string>;
  devDependencies: Record<string, string>;
};
const compose = leer('docker-compose.yml');
const configBackend = leer('backend/app/core/config.py');
const lockBackend = leer('backend/uv.lock');

/** "^19.2.8" -> "19.2" */
const mayorMenor = (rango: string) =>
  rango
    .replace(/^[^\d]*/, '')
    .split('.')
    .slice(0, 2)
    .join('.');

const dependencias: Record<string, string> = {
  ...paquete.dependencies,
  ...paquete.devDependencies,
};

/** La version de un paquete en uv.lock, como "0.139". */
function versionEnLock(nombre: string): string | undefined {
  const bloque = new RegExp(
    `\\[\\[package\\]\\]\\nname = "${nombre}"\\nversion = "([^"]+)"`,
  );
  const encontrado = lockBackend.match(bloque);
  return encontrado ? mayorMenor(encontrado[1]!) : undefined;
}

const ficha = (nombre: string) => {
  const t = TECNOLOGIAS.find((x) => x.nombre === nombre);
  if (!t) throw new Error(`No hay ficha para ${nombre}`);
  return t;
};

describe('las versiones de /tecnologias coinciden con el repositorio', () => {
  it.each([
    ['React', 'react'],
    ['TypeScript', 'typescript'],
    ['Vite', 'vite'],
    ['Tailwind CSS', 'tailwindcss'],
    ['Motion', 'motion'],
    ['Vitest', 'vitest'],
    ['Playwright', '@playwright/test'],
  ])('%s (frontend, package.json)', (nombre, paqueteNpm) => {
    expect(ficha(nombre).version).toBe(mayorMenor(dependencias[paqueteNpm]!));
  });

  it.each([
    ['FastAPI', 'fastapi'],
    ['Pydantic', 'pydantic'],
    ['SQLAlchemy', 'sqlalchemy'],
    ['LangGraph', 'langgraph'],
    ['LiteLLM', 'litellm'],
    ['Docling', 'docling'],
    ['FastEmbed', 'fastembed'],
  ])('%s (backend, uv.lock)', (nombre, paquetePy) => {
    expect(ficha(nombre).version).toBe(versionEnLock(paquetePy));
  });

  it('Qdrant es la version de la imagen del docker-compose', () => {
    const imagen = compose.match(/qdrant\/qdrant:v([\d.]+)/)?.[1];
    expect(ficha('Qdrant').version).toBe(mayorMenor(imagen!));
  });

  it('el cross-encoder es el modelo que configura el backend', () => {
    const modelo = configBackend.match(/modelo_reranker: str = "([^"]+)"/)?.[1];
    expect(modelo).toBeDefined();
    // La ficha puede abreviar, pero tiene que nombrar el mismo modelo.
    expect(modelo!.toLowerCase()).toContain(ficha('Cross-encoder').version.toLowerCase());
  });
});

describe('las piezas que existen estan en la ficha', () => {
  it.each(['Strawberry', 'Redis', 'ARQ'])('%s', (nombre) => {
    expect(TECNOLOGIAS.map((t) => t.nombre)).toContain(nombre);
  });
});
EOF
npx vitest run src/sitio/datos/tecnologias.test.ts
```

Tiene que salir **en rojo**, así (lo he ejecutado hoy):

```text
     × FastAPI (backend, uv.lock)
     × Pydantic (backend, uv.lock)
     × LangGraph (backend, uv.lock)
     × LiteLLM (backend, uv.lock)
     × Docling (backend, uv.lock)
     × FastEmbed (backend, uv.lock)
     × Qdrant es la version de la imagen del docker-compose
     × el cross-encoder es el modelo que configura el backend
     × Strawberry
     × Redis
     × ARQ
      Tests  11 failed | 8 passed (19)
```

Guarda esa salida para la entrega. Antes de arreglar nada, fíjate en que **los siete del frontend pasan**: alguien actualizó las versiones del frontend y no las del backend. Eso ya te dice quién escribió la ficha y desde qué carpeta.

Ahora arregla `src/sitio/datos/tecnologias.ts`. Estos son los cambios exactos:

| Entrada | `version` actual | `version` correcta |
|---|---|---|
| FastAPI | `'0.115'` | `'0.139'` |
| Pydantic | `'2.9'` | `'2.13'` |
| LangGraph | `'0.2'` | `'1.2'` |
| LiteLLM | `'1.5'` | `'1.96'` |
| Docling | `'2.14'` | `'2.118'` |
| Qdrant | `'1.12'` | `'1.19'` |
| FastEmbed | `'0.4'` | `'0.8'` |
| Cross-encoder | `'bge-reranker'` | `'jina-reranker-v2'` |

Y añade estas tres entradas justo antes de la línea `// --- IA / LLM ---`, después de la de `uv`. Las versiones son las de los ficheros de bloqueo: `strawberry-graphql` 0.336.2 en `gateway/uv.lock`, `arq` 0.28.0 en `backend/uv.lock` y `redis:7-alpine` en el compose.

```ts
  {
    nombre: 'Strawberry',
    version: '0.336',
    capa: 'Backend',
    paraQue:
      'El gateway GraphQL entre el navegador y la API: el frontend solo habla con él. Los errores con código del backend llegan como `extensions.status`, y el stream de `/preguntar` se reenvía sin tocarlo.',
  },
  {
    nombre: 'Redis',
    version: '7',
    capa: 'Backend',
    paraQue:
      'La cola de indexación. La API encola y responde 202 al momento; el worker la vacía a su ritmo.',
  },
  {
    nombre: 'ARQ',
    version: '0.28',
    capa: 'Backend',
    paraQue:
      'El worker que lee la cola de Redis y ejecuta Docling y los embeddings en otro proceso, para que una indexación de minutos no bloquee la API.',
  },

```

Corrige también, con tus palabras, el `paraQue` de **FastAPI** (la frase sobre la sesión es falsa, D-54) y el de **Docker Compose** (son seis servicios). El test no los comprueba: es texto y lo tienes que juzgar tú.

Comprueba que todo queda en verde:

```bash
npx vitest run src/sitio/datos/tecnologias.test.ts   # 19 passed
npm run typecheck && npm run lint && npm run format:check
npm test                                             # 136 passed: los 117 de antes + 19
npx playwright test rutas.spec.ts recorridos.spec.ts --project=chrome -g "tecnolog"
```

La última orden ejecuta las 5 e2e que pasan por `/tecnologias`, incluida la de axe: a mí me han salido las 5 en verde con las entradas nuevas. Si `format:check` se queja, ejecuta `npx prettier --write src/sitio/datos/`.

```bash
cd ..
git add frontend/src/sitio/datos/
git commit -m "test(sitio): la ficha de tecnologías se comprueba contra los ficheros de bloqueo (D-52)"
```

### Paso 3 — La deuda del backend, en tests que se ejecutan (25 min)

```bash
cd backend
uv sync
cat > tests/api/test_deuda_conocida.py <<'EOF'
"""Deuda conocida, fijada con tests.

Cada test describe el comportamiento CORRECTO y va marcado `xfail(strict=True)`:
hoy falla porque el bug existe. El dia que alguien lo arregle, el test pasara,
y como es `strict`, pytest lo contara como fallo (XPASS). Asi nadie arregla un
bug de deuda sin enterarse, y la marca se quita en el mismo commit del arreglo.

El identificador (D-01, D-02...) es el del inventario `docs/DEUDA_TECNICA.md`.
"""
import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.db.crud import conversation as conversation_crud
from app.db.models.document import Document
from app.services.cola_port import ColaEnMemoria


@pytest.mark.xfail(strict=True, reason="D-01: anadir_mensaje no toca actualizada_en")
def test_conversar_sube_la_conversacion_al_principio_de_la_lista(client, db):
    antigua = conversation_crud.crear_conversacion(db, titulo="Antigua", usuario="local")
    conversation_crud.crear_conversacion(db, titulo="Nueva", usuario="local")

    # Se vuelve a escribir en la antigua: deberia pasar a ser la mas reciente.
    conversation_crud.anadir_mensaje(db, antigua.id, rol="user", contenido="Sigo aqui")

    titulos = [c["titulo"] for c in client.get("/conversaciones").json()]
    assert titulos[0] == "Antigua"


class ColaQueFalla(ColaEnMemoria):
    """Como Redis caido: acepta la conexion para contar, pero no encola."""

    async def encolar(self, *args, **kwargs) -> None:
        raise ConnectionError("Redis no responde")


@pytest.mark.xfail(strict=True, reason="D-02: la fila se crea antes de encolar y no se deshace")
def test_si_redis_falla_al_encolar_se_puede_reintentar(client, db):
    url = "https://ejemplo.com/manual"
    # raise_server_exceptions=False: queremos ver el 500 como lo veria un cliente.
    cliente = TestClient(app, raise_server_exceptions=False)

    app.state.cola = ColaQueFalla()
    primera = cliente.post("/indexar-url", json={"url": url, "size": 1})
    assert primera.status_code == 500

    app.state.cola = ColaEnMemoria()
    segunda = cliente.post("/indexar-url", json={"url": url, "size": 1})

    # Hoy: 409 "ya esta indexado", y la fila 'en-cola' queda para siempre.
    assert segunda.status_code == 202, db.query(Document.origin, Document.state).all()


@pytest.mark.xfail(strict=True, reason="D-03: /indexar-url acepta direcciones internas (SSRF)")
@pytest.mark.parametrize("url", [
    "http://169.254.169.254/latest/meta-data/",   # metadatos de la nube
    "http://qdrant:6333/collections",             # un servicio del compose
    "http://localhost:8000/health",               # la propia API
])
def test_indexar_url_rechaza_direcciones_internas(client, url):
    respuesta = client.post("/indexar-url", json={"url": url, "size": 1})
    assert respuesta.status_code == 422
EOF
uv run pytest -v tests/api/test_deuda_conocida.py
```

Tienen que salir los cinco como `XFAIL`. Ahora mira **por qué** fallan, que es lo que importa: `--runxfail` ejecuta los `xfail` como tests normales.

```bash
uv run pytest -q --runxfail tests/api/test_deuda_conocida.py 2>&1 | grep -E "^E |failed"
```

Lo que me sale a mí:

```text
E       AssertionError: assert 'Nueva' == 'Antigua'
E       AssertionError: [('https://ejemplo.com/manual', 'en-cola')]
E       assert 409 == 202
E       assert 202 == 422
E       assert 202 == 422
E       assert 202 == 422
5 failed in 0.20s
```

Lee la segunda: después del 500, la fila sigue en la base como `en-cola`, y el reintento con Redis ya sano recibe un **409**. Es D-02 reproducido en 20 líneas, sin Docker y sin Redis.

**Ahora paga D-01.** En `app/db/crud/conversation.py`, añade `import datetime` arriba del todo, encima de `from sqlalchemy import select, update`, y cambia `anadir_mensaje` así:

```python
def anadir_mensaje(db: Session, conversacion_id: int, rol: str,
                   contenido: str, fuentes: list | None = None) -> Mensaje:
    mensaje = Mensaje(
        conversacion_id=conversacion_id,
        rol=rol,
        contenido=contenido,
        fuentes=fuentes,
    )
    db.add(mensaje)
    # Conversar SI es actualizar la conversacion: sin esto, `actualizada_en`
    # se queda en la fecha de creacion y la lista no se reordena (D-01).
    conv = db.get(Conversacion, conversacion_id)
    if conv is not None:
        conv.actualizada_en = datetime.datetime.now()
    db.commit()
    return mensaje
```

Ejecuta otra vez el fichero **sin tocar el test**:

```bash
uv run pytest -q tests/api/test_deuda_conocida.py
```

```text
[XPASS(strict)] D-01: anadir_mensaje no toca actualizada_en
FAILED tests/api/test_deuda_conocida.py::test_conversar_sube_la_conversacion_al_principio_de_la_lista
1 failed, 4 xfailed
```

Ese **FAILED** es el mecanismo funcionando: pytest no te deja arreglar un bug marcado sin quitar la marca. Borra la línea `@pytest.mark.xfail(strict=True, reason="D-01: ...")` (solo esa) y ejecuta la suite entera y ruff:

```bash
uv run pytest -q          # 189 passed, 4 xfailed
uv run ruff check app tests
cd ..
git add backend/
git commit -m "fix(conversaciones): conversar actualiza actualizada_en (D-01) + tests xfail de D-02 y D-03"
```

### Paso 4 — El inventario y su comprobación (50 min)

**4a. Extrae el inventario de esta píldora** a `docs/DEUDA_TECNICA.md`:

```bash
{
  echo '# Deuda técnica de AGENT4U'
  echo
  git show origin/aprendizaje:docs/aprendizaje/pildoras/dia-21.md \
    | sed -n '/^<!-- inventario:inicio -->$/,/^<!-- inventario:fin -->$/p' \
    | sed '1d;$d'
} > docs/DEUDA_TECNICA.md
head -5 docs/DEUDA_TECNICA.md
grep -c '^| D-' docs/DEUDA_TECNICA.md     # 58: las 55 entradas más tus 3 filas vacías
```

**4b. Escribe el script de comprobación** `docs/comprobar_deuda.sh`:

```bash
cat > docs/comprobar_deuda.sh <<'EOF'
#!/usr/bin/env bash
# Comprueba si cada deuda del inventario (docs/DEUDA_TECNICA.md) sigue abierta.
#
# Uso, desde la raiz del repo:  bash docs/comprobar_deuda.sh
#
# Cada comprobacion es un comando que TERMINA BIEN (codigo 0) si la deuda sigue
# ahi. Son comprobaciones baratas (grep sobre el codigo): sirven para que el
# inventario no se quede viejo, no para demostrar el bug. Lo que se demuestra
# con un test esta en backend/tests/api/test_deuda_conocida.py y en
# frontend/src/sitio/datos/tecnologias.test.ts.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2

abiertas=0
cerradas=0

deuda() {
  local id="$1" titulo="$2" comprobacion="$3"
  if bash -c "$comprobacion" >/dev/null 2>&1; then
    printf '%-5s ABIERTA  %s\n' "$id" "$titulo"
    abiertas=$((abiertas + 1))
  else
    printf '%-5s cerrada  %s\n' "$id" "$titulo"
    cerradas=$((cerradas + 1))
  fi
}

# --- Backend: datos e ingesta ---
deuda D-04 "Cualquier fallo de BD al encolar sale como 409" \
  'grep -A2 "except Exception:" backend/app/api/routers/indexation.py | grep -q DocumentoYaExiste'
deuda D-11 "Claves foraneas apagadas en SQLite" \
  '! grep -rq "foreign_keys" backend/app'
deuda D-12 "Fechas sin zona horaria" \
  'grep -rq "datetime.datetime.now" backend/app/db/models'
deuda D-14 "check_same_thread incondicional (APP_DB_URL solo vale SQLite)" \
  'grep -q "\"check_same_thread\": False" backend/app/db/session.py && ! grep -q "startswith(\"sqlite" backend/app/db/session.py'

# --- RAG ---
deuda D-22 "LLM sin timeout ni reintentos" \
  '! grep -rqE "timeout=|num_retries" backend/app/rag'
deuda D-24 "Licencia no comercial del reranker sin documentar" \
  '! grep -qiE "cc-by-nc|no comercial" README.md'
deuda D-25 "La pregunta pasa por BM25 con embed y no con query_embed" \
  'grep -q "sparse_embedder.embed(" backend/app/rag/retrieval.py'
deuda D-27 "search_chunks anota list[str] y devuelve dicts" \
  'grep -qE "def search_chunks.*-> list\[str\]" backend/app/rag/retrieval.py'

# --- Gateway ---
deuda D-30 "Un campo nuevo del backend rompe el gateway (Tipo(**d))" \
  'grep -q "Documento(\*\*d)" gateway/app/schema/queries.py'
deuda D-32 "proxy.py hace resp.json() sobre cualquier error" \
  'grep -q "resp.json().get(\"detail\", resp.text)" gateway/app/proxy.py'
deuda D-33 "gateway/.env no se lee" \
  '! grep -q env_file gateway/app/config.py'
deuda D-36 "ruff sin fijar en el gateway" \
  '! grep -q ruff gateway/pyproject.toml'

# --- Frontend ---
deuda D-42 "DOMPurify deja pasar class (overlay, pastejacking)" \
  "grep -qx \"  'class',\" frontend/src/shared/lib/markdown.ts"
deuda D-44 "App se importa estatica: /home descarga el chat entero" \
  "grep -q \"^import { App } from '@/app/App'\" frontend/src/app/Raiz.tsx"
deuda D-45 "import.meta.env sin tipar" \
  '! test -f frontend/src/vite-env.d.ts'

# --- Sitio editorial ---
deuda D-50 "El sitio promete citas que el prompt prohibe" \
  'grep -q "con citas" frontend/src/routes.ts && grep -q "sin números de cita" backend/app/rag/prompt.py'
deuda D-51 "Metricas inventadas en la portada" \
  'grep -q "valor: 24" frontend/src/sitio/datos/inicio.ts'
deuda D-53 "El diagrama no tiene gateway: front -> api por SSE" \
  "grep -q \"{ de: 'front', a: 'api'\" frontend/src/sitio/datos/arquitectura.ts"

# --- Infra, CI y documentacion ---
deuda D-60 "CI solo para el backend" \
  'test "$(ls .github/workflows | wc -l)" -eq 1'
deuda D-61 "Node 20 (fuera de soporte) en el build del frontend" \
  'grep -q "node:20" frontend/Dockerfile'
deuda D-62 "nginx sin gzip" \
  '! grep -q gzip frontend/despliegue/nginx.conf'
deuda D-63 "El worker de Docker no configura logging" \
  '! grep -rqE "basicConfig|dictConfig" backend/app/worker'
deuda D-64 "README con cifras de tests viejas" \
  'grep -q "91 pasados" README.md'
deuda D-65 "Esquemas muertos (IndexacionOut, FicheroSubidoOut, IndexacionSaturada)" \
  'grep -q "class IndexacionOut" backend/app/api/schemas.py'
deuda D-66 "La clave de Gemini no es SecretStr" \
  '! grep -q SecretStr backend/app/core/config.py'

echo
echo "Abiertas: $abiertas | Cerradas: $cerradas"
EOF
bash docs/comprobar_deuda.sh
```

En `main` me salen las 25 como `ABIERTA` (`Abiertas: 25 | Cerradas: 0`). Para comprobar que el script también sabe decir «cerrada», he cambiado a mano el import de `Raiz.tsx` y he creado un `vite-env.d.ts` vacío: D-44 y D-45 pasaron a `cerrada`. Haz tú la misma prueba con una entrada cualquiera y deshazla después con `git checkout -- <fichero>`.

**4c. Puntúa.** Rellena **I**, **P**, **R** y **C** en las 55 filas de `docs/DEUDA_TECNICA.md`. Unas reglas para no perder la tarde:

- Puntúa pensando en **el uso que va a tener AGENT4U en los próximos tres meses**, no en un despliegue hipotético. Si cambias de escenario (por ejemplo, lo vas a desplegar en un servidor), dilo en una línea arriba del todo y puntúa con ese escenario.
- No te pases más de un minuto por fila. Si dudas entre dos números, elige el más alto y sigue.
- En **Decisión**, cada *Aceptada* lleva el motivo entre paréntesis. Una *Aceptada* sin motivo es una deuda que has decidido olvidar.
- Marca D-01 como **cerrada** (la has pagado en el Paso 3) y D-52 como **cerrada** (Paso 2). Cambia su fila: `Decisión = Pagada (ejercicio/dia-21)`.

**4d. Tus tres entradas.** Rellena D-90, D-91 y D-92 con lo que encontraste en el Paso 1, con su evidencia `fichero:línea`.

### Paso 5 — Zonas peligrosas y orden de pago (20 min)

Mide la cobertura del backend por fichero. `--with` instala `pytest-cov` solo para esta ejecución, sin tocar el `pyproject.toml`:

```bash
cd backend
uv run --with pytest-cov pytest -q --cov=app --cov-report=term 2>&1 | grep -E "app/|TOTAL" | sort -k4 -n | head -15
cd ..
```

Hoy, sin tus cambios, salen `TOTAL … 89%` y, entre los más bajos, `worker/settings.py` (0 %), `rag/generation.py` (33 %), `services/cola_arq.py` (48 %), `api/lifespan.py` (48 %) y `db/crud/conversation.py` (74 %).

Ahora cruza esa lista con **la frecuencia de cambio**:

```bash
git log origin/main --since=2026-09-01 --format= --numstat -- backend/app gateway/app frontend/src \
  | awk '$3 !~ /test|\.md$/ {c[$3]+=$1+$2} END {for (f in c) print c[f], f}' | sort -rn | head -15
```

Ojo al leer la segunda lista: crear un fichero también cuenta como cambio. `sitio/paginas/Inicio.tsx` sale en segundo lugar (765 líneas) porque **nació** en este periodo, no porque se toque mucho. Para separar las dos cosas, cuenta también en cuántos commits aparece cada fichero:

```bash
git log origin/main --since=2026-09-01 --format= --name-only -- backend/app gateway/app frontend/src \
  | grep -vE 'test|\.md$' | sort | uniq -c | sort -rn | head -15
```

Con esas listas y el inventario, rellena en `docs/DEUDA_TECNICA.md`:

- **Zonas peligrosas:** entre 3 y 5 ficheros o funciones. Para cada uno, por qué es peligroso (cuánto cambia, cuánta cobertura tiene y qué deudas abiertas hay en él) y **qué test escribirías antes de tocarlo**. Pista: `rag/generation.py` tiene el 33 % de cobertura, está en el camino de cada pregunta y lo tocan D-22 y D-23.
- **Orden de pago:** tus cinco primeras, en orden, con una línea de por qué cada una va antes que la siguiente. Puedes coincidir con mi lista de la sección 3.3 o no, pero si no coincides, argumenta en qué me equivoco.

```bash
git add docs/
git commit -m "docs: inventario de deuda técnica priorizado y su script de comprobación"
git push -u origin ejercicio/dia-21
```

### Bonus (opcional, 30 min)

1. **Paga D-51.** Sustituye `METRICAS` y `ULTIMA_ACTUALIZACION` por datos reales. Las instrucciones están al final de `inicio.ts` (`obtenerDocumentos()` + `useRecurso`). Ojo: `GET /documentos` responde 404 cuando no hay documentos, aunque el gateway lo tapa y devuelve `[]` (día 03). Decide qué pinta la portada con cero documentos.
2. **Paga D-53.** Añade a `NODOS` un nodo `gateway` y cambia el enlace `front → api` por `front → gateway (GraphQL + SSE)` y `gateway → api`. Tendrás que mover coordenadas `x`/`y` dentro del lienzo de 900×520. Ejecuta después `recorridos.spec.ts` entero: el recorrido B abre un nodo del diagrama.
3. **Un test `xfail` más.** Escribe el de D-07: indexar un documento cuyo único fragmento no pasa el filtro de longitud debería acabar en `error`, no en `indexado` con 0. Puedes usar `tests/integration/test_indexacion.py` como modelo para montar el converter y el chunker falsos.

### Preguntas (respóndelas con tus palabras en la entrega)

1. Explica con un ejemplo de este repo la diferencia entre **deuda prudente y deliberada** y **deuda imprudente e inadvertida**. ¿Por qué la primera se puede dejar en *Aceptada* y la segunda casi nunca?
2. `xfail(strict=True)` frente a `xfail` a secas frente a `skip`: ¿qué hace cada uno cuando el bug se arregla? ¿Por qué para deuda conocida solo tiene sentido el primero?
3. `routers/indexation.py` tiene un 91 % de cobertura y contiene D-02, D-04, D-08 y D-09. ¿Qué significa eso sobre lo que mide la cobertura? Propón **una** métrica o práctica que habría detectado D-02.
4. El test del Paso 2 compara la ficha con `uv.lock`. Una alternativa es **generar** las versiones en el build y no escribirlas a mano. Da un argumento a favor y otro en contra de cada opción para este repo. Ten en cuenta qué copia el `Dockerfile` del frontend.
5. El sitio dice «respuestas con citas» y el prompt las prohíbe. ¿Cuál de los dos tiene razón? Decide si vuelven las citas o se va el código de citas del frontend, y justifícalo con lo que sabes del día 14 (seguridad) y del día 09 (el prompt).
6. Elige **una** entrada que hayas puesto en *Aceptada* y escribe la condición concreta que la haría pasar a *Ya*.

### Criterios de aceptación

- [ ] Existe `ejercicio/dia-21` en el remoto, creada desde `main`, con tres commits (sitio, backend, docs). `git diff --stat origin/main...origin/ejercicio/dia-21` solo toca `frontend/src/sitio/datos/`, `backend/app/db/crud/conversation.py`, `backend/tests/api/test_deuda_conocida.py` y `docs/`.
- [ ] `npx vitest run src/sitio/datos/tecnologias.test.ts` da 19 en verde, y la entrega incluye la salida **en rojo** de antes del arreglo (11 fallos).
- [ ] `uv run pytest -q` en `backend/` da `189 passed, 4 xfailed`, y `test_deuda_conocida.py` ya no tiene la marca `xfail` de D-01.
- [ ] La entrega incluye la salida de `--runxfail` y la del `XPASS(strict)` del Paso 3.
- [ ] `bash docs/comprobar_deuda.sh` se ejecuta desde la raíz y su salida está en la entrega.
- [ ] `docs/DEUDA_TECNICA.md` tiene las 55 entradas con **I**, **P**, **R**, **C** y **Decisión** rellenas, D-01 y D-52 como pagadas, y D-90 a D-92 con evidencia `fichero:línea`.
- [ ] Toda entrada *Aceptada* lleva su motivo.
- [ ] Las secciones *Zonas peligrosas* (3-5 entradas, cada una con su test previo) y *Orden de pago* (5 entradas argumentadas) están escritas.
- [ ] Las 6 preguntas están respondidas con tus palabras.
- [ ] El párrafo para `ARCHITECTURE.md` está en la entrega.

### Entrega: antes de las 8:30 del martes 1-dic

```bash
git fetch origin && git switch aprendizaje && git pull
cp docs/aprendizaje/entregas/PLANTILLA.md docs/aprendizaje/entregas/dia-21.md
# ...rellénala...
git add docs/aprendizaje/entregas/dia-21.md
git commit -m "entrega día 21" && git push
```

Si quieres feedback antes, pega `docs/aprendizaje/PROMPT_REVISION.md` en Claude Code (con `XX` = `21`) estando en tu rama `ejercicio/dia-21`.

---

## 5. Para profundizar (opcional)

- Martin Fowler, *Technical Debt Quadrant*: los cuatro cuadrantes de la sección 1.1, en dos páginas. <https://martinfowler.com/bliki/TechnicalDebtQuadrant.html>
- pytest, `xfail` y el parámetro `strict`: <https://docs.pytest.org/en/stable/how-to/skipping.html#strict-parameter>

---

## 6. Aportación a `ARCHITECTURE.md`

Hoy rellenas la sección *14. Deuda técnica y zonas peligrosas*. No copies el inventario: enlázalo (`docs/DEUDA_TECNICA.md`). Tu párrafo debería cubrir:

- Cuánta deuda hay y dónde se concentra (por áreas), y qué parte se pagó entre el 11 y el 16-nov.
- Cómo se mantiene vivo el inventario: los tests `xfail(strict=True)`, el test de datos del sitio y `comprobar_deuda.sh`, y por qué una sección de README escrita a mano no basta.
- Tus zonas peligrosas, en una línea cada una.
- Tu orden de pago, y la regla que has usado para decidirlo.
- Qué es el sitio editorial, qué hace bien (rutas en una sola fuente, accesibilidad) y su riesgo principal (el contenido escrito a mano que nadie comprueba).

**El martes 1-dic (día 22, el último):** tomar el mando. Elegirás tu primera funcionalidad propia (puede salir de tu *Orden de pago* de hoy), escribirás su ADR (contexto, opciones, decisión y consecuencias) y cerrarás `ARCHITECTURE.md`. También haremos el resumen del recorrido completo y verás cómo llevar todo este material a `main` con una PR `aprendizaje → main`.
