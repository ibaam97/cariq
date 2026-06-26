// Diagnose tab — shows car greeting and diagnosis entry points.
// AI diagnosis flow is wired in a later feature.
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { getCar } from '@/services/cars';
import { getActiveCarId } from '@/services/auth';
import type { Car } from '@/types/cars';

const QUICK_ACTIONS = [
  { label: '🔊 Strange noise', subtitle: 'Describe what you hear' },
  { label: '💡 Warning light', subtitle: 'Identify dashboard warnings' },
  { label: '⛽ Running costs', subtitle: 'Fuel economy and spending' },
];

export default function DiagnoseScreen() {
  const router = useRouter();
  const [car, setCar] = useState<Car | null>(null);
  const [loading, setLoading] = useState(true);

  useFocusEffect(
    useCallback(() => {
      let cancelled = false;
      setLoading(true);
      getActiveCarId()
        .then((id) => (id ? getCar(id) : null))
        .then((c) => { if (!cancelled) setCar(c); })
        .catch(() => { if (!cancelled) setCar(null); })
        .finally(() => { if (!cancelled) setLoading(false); });
      return () => { cancelled = true; };
    }, []),
  );

  const greeting = car ? `Your ${car.make} ${car.model}, ${car.year}` : 'Your car';

  return (
    <ScrollView contentContainerStyle={styles.container}>
      {loading ? (
        <ActivityIndicator color={COLORS.free} style={styles.loader} />
      ) : (
        <Pressable
          onPress={() => router.push('/cars')}
          accessibilityRole="button"
          accessibilityLabel="Switch car"
        >
          <Text style={styles.greeting}>{greeting} <Text style={styles.switchCar}>Switch</Text></Text>
        </Pressable>
      )}

      <Pressable style={styles.diagnoseBtn} accessibilityRole="button">
        <Text style={styles.diagnoseBtnText}>Start a diagnosis</Text>
        <Text style={styles.diagnoseBtnSub}>Not wired yet — coming soon</Text>
      </Pressable>

      <Text style={styles.sectionLabel}>Quick actions</Text>
      <View style={styles.quickActions}>
        {QUICK_ACTIONS.map((a) => (
          <Pressable key={a.label} style={styles.quickCard} accessibilityRole="button">
            <Text style={styles.quickLabel}>{a.label}</Text>
            <Text style={styles.quickSub}>{a.subtitle}</Text>
          </Pressable>
        ))}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.lg, gap: SPACING.lg },
  loader: { marginTop: SPACING.lg },
  greeting: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  switchCar: { fontSize: 14, fontWeight: '500', color: COLORS.free },
  diagnoseBtn: {
    backgroundColor: COLORS.free,
    borderRadius: 12,
    padding: SPACING.lg,
    gap: SPACING.xs,
  },
  diagnoseBtnText: { fontSize: 18, fontWeight: '700', color: '#fff' },
  diagnoseBtnSub: { fontSize: 13, color: 'rgba(255,255,255,0.8)' },
  sectionLabel: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary, textTransform: 'uppercase', letterSpacing: 0.5 },
  quickActions: { gap: SPACING.sm },
  quickCard: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    padding: SPACING.md,
    gap: SPACING.xs,
    backgroundColor: COLORS.bgPrimary,
  },
  quickLabel: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  quickSub: { fontSize: 13, color: COLORS.textSecondary },
});
