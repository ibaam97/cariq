import {
  garageFinderStateReducer,
  getGarageEmptyCopy,
  getGarageSearchErrorCopy,
  initialGarageFinderState,
  type GarageSearchResponse,
} from '../src/features/garages/garageState';

const emptyResponse: GarageSearchResponse = {
  garages: [],
  search_centre: { lat: 53.34, lng: -6.26, label: null },
  radius_m: 40_000,
  diagnosis_context: null,
};

describe('garageFinderStateReducer', () => {
  it('starts idle and keeps GPS and text as equal entry choices', () => {
    expect(initialGarageFinderState).toEqual({
      phase: 'idle',
      locationMode: 'choice',
      response: null,
      error: null,
    });
  });

  it('treats denied location permission as text entry, not an error', () => {
    const locating = garageFinderStateReducer(initialGarageFinderState, {
      type: 'request_location',
    });
    const denied = garageFinderStateReducer(locating, { type: 'permission_denied' });

    expect(denied.phase).toBe('idle');
    expect(denied.locationMode).toBe('text');
    expect(denied.error).toBeNull();
  });

  it('falls back to text entry silently when GPS times out', () => {
    const locating = garageFinderStateReducer(initialGarageFinderState, {
      type: 'request_location',
    });
    const timedOut = garageFinderStateReducer(locating, { type: 'location_timeout' });

    expect(timedOut.phase).toBe('idle');
    expect(timedOut.locationMode).toBe('text');
    expect(timedOut.error).toBeNull();
  });

  it('handles unavailable location as normal text-entry fallback', () => {
    const unavailable = garageFinderStateReducer(
      { ...initialGarageFinderState, phase: 'locating' },
      { type: 'location_unavailable' },
    );

    expect(unavailable.phase).toBe('idle');
    expect(unavailable.locationMode).toBe('text');
    expect(unavailable.error).toBeNull();
  });

  it('transitions a zero-results API response to empty, not error', () => {
    const empty = garageFinderStateReducer(
      { ...initialGarageFinderState, phase: 'searching' },
      { type: 'search_succeeded', response: emptyResponse },
    );

    expect(empty.phase).toBe('empty');
    expect(empty.response).toEqual(emptyResponse);
    expect(empty.error).toBeNull();
    expect(getGarageEmptyCopy(empty.response?.radius_m ?? null)).toBe(
      'No garages found within 40km',
    );
  });

  it('uses dedicated copy for rate-limit and location-not-found errors', () => {
    const rateLimited = garageFinderStateReducer(initialGarageFinderState, {
      type: 'search_failed',
      status: 429,
    });
    const locationNotFound = garageFinderStateReducer(initialGarageFinderState, {
      type: 'search_failed',
      status: 404,
      detail: 'Could not find that location',
    });

    expect(rateLimited.phase).toBe('error');
    expect(getGarageSearchErrorCopy(rateLimited.error)).toBe(
      'Too many searches, try again shortly',
    );
    expect(getGarageSearchErrorCopy(locationNotFound.error)).toBe(
      "We couldn't find that location. Try a nearby town or postcode.",
    );
  });

  it('does not mistake unrelated 404s for failed text geocoding', () => {
    const notFound = garageFinderStateReducer(initialGarageFinderState, {
      type: 'search_failed',
      status: 404,
      detail: 'Diagnosis not found',
    });

    expect(notFound.error).toBe('generic');
  });

  it('maps other API failures to generic error copy without exposing details', () => {
    const failed = garageFinderStateReducer(initialGarageFinderState, {
      type: 'search_failed',
      status: 503,
    });

    expect(failed.phase).toBe('error');
    expect(getGarageSearchErrorCopy(failed.error)).toBe(
      "Garage search isn't available right now. Please try again.",
    );
  });
});
