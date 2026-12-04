/**
 * Backend de mentira para las pruebas de punta a punta.
 *
 * Vive en el repo, no en un directorio temporal, para que `npm run test:e2e`
 * funcione en cualquier máquina sin preparar nada. Reproduce el contrato real
 * de Agent4U, incluidas sus rarezas: GET /documentos responde 404 cuando no hay
 * ninguno, y POST /preguntar devuelve SSE, no JSON.
 */
import { createServer } from 'node:http';
import { createHash, randomUUID } from 'node:crypto';

const PUERTO = Number(process.argv[2] ?? 8099);

/*
 * El estado se PARTICIONA por sesion, y no es un lujo.
 *
 * Los dos proyectos de Playwright —Chrome e iPhone— corren a la vez contra
 * este mismo servidor. Con un unico estado compartido, el segundo en subir
 * `manual-cap.pdf` recibia un 409 "ya existe" y, peor, la prueba que empieza
 * comprobando "aun no hay nada indexado" veia el documento del otro proyecto.
 * Pasaba sola y fallaba en la tanda.
 *
 * Cada proyecto manda `x-sesion-prueba` con su nombre (ver
 * `extraHTTPHeaders` en playwright.config.ts) y se lleva su propio mundo.
 */
const sesiones = new Map();

function estadoDe(req) {
  const clave = req.headers['x-sesion-prueba'] ?? 'global';
  let estado = sesiones.get(clave);
  if (!estado) {
    estado = {
      documentos: [],
      conversaciones: [],
      trabajos: new Map(),
      siguienteId: 1000,
    };
    sesiones.set(clave, estado);
  }
  return estado;
}

const TROZOS = [
  '## El teorema CAP\n\n',
  'Un sistema distribuido **no puede** garantizar las tres a la vez [1].\n\n',
  '- Consistencia\n- Disponibilidad\n- Partición\n\n',
  '```python\nprint("hola")\n```\n',
];

const FUENTE = {
  nombre: 'manual-cap.pdf',
  origen: '/subidas/manual-cap.pdf',
  headings: ['Replicación', 'Teorema CAP'],
  paginas: [163, 164],
  texto:
    'El teorema CAP establece que un sistema distribuido no puede garantizar ' +
    'simultáneamente consistencia, disponibilidad y tolerancia a particiones. ' +
    'Ante una partición de red hay que elegir entre las dos primeras.',
  // Sin acotar y puede ser negativo, como el del reordenador real.
  score: 2.41,
  subconsulta: 'garantías del teorema CAP',
  // El documento del que sale: el visor lo abre en su seccion y pagina.
  documento_id: 1,
};

const FUENTE_SECUNDARIA = {
  nombre: 'notas-replicacion.md',
  origen: '/subidas/notas-replicacion.md',
  headings: ['Consistencia eventual'],
  paginas: [],
  texto:
    'En la práctica, la mayoría de los sistemas eligen AP y recuperan la ' +
    'consistencia más tarde, de forma eventual.',
  score: 0.87,
  subconsulta: 'consistencia eventual',
};

/**
 * Un documento grande, del tamaño de un BOE largo: 500 paginas y ~1,3 MB de
 * Markdown, con las marcas `<!-- pagina N -->` que guarda el backend. Sirve
 * para medir que el visor sigue fluido y para probar el salto desde FUENTE,
 * que apunta a la seccion "Teorema CAP" de la pagina 163. "Disposiciones
 * generales" se repite, como en los documentos de verdad. Y lleva un intento
 * de XSS, que el visor tiene que neutralizar.
 */
const PAGINAS_DOCUMENTO = 500;
const PARRAFO =
  'El presente artículo regula las condiciones de aplicación en todo el territorio, ' +
  'sin perjuicio de lo dispuesto en las normas autonómicas y en los convenios vigentes. ';

function documentoGrande() {
  const paginas = [];
  for (let n = 1; n <= PAGINAS_DOCUMENTO; n++) {
    const trozos = [`<!-- pagina ${n} -->`];
    if (n === 1) trozos.push('# Manual de sistemas distribuidos');
    if (n === 10 || n === 300) trozos.push('## Disposiciones generales');
    if (n === 160) trozos.push('# Replicación');
    if (n === 163) {
      trozos.push(
        '## Teorema CAP',
        'El teorema CAP establece que un sistema distribuido no puede garantizar ' +
          'simultáneamente consistencia, disponibilidad y tolerancia a particiones.',
        '<img src="x" onerror="window.__xss = true"> <script>window.__xss = true</script>',
      );
    }
    if (n % 2 === 0 && n !== 10 && n !== 300 && n !== 160)
      trozos.push(`## Artículo ${n / 2}`);
    trozos.push(PARRAFO.repeat(12));
    if (n % 10 === 0) trozos.push('| Campo | Valor |\n|---|---|\n| Página | ' + n + ' |');
    paginas.push(trozos.join('\n\n'));
  }
  return paginas.join('\n\n');
}

const MARKDOWN_GRANDE = documentoGrande();

/* Los mismos nodos del grafo real, con tiempos del mismo orden de magnitud:
   el de buscar es el que de verdad se nota. */
const PASOS = [
  { nodo: 'reformular', ms: 3 },
  { nodo: 'multiconsulta', ms: 412, subconsultas: 2 },
  { nodo: 'buscar', ms: 806, fragmentos: 10 },
  { nodo: 'fusionar', ms: 2, fragmentos: 2 },
  { nodo: 'evaluar', ms: 1, score: 2.41, pobre: false },
  { nodo: 'construir', ms: 1 },
];

/** El fichero de una subida multipart, sin las cabeceras de su parte. */
function contenidoMultipart(req, bruto) {
  const limite = /boundary=(.+)$/.exec(req.headers['content-type'] ?? '')?.[1];
  const texto = bruto.toString('latin1');
  const inicio = texto.indexOf('\r\n\r\n') + 4;
  const fin = limite ? texto.lastIndexOf(`\r\n--${limite}`) : texto.length;
  return Buffer.from(texto.slice(inicio, fin), 'latin1');
}

/**
 * Los niveles 2 y 3 de la deduplicacion, que el backend decide al convertir.
 * Aqui los decide el nombre, contra el primer documento indexado: "-mismo-
 * contenido" es un duplicado y "-v2" una posible version nueva.
 */
function desenlaceDe(nombre, documentos) {
  const original = documentos.find((d) => d.state === 'indexado');
  if (original && nombre.includes('-mismo-contenido')) {
    return { state: 'duplicado', duplicado_de: original.id };
  }
  if (original && nombre.includes('-v2')) {
    return {
      state: 'pendiente-decision',
      parecido_a: original.id,
      pct_nuevo_en_antiguo: 0.75,
      pct_antiguo_en_nuevo: 0.9,
    };
  }
  return { state: 'indexado' };
}

/** Como SQLite: un id borrado no se reutiliza. Con `length + 1`, tras borrar
 *  un documento el siguiente heredaba el id de otro que seguia existiendo. */
function siguienteIdDocumento(documentos) {
  return documentos.reduce((mayor, d) => Math.max(mayor, d.id), 0) + 1;
}

function responderJson(res, codigo, cuerpo) {
  const texto = JSON.stringify(cuerpo);
  res.writeHead(codigo, {
    'Content-Type': 'application/json',
    'Content-Length': Buffer.byteLength(texto),
    'Access-Control-Allow-Origin': '*',
  });
  res.end(texto);
}

function leerCuerpo(req) {
  return new Promise((resolver) => {
    const trozos = [];
    req.on('data', (t) => trozos.push(t));
    req.on('end', () => resolver(Buffer.concat(trozos)));
  });
}

/** Como responderJson, pero con el envoltorio {data, errors} de GraphQL. */
function responderGraphQL(res, datos, errores) {
  responderJson(res, 200, errores ? { data: null, errors: errores } : { data: datos });
}

/**
 * Doble de POST /graphql del gateway real. No parsea GraphQL de verdad: el
 * campo pedido se identifica con el nombre que sigue a la primera `{` de la
 * query, que es justo donde cae tanto `{ ajustes { ... } }` como
 * `query($id: Int!) { conversacion(id: $id) { ... } }`.
 */
async function manejarGraphQL(req, res, sesion) {
  const { documentos, conversaciones } = sesion;
  const cuerpo = JSON.parse((await leerCuerpo(req)).toString() || '{}');
  const { query = '', variables = {} } = cuerpo;
  const campo = /\{\s*([a-zA-Z_]+)/.exec(query)?.[1];

  switch (campo) {
    case 'ajustes':
      return responderGraphQL(res, {
        ajustes: {
          modelos: ['gemini/gemini-flash-lite-latest'],
          max_fragmentos_defecto: 10,
          max_fragmentos_tope: 20,
          // El mismo techo que el backend real por defecto: 1 corriendo + 4
          // en cola. La interfaz lo usa para no dejar adjuntar un sexto
          // fichero.
          max_indexaciones_en_vuelo: 5,
        },
      });

    case 'documentos':
      return responderGraphQL(res, { documentos });

    case 'contenido_documento': {
      // 1: el documento grande. 2: existe, pero se indexo antes de que se
      // guardara el contenido (409). Cualquier otro: no existe (null).
      if (variables.id === 2) {
        return responderGraphQL(res, null, [
          {
            message:
              'El documento 2 no tiene contenido guardado: se indexo antes de que se ' +
              'guardara el contenido; generalo con scripts/generar_contenido.py.',
            extensions: { status: 409 },
          },
        ]);
      }
      if (variables.id !== 1) return responderGraphQL(res, { contenido_documento: null });
      const documento = documentos.find((d) => d.id === 1) ?? {
        id: 1,
        origin: '/subidas/manual-cap.pdf',
        name: 'manual-cap.pdf',
        type: 'pdf',
        size: null,
        created_at: new Date().toISOString(),
        state: 'indexado',
        num_chunks: 12,
        error_message: null,
      };
      return responderGraphQL(res, {
        contenido_documento: {
          documento,
          markdown: MARKDOWN_GRANDE,
          paginas: PAGINAS_DOCUMENTO,
        },
      });
    }

    case 'trabajo': {
      // El estado se lee del documento, como hace el backend: asi un
      // trabajo resuelto despues sigue su documento.
      const trabajo = sesion.trabajos.get(variables.jobId);
      if (!trabajo) return responderGraphQL(res, { trabajo: null });
      if (trabajo.documento_id === undefined) return responderGraphQL(res, { trabajo });
      const doc = documentos.find((d) => d.id === trabajo.documento_id);
      if (!doc) return responderGraphQL(res, { trabajo: null });
      const otroId = doc.state === 'duplicado' ? doc.duplicado_de : doc.parecido_a;
      const otro = documentos.find((d) => d.id === otroId);
      return responderGraphQL(res, {
        trabajo: {
          job_id: trabajo.job_id,
          status: doc.state,
          origin: doc.origin,
          name: doc.name,
          num_chunks: doc.num_chunks,
          error_message: null,
          documento_id: doc.id,
          relacionado: otro ? { id: otro.id, name: otro.name, state: otro.state } : null,
          pct_nuevo_en_antiguo: doc.pct_nuevo_en_antiguo ?? null,
          pct_antiguo_en_nuevo: doc.pct_antiguo_en_nuevo ?? null,
          alcance: doc.alcance ?? null,
          enlaces_no_seguidos: doc.enlaces_no_seguidos ?? null,
          sin_cambios: doc.sin_cambios ?? false,
        },
      });
    }

    case 'resolver_documento': {
      const doc = documentos.find((d) => d.id === variables.id);
      if (!doc || doc.state !== 'pendiente-decision') {
        return responderGraphQL(res, null, [
          { message: 'No esta pendiente de decision.', extensions: { status: 409 } },
        ]);
      }
      if (variables.accion === 'descartar') {
        documentos.splice(documentos.indexOf(doc), 1);
        return responderGraphQL(res, {
          resolver_documento: {
            id: doc.id,
            accion: 'descartar',
            status: 'descartado',
            job_id: null,
            reemplaza: null,
          },
        });
      }
      let reemplaza = null;
      if (variables.accion === 'reemplazar') {
        const antiguo = documentos.findIndex((d) => d.id === doc.parecido_a);
        if (antiguo !== -1) {
          reemplaza = doc.parecido_a;
          documentos.splice(antiguo, 1);
        }
      }
      Object.assign(doc, {
        state: 'indexado',
        num_chunks: 12,
        parecido_a: null,
        pct_nuevo_en_antiguo: null,
        pct_antiguo_en_nuevo: null,
      });
      const jobId = randomUUID();
      sesion.trabajos.set(jobId, { job_id: jobId, documento_id: doc.id });
      return responderGraphQL(res, {
        resolver_documento: {
          id: doc.id,
          accion: variables.accion,
          status: 'en-cola',
          job_id: jobId,
          reemplaza,
        },
      });
    }

    case 'conversaciones':
      return responderGraphQL(res, {
        conversaciones: conversaciones.map(({ mensajes: _mensajes, ...resto }) => resto),
      });

    case 'conversacion': {
      const conv = conversaciones.find((c) => c.id === variables.id);
      return responderGraphQL(res, {
        conversacion: conv ? { ...conv, mensajes: conv.mensajes ?? [] } : null,
      });
    }

    case 'estadisticas': {
      // Lo indexado sale de los documentos de la sesion; uso no hay, porque
      // este servidor no registra lo que entrega al modelo. Los casos con uso
      // los montan las pruebas interceptando la peticion.
      const indexados = documentos.filter((d) => d.state === 'indexado');
      const porEstado = new Map();
      for (const d of documentos)
        porEstado.set(d.state, (porEstado.get(d.state) ?? 0) + 1);
      const fechas = indexados.map((d) => d.created_at).sort();
      const comoIndexado = (d) => ({
        id: d.id,
        nombre: d.name,
        tipo: d.type === 'url' ? 'url' : 'fichero',
        fragmentos: d.num_chunks,
        indexado_en: d.created_at,
      });
      return responderGraphQL(res, {
        estadisticas: {
          ventana: {
            dias: variables.dias ?? null,
            desde: null,
            hasta: new Date().toISOString(),
          },
          documentos: {
            total: documentos.length,
            por_estado: [...porEstado].map(([estado, total]) => ({ estado, total })),
            por_tipo: documentos.length
              ? [
                  {
                    tipo: 'fichero',
                    total: documentos.length,
                    indexados: indexados.length,
                  },
                ]
              : [],
            indexados: indexados.length,
            fragmentos: indexados.reduce((n, d) => n + d.num_chunks, 0),
            primero_indexado: fechas[0] ?? null,
            ultimo_indexado: fechas.at(-1) ?? null,
            lista: indexados.map(comoIndexado),
          },
          uso: { documentos_recuperados: 0, mas_recuperados: [], menos_recuperados: [] },
          nunca_recuperados: [],
          consultas: {
            total: 0,
            contexto_pobre: 0,
            con_reescritura: 0,
            registro_desde: null,
            pobres_recientes: [],
          },
        },
      });
    }

    case 'salud':
      return responderGraphQL(res, {
        salud: {
          backend: 'ok',
          qdrant: {
            status: 'ok',
            coleccion: 'Agent4U',
            existe: documentos.length > 0,
            detalle: null,
          },
        },
      });

    case 'indexar': {
      const ruta = variables.filePath;
      if (documentos.some((d) => d.origin === ruta)) {
        return responderGraphQL(res, null, [
          { message: `El documento ${ruta} ya existe.`, extensions: { status: 409 } },
        ]);
      }
      const jobId = randomUUID();
      const nombre = ruta.split('/').pop() ?? ruta;
      documentos.push({
        id: siguienteIdDocumento(documentos),
        origin: ruta,
        name: nombre,
        type: variables.type,
        size: null,
        created_at: new Date().toISOString(),
        state: 'indexado',
        num_chunks: 12,
        error_message: null,
      });
      sesion.trabajos.set(jobId, {
        job_id: jobId,
        status: 'indexado',
        origin: ruta,
        name: nombre,
        num_chunks: 12,
        error_message: null,
      });
      return responderGraphQL(res, { indexar: { job_id: jobId, status: 'en-cola' } });
    }

    case 'indexar_url': {
      // Como el backend con el extractor-web: el nombre es el titulo de la
      // pagina y se recuerda que solo se leyo esa pagina. Volver a indexar la
      // misma URL es una actualizacion; aqui el contenido nunca cambia, asi
      // que acaba "sin cambios" sobre el documento de siempre.
      const url = variables.url;
      const jobId = randomUUID();
      const existente = documentos.find((d) => d.origin === url);
      if (existente) {
        existente.sin_cambios = true;
        sesion.trabajos.set(jobId, { job_id: jobId, documento_id: existente.id });
        return responderGraphQL(res, {
          indexar_url: { job_id: jobId, status: 'en-cola', actualiza: existente.id },
        });
      }
      const id = siguienteIdDocumento(documentos);
      documentos.push({
        id,
        origin: url,
        name: 'Guía de instalación',
        type: 'url',
        size: null,
        created_at: new Date().toISOString(),
        state: 'indexado',
        num_chunks: 12,
        error_message: null,
        alcance: 'una-pagina',
        enlaces_no_seguidos: 23,
        sin_cambios: false,
      });
      sesion.trabajos.set(jobId, { job_id: jobId, documento_id: id });
      return responderGraphQL(res, {
        indexar_url: { job_id: jobId, status: 'en-cola', actualiza: null },
      });
    }

    case 'eliminar_documento': {
      const indice = documentos.findIndex((d) => d.id === variables.id);
      if (indice === -1) {
        return responderGraphQL(res, null, [
          { message: 'Documento no encontrado.', extensions: { status: 404 } },
        ]);
      }
      const [borrado] = documentos.splice(indice, 1);
      return responderGraphQL(res, {
        eliminar_documento: {
          status: 'eliminado',
          id: variables.id,
          documento: borrado.name,
        },
      });
    }

    case 'eliminar_conversacion': {
      const indice = conversaciones.findIndex((c) => c.id === variables.id);
      if (indice === -1) {
        return responderGraphQL(res, null, [
          { message: 'Conversación no encontrada', extensions: { status: 404 } },
        ]);
      }
      conversaciones.splice(indice, 1);
      return responderGraphQL(res, {
        eliminar_conversacion: { status: 'eliminada', id: variables.id },
      });
    }

    case 'renombrar_conversacion': {
      const conv = conversaciones.find((c) => c.id === variables.id);
      if (!conv) {
        return responderGraphQL(res, null, [
          { message: 'Conversación no encontrada', extensions: { status: 404 } },
        ]);
      }
      conv.titulo = variables.titulo;
      return responderGraphQL(res, {
        renombrar_conversacion: {
          id: conv.id,
          titulo: conv.titulo,
          creada_en: conv.creada_en,
          actualizada_en: conv.actualizada_en,
        },
      });
    }

    default:
      return responderGraphQL(res, null, [
        { message: `Operación GraphQL no soportada: ${campo}` },
      ]);
  }
}

createServer(async (req, res) => {
  const { method, url } = req;
  const { documentos, conversaciones } = estadoDe(req);
  const sesion = estadoDe(req);

  if (method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Headers': '*',
      'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS',
      'Content-Length': 0,
    });
    return res.end();
  }

  // Sonda de arranque de Playwright (playwright.config.ts): tiene que seguir
  // siendo REST, porque se comprueba con un GET antes de que exista ningun
  // frontend que hable GraphQL.
  if (url === '/health') return responderJson(res, 200, { status: 'ok' });

  if (url === '/graphql' && method === 'POST') {
    return manejarGraphQL(req, res, sesion);
  }

  if (url === '/indexar-fichero' && method === 'POST') {
    const bruto = await leerCuerpo(req);
    const cabecera = bruto.toString('utf8', 0, 4000);
    const nombre = /filename="([^"]*)"/.exec(cabecera)?.[1] ?? 'subido.pdf';
    // Nivel 1 de la deduplicacion: la huella es la del contenido del fichero,
    // sin la envoltura multipart, que cambia con cada envio.
    const huella = createHash('sha256')
      .update(contenidoMultipart(req, bruto))
      .digest('hex');
    const original = documentos.find((d) => d.hash_content === huella);
    if (original) {
      return responderJson(res, 409, {
        detail: `Es exactamente el mismo fichero que '${original.name}' (id ${original.id}, ${original.state}).`,
        motivo: 'mismo-fichero',
        duplicado_de: { id: original.id, name: original.name, state: original.state },
      });
    }
    const ruta = `/subidas/${huella.slice(0, 16)}/${nombre}`;
    if (documentos.some((d) => d.origin === ruta)) {
      return responderJson(res, 409, { detail: `El documento ${ruta} ya existe.` });
    }
    const jobId = randomUUID();
    const id = siguienteIdDocumento(documentos);
    const desenlace = desenlaceDe(nombre, documentos);
    documentos.push({
      id,
      origin: ruta,
      name: nombre,
      type: 'pdf',
      size: 1024,
      created_at: new Date().toISOString(),
      state: desenlace.state,
      num_chunks: desenlace.state === 'indexado' ? 12 : 0,
      error_message: null,
      hash_content: huella,
      duplicado_de: desenlace.duplicado_de ?? null,
      parecido_a: desenlace.parecido_a ?? null,
      pct_nuevo_en_antiguo: desenlace.pct_nuevo_en_antiguo ?? null,
      pct_antiguo_en_nuevo: desenlace.pct_antiguo_en_nuevo ?? null,
    });
    sesion.trabajos.set(jobId, { job_id: jobId, documento_id: id });
    return responderJson(res, 202, { job_id: jobId, status: 'en-cola', ruta });
  }

  if (url === '/preguntar' && method === 'POST') {
    const cuerpo = JSON.parse((await leerCuerpo(req)).toString() || '{}');
    const id = cuerpo.conversacion_id ?? sesion.siguienteId++;
    let conv = conversaciones.find((c) => c.id === id);
    if (!conv) {
      conv = {
        id,
        titulo: String(cuerpo.query ?? '').slice(0, 60),
        creada_en: new Date().toISOString(),
        actualizada_en: new Date().toISOString(),
        mensajes: [],
      };
      conversaciones.unshift(conv);
    }

    // El backend real persiste el turno completo, y de ahí vuelve el hilo al
    // recargar la página. Sin esto, la conversación volvería vacía.
    conv.mensajes.push({
      id: conv.mensajes.length + 1,
      rol: 'user',
      contenido: String(cuerpo.query ?? ''),
      fuentes: null,
      creado_en: new Date().toISOString(),
    });
    conv.mensajes.push({
      id: conv.mensajes.length + 1,
      rol: 'assistant',
      contenido: TROZOS.join(''),
      fuentes: [FUENTE],
      creado_en: new Date().toISOString(),
    });
    conv.actualizada_en = new Date().toISOString();

    // HTTP/1.0 sin Content-Length: el cuerpo acaba al cerrar el socket, que es
    // lo que entiende el navegador para un stream.
    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Access-Control-Allow-Origin': '*',
    });
    const evento = (d) => res.write(`data: ${JSON.stringify(d)}\n\n`);
    evento({ tipo: 'inicio', conversacion_id: id });
    // Antes de las fuentes, como el backend real: los pasos del grafo salen
    // mientras ocurren, que es lo que llena el hueco hasta el primer token.
    for (const paso of PASOS) evento({ tipo: 'paso', ...paso });
    evento({ tipo: 'fuentes', fuentes: [FUENTE, FUENTE_SECUNDARIA] });
    for (const trozo of TROZOS) evento({ tipo: 'texto', texto: trozo });
    evento({ tipo: 'fin' });
    return res.end();
  }

  responderJson(res, 404, { detail: 'Not Found' });
}).listen(PUERTO, () => {
  console.log(`servidor falso en http://localhost:${PUERTO}`);
});
