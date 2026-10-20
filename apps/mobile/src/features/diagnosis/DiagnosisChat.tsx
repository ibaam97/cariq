// Diagnosis chat view. Consumes useDiagnosisStream and renders each turn as it
// arrives. Assistant "complete" messages are raw JSON in persisted history, so we
// never render them as bubbles — the completed result renders as a card instead.

import { useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useRouter } from 'expo-router';

import { COLORS, SPACING } from '@/lib/constants';

import DiagnosisResultCard from './DiagnosisResultCard';
import { useDiagnosisStream } from './useDiagnosisStream';
import type { DiagnosisMessage } from './types';

type Props = { diagnosisId: string };

function isRenderableBubble(message: DiagnosisMessage): boolean {
  if (message.role === 'user') return true;
  // Assistant gathering questions render as bubbles; complete/closed do not.
  return message.phase === 'gathering';
}

export default function DiagnosisChat({ diagnosisId }: Props) {
  const router = useRouter();
  const { status, messages, result, streaming, capacityReached, carLabel, sendTurn } =
    useDiagnosisStream(diagnosisId);
  const [draft, setDraft] = useState('');

  const terminal = status === 'complete' || status === 'closed';
  const canSend = draft.trim().length > 0 && !streaming && !terminal;

  const submit = () => {
    if (!canSend) return;
    const text = draft.trim();
    setDraft('');
    void sendTurn(text);
  };

  return (
    <View style={styles.container}>
      {carLabel && (
        <View style={styles.carHeader}>
          <Text style={styles.carHeaderText}>{carLabel}</Text>
        </View>
      )}
      <ScrollView contentContainerStyle={styles.thread}>
        {messages.filter(isRenderableBubble).map((message, index) => (
          <View
            key={`${message.created_at}-${index}`}
            style={[
              styles.bubble,
              message.role === 'user' ? styles.userBubble : styles.assistantBubble,
            ]}
          >
            <Text
              style={message.role === 'user' ? styles.userText : styles.assistantText}
            >
              {message.content}
            </Text>
          </View>
        ))}

        {streaming && <ActivityIndicator color={COLORS.free} style={styles.typing} />}

        {result && (
          <DiagnosisResultCard
            result={result}
            onFindGarage={() =>
              router.push({
                pathname: '/(tabs)/garages',
                params: { diagnosis_id: diagnosisId },
              })
            }
          />
        )}

        {status === 'closed' && (
          <View style={styles.terminalBox}>
            <Text style={styles.terminalText}>
              This conversation has ended — start a new diagnosis.
            </Text>
          </View>
        )}

        {capacityReached && (
          <View style={styles.capacityBox}>
            <Text style={styles.capacityText}>
              We&apos;ve hit today&apos;s capacity — please try again later.
            </Text>
          </View>
        )}
      </ScrollView>

      {!terminal && (
        <View style={styles.inputRow}>
          <TextInput
            style={styles.input}
            placeholder="Describe the problem…"
            placeholderTextColor={COLORS.textSecondary}
            value={draft}
            onChangeText={setDraft}
            editable={!streaming}
            multiline
          />
          <Pressable
            style={[styles.sendBtn, !canSend && styles.sendBtnDisabled]}
            disabled={!canSend}
            onPress={submit}
            accessibilityRole="button"
            accessibilityLabel="Send message"
          >
            <Text style={styles.sendBtnText}>Send</Text>
          </Pressable>
        </View>
      )}

      {terminal && (
        <View style={styles.footer}>
          <Pressable
            style={styles.backBtn}
            onPress={() => router.back()}
            accessibilityRole="button"
            accessibilityLabel="Back to Diagnose"
          >
            <Text style={styles.backBtnText}>Back to Diagnose</Text>
          </Pressable>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgPrimary },
  carHeader: {
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    borderBottomWidth: 1,
    borderBottomColor: '#E5E7EB',
    backgroundColor: COLORS.bgSecondary,
  },
  carHeaderText: { fontSize: 13, fontWeight: '600', color: COLORS.free },
  thread: { padding: SPACING.md, gap: SPACING.sm },
  bubble: { maxWidth: '85%', borderRadius: 14, padding: SPACING.md },
  userBubble: { alignSelf: 'flex-end', backgroundColor: COLORS.free },
  assistantBubble: { alignSelf: 'flex-start', backgroundColor: COLORS.bgSecondary },
  userText: { color: '#fff', fontSize: 15 },
  assistantText: { color: COLORS.textPrimary, fontSize: 15 },
  typing: { alignSelf: 'flex-start', marginVertical: SPACING.xs },
  terminalBox: {
    backgroundColor: COLORS.bgSecondary,
    borderRadius: 10,
    padding: SPACING.md,
    alignItems: 'center',
  },
  terminalText: { color: COLORS.textSecondary, fontSize: 14 },
  capacityBox: {
    backgroundColor: '#FEF3C7',
    borderRadius: 10,
    padding: SPACING.md,
    alignItems: 'center',
  },
  capacityText: { color: '#92400E', fontSize: 14, textAlign: 'center' },
  inputRow: {
    flexDirection: 'row',
    gap: SPACING.sm,
    padding: SPACING.md,
    borderTopWidth: 1,
    borderTopColor: '#E5E7EB',
    alignItems: 'center',
  },
  input: {
    flex: 1,
    minHeight: 48,
    borderWidth: 1,
    borderColor: '#D1D5DB',
    borderRadius: 10,
    paddingHorizontal: SPACING.md,
    paddingVertical: SPACING.sm,
    fontSize: 15,
    color: COLORS.textPrimary,
    maxHeight: 120,
  },
  sendBtn: {
    backgroundColor: COLORS.free,
    borderRadius: 10,
    paddingHorizontal: SPACING.lg,
    height: 48,
    justifyContent: 'center',
  },
  sendBtnDisabled: { opacity: 0.5 },
  sendBtnText: { color: '#fff', fontWeight: '700', fontSize: 15 },
  footer: {
    padding: SPACING.md,
    borderTopWidth: 1,
    borderTopColor: '#E5E7EB',
  },
  backBtn: {
    backgroundColor: COLORS.free,
    borderRadius: 10,
    paddingVertical: SPACING.md,
    alignItems: 'center',
  },
  backBtnText: { color: '#fff', fontWeight: '700', fontSize: 15 },
});
