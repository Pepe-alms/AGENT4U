import pytest

from app.schema import schema


@pytest.mark.asyncio
async def test_ajustes_devuelve_modelos_y_limites(fake_client):
    result = await schema.execute(
        "{ ajustes { modelos max_fragmentos_defecto max_fragmentos_tope max_indexaciones_en_vuelo } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    datos = result.data["ajustes"]
    assert datos["modelos"] == ["gemini/gemini-flash-lite-latest"]
    assert datos["max_fragmentos_defecto"] == 10
    assert datos["max_fragmentos_tope"] == 20
    assert datos["max_indexaciones_en_vuelo"] == 5


@pytest.mark.asyncio
async def test_ajustes_permite_pedir_solo_algunos_campos(fake_client):
    result = await schema.execute(
        "{ ajustes { modelos } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert "modelos" in result.data["ajustes"]
    assert "max_fragmentos_defecto" not in result.data["ajustes"]


# ── documentos ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_documentos_devuelve_la_lista(fake_client):
    result = await schema.execute(
        "{ documentos { name state num_chunks } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    docs = result.data["documentos"]
    assert len(docs) == 1
    assert docs[0]["name"] == "cap.pdf"
    assert docs[0]["state"] == "indexado"


@pytest.mark.asyncio
async def test_documentos_lista_vacia(fake_client):
    fake_client.documentos.clear()

    result = await schema.execute(
        "{ documentos { name } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["documentos"] == []


# ── trabajo ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_trabajo_encontrado(fake_client):
    result = await schema.execute(
        '{ trabajo(job_id: "abc-123") { job_id status name } }',
        context_value={"client": fake_client},
    )

    assert result.errors is None
    trabajo = result.data["trabajo"]
    assert trabajo["job_id"] == "abc-123"
    assert trabajo["status"] == "indexado"


@pytest.mark.asyncio
async def test_trabajo_no_encontrado_devuelve_null(fake_client):
    result = await schema.execute(
        '{ trabajo(job_id: "no-existe") { job_id } }',
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["trabajo"] is None


# ── conversaciones ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_conversaciones_devuelve_la_lista(fake_client):
    result = await schema.execute(
        "{ conversaciones { id titulo } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    convs = result.data["conversaciones"]
    assert len(convs) == 1
    assert convs[0]["titulo"] == "Teorema CAP"


# ── conversacion ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_conversacion_encontrada_con_mensajes(fake_client):
    result = await schema.execute(
        "{ conversacion(id: 54321) { id titulo mensajes { id } } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    conv = result.data["conversacion"]
    assert conv["id"] == 54321
    assert conv["mensajes"] == []


@pytest.mark.asyncio
async def test_conversacion_no_encontrada_devuelve_null(fake_client):
    result = await schema.execute(
        "{ conversacion(id: 99999) { id } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["conversacion"] is None


# ── salud ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_salud_combina_backend_y_qdrant(fake_client):
    result = await schema.execute(
        "{ salud { backend qdrant { status coleccion existe } } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    salud = result.data["salud"]
    assert salud["backend"] == "ok"
    assert salud["qdrant"]["status"] == "ok"
    assert salud["qdrant"]["coleccion"] == "Agent4U"


# ── contenido_documento ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_contenido_documento_devuelve_markdown_y_documento(fake_client):
    result = await schema.execute(
        "{ contenido_documento(id: 1) { markdown paginas documento { id name } } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    datos = result.data["contenido_documento"]
    assert datos["documento"] == {"id": 1, "name": "cap.pdf"}
    assert datos["markdown"].endswith("# CAP")
    assert datos["paginas"] == 1


@pytest.mark.asyncio
async def test_contenido_de_un_documento_inexistente_devuelve_null(fake_client):
    result = await schema.execute(
        "{ contenido_documento(id: 99) { markdown } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["contenido_documento"] is None


@pytest.mark.asyncio
async def test_contenido_sin_guardar_es_un_error_409_distinto_de_no_existir(fake_client):
    fake_client.sin_contenido.add(1)

    result = await schema.execute(
        "{ contenido_documento(id: 1) { markdown } }",
        context_value={"client": fake_client},
    )

    assert result.errors[0].extensions["status"] == 409
    assert "no tiene contenido" in result.errors[0].message


# ── fuentes con documento_id ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_las_fuentes_de_un_mensaje_traen_documento_id_si_lo_hay(fake_client):
    """Los mensajes guardados desde que el backend envia documento_id lo
    traen, y los anteriores no: los dos tienen que poder leerse."""
    fuente = {"nombre": "cap.pdf", "origen": "/docs/cap.pdf", "headings": [], "paginas": [7],
              "texto": "CAP dice", "score": 1.0, "subconsulta": ""}
    fake_client.mensajes = [
        {"id": 1, "rol": "assistant", "contenido": "a", "creado_en": "2026-01-01T00:00:00",
         "fuentes": [{**fuente, "documento_id": 3}]},
        {"id": 2, "rol": "assistant", "contenido": "b", "creado_en": "2026-01-01T00:00:00",
         "fuentes": [fuente]},
    ]

    result = await schema.execute(
        "{ conversacion(id: 54321) { mensajes { fuentes { documento_id } } } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    mensajes = result.data["conversacion"]["mensajes"]
    assert [m["fuentes"][0]["documento_id"] for m in mensajes] == [3, None]


@pytest.mark.asyncio
async def test_documentos_traen_los_campos_de_deduplicacion(fake_client):
    fake_client.documentos.append({
        **fake_client.documentos[0], "id": 2, "name": "cap-v2.pdf", "state": "pendiente-decision",
        "parecido_a": 1, "pct_nuevo_en_antiguo": 0.8, "pct_antiguo_en_nuevo": 0.95, "duplicado_de": None,
    })

    result = await schema.execute(
        "{ documentos { id state duplicado_de parecido_a pct_nuevo_en_antiguo pct_antiguo_en_nuevo } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["documentos"][1] == {
        "id": 2, "state": "pendiente-decision", "duplicado_de": None,
        "parecido_a": 1, "pct_nuevo_en_antiguo": 0.8, "pct_antiguo_en_nuevo": 0.95,
    }


@pytest.mark.asyncio
async def test_trabajo_pendiente_trae_su_documento_y_el_relacionado(fake_client):
    fake_client.trabajos["pend-1"] = {
        "job_id": "pend-1", "status": "pendiente-decision", "origin": "/docs/v2.pdf", "name": "v2.pdf",
        "num_chunks": 0, "error_message": None, "documento_id": 7,
        "relacionado": {"id": 1, "name": "cap.pdf", "state": "indexado"},
        "pct_nuevo_en_antiguo": 0.75, "pct_antiguo_en_nuevo": 0.9,
    }

    result = await schema.execute(
        '{ trabajo(job_id: "pend-1") { documento_id relacionado { id name } pct_nuevo_en_antiguo pct_antiguo_en_nuevo } }',
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["trabajo"] == {
        "documento_id": 7, "relacionado": {"id": 1, "name": "cap.pdf"},
        "pct_nuevo_en_antiguo": 0.75, "pct_antiguo_en_nuevo": 0.9,
    }


@pytest.mark.asyncio
async def test_documentos_url_traen_su_alcance(fake_client):
    fake_client.documentos.append({
        **fake_client.documentos[0], "id": 2, "origin": "https://s.example/p", "name": "Una página",
        "type": "url", "alcance": "una-pagina", "enlaces_no_seguidos": 23, "sin_cambios": False,
    })

    result = await schema.execute(
        "{ documentos { id alcance enlaces_no_seguidos sin_cambios } }",
        context_value={"client": fake_client},
    )

    assert result.errors is None
    assert result.data["documentos"] == [
        {"id": 1, "alcance": None, "enlaces_no_seguidos": None, "sin_cambios": False},
        {"id": 2, "alcance": "una-pagina", "enlaces_no_seguidos": 23, "sin_cambios": False},
    ]


@pytest.mark.asyncio
async def test_el_trabajo_de_una_url_sin_cambios_lo_dice(fake_client):
    fake_client.trabajos["upd-1"] = {
        "job_id": "upd-1", "status": "indexado", "origin": "https://s.example/p", "name": "Una página",
        "num_chunks": 4, "error_message": None, "documento_id": 2, "relacionado": None,
        "pct_nuevo_en_antiguo": None, "pct_antiguo_en_nuevo": None,
        "alcance": "una-pagina", "enlaces_no_seguidos": 23, "sin_cambios": True,
    }

    result = await schema.execute(
        '{ trabajo(job_id: "upd-1") { status alcance enlaces_no_seguidos sin_cambios } }',
        context_value={"client": fake_client},
    )

    assert result.data["trabajo"] == {
        "status": "indexado", "alcance": "una-pagina", "enlaces_no_seguidos": 23, "sin_cambios": True,
    }
