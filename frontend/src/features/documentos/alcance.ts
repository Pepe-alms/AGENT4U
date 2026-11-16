/**
 * El aviso de alcance de un documento de tipo url: se ha leído esa página y
 * no las que enlaza. Un único texto para la cola, la lista y el visor, para
 * que digan exactamente lo mismo.
 */
export function textoAlcance(enlacesNoSeguidos: number | null | undefined): string {
  const base = 'Solo se ha leído esta página, no las que enlaza';
  if (enlacesNoSeguidos == null) return `${base}.`;
  if (enlacesNoSeguidos === 0) return 'Solo se ha leído esta página (no enlaza a otras).';
  const enlaces = enlacesNoSeguidos === 1 ? '1 enlace' : `${enlacesNoSeguidos} enlaces`;
  return `${base} (${enlaces} sin seguir).`;
}

/** La etiqueta corta, para las listas. */
export const ETIQUETA_UNA_PAGINA = '1 página';
