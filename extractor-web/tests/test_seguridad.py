"""Solo http/https y solo IP publicas: cada rechazo, sin tocar la red."""
import pytest

from app.errores import DestinoProhibido, UrlInvalida
from app.seguridad import es_publica, validar
from tests.conftest import PUBLICA, resolvedor


@pytest.mark.parametrize("url", [
    "ftp://servidor.example/fichero",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "gopher://servidor.example/",
    "servidor.example/sin-esquema",
])
def test_solo_http_y_https(url):
    with pytest.raises(UrlInvalida):
        validar(url, resolvedor({}))


def test_una_url_con_usuario_y_contrasena_se_rechaza():
    with pytest.raises(UrlInvalida):
        validar("https://usuario:clave@servidor.example/", resolvedor({}))


@pytest.mark.parametrize("ip", [
    "10.0.0.5", "172.16.3.4", "192.168.1.10",   # privadas
    "127.0.0.1", "::1",                          # loopback
    "169.254.169.254", "fe80::1",                # link-local (metadatos de la nube)
    "240.0.0.1", "100.64.0.1",                   # reservada, CGNAT
    "0.0.0.0", "224.0.0.1",                      # sin especificar, multicast
    "::ffff:10.0.0.1",                           # IPv4 privada dentro de IPv6
])
def test_un_nombre_que_resuelve_a_una_ip_interna_se_rechaza(ip):
    with pytest.raises(DestinoProhibido):
        validar("https://interno.example/", resolvedor({"interno.example": [ip]}))


@pytest.mark.parametrize("url", ["http://127.0.0.1:6379/", "http://[::1]/", "http://169.254.169.254/latest/meta-data/"])
def test_una_ip_interna_escrita_en_la_url_se_rechaza_sin_resolver(url):
    resolver = resolvedor({})
    with pytest.raises(DestinoProhibido):
        validar(url, resolver)
    assert resolver.preguntados == []


def test_basta_una_ip_interna_entre_varias_para_rechazarla():
    """No se controla cual de las IP elegiria la conexion."""
    with pytest.raises(DestinoProhibido):
        validar("https://mixto.example/", resolvedor({"mixto.example": [PUBLICA, "10.0.0.1"]}))


def test_un_nombre_publico_devuelve_la_ip_a_la_que_conectarse():
    assert validar("https://sitio.example:8443/a", resolvedor({})) == ("sitio.example", 8443, PUBLICA)


def test_un_puerto_invalido_se_rechaza():
    with pytest.raises(UrlInvalida):
        validar("https://sitio.example:99999/", resolvedor({}))


def test_es_publica():
    assert es_publica("93.184.216.34")
    assert es_publica("2606:2800:220:1:248:1893:25c8:1946")
    assert not es_publica("192.168.0.1")
