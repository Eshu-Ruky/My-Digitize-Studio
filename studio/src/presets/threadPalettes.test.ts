import { describe, expect, it } from 'vitest';
import { swatchesFor } from './threadPalettes';

describe('thread colors', () => {
  it('offers at least 64 colors on every chart, with no repeats', () => {
    for (const chart of ['madeira', 'isacord', 'robison-anton', 'brother', 'janome'] as const) {
      const list = swatchesFor(chart);
      expect(new Set(list.map((s) => s.hex)).size).toBe(list.length);
      expect(list.length).toBeGreaterThanOrEqual(130);
    }
    expect(swatchesFor('madeira').length).toBeGreaterThanOrEqual(130);
  });

  it('keeps thread numbers only for the brand the design uses', () => {
    expect(swatchesFor('madeira').every((s) => s.code === null)).toBe(true);
    expect(swatchesFor('brother').find((s) => s.name === 'Prussian Blue')?.code).toBe('1');
    expect(swatchesFor('janome').filter((s) => s.code).length).toBe(78);
    expect(swatchesFor('brother').filter((s) => s.code).length).toBeGreaterThanOrEqual(60);
  });

  it('starts like a color card: white first', () => {
    expect(swatchesFor('madeira')[0].hex).toBe('#FFFFFF');
  });
});
