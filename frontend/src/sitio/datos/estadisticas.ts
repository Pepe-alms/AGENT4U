/**
 * Textos y cuentas de la pagina de estadisticas. Sin React: lo que se puede
 * probar sin montar nada vive aqui.
 */

/** La linea que dice que se mide. Va tal cual en la pantalla. */
export const QUE_SE_MIDE =
  'Se mide lo que se entrega al modelo al responder, no lo que el modelo acaba citando.';

export type Ventana = { slug: string; dias: number | null; etiqueta: string };

export const VENTANAS: Ventana[] = [
  { slug: '7', dias: 7, etiqueta: '7 días' },
  { slug: '30', dias: 30, etiqueta: '30 días' },
  { slug: 'todo', dias: null, etiqueta: 'Todo' },
];

const VENTANA_DEFECTO = VENTANAS[1]!;

/** La ventana de la query (`?ventana=7`). Una que no exista es la de defecto. */
export function ventanaDeSlug(slug: string | null): Ventana {
  return VENTANAS.find((v) => v.slug === slug) ?? VENTANA_DEFECTO;
}

/** "en los últimos 7 días" / "desde que hay registro". */
export function textoVentana(ventana: Ventana): string {
  return ventana.dias === null
    ? 'desde que hay registro'
    : `en los últimos ${ventana.dias} días`;
}

/** Los estados de `documents.state`, como se leen. Uno nuevo sale tal cual. */
const ESTADOS: Record<string, string> = {
  indexado: 'Indexados',
  error: 'Con error',
  duplicado: 'Duplicados',
  'pendiente-decision': 'Pendientes de decidir',
  'en-cola': 'En cola',
  indexando: 'Indexándose',
  pendiente: 'Pendientes',
};

export function etiquetaEstado(estado: string): string {
  return ESTADOS[estado] ?? estado;
}

export function plural(n: number, uno: string, varios: string): string {
  return `${n.toLocaleString('es-ES')} ${n === 1 ? uno : varios}`;
}

/** "25 %". Sin total no hay porcentaje que dar. */
export function porcentaje(parte: number, total: number): string {
  if (total === 0) return '—';
  return new Intl.NumberFormat('es-ES', {
    style: 'percent',
    maximumFractionDigits: 0,
  }).format(parte / total);
}

const FECHA = new Intl.DateTimeFormat('es-ES', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

/** "2 dic 2026". Las fechas del servidor vienen sin zona: hora local. */
export function fecha(iso: string): string {
  return FECHA.format(new Date(iso));
}

const FECHA_Y_HORA = new Intl.DateTimeFormat('es-ES', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});

/** "1 dic 2026, 09:30": dos preguntas del mismo dia se distinguen por la hora. */
export function fechaYHora(iso: string): string {
  return FECHA_Y_HORA.format(new Date(iso));
}

const DIA_MS = 24 * 60 * 60 * 1000;

/** "hoy", "ayer", "hace 5 días", "hace 3 meses", "hace 2 años". */
export function haceCuanto(iso: string, ahora: Date): string {
  const inicioDe = (d: Date) =>
    new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const dias = Math.round((inicioDe(ahora) - inicioDe(new Date(iso))) / DIA_MS);
  if (dias <= 0) return 'hoy';
  if (dias === 1) return 'ayer';
  if (dias < 60) return `hace ${dias} días`;
  const meses = Math.round(dias / 30);
  if (meses < 24) return `hace ${meses} meses`;
  return `hace ${Math.round(dias / 365)} años`;
}

/**
 * Donde cae cada fecha en la linea de tiempo, de 0 a 1. Si todas son del
 * mismo momento, en el centro: una linea de un solo punto no tiene extremos.
 */
export function posicionesEnLinea(fechas: string[]): number[] {
  const tiempos = fechas.map((f) => new Date(f).getTime());
  const min = Math.min(...tiempos);
  const max = Math.max(...tiempos);
  if (tiempos.length === 0) return [];
  if (max === min) return tiempos.map(() => 0.5);
  return tiempos.map((t) => (t - min) / (max - min));
}

/** El score del cross-encoder, sin acotar: con un decimal y su signo. */
export function score(valor: number | null): string {
  if (valor === null) return '—';
  return valor.toLocaleString('es-ES', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    signDisplay: 'exceptZero',
  });
}
