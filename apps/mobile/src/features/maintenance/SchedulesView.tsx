import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { getActiveCarId } from '@/services/auth';
import CarSchedules from '@/features/maintenance/CarSchedules';

type Props = {
  highlightedScheduleId?: string;
};

export default function SchedulesView({ highlightedScheduleId }: Props) {
  const router = useRouter();
  const [activeCarId, setActiveCarId] = useState<string | null | undefined>(undefined);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      void (async () => {
        const next = await getActiveCarId();
        if (!cancelled) setActiveCarId(next);
      })();
      return () => {
        cancelled = true;
      };
    }, []),
  );

  if (activeCarId === undefined) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  if (!activeCarId) {
    return (
      <View style={styles.emptyWrap}>
        <Text style={styles.emptyTitle}>No active car selected</Text>
        <Pressable onPress={() => router.push('/cars')} accessibilityRole="button">
          <Text style={styles.link}>Choose a car</Text>
        </Pressable>
      </View>
    );
  }

  return <CarSchedules carId={activeCarId} highlightedScheduleId={highlightedScheduleId} />;
}

const styles = StyleSheet.create({
  loader: { marginTop: SPACING.lg },
  emptyWrap: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: SPACING.sm },
  emptyTitle: { color: COLORS.textPrimary, fontWeight: '600', fontSize: 16 },
  link: { color: COLORS.free, fontWeight: '600' },
});
