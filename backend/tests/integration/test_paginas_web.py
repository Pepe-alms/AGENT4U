"""Cliente del extractor-web (transporte simulado) y conversion del Markdown."""
import httpx
import pytest

from pathlib import Path

from app.services.paginas_web import (
    FalloExtractor,
    FicheroWeb,
    convertir_fichero,
    convertir_markdown,
    extraer_pagina,
)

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


async def test_un_documento_llega_con_sus_bytes_y_su_extension():
    def responde_pdf(_peticion):
        return httpx.Response(200, content=b"%PDF-1.4", headers={
            "content-type": "application/pdf", "x-extractor-tipo": "fichero", "x-extension": "pdf",
            "x-url-final": "https://s.example/a%C3%B1o/d.pdf", "x-redirecciones": "1",
        })

    fichero = await extraer_pagina("https://s.example/d", httpx.MockTransport(responde_pdf))

    assert fichero == FicheroWeb(url_final="https://s.example/año/d.pdf", extension="pdf", contenido=b"%PDF-1.4")


async def test_un_tipo_que_no_se_indexa_es_un_fallo_con_su_explicacion():
    with pytest.raises(FalloExtractor, match="video/mp4"):
        await extraer_pagina("https://s.example/v", responde(415, {
            "codigo": "tipo-no-soportado", "detalle": "La URL no devuelve ... sino 'video/mp4'.",
            "content_type": "video/mp4", "url_final": "https://s.example/v",
        }))


def test_un_documento_se_convierte_desde_un_temporal_con_su_extension_que_luego_se_borra():
    vistos = []

    class Convertidor:
        def convert(self, ruta):
            vistos.append((ruta, ruta.suffix, ruta.read_bytes()))
            return type("Resultado", (), {"document": "doc"})()

    documento = convertir_fichero(Convertidor(), FicheroWeb("https://s.example/d.pdf", "pdf", b"%PDF-1.4"))

    [(ruta, sufijo, contenido)] = vistos
    assert (documento, sufijo, contenido) == ("doc", ".pdf", b"%PDF-1.4")
    assert isinstance(ruta, Path) and not ruta.exists()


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
