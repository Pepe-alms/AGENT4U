"""Registra que fragmentos se entregaron al modelo en cada respuesta.

Lo llama query_service cuando el stream ya ha terminado, en un hilo aparte y
con su propia sesion: la de la peticion ya esta cerrada para entonces (ver el
docstring de query_service.responder), y una escritura que espere al cerrojo
de SQLite (el worker indexando) no debe retrasar ni un token. Si falla, se
anota en el log y nada mas: la respuesta ya llego al usuario.
"""

import logging
import threading
from collections.abc import Callable

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.models.document import Document
from app.db.models.registro import Consulta, Recuperacion
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


def registrar_respuesta(conversacion_id: int | None, pregunta: str | None, chunks: list[dict],
                        contexto_pobre: bool, reescrituras: int) -> None:
    """Una fila por consulta y una por fragmento entregado, en orden.

    `chunks` son los que recibio el modelo: los que deja nodo_fusionar, que ya
    descarto los de texto identico. Un documento cuyo unico fragmento se
    descarto ahi no aparece, porque no llego al modelo. Nunca lanza.
    """
    try:
        with SessionLocal() as sesion:
            ids = {c["documento_id"] for c in chunks if c.get("documento_id") is not None}
            # El nombre de ahora, no el del payload de Qdrant: el de una URL
            # pasa a ser el titulo de la pagina despues de trocearla.
            nombres = dict(sesion.query(Document.id, Document.name).filter(Document.id.in_(ids)).all()) if ids else {}
            consulta = Consulta(
                conversacion_id=conversacion_id,
                pregunta=pregunta,
                contexto_pobre=bool(contexto_pobre),
                reescrituras=int(reescrituras or 0),
                fragmentos=len(chunks),
            )
            sesion.add(consulta)
            sesion.flush()
            sesion.add_all([
                Recuperacion(
                    consulta_id=consulta.id,
                    documento_id=c.get("documento_id"),
                    nombre_documento=(nombres.get(c.get("documento_id")) or c.get("nombre") or "?")[:512],
                    posicion=posicion,
                    score=c.get("score"),
                    conversacion_id=conversacion_id,
                    fecha=consulta.fecha,
                )
                for posicion, c in enumerate(chunks, start=1)
            ])
            sesion.commit()
    except Exception:
        logger.exception("No se pudo registrar la respuesta de la conversacion %s", conversacion_id)


def lanzar_hilo(funcion: Callable, *argumentos) -> threading.Thread:
    """Lanza `funcion` en un hilo que no retiene el cierre de la respuesta."""
    hilo = threading.Thread(target=funcion, args=argumentos, name="registro-respuesta", daemon=True)
    hilo.start()
    return hilo


# Lo que usa query_service. Aparte de lanzar_hilo para que los tests lo puedan
# sustituir por una llamada directa sin perder el original.
en_segundo_plano = lanzar_hilo


def desligar_documento(db: Session, documento_id: int) -> None:
    """Al borrar un documento su historial se queda, sin el id: con el nombre
    que tenia. No hace commit: va en la misma transaccion que el borrado."""
    db.execute(update(Recuperacion).where(Recuperacion.documento_id == documento_id).values(documento_id=None))
