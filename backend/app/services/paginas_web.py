"""Cliente del microservicio extractor-web, y la lectura de una URL.

El backend nunca descarga una URL del usuario: se la pide al extractor, que
vive aislado de la red interna. Recibe el contenido principal de una pagina en
Markdown, o los bytes de un documento (un PDF, un DOCX). Los dos se convierten
con Docling para pasar por el camino unico de indexacion (troceado, contenido
guardado, huellas y deduplicacion) como cualquier fichero.

`leer_url` es la entrada comun del worker y de los scripts de mantenimiento.
"""

import asyncio
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote

import httpx

from app.core.config import get_settings
from app.services.urls import url_de_origen


@dataclass(frozen=True)
class PaginaWeb:
    url_final: str
    titulo: str
    markdown: str
    enlaces_no_seguidos: int


@dataclass(frozen=True)
class FicheroWeb:
    """Una URL que es un documento: sus bytes, tal cual los bajo el extractor."""

    url_final: str
    extension: str
    contenido: bytes


@dataclass(frozen=True)
class UrlLeida:
    """Lo que hace falta para indexar una URL."""

    documento: object  # DoclingDocument
    url_final: str
    # Solo las paginas HTML: un documento no trae titulo ni enlaces contados.
    titulo: str | None
    enlaces_no_seguidos: int | None


class FalloExtractor(Exception):
    """El extractor no pudo leer la URL, o no responde. El mensaje es para el
    usuario: acaba en el error del documento."""


async def extraer_pagina(url: str, transporte: httpx.AsyncBaseTransport | None = None) -> PaginaWeb | FicheroWeb:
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

    if respuesta.status_code == 200 and respuesta.headers.get("x-extractor-tipo") == "fichero":
        return FicheroWeb(
            url_final=unquote(respuesta.headers.get("x-url-final", url)),
            extension=respuesta.headers["x-extension"],
            contenido=respuesta.content,
        )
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


def convertir_fichero(converter, fichero: FicheroWeb):
    """Los bytes de un documento, guardados en un temporal con su extension y
    convertidos como un fichero subido. El temporal se borra al terminar."""
    with tempfile.TemporaryDirectory(prefix="agent4u-url-") as carpeta:
        ruta = Path(carpeta) / f"documento.{fichero.extension}"
        ruta.write_bytes(fichero.contenido)
        return converter.convert(ruta).document


async def leer_url(url: str, converter) -> UrlLeida:
    """Pide la URL al extractor y la convierte con Docling. La conversion,
    sincrona y lenta con un PDF, va en un hilo. Lanza FalloExtractor si el
    extractor no pudo leerla."""
    leido = await extraer_pagina(url)
    if isinstance(leido, FicheroWeb):
        documento = await asyncio.to_thread(convertir_fichero, converter, leido)
        return UrlLeida(documento, leido.url_final, titulo=None, enlaces_no_seguidos=None)
    documento = await asyncio.to_thread(convertir_markdown, converter, leido.markdown, leido.titulo)
    return UrlLeida(documento, leido.url_final, titulo=leido.titulo, enlaces_no_seguidos=leido.enlaces_no_seguidos)


def documento_de_url(origen: str, converter):
    """El DoclingDocument de un documento url, para los scripts, que no son
    asincronos. Acepta el origin tal cual, con o sin marca de version."""
    return asyncio.run(leer_url(url_de_origen(origen), converter)).documento


def es_url(ruta: str) -> bool:
    return ruta.startswith(("http://", "https://"))
