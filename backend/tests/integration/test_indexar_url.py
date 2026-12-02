"""El worker con documentos de tipo url: extractor, nombre, alcance,
actualizaciones y deduplicacion. El extractor se sustituye por una funcion que
devuelve lo que cada test necesite; Qdrant es el de verdad, en memoria, y el
Markdown lo convierte Docling de verdad (sin modelos: el formato MD no los usa).
"""
from pathlib import Path
from types import SimpleNamespace

import pytest
from docling.document_converter import DocumentConverter
from qdrant_client import QdrantClient, models

import app.worker.jobs as jobs
from app.core.config import get_settings
from app.db.crud import document as document_crud
from app.rag.vectorization import COLLECTION_NAME
from app.services import contenidos
from app.services.cola_port import ColaEnMemoria
from app.services import paginas_web
from app.services.paginas_web import FalloExtractor, FicheroWeb, PaginaWeb
from tests.conftest import FakeDocumento, hacer_chunk, texto_largo

pytestmark = pytest.mark.filterwarnings("ignore:Payload indexes have no effect")

URL = "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-20742"


class ChunkerPorParrafos:
    def chunk(self, dl_doc):
        return [hacer_chunk(texto_largo(p)) for p in dl_doc.export_to_text().split("\n\n") if p.strip()]

    def contextualize(self, chunk):
        return chunk.text


class Convertidor:
    """Docling de verdad para el Markdown de las paginas. Para un fichero, un
    documento falso, y anota que se le pidio: su ruta, su extension y lo que
    contenia."""

    def __init__(self):
        self.real = DocumentConverter()
        self.ficheros: list[tuple[str, str, bytes]] = []
        self.falla = False

    def convert(self, fuente):
        if isinstance(fuente, (str, Path)):
            ruta = Path(fuente)
            self.ficheros.append((str(fuente), ruta.suffix, ruta.read_bytes()))
            if self.falla:
                raise RuntimeError("PDF corrupto")
            return SimpleNamespace(document=FakeDocumento(ruta.name))
        return self.real.convert(fuente)


def markdown(*parrafos: str) -> str:
    return "\n\n".join(["# Real Decreto 806/2026", *parrafos])


ARTICULOS = [f"Artículo {n}. Disposición número {n} del real decreto, con su texto." for n in range(1, 9)]


@pytest.fixture
def entorno(monkeypatch, dense_embedder, sparse_embedder):
    monkeypatch.setattr(get_settings(), "dimension_densa", 4)
    qdrant = QdrantClient(":memory:")
    paginas: dict[str, object] = {}

    async def extractor_falso(url):
        respuesta = paginas[url]
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    monkeypatch.setattr(paginas_web, "extraer_pagina", extractor_falso)
    convertidor = Convertidor()
    ctx = {"converter": convertidor, "chunker": ChunkerPorParrafos(), "dense_embedder": dense_embedder,
           "sparse_embedder": sparse_embedder, "qdrant": qdrant}
    yield SimpleNamespace(qdrant=qdrant, paginas=paginas, ctx=ctx, convertidor=convertidor)
    qdrant.close()


def pagina(*parrafos: str, enlaces: int = 23) -> PaginaWeb:
    return PaginaWeb(url_final=URL, titulo="Real Decreto 806/2026, de disolución de las Cortes",
                     markdown=markdown(*parrafos), enlaces_no_seguidos=enlaces)


async def indexar(db, entorno, url=URL):
    """Como POST /indexar-url seguido del worker."""
    from app.api.routers.indexation import _actualizar_url, _encolar_trabajo
    from app.db.models.document import Document

    cola = ColaEnMemoria()
    existente = db.query(Document).filter(Document.origin == url).first()
    if existente is not None and existente.state == "indexado":
        await _actualizar_url(cola, db, existente, url, None)
    else:
        await _encolar_trabajo(cola, db, file_path=url, tipo="url", size=None, nombre="www.boe.es/diario_boe")
    [trabajo] = cola.trabajos
    await jobs.indexar_job(entorno.ctx, trabajo["job_id"], trabajo["file_path"], trabajo["type"], trabajo["size"],
                           reemplaza=trabajo["reemplaza"])
    return trabajo


def puntos_de(qdrant, doc_id) -> int:
    if not qdrant.collection_exists(COLLECTION_NAME):
        return 0
    return qdrant.count(collection_name=COLLECTION_NAME, count_filter=models.Filter(must=[
        models.FieldCondition(key="documento_id", match=models.MatchValue(value=doc_id))])).count


async def test_una_pagina_se_indexa_con_su_titulo_y_su_alcance(db, entorno, documentos_frescos):
    entorno.paginas[URL] = pagina(*ARTICULOS)

    await indexar(db, entorno)

    [doc] = documentos_frescos()
    assert doc.state == "indexado"
    assert doc.name == "Real Decreto 806/2026, de disolución de las Cortes"
    assert (doc.alcance, doc.enlaces_no_seguidos) == ("una-pagina", 23)
    assert puntos_de(entorno.qdrant, doc.id) > 0
    assert contenidos.leer_markdown(doc.id).startswith("# Real Decreto 806/2026")
    assert doc.hash_texto_normalizado


async def test_si_el_extractor_falla_queda_en_error_con_su_explicacion(db, entorno, documentos_frescos):
    entorno.paginas[URL] = FalloExtractor("No se ha encontrado contenido util. Puede necesitar JavaScript.")

    await indexar(db, entorno)

    [doc] = documentos_frescos()
    assert doc.state == "error"
    assert "JavaScript" in doc.error_message


PDF = "https://www.boe.es/boe/dias/2026/10/06/pdfs/BOE-A-2026-20742.pdf"


async def test_un_pdf_por_url_lo_descarga_el_extractor_y_se_convierte_como_un_fichero(
        db, entorno, documentos_frescos):
    entorno.paginas[URL] = FicheroWeb(url_final=PDF, extension="pdf", contenido=b"%PDF-1.4 real decreto")

    await indexar(db, entorno)

    # Docling recibe un fichero local con sus bytes, nunca la URL.
    [(ruta, sufijo, contenido)] = entorno.convertidor.ficheros
    assert not ruta.startswith("http") and not Path(ruta).exists()
    assert (sufijo, contenido) == (".pdf", b"%PDF-1.4 real decreto")
    [doc] = documentos_frescos()
    assert doc.state == "indexado"
    assert (doc.alcance, doc.enlaces_no_seguidos) == ("una-pagina", None)
    # Un documento no trae titulo: se queda con el nombre que le dio la API.
    assert doc.name == "www.boe.es/diario_boe"
    [punto], _ = entorno.qdrant.scroll(COLLECTION_NAME, limit=1, with_payload=True)
    assert punto.payload["origen"] == PDF


async def test_un_pdf_por_url_que_docling_no_puede_abrir_queda_en_error(db, entorno, documentos_frescos):
    entorno.paginas[URL] = FicheroWeb(url_final=PDF, extension="pdf", contenido=b"no es un pdf")
    entorno.convertidor.falla = True

    with pytest.raises(RuntimeError):
        await indexar(db, entorno)

    [doc] = documentos_frescos()
    assert doc.state == "error"
    assert "PDF corrupto" in doc.error_message


def test_indexar_una_url_sin_pasar_por_el_extractor_falla_sin_descargarla(db, entorno, documentos_frescos):
    from app.services.indexacion import indexar_documento

    doc = document_crud.crear_documento(db, URL, "boe", "url", None)

    with pytest.raises(ValueError, match="extractor"):
        indexar_documento(doc.id, file_path=URL, **{
            k: entorno.ctx[k] for k in ("converter", "chunker", "dense_embedder", "sparse_embedder", "qdrant")})

    assert entorno.convertidor.ficheros == []
    assert documentos_frescos()[0].state == "error"


async def test_actualizar_una_url_sin_cambios_no_hace_nada_y_lo_dice(db, entorno, documentos_frescos):
    entorno.paginas[URL] = pagina(*ARTICULOS)
    await indexar(db, entorno)
    [antes] = documentos_frescos()
    puntos = puntos_de(entorno.qdrant, antes.id)

    trabajo = await indexar(db, entorno)

    [despues] = documentos_frescos()
    assert despues.id == antes.id
    assert despues.sin_cambios is True
    # El trabajo de la actualizacion apunta al documento de siempre.
    assert despues.job_id == trabajo["job_id"]
    assert puntos_de(entorno.qdrant, antes.id) == puntos


async def test_actualizar_una_url_con_cambios_sustituye_la_version_anterior(db, entorno, documentos_frescos):
    entorno.paginas[URL] = pagina(*ARTICULOS)
    await indexar(db, entorno)
    [antiguo] = documentos_frescos()

    entorno.paginas[URL] = pagina(*ARTICULOS[:6], "Artículo 7. Texto reformado en la nueva versión.")
    await indexar(db, entorno)

    [nuevo] = documentos_frescos()
    assert nuevo.id != antiguo.id
    assert (nuevo.state, nuevo.origin, nuevo.sin_cambios) == ("indexado", URL, False)
    assert puntos_de(entorno.qdrant, antiguo.id) == 0
    assert "reformado" in contenidos.leer_markdown(nuevo.id)


async def test_si_falla_la_actualizacion_la_version_anterior_sigue_intacta(db, entorno, documentos_frescos):
    entorno.paginas[URL] = pagina(*ARTICULOS)
    await indexar(db, entorno)
    [antiguo] = documentos_frescos()
    puntos = puntos_de(entorno.qdrant, antiguo.id)

    entorno.paginas[URL] = FalloExtractor("La pagina respondio con un error 503.")
    await indexar(db, entorno)

    filas = {d.id: d for d in documentos_frescos()}
    assert filas[antiguo.id].state == "indexado"
    assert filas[antiguo.id].origin == URL
    assert puntos_de(entorno.qdrant, antiguo.id) == puntos
    [fallida] = [d for d in filas.values() if d.id != antiguo.id]
    assert fallida.state == "error" and "503" in fallida.error_message


async def test_una_url_con_el_mismo_texto_que_un_fichero_queda_duplicada(db, entorno, documentos_frescos):
    from app.services.indexacion import indexar_documento
    from app.services.paginas_web import convertir_markdown

    fichero = document_crud.crear_documento(db, "/docs/rd-806.md", "rd-806.md", "md", 1)
    documento = convertir_markdown(entorno.convertidor.real, markdown(*ARTICULOS), "rd")
    indexar_documento(fichero.id, file_path="/docs/rd-806.md", documento=documento, **{
        k: entorno.ctx[k] for k in ("converter", "chunker", "dense_embedder", "sparse_embedder", "qdrant")})

    entorno.paginas[URL] = pagina(*ARTICULOS)
    await indexar(db, entorno)

    url = next(d for d in documentos_frescos() if d.type == "url")
    assert (url.state, url.duplicado_de) == ("duplicado", fichero.id)
