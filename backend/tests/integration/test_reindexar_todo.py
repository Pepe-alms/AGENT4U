"""scripts/reindexar_todo.py, contra la base de datos en memoria y Qdrant en
memoria. Nunca toca los datos reales: el cliente de Qdrant y los modelos se
sustituyen antes de llamar a main()."""
from types import SimpleNamespace

import pytest
from qdrant_client import QdrantClient, models

import scripts.reindexar_todo as reindexar
from app.core.config import get_settings
from app.db.crud import document as document_crud
from app.rag.vectorization import COLLECTION_NAME, asegurar_coleccion

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")


class ConverterQueFallaCon:
    def __init__(self, interno, ruta_rota: str):
        self._interno = interno
        self._ruta_rota = ruta_rota

    def convert(self, file_path: str):
        if file_path == self._ruta_rota:
            raise FileNotFoundError(file_path)
        return self._interno.convert(file_path)


@pytest.fixture
def entorno(monkeypatch, session_factory, converter, chunker,
            dense_embedder, sparse_embedder):
    monkeypatch.setattr(get_settings(), "dimension_densa", 4)
    qdrant = QdrantClient(":memory:")
    # main() cierra el cliente al terminar; el test lo necesita despues.
    monkeypatch.setattr(qdrant, "close", lambda: None)

    monkeypatch.setattr(reindexar, "QdrantClient", lambda url: qdrant)
    monkeypatch.setattr(reindexar, "SessionLocal", session_factory)
    monkeypatch.setattr(reindexar, "migrar", lambda: None)
    monkeypatch.setattr(reindexar, "crear_embedder_denso", lambda _s: dense_embedder)
    monkeypatch.setattr(reindexar, "crear_embedder_disperso", lambda _s: sparse_embedder)
    monkeypatch.setattr(reindexar, "crear_chunker", lambda _s: chunker)
    monkeypatch.setattr(
        reindexar, "crear_converter",
        lambda: ConverterQueFallaCon(converter, "/docs/roto.pdf"),
    )
    return qdrant


def test_reindexa_todo_y_sigue_aunque_uno_falle(db, entorno, documentos_frescos):
    document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1)
    document_crud.crear_documento(db, "/docs/roto.pdf", "roto.pdf", "pdf", 1)
    document_crud.crear_documento(db, "/docs/b.pdf", "b.pdf", "pdf", 1)

    assert reindexar.main([]) == 1

    estados = {d.name: d.state for d in documentos_frescos()}
    assert estados == {"a.pdf": "indexado", "roto.pdf": "error", "b.pdf": "indexado"}
    assert entorno.count(collection_name=COLLECTION_NAME).count == 4


def test_borra_la_coleccion_antes_de_empezar(db, entorno):
    """Los puntos viejos no tienen documento_id: si sobrevivieran, nada podria
    borrarlos ya por documento."""
    asegurar_coleccion(entorno)
    entorno.upsert(collection_name=COLLECTION_NAME, points=[models.PointStruct(
        id="00000000-0000-0000-0000-000000000001",
        vector={
            "dense_vector": [1.0, 0.0, 0.0, 0.0],
            "sparse_vector": models.SparseVector(indices=[1], values=[1.0]),
        },
        payload={"nombre": "viejo.pdf", "origen": "/docs/viejo.pdf"},
    )])
    document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1)

    reindexar.main([])

    puntos, _ = entorno.scroll(collection_name=COLLECTION_NAME, limit=100, with_payload=True)
    assert len(puntos) == 2
    assert all("documento_id" in p.payload for p in puntos)


def test_desde_json_no_convierte_los_documentos_que_lo_tienen_guardado(db, entorno, monkeypatch):
    from app.services import contenidos

    from tests.conftest import FakeDocumento

    con_json = document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1).id
    document_crud.crear_documento(db, "/docs/b.pdf", "b.pdf", "pdf", 1)
    convertidos: list[str] = []

    class ConverterQueAnota:
        def convert(self, file_path):
            convertidos.append(file_path)
            return SimpleNamespace(document=FakeDocumento(file_path))

    monkeypatch.setattr(reindexar, "crear_converter", lambda: ConverterQueAnota())
    real = contenidos.cargar_documento
    monkeypatch.setattr(
        contenidos, "cargar_documento",
        lambda doc_id: FakeDocumento("guardado") if doc_id == con_json else real(doc_id),
    )

    assert reindexar.main(["--desde-json"]) == 0

    assert convertidos == ["/docs/b.pdf"]


def test_no_reindexa_duplicados_ni_pendientes_de_decision(db, entorno, documentos_frescos):
    """No se indexaron a proposito: reindexar no debe colarlos en el indice."""
    indexado = document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1)
    duplicado = document_crud.crear_documento(db, "/docs/a.docx", "a.docx", "docx", 1)
    document_crud.marcar_duplicado(db, duplicado, indexado.id)
    pendiente = document_crud.crear_documento(db, "/docs/a-v2.pdf", "a-v2.pdf", "pdf", 1)
    document_crud.marcar_pendiente_decision(db, pendiente, indexado.id, 0.9, 0.9)

    reindexar.main([])

    assert {d.name: d.state for d in documentos_frescos()} == {
        "a.pdf": "indexado", "a.docx": "duplicado", "a-v2.pdf": "pendiente-decision",
    }


URL = "https://s.example/guia"


def extractor_falso(monkeypatch, paginas: dict):
    """Sustituye al extractor-web; anota que URL se le pidio."""
    from app.services import paginas_web

    pedidas: list[str] = []

    async def extraer(url):
        pedidas.append(url)
        respuesta = paginas[url]
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    monkeypatch.setattr(paginas_web, "extraer_pagina", extraer)
    return pedidas


def test_las_url_se_leen_con_el_extractor_y_nunca_las_descarga_docling(db, entorno, monkeypatch, documentos_frescos):
    from app.services.paginas_web import FalloExtractor, PaginaWeb

    convertidos: list = []

    class ConverterQueAnota:
        def convert(self, fuente):
            convertidos.append(fuente)
            from tests.conftest import FakeDocumento
            return SimpleNamespace(document=FakeDocumento(str(fuente)))

    monkeypatch.setattr(reindexar, "crear_converter", lambda: ConverterQueAnota())
    pedidas = extractor_falso(monkeypatch, {
        URL: PaginaWeb(url_final=URL, titulo="Guía", markdown="# Guía\n\nTexto.", enlaces_no_seguidos=1),
        "https://s.example/caida": FalloExtractor("La pagina respondio con un error 503."),
    })
    # Una version a medias: el extractor recibe la URL limpia.
    document_crud.crear_documento(db, f"{URL}#version-abcd1234", "guia", "url", None)
    document_crud.crear_documento(db, "https://s.example/caida", "caida", "url", None)
    document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1)

    assert reindexar.main([]) == 1

    assert pedidas == [URL, "https://s.example/caida"]
    assert not any(isinstance(f, str) and f.startswith("http") for f in convertidos)
    estados = {d.name: (d.state, d.error_message) for d in documentos_frescos()}
    assert estados["guia"] == ("indexado", None)
    assert estados["caida"] == ("error", "La pagina respondio con un error 503.")
    assert estados["a.pdf"][0] == "indexado"
