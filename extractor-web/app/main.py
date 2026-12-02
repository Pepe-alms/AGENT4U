"""extractor-web: lee UNA pagina web y devuelve su contenido principal.

Lo llama el worker del backend al indexar documentos de tipo url. No sigue
enlaces, no rastrea el sitio y no ejecuta JavaScript. Si la URL es un documento
(un PDF, un DOCX) lo entrega tal cual, para que el backend lo convierta como un
fichero subido: asi ninguna descarga de una URL del usuario sale de un
contenedor con acceso a la red interna.
"""

import datetime
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.config import get_settings
from app.descarga import descargar
from app.errores import ErrorExtraccion
from app.extraccion import extraer

app = FastAPI(title="Agent4U extractor-web")


class PeticionExtraer(BaseModel):
    url: str = Field(min_length=1, max_length=4096, examples=["https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-20742"])


class PaginaExtraida(BaseModel):
    tipo: Literal["html"] = "html"
    url_pedida: str
    url_final: str = Field(description="La URL de la que salio el contenido, tras las redirecciones.")
    titulo: str
    markdown: str = Field(description="Contenido principal: titulos, listas, tablas y enlaces.")
    extraido_en: datetime.datetime
    enlaces_no_seguidos: int = Field(description="Paginas distintas enlazadas desde el contenido que NO se han leido.")
    redirecciones: int
    bytes: int


class ErrorOut(BaseModel):
    codigo: str
    detalle: str


@app.exception_handler(ErrorExtraccion)
async def _error(_request, e: ErrorExtraccion) -> JSONResponse:
    return JSONResponse(status_code=e.estado, content={"codigo": e.codigo, "detalle": e.detalle, **e.extra})


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post(
    "/extraer",
    response_model=PaginaExtraida,
    responses={
        200: {
            "description": (
                "Una pagina HTML: JSON con su contenido principal. Un documento (PDF, DOCX, PPTX, Markdown): "
                "sus bytes tal cual, con su Content-Type y las cabeceras X-Extractor-Tipo: fichero, "
                "X-Extension, X-Url-Final y X-Redirecciones."
            ),
            "content": {"application/pdf": {}, "application/octet-stream": {}},
        },
        400: {"model": ErrorOut, "description": "url-invalida: no es http/https o esta mal formada."},
        403: {"model": ErrorOut, "description": "destino-prohibido: apunta (o redirige) a una IP interna o reservada."},
        413: {"model": ErrorOut, "description": "demasiado-grande: supera EXTRACTOR_MAX_BYTES (o _FICHERO)."},
        415: {"model": ErrorOut, "description": "tipo-no-soportado: ni HTML ni un documento; trae content_type."},
        422: {"model": ErrorOut, "description": "sin-contenido: vacia o depende de JavaScript."},
        502: {"model": ErrorOut, "description": "error-origen (con estado_origen) o demasiadas-redirecciones."},
        504: {"model": ErrorOut, "description": "tiempo-agotado: supera EXTRACTOR_TIEMPO_S (o _FICHERO_S)."},
    },
)
async def extraer_pagina(peticion: PeticionExtraer) -> PaginaExtraida | Response:
    ajustes = get_settings()
    descarga = await descargar(peticion.url, ajustes)
    if descarga.extension is not None:
        return Response(
            content=descarga.contenido,
            media_type=descarga.tipo,
            headers={
                "X-Extractor-Tipo": "fichero",
                "X-Extension": descarga.extension,
                # Las cabeceras son ASCII: la URL va con sus caracteres escapados.
                "X-Url-Final": quote(descarga.url_final, safe=":/?#[]@!$&'()*+,;=%~"),
                "X-Redirecciones": str(descarga.redirecciones),
            },
        )
    # trafilatura es sincrono y con paginas grandes tarda: fuera del event loop.
    resultado = await run_in_threadpool(
        extraer, descarga.contenido, descarga.url_final, ajustes.min_caracteres, descarga.charset,
    )
    return PaginaExtraida(
        url_pedida=peticion.url,
        url_final=descarga.url_final,
        titulo=resultado.titulo,
        markdown=resultado.markdown,
        extraido_en=datetime.datetime.now(datetime.UTC),
        enlaces_no_seguidos=resultado.enlaces_no_seguidos,
        redirecciones=descarga.redirecciones,
        bytes=len(descarga.contenido),
    )
