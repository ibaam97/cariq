import { useCallback, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { DatePickerField } from '@/components/DatePickerField';
import { COLORS, SPACING } from '@/lib/constants';
import { ApiError } from '@/services/api';
import { getCar, type Car } from '@/services/cars';
import {
  createCarMaintenance,
  listCarMaintenance,
  listMaintenancePresets,
  updateMaintenanceSchedule,
  type MaintenanceSchedule,
  type ReminderPreset,
} from '@/services/maintenance';

type Props = {
  carId: string;
  scheduleId?: string;
};

export default function AddReminder({ carId, scheduleId }: Props) {
  const router = useRouter();
  const [car, setCar] = useState<Car | null>(null);
  const [presets, setPresets] = useState<ReminderPreset[] | null>(null);
  const [selected, setSelected] = useState<ReminderPreset | null>(null);
  const [knownNextDueDate, setKnownNextDueDate] = useState<string | null>(null);
  const [lastCompletedAt, setLastCompletedAt] = useState<string | null>(null);
  const [lastCompletedMileage, setLastCompletedMileage] = useState('');
  const [intervalMonths, setIntervalMonths] = useState('');
  const [intervalMiles, setIntervalMiles] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isEditing = scheduleId != null;

  const hydrate = useCallback(async () => {
    try {
      const carData = await getCar(carId);
      setCar(carData);
    } catch {
      // Best effort car load for mileage shortcut
    }

    const nextPresets = await listMaintenancePresets();
    setPresets(nextPresets);

    if (!scheduleId) return;
    const existing = await listCarMaintenance(carId);
    const found = existing.find((row) => row.id === scheduleId) ?? null;
    if (!found) return;

    const preset = nextPresets.find((candidate) => candidate.type === found.type) ?? null;
    setSelected(preset);
    setIntervalMonths(found.interval_months != null ? String(found.interval_months) : '');
    setIntervalMiles(found.interval_miles != null ? String(found.interval_miles) : '');
    setKnownNextDueDate(found.next_due_date);
    setNote(found.note ?? '');
  }, [carId, scheduleId]);

  useFocusEffect(
    useCallback(() => {
      void (async () => {
        try {
          setError(null);
          await hydrate();
        } catch (e) {
          setError(e instanceof Error ? e.message : 'Failed to load presets');
        }
      })();
    }, [hydrate]),
  );

  const promptLabel = useMemo(() => {
    if (!selected) return null;
    return selected.roll_policy === 'from_due_date'
      ? 'When is it next due?'
      : 'When did you last do it?';
  }, [selected]);

  const submit = useCallback(async () => {
    if (!selected || busy) return;
    setBusy(true);
    setError(null);
    try {
      let savedScheduleId = scheduleId;
      if (isEditing && scheduleId) {
        const updated = await updateMaintenanceSchedule(scheduleId, {
          interval_months: intervalMonths ? Number(intervalMonths) : null,
          interval_miles: intervalMiles ? Number(intervalMiles) : null,
          next_due_date: selected.roll_policy === 'from_due_date' ? knownNextDueDate : undefined,
          note: note || null,
        });
        savedScheduleId = updated.id;
      } else if (selected.roll_policy === 'from_due_date') {
        if (!knownNextDueDate) {
          setError('Please provide the next due date.');
          return;
        }
        const created = await createCarMaintenance(carId, {
          type: selected.type,
          interval_months: intervalMonths ? Number(intervalMonths) : selected.interval_months,
          interval_miles: intervalMiles ? Number(intervalMiles) : selected.interval_miles,
          known_next_due_date: knownNextDueDate,
          note: note || null,
        });
        savedScheduleId = created.id;
      } else {
        if (!lastCompletedAt) {
          setError('Please provide the last completed date.');
          return;
        }
        const created = await createCarMaintenance(carId, {
          type: selected.type,
          interval_months: intervalMonths ? Number(intervalMonths) : selected.interval_months,
          interval_miles: intervalMiles ? Number(intervalMiles) : selected.interval_miles,
          last_completed_at: lastCompletedAt,
          last_completed_mileage: lastCompletedMileage ? Number(lastCompletedMileage) : null,
          note: note || null,
        });
        savedScheduleId = created.id;
      }

      router.replace({ pathname: '/maintenance/car/[carId]', params: { carId, scheduleId: savedScheduleId } });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setError('You already have an active reminder of this type for this car.');
      } else {
        setError(e instanceof Error ? e.message : 'Failed to save reminder');
      }
    } finally {
      setBusy(false);
    }
  }, [
    busy,
    carId,
    intervalMiles,
    intervalMonths,
    isEditing,
    knownNextDueDate,
    lastCompletedAt,
    lastCompletedMileage,
    note,
    router,
    scheduleId,
    selected,
  ]);

  if (presets === null) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.heading}>{isEditing ? 'Edit reminder' : 'Add reminder'}</Text>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {!isEditing ? (
        <View style={styles.presetWrap}>
          {presets.map((preset) => {
            const active = selected?.type === preset.type;
            return (
              <Pressable
                key={preset.type}
                style={[styles.preset, active && styles.presetActive]}
                onPress={() => {
                  setSelected(preset);
                  setIntervalMonths(preset.interval_months != null ? String(preset.interval_months) : '');
                  setIntervalMiles(preset.interval_miles != null ? String(preset.interval_miles) : '');
                }}
              >
                <Text style={styles.presetTitle}>{preset.label}</Text>
              </Pressable>
            );
          })}
        </View>
      ) : null}

      {selected ? (
        <View style={styles.form}>
          <Text style={styles.prompt}>{promptLabel}</Text>

          {selected.roll_policy === 'from_due_date' ? (
            <View style={styles.dateFieldWrap}>
              <DatePickerField
                label="Next due date"
                value={knownNextDueDate}
                onChange={setKnownNextDueDate}
              />
              <Pressable
                style={styles.shortcutBtn}
                onPress={() => setKnownNextDueDate(new Date().toISOString().split('T')[0])}
                accessibilityRole="button"
              >
                <Text style={styles.shortcutText}>⚡ Set date to today</Text>
              </Pressable>
            </View>
          ) : (
            <>
              <View style={styles.dateFieldWrap}>
                <DatePickerField
                  label="Last completed date"
                  value={lastCompletedAt}
                  onChange={setLastCompletedAt}
                  maximumDate={new Date()}
                />
                <View style={styles.shortcutRow}>
                  <Pressable
                    style={styles.shortcutBtn}
                    onPress={() => setLastCompletedAt(new Date().toISOString().split('T')[0])}
                    accessibilityRole="button"
                  >
                    <Text style={styles.shortcutText}>⚡ Set date to today</Text>
                  </Pressable>
                  {car?.mileage ? (
                    <Pressable
                      style={styles.shortcutBtn}
                      onPress={() => {
                        setLastCompletedAt(new Date().toISOString().split('T')[0]);
                        setLastCompletedMileage(String(car.mileage));
                      }}
                      accessibilityRole="button"
                    >
                      <Text style={styles.shortcutText}>
                        ⚡ Today at {car.mileage.toLocaleString()} mi
                      </Text>
                    </Pressable>
                  ) : null}
                </View>
              </View>

              <View>
                <View style={styles.labelRow}>
                  <Text style={styles.label}>Mileage at completion (optional)</Text>
                  {car?.mileage ? (
                    <Pressable
                      onPress={() => setLastCompletedMileage(String(car.mileage))}
                      accessibilityRole="button"
                    >
                      <Text style={styles.inlineShortcutText}>
                        Use current ({car.mileage.toLocaleString()} mi)
                      </Text>
                    </Pressable>
                  ) : null}
                </View>
                <TextInput
                  value={lastCompletedMileage}
                  onChangeText={setLastCompletedMileage}
                  keyboardType="number-pad"
                  style={styles.input}
                />
              </View>
            </>
          )}

          <View>
            <Text style={styles.label}>Interval months</Text>
            <TextInput
              value={intervalMonths}
              onChangeText={setIntervalMonths}
              keyboardType="number-pad"
              style={styles.input}
            />
          </View>

          <View>
            <Text style={styles.label}>Interval miles</Text>
            <TextInput
              value={intervalMiles}
              onChangeText={setIntervalMiles}
              keyboardType="number-pad"
              style={styles.input}
            />
          </View>

          <View>
            <Text style={styles.label}>Note (optional)</Text>
            <TextInput value={note} onChangeText={setNote} style={styles.input} />
          </View>

          <Pressable style={styles.cta} onPress={() => void submit()} disabled={busy} accessibilityRole="button">
            <Text style={styles.ctaText}>{busy ? 'Saving…' : 'Save reminder'}</Text>
          </Pressable>
        </View>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  loader: { marginTop: SPACING.lg },
  container: { padding: SPACING.lg, gap: SPACING.md },
  heading: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  error: { color: COLORS.danger },
  presetWrap: { gap: SPACING.sm },
  preset: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    padding: SPACING.md,
  },
  presetActive: { borderColor: COLORS.free, backgroundColor: '#F0FDFA' },
  presetTitle: { fontSize: 15, fontWeight: '600', color: COLORS.textPrimary },
  form: { gap: SPACING.md },
  prompt: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  dateFieldWrap: { gap: SPACING.xs },
  shortcutRow: { flexDirection: 'row', flexWrap: 'wrap', gap: SPACING.xs, marginTop: SPACING.xs },
  shortcutBtn: {
    alignSelf: 'flex-start',
    backgroundColor: '#F3F4F6',
    borderWidth: 1,
    borderColor: '#D1D5DB',
    paddingHorizontal: SPACING.sm,
    paddingVertical: 4,
    borderRadius: 6,
    marginTop: SPACING.xs,
  },
  shortcutText: { fontSize: 12, fontWeight: '600', color: COLORS.free },
  labelRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  inlineShortcutText: { fontSize: 12, fontWeight: '600', color: COLORS.free },
  label: { fontSize: 13, fontWeight: '600', color: COLORS.textSecondary },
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
});
