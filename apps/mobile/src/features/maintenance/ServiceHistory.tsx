import { useCallback, useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { getMaintenanceHistory, type MaintenanceEvent } from '@/services/maintenance';
import { formatDueDate, formatEventCost } from '@/features/maintenance/format';

type Props = {
  scheduleId: string;
};

export default function ServiceHistory({ scheduleId }: Props) {
  const [items, setItems] = useState<MaintenanceEvent[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      setItems(await getMaintenanceHistory(scheduleId));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load history');
    }
  }, [scheduleId]);

  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );

  if (items === null && !error) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.heading}>Service history</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}
      {items && items.length === 0 ? <Text style={styles.empty}>No service events yet.</Text> : null}

      {items?.map((event) => {
        const cost = formatEventCost(event);
        return (
          <View key={event.id} style={styles.row}>
            <Text style={styles.title}>{formatDueDate(event.completed_at, false)}</Text>
            {event.mileage_at_completion != null ? (
              <Text style={styles.meta}>{event.mileage_at_completion.toLocaleString()} miles</Text>
            ) : null}
            {event.note ? <Text style={styles.meta}>{event.note}</Text> : null}
            {cost ? <Text style={styles.meta}>{cost}</Text> : null}
          </View>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  loader: { marginTop: SPACING.lg },
  container: { padding: SPACING.lg, gap: SPACING.md },
  heading: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  error: { color: COLORS.danger },
  empty: { color: COLORS.textSecondary },
  row: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    padding: SPACING.md,
    gap: 2,
  },
  title: { fontSize: 15, fontWeight: '700', color: COLORS.textPrimary },
  meta: { fontSize: 13, color: COLORS.textSecondary },
});
