import { graphql } from '@/shared/api/graphql';

/**
 * query { estadisticas }. Lo que hay indexado y lo que el RAG entrega al
 * modelo al responder. Las fechas llegan en ISO sin zona: son la hora local
 * del servidor, que es la de quien lo usa.
 */

export type DocumentoIndexado = {
  id: number;
  nombre: string;
  tipo: 'fichero' | 'url';
  fragmentos: number;
  indexado_en: string | null;
};

export type UsoDocumento = {
  /** null si el documento se borro: queda el nombre que tenia. */
  documento_id: number | null;
  nombre: string;
  existe: boolean;
  /** Respuestas en las que llego al modelo algun fragmento suyo. */
  veces: number;
  fragmentos: number;
  ultima_vez: string;
  score_medio: number | null;
};

export type Estadisticas = {
  ventana: { dias: number | null; desde: string | null; hasta: string };
  documentos: {
    total: number;
    por_estado: { estado: string; total: number }[];
    por_tipo: { tipo: 'fichero' | 'url'; total: number; indexados: number }[];
    indexados: number;
    fragmentos: number;
    primero_indexado: string | null;
    ultimo_indexado: string | null;
    lista: DocumentoIndexado[];
  };
  uso: {
    documentos_recuperados: number;
    mas_recuperados: UsoDocumento[];
    menos_recuperados: UsoDocumento[];
  };
  nunca_recuperados: DocumentoIndexado[];
  consultas: {
    total: number;
    contexto_pobre: number;
    con_reescritura: number;
    /** La primera consulta registrada. Antes no hay datos de uso. */
    registro_desde: string | null;
  };
};

const DOCUMENTO = 'id nombre tipo fragmentos indexado_en';
const USO = 'documento_id nombre existe veces fragmentos ultima_vez score_medio';

const QUERY = `query($dias: Int, $limite: Int!) {
  estadisticas(dias: $dias, limite: $limite) {
    ventana { dias desde hasta }
    documentos {
      total indexados fragmentos primero_indexado ultimo_indexado
      por_estado { estado total }
      por_tipo { tipo total indexados }
      lista { ${DOCUMENTO} }
    }
    uso {
      documentos_recuperados
      mas_recuperados { ${USO} }
      menos_recuperados { ${USO} }
    }
    nunca_recuperados { ${DOCUMENTO} }
    consultas { total contexto_pobre con_reescritura registro_desde }
  }
}`;

export async function obtenerEstadisticas(
  dias: number | null,
  opciones: { signal?: AbortSignal; limite?: number } = {},
): Promise<Estadisticas> {
  const { limite = 8, ...resto } = opciones;
  const { estadisticas } = await graphql<{ estadisticas: Estadisticas }>(
    QUERY,
    { dias, limite },
    resto,
  );
  return estadisticas;
}
