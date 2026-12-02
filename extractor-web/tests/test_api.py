"""El endpoint: forma de la respuesta y traduccion de cada error a su codigo."""
import httpx
import pytest

from app import main
from app.descarga import Descarga
from app.errores import DestinoProhibido, TipoNoSoportado
from tests.conftest import PAGINA


@pytest.fixture
def cliente():
    transporte = httpx.ASGITransport(app=main.app)
    return httpx.AsyncClient(transport=transporte, base_url="http://extractor")


async def test_devuelve_la_pagina_extraida(cliente, monkeypatch):
    async def descarga_falsa(url, ajustes):
        return Descarga(url_final="https://sitio.example/guia", contenido=PAGINA, redirecciones=1)

    monkeypatch.setattr(main, "descargar", descarga_falsa)

    async with cliente:
        respuesta = await cliente.post("/extraer", json={"url": "https://sitio.example/g?utm_source=x"})

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert set(cuerpo) == {"tipo", "url_pedida", "url_final", "titulo", "markdown", "extraido_en",
                           "enlaces_no_seguidos", "redirecciones", "bytes"}
    assert (cuerpo["tipo"], cuerpo["url_final"], cuerpo["titulo"]) == ("html", "https://sitio.example/guia", "Guía de instalación")
    assert (cuerpo["enlaces_no_seguidos"], cuerpo["redirecciones"], cuerpo["bytes"]) == (2, 1, len(PAGINA))


async def test_un_documento_se_entrega_tal_cual_con_sus_cabeceras(cliente, monkeypatch):
    async def descarga_falsa(url, ajustes):
        return Descarga(url_final="https://sitio.example/año/a.pdf", contenido=b"%PDF-1.4", redirecciones=2,
                        tipo="application/pdf", extension="pdf")

    monkeypatch.setattr(main, "descargar", descarga_falsa)

    async with cliente:
        respuesta = await cliente.post("/extraer", json={"url": "https://sitio.example/a"})

    assert respuesta.status_code == 200
    assert respuesta.content == b"%PDF-1.4"
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.headers["x-extractor-tipo"] == "fichero"
    assert respuesta.headers["x-extension"] == "pdf"
    assert respuesta.headers["x-url-final"] == "https://sitio.example/a%C3%B1o/a.pdf"
    assert respuesta.headers["x-redirecciones"] == "2"


@pytest.mark.parametrize("error, estado, extra", [
    (DestinoProhibido("interno"), 403, {}),
    (TipoNoSoportado("video", content_type="video/mp4", url_final="https://s.example/a.mp4"), 415,
     {"content_type": "video/mp4", "url_final": "https://s.example/a.mp4"}),
])
async def test_cada_error_sale_con_su_codigo_y_su_cuerpo(cliente, monkeypatch, error, estado, extra):
    async def falla(url, ajustes):
        raise error

    monkeypatch.setattr(main, "descargar", falla)

    async with cliente:
        respuesta = await cliente.post("/extraer", json={"url": "https://s.example/a"})

    assert respuesta.status_code == estado
    assert respuesta.json() == {"codigo": error.codigo, "detalle": error.detalle, **extra}


async def test_health(cliente):
    async with cliente:
        assert (await cliente.get("/health")).json() == {"status": "ok"}
