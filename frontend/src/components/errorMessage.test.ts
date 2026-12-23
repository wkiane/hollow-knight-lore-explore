import { describe, expect, it } from 'vitest';
import { formatWait } from './errorMessage';

describe('formatWait', () => {
  it.each([
    [1, '1 s'],
    [60, '60 s'],
    [61, '2 min'],
    [3540, '59 min'],
    [3599, '1 h'],
    [11520, '3 h 12 min'],
    [86400, '24 h'],
  ])('%i segundos: %s', (seconds, text) => {
    expect(formatWait(seconds)).toBe(text);
  });
});
