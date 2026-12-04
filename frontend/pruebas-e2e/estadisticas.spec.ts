import { expect, test, type Page } from '@playwright/test';

/**
 * La pantalla de estadisticas, contra el servidor falso. Cada prueba en su
 * propia sesion. El servidor falso no registra uso: los casos con uso y con
 * el gateway caido se montan interceptando la consulta.
 */
const API = 'http://localhost:8099';

test.beforeEach(async ({ page }, info) => {
  await page.setExtraHTTPHeaders({
    'x-sesion-prueba': `estadisticas-${info.project.name}-${info.testId}`,
  });
});

/** Intercepta solo la consulta de estadisticas; el resto sigue su camino. */
async function interceptar(
  page: Page,
  responder: (route: Parameters<Parameters<Page['route']>[1]>[0]) => Promise<void>,
) {
  await page.route('**/graphql', async (route) => {
    if (route.request().postData()?.includes('estadisticas')) return responder(route);
    return route.continue();
  });
}

const CON_USO = {
  ventana: { dias: 30, desde: '2026-11-02T12:00:00', hasta: '2026-12-02T12:00:00' },
  documentos: {
    total: 2,
    por_estado: [{ estado: 'indexado', total: 2 }],
    por_tipo: [{ tipo: 'fichero', total: 2, indexados: 2 }],
    indexados: 2,
    fragmentos: 24,
    primero_indexado: '2026-11-01T10:00:00',
    ultimo_indexado: '2026-11-30T10:00:00',
    lista: [
      {
        id: 2,
        nombre: 'manual-cap.pdf',
        tipo: 'fichero',
        fragmentos: 12,
        indexado_en: '2026-11-30T10:00:00',
      },
      {
        id: 1,
        nombre: 'olvidado.pdf',
        tipo: 'fichero',
        fragmentos: 12,
        indexado_en: '2026-11-01T10:00:00',
      },
    ],
  },
  uso: {
    documentos_recuperados: 1,
    mas_recuperados: [
      {
        documento_id: 2,
        nombre: 'manual-cap.pdf',
        existe: true,
        veces: 7,
        fragmentos: 15,
        ultima_vez: '2026-12-01T10:00:00',
        score_medio: 3.2,
      },
    ],
    menos_recuperados: [],
  },
  nunca_recuperados: [
    {
      id: 1,
      nombre: 'olvidado.pdf',
      tipo: 'fichero',
      fragmentos: 12,
      indexado_en: '2026-11-01T10:00:00',
    },
  ],
  consultas: {
    total: 9,
    contexto_pobre: 3,
    con_reescritura: 2,
    registro_desde: '2026-11-15T09:00:00',
    pobres_recientes: [
      {
        fecha: '2026-12-01T09:30:00',
        pregunta: '¿Qué dice el RGPD sobre las cookies?' as string | null,
        reescrituras: 2,
        conversacion_id: null as number | null,
      },
    ],
  },
};

test('se llega desde la portada y, recién montado, dice que no hay nada que medir', async ({
  page,
}) => {
  await page.goto('/home');
  await page.getByRole('link', { name: /Qué hay indexado y qué usa el RAG/ }).click();

  await expect(page).toHaveURL(/\/estadisticas$/);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    'Qué hay indexado y qué usa el RAG',
  );
  await expect(page.getByText('Todavía no hay nada que medir')).toBeVisible();
  await expect(page.getByText(/no lo que el modelo acaba citando/)).toBeVisible();
});

test('con un documento indexado y sin preguntas, no lo da por no usado', async ({
  page,
  request,
}, info) => {
  const subida = await request.post(`${API}/indexar-fichero`, {
    headers: { 'x-sesion-prueba': `estadisticas-${info.project.name}-${info.testId}` },
    multipart: {
      fichero: {
        name: 'manual-cap.pdf',
        mimeType: 'application/pdf',
        buffer: Buffer.from('%PDF'),
      },
    },
  });
  expect(subida.status()).toBe(202);

  await page.goto('/estadisticas');

  await expect(
    page.getByRole('heading', { name: 'Qué hay indexado', exact: true }),
  ).toBeVisible();
  await expect(page.getByText('Indexados:')).toBeVisible();
  await expect(page.getByText(/Aún no hay uso registrado/)).toBeVisible();
  await expect(
    page.getByText(/no se puede saber qué documentos no se usan/),
  ).toBeVisible();
});

test('con uso enseña qué usa y qué no, y el periodo va en la URL', async ({ page }) => {
  const pedidas: unknown[] = [];
  await interceptar(page, async (route) => {
    pedidas.push(route.request().postDataJSON().variables.dias);
    await route.fulfill({ json: { data: { estadisticas: CON_USO } } });
  });

  await page.goto('/estadisticas');

  const mas = page.getByRole('list', { name: 'Los más usados' });
  await expect(mas.getByText('manual-cap.pdf')).toBeVisible();
  await expect(mas.getByText('7 respuestas')).toBeVisible();
  await expect(page.getByText('olvidado.pdf').last()).toBeVisible();
  await expect(page.getByText('con contexto pobre')).toBeVisible();
  await expect(
    page
      .getByRole('list', { name: 'Preguntas sin contexto' })
      .getByText('¿Qué dice el RGPD sobre las cookies?'),
  ).toBeVisible();

  await page.getByRole('button', { name: '7 días' }).click();
  await expect(page).toHaveURL(/ventana=7/);
  await expect.poll(() => pedidas.at(-1)).toBe(7);
});

test('si el gateway no responde lo dice sin romper la página, y se puede reintentar', async ({
  page,
}) => {
  let caido = true;
  await interceptar(page, async (route) => {
    if (caido) return route.abort('connectionrefused');
    return route.fulfill({ json: { data: { estadisticas: CON_USO } } });
  });

  await page.goto('/estadisticas');

  const aviso = page.getByRole('alert');
  await expect(aviso).toContainText('No se han podido cargar las estadísticas');
  // Sin hacer scroll: entero dentro de la pantalla al llegar.
  await expect(aviso).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  // La cabecera y la navegación siguen ahí.
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page.getByRole('contentinfo')).toBeVisible();

  caido = false;
  await aviso.getByRole('button', { name: 'Reintentar' }).click();
  await expect(
    page.getByRole('heading', { name: 'Qué usa el RAG', exact: true }),
  ).toBeVisible();
});

test('una pregunta sin contexto lleva a su conversación en el agente', async ({
  page,
  request,
}, info) => {
  // Una conversación de verdad en el servidor falso, para que la app la abra.
  const sesion = {
    'x-sesion-prueba': `estadisticas-${info.project.name}-${info.testId}`,
  };
  const stream = await request.post(`${API}/preguntar`, {
    headers: sesion,
    data: { query: '¿Horario de la biblioteca?' },
  });
  const inicio = JSON.parse(
    (await stream.text()).split('\n\n')[0]!.replace('data: ', ''),
  );
  const conversacion = inicio.conversacion_id as number;

  const datos = structuredClone(CON_USO);
  datos.consultas.pobres_recientes = [
    {
      fecha: '2026-12-01T09:30:00',
      pregunta: '¿Horario de la biblioteca?',
      reescrituras: 1,
      conversacion_id: conversacion,
    },
  ];
  await interceptar(page, (route) =>
    route.fulfill({ json: { data: { estadisticas: datos } } }),
  );

  await page.goto('/estadisticas');
  const fila = page
    .getByRole('list', { name: 'Preguntas sin contexto' })
    .getByRole('listitem')
    .filter({ hasText: '¿Horario de la biblioteca?' });
  await fila.getByRole('link', { name: 'Ver la conversación' }).click();

  // La aplicación abre ese hilo y quita el parámetro de la URL.
  await expect(page).toHaveURL(/\/app$/);
  await expect(
    page.getByRole('main').getByText('¿Horario de la biblioteca?'),
  ).toBeVisible();
});

test('mientras carga se ve sin hacer scroll', async ({ page }) => {
  let soltar = () => {};
  const espera = new Promise<void>((r) => (soltar = r));
  await interceptar(page, async (route) => {
    await espera;
    await route.fulfill({ json: { data: { estadisticas: CON_USO } } });
  });

  await page.goto('/estadisticas');

  await expect(page.getByText('Cargando las estadísticas…')).toBeInViewport({ ratio: 1 });
  soltar();
  await expect(page.getByText('Cargando las estadísticas…')).toHaveCount(0);
});
