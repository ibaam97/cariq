/* eslint-disable import/first */

let mockMapLoadFailure = false;

jest.mock('expo-router', () => ({
  useLocalSearchParams: jest.fn(() => ({ diagnosis_id: 'diagnosis-42' })),
  useRouter: jest.fn(() => ({ push: jest.fn(), back: jest.fn() })),
}));

jest.mock('../src/services/garages', () => ({
  searchGarages: jest.fn(),
}));

jest.mock('../src/features/garages/LocationPrompt', () => {
  const React = jest.requireActual<typeof import('react')>('react');
  const { Pressable, Text, TextInput, View } =
    jest.requireActual<typeof import('react-native')>('react-native');

  function MockLocationPrompt({
    onTextLocation,
  }: {
    onTextLocation: (query: string) => void;
  }) {
    const [query, setQuery] = React.useState('');
    return React.createElement(
      View,
      null,
      React.createElement(TextInput, {
        accessibilityLabel: 'Town or area',
        testID: 'location-input',
        value: query,
        onChangeText: setQuery,
      }),
      React.createElement(
        Pressable,
        {
          accessibilityRole: 'button',
          onPress: () => onTextLocation(query),
        },
        React.createElement(Text, null, 'Search this area'),
      ),
    );
  }
  return {
    __esModule: true,
    default: MockLocationPrompt,
  };
});

jest.mock('react-native-maps', () => {
  const React = jest.requireActual<typeof import('react')>('react');
  const { Pressable, Text, View } =
    jest.requireActual<typeof import('react-native')>('react-native');

  function MockMapView({
    children,
    onMapReady,
  }: {
    children: React.ReactNode;
    onMapReady?: () => void;
  }) {
    const ready = React.useRef(false);
    React.useEffect(() => {
      if (!ready.current && !mockMapLoadFailure) {
        ready.current = true;
        onMapReady?.();
      }
    }, [onMapReady]);
    return React.createElement(View, { testID: 'mock-google-map' }, children);
  }
  return {
    __esModule: true,
    default: MockMapView,
    Marker: ({ title, onPress }: { title: string; onPress: () => void }) =>
      React.createElement(
        Pressable,
        { accessibilityRole: 'button', accessibilityLabel: `Map marker ${title}`, onPress },
        React.createElement(Text, null, title),
      ),
    PROVIDER_GOOGLE: 'google',
  };
});

jest.mock('../src/features/diagnosis/useDiagnosisStream', () => ({
  useDiagnosisStream: jest.fn(),
}));

import React from 'react';
import { act, fireEvent, render, waitFor } from '@testing-library/react-native';
import { useRouter } from 'expo-router';

import DiagnosisChat from '../src/features/diagnosis/DiagnosisChat';
import type { DiagnosisResult } from '../src/features/diagnosis/types';
import { useDiagnosisStream } from '../src/features/diagnosis/useDiagnosisStream';
import GarageFinderScreen from '../src/features/garages/GarageFinderScreen';
import { LOCATION_REQUEST_TIMEOUT_MS, MAP_READY_TIMEOUT_MS } from '../src/lib/constants';
import { searchGarages, type GarageSearchResponse } from '../src/services/garages';
import type { components } from '../src/types/api';

const garages: components['schemas']['GarageResult'][] = [
  {
    place_id: 'farther',
    name: 'Farther Garage',
    lat: 53.35,
    lng: -6.25,
    distance_m: 2400,
  },
  {
    place_id: 'nearer',
    name: 'Nearer Garage',
    lat: 53.34,
    lng: -6.26,
    distance_m: 350,
  },
];

const response: GarageSearchResponse = {
  garages,
  search_centre: { lat: 53.34, lng: -6.26, label: 'Cork City' },
  radius_m: 15_000,
  diagnosis_context: {
    likely_cause: 'Worn brake pads',
    safety_critical: true,
  },
};

const diagnosisResult: DiagnosisResult = {
  origin: 'llm',
  likely_cause: 'Worn brake pads',
  confidence_pct: 90,
  explanation_md: 'The pads appear worn.',
  safety_critical: true,
  difficulty: 'professional',
  currency: 'GBP',
  recommended_next_step: 'seek_professional',
  also_possible: [],
  parts: [],
  diy_cost_pence: null,
  garage_cost_pence: { low: 10000, high: 20000 },
};

describe('GarageFinderScreen', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockMapLoadFailure = false;
  });

  it('forwards diagnosis context to the endpoint and displays it without changing result order', async () => {
    jest.mocked(searchGarages).mockResolvedValue(response);
    const { getByLabelText, getByRole, getAllByText, getByText } = render(
      <GarageFinderScreen />,
    );

    fireEvent.changeText(getByLabelText('Town or area'), 'Cork');
    fireEvent.press(getByRole('button', { name: 'Search this area' }));

    await waitFor(() => {
      expect(searchGarages).toHaveBeenCalledWith({
        query: 'Cork',
        diagnosis_id: 'diagnosis-42',
      });
    });
    expect(getByText('Cork City')).toBeTruthy();
    expect(getByText('Diagnosis context')).toBeTruthy();
    expect(getByText('Worn brake pads')).toBeTruthy();
    expect(getByText(/not ranked or recommended/)).toBeTruthy();
    expect(getAllByText(/Garage$/).map((node) => node.props.children)).toEqual([
      'Farther Garage',
      'Nearer Garage',
    ]);
  });

  it('shows the same locations on the map and selects a marker card', async () => {
    jest.mocked(searchGarages).mockResolvedValue({
      ...response,
      diagnosis_context: null,
    });
    const { getByLabelText, getByRole, getByTestId, getAllByText, queryByText } = render(
      <GarageFinderScreen />,
    );

    fireEvent.changeText(getByLabelText('Town or area'), 'Cork');
    fireEvent.press(getByRole('button', { name: 'Search this area' }));
    await waitFor(() => expect(getByRole('tab', { name: 'Map' })).toBeTruthy());
    fireEvent.press(getByRole('tab', { name: 'Map' }));

    expect(getByTestId('mock-google-map')).toBeTruthy();
    expect(queryByText('Diagnosis context')).toBeNull();
    fireEvent.press(getByRole('button', { name: 'Map marker Farther Garage' }));
    expect(getAllByText('Farther Garage')).toHaveLength(2);
  });

  it('falls back to the list when the map cannot be used', async () => {
    jest.mocked(searchGarages).mockResolvedValue(response);
    const { getByLabelText, getByRole, getByText } = render(<GarageFinderScreen />);

    fireEvent.changeText(getByLabelText('Town or area'), 'Cork');
    fireEvent.press(getByRole('button', { name: 'Search this area' }));
    await waitFor(() => expect(getByRole('tab', { name: 'Map' })).toBeTruthy());
    fireEvent.press(getByRole('tab', { name: 'Map' }));
    fireEvent.press(getByRole('button', { name: 'Use list instead' }));

    expect(getByText('Map unavailable — showing list instead.')).toBeTruthy();
    expect(getByRole('tab', { name: 'List' }).props.accessibilityState?.selected).toBe(true);
  });

  it('falls back to the list when the map does not finish loading', async () => {
    jest.mocked(searchGarages).mockResolvedValue(response);
    const { getByLabelText, getByRole, getByText, queryByText } = render(<GarageFinderScreen />);

    fireEvent.changeText(getByLabelText('Town or area'), 'Cork');
    fireEvent.press(getByRole('button', { name: 'Search this area' }));
    await waitFor(() => expect(getByRole('tab', { name: 'Map' })).toBeTruthy());

    mockMapLoadFailure = true;
    jest.useFakeTimers();
    fireEvent.press(getByRole('tab', { name: 'Map' }));
    // A slow first load is still within budget after the location timeout.
    await act(async () => {
      jest.advanceTimersByTime(LOCATION_REQUEST_TIMEOUT_MS);
    });
    expect(queryByText('Map unavailable — showing list instead.')).toBeNull();

    await act(async () => {
      jest.advanceTimersByTime(MAP_READY_TIMEOUT_MS - LOCATION_REQUEST_TIMEOUT_MS);
    });

    expect(getByText('Map unavailable — showing list instead.')).toBeTruthy();
    expect(getByRole('tab', { name: 'List' }).props.accessibilityState?.selected).toBe(true);
    jest.useRealTimers();
  });

  it('offers the map again on the next search after a failed load', async () => {
    jest.mocked(searchGarages).mockResolvedValue(response);
    const { getByLabelText, getByRole, getByText, queryByText } = render(<GarageFinderScreen />);

    fireEvent.changeText(getByLabelText('Town or area'), 'Cork');
    fireEvent.press(getByRole('button', { name: 'Search this area' }));
    await waitFor(() => expect(getByRole('tab', { name: 'Map' })).toBeTruthy());
    fireEvent.press(getByRole('tab', { name: 'Map' }));
    fireEvent.press(getByRole('button', { name: 'Use list instead' }));
    expect(getByRole('tab', { name: 'Map' }).props.accessibilityState?.disabled).toBe(true);

    fireEvent.press(getByText('Change area'));
    fireEvent.changeText(getByLabelText('Town or area'), 'Galway');
    fireEvent.press(getByRole('button', { name: 'Search this area' }));
    await waitFor(() => expect(getByRole('tab', { name: 'Map' })).toBeTruthy());

    expect(queryByText('Map unavailable — showing list instead.')).toBeNull();
    expect(getByRole('tab', { name: 'Map' }).props.accessibilityState?.disabled).toBeFalsy();
  });
});

describe('diagnosis garage handoff', () => {
  it('opens the finder with diagnosis_id when Find a garage is selected', () => {
    jest.mocked(useDiagnosisStream).mockReturnValue({
      status: 'complete',
      messages: [],
      result: diagnosisResult,
      streaming: false,
      capacityReached: false,
      streamError: false,
      carLabel: null,
      sendTurn: jest.fn(),
      refetchState: jest.fn(),
    });

    const { getByRole } = render(<DiagnosisChat diagnosisId="diagnosis-42" />);
    fireEvent.press(getByRole('button', { name: 'Find a garage' }));

    const router = jest.mocked(useRouter).mock.results[0]?.value;
    expect(router?.push).toHaveBeenCalledWith({
      pathname: '/(tabs)/garages',
      params: { diagnosis_id: 'diagnosis-42' },
    });
  });
});
