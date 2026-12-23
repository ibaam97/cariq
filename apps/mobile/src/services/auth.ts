// Auth service: token storage in expo-secure-store + registration/login/logout.
// All network calls go directly via fetch — NOT through api.ts — to avoid a
// circular import (api.ts reads the token from here).

import * as SecureStore from 'expo-secure-store';

import { emitAuthCleared } from '@/lib/events';
import type { components } from '@/types/api';

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000';

const ACCESS_KEY = 'cariq.access_token';
const REFRESH_KEY = 'cariq.refresh_token';
const ACTIVE_CAR_KEY = 'cariq.active_car_id';

export type CountryCode = components['schemas']['CountryCode'];

// ─── Token storage ────────────────────────────────────────────────────────────

export async function saveToken(token: string): Promise<void> {
  await SecureStore.setItemAsync(ACCESS_KEY, token);
}

export async function getToken(): Promise<string | null> {
  return SecureStore.getItemAsync(ACCESS_KEY);
}

export async function clearToken(): Promise<void> {
  await Promise.all([
    SecureStore.deleteItemAsync(ACCESS_KEY),
    SecureStore.deleteItemAsync(REFRESH_KEY),
  ]);
}

// ─── Active car ───────────────────────────────────────────────────────────────

export async function saveActiveCarId(id: string): Promise<void> {
  await SecureStore.setItemAsync(ACTIVE_CAR_KEY, id);
}

export async function getActiveCarId(): Promise<string | null> {
  return SecureStore.getItemAsync(ACTIVE_CAR_KEY);
}

export async function clearActiveCarId(): Promise<void> {
  await SecureStore.deleteItemAsync(ACTIVE_CAR_KEY);
}

// ─── Auth network calls ───────────────────────────────────────────────────────

export class ApiAuthError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    /** Request field the API rejected, when it named one (e.g. "email"). */
    public readonly field: string | null = null,
  ) {
    super(message);
    this.name = 'ApiAuthError';
  }
}

type ValidationError = components['schemas']['ValidationError'];

// FastAPI sends `detail` as a string for HTTPExceptions and as a list of
// validation errors for 422s; turn either into a readable message.
export function authErrorFromResponse(status: number, bodyText: string): ApiAuthError {
  let detail: unknown;
  try {
    detail = (JSON.parse(bodyText) as { detail?: unknown }).detail;
  } catch {
    return new ApiAuthError(status, bodyText || `HTTP ${status}`);
  }
  if (typeof detail === 'string') {
    return new ApiAuthError(status, detail);
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as ValidationError;
    const field = first.loc[0] === 'body' && first.loc.length > 1 ? String(first.loc[1]) : null;
    return new ApiAuthError(status, first.msg, field);
  }
  return new ApiAuthError(status, `HTTP ${status}`);
}

type TokenResponse = {
  access_token: string;
  refresh_token?: string;
  token_type?: string;
};

async function postJson(path: string, body: Record<string, string>): Promise<TokenResponse> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw authErrorFromResponse(res.status, await res.text());
  }
  return res.json() as Promise<TokenResponse>;
}

async function persistTokens(tokens: TokenResponse): Promise<void> {
  await SecureStore.setItemAsync(ACCESS_KEY, tokens.access_token);
  if (tokens.refresh_token) {
    await SecureStore.setItemAsync(REFRESH_KEY, tokens.refresh_token);
  }
}

export async function registerUser(creds: {
  email: string;
  password: string;
  country: CountryCode;
}): Promise<void> {
  const tokens = await postJson('/auth/signup', creds);
  await persistTokens(tokens);
}

export async function loginUser(creds: { email: string; password: string }): Promise<void> {
  const tokens = await postJson('/auth/login', creds);
  await persistTokens(tokens);
}

export async function logout(): Promise<void> {
  await clearToken();
  await clearActiveCarId();
  emitAuthCleared();
}

// ─── Refresh (used by lib/auth.ts hydration only) ─────────────────────────────

export async function refreshTokens(): Promise<string | null> {
  const refreshToken = await SecureStore.getItemAsync(REFRESH_KEY);
  if (!refreshToken) return null;
  try {
    const tokens = await postJson('/auth/refresh', { refresh_token: refreshToken });
    await persistTokens(tokens);
    return tokens.access_token;
  } catch {
    await clearToken();
    return null;
  }
}
