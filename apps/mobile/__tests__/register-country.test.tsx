/* eslint-disable import/first */

jest.mock('expo-router', () => ({
  Link: ({ children }: { children: React.ReactNode }) => children,
  useRouter: () => ({ replace: jest.fn() }),
}));

jest.mock('../src/lib/session', () => ({
  useSession: jest.fn(),
}));

import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';

import RegisterScreen from '../app/(auth)/register';
import { ApiAuthError } from '../src/services/auth';
import { useSession } from '../src/lib/session';

describe('RegisterScreen country handling', () => {
  it('blocks submit when no country is selected', async () => {
    const signUp = jest.fn().mockResolvedValue(undefined);
    (useSession as jest.Mock).mockReturnValue({ signUp });

    const { getByPlaceholderText, getByText, findByText } = render(<RegisterScreen />);

    fireEvent.changeText(getByPlaceholderText('Email'), 'user@example.com');
    fireEvent.changeText(getByPlaceholderText('Password (min 8 characters)'), 'password123');
    fireEvent.changeText(getByPlaceholderText('Confirm password'), 'password123');
    fireEvent.press(getByText('Register'));

    expect(await findByText('Please select your country.')).toBeTruthy();
    expect(signUp).not.toHaveBeenCalled();
  });

  it('sends the selected ISO country code on signup', async () => {
    const signUp = jest.fn().mockResolvedValue(undefined);
    (useSession as jest.Mock).mockReturnValue({ signUp });

    const { getByPlaceholderText, getByText } = render(<RegisterScreen />);

    fireEvent.changeText(getByPlaceholderText('Email'), 'user@example.com');
    fireEvent.changeText(getByPlaceholderText('Password (min 8 characters)'), 'password123');
    fireEvent.changeText(getByPlaceholderText('Confirm password'), 'password123');
    fireEvent.press(getByText('Ireland'));
    fireEvent.press(getByText('Register'));

    await waitFor(() => {
      expect(signUp).toHaveBeenCalledWith('user@example.com', 'password123', 'IE');
    });
  });

  it('shows a rejected email as a general error, not under Country', async () => {
    const signUp = jest
      .fn()
      .mockRejectedValue(new ApiAuthError(422, 'value is not a valid email address', 'email'));
    (useSession as jest.Mock).mockReturnValue({ signUp });

    const { getByPlaceholderText, getByText, findByText } = render(<RegisterScreen />);

    fireEvent.changeText(getByPlaceholderText('Email'), 'not-an-email');
    fireEvent.changeText(getByPlaceholderText('Password (min 8 characters)'), 'password123');
    fireEvent.changeText(getByPlaceholderText('Confirm password'), 'password123');
    fireEvent.press(getByText('Ireland'));
    fireEvent.press(getByText('Register'));

    expect(await findByText('value is not a valid email address')).toBeTruthy();
  });
});
