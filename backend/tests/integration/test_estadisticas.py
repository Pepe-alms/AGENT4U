"""app/services/estadisticas.py contra la base en memoria, con un registro
construido a mano y una fecha "ahora" fija."""
import datetime

from app.db.crud import document as document_crud
from app.db.models.registro import Consulta, Recuperacion
from app.services import estadisticas

AHORA = datetime.datetime(2026, 12, 2, 12, 0)


def hace(dias: float) -> datetime.datetime:
    return AHORA - datetime.timedelta(days=dias)


def indexado(db, nombre, tipo="pdf", fragmentos=3, cuando=None):
    origen = f"https://s.example/{nombre}" if tipo == "url" else f"/docs/{nombre}"
    doc = document_crud.crear_documento(db, origen, nombre, tipo, 1)
    document_crud.marcar_indexado(db, doc, fragmentos)
    doc.indexado_en = cuando or hace(100)
    db.commit()
    return doc


def respuesta(db, cuando, *fragmentos, pobre=False, reescrituras=0, pregunta=None, conversacion=1):
    """fragmentos: (documento_id, nombre, score)."""
    consulta = Consulta(conversacion_id=conversacion, fecha=cuando, contexto_pobre=pobre,
                        reescrituras=reescrituras, fragmentos=len(fragmentos), pregunta=pregunta)
    db.add(consulta)
    db.flush()
    db.add_all([Recuperacion(consulta_id=consulta.id, documento_id=d, nombre_documento=n, posicion=i,
                             score=s, conversacion_id=1, fecha=cuando)
                for i, (d, n, s) in enumerate(fragmentos, start=1)])
    db.commit()


def test_sistema_recien_montado(db):
    e = estadisticas.calcular(db, ahora=AHORA)

    assert e["documentos"] == {"total": 0, "por_estado": [], "por_tipo": [], "indexados": 0, "fragmentos": 0,
                               "primero_indexado": None, "ultimo_indexado": None, "lista": []}
    assert e["uso"] == {"documentos_recuperados": 0, "mas_recuperados": [], "menos_recuperados": []}
    assert e["nunca_recuperados"] == []
    assert e["consultas"] == {"total": 0, "contexto_pobre": 0, "con_reescritura": 0, "registro_desde": None,
                              "pobres_recientes": []}


def test_documentos_por_estado_por_tipo_y_cuando_entraron(db):
    a = indexado(db, "a.pdf", fragmentos=4, cuando=hace(10))
    b = indexado(db, "guia", tipo="url", fragmentos=6, cuando=hace(2))
    error = document_crud.crear_documento(db, "/docs/e.pdf", "e.pdf", "pdf", 1)
    document_crud.marcar_error(db, error, "x")

    d = estadisticas.calcular(db, ahora=AHORA)["documentos"]

    assert d["total"] == 3
    assert d["por_estado"] == [{"estado": "indexado", "total": 2}, {"estado": "error", "total": 1}]
    assert d["por_tipo"] == [{"tipo": "fichero", "total": 2, "indexados": 1},
                             {"tipo": "url", "total": 1, "indexados": 1}]
    assert (d["indexados"], d["fragmentos"]) == (2, 10)
    assert (d["primero_indexado"], d["ultimo_indexado"]) == (hace(10), hace(2))
    assert [(x["id"], x["tipo"], x["indexado_en"]) for x in d["lista"]] == [(b.id, "url", hace(2)),
                                                                           (a.id, "fichero", hace(10))]


def test_mas_y_menos_recuperados_con_veces_ultima_vez_y_score_medio(db):
    a, b, c = indexado(db, "a.pdf"), indexado(db, "b.pdf"), indexado(db, "c.pdf")
    respuesta(db, hace(1), (a.id, "a.pdf", 6.0), (a.id, "a.pdf", 2.0), (b.id, "b.pdf", 1.0))
    respuesta(db, hace(3), (a.id, "a.pdf", 4.0))
    respuesta(db, hace(5), (c.id, "c.pdf", -1.0), (b.id, "b.pdf", 3.0))

    uso = estadisticas.calcular(db, limite=1, ahora=AHORA)["uso"]

    assert uso["documentos_recuperados"] == 3
    [mas] = uso["mas_recuperados"]
    assert (mas["documento_id"], mas["veces"], mas["fragmentos"], mas["ultima_vez"], mas["score_medio"]) == (
        a.id, 2, 3, hace(1), 4.0)
    # b sale en dos respuestas y c en una: el menos usado es c.
    [menos] = uso["menos_recuperados"]
    assert (menos["documento_id"], menos["veces"], menos["score_medio"]) == (c.id, 1, -1.0)


def test_los_menos_no_repiten_los_mas(db):
    a = indexado(db, "a.pdf")
    respuesta(db, hace(1), (a.id, "a.pdf", 1.0))

    uso = estadisticas.calcular(db, ahora=AHORA)["uso"]

    assert [x["documento_id"] for x in uso["mas_recuperados"]] == [a.id]
    assert uso["menos_recuperados"] == []


def test_un_documento_borrado_sigue_contando_con_su_nombre_pero_no_entre_los_menos(db):
    a = indexado(db, "a.pdf")
    respuesta(db, hace(1), (None, "borrado.pdf", 2.0), (a.id, "a.pdf", 1.0))
    respuesta(db, hace(2), (None, "borrado.pdf", 4.0))

    uso = estadisticas.calcular(db, limite=1, ahora=AHORA)["uso"]

    [mas] = uso["mas_recuperados"]
    assert (mas["documento_id"], mas["nombre"], mas["existe"], mas["veces"], mas["score_medio"]) == (
        None, "borrado.pdf", False, 2, 3.0)
    assert [x["documento_id"] for x in uso["menos_recuperados"]] == [a.id]


def test_el_nombre_es_el_actual_si_el_documento_existe(db):
    a = indexado(db, "a.pdf")
    respuesta(db, hace(1), (a.id, "nombre antiguo", 1.0))
    a.name = "Nombre nuevo"
    db.commit()

    [mas] = estadisticas.calcular(db, ahora=AHORA)["uso"]["mas_recuperados"]
    assert (mas["nombre"], mas["existe"]) == ("Nombre nuevo", True)


def test_la_ventana_cambia_el_uso_y_los_nunca_recuperados_pero_no_lo_indexado(db):
    a, b = indexado(db, "a.pdf"), indexado(db, "b.pdf")
    nunca = indexado(db, "nunca.pdf", cuando=hace(50))
    respuesta(db, hace(1), (a.id, "a.pdf", 1.0))
    respuesta(db, hace(20), (b.id, "b.pdf", 1.0), pobre=True, reescrituras=2)
    respuesta(db, hace(40), pobre=True)

    todo = estadisticas.calcular(db, ahora=AHORA)
    semana = estadisticas.calcular(db, dias=7, ahora=AHORA)

    assert [x["id"] for x in todo["nunca_recuperados"]] == [nunca.id]
    # Del que lleva mas tiempo indexado sin usarse al que menos.
    assert [x["id"] for x in semana["nunca_recuperados"]] == [b.id, nunca.id]
    assert [x["documento_id"] for x in semana["uso"]["mas_recuperados"]] == [a.id]
    assert {k: todo["consultas"][k] for k in ("total", "contexto_pobre", "con_reescritura", "registro_desde")} == {
        "total": 3, "contexto_pobre": 2, "con_reescritura": 1, "registro_desde": hace(40)}
    assert {k: semana["consultas"][k] for k in ("total", "contexto_pobre", "con_reescritura", "registro_desde")} == {
        "total": 1, "contexto_pobre": 0, "con_reescritura": 0, "registro_desde": hace(40)}
    assert semana["consultas"]["pobres_recientes"] == []
    assert semana["documentos"]["indexados"] == todo["documentos"]["indexados"] == 3
    assert semana["ventana"] == {"dias": 7, "desde": hace(7), "hasta": AHORA}


def test_un_documento_no_indexado_no_cuenta_como_nunca_recuperado(db):
    pendiente = document_crud.crear_documento(db, "/docs/p.pdf", "p.pdf", "pdf", 1)
    document_crud.marcar_duplicado(db, pendiente, 99)

    assert estadisticas.calcular(db, ahora=AHORA)["nunca_recuperados"] == []


def test_las_ultimas_preguntas_con_contexto_pobre_de_la_ventana(db):
    from app.db.crud import conversation as conversation_crud

    viva = conversation_crud.crear_conversacion(db, titulo="t", usuario="local")
    respuesta(db, hace(1), pobre=True, reescrituras=2, pregunta="¿Qué dice el RGPD?", conversacion=viva.id)
    respuesta(db, hace(2), pregunta="¿Qué es CAP?", conversacion=viva.id)
    respuesta(db, hace(3), pobre=True, pregunta="¿Horario de la biblioteca?", conversacion=99999)
    respuesta(db, hace(4), pobre=True, pregunta=None)
    respuesta(db, hace(20), pobre=True, pregunta="Fuera de la semana")

    semana = estadisticas.calcular(db, dias=7, ahora=AHORA)["consultas"]["pobres_recientes"]
    dos = estadisticas.calcular(db, dias=7, limite=2, ahora=AHORA)["consultas"]["pobres_recientes"]

    assert semana == [
        {"fecha": hace(1), "pregunta": "¿Qué dice el RGPD?", "reescrituras": 2, "conversacion_id": viva.id},
        # La conversacion se borro: la pregunta sigue, sin enlace.
        {"fecha": hace(3), "pregunta": "¿Horario de la biblioteca?", "reescrituras": 0, "conversacion_id": None},
        {"fecha": hace(4), "pregunta": None, "reescrituras": 0, "conversacion_id": None},
    ]
    assert [p["pregunta"] for p in dos] == ["¿Qué dice el RGPD?", "¿Horario de la biblioteca?"]
