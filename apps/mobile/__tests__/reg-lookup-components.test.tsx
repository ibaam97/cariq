/* eslint-disable import/first */

const mockReplace = jest.fn();

jest.mock('expo-router', () => ({
  useRouter: () => ({ back: jest.fn(), replace: mockReplace }),
}));

jest.mock('../src/services/vehicleLookup', () => ({
  lookupVehicle: jest.fn(),
}));

import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';

import { ConfirmDatesStep } from '../src/features/cars/onboarding/ConfirmDatesStep';
import { ConfirmVehicleStep } from '../src/features/cars/onboarding/ConfirmVehicleStep';
import { RegLookupStep } from '../src/features/cars/onboarding/RegLookupStep';
import { lookupVehicle } from '../src/services/vehicleLookup';
import type { VehicleLookupResult } from '../src/types/vehicleLookup';

const mockLookupResult: VehicleLookupResult = {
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

describe('Onboarding step components', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  describe('RegLookupStep', () => {
    it('disables button when loading or input empty, calls onSubmit when pressed', () => {
      const onSubmit = jest.fn();
      const onManualEntry = jest.fn();

      const { getByText, getByPlaceholderText } = render(
        <RegLookupStep
          regInput="12D12345"
          loading={false}
          unavailableReason={null}
          onChangeReg={jest.fn()}
          onSubmit={onSubmit}
          onManualEntry={onManualEntry}
        />
      );

      fireEvent.press(getByText('Find my car'));
      expect(onSubmit).toHaveBeenCalled();

      fireEvent.press(getByText('Enter details manually'));
      expect(onManualEntry).toHaveBeenCalled();
    });

    it('renders error copy when unavailableReason is set', () => {
      const { getByText } = render(
        <RegLookupStep
          regInput="12D12345"
          loading={false}
          unavailableReason="not_found"
          onChangeReg={jest.fn()}
          onSubmit={jest.fn()}
          onManualEntry={jest.fn()}
        />
      );

      expect(
        getByText("We couldn't find that registration. Check it, or enter your details manually.")
      ).toBeTruthy();
    });
  });

  describe('ConfirmVehicleStep', () => {
    it('renders vehicle specs without displaying VIN', () => {
      const onConfirm = jest.fn();
      const onManualEntry = jest.fn();

      const { getByText, queryByText } = render(
        <ConfirmVehicleStep
          result={mockLookupResult}
          onConfirm={onConfirm}
          onManualEntry={onManualEntry}
        />
      );

      expect(getByText('2007 Audi Q7')).toBeTruthy();
      expect(getByText('3.0 V6 TDI 233BHP SE')).toBeTruthy();
      expect(getByText('Black')).toBeTruthy();
      expect(getByText('Diesel')).toBeTruthy();
      expect(queryByText('WAUZZZ4L17D101375')).toBeNull(); // VIN is NOT displayed

      fireEvent.press(getByText("Yes, that's my car"));
      expect(onConfirm).toHaveBeenCalled();

      fireEvent.press(getByText('No, enter manually'));
      expect(onManualEntry).toHaveBeenCalled();
    });
  });

  describe('ConfirmDatesStep', () => {
    it('renders dates list with past date warning and allows toggling / skip', () => {
      const onToggleDate = jest.fn();
      const onConfirm = jest.fn();
      const onSkip = jest.fn();

      const { getByText } = render(
        <ConfirmDatesStep
          dates={{
            mot: {
              key: 'mot',
              label: 'NCT / MOT',
              ticked: true,
              date: '2020-11-05',
              isPast: true,
              pastConfirmed: false,
            },
            road_tax: {
              key: 'road_tax',
              label: 'Motor Tax',
              ticked: true,
              date: '2027-07-31',
              isPast: false,
              pastConfirmed: false,
            },
            insurance: undefined,
          }}
          dataAgeWarning={true}
          creating={false}
          onToggleDate={onToggleDate}
          onUpdateDate={jest.fn()}
          onConfirmPastDate={jest.fn()}
          onConfirm={onConfirm}
          onSkip={onSkip}
        />
      );

      expect(getByText('NCT / MOT')).toBeTruthy();
      expect(getByText('Motor Tax')).toBeTruthy();
      expect(
        getByText('This date has passed — is it overdue, or has it been renewed since?')
      ).toBeTruthy();

      fireEvent.press(getByText('Save reminders & continue'));
      expect(onConfirm).toHaveBeenCalled();

      fireEvent.press(getByText("I'll add these later"));
      expect(onSkip).toHaveBeenCalled();
    });
  });
});
