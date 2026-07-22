// Display-only formatting for the diagnosis surface. Money is integer minor units
// (GBP pence / EUR cents) everywhere; it becomes a human string ONLY here, at the
// UI boundary. No floats, no decimals — whole units with thousands separators.

import type { CostRange } from './types';

const SYMBOLS: Record<string, string> = { GBP: '£', EUR: '€' };

function groupThousands(n: number): string {
  return n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

export function formatMoney(minorUnits: number, currency: string): string {
  const symbol = SYMBOLS[currency] ?? '';
  const whole = Math.round(minorUnits / 100);
  return `${symbol}${groupThousands(whole)}`;
}

export function formatRange(range: CostRange, currency: string): string {
  if (range.low === range.high) return formatMoney(range.low, currency);
  return `${formatMoney(range.low, currency)}–${formatMoney(range.high, currency)}`;
}

export function confidenceBand(pct: number): string {
  if (pct >= 70) return 'Likely cause';
  if (pct >= 40) return 'Possible cause';
  return 'Best guess';
}

const MONTHS = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

// "2026-08-01" -> "Aug 1". Parsed manually to avoid timezone drift from Date().
export function formatResetDate(iso: string): string {
  const [, month, day] = iso.split('-').map(Number);
  return `${MONTHS[month - 1]} ${day}`;
}
