import { peticion } from '@/shared/api/cliente';
import { ErrorApi } from '@/shared/api/errores';
import { graphql } from '@/shared/api/graphql';
import type {
  AccionResolver,
  ContenidoDocumento,
  Documento,
  DocumentoEliminado,
  FicheroEncolado,
  Resolucion,
  TrabajoEncolado,
  TrabajoEstado,
} from '@/shared/api/types';

const QUERY_DOCUMENTOS = `{
  documentos {
    id origin name type size created_at state num_chunks error_message
    duplicado_de parecido_a pct_nuevo_en_antiguo pct_antiguo_en_nuevo
    alcance enlaces_no_seguidos sin_cambios
  }
}`;

/**
 * query { documentos }. El resolver del gateway ya absorbe el 404 que manda
 * el backend cuando no hay ninguno: aqui "sin documentos" es, directamente,
 * una lista vacia.
 */
export async function obtenerDocumentos(
  opciones: { signal?: AbortSignal } = {},
): Promise<Documento[]> {
  const { documentos } = await graphql<{ documentos: Documento[] }>(
    QUERY_DOCUMENTOS,
    undefined,
    opciones,
  );
  return documentos;
}

const QUERY_CONTENIDO = `
  query($id: Int!) {
    contenido_documento(id: $id) {
      markdown paginas
      documento {
        id origin name type size created_at state num_chunks error_message
        alcance enlaces_no_seguidos
      }
    }
  }
`;

/**
 * query { contenido_documento }. Dos fallos distintos, y la pantalla explica
 * cada uno: el documento no existe (el resolver devuelve null, que se
 * traduce a `estado` 404) o existe pero no tiene contenido guardado (error
 * con `estado` 409, con el motivo en el mensaje).
 */
export async function obtenerContenidoDocumento(
  id: number,
  opciones: { signal?: AbortSignal } = {},
): Promise<ContenidoDocumento> {
  const { contenido_documento: contenido } = await graphql<{
    contenido_documento: ContenidoDocumento | null;
  }>(QUERY_CONTENIDO, { id }, opciones);
  if (contenido === null) {
    throw new ErrorApi('Ese documento no existe.', 'http', 404);
  }
  return contenido;
}

const MUTATION_ELIMINAR_DOCUMENTO = `
  mutation($id: Int!) {
    eliminar_documento(id: $id) { status id documento }
  }
`;

/**
 * mutation { eliminar_documento }. Por **id**: el nombre no es unico, y dos
 * ficheros distintos pueden llamarse igual. Hay dos desenlaces con status
 * 200: hay que mirar `status`, no si la mutation lanzo error.
 */
export async function eliminarDocumento(
  id: number,
  opciones: { signal?: AbortSignal } = {},
): Promise<DocumentoEliminado> {
  const { eliminar_documento: resultado } = await graphql<{
    eliminar_documento: DocumentoEliminado;
  }>(MUTATION_ELIMINAR_DOCUMENTO, { id }, opciones);
  return resultado;
}

/**
 * Extensiones que el backend sabe convertir. No las valida él (acepta
 * cualquier etiqueta en `type`), así que el filtro vive aquí para no mandar a
 * indexar algo que va a fallar a mitad de la ingesta.
 */
export const EXTENSIONES = ['pdf', 'docx', 'md', 'txt', 'html'] as const;

/** `type` se deriva de la extensión; el backend solo la propaga al payload. */
export function tipoDeRuta(ruta: string): string {
  const extension = ruta.split('.').pop()?.toLowerCase() ?? '';
  return extension && extension.length <= 5 ? extension : 'txt';
}

const MUTATION_INDEXAR = `
  mutation($filePath: String!, $type: String!) {
    indexar(file_path: $filePath, type: $type) { job_id status }
  }
`;

/**
 * mutation { indexar }. Encola la indexacion y devuelve el job_id.
 *
 * La ruta es única: reindexar la misma lanza un error con `estado` 409.
 */
export async function indexarFichero(
  rutaServidor: string,
  opciones: { signal?: AbortSignal } = {},
): Promise<TrabajoEncolado> {
  const { indexar } = await graphql<{ indexar: TrabajoEncolado }>(
    MUTATION_INDEXAR,
    { filePath: rutaServidor, type: tipoDeRuta(rutaServidor) },
    opciones,
  );
  return indexar;
}

const MUTATION_INDEXAR_URL = `
  mutation($url: String!) {
    indexar_url(url: $url) { job_id status actualiza }
  }
`;

/** mutation { indexar_url }. Encola la indexacion de una pagina web. */
export async function indexarUrl(
  url: string,
  opciones: { signal?: AbortSignal } = {},
): Promise<TrabajoEncolado> {
  const { indexar_url: resultado } = await graphql<{ indexar_url: TrabajoEncolado }>(
    MUTATION_INDEXAR_URL,
    { url },
    opciones,
  );
  return resultado;
}

/** Techo del cliente, en bytes. El backend aplica el suyo (APP_UPLOAD_MAX_BYTES). */
export const TAMANO_MAXIMO = 50 * 1024 * 1024;

/**
 * POST /indexar-fichero. Sube el fichero y encola su indexacion.
 *
 * Se queda en REST: es el proxy multipart del gateway, no pasa por GraphQL.
 * El nombre que viaja es el del fichero elegido; el backend se queda solo con
 * su último componente, así que no puede escribir fuera de su carpeta de
 * subidas. La ruta final llega en la respuesta.
 */
export function subirFichero(
  fichero: File,
  opciones: { signal?: AbortSignal } = {},
): Promise<FicheroEncolado> {
  const formulario = new FormData();
  formulario.append('fichero', fichero, fichero.name);

  return peticion<FicheroEncolado>('/indexar-fichero', {
    metodo: 'POST',
    cuerpo: formulario,
    signal: opciones.signal,
  });
}

const QUERY_TRABAJO = `
  query($jobId: String!) {
    trabajo(job_id: $jobId) {
      job_id status origin name num_chunks error_message
      documento_id relacionado { id name state } pct_nuevo_en_antiguo pct_antiguo_en_nuevo
      alcance enlaces_no_seguidos sin_cambios
    }
  }
`;

/**
 * query { trabajo }. Consulta el estado de una indexacion encolada.
 *
 * El resolver devuelve `null` si el job no existe; aqui se traduce a un
 * ErrorApi con `estado` 404, igual que antes viajaba el codigo HTTP, para que
 * el sondeo de useIngesta.ts siga reintentando sin cambios.
 */
export async function obtenerEstadoTrabajo(
  jobId: string,
  opciones: { signal?: AbortSignal } = {},
): Promise<TrabajoEstado> {
  const { trabajo } = await graphql<{ trabajo: TrabajoEstado | null }>(
    QUERY_TRABAJO,
    { jobId },
    opciones,
  );
  if (trabajo === null) {
    throw new ErrorApi('Trabajo no encontrado.', 'http', 404);
  }
  return trabajo;
}

const MUTATION_RESOLVER = `
  mutation($id: Int!, $accion: AccionResolver!) {
    resolver_documento(id: $id, accion: $accion) { id accion status job_id reemplaza }
  }
`;

/**
 * mutation { resolver_documento }. Lo que el usuario decide con un documento
 * casi igual a otro. Nunca se llama sin que el usuario lo haya elegido.
 */
export async function resolverDocumento(
  id: number,
  accion: AccionResolver,
  opciones: { signal?: AbortSignal } = {},
): Promise<Resolucion> {
  const { resolver_documento: resultado } = await graphql<{
    resolver_documento: Resolucion;
  }>(MUTATION_RESOLVER, { id, accion }, opciones);
  return resultado;
}

/** Qué se puede subir, por extensión. El backend no valida la lista. */
export function extensionAdmitida(nombre: string): boolean {
  return (EXTENSIONES as readonly string[]).includes(tipoDeRuta(nombre));
}
