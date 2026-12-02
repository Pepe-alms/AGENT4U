"""A donde se deja salir al extractor.

Es el unico componente que se conecta a internet con direcciones que escribe
el usuario: sin esto, una URL podria apuntar a Redis, a Qdrant o al servicio
de metadatos de la nube desde dentro de la red de Docker (SSRF).

Reglas: solo http y https, y solo destinos cuyas IP sean TODAS publicas. Se
comprueba la URL pedida y cada salto de redireccion. Y la conexion se hace a
la IP ya comprobada, no al nombre: si se resolviera otra vez al conectar, un
DNS que contestara distinto la segunda vez (DNS rebinding) se colaria.
"""

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlsplit

from app.errores import DestinoProhibido, UrlInvalida

Resolver = Callable[[str, int], list[str]]


def resolver_sistema(host: str, puerto: int) -> list[str]:
    """Todas las IP de un nombre, como las veria el sistema al conectar."""
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)})
    except socket.gaierror as e:
        raise UrlInvalida(f"No se encuentra el servidor '{host}': {e.strerror}.") from e


def es_publica(ip: str) -> bool:
    """Si una IP es de internet: ni privada, ni loopback, ni link-local, ni
    reservada, ni multicast, ni la 0.0.0.0. Una IPv4 dentro de IPv6
    (::ffff:10.0.0.1) se juzga por la IPv4 que lleva."""
    direccion = ipaddress.ip_address(ip.split("%", 1)[0])
    if isinstance(direccion, ipaddress.IPv6Address) and direccion.ipv4_mapped:
        direccion = direccion.ipv4_mapped
    return direccion.is_global and not (
        direccion.is_private or direccion.is_loopback or direccion.is_link_local
        or direccion.is_reserved or direccion.is_multicast or direccion.is_unspecified
    )


def validar(url: str, resolver: Resolver = resolver_sistema) -> tuple[str, int, str]:
    """Comprueba una URL y devuelve (host, puerto, ip) a la que conectarse.

    Lanza UrlInvalida si no es http/https o esta mal formada, y
    DestinoProhibido si alguna de las IP del nombre no es publica: basta con
    una para no ir, porque no se controla cual elegiria la conexion.
    """
    partes = urlsplit(url)
    if partes.scheme not in ("http", "https"):
        raise UrlInvalida(f"Solo se admiten URL http y https, no '{partes.scheme or 'sin esquema'}'.")
    if not partes.hostname:
        raise UrlInvalida("La URL no tiene servidor.")
    if partes.username or partes.password:
        raise UrlInvalida("La URL no puede llevar usuario ni contraseña.")
    try:
        puerto = partes.port or (443 if partes.scheme == "https" else 80)
    except ValueError as e:
        raise UrlInvalida("El puerto de la URL no es valido.") from e

    host = partes.hostname
    try:
        ips = [str(ipaddress.ip_address(host))]
    except ValueError:
        ips = resolver(host, puerto)
    if not ips:
        raise UrlInvalida(f"No se encuentra el servidor '{host}'.")
    prohibidas = [ip for ip in ips if not es_publica(ip)]
    if prohibidas:
        raise DestinoProhibido(
            f"'{host}' apunta a una direccion interna o reservada ({', '.join(prohibidas)}): "
            "el extractor solo lee paginas publicas de internet."
        )
    return host, puerto, ips[0]
