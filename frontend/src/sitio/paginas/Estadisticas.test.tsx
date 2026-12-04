import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';

import Estadisticas from '@/sitio/paginas/Estadisticas';
import { ErrorApi } from '@/shared/api/errores';
import type { Estadisticas as Datos } from '@/shared/api/estadisticas';
import { obtenerEstadisticas } from '@/shared/api/estadisticas';

vi.mock('@/shared/api/estadisticas', () => ({ obtenerEstadisticas: vi.fn() }));
const pedir = vi.mocked(obtenerEstadisticas);

const VACIO: Datos = {
  ventana: { dias: 30, desde: '2026-11-02T12:00:00', hasta: '2026-12-02T12:00:00' },
  documentos: {
    total: 0,
    por_estado: [],
    por_tipo: [],
    indexados: 0,
    fragmentos: 0,
    primero_indexado: null,
    ultimo_indexado: null,
    lista: [],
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
};

const doc = (id: number, nombre: string, indexado_en: string) => ({
  id,
  nombre,
  tipo: 'fichero' as const,
  fragmentos: 12,
  indexado_en,
});

const CON_DOCUMENTOS_SIN_PREGUNTAS: Datos = {
  ...VACIO,
  documentos: {
    total: 3,
    por_estado: [
      { estado: 'indexado', total: 2 },
      { estado: 'error', total: 1 },
    ],
    por_tipo: [{ tipo: 'fichero', total: 3, indexados: 2 }],
    indexados: 2,
    fragmentos: 24,
    primero_indexado: '2026-11-01T10:00:00',
    ultimo_indexado: '2026-11-30T10:00:00',
    lista: [
      doc(2, 'b.pdf', '2026-11-30T10:00:00'),
      doc(1, 'a.pdf', '2026-11-01T10:00:00'),
    ],
  },
  nunca_recuperados: [
    doc(1, 'a.pdf', '2026-11-01T10:00:00'),
    doc(2, 'b.pdf', '2026-11-30T10:00:00'),
  ],
};

const CON_USO: Datos = {
  ...CON_DOCUMENTOS_SIN_PREGUNTAS,
  uso: {
    documentos_recuperados: 2,
    mas_recuperados: [
      {
        documento_id: 2,
        nombre: 'b.pdf',
        existe: true,
        veces: 5,
        fragmentos: 9,
        ultima_vez: '2026-12-01T10:00:00',
        score_medio: 4.46,
      },
      {
        documento_id: null,
        nombre: 'viejo.pdf',
        existe: false,
        veces: 1,
        fragmentos: 1,
        ultima_vez: '2026-11-20T10:00:00',
        score_medio: -0.5,
      },
    ],
    menos_recuperados: [],
  },
  nunca_recuperados: [doc(1, 'a.pdf', '2026-11-01T10:00:00')],
  consultas: {
    total: 8,
    contexto_pobre: 3,
    con_reescritura: 1,
    registro_desde: '2026-11-15T09:00:00',
    pobres_recientes: [
      {
        fecha: '2026-12-01T09:30:00',
        pregunta: '¿Qué dice el RGPD sobre las cookies?',
        reescrituras: 2,
        conversacion_id: 54321,
      },
      {
        fecha: '2026-11-28T18:00:00',
        pregunta: '¿Horario de la biblioteca?',
        reescrituras: 0,
        conversacion_id: null,
      },
      {
        fecha: '2026-11-16T10:00:00',
        pregunta: null,
        reescrituras: 0,
        conversacion_id: null,
      },
    ],
  },
};

function montar(ruta = '/estadisticas') {
  const router = createMemoryRouter(
    [{ path: '/estadisticas', element: <Estadisticas /> }],
    {
      initialEntries: [ruta],
    },
  );
  render(<RouterProvider router={router} />);
  return router;
}

afterEach(() => pedir.mockReset());

describe('Estadisticas', () => {
  it('mientras carga está ocupada y dice lo que mide', () => {
    pedir.mockReturnValue(new Promise(() => {}));
    montar();

    // Una vez visible arriba (oculta a lectores) y otra en la región viva.
    const [visible, viva] = screen.getAllByText(/Cargando las estadísticas/);
    expect(visible).toHaveAttribute('aria-hidden', 'true');
    expect(viva).toHaveAttribute('aria-live', 'polite');
    expect(screen.getByText(/no lo que el modelo acaba citando/)).toBeInTheDocument();
    expect(pedir).toHaveBeenCalledWith(30, expect.anything());
  });

  it('con el sistema recién montado lo dice y lleva al agente', async () => {
    pedir.mockResolvedValue(VACIO);
    montar();

    expect(await screen.findByText('Todavía no hay nada que medir')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Abrir el agente' })).toHaveAttribute(
      'href',
      '/app',
    );
  });

  it('con documentos pero sin preguntas no da a todos por no usados', async () => {
    pedir.mockResolvedValue(CON_DOCUMENTOS_SIN_PREGUNTAS);
    montar();

    expect(await screen.findByText('Qué hay indexado')).toBeInTheDocument();
    expect(screen.getByText(/Aún no hay uso registrado/)).toBeInTheDocument();
    expect(
      screen.getByText(/no se puede saber qué documentos no se usan/),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Todavía no se ha hecho ninguna pregunta.'),
    ).toBeInTheDocument();
  });

  it('con uso enseña los más usados, los borrados y los nunca usados', async () => {
    pedir.mockResolvedValue(CON_USO);
    montar();

    const mas = await screen.findByRole('list', { name: 'Los más usados' });
    expect(within(mas).getByText('b.pdf')).toBeInTheDocument();
    expect(within(mas).getByText('5 respuestas')).toBeInTheDocument();
    expect(within(mas).getByText('borrado')).toBeInTheDocument();
    expect(screen.getByText(/Hay registro desde el/)).toBeInTheDocument();
    expect(screen.getByText(/1 documento indexado no ha llegado/)).toBeInTheDocument();
    expect(screen.getByText('con contexto pobre')).toBeInTheDocument();
  });

  it('enseña las preguntas que acabaron con contexto pobre, con su conversación si sigue', async () => {
    pedir.mockResolvedValue(CON_USO);
    montar();

    const lista = await screen.findByRole('list', { name: 'Preguntas sin contexto' });
    const [rgpd, biblioteca, antigua] = within(lista).getAllByRole('listitem');
    expect(rgpd).toHaveTextContent('¿Qué dice el RGPD sobre las cookies?');
    expect(rgpd).toHaveTextContent('2 reescrituras');
    expect(
      within(rgpd!).getByRole('link', { name: 'Ver la conversación' }),
    ).toHaveAttribute('href', '/app?conversacion=54321');
    expect(biblioteca).toHaveTextContent('conversación borrada');
    expect(within(biblioteca!).queryByRole('link')).not.toBeInTheDocument();
    expect(antigua).toHaveTextContent('Pregunta no guardada');
  });

  it('cambiar de periodo vuelve a pedir y lo deja en la URL', async () => {
    pedir.mockResolvedValue(CON_USO);
    const router = montar();
    await screen.findByText('Qué usa el RAG');

    await userEvent.click(screen.getByRole('button', { name: '7 días' }));

    expect(pedir).toHaveBeenLastCalledWith(7, expect.anything());
    expect(router.state.location.search).toBe('?ventana=7');
    expect(screen.getByRole('button', { name: '7 días' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('si el gateway no responde lo dice y deja reintentar', async () => {
    pedir.mockRejectedValueOnce(new ErrorApi('Failed to fetch', 'red'));
    pedir.mockResolvedValueOnce(CON_USO);
    montar('/estadisticas?ventana=todo');

    const aviso = await screen.findByRole('alert');
    expect(aviso).toHaveTextContent('el gateway está arrancado');
    // En la cabecera, antes de la portada, y no debajo.
    expect(aviso.closest('header')).not.toBeNull();
    expect(pedir).toHaveBeenCalledWith(null, expect.anything());

    await userEvent.click(within(aviso).getByRole('button', { name: 'Reintentar' }));

    expect(await screen.findByText('Qué usa el RAG')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
