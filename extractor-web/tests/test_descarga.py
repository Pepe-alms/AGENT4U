"""La descarga, con un transporte HTTP falso: redirecciones, limites y tipos."""
import asyncio

import httpx
import pytest

from app.descarga import descargar
from app.errores import (
    DemasiadasRedirecciones,
    DemasiadoGrande,
    DestinoProhibido,
    ErrorOrigen,
    NoEsHtml,
    TiempoAgotado,
)
from tests.conftest import PAGINA, PUBLICA, resolvedor


def transporte(respuestas: dict[str, httpx.Response], vistas: list | None = None):
    """Contesta segun la cabecera Host y la ruta. Anota cada peticion."""
    vistas = vistas if vistas is not None else []

    def manejar(peticion: httpx.Request) -> httpx.Response:
        vistas.append(peticion)
        clave = f"{peticion.headers['host']}{peticion.url.raw_path.decode()}"
        return respuestas.get(clave, httpx.Response(404))

    return httpx.MockTransport(manejar)


def html(cuerpo: bytes = PAGINA, **cabeceras) -> httpx.Response:
    return httpx.Response(200, content=cuerpo, headers={"content-type": "text/html; charset=utf-8", **cabeceras})


def redirige(a: str, codigo: int = 302) -> httpx.Response:
    return httpx.Response(codigo, headers={"location": a})


async def test_se_conecta_a_la_ip_validada_con_el_nombre_en_host_y_sni(ajustes):
    vistas = []
    descarga = await descargar("https://sitio.example/guia", ajustes, resolvedor({}),
                               transporte({"sitio.example/guia": html()}, vistas))

    assert descarga.url_final == "https://sitio.example/guia"
    assert descarga.contenido == PAGINA
    [peticion] = vistas
    assert peticion.url.host == PUBLICA
    assert peticion.headers["host"] == "sitio.example"
    assert peticion.extensions["sni_hostname"] == "sitio.example"


async def test_sigue_redirecciones_relativas_y_absolutas(ajustes):
    descarga = await descargar("https://sitio.example/a", ajustes, resolvedor({}), transporte({
        "sitio.example/a": redirige("/b", 301),
        "sitio.example/b": redirige("https://otro.example/final"),
        "otro.example/final": html(),
    }))

    assert descarga.url_final == "https://otro.example/final"
    assert descarga.redirecciones == 2


async def test_una_redireccion_a_una_ip_interna_se_rechaza_sin_conectarse_a_ella(ajustes):
    vistas = []
    with pytest.raises(DestinoProhibido):
        await descargar("https://sitio.example/a", ajustes, resolvedor({"interno.example": ["10.0.0.7"]}), transporte({
            "sitio.example/a": redirige("http://interno.example/admin"),
        }, vistas))

    assert [p.headers["host"] for p in vistas] == ["sitio.example"]


async def test_una_redireccion_a_otro_esquema_se_rechaza(ajustes):
    from app.errores import UrlInvalida

    with pytest.raises(UrlInvalida):
        await descargar("https://sitio.example/a", ajustes, resolvedor({}), transporte({
            "sitio.example/a": redirige("file:///etc/passwd"),
        }))


async def test_mas_redirecciones_que_el_limite_se_rechaza(ajustes):
    respuestas = {f"sitio.example/{n}": redirige(f"/{n + 1}") for n in range(10)}
    with pytest.raises(DemasiadasRedirecciones):
        await descargar("https://sitio.example/0", ajustes, resolvedor({}), transporte(respuestas))


async def test_un_content_length_mayor_que_el_limite_se_rechaza_sin_leer(ajustes):
    with pytest.raises(DemasiadoGrande):
        await descargar("https://sitio.example/g", ajustes, resolvedor({}), transporte({
            "sitio.example/g": html(b"x", **{"content-length": "999999999"}),
        }))


async def test_un_cuerpo_que_crece_mas_alla_del_limite_se_corta(ajustes):
    """Sin Content-Length (o mintiendo), el limite se aplica al leer."""
    async def interminable():
        while True:
            yield b"x" * 10_000

    respuesta = httpx.Response(200, headers={"content-type": "text/html"}, content=interminable())
    with pytest.raises(DemasiadoGrande):
        await descargar("https://sitio.example/g", ajustes, resolvedor({}), transporte({"sitio.example/g": respuesta}))


async def test_si_tarda_mas_que_el_limite_se_corta(ajustes):
    async def lento(_peticion):
        await asyncio.sleep(10)

    with pytest.raises(TiempoAgotado):
        await descargar("https://sitio.example/l", ajustes, resolvedor({}), httpx.MockTransport(lento))


async def test_un_pdf_se_indica_como_no_html_con_su_tipo_y_url_final(ajustes):
    with pytest.raises(NoEsHtml) as error:
        await descargar("https://sitio.example/doc", ajustes, resolvedor({}), transporte({
            "sitio.example/doc": redirige("/doc.pdf"),
            "sitio.example/doc.pdf": httpx.Response(200, content=b"%PDF-1.4", headers={"content-type": "application/pdf"}),
        }))

    assert error.value.extra == {"content_type": "application/pdf", "url_final": "https://sitio.example/doc.pdf"}


async def test_un_error_del_origen_dice_su_codigo(ajustes):
    with pytest.raises(ErrorOrigen) as error:
        await descargar("https://sitio.example/no-existe", ajustes, resolvedor({}), transporte({}))

    assert error.value.extra == {"estado_origen": 404}
