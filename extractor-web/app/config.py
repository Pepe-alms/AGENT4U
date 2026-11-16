from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Limites del extractor. Prefijo EXTRACTOR_ (EXTRACTOR_TIEMPO_S=15...)."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="EXTRACTOR_", extra="ignore")

    # Tiempo total para descargar la pagina, redirecciones incluidas.
    tiempo_s: float = 15.0
    # Tamaño maximo de la respuesta. Se corta al pasarlo, sin descargar el resto.
    max_bytes: int = 10 * 1024 * 1024
    # Lo que no es HTML (un PDF, un DOCX) se entrega tal cual para que el
    # backend lo convierta como un fichero subido: mismo limite que las subidas
    # (APP_UPLOAD_MAX_BYTES) y mas tiempo, que un PDF de 50 MB no baja en 15 s.
    max_bytes_fichero: int = 50 * 1024 * 1024
    tiempo_fichero_s: float = 120.0
    # Saltos de redireccion que se siguen; cada uno se valida como la URL original.
    max_redirecciones: int = 5
    # Por debajo de esto, lo extraido no se considera contenido util: suele ser
    # el aviso de "activa JavaScript" de una pagina que se pinta en el navegador.
    min_caracteres: int = 200
    user_agent: str = "Agent4U-extractor/0.1 (+https://github.com/Pepe-alms/AGENT4U)"


@lru_cache
def get_settings() -> Settings:
    return Settings()
