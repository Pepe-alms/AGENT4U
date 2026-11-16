import pytest

from app.services.urls import normalizar_url, origen_de_version, origen_publico, url_de_origen


@pytest.mark.parametrize("entrada, esperada", [
    ("https://Sitio.Example/Ruta?a=1#seccion", "https://sitio.example/Ruta?a=1"),
    ("https://sitio.example/p?utm_source=x&id=7&utm_medium=y&fbclid=z", "https://sitio.example/p?id=7"),
    ("https://sitio.example:443/p", "https://sitio.example/p"),
    ("http://sitio.example:80", "http://sitio.example/"),
    ("http://sitio.example:8080/p", "http://sitio.example:8080/p"),
    ("https://sitio.example/p?b=2&a=1", "https://sitio.example/p?b=2&a=1"),
    ("https://sitio.example/p?gclid=1&_ga=2&mc_cid=3", "https://sitio.example/p"),
    ("  https://sitio.example/p  ", "https://sitio.example/p"),
])
def test_normalizar_url(entrada, esperada):
    assert normalizar_url(entrada) == esperada


def test_dos_formas_de_la_misma_pagina_son_la_misma_url():
    assert normalizar_url("https://www.boe.es/a?id=X#top") == normalizar_url("HTTPS://WWW.BOE.ES/a?utm_campaign=n&id=X")


def test_la_marca_de_version_se_quita():
    url = "https://sitio.example/p"
    assert url_de_origen(origen_de_version(url, "abcdef12-3456")) == url
    assert url_de_origen(url) == url


def test_el_origen_publico_no_lleva_la_marca_de_version_pero_un_fichero_se_deja_como_esta():
    url = "https://sitio.example/p"
    assert origen_publico(origen_de_version(url, "abcdef12-3456")) == url
    assert origen_publico("/uploads/ab12/manual#version-2.pdf") == "/uploads/ab12/manual#version-2.pdf"
