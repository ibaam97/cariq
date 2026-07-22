// The diagnosis hub. One GET /diagnoses/home call (on focus) drives every
// section: the resumable active diagnosis, server-owned quota, and terminal
// history. This is a thin render over persisted state — the server owns quota
// and turn logic; we only display its numbers, never derive them locally.
import { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, StyleSheet, Text, View } from 'react-native';
import { useFocusEffect, useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';
import { ApiError } from '@/services/api';
import {
  abandonDiagnosis,
  createDiagnosis,
  getDiagnosisHome,
  isLimitReached,
  type DiagnosisHome as DiagnosisHomeData,
  type HomeRecentItem,
} from '@/services/diagnosis';

import { formatResetDate } from './format';
import LimitReached from './LimitReached';
import QuotaBanner from './QuotaBanner';

const STATUS_LABELS: Record<HomeRecentItem['status'], string> = {
  complete: 'Complete',
  closed: 'Closed',
};

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

type Props = { carId: string | null };

export default function DiagnosisHome({ carId }: Props) {
  const router = useRouter();
  const [home, setHome] = useState<DiagnosisHomeData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      setHome(await getDiagnosisHome());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      void refresh();
    }, [refresh]),
  );

  const goToChat = (id: string) =>
    router.push({ pathname: '/diagnosis/[id]', params: { id } });

  const onUpgrade = () => {
    // TODO: wire Pro purchase (Phase 2) — no payment flow here.
    Alert.alert('Pro coming soon', 'Pro upgrades will be available soon.');
  };

  const onStartNew = async () => {
    if (busy) return;
    setBusy(true);
    try {
      // POST /diagnosis is the only create path (quota enforced server-side).
      // It returns the existing active when one exists (resumed=true); either
      // way we navigate to that chat, which hydrates from GET /diagnosis/{id}.
      const res = await createDiagnosis({ car_id: carId });
      await refresh();
      goToChat(res.id);
    } catch (e) {
      if (e instanceof ApiError && e.status === 429) {
        // Quota exhausted server-side — re-read home so the limit state shows.
        await refresh();
      } else {
        Alert.alert(
          'Could not start diagnosis',
          e instanceof ApiError ? e.message : 'Please try again.',
        );
      }
    } finally {
      setBusy(false);
    }
  };

  const onAbandon = () => {
    const activeId = home?.active?.id;
    if (!activeId || busy) return;
    Alert.alert(
      'Abandon this diagnosis?',
      'This closes it so you can start a new one. It does not restore a used diagnosis.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Abandon',
          style: 'destructive',
          onPress: async () => {
            setBusy(true);
            try {
              await abandonDiagnosis(activeId);
              await refresh();
            } catch (e) {
              Alert.alert(
                'Could not abandon',
                e instanceof ApiError ? e.message : 'Please try again.',
              );
            } finally {
              setBusy(false);
            }
          },
        },
      ],
    );
  };

  if (error) {
    return (
      <View style={styles.centered}>
        <Text style={styles.errorText}>{error}</Text>
        <Pressable onPress={() => void refresh()} accessibilityRole="button">
          <Text style={styles.retry}>Try again</Text>
        </Pressable>
      </View>
    );
  }

  if (home === null) {
    return <ActivityIndicator color={COLORS.free} style={styles.loader} />;
  }

  const { active, usage, recent } = home;
  const limitReached = isLimitReached(usage);

  return (
    <View style={styles.container}>
      {active && (
        <Pressable
          style={styles.resumeCard}
          onPress={() => goToChat(active.id)}
          accessibilityRole="button"
          accessibilityLabel="Continue your diagnosis"
        >
          <Text style={styles.resumeTitle}>Continue your diagnosis</Text>
          {active.last_message_preview ? (
            <Text style={styles.resumePreview} numberOfLines={2}>
              {active.last_message_preview}
            </Text>
          ) : null}
          <Text style={styles.resumeMeta}>
            {active.questions_answered} question
            {active.questions_answered === 1 ? '' : 's'} answered · tap to continue
          </Text>
        </Pressable>
      )}

      {/* Binary choice: while an active exists, "New diagnosis" is disabled — the
          user must finish or abandon the current one first (one problem at a
          time). Otherwise show start-new, or the limit state at 0 remaining. */}
      {active ? (
        <View style={styles.newDisabledWrap}>
          <View style={[styles.primaryBtn, styles.primaryBtnDisabled]}>
            <Text style={styles.primaryBtnText}>New diagnosis</Text>
            <Text style={styles.primaryBtnSub}>
              Finish or abandon your current diagnosis first
            </Text>
          </View>
          <Pressable
            onPress={onAbandon}
            disabled={busy}
            accessibilityRole="button"
            accessibilityLabel="Abandon current diagnosis"
          >
            <Text style={styles.abandon}>Abandon current diagnosis</Text>
          </Pressable>
        </View>
      ) : limitReached ? (
        <LimitReached usage={usage} onUpgrade={onUpgrade} />
      ) : (
        <Pressable
          style={[styles.primaryBtn, busy && styles.primaryBtnDisabled]}
          onPress={onStartNew}
          disabled={busy}
          accessibilityRole="button"
          accessibilityLabel="Start a diagnosis"
        >
          <Text style={styles.primaryBtnText}>Start a diagnosis</Text>
          <Text style={styles.primaryBtnSub}>
            {busy ? 'Starting…' : 'Describe a problem and get an AI diagnosis'}
          </Text>
        </Pressable>
      )}

      <QuotaBanner usage={usage} />

      <View style={styles.historyHeader}>
        <Text style={styles.sectionLabel}>History</Text>
        <Pressable
          onPress={() => router.push('/diagnose/history')}
          accessibilityRole="button"
          accessibilityLabel="View all diagnosis history"
        >
          <Text style={styles.viewAll}>View all</Text>
        </Pressable>
      </View>
      {recent.length === 0 ? (
        <Text style={styles.emptyText}>No diagnoses yet.</Text>
      ) : (
        recent.map((item) => (
          <Pressable
            key={item.id}
            style={styles.row}
            onPress={() => goToChat(item.id)}
            accessibilityRole="button"
          >
            <Text style={styles.rowTitle} numberOfLines={1}>
              {item.safety_critical ? '⚠️ ' : ''}
              {item.likely_cause ?? STATUS_LABELS[item.status]}
            </Text>
            <Text style={styles.rowMeta}>
              {STATUS_LABELS[item.status]} · {formatDate(item.created_at)}
            </Text>
          </Pressable>
        ))
      )}

      <Text style={styles.resetHint}>
        Free diagnoses reset {formatResetDate(usage.resets_on)}.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: SPACING.md },
  loader: { marginTop: SPACING.lg },
  centered: { alignItems: 'center', gap: SPACING.sm, paddingVertical: SPACING.lg },
  errorText: { color: COLORS.danger, fontSize: 14 },
  retry: { color: COLORS.free, fontSize: 14, fontWeight: '600' },
  resumeCard: {
    backgroundColor: COLORS.free,
    borderRadius: 12,
    padding: SPACING.lg,
    gap: SPACING.xs,
  },
  resumeTitle: { fontSize: 18, fontWeight: '700', color: '#fff' },
  resumePreview: { fontSize: 14, color: 'rgba(255,255,255,0.9)' },
  resumeMeta: { fontSize: 13, color: 'rgba(255,255,255,0.75)' },
  newDisabledWrap: { gap: SPACING.sm },
  primaryBtn: {
    backgroundColor: COLORS.free,
    borderRadius: 12,
    padding: SPACING.lg,
    gap: SPACING.xs,
  },
  primaryBtnDisabled: { opacity: 0.5 },
  primaryBtnText: { fontSize: 18, fontWeight: '700', color: '#fff' },
  primaryBtnSub: { fontSize: 13, color: 'rgba(255,255,255,0.8)' },
  abandon: {
    textAlign: 'center',
    color: COLORS.danger,
    fontSize: 14,
    fontWeight: '600',
    paddingVertical: SPACING.xs,
  },
  sectionLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: COLORS.textSecondary,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  historyHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  viewAll: { fontSize: 14, fontWeight: '600', color: COLORS.free },
  emptyText: { color: COLORS.textSecondary, fontSize: 14 },
  row: {
    borderWidth: 1,
    borderColor: '#E5E7EB',
    borderRadius: 10,
    padding: SPACING.md,
    gap: SPACING.xs,
    backgroundColor: COLORS.bgPrimary,
  },
  rowTitle: { fontSize: 16, fontWeight: '600', color: COLORS.textPrimary },
  rowMeta: { fontSize: 13, color: COLORS.textSecondary },
  resetHint: { fontSize: 12, color: COLORS.textSecondary, textAlign: 'center' },
});
