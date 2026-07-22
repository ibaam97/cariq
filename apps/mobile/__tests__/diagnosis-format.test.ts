// Pure formatting tests. Money is integer minor units in; display is whole units.

import {
  confidenceBand,
  formatMoney,
  formatRange,
} from '../src/features/diagnosis/format';

describe('formatMoney', () => {
  it('renders GBP pence as whole pounds with the £ symbol', () => {
    expect(formatMoney(12000, 'GBP')).toBe('£120');
  });

  it('renders EUR cents with the € symbol and thousands separator', () => {
    expect(formatMoney(124000, 'EUR')).toBe('€1,240');
  });

  it('rounds to whole units (no decimals shown)', () => {
    expect(formatMoney(12050, 'GBP')).toBe('£121');
  });
});

describe('formatRange', () => {
  it('formats a low–high range with an en dash', () => {
    expect(formatRange({ low: 12000, high: 28000 }, 'GBP')).toBe('£120–£280');
  });

  it('collapses an equal range to a single figure', () => {
    expect(formatRange({ low: 5000, high: 5000 }, 'EUR')).toBe('€50');
  });
});

describe('confidenceBand', () => {
  it('maps 0–39 to Best guess', () => {
    expect(confidenceBand(0)).toBe('Best guess');
    expect(confidenceBand(39)).toBe('Best guess');
  });

  it('maps 40–69 to Possible cause', () => {
    expect(confidenceBand(40)).toBe('Possible cause');
    expect(confidenceBand(69)).toBe('Possible cause');
  });

  it('maps 70–100 to Likely cause', () => {
    expect(confidenceBand(70)).toBe('Likely cause');
    expect(confidenceBand(100)).toBe('Likely cause');
  });
});
