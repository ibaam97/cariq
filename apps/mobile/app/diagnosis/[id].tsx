// A diagnosis conversation screen. Thin host over DiagnosisChat, which owns the
// stream + persisted-state reconciliation for the given diagnosis id.
import { useLocalSearchParams } from 'expo-router';

import DiagnosisChat from '@/features/diagnosis/DiagnosisChat';

export default function DiagnosisScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  if (!id) return null;
  return <DiagnosisChat diagnosisId={id} />;
}
