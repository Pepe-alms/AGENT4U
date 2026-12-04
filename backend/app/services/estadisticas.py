"""Estadisticas del sistema: que hay indexado y que usa el RAG.

Todo se agrega en SQL (GROUP BY, COUNT, AVG, NOT EXISTS) sobre `documents` y
el registro de recuperaciones (app/db/models/registro.py): Python solo da
forma al resultado. La ventana (`dias`) se aplica a lo que depende del uso
(recuperaciones y consultas); lo indexado es lo de ahora, sin ventana.
"""

import datetime

from sqlalchemy import case, distinct, exists, func, select
from sqlalchemy.orm import Session

from app.db.models.conversation import Conversacion
from app.db.models.document import Document
from app.db.models.registro import Consulta, Recuperacion

# Un fichero es cualquier cosa subida o indicada por ruta; solo las URL son url.
_CLASE = case((Document.type == "url", "url"), else_="fichero")


def calcular(db: Session, dias: int | None = None, limite: int = 10,
             ahora: datetime.datetime | None = None) -> dict:
    ahora = ahora or datetime.datetime.now()
    desde = ahora - datetime.timedelta(days=dias) if dias else None
    return {
        "ventana": {"dias": dias, "desde": desde, "hasta": ahora},
        "documentos": _documentos(db),
        "uso": _uso(db, desde, limite),
        "nunca_recuperados": _nunca_recuperados(db, desde),
        "consultas": _consultas(db, desde, limite),
    }


def _documentos(db: Session) -> dict:
    indexado = Document.state == "indexado"
    por_estado = db.execute(
        select(Document.state, func.count()).group_by(Document.state).order_by(func.count().desc(), Document.state)
    ).all()
    por_tipo = db.execute(
        select(_CLASE, func.count(), func.count().filter(indexado)).group_by(_CLASE).order_by(_CLASE)
    ).all()
    total, fragmentos, primero, ultimo = db.execute(
        select(func.count(), func.coalesce(func.sum(Document.num_chunks), 0),
               func.min(Document.indexado_en), func.max(Document.indexado_en)).where(indexado)
    ).one()
    indexados = db.execute(
        select(Document.id, Document.name, _CLASE, Document.num_chunks, Document.indexado_en)
        .where(indexado).order_by(Document.indexado_en.desc(), Document.id.desc())
    ).all()
    return {
        "total": sum(n for _, n in por_estado),
        "por_estado": [{"estado": e, "total": n} for e, n in por_estado],
        "por_tipo": [{"tipo": t, "total": n, "indexados": i} for t, n, i in por_tipo],
        "indexados": total,
        "fragmentos": fragmentos,
        "primero_indexado": primero,
        "ultimo_indexado": ultimo,
        "lista": [
            {"id": i, "nombre": n, "tipo": t, "fragmentos": f, "indexado_en": en}
            for i, n, t, f, en in indexados
        ],
    }


def _uso(db: Session, desde: datetime.datetime | None, limite: int) -> dict:
    r = Recuperacion
    # Las filas de documentos borrados no tienen id: se agrupan por el nombre
    # que guardaron. Las demas, por id (dos documentos pueden llamarse igual).
    sin_id = case((r.documento_id.is_(None), r.nombre_documento), else_=None)
    agregado = (
        select(
            r.documento_id.label("documento_id"),
            func.max(r.nombre_documento).label("nombre_guardado"),
            # Veces = respuestas en que aparecio; fragmentos = cuantos de los
            # suyos llegaron al modelo en total.
            func.count(distinct(r.consulta_id)).label("veces"),
            func.count().label("fragmentos"),
            func.max(r.fecha).label("ultima_vez"),
            func.avg(r.score).label("score_medio"),
        )
        .where(*([r.fecha >= desde] if desde else []))
        .group_by(r.documento_id, sin_id)
        .subquery()
    )
    filas = select(
        agregado.c.documento_id,
        func.coalesce(Document.name, agregado.c.nombre_guardado).label("nombre"),
        Document.id.is_not(None).label("existe"),
        agregado.c.veces, agregado.c.fragmentos, agregado.c.ultima_vez, agregado.c.score_medio,
    ).outerjoin(Document, Document.id == agregado.c.documento_id)

    mas = filas.order_by(agregado.c.veces.desc(), agregado.c.ultima_vez.desc()).limit(limite)
    top = mas.subquery()
    ids_mas = select(top.c.documento_id).where(top.c.documento_id.is_not(None))
    # Los menos usados de los que siguen indexados y se usaron alguna vez (los
    # que nunca, van aparte). Sin repetir los que ya salen entre los mas.
    menos = (
        filas.where(Document.state == "indexado", agregado.c.documento_id.not_in(ids_mas))
        .order_by(agregado.c.veces.asc(), agregado.c.ultima_vez.asc())
        .limit(limite)
    )
    distintos = db.execute(select(func.count()).select_from(agregado)).scalar_one()
    return {
        "documentos_recuperados": distintos,
        "mas_recuperados": [_fila_uso(f) for f in db.execute(mas)],
        "menos_recuperados": [_fila_uso(f) for f in db.execute(menos)],
    }


def _fila_uso(f) -> dict:
    return {
        "documento_id": f.documento_id, "nombre": f.nombre, "existe": bool(f.existe),
        "veces": f.veces, "fragmentos": f.fragmentos, "ultima_vez": f.ultima_vez,
        "score_medio": f.score_medio,
    }


def _nunca_recuperados(db: Session, desde: datetime.datetime | None) -> list[dict]:
    r = Recuperacion
    usado = exists().where(r.documento_id == Document.id, *([r.fecha >= desde] if desde else []))
    filas = db.execute(
        select(Document.id, Document.name, _CLASE, Document.num_chunks, Document.indexado_en)
        .where(Document.state == "indexado", ~usado)
        .order_by(Document.indexado_en.asc(), Document.id)
    ).all()
    return [{"id": i, "nombre": n, "tipo": t, "fragmentos": f, "indexado_en": en} for i, n, t, f, en in filas]


def _consultas(db: Session, desde: datetime.datetime | None, limite: int) -> dict:
    c = Consulta
    en_ventana = [c.fecha >= desde] if desde else []
    total, pobres, reescritas = db.execute(
        select(func.count(), func.count().filter(c.contexto_pobre), func.count().filter(c.reescrituras > 0))
        .where(*en_ventana)
    ).one()
    # Las ultimas preguntas que acabaron con contexto pobre: lo que se
    # pregunta y no esta, que es lo que dice que falta indexar. La
    # conversacion solo se da si sigue existiendo, para poder enlazarla.
    recientes = db.execute(
        select(c.fecha, c.pregunta, c.reescrituras, Conversacion.id)
        .outerjoin(Conversacion, Conversacion.id == c.conversacion_id)
        .where(c.contexto_pobre, *en_ventana)
        .order_by(c.fecha.desc(), c.id.desc())
        .limit(limite)
    ).all()
    # Desde cuando hay registro, sin ventana: antes de esa fecha no se sabe
    # nada del uso, y la pantalla tiene que poder decirlo.
    registro_desde = db.execute(select(func.min(c.fecha))).scalar_one()
    return {
        "total": total, "contexto_pobre": pobres, "con_reescritura": reescritas,
        "registro_desde": registro_desde,
        "pobres_recientes": [
            {"fecha": f, "pregunta": p, "reescrituras": r, "conversacion_id": conv}
            for f, p, r, conv in recientes
        ],
    }
