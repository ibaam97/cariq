import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';
import RemindersFeed from '@/features/maintenance/RemindersFeed';
import SchedulesView from '@/features/maintenance/SchedulesView';

type Props = {
  onUnreadCountChange?: (count: number) => void;
};

export default function MaintenanceTab({ onUnreadCountChange }: Props) {
  const [view, setView] = useState<'due' | 'schedules'>('due');

  const onSetDue = useCallback(() => setView('due'), []);
  const onSetSchedules = useCallback(() => setView('schedules'), []);

  return (
    <View style={styles.container}>
      <View style={styles.switcher}>
        <Pressable style={[styles.switchBtn, view === 'due' && styles.switchBtnActive]} onPress={onSetDue} accessibilityRole="button">
          <Text style={[styles.switchText, view === 'due' && styles.switchTextActive]}>Due</Text>
        </Pressable>
        <Pressable
          style={[styles.switchBtn, view === 'schedules' && styles.switchBtnActive]}
          onPress={onSetSchedules}
          accessibilityRole="button"
        >
          <Text style={[styles.switchText, view === 'schedules' && styles.switchTextActive]}>Schedules</Text>
        </Pressable>
      </View>

      <View style={styles.body}>
        {view === 'due' ? <RemindersFeed onUnreadCountChange={onUnreadCountChange} /> : <SchedulesView />}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgPrimary },
  switcher: {
    flexDirection: 'row',
    gap: SPACING.sm,
    paddingHorizontal: SPACING.lg,
    paddingTop: SPACING.md,
    paddingBottom: SPACING.sm,
  },
  switchBtn: {
    flex: 1,
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 999,
    paddingVertical: 10,
    alignItems: 'center',
    backgroundColor: '#fff',
  },
  switchBtnActive: {
    borderColor: COLORS.free,
    backgroundColor: '#F0FDFA',
  },
  switchText: { color: COLORS.textSecondary, fontWeight: '600' },
  switchTextActive: { color: COLORS.free },
  body: { flex: 1 },
});
