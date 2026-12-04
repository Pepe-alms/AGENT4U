"""El registro de lo que el RAG entrega al modelo (app/services/registro.py).

El grafo y el LLM son los dobles de conftest; la base, la de memoria. En los
tests el registro corre sin hilo (fixture autouse) para poder mirarlo al acabar.
"""
import logging

from app.db.crud import document as document_crud
from app.db.models.registro import Consulta, Recuperacion
from app.rag.grafo.grafo_nodes import crear_nodos
from app.services import document_service, registro
from app.services.query_service import responder
from tests.conftest import FakeGrafo


def preguntar(db, grafo):
    return list(responder(db=db, query="¿Que es CAP?", conversacion_id=None, dense_embedder=None,
                          sparse_embedder=None, cross_encoder=None, qdrant=None, model="m", grafo=grafo))


def frag(doc_id, nombre, texto, score, subconsulta="a"):
    return {"documento_id": doc_id, "nombre": nombre, "chunk": texto, "score": score,
            "subconsulta": subconsulta, "origen": "", "headings": [], "paginas": []}


def leer(session_factory):
    with session_factory() as s:
        consultas = s.query(Consulta).order_by(Consulta.id).all()
        filas = s.query(Recuperacion).order_by(Recuperacion.id).all()
        return consultas, filas


def grafo_con(chunks, *tramos_extra):
    mensajes = [{"role": "user", "content": "x"}]
    return FakeGrafo({"messages": mensajes, "chunks": chunks}, tramos=[
        {"reformular": {"consulta_busqueda": "q", "intentos": 0}},
        *tramos_extra,
        {"fusionar": {"chunks": chunks}},
        {"construir": {"messages": mensajes}},
    ])


def test_cada_fragmento_entregado_queda_registrado_en_orden(db, llm, session_factory, parsear_sse):
    a = document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1)
    b = document_crud.crear_documento(db, "/docs/b.pdf", "Nombre de ahora", "pdf", 1)
    chunks = [frag(b.id, "nombre del payload", "uno", 7.5), frag(a.id, "a.pdf", "dos", 2.0),
              frag(b.id, "nombre del payload", "tres", -1.0)]

    eventos = parsear_sse(preguntar(db, grafo_con(chunks)))

    [consulta], filas = leer(session_factory)
    conversacion = eventos[0]["conversacion_id"]
    assert (consulta.conversacion_id, consulta.fragmentos, consulta.contexto_pobre, consulta.reescrituras) == (
        conversacion, 3, False, 0)
    # La pregunta tal como la escribio el usuario, no la reformulada.
    assert consulta.pregunta == "¿Que es CAP?"
    assert [(f.documento_id, f.nombre_documento, f.posicion, f.score) for f in filas] == [
        (b.id, "Nombre de ahora", 1, 7.5), (a.id, "a.pdf", 2, 2.0), (b.id, "Nombre de ahora", 3, -1.0)]
    assert all(f.consulta_id == consulta.id and f.conversacion_id == conversacion for f in filas)
    assert all(f.fecha == consulta.fecha for f in filas)


def test_un_documento_cuyo_fragmento_descarto_fusionar_por_duplicado_no_cuenta(db, llm, session_factory):
    """Dos subconsultas traen el mismo texto desde dos documentos: fusionar se
    queda con el de mejor score y el otro no llega al modelo."""
    fusionar = crear_nodos(None, None, None, None, None)["fusionar"]
    parciales = [frag(1, "a.pdf", "texto repetido", 5.0, "a"), frag(2, "b.pdf", "texto repetido", 3.0, "b"),
                 frag(2, "b.pdf", "otro texto", 1.0, "b")]
    finales = fusionar({"chunks_parciales": parciales, "max_fragmentos": 6})["chunks"]

    preguntar(db, grafo_con(finales))

    _, filas = leer(session_factory)
    assert [(f.documento_id, f.posicion) for f in filas] == [(1, 1), (2, 2)]
    assert [f.score for f in filas] == [5.0, 1.0]


def test_se_guarda_si_el_contexto_acabo_pobre_y_cuantas_reescrituras_hubo(db, llm, session_factory):
    chunks = [frag(None, "viejo.pdf", "algo", -3.0)]
    grafo = grafo_con(chunks,
                      {"evaluar": {"contexto_pobre": True, "valor_maximo": -0.5}},
                      {"reescribir": {"intentos": 1}},
                      {"evaluar": {"contexto_pobre": True, "valor_maximo": -0.4}},
                      {"reescribir": {"intentos": 2}},
                      {"evaluar": {"contexto_pobre": True, "valor_maximo": -3.0}})

    preguntar(db, grafo)

    [consulta], [fila] = leer(session_factory)
    assert (consulta.contexto_pobre, consulta.reescrituras) == (True, 2)
    # Un punto sin documento_id (indexado antes de tenerlo): se guarda su nombre.
    assert (fila.documento_id, fila.nombre_documento) == (None, "viejo.pdf")


def test_una_consulta_sin_fragmentos_tambien_cuenta(db, llm, session_factory):
    preguntar(db, grafo_con([], {"evaluar": {"contexto_pobre": True, "valor_maximo": -99}}))

    [consulta], filas = leer(session_factory)
    assert (consulta.fragmentos, consulta.contexto_pobre, filas) == (0, True, [])


def test_si_el_modelo_falla_lo_entregado_se_registra_igual(db, llm_que_falla, session_factory, parsear_sse):
    eventos = parsear_sse(preguntar(db, grafo_con([frag(1, "a.pdf", "uno", 2.0)])))

    assert eventos[-1]["tipo"] == "error"
    assert len(leer(session_factory)[1]) == 1


def test_si_falla_un_nodo_del_grafo_no_se_registra_nada(db, llm, session_factory):
    class GrafoRoto:
        def stream(self, entrada, stream_mode):
            raise RuntimeError("qdrant caido")

    preguntar(db, GrafoRoto())

    assert leer(session_factory) == ([], [])


def test_si_el_registro_falla_la_respuesta_llega_entera_y_queda_en_el_log(
        db, llm, monkeypatch, parsear_sse, caplog):
    def roto():
        raise RuntimeError("database is locked")

    monkeypatch.setattr(registro, "SessionLocal", roto)

    with caplog.at_level(logging.ERROR, logger="app.services.registro"):
        eventos = parsear_sse(preguntar(db, grafo_con([frag(1, "a.pdf", "uno", 2.0)])))

    assert [e["tipo"] for e in eventos][-2:] == ["texto", "fin"]
    assert "No se pudo registrar" in caplog.text


def test_el_registro_va_en_otro_hilo_y_no_retiene_la_respuesta():
    import threading

    soltar = threading.Event()
    hilo = registro.lanzar_hilo(soltar.wait, 5)

    # Vuelve en el acto aunque la funcion siga esperando.
    assert hilo.is_alive() and hilo.daemon
    soltar.set()
    hilo.join(1)
    assert not hilo.is_alive()


def test_la_pregunta_sobrevive_a_borrar_su_conversacion(db, llm, session_factory, parsear_sse):
    from app.db.crud import conversation as conversation_crud

    eventos = parsear_sse(preguntar(db, grafo_con([], {"evaluar": {"contexto_pobre": True, "valor_maximo": -9}})))
    conversation_crud.eliminar_conversacion(db, eventos[0]["conversacion_id"])

    [consulta], _ = leer(session_factory)
    assert (consulta.pregunta, consulta.contexto_pobre) == ("¿Que es CAP?", True)


def test_borrar_un_documento_conserva_su_historial_con_el_nombre(db, llm, qdrant, session_factory):
    doc = document_crud.crear_documento(db, "/docs/a.pdf", "a.pdf", "pdf", 1)
    preguntar(db, grafo_con([frag(doc.id, "a.pdf", "uno", 2.0)]))

    document_service.eliminar_documento(db, qdrant=qdrant, documento_id=doc.id)

    _, [fila] = leer(session_factory)
    assert (fila.documento_id, fila.nombre_documento) == (None, "a.pdf")
