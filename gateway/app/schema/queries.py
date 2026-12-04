import strawberry
from strawberry.types import Info

from app.clients.port import BackendHttpError
from app.schema.errores import error_backend
from app.schema.types import (
    Ajustes,
    ContenidoDocumento,
    ConversacionDetalle,
    ConversacionResumen,
    Documento,
    DocumentoIndexado,
    DocumentoRelacionado,
    Estadisticas,
    EstadisticasConsultas,
    EstadisticasDocumentos,
    EstadisticasUso,
    Fuente,
    Mensaje,
    PorEstado,
    PorTipo,
    PreguntaPobre,
    Salud,
    SaludQdrant,
    Trabajo,
    UsoDocumento,
    Ventana,
)


def _mensaje_desde_dict(m: dict) -> Mensaje:
    fuentes = m["fuentes"]
    return Mensaje(
        id=m["id"],
        rol=m["rol"],
        contenido=m["contenido"],
        fuentes=[Fuente(**f) for f in fuentes] if fuentes is not None else None,
        creado_en=m["creado_en"],
    )


def _estadisticas_desde_dict(e: dict) -> Estadisticas:
    d, u = e["documentos"], e["uso"]
    return Estadisticas(
        ventana=Ventana(**e["ventana"]),
        documentos=EstadisticasDocumentos(**{
            **d,
            "por_estado": [PorEstado(**x) for x in d["por_estado"]],
            "por_tipo": [PorTipo(**x) for x in d["por_tipo"]],
            "lista": [DocumentoIndexado(**x) for x in d["lista"]],
        }),
        uso=EstadisticasUso(
            documentos_recuperados=u["documentos_recuperados"],
            mas_recuperados=[UsoDocumento(**x) for x in u["mas_recuperados"]],
            menos_recuperados=[UsoDocumento(**x) for x in u["menos_recuperados"]],
        ),
        nunca_recuperados=[DocumentoIndexado(**x) for x in e["nunca_recuperados"]],
        consultas=EstadisticasConsultas(**{
            **e["consultas"],
            "pobres_recientes": [PreguntaPobre(**p) for p in e["consultas"]["pobres_recientes"]],
        }),
    )


@strawberry.type
class Query:
    @strawberry.field
    async def ajustes(self, info: Info) -> Ajustes:
        client = info.context["client"]
        data = await client.obtener_ajustes()
        return Ajustes(**data)

    @strawberry.field
    async def documentos(self, info: Info) -> list[Documento]:
        client = info.context["client"]
        data = await client.obtener_documentos()
        return [Documento(**d) for d in data]

    @strawberry.field
    async def contenido_documento(self, info: Info, id: int) -> ContenidoDocumento | None:
        """Null si el documento no existe; error con status 409 si existe pero
        no tiene contenido guardado."""
        client = info.context["client"]
        try:
            data = await client.obtener_contenido_documento(id)
        except BackendHttpError as e:
            raise error_backend(e)
        if data is None:
            return None
        return ContenidoDocumento(
            documento=Documento(**data["documento"]),
            markdown=data["markdown"],
            paginas=data["paginas"],
        )

    @strawberry.field
    async def trabajo(self, info: Info, job_id: str) -> Trabajo | None:
        client = info.context["client"]
        data = await client.obtener_trabajo(job_id)
        if data is None:
            return None
        relacionado = data.get("relacionado")
        return Trabajo(**{
            **data,
            "relacionado": DocumentoRelacionado(**relacionado) if relacionado else None,
        })

    @strawberry.field
    async def conversaciones(self, info: Info) -> list[ConversacionResumen]:
        client = info.context["client"]
        data = await client.obtener_conversaciones()
        return [ConversacionResumen(**c) for c in data]

    @strawberry.field
    async def conversacion(self, info: Info, id: int) -> ConversacionDetalle | None:
        client = info.context["client"]
        data = await client.obtener_conversacion(id)
        if data is None:
            return None
        return ConversacionDetalle(
            id=data["id"],
            titulo=data["titulo"],
            creada_en=data["creada_en"],
            actualizada_en=data["actualizada_en"],
            mensajes=[_mensaje_desde_dict(m) for m in data["mensajes"]],
        )

    @strawberry.field
    async def estadisticas(self, info: Info, dias: int | None = None, limite: int = 10) -> Estadisticas:
        """Que hay indexado y que usa el RAG. `dias` limita el uso a los
        ultimos N dias (null = todo); lo indexado es siempre lo de ahora."""
        client = info.context["client"]
        try:
            data = await client.obtener_estadisticas(dias, limite)
        except BackendHttpError as e:
            raise error_backend(e)
        return _estadisticas_desde_dict(data)

    @strawberry.field
    async def salud(self, info: Info) -> Salud:
        client = info.context["client"]
        backend_data = await client.salud()
        qdrant_data = await client.salud_qdrant()
        return Salud(backend=backend_data["status"], qdrant=SaludQdrant(**qdrant_data))
