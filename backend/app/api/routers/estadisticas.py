from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas import EstadisticasOut
from app.db.session import get_db
from app.services import estadisticas

router = APIRouter(tags=["estadisticas"])


@router.get(
    "/estadisticas",
    response_model=EstadisticasOut,
    summary="Estadisticas de los documentos y de su uso por el RAG",
    description="Que hay indexado (por estado, por tipo, cuando entro cada uno) y que llega al "
                "modelo: los documentos mas y menos recuperados, los que nunca, y cuantas "
                "consultas acabaron con contexto pobre o con reescritura. `dias` limita a los "
                "ultimos N dias todo lo que depende del uso; sin el, todo el historial. Se mide "
                "lo que se entrega al modelo, no lo que el modelo acaba citando.",
)
def obtener_estadisticas(
    db: Annotated[Session, Depends(get_db)],
    dias: Annotated[int | None, Query(ge=1, le=3650, description="Ventana en dias; omitido = todo.")] = None,
    limite: Annotated[int, Query(ge=1, le=50, description="Filas de cada ranking.")] = 10,
):
    return estadisticas.calcular(db, dias=dias, limite=limite)
