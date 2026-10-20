import { METRES_PER_KILOMETRE } from '@/lib/constants';
import type { components } from '@/types/api';

export type GarageFinderPhase =
  | 'idle'
  | 'locating'
  | 'searching'
  | 'results'
  | 'empty'
  | 'error';

export type GarageLocationMode = 'choice' | 'text';
export type GarageSearchError = 'rate_limit' | 'location_not_found' | 'generic';
export type GarageSearchResponse = components['schemas']['GarageSearchResponse'];

export type GarageFinderState = {
  phase: GarageFinderPhase;
  locationMode: GarageLocationMode;
  response: GarageSearchResponse | null;
  error: GarageSearchError | null;
};

export const initialGarageFinderState: GarageFinderState = {
  phase: 'idle',
  locationMode: 'choice',
  response: null,
  error: null,
};

export type GarageFinderAction =
  | { type: 'request_location' }
  | { type: 'permission_denied' }
  | { type: 'location_unavailable' }
  | { type: 'location_timeout' }
  | { type: 'user_selected_text' }
  | { type: 'use_text_location' }
  | { type: 'search_started' }
  | { type: 'search_succeeded'; response: GarageSearchResponse }
  | { type: 'search_failed'; status: number; detail?: string }
  | { type: 'reset' };

export function garageFinderStateReducer(
  state: GarageFinderState,
  action: GarageFinderAction,
): GarageFinderState {
  switch (action.type) {
    case 'request_location':
      return { ...state, phase: 'locating', error: null };

    case 'permission_denied':
    case 'location_unavailable':
    case 'location_timeout':
      return { ...state, phase: 'idle', locationMode: 'text', error: null };

    case 'use_text_location':
    case 'user_selected_text':
      return { ...state, phase: 'idle', locationMode: 'text', error: null };

    case 'search_started':
      return { ...state, phase: 'searching', response: null, error: null };

    case 'search_succeeded':
      return {
        ...state,
        phase: action.response.garages.length > 0 ? 'results' : 'empty',
        response: action.response,
        error: null,
      };

    case 'search_failed':
    {
      const normalizedDetail = action.detail?.toLowerCase() ?? '';
      const error: GarageSearchError =
        action.status === 429
          ? 'rate_limit'
          : action.status === 404 && normalizedDetail.includes('could not find that location')
            ? 'location_not_found'
            : 'generic';
      return {
        ...state,
        phase: 'error',
        response: null,
        error,
      };
    }

    case 'reset':
      return {
        ...initialGarageFinderState,
        locationMode: state.locationMode,
      };
  }
}

export function getGarageSearchErrorCopy(error: GarageSearchError | null): string | null {
  switch (error) {
    case 'rate_limit':
      return 'Too many searches, try again shortly';
    case 'location_not_found':
      return "We couldn't find that location. Try a nearby town or postcode.";
    case 'generic':
      return "Garage search isn't available right now. Please try again.";
    case null:
      return null;
  }
}

export function getGarageEmptyCopy(radiusM: number | null): string {
  if (radiusM === null) return 'No garages found.';
  const radiusKm = radiusM / METRES_PER_KILOMETRE;
  const formattedRadius = Number.isInteger(radiusKm) ? `${radiusKm}` : radiusKm.toFixed(1);
  return `No garages found within ${formattedRadius}km`;
}
