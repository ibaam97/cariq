import React from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { DatePickerField } from '@/components/DatePickerField';
import { COLORS, SPACING } from '@/lib/constants';
import type { DateSelection, LegalDateKey } from './regLookupState';

type Props = {
  dates: Record<LegalDateKey, DateSelection | undefined>;
  dataAgeWarning: boolean;
  creating: boolean;
  onToggleDate: (key: LegalDateKey) => void;
  onUpdateDate: (key: LegalDateKey, date: string) => void;
  onConfirmPastDate: (key: LegalDateKey) => void;
  onConfirm: () => void;
  onSkip: () => void;
};

export function ConfirmDatesStep({
  dates,
  creating,
  onToggleDate,
  onUpdateDate,
  onConfirmPastDate,
  onConfirm,
  onSkip,
}: Props) {
  const dateList = (['mot', 'road_tax', 'insurance'] as LegalDateKey[])
    .map((key) => dates[key])
    .filter((item): item is DateSelection => item !== undefined);

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Confirm your renewal dates</Text>
      <Text style={styles.subtitle}>
        We found these from your registration — check they&apos;re right.
      </Text>

      <View style={styles.datesList}>
        {dateList.map((item) => (
          <View key={item.key} style={styles.dateCard}>
            <View style={styles.headerRow}>
              <Pressable
                onPress={() => onToggleDate(item.key)}
                style={styles.checkboxRow}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: item.ticked }}
              >
                <View style={[styles.checkbox, item.ticked && styles.checkboxTicked]}>
                  {item.ticked ? <Text style={styles.checkmark}>✓</Text> : null}
                </View>
                <Text style={styles.dateLabel}>{item.label}</Text>
              </Pressable>
            </View>

            {item.ticked ? (
              <View style={styles.datePickerWrap}>
                <DatePickerField
                  label=""
                  value={item.date}
                  onChange={(val) => {
                    if (val) onUpdateDate(item.key, val);
                  }}
                />
                <Pressable
                  style={styles.shortcutBtn}
                  onPress={() => {
                    const todayStr = new Date().toISOString().split('T')[0];
                    onUpdateDate(item.key, todayStr);
                  }}
                  accessibilityRole="button"
                >
                  <Text style={styles.shortcutText}>⚡ Set date to today</Text>
                </Pressable>

                {/* Rationale comment: a past NCT could mean genuinely overdue OR a stale upstream record; only the user knows. NEVER write a past date into a reminder without the user confirming it. */}
                {item.isPast ? (
                  <View style={styles.pastBanner}>
                    <Text style={styles.pastText}>
                      This date has passed — is it overdue, or has it been renewed since?
                    </Text>
                    {!item.pastConfirmed ? (
                      <Pressable
                        onPress={() => onConfirmPastDate(item.key)}
                        style={styles.pastConfirmBtn}
                        accessibilityRole="button"
                      >
                        <Text style={styles.pastConfirmText}>Confirm overdue date</Text>
                      </Pressable>
                    ) : (
                      <Text style={styles.pastConfirmedBadge}>✓ Date confirmed overdue</Text>
                    )}
                  </View>
                ) : null}
              </View>
            ) : null}
          </View>
        ))}
      </View>

      <Pressable
        onPress={onConfirm}
        disabled={creating}
        style={({ pressed }) => [styles.confirmBtn, creating && styles.disabledBtn, pressed && styles.pressed]}
        accessibilityRole="button"
      >
        {creating ? (
          <ActivityIndicator color="#FFFFFF" />
        ) : (
          <Text style={styles.confirmBtnText}>Save reminders & continue</Text>
        )}
      </Pressable>

      <Pressable
        onPress={onSkip}
        disabled={creating}
        style={({ pressed }) => [styles.skipBtn, pressed && styles.pressed]}
        accessibilityRole="button"
      >
        <Text style={styles.skipBtnText}>I&apos;ll add these later</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingVertical: SPACING.md,
  },
  title: {
    fontSize: 20,
    fontWeight: '700',
    color: '#111827',
    marginBottom: SPACING.xs,
  },
  subtitle: {
    fontSize: 14,
    color: '#4B5563',
    marginBottom: SPACING.lg,
  },
  datesList: {
    marginBottom: SPACING.lg,
  },
  dateCard: {
    backgroundColor: '#F9FAFB',
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 8,
    padding: SPACING.md,
    marginBottom: SPACING.sm,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  checkboxRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  checkbox: {
    width: 22,
    height: 22,
    borderRadius: 4,
    borderWidth: 2,
    borderColor: '#9CA3AF',
    marginRight: SPACING.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxTicked: {
    backgroundColor: COLORS.teal,
    borderColor: COLORS.teal,
  },
  checkmark: {
    color: '#FFFFFF',
    fontSize: 14,
    fontWeight: '700',
  },
  dateLabel: {
    fontSize: 16,
    fontWeight: '600',
    color: '#111827',
  },
  datePickerWrap: {
    marginTop: SPACING.sm,
  },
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
  shortcutText: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.teal,
  },
  pastBanner: {
    backgroundColor: '#FEF2F2',
    borderColor: '#FECACA',
    borderWidth: 1,
    borderRadius: 6,
    padding: SPACING.sm,
    marginTop: SPACING.xs,
  },
  pastText: {
    fontSize: 13,
    color: '#991B1B',
    marginBottom: SPACING.xs,
  },
  pastConfirmBtn: {
    alignSelf: 'flex-start',
    backgroundColor: '#DC2626',
    paddingHorizontal: SPACING.sm,
    paddingVertical: 4,
    borderRadius: 4,
  },
  pastConfirmText: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '600',
  },
  pastConfirmedBadge: {
    color: '#065F46',
    fontSize: 12,
    fontWeight: '600',
  },
  confirmBtn: {
    backgroundColor: COLORS.teal,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginBottom: SPACING.sm,
  },
  confirmBtnText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '600',
  },
  disabledBtn: {
    opacity: 0.5,
  },
  skipBtn: {
    paddingVertical: SPACING.sm,
    alignItems: 'center',
  },
  skipBtnText: {
    color: COLORS.teal,
    fontSize: 15,
    fontWeight: '600',
  },
  pressed: {
    opacity: 0.8,
  },
});
