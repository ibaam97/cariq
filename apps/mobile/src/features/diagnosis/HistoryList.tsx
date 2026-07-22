// History of past diagnoses, fed by GET /diagnoses. Tapping an item opens the
// conversation route, which refetches GET /diagnosis/{id} and renders the result.
import { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { listDiagnoses, type DiagnosisListItem } from '@/services/diagnosis';
import { formatCarLabel } from '@/types/cars';

const STATUS_LABELS: Record<DiagnosisListItem['status'], string> = {
  active: 'In progress',
  complete: 'Complete',
  closed: 'Closed',
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
}

export default function HistoryList() {
  const router = useRouter();
  const [items, setItems] = useState<DiagnosisListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      setError(null);
      listDiagnoses()
        .then((data) => {
          if (!cancelled) setItems(data);
        })
        .catch((e: unknown) => {
          if (!cancelled) setError(e instanceof Error ? e.message : 'Failed to load history');
        });
      return () => {
        cancelled = true;
      };
    }, []),
  );

  if (error) {
    return (
      <View style={styles.centered}>
        <Text style={styles.errorText}>{error}</Text>
      </View>
    );
  }

  if (items === null) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator color={COLORS.free} />
      </View>
    );
  }

  if (items.length === 0) {
    return (
      <View style={styles.centered}>
        <Text style={styles.emptyText}>No diagnoses yet.</Text>
      </View>
    );
  }

  return (
    <FlatList
      contentContainerStyle={styles.list}
      data={items}
      keyExtractor={(item) => item.id}
      renderItem={({ item }) => (
        <Pressable
          style={styles.row}
          onPress={() => router.push({ pathname: '/diagnosis/[id]', params: { id: item.id } })}
          accessibilityRole="button"
        >
          <Text style={styles.rowTitle} numberOfLines={1}>
            {item.likely_cause ?? STATUS_LABELS[item.status]}
          </Text>
          {formatCarLabel(item.car_year, item.car_make, item.car_model) && (
            <Text style={styles.rowCar}>
              {formatCarLabel(item.car_year, item.car_make, item.car_model)}
            </Text>
          )}
          <Text style={styles.rowMeta}>
            {STATUS_LABELS[item.status]} · {formatDate(item.created_at)}
          </Text>
        </Pressable>
      )}
    />
  );
}

const styles = StyleSheet.create({
  centered: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: SPACING.lg },
  errorText: { color: COLORS.danger, fontSize: 14 },
  emptyText: { color: COLORS.textSecondary, fontSize: 14 },
  list: { padding: SPACING.md, gap: SPACING.sm },
  row: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    padding: SPACING.md,
    gap: SPACING.xs,
    backgroundColor: COLORS.bgPrimary,
  },
  rowTitle: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  rowCar: { fontSize: 13, fontWeight: '500', color: COLORS.free },
  rowMeta: { fontSize: 13, color: COLORS.textSecondary },
});
