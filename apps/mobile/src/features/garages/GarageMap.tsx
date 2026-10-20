import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import MapView, { Marker, PROVIDER_GOOGLE } from 'react-native-maps';

import { COLORS, LOCATION_REQUEST_TIMEOUT_MS, SPACING } from '@/lib/constants';
import type { components } from '@/types/api';

import GarageCard from './GarageCard';

type Garage = components['schemas']['GarageResult'];
type Centre = components['schemas']['SearchCentre'];

type Props = {
  garages: Garage[];
  searchCentre: Centre;
  active: boolean;
  onMapFailure: () => void;
};

export default function GarageMap({ garages, searchCentre, active, onMapFailure }: Props) {
  const [mapReady, setMapReady] = useState(false);
  const [selectedPlaceId, setSelectedPlaceId] = useState<string | null>(null);

  useEffect(() => {
    if (!active || mapReady) return undefined;
    const timeoutId = setTimeout(onMapFailure, LOCATION_REQUEST_TIMEOUT_MS);
    return () => clearTimeout(timeoutId);
  }, [active, mapReady, onMapFailure]);

  const selectedGarage = garages.find((garage) => garage.place_id === selectedPlaceId);
  const locatedGarages = garages.filter(
    (garage): garage is Garage & { lat: number; lng: number } =>
      garage.lat !== null &&
      garage.lat !== undefined &&
      garage.lng !== null &&
      garage.lng !== undefined,
  );

  return (
    <View style={styles.container}>
      <MapView
        key={`${searchCentre.lat}:${searchCentre.lng}`}
        provider={PROVIDER_GOOGLE}
        style={styles.map}
        initialRegion={{
          latitude: searchCentre.lat,
          longitude: searchCentre.lng,
          latitudeDelta: 0.12,
          longitudeDelta: 0.12,
        }}
        loadingEnabled
        onMapReady={() => setMapReady(true)}
        onPress={() => setSelectedPlaceId(null)}
      >
        {locatedGarages.map((garage) => (
          <Marker
            key={garage.place_id}
            coordinate={{ latitude: garage.lat, longitude: garage.lng }}
            title={garage.name}
            description={garage.address ?? undefined}
            onPress={() => setSelectedPlaceId(garage.place_id)}
          />
        ))}
      </MapView>

      {!mapReady && active ? (
        <View style={styles.loading} accessibilityLabel="Loading garage map">
          <ActivityIndicator color={COLORS.free} />
          <Text style={styles.loadingText}>Loading map…</Text>
        </View>
      ) : null}

      {selectedGarage ? (
        <View style={styles.selectedCard}>
          <GarageCard garage={selectedGarage} compact />
        </View>
      ) : null}

      {locatedGarages.length === 0 ? (
        <View style={styles.noMarkers}>
          <Text style={styles.noMarkersText}>No garage locations to show on the map.</Text>
        </View>
      ) : null}

      {/* Google Maps is required here so its native logo remains visible as attribution. */}
      <Text style={styles.attributionNote}>Map data provided by Google</Text>
      <Pressable
        accessibilityRole="button"
        onPress={onMapFailure}
        style={styles.fallbackButton}
      >
        <Text style={styles.fallbackText}>Use list instead</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    overflow: 'hidden',
    position: 'relative',
  },
  map: {
    ...StyleSheet.absoluteFill,
  },
  loading: {
    ...StyleSheet.absoluteFill,
    alignItems: 'center',
    backgroundColor: COLORS.bgSecondary,
    gap: SPACING.sm,
    justifyContent: 'center',
  },
  loadingText: {
    color: COLORS.textSecondary,
    fontSize: 14,
  },
  selectedCard: {
    backgroundColor: COLORS.bgPrimary,
    borderColor: '#E5E7EB',
    borderRadius: 12,
    borderWidth: 1,
    bottom: SPACING.md,
    elevation: 4,
    left: SPACING.md,
    padding: SPACING.md,
    position: 'absolute',
    right: SPACING.md,
    shadowColor: '#000000',
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.15,
    shadowRadius: 4,
  },
  noMarkers: {
    alignSelf: 'center',
    backgroundColor: COLORS.bgPrimary,
    borderRadius: 8,
    left: SPACING.md,
    padding: SPACING.sm,
    position: 'absolute',
    top: SPACING.md,
  },
  noMarkersText: {
    color: COLORS.textSecondary,
    fontSize: 13,
  },
  attributionNote: {
    alignSelf: 'flex-end',
    backgroundColor: COLORS.bgPrimary,
    color: COLORS.textSecondary,
    fontSize: 10,
    margin: SPACING.xs,
    paddingHorizontal: SPACING.xs,
    paddingVertical: 2,
    position: 'absolute',
    right: 0,
    top: 0,
  },
  fallbackButton: {
    alignSelf: 'flex-start',
    backgroundColor: COLORS.bgPrimary,
    borderRadius: 8,
    left: SPACING.md,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    position: 'absolute',
    top: SPACING.md,
  },
  fallbackText: {
    color: COLORS.free,
    fontSize: 14,
    fontWeight: '600',
  },
});
