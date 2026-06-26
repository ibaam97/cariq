// Tests for SearchableDropdown: opens modal, filters, selects, calls onChange.
/* eslint-disable import/first */

jest.mock('expo-secure-store', () => ({
  setItemAsync: jest.fn(),
  getItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react-native';
import SearchableDropdown from '../src/components/SearchableDropdown';

const OPTIONS = ['Toyota', 'Honda', 'Ford', 'Volkswagen', 'BMW'];

describe('SearchableDropdown', () => {
  it('renders the placeholder when no value is selected', () => {
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value={null}
        onChange={jest.fn()}
        placeholder="Select make"
      />,
    );
    expect(screen.getByText('Select make')).toBeTruthy();
  });

  it('renders the selected value', () => {
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value="Toyota"
        onChange={jest.fn()}
      />,
    );
    expect(screen.getByText('Toyota')).toBeTruthy();
  });

  it('opens the modal when the trigger is pressed', () => {
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value={null}
        onChange={jest.fn()}
      />,
    );
    // Modal is closed initially — no option list visible
    expect(screen.queryByText('Honda')).toBeNull();

    // Tap the trigger
    fireEvent.press(screen.getByRole('button', { name: /Make/i }));

    // Options should now be visible
    expect(screen.getByText('Honda')).toBeTruthy();
  });

  it('filters options based on search input', () => {
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value={null}
        onChange={jest.fn()}
      />,
    );
    fireEvent.press(screen.getByRole('button', { name: /Make/i }));

    const search = screen.getByPlaceholderText('Search…');
    fireEvent.changeText(search, 'volk');

    expect(screen.getByText('Volkswagen')).toBeTruthy();
    expect(screen.queryByText('Toyota')).toBeNull();
  });

  it('shows empty state when no options match', () => {
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value={null}
        onChange={jest.fn()}
      />,
    );
    fireEvent.press(screen.getByRole('button', { name: /Make/i }));
    fireEvent.changeText(screen.getByPlaceholderText('Search…'), 'zzz');

    expect(screen.getByText(/No matches/i)).toBeTruthy();
  });

  it('calls onChange with the selected value and closes the modal', () => {
    const onChange = jest.fn();
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value={null}
        onChange={onChange}
      />,
    );
    fireEvent.press(screen.getByRole('button', { name: /Make/i }));
    fireEvent.press(screen.getByText('Ford'));

    expect(onChange).toHaveBeenCalledWith('Ford');
    // Modal should have closed — options are gone
    expect(screen.queryByText('Honda')).toBeNull();
  });

  it('does not open when disabled', () => {
    render(
      <SearchableDropdown
        label="Make"
        options={OPTIONS}
        value={null}
        onChange={jest.fn()}
        disabled
      />,
    );
    fireEvent.press(screen.getByRole('button', { name: /Make/i }));
    expect(screen.queryByText('Toyota')).toBeNull();
  });
});
