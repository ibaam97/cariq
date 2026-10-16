import { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { DatePickerField } from '@/components/DatePickerField';
import { COLORS, SPACING } from '@/lib/constants';
import { getCar, type Car } from '@/services/cars';
import { completeMaintenanceSchedule } from '@/services/maintenance';
import { formatDueDate } from '@/features/maintenance/format';

type Props = {
  scheduleId: string;
  carId: string;
};

export default function CompleteSheet({ scheduleId, carId }: Props) {
  const router = useRouter();
  const [car, setCar] = useState<Car | null>(null);
  const [completedAt, setCompletedAt] = useState<string | null>(new Date().toISOString().slice(0, 10));
  const [mileage, setMileage] = useState('');
  const [note, setNote] = useState('');
  const [costPence, setCostPence] = useState('');
  const [currency, setCurrency] = useState('GBP');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [nextDueMessage, setNextDueMessage] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      void (async () => {
        try {
          const carData = await getCar(carId);
          setCar(carData);
        } catch {
          // Best effort car fetch
        }
      })();
    }, [carId]),
  );

  const submit = useCallback(async () => {
    if (!completedAt || busy) return;
    setBusy(true);
    setError(null);
    try {
      const schedule = await completeMaintenanceSchedule(scheduleId, {
        completed_at: completedAt,
        mileage_at_completion: mileage ? Number(mileage) : null,
        note: note || null,
        cost_pence: costPence ? Number(costPence) : null,
        currency: currency || null,
      });

      setNextDueMessage(
        schedule.next_due_date
          ? `Next due ${formatDueDate(schedule.next_due_date, schedule.is_estimated)}`
          : 'Saved. Add a date to get reminders.',
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to mark complete');
    } finally {
      setBusy(false);
    }
  }, [busy, carId, completedAt, costPence, currency, mileage, note, router, scheduleId]);

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.heading}>Mark done</Text>

      {error ? <Text style={styles.error}>{error}</Text> : null}
      {nextDueMessage ? <Text style={styles.success}>{nextDueMessage}</Text> : null}
      {nextDueMessage ? (
        <Pressable
          style={styles.secondaryBtn}
          onPress={() =>
            router.replace({ pathname: '/maintenance/car/[carId]', params: { carId, scheduleId } })
          }
          accessibilityRole="button"
        >
          <Text style={styles.secondaryBtnText}>Back to schedules</Text>
        </Pressable>
      ) : null}

      <DatePickerField
        label="Completed date"
        value={completedAt}
        onChange={setCompletedAt}
        maximumDate={new Date()}
      />

      <View>
        <View style={styles.labelRow}>
          <Text style={styles.label}>Mileage at completion (optional)</Text>
          {car?.mileage ? (
            <Pressable
              onPress={() => setMileage(String(car.mileage))}
              accessibilityRole="button"
            >
              <Text style={styles.shortcutText}>
                Use current ({car.mileage.toLocaleString()} mi)
              </Text>
            </Pressable>
          ) : null}
        </View>
        <TextInput value={mileage} onChangeText={setMileage} keyboardType="number-pad" style={styles.input} />
      </View>

      <View>
        <Text style={styles.label}>Note (optional)</Text>
        <TextInput value={note} onChangeText={setNote} style={styles.input} />
      </View>

      <View>
        <Text style={styles.label}>Cost in minor units (optional)</Text>
        <TextInput value={costPence} onChangeText={setCostPence} keyboardType="number-pad" style={styles.input} />
      </View>

      <View>
        <Text style={styles.label}>Currency</Text>
        <TextInput value={currency} onChangeText={setCurrency} style={styles.input} autoCapitalize="characters" maxLength={3} />
      </View>

      <Pressable style={styles.cta} onPress={() => void submit()} disabled={busy} accessibilityRole="button">
        <Text style={styles.ctaText}>{busy ? 'Saving…' : 'Save completion'}</Text>
      </Pressable>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.lg, gap: SPACING.md },
  heading: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  error: { color: COLORS.danger },
  success: { color: COLORS.success, fontWeight: '600' },
  labelRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  label: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
  shortcutText: { fontSize: 12, fontWeight: '600', color: COLORS.free },
  input: {
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 8,
    minHeight: 44,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    color: COLORS.textPrimary,
  },
  cta: {
    backgroundColor: COLORS.free,
    borderRadius: 10,
    paddingVertical: 14,
    alignItems: 'center',
  },
  ctaText: { color: '#fff', fontWeight: '700', fontSize: 16 },
  secondaryBtn: {
    borderWidth: 1,
    borderColor: COLORS.free,
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: 'center',
  },
  secondaryBtnText: { color: COLORS.free, fontWeight: '700' },
});
