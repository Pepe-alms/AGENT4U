import pytest

from app.clients.port import BackendHttpError


class FakeBackendClient:
    """Doble del backend para los tests del gateway. Sin red, sin Docker."""

    def __init__(self) -> None:
        self.documentos: list[dict] = [
            {
                "id": 1,
                "origin": "/docs/cap.pdf",
                "name": "cap.pdf",
                "type": "pdf",
                "size": 1024,
                "created_at": "2026-01-01T00:00:00",
                "state": "indexado",
                "num_chunks": 12,
                "error_message": None,
            },
        ]
        self.conversaciones: list[dict] = [
            {
                "id": 54321,
                "titulo": "Teorema CAP",
                "creada_en": "2026-01-01T00:00:00",
                "actualizada_en": "2026-01-02T00:00:00",
            },
        ]
        self.trabajos: dict[str, dict] = {
            "abc-123": {
                "job_id": "abc-123",
                "status": "indexado",
                "origin": "/docs/cap.pdf",
                "name": "cap.pdf",
                "num_chunks": 12,
                "error_message": None,
            },
        }
        self.cupo_lleno = False
        # Ids de documentos que existen pero no tienen contenido guardado.
        self.sin_contenido: set[int] = set()
        self.mensajes: list[dict] = []

    # ── ajustes ──────────────────────────────────────────────────────

    async def obtener_ajustes(self) -> dict:
        return {
            "modelos": ["gemini/gemini-flash-lite-latest"],
            "max_fragmentos_defecto": 10,
            "max_fragmentos_tope": 20,
            "max_indexaciones_en_vuelo": 5,
        }

    # ── documentos ───────────────────────────────────────────────────

    async def obtener_documentos(self) -> list[dict]:
        return list(self.documentos)

    async def eliminar_documento(self, id: int) -> dict:
        for i, d in enumerate(self.documentos):
            if d["id"] == id:
                self.documentos.pop(i)
                return {"status": "eliminado", "id": id, "documento": d["name"]}
        raise BackendHttpError(404, "Documento no encontrado.")

    async def resolver_documento(self, id: int, accion: str) -> dict:
        documento = next((d for d in self.documentos if d["id"] == id), None)
        if documento is None:
            raise BackendHttpError(404, f"No existe ningun documento con id {id}.")
        if documento["state"] != "pendiente-decision":
            raise BackendHttpError(409, f"El documento {id} no esta pendiente de decision.")
        if accion == "descartar":
            self.documentos.remove(documento)
            return {"id": id, "accion": accion, "status": "descartado", "job_id": None, "reemplaza": None}
        reemplaza = documento["parecido_a"] if accion == "reemplazar" else None
        return {"id": id, "accion": accion, "status": "en-cola", "job_id": "fake-job-3", "reemplaza": reemplaza}

    async def obtener_contenido_documento(self, id: int) -> dict | None:
        for d in self.documentos:
            if d["id"] == id:
                if id in self.sin_contenido:
                    raise BackendHttpError(409, f"El documento {id} no tiene contenido guardado.")
                return {"documento": d, "markdown": "<!-- pagina 1 -->\n\n# CAP", "paginas": 1}
        return None

    # ── trabajos ─────────────────────────────────────────────────

    async def obtener_trabajo(self, job_id: str) -> dict | None:
        return self.trabajos.get(job_id)

    # ── indexacion ───────────────────────────────────────────────────

    async def indexar(self, file_path: str, type: str, size: int | None) -> dict:
        if self.cupo_lleno:
            raise BackendHttpError(429, "Hay demasiados trabajos en cola o ejecutandose.")
        if any(d["origin"] == file_path for d in self.documentos):
            raise BackendHttpError(409, "Ya existe")
        if file_path == "/docs/copia-de-cap.pdf":
            raise BackendHttpError(
                409, "Es exactamente el mismo fichero que 'cap.pdf' (id 1, indexado).",
                {"motivo": "mismo-fichero", "duplicado_de": {"id": 1, "name": "cap.pdf", "state": "indexado"}},
            )
        return {"job_id": "fake-job-1", "status": "en-cola"}

    async def indexar_url(self, url: str, size: int | None) -> dict:
        if self.cupo_lleno:
            raise BackendHttpError(429, "Hay demasiados trabajos en cola o ejecutandose.")
        if url == "https://existe.com/ya-indexado":
            raise BackendHttpError(409, "Ya existe")
        if url == "https://existe.com/indexada":
            return {"job_id": "fake-job-4", "status": "en-cola", "actualiza": 1}
        return {"job_id": "fake-job-2", "status": "en-cola"}

    # ── conversaciones ───────────────────────────────────────────────

    async def obtener_conversaciones(self) -> list[dict]:
        return list(self.conversaciones)

    async def obtener_conversacion(self, id: int) -> dict | None:
        for c in self.conversaciones:
            if c["id"] == id:
                return {**c, "mensajes": list(self.mensajes)}
        return None

    async def eliminar_conversacion(self, id: int) -> dict:
        for i, c in enumerate(self.conversaciones):
            if c["id"] == id:
                self.conversaciones.pop(i)
                return {"status": "eliminada", "id": id}
        raise BackendHttpError(404, "Conversación no encontrada")

    async def renombrar_conversacion(self, id: int, titulo: str) -> dict:
        for c in self.conversaciones:
            if c["id"] == id:
                c["titulo"] = titulo
                return dict(c)
        raise BackendHttpError(404, "Conversación no encontrada")

    # ── estadisticas ─────────────────────────────────────────────────

    async def obtener_estadisticas(self, dias: int | None, limite: int) -> dict:
        self.estadisticas_pedidas = (dias, limite)
        if dias is not None and dias < 1:
            raise BackendHttpError(422, "Ventana o limite fuera de rango.")
        return {
            "ventana": {"dias": dias, "desde": "2026-11-25T12:00:00" if dias else None,
                        "hasta": "2026-12-02T12:00:00"},
            "documentos": {
                "total": 2, "por_estado": [{"estado": "indexado", "total": 1}, {"estado": "error", "total": 1}],
                "por_tipo": [{"tipo": "fichero", "total": 2, "indexados": 1}],
                "indexados": 1, "fragmentos": 12,
                "primero_indexado": "2026-01-01T00:00:00", "ultimo_indexado": "2026-01-01T00:00:00",
                "lista": [{"id": 1, "nombre": "cap.pdf", "tipo": "fichero", "fragmentos": 12,
                           "indexado_en": "2026-01-01T00:00:00"}],
            },
            "uso": {
                "documentos_recuperados": 2,
                "mas_recuperados": [{"documento_id": 1, "nombre": "cap.pdf", "existe": True, "veces": 3,
                                     "fragmentos": 5, "ultima_vez": "2026-12-01T10:00:00", "score_medio": 4.5}],
                "menos_recuperados": [{"documento_id": None, "nombre": "viejo.pdf", "existe": False, "veces": 1,
                                       "fragmentos": 1, "ultima_vez": "2026-11-30T10:00:00", "score_medio": None}],
            },
            "nunca_recuperados": [],
            "consultas": {"total": 4, "contexto_pobre": 1, "con_reescritura": 2,
                          "registro_desde": "2026-11-20T09:00:00",
                          "pobres_recientes": [{"fecha": "2026-12-01T09:30:00", "pregunta": "¿Qué dice el RGPD?",
                                                "reescrituras": 2, "conversacion_id": 54321}]},
        }

    # ── salud ────────────────────────────────────────────────────────

    async def salud(self) -> dict:
        return {"status": "ok"}

    async def salud_qdrant(self) -> dict:
        return {
            "status": "ok",
            "coleccion": "Agent4U",
            "existe": True,
            "detalle": None,
        }

    # ── ciclo de vida ────────────────────────────────────────────────

    async def close(self) -> None:
        pass


@pytest.fixture
def fake_client():
    return FakeBackendClient()
