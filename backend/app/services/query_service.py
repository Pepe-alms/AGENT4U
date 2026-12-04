import logging
import time
from collections.abc import Iterator

from app.db.crud import conversation as conversation_crud
from app.core.exceptions import ConversacionNoEncontrada
from app.rag.streaming import responder_stream, traductor_evento
from app.services import registro

logger = logging.getLogger(__name__)


def obtener_o_crear_conversacion(db, conversacion_id, query):
    if conversacion_id is None:
        titulo = query[:60].rsplit(" ", 1)[0] if len(query) > 60 else query
        return conversation_crud.crear_conversacion(db, titulo=titulo, usuario="local")

    conversacion = conversation_crud.obtener_conversacion(db, conversacion_id)
    if conversacion is None:
        raise ConversacionNoEncontrada(conversacion_id)
    return conversacion


def datos_del_paso(nodo: str, actualizacion: dict) -> dict:
    """Las cifras que distinguen un paso de otro, sin texto para el usuario.

    El backend manda hechos y el frontend pone las palabras: asi la etiqueta se
    traduce o se reescribe sin tocar el servidor, y aqui no se decide nada de
    presentacion.
    """
    if nodo == "multiconsulta":
        return {"subconsultas": len(actualizacion.get("subconsultas") or [])}
    if nodo == "buscar":
        return {"fragmentos": len(actualizacion.get("chunks_parciales") or [])}
    if nodo == "fusionar":
        return {"fragmentos": len(actualizacion.get("chunks") or [])}
    if nodo == "evaluar":
        return {
            "score": actualizacion.get("valor_maximo"),
            "pobre": bool(actualizacion.get("contexto_pobre")),
        }
    if nodo == "reescribir":
        return {"intento": actualizacion.get("intentos", 0)}
    return {}


def pasos_del_grafo(grafo, entrada: dict, estado: dict) -> Iterator[str]:
    """Ejecuta el grafo y emite un evento 'paso' por cada nodo que termina.

    Rellena `estado` con lo que necesita `responder_stream` (los fragmentos y
    los mensajes) y lo que se registra de la consulta (si el contexto acabo
    siendo pobre y cuantas reescrituras hubo). Las excepciones de los nodos se propagan: decidir que hacer
    con ellas es cosa de quien llama.

    `updates` entrega el nombre del nodo que acaba de terminar junto con lo
    que escribio en el estado. Es lo unico que permite contar el tiempo de
    cada paso: con `invoke` el grafo entero era una caja negra y el usuario
    miraba una pantalla quieta hasta el primer token.
    """
    marca = time.perf_counter()
    for tramo in grafo.stream(entrada, stream_mode="updates"):
        for nodo, actualizacion in tramo.items():
            ahora = time.perf_counter()
            actualizacion = actualizacion or {}
            # El estado completo se rehace a mano porque `updates` solo trae lo
            # que cambio. Cada clave la escribe un unico nodo (intentos, dos:
            # reformular la pone a 0 y reescribir la sube), asi que gana la
            # ultima, que es la que vale.
            for clave in ("chunks", "messages", "contexto_pobre", "intentos"):
                if clave in actualizacion:
                    estado[clave] = actualizacion[clave]

            yield traductor_evento(
                "paso",
                {
                    "nodo": nodo,
                    "ms": round((ahora - marca) * 1000),
                    **datos_del_paso(nodo, actualizacion),
                },
            )
            marca = ahora


def responder(db, query, conversacion_id, dense_embedder, sparse_embedder,
              cross_encoder, qdrant, model, grafo,
              max_fragmentos: int | None = None) -> Iterator[str]:
    """Ejecuta el grafo emitiendo un evento por nodo, y luego la respuesta.

    El trabajo contra la base de datos se hace **antes** de devolver el
    generador: la sesion la inyecta FastAPI por peticion y se cierra en cuanto
    el endpoint devuelve, mientras que el generador lo consume despues
    StreamingResponse. Lo que haga falta de la sesion, se lee aqui.
    """

    conv = obtener_o_crear_conversacion(db, conversacion_id, query)
    historial = conversation_crud.obtener_ultimos_mensajes(db, conv.id, limit=6)
    # Reintentar una pregunta que fallo vuelve a mandar el mismo texto al
    # mismo hilo. Si el ultimo mensaje es esa pregunta sin respuesta, se
    # reutiliza: guardarla otra vez dejaria el hilo con la pregunta repetida,
    # y mandarla en el historial la pondria dos veces delante del modelo.
    if historial and historial[-1].rol == "user" and historial[-1].contenido == query:
        historial = historial[:-1]
    else:
        conversation_crud.anadir_mensaje(db, conv.id, rol="user", contenido=query)
    # Se guarda el entero, no el objeto: fuera de la sesion queda desligado.
    conv_id = conv.id

    entrada = {"query": query, "historial": historial}
    # Solo se manda si se pidio: asi el grafo conserva su valor por defecto.
    if max_fragmentos is not None:
        entrada["max_fragmentos"] = max_fragmentos

    def generar() -> Iterator[str]:
        yield traductor_evento("inicio", {"conversacion_id": conv_id})

        estado: dict = {}
        # Cualquier fallo de un nodo (el LLM de reformular o de multiconsulta,
        # Qdrant caido...) sale como evento 'error', igual que los del modelo
        # en responder_stream. Sin esto la excepcion cortaba la conexion a
        # mitad y el cliente solo veia un error de red.
        try:
            yield from pasos_del_grafo(grafo, entrada, estado)
        except Exception as e:
            logger.exception("Fallo el grafo en la conversacion %s", conv_id)
            yield traductor_evento("error", {"mensaje": str(e)})
            return

        try:
            yield from responder_stream(
                messages=estado.get("messages", []),
                conversacion_id=conv_id,
                model=model,
                chunks=estado.get("chunks", []),
            )
        finally:
            # Con el grafo terminado, estos fragmentos son los que el modelo
            # recibe. Se registra al acabar el stream (tambien si el modelo
            # fallo o el cliente se fue), en otro hilo y con otra sesion.
            registro.en_segundo_plano(
                registro.registrar_respuesta,
                conv_id,
                query,
                estado.get("chunks", []),
                estado.get("contexto_pobre", False),
                estado.get("intentos", 0),
            )

    return generar()
