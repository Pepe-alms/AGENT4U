"""Endpoints de app/api/routers/indexation.py.

Tras la migracion a cola, los POST devuelven 202 con un job_id en vez de
esperar a que termine la indexacion. La logica de ingesta esta cubierta en
tests/integration/test_indexacion.py; aqui solo se comprueba la
traduccion a codigos HTTP y que los ficheros quedan en su sitio.
"""
import uuid
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.db.crud import document as document_crud



def test_documento_nuevo_devuelve_202_con_job_id(client, cuerpo_indexar):
    respuesta = client.post("/indexar", json=cuerpo_indexar)

    assert respuesta.status_code == 202
    cuerpo = respuesta.json()
    assert cuerpo["status"] == "en-cola"
    uuid.UUID(cuerpo["job_id"])


def test_origen_duplicado_devuelve_409(client, db, cuerpo_indexar):
    document_crud.crear_documento(db, cuerpo_indexar["file_path"], "manual.pdf", "pdf", 10)

    respuesta = client.post("/indexar", json=cuerpo_indexar)

    assert respuesta.status_code == 409
    assert "ya está indexado" in respuesta.json()["detail"]


def test_cuerpo_incompleto_devuelve_422(client):
    respuesta = client.post("/indexar", json={"name": "manual.pdf"})

    assert respuesta.status_code == 422


def test_indexar_url_devuelve_202_con_tipo_url(client, db):
    respuesta = client.post("/indexar-url", json={"url": "https://ejemplo.com/doc", "size": 5})

    assert respuesta.status_code == 202
    cuerpo = respuesta.json()
    uuid.UUID(cuerpo["job_id"])

    doc = document_crud.listar_documentos(db)[0]
    assert doc.type == "url"
    assert doc.origin == "https://ejemplo.com/doc"
    assert doc.state == "en-cola"


def test_cola_llena_devuelve_429(client, monkeypatch, cuerpo_indexar):
    monkeypatch.setattr(get_settings(), "index_max_concurrentes", 0)
    monkeypatch.setattr(get_settings(), "index_max_en_cola", 0)

    respuesta = client.post("/indexar", json=cuerpo_indexar)

    assert respuesta.status_code == 429
    assert respuesta.headers["retry-after"] == "120"


# ---------------------------------------------------------------------------
# POST /indexar-fichero
# ---------------------------------------------------------------------------

def _subir(client, nombre, contenido):
    return client.post(
        "/indexar-fichero",
        files={"fichero": (nombre, contenido, "application/pdf")},
    )


def _guardados(carpeta, nombre) -> list[Path]:
    """Donde acabo un fichero subido: uploads/<huella>/<nombre>."""
    return list(carpeta.glob(f"*/{nombre}"))


def _restos(carpeta) -> list[Path]:
    return list(carpeta.glob("*.parcial"))


def test_un_fichero_valido_se_guarda_entero_y_sin_restos(client, carpeta_subidas):
    respuesta = _subir(client, "manual.pdf", b"x" * 5000)

    assert respuesta.status_code == 202
    cuerpo = respuesta.json()
    uuid.UUID(cuerpo["job_id"])
    assert cuerpo["status"] == "en-cola"
    assert "ruta" in cuerpo

    [guardado] = _guardados(carpeta_subidas, "manual.pdf")
    assert guardado.read_bytes() == b"x" * 5000
    assert cuerpo["ruta"] == str(guardado)
    assert _restos(carpeta_subidas) == []


def test_un_fichero_demasiado_grande_no_deja_nada_en_la_ruta_definitiva(
    client, carpeta_subidas, monkeypatch
):
    monkeypatch.setattr(get_settings(), "upload_max_bytes", 1000)

    respuesta = _subir(client, "grande.pdf", b"x" * 5000)

    assert respuesta.status_code == 413
    assert _guardados(carpeta_subidas, "grande.pdf") == []
    assert _restos(carpeta_subidas) == []


def test_un_fichero_vacio_no_deja_restos(client, carpeta_subidas):
    respuesta = _subir(client, "vacio.pdf", b"")

    assert respuesta.status_code == 400
    assert _guardados(carpeta_subidas, "vacio.pdf") == []
    assert _restos(carpeta_subidas) == []


def test_un_nombre_con_ruta_se_queda_en_la_carpeta_de_subidas(client, carpeta_subidas):
    respuesta = _subir(client, "../../fuera.pdf", b"x" * 5000)

    assert respuesta.status_code == 202
    assert len(_guardados(carpeta_subidas, "fuera.pdf")) == 1
    assert not (carpeta_subidas.parent / "fuera.pdf").exists()


def test_la_ruta_definitiva_aparece_de_una_vez_y_ya_completa(
    client, carpeta_subidas, monkeypatch
):
    import os as _os

    import app.api.routers.indexation as router

    visto = {}
    real = _os.replace

    def espiar(origen, destino):
        visto["contenido_del_parcial"] = Path(origen).read_bytes()
        visto["la_definitiva_ya_existia"] = Path(destino).exists()
        return real(origen, destino)

    monkeypatch.setattr(router, "TROZO_BYTES", 512)
    monkeypatch.setattr(_os, "replace", espiar)

    respuesta = _subir(client, "entero.pdf", b"y" * 5000)

    assert respuesta.status_code == 202
    assert visto["contenido_del_parcial"] == b"y" * 5000
    assert visto["la_definitiva_ya_existia"] is False


def test_cola_llena_borra_el_fichero_subido(client, carpeta_subidas, monkeypatch):
    """Si la cola esta llena, el fichero que se acaba de subir se borra."""
    monkeypatch.setattr(get_settings(), "index_max_concurrentes", 0)
    monkeypatch.setattr(get_settings(), "index_max_en_cola", 0)

    respuesta = _subir(client, "rechazado.pdf", b"x" * 5000)

    assert respuesta.status_code == 429
    assert _guardados(carpeta_subidas, "rechazado.pdf") == []
    assert _restos(carpeta_subidas) == []


# ---------------------------------------------------------------------------
# Nivel 1: el mismo fichero (mismos bytes)
# ---------------------------------------------------------------------------

def test_el_mismo_fichero_con_otro_nombre_se_rechaza_diciendo_con_cual_coincide(
    client, carpeta_subidas, db
):
    primero = _subir(client, "original.pdf", b"mismos bytes" * 100)
    original = document_crud.listar_documentos(db)[0]

    respuesta = _subir(client, "copia-renombrada.pdf", b"mismos bytes" * 100)

    assert primero.status_code == 202
    assert respuesta.status_code == 409
    cuerpo = respuesta.json()
    assert cuerpo["motivo"] == "mismo-fichero"
    assert cuerpo["duplicado_de"] == {"id": original.id, "name": "original.pdf", "state": "en-cola"}
    assert "original.pdf" in cuerpo["detail"]
    # Ni fila, ni fichero, ni restos del rechazado.
    assert len(document_crud.listar_documentos(db)) == 1
    assert _guardados(carpeta_subidas, "copia-renombrada.pdf") == []
    assert _restos(carpeta_subidas) == []


def test_el_hash_del_fichero_se_guarda_en_el_documento(client, db):
    import hashlib

    _subir(client, "a.pdf", b"contenido a")

    assert document_crud.listar_documentos(db)[0].hash_content == hashlib.sha256(b"contenido a").hexdigest()


def test_mismo_nombre_con_distinto_contenido_se_aceptan_los_dos_sin_pisarse(
    client, carpeta_subidas, db
):
    """Antes el segundo sobrescribia el fichero del primero y acababa en 409."""
    primero = _subir(client, "manual.pdf", b"version uno")
    segundo = _subir(client, "manual.pdf", b"version dos")

    assert primero.status_code == 202
    assert segundo.status_code == 202
    guardados = sorted(p.read_bytes() for p in _guardados(carpeta_subidas, "manual.pdf"))
    assert guardados == [b"version dos", b"version uno"]
    assert [d.name for d in document_crud.listar_documentos(db)] == ["manual.pdf", "manual.pdf"]


def test_indexar_una_ruta_con_el_mismo_fichero_que_uno_subido_se_rechaza(
    client, db, fichero_local
):
    _subir(client, "subido.pdf", fichero_local.read_bytes())

    respuesta = client.post("/indexar", json={"file_path": str(fichero_local), "type": "pdf"})

    assert respuesta.status_code == 409
    assert respuesta.json()["duplicado_de"]["name"] == "subido.pdf"


def test_indexar_una_ruta_que_no_existe_responde_400_sin_encolar(client, db):
    respuesta = client.post("/indexar", json={"file_path": "/no/existe.pdf", "type": "pdf"})

    assert respuesta.status_code == 400
    assert document_crud.listar_documentos(db) == []


@pytest.mark.parametrize(
    "url", ["https://example.com/manual.pdf", "http://example.com", " HTTPS://example.com/x "]
)
def test_indexar_una_url_como_ruta_responde_400_y_dice_que_se_usa_indexar_url(client, db, url):
    respuesta = client.post("/indexar", json={"file_path": url, "type": "pdf"})

    assert respuesta.status_code == 400
    assert "/indexar-url" in respuesta.json()["detail"]
    assert document_crud.listar_documentos(db) == []


# ---------------------------------------------------------------------------
# Nivel 1 con un documento en error: se reintenta, no se rechaza
# ---------------------------------------------------------------------------

def _en_error(db, origen, contenido: bytes, nombre="roto.pdf"):
    import hashlib

    doc = document_crud.crear_documento(db, origen, nombre, "pdf", len(contenido))
    doc.hash_content = hashlib.sha256(contenido).hexdigest()
    document_crud.marcar_error(db, doc, "Docling no pudo con el")
    return doc


def test_volver_a_subir_el_fichero_de_un_documento_en_error_lo_reintenta(client, db, carpeta_subidas):
    from app.api.main import app

    roto = _en_error(db, "/uploads/abc/roto.pdf", b"fichero que fallo")

    respuesta = _subir(client, "roto.pdf", b"fichero que fallo")

    assert respuesta.status_code == 202
    [doc] = document_crud.listar_documentos(db)
    db.refresh(doc)
    assert doc.id == roto.id
    assert (doc.state, doc.error_message) == ("en-cola", None)
    assert doc.job_id == respuesta.json()["job_id"]
    # Apunta al fichero recien subido, que si existe.
    assert doc.origin == respuesta.json()["ruta"]
    assert [t["job_id"] for t in app.state.cola.trabajos] == [doc.job_id]


def test_reintentar_con_otro_nombre_actualiza_el_nombre_del_documento(client, db, carpeta_subidas):
    roto = _en_error(db, "/uploads/abc/roto.pdf", b"mismos bytes")

    respuesta = _subir(client, "corregido.pdf", b"mismos bytes")

    assert respuesta.status_code == 202
    db.refresh(roto)
    assert roto.name == "corregido.pdf"
    assert roto.origin.endswith("/corregido.pdf")


def test_indexar_por_ruta_el_fichero_de_un_documento_en_error_lo_reintenta(client, db, fichero_local):
    roto = _en_error(db, str(fichero_local), fichero_local.read_bytes(), nombre="manual.pdf")

    respuesta = client.post("/indexar", json={"file_path": str(fichero_local), "type": "pdf"})

    assert respuesta.status_code == 202
    db.refresh(roto)
    assert roto.state == "en-cola"
    assert len(document_crud.listar_documentos(db)) == 1


def test_si_ademas_hay_uno_sano_con_ese_fichero_se_rechaza_contra_el_sano(client, db, carpeta_subidas):
    _en_error(db, "/uploads/abc/roto.pdf", b"mismo fichero")
    _subir(client, "sano.pdf", b"otro")  # para que el id del sano no sea el primero
    sano = document_crud.crear_documento(db, "/uploads/def/sano.pdf", "sano.pdf", "pdf", 1)
    import hashlib
    sano.hash_content = hashlib.sha256(b"mismo fichero").hexdigest()
    db.commit()

    respuesta = _subir(client, "otra-vez.pdf", b"mismo fichero")

    assert respuesta.status_code == 409
    assert respuesta.json()["duplicado_de"]["id"] == sano.id


def test_al_reintentar_con_otro_nombre_se_borra_la_subida_anterior(client, db, carpeta_subidas):
    viejo = carpeta_subidas / "abcdef0123456789" / "roto.pdf"
    viejo.parent.mkdir(parents=True)
    viejo.write_bytes(b"mismos bytes")
    roto = _en_error(db, str(viejo), b"mismos bytes")

    respuesta = _subir(client, "corregido.pdf", b"mismos bytes")

    assert respuesta.status_code == 202
    assert not viejo.exists()
    db.refresh(roto)
    assert Path(roto.origin).read_bytes() == b"mismos bytes"


# ---------------------------------------------------------------------------
# POST /indexar-url: identidad por URL normalizada y actualizaciones
# ---------------------------------------------------------------------------

def test_la_url_se_guarda_normalizada(client, db):
    respuesta = client.post("/indexar-url", json={"url": "https://Ejemplo.com/doc?utm_source=x&id=3#arriba"})

    assert respuesta.status_code == 202
    assert respuesta.json()["actualiza"] is None
    assert document_crud.listar_documentos(db)[0].origin == "https://ejemplo.com/doc?id=3"


def _indexada(db, url="https://ejemplo.com/doc"):
    doc = document_crud.crear_documento(db, url, "Una página", "url", None)
    document_crud.marcar_indexado(db, doc, 4)
    return doc


def test_volver_a_indexar_una_url_indexada_la_actualiza(client, db):
    from app.api.main import app

    doc = _indexada(db)

    respuesta = client.post("/indexar-url", json={"url": "https://ejemplo.com/doc#otra-seccion"})

    assert respuesta.status_code == 202
    assert respuesta.json()["actualiza"] == doc.id
    [trabajo] = app.state.cola.trabajos
    assert (trabajo["file_path"], trabajo["reemplaza"]) == ("https://ejemplo.com/doc", doc.id)
    # La version nueva convive con la anterior hasta quedar indexada.
    version = next(d for d in document_crud.listar_documentos(db) if d.id != doc.id)
    assert version.origin.startswith("https://ejemplo.com/doc#version-")
    assert version.name == "Una página"


def test_dos_actualizaciones_a_la_vez_de_la_misma_url_no(client, db):
    _indexada(db)
    client.post("/indexar-url", json={"url": "https://ejemplo.com/doc"})

    respuesta = client.post("/indexar-url", json={"url": "https://ejemplo.com/doc"})

    assert respuesta.status_code == 409
    assert "actualizando" in respuesta.json()["detail"]


def test_una_url_en_error_se_reintenta_sobre_el_mismo_documento(client, db):
    doc = document_crud.crear_documento(db, "https://ejemplo.com/doc", "x", "url", None)
    document_crud.marcar_error(db, doc, "La pagina respondio con un error 503.")

    respuesta = client.post("/indexar-url", json={"url": "https://ejemplo.com/doc"})

    assert respuesta.status_code == 202
    db.refresh(doc)
    assert (doc.state, doc.error_message) == ("en-cola", None)
    assert len(document_crud.listar_documentos(db)) == 1


def test_una_url_que_aun_se_esta_indexando_responde_409(client, db):
    client.post("/indexar-url", json={"url": "https://ejemplo.com/doc"})

    respuesta = client.post("/indexar-url", json={"url": "https://ejemplo.com/doc"})

    assert respuesta.status_code == 409
