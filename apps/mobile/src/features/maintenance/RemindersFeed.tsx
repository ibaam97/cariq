import { useCallback, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { getActiveCarId } from '@/services/auth';
import {
  getReminders,
  markAllRemindersRead,
  markReminderRead,
  type ReminderFeed,
  type ReminderFeedItem,
} from '@/services/maintenance';
import { formatDueDate, formatOverdue } from '@/features/maintenance/format';

function group(items: ReminderFeedItem[]): { overdue: ReminderFeedItem[]; due: ReminderFeedItem[] } {
  return {
    overdue: items.filter((item) => item.kind === 'overdue'),
    due: items.filter((item) => item.kind === 'due'),
  };
}

type Props = {
  onUnreadCountChange?: (count: number) => void;
};

export default function RemindersFeed({ onUnreadCountChange }: Props) {
  const router = useRouter();
  const [feed, setFeed] = useState<ReminderFeed | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const next = await getReminders();
      setFeed(next);
      onUnreadCountChange?.(next.unread_count);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load reminders');
    }
  }, [onUnreadCountChange]);

  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );

  const sections = useMemo(() => group(feed?.items ?? []), [feed?.items]);

  const onOpenRow = useCallback(
    async (item: ReminderFeedItem) => {
      if (busy) return;
      setBusy(true);
      try {
        await markReminderRead(item.id);
        await refresh();
        router.push({
          pathname: '/maintenance/car/[carId]',
          params: { carId: item.car_id, scheduleId: item.schedule_id },
        });
      } finally {
        setBusy(false);
      }
    },
    [busy, refresh, router],
  );

  const onMarkAllRead = useCallback(async () => {
    if (busy) return;
    setBusy(true);
    try {
      await markAllRemindersRead();
      await refresh();
    } finally {
      setBusy(false);
    }
  }, [busy, refresh]);

  const onManageSchedules = useCallback(async () => {
    const activeCarId = await getActiveCarId();
    if (activeCarId) {
      router.push({ pathname: '/maintenance/car/[carId]', params: { carId: activeCarId } });
      return;
    }
    router.push('/cars');
  }, [router]);

  if (feed === null && !error) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  return (
    <ScrollView contentContainerStyle={styles.container}>
      <View style={styles.headerRow}>
        <Text style={styles.heading}>What needs attention</Text>
        <Pressable onPress={() => void onMarkAllRead()} accessibilityRole="button">
          <Text style={styles.markAll}>Mark all read</Text>
        </Pressable>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}

      {feed && feed.items.length === 0 ? (
        <View style={styles.emptyCard}>
          <Text style={styles.emptyTitle}>Nothing due right now</Text>
          <Pressable onPress={() => void onManageSchedules()} accessibilityRole="button">
            <Text style={styles.manageLink}>Manage schedules</Text>
          </Pressable>
        </View>
      ) : null}

      {sections.overdue.length > 0 ? (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Overdue</Text>
          {sections.overdue.map((item) => (
            <Pressable
              key={item.id}
              style={[styles.row, styles.rowOverdue]}
              onPress={() => void onOpenRow(item)}
              accessibilityRole="button"
            >
              <Text style={styles.rowTitle}>{item.label}</Text>
              <Text style={styles.rowMeta}>{item.car_label}</Text>
              <Text style={styles.rowMeta}>{formatDueDate(item.due_date, false)}</Text>
              <Text style={styles.overdueText}>{formatOverdue(item.days_overdue)}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}

      {sections.due.length > 0 ? (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Due</Text>
          {sections.due.map((item) => (
            <Pressable
              key={item.id}
              style={styles.row}
              onPress={() => void onOpenRow(item)}
              accessibilityRole="button"
            >
              <Text style={styles.rowTitle}>{item.label}</Text>
              <Text style={styles.rowMeta}>{item.car_label}</Text>
              <Text style={styles.rowMeta}>{formatDueDate(item.due_date, false)}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { padding: SPACING.lg, gap: SPACING.md },
  loader: { marginTop: SPACING.lg },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  heading: { fontSize: 22, fontWeight: '700', color: COLORS.textPrimary },
  markAll: { color: COLORS.free, fontWeight: '600' },
  error: { color: COLORS.danger },
  section: { gap: SPACING.sm },
  sectionTitle: {
    fontSize: 13,
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: 0.4,
    color: COLORS.textSecondary,
  },
  row: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    backgroundColor: COLORS.bgPrimary,
    padding: SPACING.md,
    gap: 2,
  },
  rowOverdue: {
    borderColor: '#FCA5A5',
    backgroundColor: '#FEF2F2',
  },
  rowTitle: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  rowMeta: { fontSize: 13, color: COLORS.textSecondary },
  overdueText: { fontSize: 13, color: COLORS.danger, fontWeight: '600' },
  emptyCard: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    padding: SPACING.lg,
    alignItems: 'center',
    gap: SPACING.sm,
  },
  emptyTitle: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  manageLink: { fontSize: 15, color: COLORS.free, fontWeight: '600' },
});
