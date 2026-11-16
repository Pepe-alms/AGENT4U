"""Del HTML descargado al contenido principal en Markdown.

Con trafilatura, sobre el HTML que ya se descargo: `extract` no se conecta a
nada, y no se llama a ninguna de sus funciones de rastreo (focused_crawler,
sitemap_search...). La pagina se lee, no se recorre.
"""

import re
from dataclasses import dataclass
from urllib.parse import urldefrag, urlsplit

import trafilatura
from lxml import html as lxml_html

from app.errores import SinContenido

# [texto](destino) del Markdown de trafilatura, que ya da los destinos absolutos.
_ENLACE = re.compile(r"\]\((https?://[^)\s]+)\)")
# Lo que queda al quitar la sintaxis de Markdown, para medir el texto real.
_MARCAS = re.compile(r"[#*_`>|\-\[\]()]+|https?://\S+")
# " | Sitio", " - Sitio", " — Sitio" al final de un <title>.
_SUFIJO_SITIO = re.compile(r"\s+[|\-–—·]\s+[^|\-–—·]{1,60}$")


@dataclass(frozen=True)
class Extraccion:
    titulo: str
    markdown: str
    enlaces_no_seguidos: int


def contar_enlaces_no_seguidos(markdown: str, url_pagina: str) -> int:
    """Paginas distintas a las que enlaza el contenido y que no se han leido.

    No cuentan las anclas de la propia pagina (`#seccion`): trafilatura las
    escribe pegadas a la raiz del sitio (https://sitio#seccion), asi que se
    descarta cualquier enlace con fragmento que, sin el, sea la pagina o la
    raiz. Cada destino cuenta una vez aunque se enlace varias.
    """
    pagina = urldefrag(url_pagina).url.rstrip("/")
    raiz = "{0.scheme}://{0.netloc}".format(urlsplit(url_pagina))
    destinos = set()
    for destino in _ENLACE.findall(markdown):
        sin_fragmento, fragmento = urldefrag(destino)
        sin_fragmento = sin_fragmento.rstrip("/")
        if fragmento and sin_fragmento in (pagina, raiz):
            continue
        if sin_fragmento == pagina:
            continue
        destinos.add(sin_fragmento)
    return len(destinos)


_META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.IGNORECASE)


def decodificar(html: bytes, charset: str | None = None) -> str:
    """El HTML como texto, decodificado una sola vez para todo lo demas.

    Por orden: el charset de la cabecera HTTP, el del <meta> de la pagina,
    UTF-8 y, si nada encaja, cp1252. Sin esto lxml lee los bytes como
    latin-1 y una pagina en UTF-8 sin <meta charset> sale con mojibake.
    """
    candidatos = [charset]
    if (meta := _META_CHARSET.search(html[:4096])) is not None:
        candidatos.append(meta.group(1).decode("ascii", "ignore"))
    for codificacion in [*candidatos, "utf-8"]:
        if not codificacion:
            continue
        try:
            return html.decode(codificacion)
        except (LookupError, UnicodeDecodeError):
            continue
    return html.decode("cp1252", errors="replace")


def extraer(html: bytes, url_final: str, min_caracteres: int, charset: str | None = None) -> Extraccion:
    """El contenido principal de la pagina, o SinContenido si no lo hay."""
    html = decodificar(html, charset)
    markdown = trafilatura.extract(
        html,
        url=url_final,
        output_format="markdown",
        include_links=True,
        include_tables=True,
        include_formatting=True,
        include_images=False,
        include_comments=False,
    )
    texto = _MARCAS.sub(" ", markdown or "")
    if not markdown or len(" ".join(texto.split())) < min_caracteres:
        raise SinContenido(
            "No se ha encontrado contenido util en la pagina. Puede estar vacia o "
            "necesitar JavaScript para mostrarlo, y el extractor no lo ejecuta."
        )

    titulo = titulo_de(html, url_final)
    cuerpo = markdown.strip()
    # Sin un titulo arriba, el documento no tiene seccion raiz: el visor y los
    # fragmentos se quedan sin encabezado (le pasa al BOE, cuyo titulo esta
    # fuera del bloque que trafilatura reconoce como contenido).
    if not cuerpo.startswith("#"):
        cuerpo = f"# {titulo}\n\n{cuerpo}"

    return Extraccion(
        titulo=titulo,
        markdown=cuerpo,
        enlaces_no_seguidos=contar_enlaces_no_seguidos(markdown, url_final),
    )


def titulo_de(html: str, url_final: str) -> str:
    """El titulo de la pagina.

    Primero el <title>, sin el sufijo del sitio: es lo que el autor dice que
    es la pagina. El de trafilatura sale del primer <h1>, que en muchos
    sitios (el BOE) es el rotulo del sitio y no el del documento. Si no hay
    ninguno, la URL.
    """
    bruto = ""
    if html.strip():
        try:
            bruto = lxml_html.fromstring(html).findtext(".//title") or ""
        except (ValueError, lxml_html.etree.ParserError):
            bruto = ""
    titulo = " ".join(bruto.split())
    sin_sufijo = _SUFIJO_SITIO.sub("", titulo)
    if len(sin_sufijo) >= 10:
        titulo = sin_sufijo
    if not titulo:
        metadatos = trafilatura.extract_metadata(html, default_url=url_final)
        titulo = (metadatos.title or "").strip() if metadatos else ""
    if not titulo:
        partes = urlsplit(url_final)
        titulo = f"{partes.netloc}{partes.path}".rstrip("/")
    return titulo
