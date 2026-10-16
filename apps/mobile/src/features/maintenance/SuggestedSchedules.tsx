import { useCallback, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { DatePickerField } from '@/components/DatePickerField';
import { COLORS, SPACING, SUGGESTED_SCHEDULE_ORDER } from '@/lib/constants';
import { getCar, type Car } from '@/services/cars';
import {
  bulkCreateCarMaintenance,
  listMaintenancePresets,
  type MaintenanceScheduleCreate,
  type ReminderPreset,
} from '@/services/maintenance';

type Props = {
  carId: string;
};

type RowState = {
  ticked: boolean;
  date: string | null;
  mileage: string;
};

function orderPresets(presets: ReminderPreset[]): ReminderPreset[] {
  // Types users know offhand come first; everything else keeps server order.
  const rank = (type: string) => {
    const index = SUGGESTED_SCHEDULE_ORDER.indexOf(type);
    return index === -1 ? SUGGESTED_SCHEDULE_ORDER.length : index;
  };
  return [...presets].sort((a, b) => rank(a.type) - rank(b.type));
}

function toPayload(preset: ReminderPreset, row: RowState): MaintenanceScheduleCreate {
  if (!row.date) return { type: preset.type };
  if (preset.roll_policy === 'from_due_date') {
    return { type: preset.type, known_next_due_date: row.date };
  }
  return {
    type: preset.type,
    last_completed_at: row.date,
    last_completed_mileage: row.mileage ? Number(row.mileage) : null,
  };
}

export default function SuggestedSchedules({ carId }: Props) {
  const router = useRouter();
  const [car, setCar] = useState<Car | null>(null);
  const [presets, setPresets] = useState<ReminderPreset[] | null>(null);
  const [rows, setRows] = useState<Record<string, RowState>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [skipped, setSkipped] = useState<string[]>([]);

  useFocusEffect(
    useCallback(() => {
      void (async () => {
        try {
          setError(null);
          try {
            const loadedCar = await getCar(carId);
            setCar(loadedCar);
          } catch {
            // Best effort car fetch
          }
          const loaded = await listMaintenancePresets();
          setPresets(orderPresets(loaded));
          setRows(
            Object.fromEntries(
              // Suggested-ness is server-owned; the client only reflects it.
              loaded.map((preset) => [preset.type, { ticked: preset.suggested, date: null, mileage: '' }]),
            ),
          );
        } catch (e) {
          setError(e instanceof Error ? e.message : 'Failed to load suggestions');
        }
      })();
    }, [carId]),
  );

  const goToSchedules = useCallback(() => {
    router.replace({ pathname: '/maintenance/car/[carId]', params: { carId } });
  }, [carId, router]);

  const tickedCount = useMemo(
    () => Object.values(rows).filter((row) => row.ticked).length,
    [rows],
  );

  const toggle = useCallback((type: string) => {
    setRows((current) => ({
      ...current,
      [type]: { ...current[type], ticked: !current[type].ticked },
    }));
  }, []);

  const handleSetTodayAndMileage = useCallback((type: string) => {
    const todayStr = new Date().toISOString().split('T')[0];
    setRows((current) => ({
      ...current,
      [type]: {
        ...current[type],
        ticked: true,
        date: todayStr,
        mileage: car?.mileage ? String(car.mileage) : current[type]?.mileage ?? '',
      },
    }));
  }, [car]);

  const submit = useCallback(async () => {
    if (!presets || busy) return;
    const payload = presets
      .filter((preset) => rows[preset.type]?.ticked)
      .map((preset) => toPayload(preset, rows[preset.type]));

    if (payload.length === 0) {
      goToSchedules();
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const result = await bulkCreateCarMaintenance(carId, payload);
      if (result.skipped.length > 0) {
        const labels = result.skipped.map(
          (type) => presets.find((preset) => preset.type === type)?.label ?? type,
        );
        setSkipped(labels);
        return;
      }
      goToSchedules();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create reminders');
    } finally {
      setBusy(false);
    }
  }, [busy, carId, goToSchedules, presets, rows]);

  if (presets === null && !error) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <Text style={styles.heading}>Set up your reminders</Text>
      <Text style={styles.sub}>We&apos;ve ticked the usual ones. You can add dates later.</Text>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {skipped.length > 0 ? (
        <View style={styles.notice}>
          <Text style={styles.noticeText}>{skipped.join(', ')} was already tracked.</Text>
          <Pressable onPress={goToSchedules} accessibilityRole="button">
            <Text style={styles.noticeLink}>View schedules</Text>
          </Pressable>
        </View>
      ) : null}

      {(presets ?? []).map((preset) => {
        const row = rows[preset.type];
        if (!row) return null;
        const asksForDueDate = preset.roll_policy === 'from_due_date';
        return (
          <View key={preset.type} style={[styles.row, row.ticked && styles.rowTicked]}>
            <Pressable
              onPress={() => toggle(preset.type)}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: row.ticked }}
              style={styles.rowHeader}
            >
              <View style={[styles.checkbox, row.ticked && styles.checkboxOn]}>
                {row.ticked ? <Text style={styles.checkboxMark}>✓</Text> : null}
              </View>
              <Text style={styles.rowTitle}>{preset.label}</Text>
            </Pressable>

            {row.ticked ? (
              <View style={styles.rowBody}>
                <Text style={styles.prompt}>
                  {asksForDueDate ? 'When is it next due?' : 'When did you last do it?'}
                </Text>
                <DatePickerField
                  label="Optional"
                  value={row.date}
                  onChange={(value) =>
                    setRows((current) => ({ ...current, [preset.type]: { ...current[preset.type], date: value } }))
                  }
                  maximumDate={asksForDueDate ? undefined : new Date()}
                />
                <Pressable
                  style={styles.shortcutBtn}
                  onPress={() => handleSetTodayAndMileage(preset.type)}
                  accessibilityRole="button"
                >
                  <Text style={styles.shortcutText}>
                    {asksForDueDate
                      ? '⚡ Set date to today'
                      : car?.mileage
                      ? `⚡ Today at ${car.mileage.toLocaleString()} mi`
                      : '⚡ Set date to today'}
                  </Text>
                </Pressable>
                {!asksForDueDate ? (
                  <View>
                    <Text style={styles.label}>Mileage (optional)</Text>
                    <TextInput
                      value={row.mileage}
                      onChangeText={(value) =>
                        setRows((current) => ({
                          ...current,
                          [preset.type]: { ...current[preset.type], mileage: value },
                        }))
                      }
                      keyboardType="number-pad"
                      style={styles.input}
                    />
                  </View>
                ) : null}
              </View>
            ) : null}
          </View>
        );
      })}

      <Pressable style={styles.cta} onPress={() => void submit()} disabled={busy} accessibilityRole="button">
        <Text style={styles.ctaText}>
          {busy ? 'Saving…' : tickedCount > 0 ? `Track ${tickedCount} reminders` : 'Continue'}
        </Text>
      </Pressable>

      <Pressable onPress={goToSchedules} accessibilityRole="button">
        <Text style={styles.skip}>Skip for now</Text>
      </Pressable>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  loader: { marginTop: SPACING.lg },
  container: { padding: SPACING.lg, gap: SPACING.md, paddingBottom: SPACING.xl },
  heading: { fontSize: 24, fontWeight: '700', color: COLORS.textPrimary },
  sub: { fontSize: 15, color: COLORS.textSecondary, marginTop: -SPACING.sm },
  error: { color: COLORS.danger },
  notice: {
    borderWidth: 1,
    borderColor: COLORS.free,
    backgroundColor: '#F0FDFA',
    borderRadius: 10,
    padding: SPACING.md,
    gap: SPACING.xs,
  },
  noticeText: { color: COLORS.textPrimary },
  noticeLink: { color: COLORS.free, fontWeight: '600' },
  row: { borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 12, padding: SPACING.md, gap: SPACING.sm },
  rowTicked: { borderColor: COLORS.free },
  rowHeader: { flexDirection: 'row', alignItems: 'center', gap: SPACING.sm },
  checkbox: {
    width: 22,
    height: 22,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: '#D1D5DB',
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxOn: { borderColor: COLORS.free, backgroundColor: COLORS.free },
  checkboxMark: { color: '#fff', fontSize: 14, fontWeight: '700' },
  rowTitle: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  rowBody: { gap: SPACING.sm },
  prompt: { fontSize: 14, fontWeight: '600', color: COLORS.textPrimary },
  shortcutBtn: {
    alignSelf: 'flex-start',
    backgroundColor: '#F3F4F6',
    borderWidth: 1,
    borderColor: '#D1D5DB',
    paddingHorizontal: SPACING.sm,
    paddingVertical: 4,
    borderRadius: 6,
  },
  shortcutText: { fontSize: 12, fontWeight: '600', color: COLORS.free },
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
  cta: { backgroundColor: COLORS.free, borderRadius: 10, paddingVertical: 14, alignItems: 'center' },
  ctaText: { color: '#fff', fontWeight: '700', fontSize: 16 },
  skip: { textAlign: 'center', color: COLORS.textSecondary, fontWeight: '600' },
});
