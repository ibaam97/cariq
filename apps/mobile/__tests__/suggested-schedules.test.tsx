/* eslint-disable import/first */

// Native picker: loading it during the first render blows the waitFor budget.
jest.mock('@react-native-community/datetimepicker', () => 'DateTimePicker');

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }),
  useFocusEffect: (cb: () => void) => {
    const React = jest.requireActual<typeof import('react')>('react');
    React.useEffect(() => {
      cb();
    }, [cb]);
  },
}));

jest.mock('../src/services/maintenance', () => ({
  listMaintenancePresets: jest.fn(),
  bulkCreateCarMaintenance: jest.fn(),
}));

import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';

import SuggestedSchedules from '../src/features/maintenance/SuggestedSchedules';
import { bulkCreateCarMaintenance, listMaintenancePresets } from '../src/services/maintenance';

const PRESETS = [
  {
    type: 'oil_change',
    label: 'Oil change',
    interval_months: 12,
    interval_miles: 10000,
    roll_policy: 'from_completion',
    early_renewal_grace_days: null,
    renewal_strategy: null,
    suggested: true,
  },
  {
    type: 'mot',
    label: 'MOT',
    interval_months: 12,
    interval_miles: null,
    roll_policy: 'from_due_date',
    early_renewal_grace_days: 31,
    renewal_strategy: null,
    suggested: true,
  },
  {
    type: 'cambelt',
    label: 'Cambelt',
    interval_months: 60,
    interval_miles: 70000,
    roll_policy: 'from_completion',
    early_renewal_grace_days: null,
    renewal_strategy: null,
    suggested: false,
  },
];

beforeEach(() => {
  jest.clearAllMocks();
  (listMaintenancePresets as jest.Mock).mockResolvedValue(PRESETS);
  (bulkCreateCarMaintenance as jest.Mock).mockResolvedValue({ created: [], skipped: [] });
});

describe('SuggestedSchedules', () => {
  it('pre-ticks server-suggested presets and orders known-offhand types first', async () => {
    const view = render(<SuggestedSchedules carId="car-1" />);

    await waitFor(() => expect(view.getByText('MOT')).toBeTruthy());

    // MOT and Oil change are suggested, so their date prompts are already expanded.
    expect(view.getByText('When is it next due?')).toBeTruthy();
    expect(view.getByText('When did you last do it?')).toBeTruthy();

    const labels = view.getAllByText(/MOT|Oil change|Cambelt/).map((node) => node.props.children);
    expect(labels).toEqual(['MOT', 'Oil change', 'Cambelt']);
  });

  it('submits only ticked items and excludes unticked ones', async () => {
    const view = render(<SuggestedSchedules carId="car-1" />);
    await waitFor(() => expect(view.getByText('MOT')).toBeTruthy());

    fireEvent.press(view.getByText('Oil change'));
    fireEvent.press(view.getByText('Track 1 reminders'));

    await waitFor(() => expect(bulkCreateCarMaintenance).toHaveBeenCalledWith('car-1', [{ type: 'mot' }]));
  });

  it('creates nothing when skipping for now', async () => {
    const view = render(<SuggestedSchedules carId="car-1" />);
    await waitFor(() => expect(view.getByText('MOT')).toBeTruthy());

    fireEvent.press(view.getByText('Skip for now'));

    expect(bulkCreateCarMaintenance).not.toHaveBeenCalled();
  });

  it('reports types that were already tracked', async () => {
    (bulkCreateCarMaintenance as jest.Mock).mockResolvedValue({ created: [], skipped: ['mot'] });

    const view = render(<SuggestedSchedules carId="car-1" />);
    await waitFor(() => expect(view.getByText('MOT')).toBeTruthy());

    fireEvent.press(view.getByText('Track 2 reminders'));

    await waitFor(() => expect(view.getByText('MOT was already tracked.')).toBeTruthy());
  });
});
