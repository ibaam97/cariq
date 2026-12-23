// Compatibility shim used by lib/session.tsx.
// All token storage and auth calls are delegated to services/auth.ts.

import { api } from '@/services/api';
import {
  clearToken,
  type CountryCode,
  getToken,
  loginUser,
  logout,
  refreshTokens,
  registerUser,
} from '@/services/auth';

export type User = {
  id: string;
  email: string;
  country: CountryCode;
  tier: 'free' | 'pro';
  created_at: string;
  updated_at: string;
};

export const getAccessToken = getToken;

export async function signIn(email: string, password: string): Promise<void> {
  await loginUser({ email, password });
}

export async function signUp(email: string, password: string, country: CountryCode): Promise<void> {
  await registerUser({ email, password, country });
}

export async function updateCountry(country: CountryCode): Promise<User> {
  return api.patch<User>('/auth/me', { country });
}

export async function signOut(): Promise<void> {
  await logout();
}

export async function refreshAccessToken(): Promise<string | null> {
  return refreshTokens();
}

export async function fetchMe(_accessToken: string): Promise<User> {
  return api.get<User>('/auth/me');
}

export { clearToken };
