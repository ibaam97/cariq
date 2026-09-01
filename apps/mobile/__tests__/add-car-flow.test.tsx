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
  const React = require('react');
  const { Pressable, Text, View } = require('react-native');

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

import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';

import NewCarScreen from '../app/cars/new';
import { saveActiveCarId } from '../src/services/auth';
import { createCar } from '../src/services/cars';

describe('Add car flow', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (createCar as jest.Mock).mockResolvedValue({ id: 'car-123' });
  });

  it('routes to suggested reminders after creating the car', async () => {
    const { getByPlaceholderText, getByText } = render(<NewCarScreen />);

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
});
