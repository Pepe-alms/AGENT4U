"""De HTML a Markdown con trafilatura, sobre paginas fijas."""
import pytest

from app.errores import SinContenido
from app.extraccion import contar_enlaces_no_seguidos, decodificar, extraer, titulo_de
from tests.conftest import PAGINA


def test_extrae_el_contenido_principal_sin_menu_ni_cookies_ni_pie():
    resultado = extraer(PAGINA, "https://sitio.example/guia", 50)

    md = resultado.markdown
    assert md.startswith("# Guía de instalación")
    assert "## Requisitos" in md
    assert "- Python 3.12" in md
    assert "| Puerto | 8090 |" in md
    assert "[enlace relativo](https://sitio.example/docs/paso-2)" in md
    for ruido in ("Inicio", "Usamos cookies", "Aviso legal"):
        assert ruido not in md


def test_cuenta_cada_pagina_enlazada_una_vez_y_no_las_anclas():
    # /docs/paso-2 (dos veces) y otro.example/ref; el ancla no cuenta.
    assert extraer(PAGINA, "https://sitio.example/guia", 50).enlaces_no_seguidos == 2


def test_contar_enlaces_ignora_la_propia_pagina():
    md = "[a](https://s.example/p) [b](https://s.example/p#x) [c](https://s.example#y) [d](https://s.example/q/)"
    assert contar_enlaces_no_seguidos(md, "https://s.example/p") == 1


@pytest.mark.parametrize("html", [
    b"<html><body><div id='root'></div><script>app()</script></body></html>",
    b"<html><body><noscript>You need to enable JavaScript to run this app.</noscript><div id='root'></div></body></html>",
    b"",
])
def test_una_pagina_vacia_o_que_necesita_javascript_es_un_error_claro(html):
    with pytest.raises(SinContenido) as error:
        extraer(html, "https://sitio.example/app", 50)
    assert "JavaScript" in error.value.detalle


def test_el_titulo_sale_del_title_sin_el_sufijo_del_sitio():
    assert titulo_de(decodificar(PAGINA), "https://sitio.example/guia") == "Guía de instalación"


def test_un_title_sin_separador_se_queda_entero():
    html = "<html><head><title>BOE-A-2026-20742 Real Decreto 806/2026</title></head><body></body></html>"
    assert titulo_de(html, "https://www.boe.es/x") == "BOE-A-2026-20742 Real Decreto 806/2026"


def test_sin_titulo_se_usa_la_url():
    assert titulo_de("<html><body><p>x</p></body></html>", "https://sitio.example/a/b/") == "sitio.example/a/b"


@pytest.mark.parametrize("html, charset", [
    ("Título ñandú".encode(), None),
    ("Título ñandú".encode("cp1252"), "windows-1252"),
    ('<meta charset="iso-8859-1"><p>Título ñandú</p>'.encode("iso-8859-1"), None),
])
def test_decodifica_con_la_cabecera_el_meta_o_utf8(html, charset):
    assert "Título ñandú" in decodificar(html, charset)
