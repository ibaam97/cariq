import { formatMoney } from '@/features/diagnosis/format';
import type { MaintenanceEvent } from '@/services/maintenance';

export function formatDueDate(isoDate: string, isEstimated: boolean): string {
  const parsed = new Date(`${isoDate}T00:00:00`);
  const formatted = parsed.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
  if (!isEstimated) return formatted;
  const monthYear = parsed.toLocaleDateString('en-GB', {
    month: 'short',
    year: 'numeric',
  });
  return `~${monthYear} (estimated)`;
}

export function formatOverdue(days: number): string {
  if (days === 1) return '1 day overdue';
  return `${days} days overdue`;
}

export function formatEventCost(event: MaintenanceEvent): string | null {
  if (event.cost_pence == null || event.currency == null) return null;
  return formatMoney(event.cost_pence, event.currency);
}
