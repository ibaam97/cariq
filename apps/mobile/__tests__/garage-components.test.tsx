/* eslint-disable import/first */

jest.mock('expo-location', () => ({
  Accuracy: { Balanced: 3 },
  PermissionStatus: {
    UNDETERMINED: 'undetermined',
    DENIED: 'denied',
    GRANTED: 'granted',
  },
  getForegroundPermissionsAsync: jest.fn(),
  requestForegroundPermissionsAsync: jest.fn(),
  getCurrentPositionAsync: jest.fn(),
}));

import React from 'react';
import { act, fireEvent, render, waitFor } from '@testing-library/react-native';
import * as Location from 'expo-location';
import { Linking } from 'react-native';

import GarageList from '../src/features/garages/GarageList';
import LocationPrompt from '../src/features/garages/LocationPrompt';
import { LOCATION_REQUEST_TIMEOUT_MS } from '../src/lib/constants';
import type { components } from '../src/types/api';

type Garage = components['schemas']['GarageResult'];

const minimalGarage: Garage = {
  place_id: 'minimal',
  name: 'Small Garage',
};

const grantLocation: Location.LocationPermissionResponse = {
  status: Location.PermissionStatus.GRANTED,
  granted: true,
  canAskAgain: true,
  expires: 'never',
};

const undeterminedPermission: Location.LocationPermissionResponse = {
  status: Location.PermissionStatus.UNDETERMINED,
  granted: false,
  canAskAgain: true,
  expires: 'never',
};

const deniedLocation: Location.LocationPermissionResponse = {
  status: Location.PermissionStatus.DENIED,
  granted: false,
  canAskAgain: false,
  expires: 'never',
};

const locationResult: Location.LocationObject = {
  coords: {
    latitude: 53.34,
    longitude: -6.26,
    altitude: null,
    accuracy: 10,
    altitudeAccuracy: null,
    heading: null,
    speed: null,
  },
  timestamp: 1,
};

describe('GarageList', () => {
  it('renders minimal garage data without rating, phone, or website placeholders', () => {
    const { getByText, queryByText, queryByRole } = render(
      <GarageList garages={[minimalGarage]} radiusM={15_000} />,
    );

    expect(getByText('Small Garage')).toBeTruthy();
    expect(getByText('Powered by Google')).toBeTruthy();
    expect(queryByText(/★/)).toBeNull();
    expect(queryByText(/0\.0/)).toBeNull();
    expect(queryByRole('button', { name: 'Call Small Garage' })).toBeNull();
    expect(queryByRole('button', { name: 'Website for Small Garage' })).toBeNull();
    expect(queryByRole('button', { name: 'Directions to Small Garage' })).toBeNull();
  });

  it('preserves the server result order and renders available fields', () => {
    const serverOrdered: Garage[] = [
      {
        place_id: 'farther',
        name: 'Farther Garage',
        distance_m: 2_400,
        rating: 4.7,
        rating_count: 83,
        open_now: true,
        address: 'First address',
      },
      {
        place_id: 'nearer',
        name: 'Nearer Garage',
        distance_m: 350,
        open_now: false,
        address: 'Second address',
      },
    ];
    const { getByText, getAllByText } = render(
      <GarageList garages={serverOrdered} radiusM={40_000} />,
    );

    expect(getAllByText(/Garage$/).map((node) => node.props.children)).toEqual([
      'Farther Garage',
      'Nearer Garage',
    ]);
    expect(getByText('2.4 km')).toBeTruthy();
    expect(getByText('350 m')).toBeTruthy();
    expect(getByText('★ 4.7 (83)')).toBeTruthy();
    expect(getByText('Open now')).toBeTruthy();
    expect(getByText('Closed')).toBeTruthy();
    expect(getByText('Widened to 40 km — nothing closer')).toBeTruthy();
  });

  it('hands call actions to the operating system', async () => {
    const openUrl = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
    const garage: Garage = {
      place_id: 'phone',
      name: 'Phone Garage',
      phone: '+353 (1) 234 5678',
    };
    const { getByRole } = render(<GarageList garages={[garage]} radiusM={15_000} />);

    fireEvent.press(getByRole('button', { name: 'Call Phone Garage' }));

    await waitFor(() => expect(openUrl).toHaveBeenCalledWith('tel:+35312345678'));
    openUrl.mockRestore();
  });
});

describe('LocationPrompt', () => {
  const onGpsLocation = jest.fn();
  const onTextLocation = jest.fn();
  const onLocationFallback = jest.fn();
  const onLocationStart = jest.fn();

  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('does not check or request location permission on mount', () => {
    const { getByPlaceholderText, getByText } = render(
      <LocationPrompt
        onLocationStart={onLocationStart}
        onGpsLocation={onGpsLocation}
        onTextLocation={onTextLocation}
        onLocationFallback={onLocationFallback}
      />,
    );

    expect(getByText('Find garages near me')).toBeTruthy();
    expect(getByPlaceholderText('e.g. Rathmines, Dublin')).toBeTruthy();
    expect(Location.getForegroundPermissionsAsync).not.toHaveBeenCalled();
    expect(Location.requestForegroundPermissionsAsync).not.toHaveBeenCalled();
  });

  it('submits trimmed text location as the alternative', () => {
    const { getByPlaceholderText, getByText } = render(
      <LocationPrompt
        onLocationStart={onLocationStart}
        onGpsLocation={onGpsLocation}
        onTextLocation={onTextLocation}
        onLocationFallback={onLocationFallback}
      />,
    );

    fireEvent.changeText(getByPlaceholderText('e.g. Rathmines, Dublin'), '  Cork  ');
    fireEvent.press(getByText('Search this area'));

    expect(onTextLocation).toHaveBeenCalledWith('Cork');
    expect(Location.getForegroundPermissionsAsync).not.toHaveBeenCalled();
  });

  it('shows an in-app rationale before requesting OS permission', async () => {
    jest
      .mocked(Location.getForegroundPermissionsAsync)
      .mockResolvedValue(undeterminedPermission);
    jest.mocked(Location.requestForegroundPermissionsAsync).mockResolvedValue(deniedLocation);
    const { getByText, queryByText } = render(
      <LocationPrompt
        onLocationStart={onLocationStart}
        onGpsLocation={onGpsLocation}
        onTextLocation={onTextLocation}
        onLocationFallback={onLocationFallback}
      />,
    );

    fireEvent.press(getByText('Find garages near me'));

    await waitFor(() => expect(getByText('Use your location?')).toBeTruthy());
    expect(Location.requestForegroundPermissionsAsync).not.toHaveBeenCalled();
    fireEvent.press(getByText('Continue'));

    await waitFor(() => {
      expect(Location.requestForegroundPermissionsAsync).toHaveBeenCalledTimes(1);
      expect(onLocationFallback).toHaveBeenCalledWith('permission_denied');
    });
    expect(queryByText('Use your location?')).toBeNull();
  });

  it('does not re-prompt after denial and falls back to text entry', async () => {
    jest.mocked(Location.getForegroundPermissionsAsync).mockResolvedValue(deniedLocation);
    const { getByText, getByPlaceholderText } = render(
      <LocationPrompt
        onLocationStart={onLocationStart}
        onGpsLocation={onGpsLocation}
        onTextLocation={onTextLocation}
        onLocationFallback={onLocationFallback}
      />,
    );

    fireEvent.press(getByText('Find garages near me'));

    await waitFor(() =>
      expect(onLocationFallback).toHaveBeenCalledWith('permission_denied'),
    );
    expect(Location.requestForegroundPermissionsAsync).not.toHaveBeenCalled();
    expect(getByPlaceholderText('e.g. Rathmines, Dublin')).toBeTruthy();
  });

  it('uses balanced accuracy and returns GPS coordinates when already permitted', async () => {
    jest.mocked(Location.getForegroundPermissionsAsync).mockResolvedValue(grantLocation);
    jest.mocked(Location.getCurrentPositionAsync).mockResolvedValue(locationResult);
    const { getByText } = render(
      <LocationPrompt
        onLocationStart={onLocationStart}
        onGpsLocation={onGpsLocation}
        onTextLocation={onTextLocation}
        onLocationFallback={onLocationFallback}
      />,
    );

    fireEvent.press(getByText('Find garages near me'));

    await waitFor(() => expect(onGpsLocation).toHaveBeenCalledWith(53.34, -6.26));
    expect(Location.getCurrentPositionAsync).toHaveBeenCalledWith({
      accuracy: Location.Accuracy.Balanced,
    });
  });

  it('falls through to text entry after the location request times out', async () => {
    jest.useFakeTimers();
    jest.mocked(Location.getForegroundPermissionsAsync).mockResolvedValue(grantLocation);
    jest
      .mocked(Location.getCurrentPositionAsync)
      .mockImplementation(() => new Promise<Location.LocationObject>(() => undefined));
    const { getByText } = render(
      <LocationPrompt
        onLocationStart={onLocationStart}
        onGpsLocation={onGpsLocation}
        onTextLocation={onTextLocation}
        onLocationFallback={onLocationFallback}
      />,
    );

    await act(async () => {
      fireEvent.press(getByText('Find garages near me'));
      await Promise.resolve();
      await Promise.resolve();
    });
    await act(async () => {
      jest.advanceTimersByTime(LOCATION_REQUEST_TIMEOUT_MS);
    });

    expect(onLocationFallback).toHaveBeenCalledWith('location_timeout');
    expect(onGpsLocation).not.toHaveBeenCalled();
    jest.useRealTimers();
  });
});
