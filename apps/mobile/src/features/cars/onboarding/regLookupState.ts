import type { VehicleLookupResult, VehicleLookupUnavailable } from '@/types/vehicleLookup';
import type { FuelType, Transmission } from '@/types/cars';

export type RegLookupStep = 'input' | 'confirm_vehicle' | 'confirm_dates' | 'manual';

export type LegalDateKey = 'mot' | 'road_tax' | 'insurance';

export type DateSelection = {
  key: LegalDateKey;
  label: string;
  ticked: boolean;
  date: string; // ISO date YYYY-MM-DD
  isPast: boolean;
  pastConfirmed: boolean;
};

export type RegLookupState = {
  step: RegLookupStep;
  regInput: string;
  mileageInput: string;
  loading: boolean;
  lookupResult: VehicleLookupResult | null;
  unavailableReason: VehicleLookupUnavailable['reason'] | null;
  notFoundAttempts: number;
  dates: Record<LegalDateKey, DateSelection | undefined>;
};

export const initialRegLookupState: RegLookupState = {
  step: 'input',
  regInput: '',
  mileageInput: '',
  loading: false,
  lookupResult: null,
  unavailableReason: null,
  notFoundAttempts: 0,
  dates: {
    mot: undefined,
    road_tax: undefined,
    insurance: undefined,
  },
};

export type RegLookupAction =
  | { type: 'SET_REG'; reg: string }
  | { type: 'SET_MILEAGE'; mileage: string }
  | { type: 'SUBMIT_LOOKUP' }
  | { type: 'LOOKUP_SUCCESS'; result: VehicleLookupResult; today?: string }
  | { type: 'LOOKUP_UNAVAILABLE'; unavailable: VehicleLookupUnavailable }
  | { type: 'CONFIRM_VEHICLE' }
  | { type: 'TOGGLE_DATE'; key: LegalDateKey }
  | { type: 'UPDATE_DATE'; key: LegalDateKey; date: string; today?: string }
  | { type: 'CONFIRM_PAST_DATE'; key: LegalDateKey }
  | { type: 'MANUAL_ENTRY' }
  | { type: 'RETRY' };

export function getUnavailableCopy(reason: VehicleLookupUnavailable['reason'] | null): string | null {
  if (!reason) return null;
  switch (reason) {
    case 'disabled':
      return null;
    case 'not_found':
      return "We couldn't find that registration. Check it, or enter your details manually.";
    case 'quota_exceeded':
    case 'budget_exhausted':
      return "Lookup isn't available right now — you can enter your details manually.";
    case 'lookup_failed':
    default:
      return "That didn't work, please enter details manually.";
  }
}

export function regLookupStateReducer(state: RegLookupState, action: RegLookupAction): RegLookupState {
  switch (action.type) {
    case 'SET_REG':
      return { ...state, regInput: action.reg };

    case 'SET_MILEAGE':
      return { ...state, mileageInput: action.mileage };

    case 'SUBMIT_LOOKUP':
      return { ...state, loading: true, unavailableReason: null };

    case 'LOOKUP_SUCCESS': {
      const todayStr = action.today || new Date().toISOString().split('T')[0];
      const result = action.result;

      const dates: Record<LegalDateKey, DateSelection | undefined> = {
        mot: undefined,
        road_tax: undefined,
        insurance: undefined,
      };

      if (result.nct_expiry) {
        dates.mot = {
          key: 'mot',
          label: 'NCT / MOT',
          ticked: true,
          date: result.nct_expiry,
          isPast: result.nct_expiry < todayStr,
          pastConfirmed: false,
        };
      }

      if (result.tax_expiry) {
        dates.road_tax = {
          key: 'road_tax',
          label: 'Motor Tax',
          ticked: true,
          date: result.tax_expiry,
          isPast: result.tax_expiry < todayStr,
          pastConfirmed: false,
        };
      }

      if (result.insurance_expiry) {
        dates.insurance = {
          key: 'insurance',
          label: 'Insurance',
          ticked: true,
          date: result.insurance_expiry,
          isPast: result.insurance_expiry < todayStr,
          pastConfirmed: false,
        };
      }

      return {
        ...state,
        loading: false,
        lookupResult: result,
        unavailableReason: null,
        step: 'confirm_vehicle',
        dates,
      };
    }

    case 'LOOKUP_UNAVAILABLE': {
      const reason = action.unavailable.reason;
      return {
        ...state,
        loading: false,
        lookupResult: null,
        unavailableReason: reason,
        notFoundAttempts: reason === 'not_found' ? state.notFoundAttempts + 1 : state.notFoundAttempts,
        // If disabled, skip reg lookup step entirely and drop into manual
        step: reason === 'disabled' ? 'manual' : state.step,
      };
    }

    case 'CONFIRM_VEHICLE': {
      const hasDates = state.lookupResult?.has_legal_dates && Object.values(state.dates).some((d) => d !== undefined);
      return {
        ...state,
        step: hasDates ? 'confirm_dates' : 'confirm_vehicle',
      };
    }

    case 'TOGGLE_DATE': {
      const existing = state.dates[action.key];
      if (!existing) return state;
      return {
        ...state,
        dates: {
          ...state.dates,
          [action.key]: {
            ...existing,
            ticked: !existing.ticked,
          },
        },
      };
    }

    case 'UPDATE_DATE': {
      const existing = state.dates[action.key];
      if (!existing) return state;
      const todayStr = action.today || new Date().toISOString().split('T')[0];
      return {
        ...state,
        dates: {
          ...state.dates,
          [action.key]: {
            ...existing,
            date: action.date,
            isPast: action.date < todayStr,
          },
        },
      };
    }

    case 'CONFIRM_PAST_DATE': {
      const existing = state.dates[action.key];
      if (!existing) return state;
      return {
        ...state,
        dates: {
          ...state.dates,
          [action.key]: {
            ...existing,
            pastConfirmed: true,
          },
        },
      };
    }

    case 'MANUAL_ENTRY':
      return {
        ...state,
        step: 'manual',
        lookupResult: null,
      };

    case 'RETRY':
      return {
        ...state,
        unavailableReason: null,
        loading: false,
        step: 'input',
      };

    default:
      return state;
  }
}

export function getTickedSchedules(state: RegLookupState): { type: LegalDateKey; known_next_due_date: string }[] {
  const result: { type: LegalDateKey; known_next_due_date: string }[] = [];
  const keys: LegalDateKey[] = ['mot', 'road_tax', 'insurance'];
  for (const key of keys) {
    const item = state.dates[key];
    if (item && item.ticked && item.date) {
      result.push({
        type: key,
        known_next_due_date: item.date,
      });
    }
  }
  return result;
}

export function getCarCreatePayload(result: VehicleLookupResult, mileageInput?: string) {
  const validFuelTypes: FuelType[] = ['petrol', 'diesel', 'hybrid', 'phev', 'ev'];
  const validTransmissions: Transmission[] = ['manual', 'automatic', 'dct', 'cvt', 'single_speed'];

  const fuelLower = result.fuel_type?.toLowerCase() as FuelType | undefined;
  const transLower = result.transmission?.toLowerCase() as Transmission | undefined;

  return {
    make: result.make || '',
    model: result.model || '',
    year: result.year || new Date().getFullYear(),
    fuel_type: fuelLower && validFuelTypes.includes(fuelLower) ? fuelLower : 'petrol',
    transmission: transLower && validTransmissions.includes(transLower) ? transLower : null,
    drivetrain: null,
    first_registered: result.reg_date || null,
    mileage: mileageInput?.trim() ? Number(mileageInput.trim()) : null,
  };
}