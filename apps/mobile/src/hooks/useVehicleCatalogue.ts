// Vehicle catalogue hooks with in-memory caching.
// Catalogue is small, auth-gated, and rarely changes — a single fetch per
// cold start is sufficient. No persistent storage needed.

import { useEffect, useReducer, useRef, useState } from 'react';

import { api, ApiError } from '@/services/api';
import type { VehicleModelDetails } from '@/types/cars';

let makesPromise: Promise<string[]> | null = null;
const modelsPromises = new Map<string, Promise<string[]>>();
const detailsPromises = new Map<string, Promise<VehicleModelDetails | null>>();

function detailsKey(make: string, model: string): string {
  return `${make.toLowerCase()}::${model.toLowerCase()}`;
}

function loadMakes(): Promise<string[]> {
  if (!makesPromise) {
    makesPromise = api.get<string[]>('/vehicle-catalogue/makes').catch((err) => {
      makesPromise = null;
      throw err;
    });
  }
  return makesPromise;
}

function loadModels(make: string): Promise<string[]> {
  const key = make.toLowerCase();
  let p = modelsPromises.get(key);
  if (!p) {
    p = api
      .get<string[]>(`/vehicle-catalogue/makes/${encodeURIComponent(make)}/models`)
      .catch((err) => {
        modelsPromises.delete(key);
        throw err;
      });
    modelsPromises.set(key, p);
  }
  return p;
}

export function useMakes(): { makes: string[]; loading: boolean; error: string | null } {
  const [makes, setMakes] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    loadMakes()
      .then((data) => {
        if (!cancelled) {
          setMakes(data);
          setLoading(false);
        }
      })
      .catch((e: unknown) => {
        console.warn('[catalogue] /vehicle-catalogue/makes failed', e);
        if (!cancelled) {
          setError(e instanceof Error ? e.message : 'Failed to load makes');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return { makes, loading, error };
}

type ModelsState = { models: string[]; loading: boolean; error: string | null };
type ModelsAction =
  | { type: 'reset' }
  | { type: 'loading' }
  | { type: 'done'; models: string[] }
  | { type: 'error'; error: string };

function modelsReducer(_state: ModelsState, action: ModelsAction): ModelsState {
  switch (action.type) {
    case 'reset':
      return { models: [], loading: false, error: null };
    case 'loading':
      return { models: [], loading: true, error: null };
    case 'done':
      return { models: action.models, loading: false, error: null };
    case 'error':
      return { models: [], loading: false, error: action.error };
  }
}

export function useModelsForMake(
  make: string | null,
): { models: string[]; loading: boolean; error: string | null } {
  const [state, dispatch] = useReducer(modelsReducer, {
    models: [],
    loading: false,
    error: null,
  });
  const prevMake = useRef<string | null>(null);

  useEffect(() => {
    if (!make) {
      prevMake.current = null;
      dispatch({ type: 'reset' });
      return;
    }
    if (make === prevMake.current) return;
    prevMake.current = make;

    let cancelled = false;
    dispatch({ type: 'loading' });
    loadModels(make)
      .then((data) => {
        if (!cancelled) dispatch({ type: 'done', models: data });
      })
      .catch((e: unknown) => {
        console.warn(`[catalogue] models for "${make}" failed`, e);
        if (!cancelled)
          dispatch({
            type: 'error',
            error: e instanceof Error ? e.message : 'Failed to load models',
          });
      });
    return () => {
      cancelled = true;
    };
  }, [make]);

  return state;
}

function loadModelDetails(make: string, model: string): Promise<VehicleModelDetails | null> {
  const key = detailsKey(make, model);
  let p = detailsPromises.get(key);
  if (!p) {
    p = api
      .get<VehicleModelDetails>(
        `/vehicle-catalogue/makes/${encodeURIComponent(make)}/models/${encodeURIComponent(model)}`,
      )
      .catch((err: unknown) => {
        // 404 simply means the catalogue doesn't have details for this combo;
        // treat it as "nothing to filter on" rather than a hard error.
        if (err instanceof ApiError && err.status === 404) return null;
        detailsPromises.delete(key);
        throw err;
      });
    detailsPromises.set(key, p);
  }
  return p;
}

type DetailsState = {
  details: VehicleModelDetails | null;
  loading: boolean;
  error: string | null;
};
type DetailsAction =
  | { type: 'reset' }
  | { type: 'loading' }
  | { type: 'done'; details: VehicleModelDetails | null }
  | { type: 'error'; error: string };

function detailsReducer(_state: DetailsState, action: DetailsAction): DetailsState {
  switch (action.type) {
    case 'reset':
      return { details: null, loading: false, error: null };
    case 'loading':
      return { details: null, loading: true, error: null };
    case 'done':
      return { details: action.details, loading: false, error: null };
    case 'error':
      return { details: null, loading: false, error: action.error };
  }
}

export function useModelDetails(
  make: string | null,
  model: string | null,
): { details: VehicleModelDetails | null; loading: boolean; error: string | null } {
  const [state, dispatch] = useReducer(detailsReducer, {
    details: null,
    loading: false,
    error: null,
  });
  const prevKey = useRef<string | null>(null);

  useEffect(() => {
    if (!make || !model) {
      prevKey.current = null;
      dispatch({ type: 'reset' });
      return;
    }
    const key = detailsKey(make, model);
    if (key === prevKey.current) return;
    prevKey.current = key;

    let cancelled = false;
    dispatch({ type: 'loading' });
    loadModelDetails(make, model)
      .then((data) => {
        if (!cancelled) dispatch({ type: 'done', details: data });
      })
      .catch((e: unknown) => {
        console.warn(`[catalogue] details for "${make} ${model}" failed`, e);
        if (!cancelled)
          dispatch({
            type: 'error',
            error: e instanceof Error ? e.message : 'Failed to load model details',
          });
      });
    return () => {
      cancelled = true;
    };
  }, [make, model]);

  return state;
}
