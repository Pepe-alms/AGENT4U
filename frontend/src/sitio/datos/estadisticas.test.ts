import { describe, expect, it } from 'vitest';

import {
  etiquetaEstado,
  haceCuanto,
  porcentaje,
  posicionesEnLinea,
  score,
  textoVentana,
  ventanaDeSlug,
} from '@/sitio/datos/estadisticas';

describe('la ventana', () => {
  it('sale de la query, y una desconocida es la de 30 días', () => {
    expect(ventanaDeSlug('7').dias).toBe(7);
    expect(ventanaDeSlug('todo').dias).toBeNull();
    expect(ventanaDeSlug(null).dias).toBe(30);
    expect(ventanaDeSlug('99').dias).toBe(30);
  });

  it('se dice en una frase', () => {
    expect(textoVentana(ventanaDeSlug('7'))).toBe('en los últimos 7 días');
    expect(textoVentana(ventanaDeSlug('todo'))).toBe('desde que hay registro');
  });
});

describe('haceCuanto', () => {
  const ahora = new Date('2026-12-02T12:00:00');

  it.each([
    ['2026-12-02T08:00:00', 'hoy'],
    ['2026-12-01T23:00:00', 'ayer'],
    ['2026-11-27T12:00:00', 'hace 5 días'],
    ['2026-08-01T12:00:00', 'hace 4 meses'],
    ['2023-12-02T12:00:00', 'hace 3 años'],
  ])('%s es %s', (iso, esperado) => {
    expect(haceCuanto(iso, ahora)).toBe(esperado);
  });
});

describe('cifras', () => {
  it('un porcentaje sin total es una raya, no un NaN', () => {
    expect(porcentaje(0, 0)).toBe('—');
    expect(porcentaje(1, 4)).toMatch(/^25\s?%$/);
  });

  it('el score lleva signo y un decimal', () => {
    expect(score(4.46)).toBe('+4,5');
    expect(score(-1.04)).toBe('-1,0');
    expect(score(null)).toBe('—');
  });

  it('un estado desconocido sale tal cual', () => {
    expect(etiquetaEstado('pendiente-decision')).toBe('Pendientes de decidir');
    expect(etiquetaEstado('otro')).toBe('otro');
  });
});

describe('posicionesEnLinea', () => {
  it('reparte de 0 a 1 entre la primera y la última', () => {
    expect(
      posicionesEnLinea([
        '2026-01-01T00:00:00',
        '2026-01-03T00:00:00',
        '2026-01-02T00:00:00',
      ]),
    ).toEqual([0, 1, 0.5]);
  });

  it('con una sola fecha, o todas iguales, al centro', () => {
    expect(posicionesEnLinea(['2026-01-01T00:00:00'])).toEqual([0.5]);
    expect(posicionesEnLinea([])).toEqual([]);
  });
});
