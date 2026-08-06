// The freemium moment: shown when the user has 0 free diagnoses left this month.
// This is messaging only — the upgrade button is a non-functional placeholder.
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';
import type { Usage } from '@/services/diagnosis';

import { formatResetDate } from './format';

type Props = { usage: Usage; onUpgrade: () => void };

export default function LimitReached({ usage, onUpgrade }: Props) {
  return (
    <View style={styles.card}>
      <Text style={styles.title}>
        You&apos;ve used all {usage.limit} free diagnoses this month
      </Text>
      <Text style={styles.body}>
        Your free diagnoses reset on {formatResetDate(usage.resets_on)}.
      </Text>
      <Pressable
        style={styles.upgradeBtn}
        onPress={onUpgrade}
        accessibilityRole="button"
        accessibilityLabel="Upgrade to Pro"
      >
        {/* TODO: IE copy variant — subscription price/currency should reflect user country. */}
        <Text style={styles.upgradeText}>Upgrade to Pro (£4.99/mo)</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.bgSecondary,
    borderRadius: 12,
    padding: SPACING.lg,
    gap: SPACING.sm,
  },
  title: { fontSize: 18, fontWeight: '700', color: COLORS.textPrimary },
  body: { fontSize: 14, color: COLORS.textSecondary },
  upgradeBtn: {
    backgroundColor: COLORS.pro,
    borderRadius: 10,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginTop: SPACING.xs,
  },
  upgradeText: { color: '#fff', fontSize: 16, fontWeight: '700' },
});
