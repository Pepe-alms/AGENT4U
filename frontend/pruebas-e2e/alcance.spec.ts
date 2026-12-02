import { expect, test, type Page } from '@playwright/test';

/**
 * El aviso de alcance de una URL: al terminar de indexarla, en la lista de
 * documentos y en el visor. Cada prueba en su propia sesion del servidor falso.
 */
const RUTA_APP = '/app';
const URL = 'https://sitio.example/guia';
const AVISO = 'Solo se ha leído esta página, no las que enlaza (23 enlaces sin seguir).';

test.beforeEach(async ({ page }, info) => {
  await page.setExtraHTTPHeaders({
    'x-sesion-prueba': `alcance-${info.project.name}-${info.testId}`,
  });
});

async function indexarUrl(page: Page) {
  await page.getByLabel('URL de la página').fill(URL);
  await page
    .getByRole('dialog')
    .getByRole('button', { name: 'Indexar', exact: true })
    .click();
}

test('al indexar una URL se avisa de que solo se leyó esa página, y se sigue viendo después', async ({
  page,
}) => {
  await page.goto(RUTA_APP);
  await page.getByRole('button', { name: 'Documentos indexados' }).click();
  await indexarUrl(page);

  // En la cola, al terminar.
  const cola = page.getByRole('dialog').getByRole('listitem').filter({ hasText: URL });
  await expect(cola).toContainText(AVISO);

  // En la lista: con su título, la etiqueta y el mismo aviso.
  const fila = page.getByRole('listitem').filter({ hasText: 'Guía de instalación' });
  await expect(fila.getByText('1 página')).toBeVisible();
  await expect(fila).toContainText(AVISO);

  // Y en el visor, con el enlace a la página original.
  await fila.getByRole('button', { name: 'Leer Guía de instalación' }).click();
  const nota = page.getByRole('note');
  await expect(nota).toContainText(AVISO);
  await expect(
    nota.getByRole('link', { name: 'Abrir la página original' }),
  ).toHaveAttribute('href', URL);
});

test('volver a indexar una URL sin cambios lo dice', async ({ page }) => {
  await page.goto(RUTA_APP);
  await page.getByRole('button', { name: 'Documentos indexados' }).click();
  await indexarUrl(page);
  await expect(page.getByText('1 página')).toBeVisible();

  await indexarUrl(page);

  await expect(
    page.getByText(
      'Sin cambios: la página ya estaba al día y no se ha vuelto a indexar.',
    ),
  ).toBeVisible();
});
