import { useState } from 'react';
import {
  Linking,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { COLORS, METRES_PER_KILOMETRE, SPACING } from '@/lib/constants';
import type { components } from '@/types/api';

type Garage = components['schemas']['GarageResult'];

type Props = {
  garage: Garage;
  compact?: boolean;
};

function formatDistance(distanceM: number | null | undefined): string | null {
  if (distanceM === null || distanceM === undefined) return null;
  if (distanceM < METRES_PER_KILOMETRE) return `${Math.round(distanceM)} m`;
  return `${(distanceM / METRES_PER_KILOMETRE).toFixed(1)} km`;
}

function directionsUrl(garage: Garage): string | null {
  if (
    garage.lat === null ||
    garage.lat === undefined ||
    garage.lng === null ||
    garage.lng === undefined
  ) {
    return null;
  }
  const coordinates = `${garage.lat},${garage.lng}`;
  if (Platform.OS === 'ios') return `maps://?daddr=${coordinates}`;
  if (Platform.OS === 'android') return `geo:${coordinates}?q=${coordinates}`;
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(coordinates)}`;
}

export default function GarageCard({ garage, compact = false }: Props) {
  const [actionError, setActionError] = useState(false);
  const distance = formatDistance(garage.distance_m);
  const phone = garage.phone?.replace(/[^\d+]/g, '');
  const directions = directionsUrl(garage);
  const website = garage.website;

  const openExternalUrl = async (url: string) => {
    setActionError(false);
    try {
      await Linking.openURL(url);
    } catch {
      setActionError(true);
    }
  };

  return (
    <View style={[styles.row, compact && styles.compactRow]} accessibilityRole="summary">
      <View style={styles.titleRow}>
        <Text style={styles.name}>{garage.name}</Text>
        {distance ? <Text style={styles.distance}>{distance}</Text> : null}
      </View>

      {garage.rating !== null && garage.rating !== undefined ? (
        <Text style={styles.rating}>
          ★ {garage.rating.toFixed(1)}
          {garage.rating_count !== null && garage.rating_count !== undefined
            ? ` (${garage.rating_count})`
            : ''}
        </Text>
      ) : null}

      {garage.open_now !== null && garage.open_now !== undefined ? (
        <Text style={[styles.openBadge, !garage.open_now && styles.closedBadge]}>
          {garage.open_now ? 'Open now' : 'Closed'}
        </Text>
      ) : null}

      {garage.address ? <Text style={styles.address}>{garage.address}</Text> : null}

      {actionError ? (
        <Text accessibilityRole="alert" style={styles.actionError}>
          Could not open that app or website.
        </Text>
      ) : null}

      <View style={styles.actions}>
        {phone ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Call ${garage.name}`}
            onPress={() => void openExternalUrl(`tel:${phone}`)}
            style={styles.action}
          >
            <Text style={styles.actionText}>Call</Text>
          </Pressable>
        ) : null}
        {website ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Website for ${garage.name}`}
            onPress={() => void openExternalUrl(website)}
            style={styles.action}
          >
            <Text style={styles.actionText}>Website</Text>
          </Pressable>
        ) : null}
        {directions ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Directions to ${garage.name}`}
            onPress={() => void openExternalUrl(directions)}
            style={styles.action}
          >
            <Text style={styles.actionText}>Directions</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    backgroundColor: COLORS.bgPrimary,
    borderColor: '#E5E7EB',
    borderRadius: 12,
    borderWidth: 1,
    gap: SPACING.xs,
    padding: SPACING.md,
  },
  compactRow: {
    borderWidth: 0,
    padding: 0,
  },
  titleRow: {
    alignItems: 'flex-start',
    flexDirection: 'row',
    gap: SPACING.sm,
    justifyContent: 'space-between',
  },
  name: {
    color: COLORS.textPrimary,
    flex: 1,
    fontSize: 17,
    fontWeight: '700',
  },
  distance: {
    color: COLORS.textSecondary,
    fontSize: 14,
  },
  rating: {
    color: COLORS.textPrimary,
    fontSize: 14,
    fontWeight: '600',
  },
  openBadge: {
    alignSelf: 'flex-start',
    backgroundColor: '#DCFCE7',
    borderRadius: 6,
    color: COLORS.success,
    fontSize: 12,
    fontWeight: '600',
    overflow: 'hidden',
    paddingHorizontal: SPACING.sm,
    paddingVertical: SPACING.xs,
  },
  closedBadge: {
    backgroundColor: COLORS.bgSecondary,
    color: COLORS.textSecondary,
  },
  address: {
    color: COLORS.textSecondary,
    fontSize: 14,
    lineHeight: 20,
  },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: SPACING.sm,
    marginTop: SPACING.xs,
  },
  action: {
    borderColor: COLORS.free,
    borderRadius: 8,
    borderWidth: 1,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
  },
  actionText: {
    color: COLORS.free,
    fontSize: 14,
    fontWeight: '600',
  },
  actionError: {
    color: COLORS.danger,
    fontSize: 13,
  },
});
