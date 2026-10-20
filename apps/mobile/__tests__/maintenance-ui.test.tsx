/* eslint-disable import/first */

jest.mock('expo-router', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), back: jest.fn() }),
  useNavigation: () => ({ getParent: () => ({ setOptions: jest.fn() }) }),
  useFocusEffect: (cb: () => void) => {
    const React = jest.requireActual<typeof import('react')>('react');
    React.useEffect(() => {
      cb();
    }, [cb]);
  },
}));

jest.mock('../src/services/auth', () => ({
  getActiveCarId: jest.fn().mockResolvedValue('car-1'),
}));

jest.mock('../src/services/maintenance', () => ({
  getReminders: jest.fn(),
  markReminderRead: jest.fn(),
  markAllRemindersRead: jest.fn().mockResolvedValue(0),
  listMaintenancePresets: jest.fn(),
  listCarMaintenance: jest.fn().mockResolvedValue([]),
  createCarMaintenance: jest.fn(),
  updateMaintenanceSchedule: jest.fn(),
  dismissMaintenanceSchedule: jest.fn(),
  completeMaintenanceSchedule: jest.fn(),
  getMaintenanceHistory: jest.fn(),
}));

import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';

import AddReminder from '../src/features/maintenance/AddReminder';
import CompleteSheet from '../src/features/maintenance/CompleteSheet';
import RemindersFeed from '../src/features/maintenance/RemindersFeed';
import { formatDueDate } from '../src/features/maintenance/format';
import {
  completeMaintenanceSchedule,
  getReminders,
  listMaintenancePresets,
} from '../src/services/maintenance';

describe('Reminders feed', () => {
  it('splits overdue and due sections and emits unread badge count', async () => {
    const onUnreadCountChange = jest.fn();
    (getReminders as jest.Mock).mockResolvedValue({
      unread_count: 2,
      items: [
        {
          id: 'r-over',
          schedule_id: 's-over',
          car_id: 'car-1',
          car_label: '2014 Ford Focus',
          type: 'mot',
          label: 'MOT',
          due_date: '2026-08-01',
          kind: 'overdue',
          days_overdue: 3,
          read_at: null,
          created_at: '2026-08-08T10:00:00Z',
        },
        {
          id: 'r-due',
          schedule_id: 's-due',
          car_id: 'car-1',
          car_label: '2014 Ford Focus',
          type: 'insurance',
          label: 'Insurance',
          due_date: '2026-08-08',
          kind: 'due',
          days_overdue: 0,
          read_at: null,
          created_at: '2026-08-08T09:00:00Z',
        },
      ],
    });

    const { getByText } = render(<RemindersFeed onUnreadCountChange={onUnreadCountChange} />);

    await waitFor(() => expect(getByText('Overdue')).toBeTruthy());
    expect(getByText('Due')).toBeTruthy();
    expect(onUnreadCountChange).toHaveBeenCalledWith(2);
  });
});

describe('Estimated date formatting', () => {
  it('shows estimated marker only when estimated', () => {
    expect(formatDueDate('2026-08-14', true)).toContain('~Aug 2026 (estimated)');
    expect(formatDueDate('2026-08-14', false)).toBe('14 Aug 2026');
  });
});

describe('AddReminder roll-policy prompt', () => {
  it('asks due-date question for MOT and last-done question for oil change', async () => {
    (listMaintenancePresets as jest.Mock).mockResolvedValue([
      {
        type: 'mot',
        label: 'MOT',
        interval_months: 12,
        interval_miles: null,
        roll_policy: 'from_due_date',
        early_renewal_grace_days: 31,
        renewal_strategy: null,
      },
      {
        type: 'oil_change',
        label: 'Oil change',
        interval_months: 12,
        interval_miles: 10000,
        roll_policy: 'from_completion',
        early_renewal_grace_days: null,
        renewal_strategy: null,
      },
    ]);

    const view = render(<AddReminder carId="car-1" />);

    await waitFor(() => expect(view.getByText('MOT')).toBeTruthy());
    fireEvent.press(view.getByText('MOT'));
    expect(view.getByText('When is it next due?')).toBeTruthy();

    fireEvent.press(view.getByText('Oil change'));
    expect(view.getByText('When did you last do it?')).toBeTruthy();
  });
});

describe('CompleteSheet', () => {
  it('posts completion and shows returned next-due date', async () => {
    (completeMaintenanceSchedule as jest.Mock).mockResolvedValue({
      id: 'schedule-1',
      car_id: 'car-1',
      type: 'mot',
      interval_months: 12,
      interval_miles: null,
      next_due_date: '2027-06-20',
      next_due_mileage: null,
      note: null,
      roll_policy: 'from_due_date',
      early_renewal_grace_days: 31,
      renewal_strategy: null,
      last_notified_at: null,
      due_date_overridden: false,
      status: 'pending',
      created_at: '2026-08-08T10:00:00Z',
      updated_at: '2026-08-08T10:00:00Z',
      is_overdue: false,
      days_until_due: 300,
      is_estimated: false,
      last_completed_at: '2026-08-08',
      is_mileage_derived: false,
    });

    const view = render(<CompleteSheet scheduleId="schedule-1" carId="car-1" />);
    fireEvent.press(view.getByText('Save completion'));

    await waitFor(() => expect(view.getByText('Next due 20 Jun 2027')).toBeTruthy());
  });
});
