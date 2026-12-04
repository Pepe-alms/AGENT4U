"""Registro de lo que el RAG entrega al modelo en cada respuesta.

Una fila en `consultas` por pregunta respondida, con lo que el grafo concluyo
de ella (contexto pobre, reescrituras), y una en `recuperaciones` por cada
fragmento que llego al modelo: los que quedan tras fusionar y recortar, no los
candidatos de cada busqueda. Se mide lo que se entrega, no lo que el modelo
acaba citando.

`documento_id` no es clave foranea: borrar un documento no borra su historial.
Al borrarlo se pone a NULL (document_service.eliminar_documento) y la fila se
queda con el nombre que tenia, porque SQLite puede reutilizar el id del
ultimo documento borrado y su historial se le atribuiria al nuevo.
"""

import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.document import Base


class Consulta(Base):
    __tablename__ = "consultas"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Sin clave foranea: borrar la conversacion no borra las estadisticas.
    conversacion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fecha: Mapped[datetime.datetime] = mapped_column(DateTime, default=datetime.datetime.now)
    # La ultima evaluacion del grafo: el mejor fragmento no superaba el umbral.
    contexto_pobre: Mapped[bool] = mapped_column(Boolean)
    reescrituras: Mapped[int] = mapped_column(Integer)
    fragmentos: Mapped[int] = mapped_column(Integer)
    # El texto de la pregunta tal como la escribio el usuario (no la
    # reformulada). El texto y no el id del mensaje: borrar la conversacion
    # borra sus mensajes en cascada, y la pregunta tiene que sobrevivir para
    # saber que se pregunta y no esta en los documentos. null en las
    # consultas anteriores a la 0007 que no se pudieron emparejar.
    pregunta: Mapped[str | None] = mapped_column(Text, nullable=True)


class Recuperacion(Base):
    __tablename__ = "recuperaciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    consulta_id: Mapped[int] = mapped_column(ForeignKey("consultas.id", ondelete="CASCADE"))
    documento_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # El nombre en el momento de la respuesta: sobrevive al documento.
    nombre_documento: Mapped[str] = mapped_column(String(512))
    # 1 = el primero del reordenado que vio el modelo.
    posicion: Mapped[int] = mapped_column(Integer)
    # Puntuacion del cross-encoder (logit, sin acotar; <= 0 es poco relevante).
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    conversacion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fecha: Mapped[datetime.datetime] = mapped_column(DateTime, default=datetime.datetime.now)


# Las estadisticas filtran por fecha y agrupan por documento.
Index("ix_consultas_fecha", Consulta.fecha)
Index("ix_recuperaciones_fecha", Recuperacion.fecha)
Index("ix_recuperaciones_documento_fecha", Recuperacion.documento_id, Recuperacion.fecha)
Index("ix_recuperaciones_consulta", Recuperacion.consulta_id)
