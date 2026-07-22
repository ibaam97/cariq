// Small quota status line, fed by GET /usage. Displays the server's numbers as-is.
import { StyleSheet, Text, View } from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';
import type { Usage } from '@/services/diagnosis';

import { formatResetDate } from './format';

type Props = { usage: Usage };

export default function QuotaBanner({ usage }: Props) {
  if (usage.is_pro) {
    return (
      <View style={styles.banner}>
        <Text style={styles.text}>Pro · unlimited diagnoses</Text>
      </View>
    );
  }

  const limit = usage.limit ?? 0;
  const used = Math.min(usage.used, limit);
  return (
    <View style={styles.banner}>
      <Text style={styles.text}>
        {used} of {limit} free diagnoses used this month · resets{' '}
        {formatResetDate(usage.resets_on)}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    backgroundColor: COLORS.bgSecondary,
    borderRadius: 8,
    paddingVertical: SPACING.sm,
    paddingHorizontal: SPACING.md,
  },
  text: { fontSize: 13, color: COLORS.textSecondary },
});
