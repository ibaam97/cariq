// Snapshot test for the onboarding basics screen.
// The catalogue hooks are mocked so the test is deterministic.
/* eslint-disable import/first */

jest.mock('expo-secure-store', () => ({
  setItemAsync: jest.fn(),
  getItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn() }),
  useLocalSearchParams: () => ({}),
}));

jest.mock('../src/hooks/useVehicleCatalogue', () => ({
  useMakes: () => ({ makes: ['Toyota', 'Honda', 'Ford'], loading: false, error: null }),
  useModelsForMake: () => ({ models: ['Corolla', 'Yaris'], loading: false, error: null }),
  useModelDetails: () => ({ details: null, loading: false, error: null }),
}));

import React from 'react';
import { render } from '@testing-library/react-native';
import BasicsScreen from '../app/(onboarding)/basics';

describe('OnboardingBasics snapshot', () => {
  it('matches snapshot', () => {
    const { toJSON } = render(<BasicsScreen />);
    expect(toJSON()).toMatchSnapshot();
  });
});
