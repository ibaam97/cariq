// Renders a completed diagnosis result. Safety-critical results use the urgent
// variant (distinct styling + a "seek professional help" CTA) and never show a
// DIY section. The liability disclaimer is always rendered from the shared
// legal constant — never inlined here.

import { Pressable, StyleSheet, Text, View } from 'react-native';

import { COLORS, SPACING } from '@/lib/constants';
import { LIABILITY_DISCLAIMER } from '@/lib/legal';

import { formatRange } from './format';
import type { DiagnosisResult } from './types';

type Props = { result: DiagnosisResult; onFindGarage: () => void };

export default function DiagnosisResultCard({ result, onFindGarage }: Props) {
  const urgent = result.safety_critical;

  return (
    <View style={[styles.card, urgent && styles.cardUrgent]} accessibilityRole="summary">
      {urgent && (
        <View style={styles.urgentBanner}>
          <Text style={styles.urgentBannerText}>Safety-critical — seek professional help</Text>
        </View>
      )}

      <Text style={styles.cause}>{result.likely_cause}</Text>
      <Text style={styles.confidence}>{result.confidence_pct}% confidence</Text>

      <Text style={styles.explanation}>{result.explanation_md}</Text>

      {result.also_possible.length > 0 && (
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>Also possible</Text>
          {result.also_possible.map((item) => (
            <Text key={item.cause} style={styles.altItem}>
              <Text style={styles.altCause}>{item.cause}</Text> — {item.why}
            </Text>
          ))}
        </View>
      )}

      <View style={styles.section}>
        <Text style={styles.sectionLabel}>Estimated cost</Text>
        {result.diy_cost_pence && (
          <Text style={styles.costRow}>
            DIY: {formatRange(result.diy_cost_pence, result.currency)}
          </Text>
        )}
        <Text style={styles.costRow}>
          Garage: {formatRange(result.garage_cost_pence, result.currency)}
        </Text>
      </View>

      {urgent ? (
        <View style={styles.urgentCta} accessibilityRole="button">
          <Text style={styles.urgentCtaText}>Seek professional help urgently</Text>
        </View>
      ) : (
        <Text style={styles.nextStep}>Recommended: {formatNextStep(result.recommended_next_step)}</Text>
      )}

      <Pressable
        onPress={onFindGarage}
        style={[styles.garageCta, urgent && styles.garageCtaUrgent]}
        accessibilityRole="button"
      >
        <Text style={[styles.garageCtaText, urgent && styles.garageCtaTextUrgent]}>
          Find a garage
        </Text>
      </Pressable>

      <Text style={styles.disclaimer}>{LIABILITY_DISCLAIMER}</Text>
    </View>
  );
}

function formatNextStep(step: string): string {
  return step.replace(/_/g, ' ');
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 12,
    padding: SPACING.lg,
    gap: SPACING.sm,
    backgroundColor: COLORS.bgPrimary,
  },
  cardUrgent: { borderColor: COLORS.danger, borderWidth: 2 },
  urgentBanner: {
    backgroundColor: '#FEE2E2',
    borderRadius: 8,
    paddingVertical: SPACING.sm,
    paddingHorizontal: SPACING.md,
  },
  urgentBannerText: { color: COLORS.danger, fontWeight: '700', fontSize: 14 },
  cause: { fontSize: 20, fontWeight: '700', color: COLORS.textPrimary },
  confidence: { fontSize: 13, color: COLORS.textSecondary },
  explanation: { fontSize: 15, color: COLORS.textPrimary, lineHeight: 21 },
  section: { gap: SPACING.xs, marginTop: SPACING.xs },
  sectionLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.textSecondary,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  altItem: { fontSize: 14, color: COLORS.textPrimary },
  altCause: { fontWeight: '600' },
  costRow: { fontSize: 15, color: COLORS.textPrimary },
  nextStep: { fontSize: 15, fontWeight: '600', color: COLORS.free, marginTop: SPACING.xs },
  urgentCta: {
    backgroundColor: COLORS.danger,
    borderRadius: 8,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginTop: SPACING.xs,
  },
  urgentCtaText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  garageCta: {
    borderColor: COLORS.free,
    borderRadius: 8,
    borderWidth: 1,
    paddingVertical: SPACING.md,
    alignItems: 'center',
    marginTop: SPACING.xs,
  },
  garageCtaUrgent: {
    backgroundColor: COLORS.danger,
    borderColor: COLORS.danger,
  },
  garageCtaText: { color: COLORS.free, fontSize: 16, fontWeight: '700' },
  garageCtaTextUrgent: { color: '#fff' },
  disclaimer: {
    fontSize: 11,
    color: COLORS.textSecondary,
    lineHeight: 16,
    marginTop: SPACING.sm,
  },
});
