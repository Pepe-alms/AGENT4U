"""Dobles para probar el extractor sin red: un resolvedor DNS falso y un
transporte HTTP que contesta lo que cada test necesite."""
import pytest

from app.config import Settings

PUBLICA = "93.184.216.34"


def resolvedor(tabla: dict[str, list[str]]):
    """Un resolvedor que contesta desde una tabla y anota a quien se pregunto."""
    preguntados: list[str] = []

    def resolver(host: str, _puerto: int) -> list[str]:
        preguntados.append(host)
        return tabla.get(host, [PUBLICA])

    resolver.preguntados = preguntados
    return resolver


@pytest.fixture
def ajustes() -> Settings:
    return Settings(tiempo_s=2, max_bytes=50_000, max_redirecciones=3, min_caracteres=50)


PAGINA = (
    "<html><head><title>Guía de instalación | Sitio de ejemplo</title></head><body>"
    "<nav><a href='/'>Inicio</a> <a href='/contacto'>Contacto</a></nav>"
    "<div class='cookies'>Usamos cookies. <a href='/privacidad'>Aceptar</a></div>"
    "<main><article><h1>Guía de instalación</h1>"
    "<p>Párrafo principal con un <a href='/docs/paso-2'>enlace relativo</a> y otro "
    "<a href='https://otro.example/ref'>absoluto</a>. Texto suficiente para que cuente como "
    "contenido real de la página y no como ruido.</p>"
    "<h2>Requisitos</h2><ul><li>Python 3.12</li><li>uv instalado</li></ul>"
    "<table><tr><th>Campo</th><th>Valor</th></tr><tr><td>Puerto</td><td>8090</td></tr></table>"
    "<p>Otro párrafo con <a href='#requisitos'>un ancla</a> y de nuevo "
    "<a href='/docs/paso-2'>el mismo enlace</a>.</p>"
    "</article></main><footer>© 2026 <a href='/aviso-legal'>Aviso legal</a></footer></body></html>"
).encode()
