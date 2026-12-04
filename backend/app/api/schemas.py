
import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, RootModel, field_validator

from app.services.urls import origen_publico

# --------------------------------------------------------------------------
# Alias de dominio
# --------------------------------------------------------------------------

Rol = Literal["user", "assistant"]

# El origin tal como lo ve quien llama a la API. La version nueva de una URL
# lleva en la base una marca interna ("#version-...") mientras convive con la
# anterior; si se queda (acabo duplicada o pendiente de decision), no debe
# llegar a la interfaz.
OrigenPublico = Annotated[str, AfterValidator(origen_publico)]
EstadoDocumento = Literal[
    "en-cola", "indexando", "pendiente", "indexado", "error",
    # Nivel 2: mismo contenido que otro documento (ver 'duplicado_de'). No se
    # indexa: ni puntos en Qdrant ni contenido guardado.
    "duplicado",
    # Nivel 3: casi igual que otro (ver 'parecido_a' y los porcentajes). No se
    # indexa hasta que el usuario decide con POST /documentos/{id}/resolver.
    "pendiente-decision",
]


# --------------------------------------------------------------------------
# Errores
# --------------------------------------------------------------------------

class ErrorOut(BaseModel):
    detail: str = Field(
        description="Mensaje legible que explica por que fallo la peticion.",
        examples=["Conversación no encontrada"],
    )


class DocumentoCoincidenteOut(BaseModel):
    id: int
    name: str
    state: str


class ErrorMismoFicheroOut(ErrorOut):
    """409 de ``POST /indexar`` y ``POST /indexar-fichero`` cuando el fichero es
    exactamente el mismo (mismo SHA-256) que el de un documento que ya existe,
    se llame como se llame. No se ha encolado nada."""

    motivo: Literal["mismo-fichero"] = "mismo-fichero"
    duplicado_de: DocumentoCoincidenteOut = Field(
        description="El documento que ya tiene ese fichero."
    )


# --------------------------------------------------------------------------
# Peticiones
# --------------------------------------------------------------------------

class QueryRequest(BaseModel):
    query: str
    conversacion_id: int | None = None
    max_fragmentos: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Fragmentos que se pasan al modelo tras reordenar. Si se omite se "
            "usa APP_MAX_FRAGMENTOS_DEFECTO. El tope esta en "
            "APP_MAX_FRAGMENTOS_TOPE y pedir mas devuelve 422."
        ),
        examples=[10],
    )
    modelo: str | None = Field(
        default=None,
        description=(
            "Modelo a usar. Tiene que estar en APP_LLM_MODELOS; cualquier otro "
            "devuelve 422. Si se omite se usa APP_LLM_MODEL."
        ),
        examples=["gemini/gemini-flash-lite-latest"],
    )

    @field_validator("conversacion_id", mode="before")
    @classmethod
    def _vacio_a_none(cls, v):
        """Acepta "" como 'sin conversacion': los formularios HTML mandan
        cadena vacia cuando el campo se deja sin rellenar."""
        if isinstance(v, str) and not v.strip():
            return None
        return v


class AjustesOut(BaseModel):
    """Respuesta de ``GET /ajustes``: que puede tocar el cliente.

    Existe para que la interfaz no tenga que inventarse las opciones ni
    duplicar los limites del servidor: los pide y pinta lo que haya.
    """

    modelos: list[str] = Field(
        description="Modelos que acepta POST /preguntar, el primero es el de por defecto.",
        examples=[["gemini/gemini-flash-lite-latest"]],
    )
    max_fragmentos_defecto: int = Field(description="Valor que se usa si no se pide otro.")
    max_fragmentos_tope: int = Field(description="Maximo que acepta POST /preguntar.")
    max_indexaciones_en_vuelo: int = Field(
        description=(
            "Cuantas peticiones de indexacion acepta el servidor a la vez, "
            "contando la que corre y las que esperan turno. A partir de ahi "
            "responde 429 con Retry-After. La interfaz lo usa para no dejar "
            "adjuntar mas ficheros de los que caben."
        ),
        examples=[5],
    )


class IndexRequest(BaseModel):
    """Cuerpo de ``POST /indexar``: ingesta de un fichero local."""

    file_path: str = Field(
        min_length=1,
        description=(
            "Ruta del fichero a indexar, accesible desde el proceso del "
            "backend. Se guarda como 'origin' del documento y es unica: "
            "reindexar la misma ruta devuelve 409."
        ),
        examples=["/docs/manual.pdf"],
    )
    type: str = Field(
        min_length=1,
        description=(
            "Etiqueta de formato que se propaga al payload de cada fragmento "
            "en Qdrant. El backend no la valida contra una lista cerrada."
        ),
        examples=["pdf", "md", "docx", "txt"],
    )
    size: int | None = Field(
        default=None,
        ge=0,
        description="Tamaño en bytes, solo informativo. Puede omitirse.",
        examples=[20480],
    )
    name: str | None = Field(
        default=None,
        deprecated=True,
        description=(
            "IGNORADO. El nombre se deriva siempre de 'file_path' con "
            "os.path.basename(). Se mantiene por compatibilidad con clientes "
            "antiguos y se eliminara."
        ),
    )


class IndexUrlRequest(BaseModel):
    """Cuerpo de ``POST /indexar-url``: ingesta de una pagina web.

    Reutiliza el mismo flujo que ``/indexar`` forzando ``type="url"``.
    """

    url: Annotated[
        str,
        Field(
            pattern=r"^https?://",
            description=(
                "URL http(s) a indexar. Se normaliza (sin fragmento ni "
                "parametros de seguimiento) y esa es su identidad: volver a "
                "indexar la misma URL la actualiza."
            ),
            examples=["https://ejemplo.com/doc"],
        ),
    ]
    size: int | None = Field(
        default=None,
        ge=0,
        description="Tamaño en bytes, solo informativo. Puede omitirse.",
    )


# --------------------------------------------------------------------------
# Respuestas: documentos
# --------------------------------------------------------------------------

class DocumentoOut(BaseModel):
    """Un documento indexado.

    Vista publica de la tabla 'documents': se omiten a proposito 'hash_content'
    y 'user', que son de uso interno.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador interno del documento.")
    origin: OrigenPublico = Field(
        description="Ruta o URL de origen. Unica en toda la tabla.",
        examples=["/docs/manual.pdf"],
    )
    name: str = Field(
        description="Nombre del fichero, derivado de 'origin'. No es unico: "
                    "dos ficheros distintos pueden llamarse igual.",
        examples=["manual.pdf"],
    )
    type: str = Field(description="Etiqueta de formato.", examples=["pdf"])
    size: int | None = Field(description="Tamaño en bytes, si se informo.")
    created_at: datetime.datetime = Field(
        description="Fecha de alta, en ISO-8601."
    )
    state: EstadoDocumento = Field(description="Estado de la ingesta.")
    num_chunks: int = Field(
        description="Fragmentos generados. Es 0 mientras el estado no sea "
                    "'indexado'."
    )
    error_message: str | None = Field(
        description="Causa del fallo. Solo tiene valor si state == 'error'."
    )
    duplicado_de: int | None = Field(
        default=None,
        description="Si state == 'duplicado': id del documento que ya tenia "
                    "este mismo contenido.",
    )
    parecido_a: int | None = Field(
        default=None,
        description="Si state == 'pendiente-decision': id del documento "
                    "indexado con el que mas fragmentos comparte.",
    )
    pct_nuevo_en_antiguo: float | None = Field(
        default=None, ge=0, le=1,
        description="Proporcion (0 a 1) de los fragmentos de este documento "
                    "que ya estan en 'parecido_a'.",
    )
    pct_antiguo_en_nuevo: float | None = Field(
        default=None, ge=0, le=1,
        description="Proporcion (0 a 1) de los fragmentos de 'parecido_a' que "
                    "estan en este documento.",
    )
    alcance: Literal["una-pagina"] | None = Field(
        default=None,
        description="Documentos url: se leyo solo esa pagina, no las que enlaza. "
                    "null en ficheros.",
    )
    enlaces_no_seguidos: int | None = Field(
        default=None, ge=0,
        description="Documentos url: paginas distintas que enlaza su contenido y "
                    "que NO se han leido. null si no se sabe (no era HTML, o se "
                    "indexo antes de contarlos).",
    )
    sin_cambios: bool = Field(
        default=False,
        description="La ultima actualizacion de esta URL encontro el mismo "
                    "contenido y no se volvio a indexar.",
    )


class ListaDocumentosOut(BaseModel):
    """Respuesta de ``GET /documentos``.

    OJO: si no hay ningun documento el endpoint responde 404, no una lista
    vacia. El cliente debe tratar ese 404 como 'coleccion vacia'.
    """

    documentos: list[DocumentoOut]


class ContenidoDocumentoOut(BaseModel):
    """Respuesta de ``GET /documentos/{documento_id}/contenido``."""

    documento: DocumentoOut
    markdown: str = Field(
        description=(
            "Texto completo del documento tal como lo extrajo Docling, en "
            "Markdown. Es lo mismo que se trocea para el RAG, sin los huecos de "
            "los fragmentos. Cada pagina empieza con un comentario "
            "'<!-- pagina N -->', invisible al renderizar, para poder situarse "
            "por pagina; si no se pudieron numerar, no aparece ninguno. Viene "
            "de documentos de terceros: hay que sanearlo antes de pintarlo."
        ),
    )
    paginas: int = Field(
        ge=0,
        description="Paginas marcadas en el Markdown. 0 si no hay marcas.",
    )


class ResolverRequest(BaseModel):
    """Cuerpo de ``POST /documentos/{documento_id}/resolver``."""

    accion: Literal["reemplazar", "conservar", "descartar"] = Field(
        description=(
            "'reemplazar': se indexa este y, cuando ha quedado indexado, se "
            "borra el antiguo ('parecido_a'); si falla, el antiguo sigue. 'conservar': se indexa este y se quedan los dos. "
            "'descartar': se elimina este. Ninguna vuelve a convertir con "
            "Docling: se usa el documento que se guardo al dejarlo pendiente."
        ),
    )


class ResolucionOut(BaseModel):
    """Respuesta de ``POST /documentos/{documento_id}/resolver``."""

    id: int = Field(description="El documento que estaba pendiente.")
    accion: Literal["reemplazar", "conservar", "descartar"]
    status: Literal["en-cola", "descartado"] = Field(
        description="'en-cola' si se va a indexar (sondear GET /trabajos/{job_id}), "
                    "'descartado' si se ha eliminado."
    )
    job_id: str | None = Field(default=None, description="Solo si status == 'en-cola'.")
    reemplaza: int | None = Field(
        default=None,
        description="Con 'reemplazar': id del documento antiguo, que se borrara "
                    "cuando este quede indexado. Si la indexacion falla, no se borra.",
    )


class DocumentoEliminadoOut(BaseModel):
    """Respuesta de ``DELETE /documentos/{documento_id}``.

    Hay dos desenlaces con codigo 200 y hay que distinguirlos por 'status':
    'eliminado' (borrado de Qdrant y de la base de datos) y 'fallo en el
    borrado' (Qdrant no pudo borrar los vectores; la fila sigue existiendo).
    """

    status: Literal["eliminado", "fallo en el borrado"] = Field(
        description="Desenlace del borrado."
    )
    id: int = Field(description="Id del documento sobre el que se actuo.", examples=[3])
    documento: str = Field(
        description="Nombre del documento sobre el que se actuo.",
        examples=["manual.pdf"],
    )


class IndexacionOut(BaseModel):
    """Respuesta de ``POST /indexar`` y ``POST /indexar-url``."""

    status: Literal["indexado"] = Field(
        description="Solo se devuelve en caso de exito; los fallos son 409 o 500."
    )
    num_chunks: int = Field(
        ge=0,
        description="Fragmentos generados y almacenados en Qdrant.",
        examples=[2],
    )


class FicheroSubidoOut(IndexacionOut):
    """Respuesta de ``POST /indexar-fichero``.

    Ademas de lo que devuelve la indexacion normal, informa de donde quedo el
    fichero: esa ruta es el 'origin' del documento y la que habria que usar
    para reindexarlo o localizarlo.
    """

    ruta: str = Field(
        description="Ruta en el servidor donde se guardo el fichero.",
        examples=["/srv/agent4u/uploads/manual.pdf"],
    )


# --------------------------------------------------------------------------
# Respuestas: cola de trabajos
# --------------------------------------------------------------------------

class TrabajoEncoladoOut(BaseModel):
    """Respuesta de ``POST /indexar*`` tras la migracion a cola."""

    job_id: str = Field(
        description="Identificador del trabajo. Se usa para consultar su estado.",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    )
    status: Literal["en-cola"] = Field(
        description="Siempre 'en-cola' justo despues de encolar."
    )
    actualiza: int | None = Field(
        default=None,
        description="POST /indexar-url con una URL ya indexada: id del documento "
                    "que se actualiza. Si el contenido no ha cambiado no se toca "
                    "(el trabajo acaba con sin_cambios); si ha cambiado, la version "
                    "nueva lo sustituye cuando quede indexada.",
    )


class FicheroEncoladoOut(TrabajoEncoladoOut):
    """Respuesta de ``POST /indexar-fichero`` tras la migracion a cola."""

    ruta: str = Field(
        description="Ruta en el servidor donde se guardo el fichero.",
        examples=["/srv/agent4u/uploads/manual.pdf"],
    )


class TrabajoEstadoOut(BaseModel):
    """Respuesta de ``GET /trabajos/{job_id}``."""

    job_id: str = Field(description="Identificador del trabajo.")
    status: EstadoDocumento = Field(description="Estado actual.")
    origin: OrigenPublico = Field(description="Ruta o URL del documento.")
    name: str = Field(description="Nombre del documento.")
    num_chunks: int = Field(
        ge=0, default=0,
        description="Fragmentos generados. 0 si aun no ha terminado.",
    )
    error_message: str | None = Field(
        default=None,
        description="Mensaje de error, solo si status es 'error'.",
    )
    documento_id: int = Field(description="El documento de este trabajo.")
    relacionado: DocumentoCoincidenteOut | None = Field(
        default=None,
        description="Con status 'duplicado', el documento que ya tenia ese "
                    "contenido; con 'pendiente-decision', el indexado con el que "
                    "se parece. null en el resto, o si ya no existe.",
    )
    pct_nuevo_en_antiguo: float | None = Field(default=None, description="Solo con 'pendiente-decision'.")
    pct_antiguo_en_nuevo: float | None = Field(default=None, description="Solo con 'pendiente-decision'.")
    alcance: Literal["una-pagina"] | None = Field(
        default=None,
        description="Documentos url: se leyo solo esa pagina, no las que enlaza. "
                    "null en ficheros.",
    )
    enlaces_no_seguidos: int | None = Field(
        default=None, ge=0,
        description="Documentos url: paginas distintas que enlaza su contenido y "
                    "que NO se han leido. null si no se sabe (no era HTML, o se "
                    "indexo antes de contarlos).",
    )
    sin_cambios: bool = Field(
        default=False,
        description="La ultima actualizacion de esta URL encontro el mismo "
                    "contenido y no se volvio a indexar.",
    )


# --------------------------------------------------------------------------
# Respuestas: salud
# --------------------------------------------------------------------------

class SaludOut(BaseModel):
    """Respuesta de ``GET /health``.

    Solo dice que el proceso esta en pie y aceptando peticiones. No comprueba
    ninguna dependencia: para eso esta ``GET /health/qdrant``.
    """

    status: Literal["ok"]


class SaludQdrantOut(BaseModel):
    """Respuesta de ``GET /health/qdrant``.

    OJO: siempre responde 200, incluso cuando Qdrant esta caido. Hay que mirar
    el campo 'status', no el codigo HTTP, igual que en
    ``DELETE /documentos/{documento_id}``. El motivo es que un fallo de Qdrant no
    es un fallo de este endpoint: el backend ha respondido correctamente que su
    dependencia no esta disponible, y asi el cliente puede distinguir
    "backend caido" de "backend vivo con Qdrant caido".
    """

    status: Literal["ok", "error"] = Field(
        description="'ok' si Qdrant responde; 'error' si no."
    )
    coleccion: str = Field(
        description="Coleccion configurada en APP_QDRANT_COLLECTION.",
        examples=["Agent4U"],
    )
    existe: bool = Field(
        description="Si esa coleccion existe en Qdrant. False cuando status es 'error'."
    )
    detalle: str | None = Field(
        default=None,
        description="Causa del fallo. Solo tiene valor si status == 'error'.",
    )


# --------------------------------------------------------------------------
# Respuestas: conversaciones
# --------------------------------------------------------------------------

class FuenteOut(BaseModel):
    """Documento del que salio un fragmento usado para responder.

    Se construye en app/rag/streaming.py y viaja por dos caminos: en el evento
    SSE 'fuentes' durante la respuesta, y guardado en el mensaje del asistente.
    """

    model_config = ConfigDict(from_attributes=True)

    nombre: str = Field(
        description="Nombre del documento de origen.", examples=["cap.pdf"]
    )
    origen: str = Field(
        default="",
        description="Ruta o URL completa. Cadena vacia si no se registro.",
        examples=["/docs/cap.pdf"],
    )
    headings: list[str] = Field(
        default_factory=list,
        description="Titulos de seccion que contienen el fragmento.",
        examples=[["Teorema CAP"]],
    )
    paginas: list[int] = Field(
        default_factory=list,
        description="Paginas del documento en las que aparece el fragmento.",
        examples=[[7]],
    )
    texto: str = Field(
        default="",
        description="El fragmento recuperado, tal cual se indexo.",
        examples=["Un sistema distribuido no puede garantizar las tres a la vez."],
    )
    score: float | None = Field(
        default=None,
        description=(
            "Relevancia que le dio el reordenador. No esta acotada a 0..1 y "
            "puede ser negativa: solo sirve para comparar fragmentos entre si "
            "dentro de una misma respuesta. Null en los mensajes guardados "
            "antes de que se empezara a enviar."
        ),
        examples=[2.41],
    )
    subconsulta: str = Field(
        default="",
        description=(
            "La consulta derivada que encontro este fragmento, que con "
            "multiconsulta no es la que escribio el usuario. Cadena vacia si "
            "no se registro."
        ),
        examples=["garantias del teorema CAP"],
    )
    documento_id: int | None = Field(
        default=None,
        description=(
            "Id del documento en GET /documentos. Null en los mensajes "
            "guardados antes de que se registrara, y en los fragmentos "
            "indexados antes de que existiera el campo."
        ),
        examples=[3],
    )


class MensajeOut(BaseModel):
    """Un mensaje dentro de una conversacion."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Identificador interno del mensaje.")
    rol: Rol = Field(description="Quien escribio el mensaje.")
    contenido: str = Field(description="Texto del mensaje.")
    fuentes: list[FuenteOut] | None = Field(
        default=None,
        description=(
            "Documentos citados. Siempre null en los mensajes con rol 'user'; "
            "en los de rol 'assistant' contiene las fuentes recuperadas, que "
            "pueden ser una lista vacia si el buscador no encontro nada."
        ),
    )
    creado_en: datetime.datetime = Field(description="Fecha de alta, en ISO-8601.")


class ConversacionResumenOut(BaseModel):
    """Una conversacion sin sus mensajes. Es lo que devuelve
    ``GET /conversaciones``, ordenado por 'actualizada_en' descendente y
    limitado a las 20 mas recientes."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        description="Identificador aleatorio de 5 cifras, no enumerable.",
        examples=[12345],
    )
    titulo: str = Field(
        description="Se genera con los primeros 60 caracteres de la primera "
                    "pregunta del hilo.",
        examples=["¿Que dice el teorema CAP?"],
    )
    creada_en: datetime.datetime = Field(description="Fecha de alta, en ISO-8601.")
    actualizada_en: datetime.datetime = Field(
        description="Ultima modificacion, en ISO-8601. Es el criterio de orden "
                    "de GET /conversaciones."
    )


class ConversacionDetalleOut(ConversacionResumenOut):
    """Una conversacion con todos sus mensajes. Es lo que devuelve
    ``GET /conversaciones/{conversacion_id}``."""

    mensajes: list[MensajeOut] = Field(
        description="Mensajes del hilo, del mas antiguo al mas reciente."
    )


class RenombrarConversacionIn(BaseModel):
    """Cuerpo de ``PATCH /conversaciones/{conversacion_id}``."""

    titulo: str = Field(
        min_length=1,
        max_length=256,
        description=(
            "Titulo nuevo. Se recortan los espacios de los extremos y no puede "
            "quedar vacio. El limite de 256 es el de la columna."
        ),
        examples=["Notas sobre el teorema CAP"],
    )

    @field_validator("titulo")
    @classmethod
    def _sin_espacios_sobrantes(cls, valor: str) -> str:
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El titulo no puede estar vacio.")
        return limpio


class ConversacionEliminadaOut(BaseModel):
    """Respuesta de ``DELETE /conversaciones/{conversacion_id}``."""

    status: Literal["eliminada"]
    id: int = Field(description="Id de la conversacion borrada.", examples=[12345])

class EventoInicio(BaseModel):
    """Primer evento. Informa del hilo al que pertenece la respuesta; es la
    unica forma de conocer el id de una conversacion recien creada."""

    tipo: Literal["inicio"]
    conversacion_id: int = Field(examples=[12345])


class EventoPaso(BaseModel):
    """Un nodo del grafo acaba de terminar. Llega uno por nodo, entre 'inicio'
    y 'fuentes'; un mismo nodo puede repetirse (una rama de 'buscar' por
    subconsulta, o una vuelta mas si 'evaluar' decide reescribir). Lleva hechos
    y no frases: el texto que ve el usuario lo pone el cliente."""

    tipo: Literal["paso"]
    nodo: str = Field(description="Nombre del nodo.", examples=["buscar"])
    ms: int = Field(description="Milisegundos desde el paso anterior.", examples=[412])
    subconsultas: int | None = Field(
        default=None, description="Solo en 'multiconsulta': en cuantas se dividio la pregunta."
    )
    fragmentos: int | None = Field(
        default=None, description="Solo en 'buscar' y 'fusionar': fragmentos que salieron."
    )
    score: float | None = Field(
        default=None, description="Solo en 'evaluar': la mejor puntuacion del reordenador."
    )
    pobre: bool | None = Field(
        default=None, description="Solo en 'evaluar': si el contexto se considero insuficiente."
    )
    intento: int | None = Field(
        default=None, description="Solo en 'reescribir': numero de reintento."
    )


class EventoFuentes(BaseModel):
    """Documentos recuperados, enviados antes de generar el texto para poder
    pintarlos mientras se escribe la respuesta. Puede venir vacio."""

    tipo: Literal["fuentes"]
    fuentes: list[FuenteOut]


class EventoTexto(BaseModel):
    """Un trozo de la respuesta. Hay que CONCATENARLOS en orden: cada uno es un
    incremento, no la respuesta completa."""

    tipo: Literal["texto"]
    texto: str = Field(examples=["Hola "])


class EventoError(BaseModel):
    """El modelo fallo a mitad de la generacion. El stream se corta aqui y el
    texto parcial no se persiste. Llega con codigo HTTP 200: un stream que
    empezo bien no puede cambiar su codigo de estado a posteriori."""

    tipo: Literal["error"]
    mensaje: str = Field(description="Causa del fallo.")


class EventoFin(BaseModel):
    """Ultimo evento en caso de exito. La respuesta completa ya esta guardada
    en la conversacion."""

    tipo: Literal["fin"]


EventoSSE = Annotated[
    EventoInicio | EventoPaso | EventoFuentes | EventoTexto | EventoError | EventoFin,
    Field(discriminator="tipo"),
]


class EventoStream(RootModel[EventoSSE]):
    """Un evento cualquiera del stream, discriminado por el campo 'tipo'."""


# --------------------------------------------------------------------------
# Estadisticas
# --------------------------------------------------------------------------

TipoDocumento = Literal["fichero", "url"]


class VentanaOut(BaseModel):
    dias: int | None = Field(description="Dias hacia atras que cubre el uso; null = todo el historial.")
    desde: datetime.datetime | None = Field(description="Inicio de la ventana; null = sin limite.")
    hasta: datetime.datetime


class PorEstadoOut(BaseModel):
    estado: str
    total: int


class PorTipoOut(BaseModel):
    tipo: TipoDocumento
    total: int = Field(description="Documentos de este tipo, en cualquier estado.")
    indexados: int


class DocumentoIndexadoOut(BaseModel):
    id: int
    nombre: str
    tipo: TipoDocumento
    fragmentos: int
    indexado_en: datetime.datetime | None = Field(description="La primera vez que quedo indexado.")


class EstadisticasDocumentosOut(BaseModel):
    total: int = Field(description="Documentos en cualquier estado.")
    por_estado: list[PorEstadoOut]
    por_tipo: list[PorTipoOut]
    indexados: int
    fragmentos: int = Field(description="Fragmentos de los documentos indexados.")
    primero_indexado: datetime.datetime | None
    ultimo_indexado: datetime.datetime | None
    lista: list[DocumentoIndexadoOut] = Field(description="Los indexados, del mas reciente al mas antiguo.")


class UsoDocumentoOut(BaseModel):
    documento_id: int | None = Field(description="null si el documento se borro: queda su nombre.")
    nombre: str
    existe: bool = Field(description="False si el documento ya no existe.")
    veces: int = Field(description="Respuestas en las que llego al modelo algun fragmento suyo.")
    fragmentos: int = Field(description="Fragmentos suyos entregados al modelo, en total.")
    ultima_vez: datetime.datetime
    score_medio: float | None = Field(description="Media del score del cross-encoder de esos fragmentos.")


class EstadisticasUsoOut(BaseModel):
    documentos_recuperados: int = Field(description="Documentos distintos que llegaron al modelo en la ventana.")
    mas_recuperados: list[UsoDocumentoOut]
    menos_recuperados: list[UsoDocumentoOut] = Field(
        description="Los menos usados de los que siguen indexados, sin repetir los de mas_recuperados.")


class PreguntaPobreOut(BaseModel):
    fecha: datetime.datetime
    pregunta: str | None = Field(
        description="Lo que escribio el usuario. null en consultas antiguas que no se pudieron emparejar.")
    reescrituras: int
    conversacion_id: int | None = Field(description="null si la conversacion ya no existe.")


class EstadisticasConsultasOut(BaseModel):
    total: int
    contexto_pobre: int = Field(description="El grafo concluyo que el contexto no bastaba.")
    con_reescritura: int = Field(description="Necesitaron al menos una reescritura de la consulta.")
    registro_desde: datetime.datetime | None = Field(
        description="La primera consulta registrada, sin ventana. Antes no hay datos de uso.")
    pobres_recientes: list[PreguntaPobreOut] = Field(
        description="Las ultimas preguntas de la ventana que acabaron con contexto pobre (hasta `limite`).")


class EstadisticasOut(BaseModel):
    """Respuesta de ``GET /estadisticas``. Se mide lo que se entrega al modelo
    (los fragmentos tras fusionar y recortar), no lo que el modelo cita."""

    ventana: VentanaOut
    documentos: EstadisticasDocumentosOut
    uso: EstadisticasUsoOut
    nunca_recuperados: list[DocumentoIndexadoOut] = Field(
        description="Indexados que no llegaron al modelo ninguna vez en la ventana.")
    consultas: EstadisticasConsultasOut
