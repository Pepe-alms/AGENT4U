"""Cliente del microservicio extractor-web.

El worker le pide una pagina y recibe su contenido principal en Markdown, que
despues se convierte con Docling para pasar por el camino unico de indexacion
(troceado, contenido guardado, huellas y deduplicacion) como cualquier fichero.
"""

from dataclasses import dataclass
from io import BytesIO

import httpx

from app.core.config import get_settings


@dataclass(frozen=True)
class PaginaWeb:
    url_final: str
    titulo: str
    markdown: str
    enlaces_no_seguidos: int


class NoEsHtml(Exception):
    """La URL no es una pagina HTML (un PDF, un DOCX): se trata por el camino
    de siempre, convirtiendola con Docling."""

    def __init__(self, url_final: str, content_type: str):
        self.url_final = url_final
        self.content_type = content_type
        super().__init__(f"La URL no es HTML sino '{content_type}'.")


class FalloExtractor(Exception):
    """El extractor no pudo leer la pagina, o no responde. El mensaje es para
    el usuario: acaba en el error del documento."""


async def extraer_pagina(url: str, transporte: httpx.AsyncBaseTransport | None = None) -> PaginaWeb:
    ajustes = get_settings()
    try:
        async with httpx.AsyncClient(
            base_url=ajustes.extractor_url, timeout=ajustes.extractor_tiempo_s, transport=transporte,
        ) as cliente:
            respuesta = await cliente.post("/extraer", json={"url": url})
    except httpx.TimeoutException as e:
        raise FalloExtractor(
            f"El extractor de paginas web no respondio en {ajustes.extractor_tiempo_s:g} segundos."
        ) from e
    except httpx.HTTPError as e:
        raise FalloExtractor(
            f"No se pudo contactar con el extractor de paginas web ({ajustes.extractor_url}). "
            "¿Esta arrancado?"
        ) from e

    try:
        cuerpo = respuesta.json()
    except ValueError:
        cuerpo = {}
    if respuesta.status_code == 200:
        return PaginaWeb(
            url_final=cuerpo["url_final"],
            titulo=cuerpo["titulo"],
            markdown=cuerpo["markdown"],
            enlaces_no_seguidos=cuerpo["enlaces_no_seguidos"],
        )
    if cuerpo.get("codigo") == "no-es-html":
        raise NoEsHtml(cuerpo.get("url_final", url), cuerpo.get("content_type", ""))
    # El detalle del extractor ya esta escrito para el usuario ("La pagina
    # respondio con un error 404", "...necesitar JavaScript...").
    raise FalloExtractor(cuerpo.get("detalle") or f"El extractor fallo con el codigo {respuesta.status_code}.")


def convertir_markdown(converter, markdown: str, nombre: str):
    """El Markdown de una pagina como DoclingDocument, para el camino unico."""
    from docling.datamodel.base_models import DocumentStream

    # El nombre solo le sirve a Docling para reconocer el formato por la
    # extension: sin barras, que un titulo como "Real Decreto 806/2026" lleva.
    seguro = nombre.replace("/", "-").replace("\\", "-")[:100] or "pagina"
    flujo = DocumentStream(name=f"{seguro}.md", stream=BytesIO(markdown.encode("utf-8")))
    return converter.convert(flujo).document
