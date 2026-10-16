import { useCallback, useMemo, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { DatePickerField } from '@/components/DatePickerField';
import { COLORS, SPACING } from '@/lib/constants';
import {
  dismissMaintenanceSchedule,
  listCarMaintenance,
  listMaintenancePresets,
  updateMaintenanceSchedule,
  type MaintenanceSchedule,
} from '@/services/maintenance';
import { formatDueDate, formatOverdue } from '@/features/maintenance/format';

type Props = {
  carId: string;
  highlightedScheduleId?: string;
};

function typeLabelsFromPresets(
  schedules: MaintenanceSchedule[],
  labels: Record<string, string>,
): Array<MaintenanceSchedule & { displayLabel: string }> {
  return schedules.map((schedule) => ({
    ...schedule,
    displayLabel: labels[schedule.type] ?? schedule.type.replace('_', ' '),
  }));
}

export default function CarSchedules({ carId, highlightedScheduleId }: Props) {
  const router = useRouter();
  const [schedules, setSchedules] = useState<MaintenanceSchedule[] | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const [rows, presets] = await Promise.all([listCarMaintenance(carId), listMaintenancePresets()]);
      setSchedules(rows);
      setLabels(
        Object.fromEntries(
          presets.map((preset) => [preset.type, preset.label]),
        ),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load schedules');
    }
  }, [carId]);

  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );

  const allRows = useMemo(() => typeLabelsFromPresets(schedules ?? [], labels), [labels, schedules]);
  const undatedRows = useMemo(() => allRows.filter((row) => row.status === 'needs_date'), [allRows]);
  const rows = useMemo(() => allRows.filter((row) => row.status !== 'needs_date'), [allRows]);

  const setDueDate = useCallback(
    async (scheduleId: string, isoDate: string | null) => {
      if (!isoDate) return;
      await updateMaintenanceSchedule(scheduleId, { next_due_date: isoDate });
      await refresh();
    },
    [refresh],
  );

  const onDismiss = useCallback(
    (scheduleId: string) => {
      Alert.alert('Dismiss reminder?', 'You can re-add it later.', [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Dismiss',
          style: 'destructive',
          onPress: () => {
            void (async () => {
              await dismissMaintenanceSchedule(scheduleId);
              await refresh();
            })();
          },
        },
      ]);
    },
    [refresh],
  );

  if (schedules === null && !error) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <View style={styles.headerRow}>
        <Text style={styles.heading}>Schedules</Text>
        <Pressable
          onPress={() =>
            router.push({
              pathname: '/maintenance/add',
              params: { carId },
            })
          }
          accessibilityRole="button"
        >
          <Text style={styles.addLink}>Add reminder</Text>
        </Pressable>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {allRows.length === 0 ? (
        <View style={styles.emptyWrap}>
          <Text style={styles.empty}>No schedules yet.</Text>
          <Pressable
            onPress={() => router.push({ pathname: '/maintenance/suggested', params: { carId } })}
            accessibilityRole="button"
          >
            <Text style={styles.addLink}>Set up your reminders</Text>
          </Pressable>
        </View>
      ) : null}

      {undatedRows.length > 0 ? (
        <View style={styles.group}>
          <Text style={styles.groupTitle}>Add a date</Text>
          <Text style={styles.groupSub}>These are tracked but won&apos;t remind you until you set a date.</Text>
          {undatedRows.map((schedule) => (
            <View key={schedule.id} style={styles.undatedRow}>
              <Text style={styles.rowTitle}>{schedule.displayLabel}</Text>
              <DatePickerField
                label="Next due date"
                value={null}
                placeholder="Add a date"
                onChange={(value) => void setDueDate(schedule.id, value)}
              />
            </View>
          ))}
        </View>
      ) : null}

      {rows.map((schedule) => {
        const highlighted = highlightedScheduleId === schedule.id;
        return (
          <View
            key={schedule.id}
            style={[styles.row, schedule.is_overdue && styles.rowOverdue, highlighted && styles.rowHighlighted]}
          >
            <Text style={styles.rowTitle}>{schedule.displayLabel}</Text>
            {schedule.next_due_date ? (
              <Text style={styles.rowMeta}>
                {formatDueDate(schedule.next_due_date, schedule.is_estimated)}
                {schedule.is_estimated ? ' · estimated from your mileage' : ''}
              </Text>
            ) : null}
            {schedule.next_due_mileage != null ? (
              <Text style={styles.rowMeta}>or at {schedule.next_due_mileage.toLocaleString()} miles</Text>
            ) : null}
            {schedule.is_overdue && schedule.days_until_due != null ? (
              <Text style={styles.overdueText}>{formatOverdue(Math.abs(schedule.days_until_due))}</Text>
            ) : null}
            {schedule.is_estimated ? (
              <Pressable onPress={() => router.push('/car/mileage')} accessibilityRole="button">
                <Text style={styles.nudge}>Update mileage</Text>
              </Pressable>
            ) : null}

            <View style={styles.actions}>
              <Pressable
                onPress={() =>
                  router.push({
                    pathname: '/maintenance/complete/[scheduleId]',
                    params: { scheduleId: schedule.id, carId },
                  })
                }
                accessibilityRole="button"
              >
                <Text style={styles.action}>Mark done</Text>
              </Pressable>
              <Pressable
                onPress={() =>
                  router.push({
                    pathname: '/maintenance/add',
                    params: { carId, scheduleId: schedule.id },
                  })
                }
                accessibilityRole="button"
              >
                <Text style={styles.action}>Edit</Text>
              </Pressable>
              <Pressable onPress={() => onDismiss(schedule.id)} accessibilityRole="button">
                <Text style={styles.actionDanger}>Dismiss</Text>
              </Pressable>
            </View>

            <Pressable
              onPress={() =>
                router.push({
                  pathname: '/maintenance/history/[scheduleId]',
                  params: { scheduleId: schedule.id },
                })
              }
              accessibilityRole="button"
            >
              <Text style={styles.historyLink}>Service history</Text>
            </Pressable>
          </View>
        );
      })}

      <Pressable
        style={styles.doneBtn}
        onPress={() => {
          if (router.canGoBack()) {
            router.back();
          } else {
            router.replace('/(tabs)/maintenance');
          }
        }}
        accessibilityRole="button"
      >
        <Text style={styles.doneBtnText}>Done</Text>
      </Pressable>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.lg, gap: SPACING.md },
  loader: { marginTop: SPACING.lg },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  addLink: { color: COLORS.free, fontWeight: '600' },
  error: { color: COLORS.danger },
  emptyWrap: { gap: SPACING.xs },
  empty: { color: COLORS.textSecondary },
  group: {
    borderWidth: 1,
    borderColor: COLORS.free,
    backgroundColor: '#F0FDFA',
    borderRadius: 12,
    padding: SPACING.md,
    gap: SPACING.sm,
  },
  groupTitle: { fontSize: 16, fontWeight: '700', color: COLORS.textPrimary },
  groupSub: { fontSize: 13, color: COLORS.textSecondary },
  undatedRow: { gap: SPACING.xs },
  row: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 12,
    padding: SPACING.md,
    gap: 4,
    backgroundColor: COLORS.bgPrimary,
  },
  rowHighlighted: { borderColor: COLORS.free },
  rowOverdue: { borderColor: '#FCA5A5', backgroundColor: '#FEF2F2' },
  rowTitle: { fontSize: 16, fontWeight: '700', color: COLORS.textPrimary, textTransform: 'capitalize' },
  rowMeta: { fontSize: 13, color: COLORS.textSecondary },
  overdueText: { color: COLORS.danger, fontWeight: '600', fontSize: 13 },
  nudge: { color: COLORS.free, fontSize: 13, fontWeight: '600' },
  actions: { flexDirection: 'row', gap: SPACING.md, marginTop: SPACING.xs },
  action: { color: COLORS.free, fontWeight: '600' },
  actionDanger: { color: COLORS.danger, fontWeight: '600' },
  historyLink: { marginTop: SPACING.sm, color: COLORS.textSecondary, textDecorationLine: 'underline' },
  doneBtn: {
    backgroundColor: COLORS.free,
    borderRadius: 10,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: SPACING.md,
  },
  doneBtnText: {
    color: '#FFFFFF',
    fontWeight: '700',
    fontSize: 16,
  },
});
