import { useCallback, useReducer, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useLocalSearchParams } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { ApiError } from '@/services/api';
import { searchGarages, type GarageSearchRequest } from '@/services/garages';

import GarageList from './GarageList';
import GarageMap from './GarageMap';
import LocationPrompt from './LocationPrompt';
import {
  garageFinderStateReducer,
  getGarageEmptyCopy,
  getGarageSearchErrorCopy,
  initialGarageFinderState,
} from './garageState';

type DisplayMode = 'list' | 'map';

function getDiagnosisId(value: string | string[] | undefined): string | undefined {
  if (typeof value === 'string' && value.length > 0) return value;
  return undefined;
}

export default function GarageFinderScreen() {
  const { diagnosis_id: diagnosisParam } = useLocalSearchParams<{ diagnosis_id?: string | string[] }>();
  const diagnosisId = getDiagnosisId(diagnosisParam);
  const [state, dispatch] = useReducer(garageFinderStateReducer, initialGarageFinderState);
  const [displayMode, setDisplayMode] = useState<DisplayMode>('list');
  const [mapMounted, setMapMounted] = useState(false);
  const [mapFailed, setMapFailed] = useState(false);

  const submitSearch = useCallback(
    async (location: Pick<GarageSearchRequest, 'lat' | 'lng' | 'query'>) => {
      // A slow map load on an earlier search shouldn't hide the map for this one.
      setMapFailed(false);
      dispatch({ type: 'search_started' });
      const payload: GarageSearchRequest = {
        ...location,
        ...(diagnosisId ? { diagnosis_id: diagnosisId } : {}),
      };
      try {
        const response = await searchGarages(payload);
        dispatch({ type: 'search_succeeded', response });
      } catch (error) {
        dispatch({
          type: 'search_failed',
          status: error instanceof ApiError ? error.status : 0,
          detail: error instanceof ApiError ? error.message : undefined,
        });
      }
    },
    [diagnosisId],
  );

  const fallbackToList = useCallback(() => {
    setMapFailed(true);
    setDisplayMode('list');
  }, []);

  const response = state.response;
  const isSearching = state.phase === 'searching';
  const showResults = state.phase === 'results' || state.phase === 'empty';

  return (
    <View style={styles.screen}>
      {state.phase === 'idle' || state.phase === 'locating' ? (
        <ScrollView contentContainerStyle={styles.promptContent}>
          <LocationPrompt
            busy={isSearching}
            onLocationStart={() => dispatch({ type: 'request_location' })}
            onGpsLocation={(lat, lng) => void submitSearch({ lat, lng })}
            onTextLocation={(query) => void submitSearch({ query })}
            onLocationFallback={(reason) => dispatch({ type: reason })}
          />
        </ScrollView>
      ) : null}

      {isSearching ? (
        <View style={styles.center}>
          <ActivityIndicator color={COLORS.free} size="large" />
          <Text style={styles.statusText}>Finding nearby garages…</Text>
        </View>
      ) : null}

      {state.phase === 'error' ? (
        <View style={styles.center}>
          <Text accessibilityRole="alert" style={styles.errorTitle}>
            {getGarageSearchErrorCopy(state.error)}
          </Text>
          <Pressable
            accessibilityRole="button"
            onPress={() => dispatch({ type: 'reset' })}
            style={styles.primaryButton}
          >
            <Text style={styles.primaryButtonText}>Search a different area</Text>
          </Pressable>
        </View>
      ) : null}

      {showResults && response ? (
        <View style={styles.results}>
          <View style={styles.resultsHeader}>
            <Text style={styles.resultsHeading}>
              {response.search_centre.label ?? 'Nearby garages'}
            </Text>
            <Pressable
              accessibilityRole="button"
              onPress={() => dispatch({ type: 'reset' })}
              style={styles.changeLocation}
            >
              <Text style={styles.changeLocationText}>Change area</Text>
            </Pressable>
          </View>

          {response.diagnosis_context ? (
            <View
              style={[
                styles.contextBanner,
                response.diagnosis_context.safety_critical && styles.contextBannerUrgent,
              ]}
              accessibilityRole="summary"
            >
              <Text
                style={[
                  styles.contextTitle,
                  response.diagnosis_context.safety_critical && styles.contextTitleUrgent,
                ]}
              >
                Diagnosis context
              </Text>
              <Text style={styles.contextCause}>{response.diagnosis_context.likely_cause}</Text>
              <Text style={styles.contextDisclaimer}>
                For context only — garages are not ranked or recommended for this diagnosis.
              </Text>
            </View>
          ) : null}

          {state.phase === 'empty' ? (
            <View style={styles.empty}>
              <Text style={styles.emptyHeading}>
                {getGarageEmptyCopy(response.radius_m)}
              </Text>
              <Pressable
                accessibilityRole="button"
                onPress={() => dispatch({ type: 'reset' })}
                style={styles.primaryButton}
              >
                <Text style={styles.primaryButtonText}>Search a different area</Text>
              </Pressable>
            </View>
          ) : (
            <>
              <View style={styles.toggle} accessibilityRole="tablist">
                <Pressable
                  accessibilityRole="tab"
                  accessibilityState={{ selected: displayMode === 'list' }}
                  onPress={() => setDisplayMode('list')}
                  style={[styles.toggleOption, displayMode === 'list' && styles.toggleSelected]}
                >
                  <Text
                    style={[
                      styles.toggleText,
                      displayMode === 'list' && styles.toggleTextSelected,
                    ]}
                  >
                    List
                  </Text>
                </Pressable>
                <Pressable
                  accessibilityRole="tab"
                  accessibilityState={{ selected: displayMode === 'map' }}
                  disabled={mapFailed}
                  onPress={() => {
                    setMapMounted(true);
                    setDisplayMode('map');
                  }}
                  style={[
                    styles.toggleOption,
                    displayMode === 'map' && styles.toggleSelected,
                    mapFailed && styles.toggleDisabled,
                  ]}
                >
                  <Text
                    style={[
                      styles.toggleText,
                      displayMode === 'map' && styles.toggleTextSelected,
                    ]}
                  >
                    Map
                  </Text>
                </Pressable>
              </View>

              {mapFailed ? (
                <Text style={styles.mapFallback}>Map unavailable — showing list instead.</Text>
              ) : null}

              <View
                style={[styles.content, displayMode !== 'list' && styles.hiddenContent]}
                accessibilityElementsHidden={displayMode !== 'list'}
              >
                <GarageList garages={response.garages} radiusM={response.radius_m} />
              </View>
              {mapMounted ? (
                <View
                  style={[styles.content, displayMode !== 'map' && styles.hiddenContent]}
                  accessibilityElementsHidden={displayMode !== 'map'}
                >
                  <GarageMap
                    garages={response.garages}
                    searchCentre={response.search_centre}
                    active={displayMode === 'map'}
                    onMapFailure={fallbackToList}
                  />
                </View>
              ) : null}
            </>
          )}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    backgroundColor: COLORS.bgSecondary,
    flex: 1,
  },
  promptContent: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: SPACING.lg,
  },
  center: {
    alignItems: 'center',
    flex: 1,
    gap: SPACING.md,
    justifyContent: 'center',
    padding: SPACING.lg,
  },
  statusText: {
    color: COLORS.textSecondary,
    fontSize: 15,
  },
  errorTitle: {
    color: COLORS.danger,
    fontSize: 16,
    textAlign: 'center',
  },
  primaryButton: {
    alignItems: 'center',
    backgroundColor: COLORS.free,
    borderRadius: 10,
    justifyContent: 'center',
    minHeight: 48,
    paddingHorizontal: SPACING.lg,
    paddingVertical: SPACING.sm,
  },
  primaryButtonText: {
    color: COLORS.bgPrimary,
    fontSize: 15,
    fontWeight: '700',
  },
  results: {
    flex: 1,
    padding: SPACING.md,
  },
  resultsHeader: {
    alignItems: 'center',
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: SPACING.sm,
  },
  resultsHeading: {
    color: COLORS.textPrimary,
    flex: 1,
    fontSize: 19,
    fontWeight: '700',
  },
  changeLocation: {
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.xs,
  },
  changeLocationText: {
    color: COLORS.free,
    fontSize: 14,
    fontWeight: '600',
  },
  contextBanner: {
    backgroundColor: '#F0FDFA',
    borderColor: COLORS.free,
    borderLeftWidth: 4,
    borderRadius: 8,
    gap: SPACING.xs,
    marginBottom: SPACING.sm,
    padding: SPACING.md,
  },
  contextBannerUrgent: {
    backgroundColor: '#FEF2F2',
    borderColor: COLORS.danger,
  },
  contextTitle: {
    color: COLORS.free,
    fontSize: 12,
    fontWeight: '700',
    textTransform: 'uppercase',
  },
  contextTitleUrgent: {
    color: COLORS.danger,
  },
  contextCause: {
    color: COLORS.textPrimary,
    fontSize: 15,
    fontWeight: '600',
  },
  contextDisclaimer: {
    color: COLORS.textSecondary,
    fontSize: 12,
  },
  empty: {
    alignItems: 'center',
    flex: 1,
    gap: SPACING.md,
    justifyContent: 'center',
    padding: SPACING.lg,
  },
  emptyHeading: {
    color: COLORS.textPrimary,
    fontSize: 17,
    fontWeight: '600',
    textAlign: 'center',
  },
  toggle: {
    alignSelf: 'center',
    backgroundColor: '#E5E7EB',
    borderRadius: 9,
    flexDirection: 'row',
    marginBottom: SPACING.sm,
    padding: 3,
  },
  toggleOption: {
    borderRadius: 7,
    minWidth: 82,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.xs,
  },
  toggleSelected: {
    backgroundColor: COLORS.bgPrimary,
  },
  toggleDisabled: {
    opacity: 0.45,
  },
  toggleText: {
    color: COLORS.textSecondary,
    fontSize: 14,
    fontWeight: '600',
    textAlign: 'center',
  },
  toggleTextSelected: {
    color: COLORS.free,
  },
  mapFallback: {
    color: COLORS.textSecondary,
    fontSize: 13,
    marginBottom: SPACING.xs,
  },
  content: {
    flex: 1,
  },
  hiddenContent: {
    display: 'none',
  },
});
