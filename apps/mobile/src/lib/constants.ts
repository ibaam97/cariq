// Theme tokens for CarIQ. Import from here — never hardcode colours inline.

export const COLORS = {
  /** Free-tier brand colour — teal */
  free: '#0F766E',
  /** Alias kept for existing imports */
  teal: '#0F766E',
  /** Pro-tier brand colour — purple */
  pro: '#7C3AED',
  /** Alias kept for existing imports */
  purple: '#7C3AED',
  /** Infrastructure / neutral grey */
  infra: '#6B7280',
  /** Alias kept for existing imports */
  gray: '#6B7280',
  bgPrimary: '#FFFFFF',
  bgSecondary: '#F9FAFB',
  textPrimary: '#111827',
  textSecondary: '#6B7280',
  danger: '#B91C1C',
  success: '#15803D',
} as const;

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
} as const;

export const GARAGE_DEFAULT_RADIUS_M = 15_000;
export const LOCATION_REQUEST_TIMEOUT_MS = 10_000;
// A first Google map load downloads tiles and can take well over 10 s on a slow
// connection; only fall back to the list after this long.
export const MAP_READY_TIMEOUT_MS = 20_000;
export const METRES_PER_KILOMETRE = 1000;

// Onboarding checklist order: the dates users know without looking anything up.
export const SUGGESTED_SCHEDULE_ORDER: readonly string[] = [
  'mot',
  'nct',
  'insurance',
  'road_tax',
  'motor_tax',
  'full_service',
  'oil_change',
];
