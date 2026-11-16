"""La identidad de un documento de tipo url: la propia URL, normalizada.

Dos formas de escribir la misma pagina (con otro fragmento, con parametros de
campaña, con el host en mayusculas) son el mismo documento: volver a indexarla
es actualizarla, no crear otro.
"""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Parametros que solo dicen de donde vino la visita, no que pagina es.
PARAMETROS_SEGUIMIENTO = {
    "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "yclid", "twclid",
    "igshid", "mc_cid", "mc_eid", "_ga", "_gl", "ref_src", "spm",
}
PREFIJOS_SEGUIMIENTO = ("utm_", "pk_", "mtm_")

# Marca de una version nueva de una URL mientras convive con la anterior: el
# origin es unico y una URL normalizada nunca lleva fragmento, asi que no
# puede chocar con ninguna.
MARCA_VERSION = "#version-"


def _es_seguimiento(nombre: str) -> bool:
    nombre = nombre.lower()
    return nombre in PARAMETROS_SEGUIMIENTO or nombre.startswith(PREFIJOS_SEGUIMIENTO)


def normalizar_url(url: str) -> str:
    """Esquema y servidor en minusculas, sin puerto por defecto, sin fragmento,
    sin parametros de seguimiento y con '/' como ruta minima. El orden del
    resto de parametros se respeta: en algunos sitios importa."""
    partes = urlsplit(url.strip())
    esquema = partes.scheme.lower()
    host = (partes.hostname or "").lower()
    if ":" in host:
        host = f"[{host}]"
    por_defecto = {"http": 80, "https": 443}.get(esquema)
    netloc = host if partes.port in (None, por_defecto) else f"{host}:{partes.port}"
    consulta = urlencode(
        [(k, v) for k, v in parse_qsl(partes.query, keep_blank_values=True) if not _es_seguimiento(k)],
    )
    return urlunsplit((esquema, netloc, partes.path or "/", consulta, ""))


def origen_de_version(url: str, job_id: str) -> str:
    return f"{url}{MARCA_VERSION}{job_id[:8]}"


def url_de_origen(origen: str) -> str:
    """La URL de un origin, sin la marca de version si la lleva."""
    return origen.split(MARCA_VERSION, 1)[0]


def origen_publico(origen: str) -> str:
    """El origin para mostrarlo: sin la marca interna de version si es una
    URL. Una ruta de fichero se deja como esta, aunque su nombre la contenga."""
    return url_de_origen(origen) if origen.startswith(("http://", "https://")) else origen
