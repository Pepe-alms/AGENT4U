"""Cliente del extractor-web (transporte simulado) y conversion del Markdown."""
import httpx
import pytest

from app.services.paginas_web import FalloExtractor, NoEsHtml, convertir_markdown, extraer_pagina

PAGINA = {
    "tipo": "html", "url_pedida": "https://s.example/a", "url_final": "https://s.example/a",
    "titulo": "Guía", "markdown": "# Guía\n\nTexto.", "extraido_en": "2026-11-16T10:00:00Z",
    "enlaces_no_seguidos": 4, "redirecciones": 0, "bytes": 100,
}


def responde(codigo: int, cuerpo: dict) -> httpx.MockTransport:
    return httpx.MockTransport(lambda peticion: httpx.Response(codigo, json=cuerpo))


async def test_una_pagina_extraida():
    pagina = await extraer_pagina("https://s.example/a", responde(200, PAGINA))

    assert (pagina.titulo, pagina.markdown, pagina.enlaces_no_seguidos) == ("Guía", "# Guía\n\nTexto.", 4)


async def test_una_url_que_no_es_html_se_indica_aparte():
    with pytest.raises(NoEsHtml) as error:
        await extraer_pagina("https://s.example/d", responde(415, {
            "codigo": "no-es-html", "detalle": "x", "content_type": "application/pdf",
            "url_final": "https://s.example/d.pdf",
        }))
    assert (error.value.url_final, error.value.content_type) == ("https://s.example/d.pdf", "application/pdf")


async def test_un_error_del_extractor_trae_su_explicacion():
    detalle = "No se ha encontrado contenido util en la pagina. Puede necesitar JavaScript."
    with pytest.raises(FalloExtractor, match="JavaScript"):
        await extraer_pagina("https://s.example/app", responde(422, {"codigo": "sin-contenido", "detalle": detalle}))


async def test_si_el_extractor_no_responde_se_dice_asi():
    def caido(_peticion):
        raise httpx.ConnectError("conexion rechazada")

    with pytest.raises(FalloExtractor, match="No se pudo contactar con el extractor"):
        await extraer_pagina("https://s.example/a", httpx.MockTransport(caido))


def test_el_markdown_se_convierte_con_docling_conservando_la_estructura():
    from docling.document_converter import DocumentConverter

    documento = convertir_markdown(
        DocumentConverter(),
        "# Real Decreto 806/2026\n\nTexto con un [enlace](https://s.example/x).\n\n"
        "## Anexo\n\n- uno\n- dos\n\n| A | B |\n|---|---|\n| 1 | 2 |\n",
        "Real Decreto 806/2026",
    )

    assert len(documento.tables) == 1
    texto = documento.export_to_markdown()
    assert "Real Decreto 806/2026" in texto and "## Anexo" in texto and "- uno" in texto
