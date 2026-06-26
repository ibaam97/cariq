// Typed fetch client for the CarIQ API.
// NOTE: a physical device cannot reach `localhost` — set EXPO_PUBLIC_API_URL
// to the dev machine's LAN IP (e.g. http://192.168.1.42:8000) in your .env.local.

import { clearToken, getToken } from '@/services/auth';
import { emitAuthCleared } from '@/lib/events';

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000';

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly body: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function apiFetch<T>(
  path: string,
  init?: RequestInit,
  extraHeaders?: Record<string, string>,
): Promise<T> {
  const token = await getToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  if (extraHeaders) Object.assign(headers, extraHeaders);

  const response = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: { ...headers, ...(init?.headers as Record<string, string> | undefined) },
  });

  if (response.status === 401) {
    await clearToken();
    emitAuthCleared();
    throw new ApiError(401, 'Session expired. Please log in again.', null);
  }

  if (response.status === 204) return undefined as T;

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = await response.text();
    }
    const message =
      typeof body === 'object' && body !== null && 'detail' in body
        ? String((body as { detail: unknown }).detail)
        : `HTTP ${response.status}`;
    throw new ApiError(response.status, message, body);
  }

  return response.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string, extraHeaders?: Record<string, string>) =>
    apiFetch<T>(path, undefined, extraHeaders),
  post: <T>(path: string, body: unknown) =>
    apiFetch<T>(path, { method: 'POST', body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) =>
    apiFetch<T>(path, { method: 'PATCH', body: JSON.stringify(body) }),
  del: (path: string) => apiFetch<void>(path, { method: 'DELETE' }),
};
