/* eslint-disable import/first */

const mockReplace = jest.fn();

jest.mock('expo-router', () => ({
  useRouter: () => ({ back: jest.fn(), replace: mockReplace }),
}));

jest.mock('../src/hooks/useVehicleCatalogue', () => ({
  useMakes: () => ({ makes: ['Toyota'], loading: false, error: null }),
  useModelsForMake: () => ({ models: ['Corolla'], loading: false, error: null }),
  useModelDetails: () => ({
    details: {
      production_start_year: 2000,
      production_end_year: 2025,
      fuel_types: ['petrol', 'diesel'],
      transmission_options: ['manual', 'automatic'],
      drivetrain_options: ['fwd'],
    },
    loading: false,
  }),
}));

jest.mock('../src/components/SearchableDropdown', () => {
  const React = jest.requireActual<typeof import('react')>('react');
  const { Pressable, Text, View } =
    jest.requireActual<typeof import('react-native')>('react-native');

  return function MockedSearchableDropdown({ options, onChange }: { options: string[]; onChange: (value: string) => void }) {
    return (
      <View>
        {options.map((option) => (
          <Pressable key={option} onPress={() => onChange(option)} accessibilityRole="button">
            <Text>{option}</Text>
          </Pressable>
        ))}
      </View>
    );
  };
});

jest.mock('../src/services/cars', () => ({
  createCar: jest.fn(),
  FUEL_TYPES: ['petrol', 'diesel'],
  FUEL_LABELS: { petrol: 'Petrol', diesel: 'Diesel' },
  TRANSMISSIONS: ['manual', 'automatic'],
  TRANSMISSION_LABELS: { manual: 'Manual', automatic: 'Automatic' },
  DRIVETRAINS: ['fwd'],
  DRIVETRAIN_LABELS: { fwd: 'FWD' },
}));

jest.mock('../src/services/auth', () => ({
  saveActiveCarId: jest.fn(),
}));

jest.mock('../src/services/vehicleLookup', () => ({
  lookupVehicle: jest.fn(),
}));

jest.mock('../src/services/maintenance', () => ({
  bulkCreateCarMaintenance: jest.fn(),
}));

import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';

import NewCarScreen from '../app/cars/new';
import { saveActiveCarId } from '../src/services/auth';
import { createCar } from '../src/services/cars';
import { bulkCreateCarMaintenance } from '../src/services/maintenance';
import { lookupVehicle } from '../src/services/vehicleLookup';

describe('Add car flow', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (createCar as jest.Mock).mockResolvedValue({ id: 'car-123' });
    (bulkCreateCarMaintenance as jest.Mock).mockResolvedValue({ created: [], skipped: [] });
  });

  it('routes to suggested reminders after creating the car manually', async () => {
    const { getByPlaceholderText, getByText } = render(<NewCarScreen />);

    // Step 1: Click "Enter details manually" to get to the manual form
    fireEvent.press(getByText('Enter details manually'));

    fireEvent.press(getByText('Toyota'));
    fireEvent.press(getByText('Corolla'));
    fireEvent.press(getByText('2005'));
    fireEvent.changeText(getByPlaceholderText('48000'), '48000');
    fireEvent.press(getByText('Petrol'));
    fireEvent.press(getByText('Save'));

    await waitFor(() => expect(createCar).toHaveBeenCalledWith({
      make: 'Toyota',
      model: 'Corolla',
      year: 2005,
      fuel_type: 'petrol',
      transmission: null,
      drivetrain: null,
      mileage: 48000,
    }));
    await waitFor(() => expect(saveActiveCarId).toHaveBeenCalledWith('car-123'));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith({
      pathname: '/maintenance/suggested',
      params: { carId: 'car-123' },
    }));
  });

  it('runs lookup flow, confirms vehicle & dates, and calls bulk create maintenance', async () => {
    (lookupVehicle as jest.Mock).mockResolvedValue({
      reg_normalised: '12D12345',
      make: 'Audi',
      model: 'Q7',
      version: '3.0 V6 TDI',
      reg_date: '2007-07-06',
      year: 2007,
      fuel_type: 'Diesel',
      transmission: 'Automatic',
      nct_expiry: '2026-11-05',
      tax_expiry: '2027-07-31',
      insurance_expiry: null,
      has_legal_dates: true,
      data_age_warning: false,
    });

    const { getByPlaceholderText, getByText } = render(<NewCarScreen />);

    fireEvent.changeText(getByPlaceholderText('e.g. 12D12345'), '12D12345');
    fireEvent.press(getByText('Find my car'));

    await waitFor(() => expect(lookupVehicle).toHaveBeenCalledWith('12D12345'));
    await waitFor(() => expect(getByText("Yes, that's my car")).toBeTruthy());

    fireEvent.press(getByText("Yes, that's my car"));

    await waitFor(() => expect(getByText('Confirm your renewal dates')).toBeTruthy());

    fireEvent.press(getByText('Save reminders & continue'));

    await waitFor(() => expect(createCar).toHaveBeenCalledWith({
      make: 'Audi',
      model: 'Q7',
      year: 2007,
      fuel_type: 'diesel',
      transmission: 'automatic',
      drivetrain: null,
      first_registered: '2007-07-06',
      mileage: null,
    }));

    await waitFor(() => expect(bulkCreateCarMaintenance).toHaveBeenCalledWith('car-123', [
      { type: 'mot', known_next_due_date: '2026-11-05' },
      { type: 'road_tax', known_next_due_date: '2027-07-31' },
    ]));

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith({
      pathname: '/maintenance/suggested',
      params: { carId: 'car-123' },
    }));
  });

  it('skips dates step entirely when has_legal_dates is false', async () => {
    (lookupVehicle as jest.Mock).mockResolvedValue({
      reg_normalised: '161D17417',
      make: 'Ford',
      model: 'Focus',
      year: 2016,
      fuel_type: 'Petrol',
      has_legal_dates: false,
      data_age_warning: false,
    });

    const { getByPlaceholderText, getByText } = render(<NewCarScreen />);

    fireEvent.changeText(getByPlaceholderText('e.g. 12D12345'), '161D17417');
    fireEvent.press(getByText('Find my car'));

    await waitFor(() => expect(getByText("Yes, that's my car")).toBeTruthy());

    fireEvent.press(getByText("Yes, that's my car"));

    await waitFor(() => expect(createCar).toHaveBeenCalledWith({
      make: 'Ford',
      model: 'Focus',
      year: 2016,
      fuel_type: 'petrol',
      transmission: null,
      drivetrain: null,
      first_registered: null,
      mileage: null,
    }));

    expect(bulkCreateCarMaintenance).not.toHaveBeenCalled();
  });
});
