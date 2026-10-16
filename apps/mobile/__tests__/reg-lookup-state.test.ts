import {
  getCarCreatePayload,
  getTickedSchedules,
  getUnavailableCopy,
  initialRegLookupState,
  regLookupStateReducer,
  type RegLookupState,
} from '../src/features/cars/onboarding/regLookupState';
import type { VehicleLookupResult } from '../src/types/vehicleLookup';

const TODAY = '2026-09-05';

const mockLookupResultWithLegalDates: VehicleLookupResult = {
  reg_normalised: '12D12345',
  make: 'Audi',
  model: 'Q7',
  version: '3.0 V6 TDI 233BHP SE',
  reg_date: '2007-07-06',
  year: 2007,
  fuel_type: 'Diesel',
  body: 'Estate/jeep',
  doors: 5,
  colour: 'Black',
  transmission: 'Automatic',
  engine_cc: 2967,
  vin: 'WAUZZZ4L17D101375',
  nct_expiry: '2020-11-05',
  tax_expiry: '2027-07-31',
  insurance_expiry: null,
  has_legal_dates: true,
  data_age_warning: true,
};

const mockLookupResultNoLegalDates: VehicleLookupResult = {
  reg_normalised: '161D17417',
  make: 'Ford',
  model: 'Focus',
  version: '1.0 EcoBoost',
  reg_date: '2016-03-15',
  year: 2016,
  fuel_type: 'Petrol',
  body: 'Hatchback',
  doors: 5,
  colour: 'Blue',
  transmission: 'Manual',
  engine_cc: 999,
  vin: 'WF0XXXGCDXGA00000',
  nct_expiry: null,
  tax_expiry: null,
  insurance_expiry: null,
  has_legal_dates: false,
  data_age_warning: false,
};

describe('regLookupStateReducer', () => {
  it('updates regInput on SET_REG', () => {
    const next = regLookupStateReducer(initialRegLookupState, {
      type: 'SET_REG',
      reg: '12D12345',
    });
    expect(next.regInput).toBe('12D12345');
  });

  it('sets loading on SUBMIT_LOOKUP and clears unavailableReason', () => {
    const state: RegLookupState = {
      ...initialRegLookupState,
      unavailableReason: 'lookup_failed',
    };
    const next = regLookupStateReducer(state, { type: 'SUBMIT_LOOKUP' });
    expect(next.loading).toBe(true);
    expect(next.unavailableReason).toBeNull();
  });

  it('populates vehicle and dates on LOOKUP_SUCCESS', () => {
    const next = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultWithLegalDates,
      today: TODAY,
    });

    expect(next.loading).toBe(false);
    expect(next.step).toBe('confirm_vehicle');
    expect(next.lookupResult).toEqual(mockLookupResultWithLegalDates);
    expect(next.dates.mot).toEqual({
      key: 'mot',
      label: 'NCT / MOT',
      ticked: true,
      date: '2020-11-05',
      isPast: true, // 2020-11-05 is before 2026-09-05
      pastConfirmed: false,
    });
    expect(next.dates.road_tax).toEqual({
      key: 'road_tax',
      label: 'Motor Tax',
      ticked: true,
      date: '2027-07-31',
      isPast: false, // 2027-07-31 is after 2026-09-05
      pastConfirmed: false,
    });
    // insurance_expiry was null -> insurance date selection is undefined (2 rows, not 3)
    expect(next.dates.insurance).toBeUndefined();
  });

  it('handles each Unavailable reason correctly and routes disabled to manual', () => {
    // 1. disabled -> step becomes manual, skips lookup step entirely
    const disabledNext = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_UNAVAILABLE',
      unavailable: { reason: 'disabled' },
    });
    expect(disabledNext.step).toBe('manual');
    expect(getUnavailableCopy('disabled')).toBeNull();

    // 2. not_found -> increments notFoundAttempts, provides friendly copy
    const notFoundNext = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_UNAVAILABLE',
      unavailable: { reason: 'not_found' },
    });
    expect(notFoundNext.notFoundAttempts).toBe(1);
    expect(getUnavailableCopy('not_found')).toBe(
      "We couldn't find that registration. Check it, or enter your details manually."
    );

    // 3. quota_exceeded / budget_exhausted -> quota copy without exposing internal numbers
    const quotaNext = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_UNAVAILABLE',
      unavailable: { reason: 'quota_exceeded' },
    });
    expect(quotaNext.unavailableReason).toBe('quota_exceeded');
    expect(getUnavailableCopy('quota_exceeded')).toBe(
      "Lookup isn't available right now — you can enter your details manually."
    );
    expect(getUnavailableCopy('budget_exhausted')).toBe(
      "Lookup isn't available right now — you can enter your details manually."
    );

    // 4. lookup_failed -> generic failure copy
    expect(getUnavailableCopy('lookup_failed')).toBe(
      "That didn't work, please enter details manually."
    );
  });

  it('CONFIRM_VEHICLE transitions to confirm_dates when has_legal_dates is true, but stays when false', () => {
    // With legal dates
    const withDatesState = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultWithLegalDates,
      today: TODAY,
    });
    const confirmedWithDates = regLookupStateReducer(withDatesState, {
      type: 'CONFIRM_VEHICLE',
    });
    expect(confirmedWithDates.step).toBe('confirm_dates');

    // Without legal dates -> dates step never renders
    const noDatesState = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultNoLegalDates,
      today: TODAY,
    });
    const confirmedNoDates = regLookupStateReducer(noDatesState, {
      type: 'CONFIRM_VEHICLE',
    });
    expect(confirmedNoDates.step).toBe('confirm_vehicle'); // does not transition to confirm_dates
  });

  it('unticking a date excludes it from getTickedSchedules', () => {
    let state = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultWithLegalDates,
      today: TODAY,
    });

    let ticked = getTickedSchedules(state);
    expect(ticked).toEqual([
      { type: 'mot', known_next_due_date: '2020-11-05' },
      { type: 'road_tax', known_next_due_date: '2027-07-31' },
    ]);

    // Untick road_tax
    state = regLookupStateReducer(state, {
      type: 'TOGGLE_DATE',
      key: 'road_tax',
    });

    ticked = getTickedSchedules(state);
    expect(ticked).toEqual([
      { type: 'mot', known_next_due_date: '2020-11-05' },
    ]);
  });

  it('UPDATE_DATE updates date and recalculates isPast', () => {
    let state = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultWithLegalDates,
      today: TODAY,
    });

    // Update mot date to a future date '2026-10-01'
    state = regLookupStateReducer(state, {
      type: 'UPDATE_DATE',
      key: 'mot',
      date: '2026-10-01',
      today: TODAY,
    });

    expect(state.dates.mot?.date).toBe('2026-10-01');
    expect(state.dates.mot?.isPast).toBe(false);
  });

  it('CONFIRM_PAST_DATE marks pastConfirmed as true', () => {
    let state = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultWithLegalDates,
      today: TODAY,
    });

    expect(state.dates.mot?.pastConfirmed).toBe(false);

    state = regLookupStateReducer(state, {
      type: 'CONFIRM_PAST_DATE',
      key: 'mot',
    });

    expect(state.dates.mot?.pastConfirmed).toBe(true);
  });

  it('MANUAL_ENTRY sets step to manual and clears lookupResult', () => {
    const withResult = regLookupStateReducer(initialRegLookupState, {
      type: 'LOOKUP_SUCCESS',
      result: mockLookupResultWithLegalDates,
      today: TODAY,
    });

    const manual = regLookupStateReducer(withResult, { type: 'MANUAL_ENTRY' });
    expect(manual.step).toBe('manual');
    expect(manual.lookupResult).toBeNull();
  });

  it('getCarCreatePayload sends first_registered from reg_date and lowercases fuel_type/transmission', () => {
    const payload = getCarCreatePayload(mockLookupResultWithLegalDates);
    expect(payload).toEqual({
      make: 'Audi',
      model: 'Q7',
      year: 2007,
      fuel_type: 'diesel',
      transmission: 'automatic',
      drivetrain: null,
      first_registered: '2007-07-06',
      mileage: null,
    });
  });
});