// Fetches the server-owned monthly quota status. The app displays this; it never
// computes remaining/limit locally. Call refresh() after a create to re-read.

import { useCallback, useEffect, useState } from 'react';

import { getUsage, type Usage } from '@/services/diagnosis';

export function useUsage(): {
  usage: Usage | null;
  loading: boolean;
  refresh: () => Promise<void>;
} {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      setUsage(await getUsage());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { usage, loading, refresh };
}
