"""Descarga UNA pagina, con los limites y comprobaciones de seguridad.

Solo se pide la URL indicada y sus redirecciones: nunca se siguen los enlaces
de la pagina. Lo que no es HTML pero si un fichero de los que se indexan (un
PDF, un DOCX) se descarga igual, con su propio limite de tamaño y de tiempo. Las redirecciones se siguen a mano (no con
`follow_redirects=True`) para validar cada salto antes de conectarse a el.
"""

import asyncio
import ipaddress
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from app.config import Settings
from app.errores import (
    DemasiadasRedirecciones,
    DemasiadoGrande,
    ErrorOrigen,
    TiempoAgotado,
    TipoNoSoportado,
    UrlInvalida,
)
from app.seguridad import Resolver, resolver_sistema, validar

TIPOS_HTML = ("text/html", "application/xhtml+xml")
# Lo que no es HTML y se entrega tal cual, con la extension con que el backend
# lo guarda para convertirlo como un fichero subido.
TIPOS_FICHERO = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "text/markdown": "md",
    "text/x-markdown": "md",
}


@dataclass(frozen=True)
class Descarga:
    url_final: str
    contenido: bytes
    redirecciones: int
    # El Content-Type sin parametros ("text/html", "application/pdf").
    tipo: str = "text/html"
    # None si es una pagina HTML; "pdf", "docx"... si es un fichero.
    extension: str | None = None
    # El de la cabecera Content-Type, si lo trae. Manda sobre el de la pagina.
    charset: str | None = None


def _url_a_la_ip(url: str, ip: str, puerto: int) -> str:
    """La misma URL, pero con la IP ya validada en lugar del nombre."""
    partes = urlsplit(url)
    anfitrion = f"[{ip}]" if isinstance(ipaddress.ip_address(ip), ipaddress.IPv6Address) else ip
    por_defecto = 443 if partes.scheme == "https" else 80
    netloc = anfitrion if puerto == por_defecto else f"{anfitrion}:{puerto}"
    return urlunsplit((partes.scheme, netloc, partes.path or "/", partes.query, ""))


def _cabecera_host(url: str) -> str:
    partes = urlsplit(url)
    host = partes.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    return f"{host}:{partes.port}" if partes.port else host


async def _pedir(
    cliente: httpx.AsyncClient, url: str, ajustes: Settings, resolver: Resolver, plazo: asyncio.Timeout,
) -> Descarga:
    actual = url
    for saltos in range(ajustes.max_redirecciones + 1):
        host, puerto, ip = validar(actual, resolver)
        peticion = cliente.build_request(
            "GET",
            _url_a_la_ip(actual, ip, puerto),
            headers={
                "Host": _cabecera_host(actual),
                "User-Agent": ajustes.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,application/pdf;q=0.5,*/*;q=0.1",
            },
            # El certificado se comprueba contra el nombre, no contra la IP.
            extensions={"sni_hostname": host} if actual.startswith("https:") else {},
        )
        respuesta = await cliente.send(peticion, stream=True)
        try:
            if respuesta.is_redirect:
                destino = respuesta.headers.get("location")
                if not destino:
                    raise ErrorOrigen("El servidor redirige sin decir a donde.", estado_origen=respuesta.status_code)
                # Relativa o absoluta: se resuelve contra la URL de este salto,
                # y la validara la siguiente vuelta antes de conectarse.
                actual = urljoin(actual, destino)
                continue

            if respuesta.status_code >= 400:
                raise ErrorOrigen(
                    f"La pagina respondio con un error {respuesta.status_code}.",
                    estado_origen=respuesta.status_code,
                )

            # Sin Content-Type se trata como HTML: es lo que hacen los navegadores.
            tipo = respuesta.headers.get("content-type", "").split(";")[0].strip().lower() or "text/html"
            extension = TIPOS_FICHERO.get(tipo)
            if tipo in TIPOS_HTML:
                limite, que = ajustes.max_bytes, "La pagina"
            elif extension is not None:
                limite, que = ajustes.max_bytes_fichero, "El fichero"
                # El plazo total pasa a ser el de los ficheros, contado desde
                # el principio, no desde aqui.
                plazo.reschedule(plazo.when() - ajustes.tiempo_s + max(ajustes.tiempo_s, ajustes.tiempo_fichero_s))
            else:
                raise TipoNoSoportado(
                    f"La URL no devuelve una pagina HTML ni un documento que se pueda indexar, sino '{tipo}'.",
                    content_type=tipo, url_final=actual,
                )

            declarado = respuesta.headers.get("content-length")
            if declarado and declarado.isdigit() and int(declarado) > limite:
                raise DemasiadoGrande(f"{que} ocupa mas de {limite} bytes.")

            trozos, leidos = [], 0
            async for trozo in respuesta.aiter_bytes():
                leidos += len(trozo)
                if leidos > limite:
                    raise DemasiadoGrande(f"{que} ocupa mas de {limite} bytes.")
                trozos.append(trozo)
            return Descarga(
                url_final=actual, contenido=b"".join(trozos), redirecciones=saltos,
                tipo=tipo, extension=extension, charset=respuesta.charset_encoding,
            )
        finally:
            await respuesta.aclose()

    raise DemasiadasRedirecciones(f"La pagina redirige mas de {ajustes.max_redirecciones} veces.")


async def descargar(
    url: str,
    ajustes: Settings,
    resolver: Resolver = resolver_sistema,
    transporte: httpx.AsyncBaseTransport | None = None,
) -> Descarga:
    """Descarga la pagina (o el fichero) de `url`. El tiempo limite cubre
    todo, redirecciones incluidas, no cada peticion por separado."""
    # trust_env=False: un proxy de las variables de entorno se conectaria al
    # nombre por su cuenta y se saltaria la comprobacion de la IP.
    async with httpx.AsyncClient(
        transport=transporte, follow_redirects=False, trust_env=False, timeout=ajustes.tiempo_s,
    ) as cliente:
        try:
            async with asyncio.timeout(ajustes.tiempo_s) as plazo:
                return await _pedir(cliente, url, ajustes, resolver, plazo)
        except (TimeoutError, httpx.TimeoutException) as e:
            raise TiempoAgotado(
                f"La descarga no termino a tiempo ({ajustes.tiempo_s:g} s para una pagina, "
                f"{ajustes.tiempo_fichero_s:g} s para un documento)."
            ) from e
        except httpx.HTTPError as e:
            raise ErrorOrigen(f"No se pudo descargar la pagina: {e}.") from e
        except UnicodeError as e:
            raise UrlInvalida(f"La URL no es valida: {e}.") from e
