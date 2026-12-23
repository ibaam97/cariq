/* eslint-disable import/first */
jest.mock('expo-secure-store', () => ({}));

import { authErrorFromResponse } from '../src/services/auth';

describe('authErrorFromResponse', () => {
  it('uses a string detail as the message', () => {
    const err = authErrorFromResponse(409, JSON.stringify({ detail: 'Email already registered' }));
    expect(err.status).toBe(409);
    expect(err.message).toBe('Email already registered');
    expect(err.field).toBeNull();
  });

  it('reads the first validation error and the field it names', () => {
    const body = JSON.stringify({
      detail: [
        { loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' },
      ],
    });
    const err = authErrorFromResponse(422, body);
    expect(err.message).toBe('value is not a valid email address');
    expect(err.field).toBe('email');
  });

  it('falls back to the raw body when it is not JSON', () => {
    const err = authErrorFromResponse(502, 'Bad gateway');
    expect(err.message).toBe('Bad gateway');
  });

  it('falls back to the status when there is nothing to show', () => {
    expect(authErrorFromResponse(500, '').message).toBe('HTTP 500');
    expect(authErrorFromResponse(500, '{}').message).toBe('HTTP 500');
  });
});
