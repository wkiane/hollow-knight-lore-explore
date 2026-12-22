import { describe, expect, it } from 'vitest';
import { friendlyDate } from './friendlyDate';

describe('friendlyDate', () => {
  const now = new Date(2026, 11, 21, 18, 0);
  const at = (...parts: [number, number, number, number, number]) => friendlyDate(new Date(...parts).toISOString(), now);

  it('diz hoje, ontem, o dia ou o dia com o ano', () => {
    expect(at(2026, 11, 21, 14, 32)).toBe('Hoje, 14:32');
    expect(at(2026, 11, 20, 9, 10)).toBe('Ontem, 09:10');
    expect(at(2026, 11, 3, 9, 10)).toBe('3 de dezembro');
    expect(at(2025, 11, 3, 9, 10)).toBe('3 de dezembro de 2025');
  });
});
