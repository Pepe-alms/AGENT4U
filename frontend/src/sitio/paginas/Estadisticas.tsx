import { useCallback, useEffect, useState, type ReactNode } from 'react';

import { useSearchParams } from 'react-router';
import { RotateCw } from 'lucide-react';

import { AnteriorSiguiente } from '@/sitio/componentes/AnteriorSiguiente';
import { CabeceraPagina } from '@/sitio/componentes/CabeceraPagina';
import { Migas } from '@/sitio/componentes/Migas';
import { Revelar } from '@/sitio/componentes/Revelar';
import { RUTA_APP, rutaAppConConversacion, rutaPorId } from '@/routes';
import {
  obtenerEstadisticas,
  type DocumentoIndexado,
  type Estadisticas as Datos,
  type PreguntaPobre,
  type UsoDocumento,
} from '@/shared/api/estadisticas';
import { ErrorApi } from '@/shared/api/errores';
import { Badge } from '@/shared/ui/Badge';
import { Button } from '@/shared/ui/Button';
import { Skeleton } from '@/shared/ui/Skeleton';
import { Spinner } from '@/shared/ui/Spinner';
import {
  QUE_SE_MIDE,
  VENTANAS,
  etiquetaEstado,
  fecha,
  fechaYHora,
  haceCuanto,
  plural,
  porcentaje,
  posicionesEnLinea,
  score,
  textoVentana,
  ventanaDeSlug,
  type Ventana,
} from '@/sitio/datos/estadisticas';

const FOCO =
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-texto';

/* ============================================================================
 * LOS DATOS
 * ==========================================================================*/

type Carga =
  | { fase: 'cargando'; datos?: Datos }
  | { fase: 'lista'; datos: Datos }
  | { fase: 'error'; error: unknown };

/** Lo ultimo que contesto el servidor, y a que peticion. */
type Resultado = { clave: string; datos?: Datos; error?: unknown };

/**
 * Pide las estadisticas de la ventana y las vuelve a pedir al cambiarla.
 *
 * "Cargando" no se guarda: se deduce de que lo ultimo que llego no es de la
 * peticion actual. Y mientras llegan los datos de otra ventana se siguen
 * enseñando los anteriores: vaciar la pagina para volver a llenarla 200ms
 * despues la haria saltar entera por elegir otro chip.
 */
function useEstadisticas(dias: number | null) {
  const [intento, setIntento] = useState(0);
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const clave = `${dias ?? 'todo'}:${intento}`;

  useEffect(() => {
    const control = new AbortController();
    obtenerEstadisticas(dias, { signal: control.signal }).then(
      (datos) => setResultado({ clave, datos }),
      (error: unknown) => {
        if (!control.signal.aborted) setResultado({ clave, error });
      },
    );
    return () => control.abort();
  }, [clave, dias]);

  const reintentar = useCallback(() => setIntento((n) => n + 1), []);

  let carga: Carga;
  if (resultado?.clave !== clave) carga = { fase: 'cargando', datos: resultado?.datos };
  else if (resultado.datos) carga = { fase: 'lista', datos: resultado.datos };
  else carga = { fase: 'error', error: resultado.error };
  return { carga, reintentar };
}

/* ============================================================================
 * PIEZAS
 * ==========================================================================*/

function Seccion({
  titulo,
  entradilla,
  children,
}: {
  titulo: string;
  entradilla?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-6 border-t border-borde pt-10">
      <Revelar>
        <h2 className="text-[1.375rem] font-medium tracking-[-0.02em]">{titulo}</h2>
        {entradilla ? (
          <p className="mt-2 max-w-[42rem] text-[0.9375rem] text-suave">{entradilla}</p>
        ) : null}
      </Revelar>
      {children}
    </section>
  );
}

/** Una cifra con su rotulo. Hairline: es una tarjeta de dato. */
function Cifra({
  valor,
  rotulo,
  detalle,
}: {
  valor: string;
  rotulo: string;
  detalle?: string;
}) {
  return (
    <div className="flex flex-col gap-1 rounded-m border border-borde p-5">
      <dt className="text-[0.8125rem] text-suave">{rotulo}</dt>
      <dd className="order-first text-[2rem] font-medium tracking-[-0.03em] tabular-nums">
        {valor}
      </dd>
      {detalle ? <dd className="text-[0.8125rem] text-tenue">{detalle}</dd> : null}
    </div>
  );
}

/** Un parrafo que dice por que no hay nada que enseñar. */
function Nota({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-m border border-dashed border-borde px-5 py-4 text-[0.9375rem] text-suave">
      {children}
    </p>
  );
}

/* --- 1. Que hay indexado --- */

const COLOR_ESTADO: Record<string, string> = {
  indexado: 'bg-acento',
  error: 'bg-error',
  'pendiente-decision': 'bg-aviso',
  duplicado: 'bg-borde-fuerte',
};

function QueHayIndexado({ datos }: { datos: Datos }) {
  const { documentos } = datos;
  const tipo = (t: 'fichero' | 'url') =>
    documentos.por_tipo.find((x) => x.tipo === t)?.indexados ?? 0;

  return (
    <Seccion
      titulo="Qué hay indexado"
      entradilla="Lo que hay ahora, sea cual sea el periodo elegido."
    >
      <dl className="grid gap-4 sm:grid-cols-3">
        <Cifra
          valor={documentos.indexados.toLocaleString('es-ES')}
          rotulo="documentos indexados"
          detalle={`de ${plural(documentos.total, 'documento', 'documentos')} en total`}
        />
        <Cifra
          valor={documentos.fragmentos.toLocaleString('es-ES')}
          rotulo="fragmentos en el índice"
        />
        <Cifra
          valor={`${tipo('fichero')} · ${tipo('url')}`}
          rotulo="ficheros · páginas web"
        />
      </dl>

      {documentos.total > 0 ? (
        <div className="flex flex-col gap-3">
          {/* La barra es decorativa: la leyenda de debajo dice lo mismo con
              numeros, y es lo que lee un lector de pantalla. */}
          <div
            className="flex h-3 overflow-hidden rounded-full bg-superficie-suave"
            aria-hidden="true"
          >
            {documentos.por_estado.map((e) => (
              <span
                key={e.estado}
                className={COLOR_ESTADO[e.estado] ?? 'bg-tenue'}
                style={{ inlineSize: `${(e.total / documentos.total) * 100}%` }}
              />
            ))}
          </div>
          <ul className="flex flex-wrap gap-x-5 gap-y-1 text-[0.8125rem] text-suave">
            {documentos.por_estado.map((e) => (
              <li key={e.estado} className="flex items-center gap-2">
                <span
                  className={`size-2.5 rounded-full ${COLOR_ESTADO[e.estado] ?? 'bg-tenue'}`}
                  aria-hidden="true"
                />
                {etiquetaEstado(e.estado)}:{' '}
                <span className="tabular-nums text-texto">{e.total}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Seccion>
  );
}

/* --- 2. Cuando entro --- */

function CuandoEntro({ datos, ahora }: { datos: Datos; ahora: Date }) {
  const { lista, primero_indexado: primero, ultimo_indexado: ultimo } = datos.documentos;
  const conFecha = lista.filter((d): d is DocumentoIndexado & { indexado_en: string } =>
    Boolean(d.indexado_en),
  );
  const posiciones = posicionesEnLinea(conFecha.map((d) => d.indexado_en));

  return (
    <Seccion
      titulo="Cuándo entró"
      entradilla={
        primero && ultimo ? (
          <>
            El primero se indexó el {fecha(primero)}; el último,{' '}
            {haceCuanto(ultimo, ahora)}.
          </>
        ) : undefined
      }
    >
      {conFecha.length === 0 ? (
        <Nota>Todavía no se ha indexado ningún documento.</Nota>
      ) : (
        <>
          <svg
            viewBox="0 0 1000 40"
            preserveAspectRatio="none"
            className="h-10 w-full text-texto"
            role="img"
            aria-label={`${plural(conFecha.length, 'documento indexado', 'documentos indexados')} entre el ${fecha(primero!)} y el ${fecha(ultimo!)}`}
          >
            <line
              x1="0"
              y1="20"
              x2="1000"
              y2="20"
              className="stroke-borde"
              strokeWidth="1"
            />
            {posiciones.map((x, i) => (
              <rect
                key={conFecha[i]!.id}
                x={10 + x * 980 - 1.5}
                y="8"
                width="3"
                height="24"
                rx="1.5"
                className="fill-current"
                opacity="0.7"
              />
            ))}
          </svg>
          <div className="-mt-4 flex justify-between text-[0.75rem] text-tenue tabular-nums">
            <span>{fecha(primero!)}</span>
            <span>{fecha(ultimo!)}</span>
          </div>

          <details className="group">
            <summary
              className={`cursor-pointer rounded-full text-[0.875rem] font-medium text-suave hover:text-texto ${FOCO}`}
            >
              Ver los {plural(conFecha.length, 'documento', 'documentos')}, del más
              reciente al más antiguo
            </summary>
            <ol className="mt-4 flex flex-col divide-y divide-borde">
              {lista.map((d) => (
                <li
                  key={d.id}
                  className="flex items-baseline justify-between gap-4 py-2.5"
                >
                  <span className="min-w-0 truncate text-[0.9375rem]" title={d.nombre}>
                    {d.nombre}
                  </span>
                  <span className="shrink-0 text-[0.8125rem] text-tenue tabular-nums">
                    {d.indexado_en ? fecha(d.indexado_en) : '—'}
                  </span>
                </li>
              ))}
            </ol>
          </details>
        </>
      )}
    </Seccion>
  );
}

/* --- 3. Que usa el RAG --- */

function FilaUso({
  uso,
  maximo,
  ahora,
}: {
  uso: UsoDocumento;
  maximo: number;
  ahora: Date;
}) {
  return (
    <li className="flex flex-col gap-2 py-4">
      <div className="flex items-baseline justify-between gap-4">
        <span className="flex min-w-0 items-center gap-2">
          <span className="truncate text-[0.9375rem] font-medium" title={uso.nombre}>
            {uso.nombre}
          </span>
          {uso.existe ? null : <Badge>borrado</Badge>}
        </span>
        <span className="shrink-0 text-[0.9375rem] tabular-nums">
          {plural(uso.veces, 'respuesta', 'respuestas')}
        </span>
      </div>
      <span
        className="block h-1.5 overflow-hidden rounded-full bg-superficie-suave"
        aria-hidden="true"
      >
        <span
          className="block h-full rounded-full bg-acento"
          style={{ inlineSize: `${Math.max(2, (uso.veces / maximo) * 100)}%` }}
        />
      </span>
      <span className="text-[0.8125rem] text-tenue">
        Última vez {haceCuanto(uso.ultima_vez, ahora)} ·{' '}
        {plural(uso.fragmentos, 'fragmento entregado', 'fragmentos entregados')} · score
        medio <span className="tabular-nums">{score(uso.score_medio)}</span>
      </span>
    </li>
  );
}

function QueUsa({
  datos,
  ventana,
  ahora,
}: {
  datos: Datos;
  ventana: Ventana;
  ahora: Date;
}) {
  const { uso, consultas } = datos;
  const maximo = Math.max(1, ...uso.mas_recuperados.map((u) => u.veces));

  let cuerpo: ReactNode;
  if (consultas.registro_desde === null) {
    cuerpo = (
      <Nota>Aún no hay uso registrado: se empieza a medir con la primera pregunta.</Nota>
    );
  } else if (uso.mas_recuperados.length === 0) {
    cuerpo = <Nota>Ningún documento ha llegado al modelo {textoVentana(ventana)}.</Nota>;
  } else {
    cuerpo = (
      <>
        <ol className="flex flex-col divide-y divide-borde" aria-label="Los más usados">
          {uso.mas_recuperados.map((u) => (
            <FilaUso
              key={`${u.documento_id}-${u.nombre}`}
              uso={u}
              maximo={maximo}
              ahora={ahora}
            />
          ))}
        </ol>
        {uso.menos_recuperados.length > 0 ? (
          <div className="flex flex-col gap-2">
            <h3 className="text-[1.0625rem] font-medium tracking-[-0.01em]">
              Los que menos
            </h3>
            <ol
              className="flex flex-col divide-y divide-borde"
              aria-label="Los menos usados"
            >
              {uso.menos_recuperados.map((u) => (
                <FilaUso
                  key={`${u.documento_id}-${u.nombre}`}
                  uso={u}
                  maximo={maximo}
                  ahora={ahora}
                />
              ))}
            </ol>
          </div>
        ) : null}
      </>
    );
  }

  return (
    <Seccion
      titulo="Qué usa el RAG"
      entradilla={
        consultas.registro_desde === null ? undefined : (
          <>
            {plural(
              uso.documentos_recuperados,
              'documento ha llegado',
              'documentos han llegado',
            )}{' '}
            al modelo {textoVentana(ventana)}. Las veces son respuestas en las que entró
            al menos un fragmento suyo; el score es el del reordenador.
          </>
        )
      }
    >
      {cuerpo}
    </Seccion>
  );
}

/* --- 4. Que no usa nunca --- */

function QueNoUsa({
  datos,
  ventana,
  ahora,
}: {
  datos: Datos;
  ventana: Ventana;
  ahora: Date;
}) {
  const { nunca_recuperados: nunca, consultas, documentos } = datos;

  let cuerpo: ReactNode;
  if (consultas.registro_desde === null) {
    cuerpo = (
      <Nota>
        Sin preguntas registradas todavía no se puede saber qué documentos no se usan.
      </Nota>
    );
  } else if (documentos.indexados === 0) {
    cuerpo = <Nota>No hay documentos indexados.</Nota>;
  } else if (nunca.length === 0) {
    cuerpo = (
      <Nota>
        Todos los documentos indexados han llegado al modelo al menos una vez{' '}
        {textoVentana(ventana)}.
      </Nota>
    );
  } else {
    cuerpo = (
      <ol className="flex flex-col divide-y divide-borde">
        {nunca.map((d) => (
          <li key={d.id} className="flex items-baseline justify-between gap-4 py-3">
            <span className="min-w-0 truncate text-[0.9375rem]" title={d.nombre}>
              {d.nombre}
            </span>
            <span className="shrink-0 text-[0.8125rem] text-tenue">
              {plural(d.fragmentos, 'fragmento', 'fragmentos')}
              {d.indexado_en ? ` · indexado ${haceCuanto(d.indexado_en, ahora)}` : ''}
            </span>
          </li>
        ))}
      </ol>
    );
  }

  return (
    <Seccion
      titulo="Qué no usa nunca"
      entradilla={
        consultas.registro_desde === null || nunca.length === 0 ? undefined : (
          <>
            {plural(
              nunca.length,
              'documento indexado no ha llegado',
              'documentos indexados no han llegado',
            )}{' '}
            al modelo {textoVentana(ventana)}, del que lleva más tiempo dentro al más
            reciente.
          </>
        )
      }
    >
      {cuerpo}
    </Seccion>
  );
}

/* --- 5. Que se pregunta y no esta --- */

function QueNoEsta({ datos, ventana }: { datos: Datos; ventana: Ventana }) {
  const { consultas } = datos;

  return (
    <Seccion
      titulo="Qué se pregunta y no está"
      entradilla="Contexto pobre: ni el mejor fragmento encontrado pasó el umbral del reordenador, que es lo que pasa cuando la respuesta no está en los documentos. La reescritura es el segundo intento de buscar con otras palabras."
    >
      {consultas.total === 0 ? (
        <Nota>
          {consultas.registro_desde === null
            ? 'Todavía no se ha hecho ninguna pregunta.'
            : `Ninguna pregunta ${textoVentana(ventana)}.`}
        </Nota>
      ) : (
        <dl className="grid gap-4 sm:grid-cols-3">
          <Cifra
            valor={consultas.total.toLocaleString('es-ES')}
            rotulo="preguntas respondidas"
          />
          <Cifra
            valor={porcentaje(consultas.contexto_pobre, consultas.total)}
            rotulo="con contexto pobre"
            detalle={plural(consultas.contexto_pobre, 'pregunta', 'preguntas')}
          />
          <Cifra
            valor={porcentaje(consultas.con_reescritura, consultas.total)}
            rotulo="necesitaron reescritura"
            detalle={plural(consultas.con_reescritura, 'pregunta', 'preguntas')}
          />
        </dl>
      )}

      {consultas.pobres_recientes.length > 0 ? (
        <div className="flex flex-col gap-2">
          <h3 className="text-[1.0625rem] font-medium tracking-[-0.01em]">
            {consultas.contexto_pobre > consultas.pobres_recientes.length
              ? `Las ${consultas.pobres_recientes.length} últimas que no encontraron respuesta`
              : 'Las que no encontraron respuesta'}
          </h3>
          <p className="text-[0.875rem] text-suave">
            Lo que se preguntó y no estaba en los documentos: lo que falta por indexar.
          </p>
          <ol
            className="flex flex-col divide-y divide-borde"
            aria-label="Preguntas sin contexto"
          >
            {consultas.pobres_recientes.map((c, i) => (
              <FilaPreguntaPobre key={`${c.fecha}-${i}`} consulta={c} />
            ))}
          </ol>
        </div>
      ) : null}
    </Seccion>
  );
}

/** Una pregunta que acabo con contexto pobre, con su fecha y su conversacion. */
function FilaPreguntaPobre({ consulta }: { consulta: PreguntaPobre }) {
  return (
    <li className="flex flex-col gap-1 py-3">
      {consulta.pregunta ? (
        <q className="text-[0.9375rem] [quotes:none]">{consulta.pregunta}</q>
      ) : (
        <span className="text-[0.9375rem] text-tenue italic">
          Pregunta no guardada (anterior al registro de preguntas)
        </span>
      )}
      <span className="flex flex-wrap items-center gap-x-2 text-[0.8125rem] text-tenue">
        <time dateTime={consulta.fecha}>{fechaYHora(consulta.fecha)}</time>
        {consulta.reescrituras > 0 ? (
          <span>· {plural(consulta.reescrituras, 'reescritura', 'reescrituras')}</span>
        ) : null}
        <span>·</span>
        {consulta.conversacion_id !== null ? (
          // La aplicacion es otro arbol: `<a>` y no `<Link>`.
          <a
            href={rutaAppConConversacion(consulta.conversacion_id)}
            className={`rounded-s font-medium text-suave underline underline-offset-2 hover:text-texto ${FOCO}`}
          >
            Ver la conversación
          </a>
        ) : (
          <span>conversación borrada</span>
        )}
      </span>
    </li>
  );
}

/* --- Los estados que no son datos --- */

function Esqueleto() {
  return (
    <div className="flex flex-col gap-14" aria-hidden="true">
      {[0, 1, 2].map((n) => (
        <div key={n} className="flex flex-col gap-6 border-t border-borde pt-10">
          <Skeleton ancho="14rem" alto="1.5rem" />
          <div className="grid gap-4 sm:grid-cols-3">
            <Skeleton alto="6.5rem" />
            <Skeleton alto="6.5rem" />
            <Skeleton alto="6.5rem" />
          </div>
        </div>
      ))}
    </div>
  );
}

/**
 * La carga, visible arriba: el esqueleto queda debajo de la portada, fuera de
 * la pantalla en un portatil. Oculto a lectores, que ya oyen la region viva.
 */
function Cargando() {
  return (
    <p className="flex items-center gap-3 text-[0.9375rem] text-suave" aria-hidden="true">
      <Spinner tamano="sm" />
      Cargando las estadísticas…
    </p>
  );
}

function mensajeDeError(error: unknown): string {
  if (error instanceof ErrorApi) {
    if (error.tipo === 'red')
      return 'El servidor no responde. Comprueba que el gateway está arrancado.';
    if (error.tipo === 'tiempo') return 'El servidor tardó demasiado en responder.';
    return error.message;
  }
  return 'Error inesperado.';
}

function SinConexion({
  error,
  onReintentar,
}: {
  error: unknown;
  onReintentar: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-4 rounded-m border border-borde px-6 py-8"
    >
      <div className="flex flex-col gap-1">
        <p className="text-[1.0625rem] font-medium">
          No se han podido cargar las estadísticas
        </p>
        <p className="text-[0.9375rem] text-suave">{mensajeDeError(error)}</p>
      </div>
      <Button variante="secundario" tamano="sm" onClick={onReintentar}>
        <RotateCw size={14} strokeWidth={1.75} aria-hidden="true" />
        Reintentar
      </Button>
    </div>
  );
}

function SistemaVacio() {
  return (
    <div className="flex flex-col items-start gap-4 rounded-m border border-dashed border-borde px-6 py-8">
      <div className="flex flex-col gap-1">
        <p className="text-[1.0625rem] font-medium">Todavía no hay nada que medir</p>
        <p className="max-w-[40rem] text-[0.9375rem] text-suave">
          No hay documentos indexados ni preguntas hechas. En cuanto indexes un documento
          y le preguntes algo al agente, aquí verás qué entró y qué usa.
        </p>
      </div>
      {/* La aplicacion es otro arbol: `<a>` y no `<Link>`, como en la barra. */}
      <a
        href={RUTA_APP}
        className={`rounded-full bg-acento px-5 py-2 text-[0.875rem] font-medium text-sobre-acento transition-colors hover:bg-acento-hover ${FOCO}`}
      >
        Abrir el agente
      </a>
    </div>
  );
}

/* --- El selector de ventana --- */

function SelectorVentana({
  activa,
  onElegir,
}: {
  activa: Ventana;
  onElegir: (ventana: Ventana) => void;
}) {
  return (
    <ul className="flex flex-wrap gap-2" aria-label="Periodo">
      {VENTANAS.map((v) => {
        const seleccionada = v.slug === activa.slug;
        return (
          <li key={v.slug}>
            <button
              type="button"
              aria-pressed={seleccionada}
              onClick={() => onElegir(v)}
              className={[
                'rounded-full border px-4 py-2 text-[0.875rem] font-medium transition-colors',
                FOCO,
                seleccionada
                  ? 'border-acento bg-acento text-sobre-acento'
                  : 'border-borde text-texto hover:bg-superficie-suave',
              ].join(' ')}
            >
              {v.etiqueta}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/* ============================================================================
 * LA PAGINA
 * ==========================================================================*/

function Estadisticas() {
  const ruta = rutaPorId('estadisticas')!;

  // La ventana vive en la query, como el filtro de Tecnologias: la vista se
  // comparte con un enlace y sobrevive a recargar.
  const [params, setParams] = useSearchParams();
  const ventana = ventanaDeSlug(params.get('ventana'));
  const elegir = useCallback(
    (v: Ventana) => {
      const siguientes = new URLSearchParams(params);
      siguientes.set('ventana', v.slug);
      // `replace`: cambiar el periodo no es navegar.
      setParams(siguientes, { replace: true });
    },
    [params, setParams],
  );

  const { carga, reintentar } = useEstadisticas(ventana.dias);
  const datos = carga.fase === 'error' ? undefined : carga.datos;
  // "Hace 3 días" se cuenta desde la hora del servidor, no la del navegador.
  const ahora = datos ? new Date(datos.ventana.hasta) : new Date();

  // El error y la primera carga van en la cabecera, antes de la portada: aquí
  // abajo quedarían fuera de la pantalla y parecería que no pasa nada.
  let aviso: ReactNode = null;
  let contenido: ReactNode;
  if (carga.fase === 'error') {
    aviso = <SinConexion error={carga.error} onReintentar={reintentar} />;
    contenido = null;
  } else if (!datos) {
    aviso = <Cargando />;
    contenido = <Esqueleto />;
  } else if (datos.documentos.total === 0 && datos.consultas.registro_desde === null) {
    contenido = <SistemaVacio />;
  } else {
    contenido = (
      <div className="flex flex-col gap-14">
        <QueHayIndexado datos={datos} />
        <CuandoEntro datos={datos} ahora={ahora} />
        <QueUsa datos={datos} ventana={ventana} ahora={ahora} />
        <QueNoUsa datos={datos} ventana={ventana} ahora={ahora} />
        <QueNoEsta datos={datos} ventana={ventana} />
      </div>
    );
  }

  const registroDesde = datos?.consultas.registro_desde;

  return (
    <>
      <Migas id="estadisticas" />
      <CabeceraPagina
        eyebrow={ruta.eyebrow!}
        titulo={ruta.titulo!}
        entradilla={ruta.entradilla!}
        paleta={ruta.paleta!}
        forma={ruta.forma}
        aviso={aviso}
      />

      <section
        className="flex flex-col gap-10 py-16 sm:py-20"
        aria-busy={carga.fase === 'cargando'}
      >
        <Revelar>
          <div className="flex flex-col gap-4">
            <SelectorVentana activa={ventana} onElegir={elegir} />
            <p className="text-[0.875rem] text-suave">
              {QUE_SE_MIDE}
              {registroDesde ? ` Hay registro desde el ${fecha(registroDesde)}.` : ''}
            </p>
          </div>
        </Revelar>

        {contenido}

        <span className="solo-lectores" aria-live="polite">
          {carga.fase === 'cargando' ? 'Cargando las estadísticas' : ''}
        </span>
      </section>

      <AnteriorSiguiente id="estadisticas" />
    </>
  );
}

export default Estadisticas;
