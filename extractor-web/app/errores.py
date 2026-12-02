class ErrorExtraccion(Exception):
    """Un desenlace que no es una pagina extraida. Se responde como
    {"codigo", "detalle", ...extra} con su codigo HTTP."""

    estado: int = 500
    codigo: str = "error"

    def __init__(self, detalle: str, **extra) -> None:
        super().__init__(detalle)
        self.detalle = detalle
        self.extra = extra


class UrlInvalida(ErrorExtraccion):
    estado, codigo = 400, "url-invalida"


class DestinoProhibido(ErrorExtraccion):
    estado, codigo = 403, "destino-prohibido"


class DemasiadoGrande(ErrorExtraccion):
    estado, codigo = 413, "demasiado-grande"


class TipoNoSoportado(ErrorExtraccion):
    """Ni HTML ni un fichero de los que se indexan (una imagen, un video)."""

    estado, codigo = 415, "tipo-no-soportado"


class SinContenido(ErrorExtraccion):
    estado, codigo = 422, "sin-contenido"


class ErrorOrigen(ErrorExtraccion):
    estado, codigo = 502, "error-origen"


class DemasiadasRedirecciones(ErrorExtraccion):
    estado, codigo = 502, "demasiadas-redirecciones"


class TiempoAgotado(ErrorExtraccion):
    estado, codigo = 504, "tiempo-agotado"
