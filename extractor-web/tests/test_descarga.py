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
    TiempoAgotado,
    TipoNoSoportado,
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


def pdf(cuerpo: bytes = b"%PDF-1.4 contenido", **cabeceras) -> httpx.Response:
    return httpx.Response(200, content=cuerpo, headers={"content-type": "application/pdf", **cabeceras})


async def test_un_pdf_se_descarga_tal_cual_con_su_tipo_y_su_url_final(ajustes):
    descarga = await descargar("https://sitio.example/doc", ajustes, resolvedor({}), transporte({
        "sitio.example/doc": redirige("/doc.pdf"),
        "sitio.example/doc.pdf": pdf(),
    }))

    assert (descarga.tipo, descarga.extension) == ("application/pdf", "pdf")
    assert (descarga.url_final, descarga.contenido) == ("https://sitio.example/doc.pdf", b"%PDF-1.4 contenido")


async def test_un_pdf_que_redirige_a_una_ip_interna_se_rechaza_sin_conectarse_a_ella(ajustes):
    vistas = []
    with pytest.raises(DestinoProhibido):
        await descargar("https://sitio.example/doc.pdf", ajustes, resolvedor({}), transporte({
            "sitio.example/doc.pdf": redirige("http://10.0.0.5/interno.pdf"),
            "10.0.0.5/interno.pdf": pdf(),
        }, vistas))

    assert [p.headers["host"] for p in vistas] == ["sitio.example"]


async def test_un_documento_tiene_su_propio_limite_de_tamano(ajustes):
    """Mayor que el de las paginas (50_000 en estos ajustes), y tambien se aplica."""
    ajustes.max_bytes_fichero = 120_000
    grande = b"x" * 80_000

    descarga = await descargar("https://sitio.example/a.pdf", ajustes, resolvedor({}),
                               transporte({"sitio.example/a.pdf": pdf(grande)}))
    assert len(descarga.contenido) == 80_000

    with pytest.raises(DemasiadoGrande):
        await descargar("https://sitio.example/b.pdf", ajustes, resolvedor({}),
                        transporte({"sitio.example/b.pdf": pdf(b"x" * 130_000)}))
    with pytest.raises(DemasiadoGrande):
        await descargar("https://sitio.example/a.html", ajustes, resolvedor({}),
                        transporte({"sitio.example/a.html": html(grande)}))


async def test_un_documento_tiene_su_propio_tiempo_limite(ajustes):
    ajustes.tiempo_s, ajustes.tiempo_fichero_s = 0.2, 1.0

    async def cuerpo_lento():
        await asyncio.sleep(0.4)
        yield b"%PDF-1.4"

    async def lento(_peticion):
        return pdf(cuerpo_lento())

    # Una pagina se cortaria a los 0,2 s; un documento tiene hasta 1 s.
    descarga = await descargar("https://sitio.example/a.pdf", ajustes, resolvedor({}), httpx.MockTransport(lento))
    assert descarga.contenido == b"%PDF-1.4"

    ajustes.tiempo_fichero_s = 0.3
    with pytest.raises(TiempoAgotado):
        await descargar("https://sitio.example/a.pdf", ajustes, resolvedor({}), httpx.MockTransport(lento))


async def test_lo_que_no_es_html_ni_un_documento_se_rechaza_sin_descargarlo(ajustes):
    with pytest.raises(TipoNoSoportado) as error:
        await descargar("https://sitio.example/v", ajustes, resolvedor({}), transporte({
            "sitio.example/v": httpx.Response(200, content=b"...", headers={"content-type": "video/mp4"}),
        }))

    assert error.value.extra == {"content_type": "video/mp4", "url_final": "https://sitio.example/v"}


async def test_un_error_del_origen_dice_su_codigo(ajustes):
    with pytest.raises(ErrorOrigen) as error:
        await descargar("https://sitio.example/no-existe", ajustes, resolvedor({}), transporte({}))

    assert error.value.extra == {"estado_origen": 404}
