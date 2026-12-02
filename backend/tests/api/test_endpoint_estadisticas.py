"""GET /estadisticas: forma de la respuesta y validacion de la ventana."""
import pytest

from app.db.crud import document as document_crud


def test_sin_datos_responde_200_con_todo_a_cero(client):
    cuerpo = client.get("/estadisticas").json()

    assert set(cuerpo) == {"ventana", "documentos", "uso", "nunca_recuperados", "consultas"}
    assert cuerpo["ventana"]["dias"] is None
    assert cuerpo["documentos"]["total"] == 0
    assert cuerpo["consultas"]["registro_desde"] is None


def test_una_pregunta_cuenta_en_las_estadisticas(client, db):
    """De punta a punta: /preguntar registra y /estadisticas lo lee."""
    # El grafo de conftest entrega un fragmento del documento 3.
    docs = [document_crud.crear_documento(db, f"/docs/{n}.pdf", f"{n}.pdf", "pdf", 1) for n in (1, 2, 3)]
    assert docs[2].id == 3

    with client.stream("POST", "/preguntar", json={"query": "¿Que es CAP?"}) as r:
        r.read()
    cuerpo = client.get("/estadisticas", params={"dias": 7}).json()

    assert cuerpo["consultas"]["total"] == 1
    [uso] = cuerpo["uso"]["mas_recuperados"]
    assert (uso["documento_id"], uso["veces"]) == (3, 1)


@pytest.mark.parametrize("params", [{"dias": 0}, {"dias": 4000}, {"limite": 0}, {"limite": 51}, {"dias": "x"}])
def test_una_ventana_o_un_limite_fuera_de_rango_es_422(client, params):
    assert client.get("/estadisticas", params=params).status_code == 422
