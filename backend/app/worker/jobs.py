"""Funcion que ejecuta el worker de ARQ para indexar un documento.

El endpoint ya creo la fila en la BD (state="en-cola") y encolo el trabajo.
El worker lo recoge y lo indexa con `app.services.indexacion`, que marca
"indexando" y despues el resultado final ("indexado" o "error").

Es async porque ARQ la llama desde su event loop, pero el trabajo pesado
(Docling + embedders) es sincrono y corre en un hilo via `asyncio.to_thread`.
"""

from __future__ import annotations

import asyncio
import logging

from app.db.crud import document as document_crud
from app.db.models.document import Document
from app.db.session import SessionLocal
from app.services import contenidos, document_service
from app.services.huellas import hash_texto_normalizado
from app.services.indexacion import indexar_documento
from app.services.paginas_web import FalloExtractor, leer_url
from app.services.urls import MARCA_VERSION, url_de_origen

logger = logging.getLogger(__name__)


async def indexar_job(
    ctx: dict,
    job_id: str,
    file_path: str,
    type: str,
    size: int | None,
    resolucion: bool = False,
    reemplaza: int | None = None,
) -> None:
    # `type` y `size` ya no se usan (el tipo sale de la fila, que el endpoint
    # creo con el mismo valor), pero siguen en la firma: ARQ llama al job con
    # los argumentos con que se encolo, y puede haber trabajos en cola.
    # `resolucion` y `reemplaza` tienen valor por defecto por lo mismo: los
    # encolados antes de que existieran no los traen.
    with SessionLocal() as sesion:
        doc = document_crud.obtener_por_job_id(sesion, job_id)
        if doc is None:
            return
        doc_id = doc.id
        es_url = doc.type == "url"

    documento = None
    # Una URL nunca llega a Docling como URL: la descarga el extractor.
    origen = url_de_origen(file_path) if es_url else file_path
    if es_url and not resolucion:
        leida = await _leer_url(doc_id, origen, job_id, reemplaza, ctx)
        if leida is _TERMINADO:
            return
        documento, origen = leida

    await asyncio.to_thread(
        indexar_documento,
        doc_id,
        file_path=origen,
        converter=ctx["converter"],
        chunker=ctx["chunker"],
        dense_embedder=ctx["dense_embedder"],
        sparse_embedder=ctx["sparse_embedder"],
        qdrant=ctx["qdrant"],
        # El usuario ya decidio indexarlo: desde el DoclingDocument que se
        # guardo al dejarlo pendiente, y sin volver a preguntar.
        desde_json=resolucion,
        comprobar_duplicados=not resolucion,
        documento=documento,
        # Una version nueva no se compara con la que va a sustituir.
        excluir=reemplaza,
    )

    # 'Reemplazar': el antiguo se borra solo ahora, y solo si el nuevo ha
    # quedado indexado. Si la indexacion fallo, la excepcion ya ha salido de
    # aqui; si el nuevo acabo duplicado o pendiente de decision, tampoco se
    # borra: en los dos casos el antiguo sigue intacto.
    if reemplaza is not None and _quedo_indexado(doc_id):
        await asyncio.to_thread(_borrar_reemplazado, reemplaza, ctx["qdrant"])
        await asyncio.to_thread(_quitar_marca_de_version, doc_id)


# Lo que devuelve _leer_url cuando el trabajo ya ha terminado (error o sin
# cambios) y no hay nada que indexar.
_TERMINADO = object()


async def _leer_url(doc_id: int, url: str, job_id: str, reemplaza: int | None, ctx: dict):
    """Pide la URL al extractor, la convierte y deja el documento listo.

    Una pagina HTML llega como su contenido principal en Markdown; un
    documento (un PDF, un DOCX), como sus bytes, que se convierten como un
    fichero subido. Devuelve (DoclingDocument, url_final), o _TERMINADO si ya
    no hay nada que hacer: el extractor fallo (el documento queda en error) o
    es una actualizacion y el contenido no ha cambiado.
    """
    try:
        leida = await leer_url(url, ctx["converter"])
    except FalloExtractor as e:
        _marcar_error(doc_id, str(e))
        return _TERMINADO
    except Exception as e:
        # Un PDF que Docling no puede abrir, por ejemplo. Como en
        # indexar_documento: queda en error y la excepcion sigue su camino.
        _marcar_error(doc_id, f"No se pudo convertir el documento: {e}")
        raise

    if reemplaza is not None and await asyncio.to_thread(_sin_cambios, doc_id, reemplaza, job_id, leida.documento):
        return _TERMINADO

    # El nombre de una pagina es su titulo, no el final de la URL. Un
    # documento no trae titulo y se queda con el que tenia.
    _anotar_alcance(doc_id, enlaces_no_seguidos=leida.enlaces_no_seguidos, nombre=leida.titulo)
    return leida.documento, leida.url_final


def _marcar_error(doc_id: int, mensaje: str) -> None:
    with SessionLocal() as sesion:
        doc = sesion.get(Document, doc_id)
        if doc is not None:
            document_crud.marcar_error(sesion, doc, mensaje)


def _anotar_alcance(doc_id: int, *, enlaces_no_seguidos: int | None, nombre: str | None = None) -> None:
    with SessionLocal() as sesion:
        doc = sesion.get(Document, doc_id)
        if doc is None:
            return
        doc.alcance = "una-pagina"
        doc.enlaces_no_seguidos = enlaces_no_seguidos
        if nombre:
            doc.name = nombre[:512]
        sesion.commit()


def _sin_cambios(nuevo_id: int, antiguo_id: int, job_id: str, documento) -> bool:
    """Si la version nueva de una URL tiene el mismo texto que la indexada.

    Entonces no se hace nada: se borra la fila de la version nueva y el
    trabajo pasa a apuntar a la antigua, marcada como sin cambios. Quien
    sondee el trabajo vera el documento de siempre, indexado y "sin cambios".
    """
    with SessionLocal() as sesion:
        antiguo = sesion.get(Document, antiguo_id)
        if antiguo is None or antiguo.hash_texto_normalizado != hash_texto_normalizado(documento):
            return False
        nuevo = sesion.get(Document, nuevo_id)
        if nuevo is not None:
            sesion.delete(nuevo)
        antiguo.job_id = job_id
        antiguo.sin_cambios = True
        sesion.commit()
    contenidos.descartar(nuevo_id)
    return True


def _quedo_indexado(doc_id: int) -> bool:
    with SessionLocal() as sesion:
        doc = sesion.get(Document, doc_id)
        return doc is not None and doc.state == "indexado"


def _quitar_marca_de_version(doc_id: int) -> None:
    """Con la version anterior ya borrada, la nueva recupera la URL limpia
    como origin. Si la anterior no se pudo borrar, se queda la marca: el
    origin es unico."""
    with SessionLocal() as sesion:
        doc = sesion.get(Document, doc_id)
        if doc is None or MARCA_VERSION not in doc.origin:
            return
        limpia = url_de_origen(doc.origin)
        if sesion.query(Document).filter(Document.origin == limpia).first() is None:
            doc.origin = limpia
            sesion.commit()


def _borrar_reemplazado(antiguo: int, qdrant) -> None:
    with SessionLocal() as sesion:
        if document_service.eliminar_documento(sesion, qdrant, antiguo) is None:
            # Qdrant no pudo borrar sus vectores: se quedan los dos, que es
            # mejor que perder alguno. Se puede borrar a mano despues.
            logger.warning("No se pudo borrar el documento %s al reemplazarlo", antiguo)
