import { describe, expect, it } from 'vitest';

import { textoAlcance } from '@/features/documentos/alcance';

describe('textoAlcance', () => {
  it('dice cuántos enlaces no se han seguido', () => {
    expect(textoAlcance(23)).toBe(
      'Solo se ha leído esta página, no las que enlaza (23 enlaces sin seguir).',
    );
    expect(textoAlcance(1)).toBe(
      'Solo se ha leído esta página, no las que enlaza (1 enlace sin seguir).',
    );
  });

  it('sin enlaces, o sin saber cuántos, lo dice igual de claro', () => {
    expect(textoAlcance(0)).toBe('Solo se ha leído esta página (no enlaza a otras).');
    expect(textoAlcance(null)).toBe('Solo se ha leído esta página, no las que enlaza.');
  });
});
