import enum

import strawberry


@strawberry.type
class Ajustes:
    modelos: list[str]
    max_fragmentos_defecto: int
    max_fragmentos_tope: int
    max_indexaciones_en_vuelo: int


@strawberry.type
class Documento:
    id: int
    origin: str
    name: str
    type: str
    size: int | None
    created_at: str
    state: str
    num_chunks: int
    error_message: str | None
    # Deduplicacion. 'duplicado': duplicado_de es el original (mismo contenido).
    # 'pendiente-decision': parecido_a es el indexado con el que se parece, y
    # los dos porcentajes (0 a 1) cuanto se solapan en cada sentido.
    duplicado_de: int | None = None
    parecido_a: int | None = None
    pct_nuevo_en_antiguo: float | None = None
    pct_antiguo_en_nuevo: float | None = None
    # Documentos url: se leyo solo esa pagina ('una-pagina'), y cuantas paginas
    # distintas enlaza su contenido sin haberlas leido (null si no se sabe).
    alcance: str | None = None
    enlaces_no_seguidos: int | None = None
    # La ultima actualizacion de la URL encontro el mismo contenido.
    sin_cambios: bool = False


@strawberry.type
class ContenidoDocumento:
    documento: Documento
    # Viene de documentos de terceros: el cliente tiene que sanearlo.
    markdown: str
    paginas: int


@strawberry.type
class DocumentoRelacionado:
    id: int
    name: str
    state: str


@strawberry.type
class Trabajo:
    job_id: str
    status: str
    origin: str
    name: str
    num_chunks: int
    error_message: str | None
    documento_id: int | None = None
    # 'duplicado': el original. 'pendiente-decision': el parecido.
    relacionado: DocumentoRelacionado | None = None
    pct_nuevo_en_antiguo: float | None = None
    pct_antiguo_en_nuevo: float | None = None
    # Documentos url: se leyo solo esa pagina ('una-pagina'), y cuantas paginas
    # distintas enlaza su contenido sin haberlas leido (null si no se sabe).
    alcance: str | None = None
    enlaces_no_seguidos: int | None = None
    # La ultima actualizacion de la URL encontro el mismo contenido.
    sin_cambios: bool = False


@strawberry.type
class Fuente:
    nombre: str
    origen: str
    headings: list[str]
    paginas: list[int]
    texto: str
    score: float | None
    subconsulta: str
    # Null en los mensajes guardados antes de que el backend lo enviara.
    documento_id: int | None = None


@strawberry.type
class Mensaje:
    id: int
    rol: str
    contenido: str
    fuentes: list[Fuente] | None
    creado_en: str


@strawberry.type
class ConversacionResumen:
    id: int
    titulo: str
    creada_en: str
    actualizada_en: str


@strawberry.type
class ConversacionDetalle:
    id: int
    titulo: str
    creada_en: str
    actualizada_en: str
    mensajes: list[Mensaje]


@strawberry.type
class SaludQdrant:
    status: str
    coleccion: str
    existe: bool
    detalle: str | None


@strawberry.type
class Salud:
    backend: str
    qdrant: SaludQdrant


@strawberry.enum
class AccionResolver(enum.Enum):
    reemplazar = "reemplazar"
    conservar = "conservar"
    descartar = "descartar"


@strawberry.type
class Resolucion:
    id: int
    accion: str
    # 'en-cola' (sondear trabajo(job_id)) o 'descartado'.
    status: str
    job_id: str | None = None
    # Con 'reemplazar': el antiguo, que se borra cuando este quede indexado.
    reemplaza: int | None = None


@strawberry.type
class TrabajoEncolado:
    job_id: str
    status: str
    # indexar_url con una URL ya indexada: el documento que se actualiza.
    actualiza: int | None = None


@strawberry.type
class DocumentoEliminado:
    status: str
    id: int
    documento: str


@strawberry.type
class ConversacionEliminada:
    status: str
    id: int


# ── estadisticas ─────────────────────────────────────────────────────
# Lo que mide GET /estadisticas: lo que se entrega al modelo (los fragmentos
# tras fusionar y recortar), no lo que el modelo acaba citando.


@strawberry.type
class Ventana:
    # null = todo el historial.
    dias: int | None
    desde: str | None
    hasta: str


@strawberry.type
class PorEstado:
    estado: str
    total: int


@strawberry.type
class PorTipo:
    # 'fichero' o 'url'.
    tipo: str
    total: int
    indexados: int


@strawberry.type
class DocumentoIndexado:
    id: int
    nombre: str
    tipo: str
    fragmentos: int
    # La primera vez que quedo indexado.
    indexado_en: str | None


@strawberry.type
class EstadisticasDocumentos:
    total: int
    por_estado: list[PorEstado]
    por_tipo: list[PorTipo]
    indexados: int
    fragmentos: int
    primero_indexado: str | None
    ultimo_indexado: str | None
    lista: list[DocumentoIndexado]


@strawberry.type
class UsoDocumento:
    # null si el documento se borro: queda el nombre que tenia.
    documento_id: int | None
    nombre: str
    existe: bool
    # Respuestas en las que llego al modelo algun fragmento suyo.
    veces: int
    fragmentos: int
    ultima_vez: str
    score_medio: float | None


@strawberry.type
class EstadisticasUso:
    documentos_recuperados: int
    mas_recuperados: list[UsoDocumento]
    menos_recuperados: list[UsoDocumento]


@strawberry.type
class PreguntaPobre:
    fecha: str
    # Lo que escribio el usuario. null en consultas antiguas sin emparejar.
    pregunta: str | None
    reescrituras: int
    # null si la conversacion ya no existe.
    conversacion_id: int | None


@strawberry.type
class EstadisticasConsultas:
    total: int
    contexto_pobre: int
    con_reescritura: int
    # La primera consulta registrada: antes no hay datos de uso.
    registro_desde: str | None
    # Las ultimas de la ventana que acabaron con contexto pobre.
    pobres_recientes: list[PreguntaPobre]


@strawberry.type
class Estadisticas:
    ventana: Ventana
    documentos: EstadisticasDocumentos
    uso: EstadisticasUso
    nunca_recuperados: list[DocumentoIndexado]
    consultas: EstadisticasConsultas
