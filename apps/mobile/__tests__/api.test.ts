// Tests for the api.ts 401 handler: clears token and emits auth-cleared.
/* eslint-disable import/first */

jest.mock('expo-secure-store', () => ({
  setItemAsync: jest.fn(),
  getItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

import * as SecureStore from 'expo-secure-store';
import { api, ApiError } from '../src/services/api';
import { onAuthCleared } from '../src/lib/events';

beforeEach(() => {
  jest.clearAllMocks();
  (SecureStore.getItemAsync as jest.Mock).mockResolvedValue('mock-token');
});

afterEach(() => {
  delete (globalThis as Record<string, unknown>).fetch;
});

describe('api.ts — 401 handling', () => {
  it('clears the stored token when the server returns 401', async () => {
    globalThis.fetch = jest.fn().mockResolvedValue({
      status: 401,
      ok: false,
    }) as unknown as typeof fetch;

    await expect(api.get('/some-path')).rejects.toThrow();

    expect(SecureStore.deleteItemAsync).toHaveBeenCalled();
  });

  it('emits the auth-cleared event when the server returns 401', async () => {
    globalThis.fetch = jest.fn().mockResolvedValue({
      status: 401,
      ok: false,
    }) as unknown as typeof fetch;

    const listener = jest.fn();
    const unsub = onAuthCleared(listener);

    await expect(api.get('/some-path')).rejects.toThrow();

    expect(listener).toHaveBeenCalledTimes(1);
    unsub();
  });

  it('throws ApiError with correct status for non-401 errors', async () => {
    globalThis.fetch = jest.fn().mockResolvedValue({
      status: 404,
      ok: false,
      json: async () => ({ detail: 'Not found' }),
    }) as unknown as typeof fetch;

    const err = await api.get('/missing').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as InstanceType<typeof ApiError>).status).toBe(404);
    expect((err as InstanceType<typeof ApiError>).message).toBe('Not found');
  });
});
