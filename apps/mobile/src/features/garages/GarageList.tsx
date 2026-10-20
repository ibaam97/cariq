import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { COLORS, GARAGE_DEFAULT_RADIUS_M, SPACING } from '@/lib/constants';
import type { components } from '@/types/api';

import GarageCard from './GarageCard';

type Garage = components['schemas']['GarageResult'];

type Props = {
  garages: Garage[];
  radiusM: number;
};

export default function GarageList({ garages, radiusM }: Props) {
  return (
    <ScrollView
      contentContainerStyle={styles.container}
      accessibilityLabel="Garage search results"
    >
      {radiusM > GARAGE_DEFAULT_RADIUS_M ? (
        <Text style={styles.widenedNotice}>Widened to 40 km — nothing closer</Text>
      ) : null}
      {garages.map((garage) => (
        <GarageCard key={garage.place_id} garage={garage} />
      ))}

      {/* Google attribution is a terms requirement for Places content, not decoration. */}
      <View style={styles.attribution} accessibilityLabel="Powered by Google">
        <Text style={styles.attributionText}>Powered by Google</Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    gap: SPACING.md,
    paddingBottom: SPACING.lg,
  },
  widenedNotice: {
    backgroundColor: COLORS.bgSecondary,
    borderRadius: 8,
    color: COLORS.textSecondary,
    fontSize: 13,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
  },
  attribution: {
    alignItems: 'flex-end',
    paddingTop: SPACING.xs,
  },
  attributionText: {
    color: COLORS.textSecondary,
    fontSize: 12,
  },
});
