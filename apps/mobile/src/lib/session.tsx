// Session context: tracks the signed-in user and exposes auth actions.
// Wraps the root layout so any screen can call useSession().

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  fetchMe,
  getAccessToken,
  refreshAccessToken,
  signIn as apiSignIn,
  signOut as apiSignOut,
  signUp as apiSignUp,
  updateCountry as apiUpdateCountry,
  type User,
} from '@/lib/auth';
import type { CountryCode } from '@/services/auth';

type SessionState = {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, country: CountryCode) => Promise<void>;
  updateCountry: (country: CountryCode) => Promise<void>;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const hydrate = useCallback(async () => {
    let token = await getAccessToken();
    if (!token) token = await refreshAccessToken();
    if (!token) {
      setUser(null);
      return;
    }
    try {
      setUser(await fetchMe(token));
    } catch {
      const refreshed = await refreshAccessToken();
      if (!refreshed) {
        setUser(null);
        return;
      }
      setUser(await fetchMe(refreshed));
    }
  }, []);

  useEffect(() => {
    void (async () => {
      try {
        await hydrate();
      } finally {
        setLoading(false);
      }
    })();
  }, [hydrate]);

  const signIn = useCallback(async (email: string, password: string) => {
    await apiSignIn(email, password);
    await hydrate();
  }, [hydrate]);

  const signUp = useCallback(async (email: string, password: string, country: CountryCode) => {
    await apiSignUp(email, password, country);
    await hydrate();
  }, [hydrate]);

  const updateCountry = useCallback(async (country: CountryCode) => {
    const nextUser = await apiUpdateCountry(country);
    setUser(nextUser);
  }, []);

  const signOut = useCallback(async () => {
    await apiSignOut();
    setUser(null);
  }, []);

  const value = useMemo<SessionState>(
    () => ({ user, loading, signIn, signUp, updateCountry, signOut }),
    [user, loading, signIn, signUp, updateCountry, signOut],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionState {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error('useSession must be used inside <SessionProvider>');
  return ctx;
}
